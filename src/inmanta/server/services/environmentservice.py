"""
Copyright 2019 Inmanta

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

Contact: code@inmanta.com
"""

import asyncio
import base64
import binascii
import datetime
import logging
import os
import re
import shutil
import urllib.parse
import uuid
import warnings
from collections import defaultdict
from collections.abc import Set
from concurrent import futures
from re import Pattern
from typing import TYPE_CHECKING, Optional, cast

import asyncpg
from asyncpg import StringDataRightTruncationError

from inmanta import config, const, data
from inmanta.data import AUTOSTART_AGENT_DEPLOY_INTERVAL, AUTOSTART_AGENT_REPAIR_INTERVAL, Setting
from inmanta.db.models import Token
from inmanta.db.repository.token import TokenRepository
from inmanta.dto import auth as dto_auth
from inmanta.dto.desiredstate import ModelMetadata
from inmanta.dto.environment import (
    Environment,
    EnvironmentSettingDetails,
    EnvironmentSettingsReponse,
    EnvSettingType,
    ProtectedBy,
)
from inmanta.protocol import encode_token, handle, methods, methods_v2
from inmanta.protocol.auth import auth
from inmanta.protocol.common import CallContext, ReturnValue, attach_warnings
from inmanta.protocol.exceptions import BadRequest, Forbidden, NotFound, ServerError
from inmanta.server import (
    SLICE_AGENT_MANAGER,
    SLICE_AUTOSTARTED_AGENT_MANAGER,
    SLICE_COMPILER,
    SLICE_DATABASE,
    SLICE_ENVIRONMENT,
    SLICE_ORCHESTRATION,
    SLICE_RESOURCE,
    SLICE_SERVER,
    SLICE_TRANSPORT,
    agentmanager,
)
from inmanta.server import config as server_config
from inmanta.server import protocol
from inmanta.server.server import Server
from inmanta.server.services import environmentlistener, orchestrationservice, resourceservice
from inmanta.types import Apireturn, JsonType, Warnings
from inmanta.warnings import deprecated_import_location

if TYPE_CHECKING:
    from inmanta.server.services.environmentlistener import EnvironmentAction as EnvironmentAction  # noqa: F401
    from inmanta.server.services.environmentlistener import EnvironmentListener as EnvironmentListener  # noqa: F401
else:
    __getattr__ = deprecated_import_location(
        __name__,
        {
            "EnvironmentAction": "inmanta.server.services.environmentlistener",
            "EnvironmentListener": "inmanta.server.services.environmentlistener",
        },
    )

LOGGER = logging.getLogger(__name__)


def rename_fields(env: Environment) -> JsonType:
    env_dict = env.model_dump()
    env_dict["project"] = env_dict["project_id"]
    del env_dict["project_id"]
    return env_dict


class EnvironmentService(protocol.ServerSlice):
    """Slice with project and environment management"""

    server_slice: Server
    agent_manager: "agentmanager.AgentManager"
    autostarted_agent_manager: "agentmanager.AutostartedAgentManager"
    orchestration_service: "orchestrationservice.OrchestrationService"
    resource_service: "resourceservice.ResourceService"
    listeners: dict[environmentlistener.EnvironmentAction, list[environmentlistener.EnvironmentListener]]
    # environment_state_operation_lock is to prevent concurrent execution of
    # operations that modify the state of an environment, such as halting, resuming, or deleting.
    # This lock helps prevent race conditions and ensures that state changes are carried out in a safe and
    # sequential manner. It guarantees that operations affecting the agent states and environment status
    # do not overlap.
    environment_state_operation_lock: asyncio.Lock
    icon_regex: Pattern[str] = re.compile("^(image/png|image/jpeg|image/webp|image/svg\\+xml);(base64),(.+)$")
    allowed_repository_url_schemes: Set[str] = frozenset({"https", "http", "ssh", "git+ssh", "ssh+git", "git", "ftp", "ftps"})
    # The scp-like syntax of git: [user@]host:path. Git only treats a value as scp-like when its first colon comes
    # before its first slash. Otherwise (e.g. /srv/repo:x) git treats it as a path on the local file system.
    scp_like_repository_url_regex: Pattern[str] = re.compile("^([^@/:]+@)?[^@/:]+:[^:].*$")
    # The <transport>::<address> syntax of git, which runs a remote helper (e.g. ext::<command>).
    transport_helper_repository_url_regex: Pattern[str] = re.compile("^[A-Za-z][A-Za-z0-9+.-]*::")

    def __init__(self) -> None:
        super().__init__(SLICE_ENVIRONMENT)
        self.listeners = defaultdict(list)
        self.environment_state_operation_lock = asyncio.Lock()
        self.thread_pool = futures.ThreadPoolExecutor(max_workers=1)

    def get_dependencies(self) -> list[str]:
        return [
            SLICE_COMPILER,
            SLICE_SERVER,
            SLICE_DATABASE,
            SLICE_AUTOSTARTED_AGENT_MANAGER,
            SLICE_ORCHESTRATION,
            SLICE_RESOURCE,
            SLICE_AGENT_MANAGER,
        ]

    def get_depended_by(self) -> list[str]:
        return [SLICE_TRANSPORT]

    async def prestart(self, server: protocol.Server) -> None:
        await super().prestart(server)
        self.server_slice = cast(Server, server.get_slice(SLICE_SERVER))
        self.agent_manager = cast(agentmanager.AgentManager, server.get_slice(SLICE_AGENT_MANAGER))
        self.autostarted_agent_manager = cast(
            agentmanager.AutostartedAgentManager, server.get_slice(SLICE_AUTOSTARTED_AGENT_MANAGER)
        )
        self.orchestration_service = cast(orchestrationservice.OrchestrationService, server.get_slice(SLICE_ORCHESTRATION))
        self.resource_service = cast(resourceservice.ResourceService, server.get_slice(SLICE_RESOURCE))
        # Register the compiler service here to the environment service listener. Registering it within the compiler service
        # would result in a circular dependency between the environment slice and the compiler service slice.
        self.register_listener_for_multiple_actions(
            self.server_slice.compiler,
            {environmentlistener.EnvironmentAction.cleared, environmentlistener.EnvironmentAction.deleted},
        )

    async def start(self) -> None:
        await super().start()
        await data.Environment.store_missing_setting_defaults()
        await self._enable_schedules_all_envs()
        # Periodically prune stale token-registry entries (tokens that expired or were revoked longer ago
        # than the retention window) and the in-process jti cache so neither grows unbounded. Note:
        # unrevoked, non-expiring (eternal) tokens are valid and are kept by design; revoke them (or
        # issue tokens with an expiry) to remove them from the registry.
        self.schedule(self._cleanup_tokens, 3600, initial_delay=0, cancel_on_stop=False)

    async def _cleanup_tokens(self) -> None:
        retention = datetime.timedelta(seconds=server_config.server_token_retention.get())
        cutoff = datetime.datetime.now().astimezone() - retention
        async with data.get_session() as session:
            await TokenRepository(session).delete_stale(cutoff=cutoff)
            await session.commit()
        auth.prune_jti_cache()

    async def _enable_schedules_all_envs(self) -> None:
        """
        Schedules appropriate actions for schedule-related settings for all environments. Overrides old schedules.
        """
        env: data.Environment
        for env in await data.Environment.get_list(details=False):
            await self._enable_schedules(env)

    async def _enable_schedules(self, env: data.Environment, setting: Optional[data.Setting] = None) -> None:
        """
        Schedules appropriate actions for a single environment according to the settting value. Overrides old schedules.

        :param setting: Only schedule appropriate actions for this setting, if any.
        """
        if setting is None or setting.name == data.AUTO_FULL_COMPILE:
            if setting is not None:
                LOGGER.info("Environment setting %s changed. Rescheduling full compiles.", setting.name)
            self.server_slice.compiler.schedule_full_compile(env, str(await env.get(data.AUTO_FULL_COMPILE)))

    def _disable_schedules(self, env: data.Environment) -> None:
        """
        Removes scheduling of all appropriate actions for a single environment.
        """
        self.server_slice.compiler.schedule_full_compile(env, schedule_cron="")

    async def _setting_change(self, env: data.Environment, key: str) -> Warnings:
        setting = env._settings[key]

        warnings = None
        if setting.recompile:
            LOGGER.info("Environment setting %s changed. Recompiling with update = %s", key, setting.update)
            metadata = ModelMetadata(message="Recompile for modified setting", type="setting", extra_data={"setting": key})
            warnings = await self.server_slice._async_recompile(env, setting.update, metadata=metadata.model_dump())

        if setting.agent_restart:
            LOGGER.info("Environment setting %s changed. Restarting agents.", key)
            self.add_background_task(self.autostarted_agent_manager.restart_agents(env))

        if key in [
            AUTOSTART_AGENT_DEPLOY_INTERVAL,
            AUTOSTART_AGENT_REPAIR_INTERVAL,
        ]:
            await self.autostarted_agent_manager.notify_agent_deploy_timer_update(env)

        self.add_background_task(self._enable_schedules(env, setting))

        return warnings

    # v1 handlers
    @handle(methods.create_environment)
    async def create_environment(
        self, project_id: uuid.UUID, name: str, repository: str, branch: str, environment_id: Optional[uuid.UUID]
    ) -> Apireturn:
        return (
            200,
            {"environment": rename_fields(await self.environment_create(project_id, name, repository, branch, environment_id))},
        )

    @handle(methods.modify_environment, environment_id="id")
    async def modify_environment(self, environment_id: uuid.UUID, name: str, repository: str, branch: str) -> Apireturn:
        return 200, {"environment": rename_fields(await self.environment_modify(environment_id, name, repository, branch))}

    @handle(methods.list_environments)
    async def list_environments(self) -> Apireturn:
        return 200, {"environments": [rename_fields(env) for env in await self.environment_list()]}

    @handle(methods.delete_environment, environment_id="id")
    async def delete_environment(self, environment_id: uuid.UUID) -> Apireturn:
        await self.environment_delete(environment_id)
        return 200

    @handle(methods_v2.halt_environment, env="tid")
    async def halt(self, env: data.Environment, connection: Optional[asyncpg.connection.Connection] = None) -> None:
        async with self.environment_state_operation_lock:
            await self._halt(env, connection)

    async def _halt(
        self,
        env: data.Environment,
        connection: Optional[asyncpg.connection.Connection] = None,
        *,
        delete_agent_venv: bool = False,
    ) -> None:
        """
        Halts the specified environment without acquiring the environment_state_operation_lock.
        This method is designed to be an internal helper that allows for halting an environment
        as part of a larger operation (e.g., deletion), where the lock is managed by the caller and prevent double locking.

        :param delete_agent_venv: True iff also delete the venv of the agent after stopping it.
        """
        async with data.Environment.get_connection(connection=connection) as con:
            async with con.transaction():
                refreshed_env: Optional[data.Environment] = await data.Environment.get_by_id(env.id, connection=con)
                if refreshed_env is None:
                    raise NotFound("Environment %s does not exist" % env.id)

                # silently ignore requests if this environment has already been halted
                if refreshed_env.halted:
                    return

                await refreshed_env.update_fields(halted=True, connection=con)
                await self.agent_manager.halt_agents(refreshed_env, connection=con)
        # Send RPC notifications to the agent after the transaction is committed.
        # This must be outside the transaction to avoid deadlocks: the agent's RPC handler
        # queries the DB which would block on locks held by an uncommitted transaction.
        await self.agent_manager.halt_agents_notify(refreshed_env)
        await self.autostarted_agent_manager.stop_agents(refreshed_env, delete_venv=delete_agent_venv)

    @handle(methods_v2.resume_environment, env="tid")
    async def resume(self, env: data.Environment) -> None:
        async with self.environment_state_operation_lock:
            await self._resume(env)

    async def _resume(self, env: data.Environment, connection: Optional[asyncpg.connection.Connection] = None) -> None:
        """
        Internal helper to resume an environment. This method must be called under the self.environment_state_operation_lock.
        """
        async with data.Environment.get_connection(connection) as con:
            async with con.transaction():
                refreshed_env: Optional[data.Environment] = await data.Environment.get_by_id(env.id, connection=con)
                if refreshed_env is None:
                    raise NotFound("Environment %s does not exist" % env.id)
                if refreshed_env.is_marked_for_deletion:
                    raise BadRequest("Cannot resume an environment that is marked for deletion.")
                # silently ignore requests if this environment has already been resumed
                if not refreshed_env.halted:
                    return

                await refreshed_env.update_fields(halted=False, connection=con)
                await self.agent_manager.resume_agents(refreshed_env, connection=con)
        await self.autostarted_agent_manager.restart_agents(refreshed_env)
        await self.server_slice.compiler.resume_environment(refreshed_env.id)

    @handle(methods.clear_environment, env="id")
    async def clear_environment(self, env: data.Environment) -> Apireturn:
        await self.environment_clear(env)
        return 200

    @handle(methods.create_token, env="tid")
    async def create_token(self, env: data.Environment, client_types: list[str], context: CallContext) -> Apireturn:
        """
        Create a new auth token for this environment
        """
        return 200, {"token": await self.environment_create_token(env, client_types, expire=None, context=context)}

    @handle(methods.list_settings, env="tid")
    async def list_settings(self, env: data.Environment) -> Apireturn:
        setting_details: dict[str, EnvironmentSettingDetails] = {
            k: env.settings.get(k) for k in sorted(env.settings.settings.keys()) if k in data.Environment._settings.keys()
        }
        settings = {setting_name: details.value for setting_name, details in setting_details.items()}
        setting_definitions = dict(sorted(data.Environment.get_setting_definitions_for_api(setting_details).items()))
        return 200, {"settings": settings, "metadata": setting_definitions}

    @handle(methods.set_setting, env="tid", key="id")
    async def set_setting(self, env: data.Environment, key: str, value: EnvSettingType) -> Apireturn:
        if env.settings.is_protected(key):
            raise Forbidden(
                f"Cannot update environment setting {key} because it's protected"
                f" (reason={env.settings.get_protected_by_description(key)})."
            )
        try:
            original_env = env.to_dto()
            await env.set(key, value)
            warnings = await self._setting_change(env, key)
            await self.notify_listeners(environmentlistener.EnvironmentAction.updated, env.to_dto(), original_env)
            return attach_warnings(200, None, warnings)
        except KeyError:
            raise NotFound()
        except ValueError as e:
            raise BadRequest(f"Invalid value. {e}")

    @handle(methods.get_setting, env="tid", key="id")
    async def get_setting(self, env: data.Environment, key: str) -> Apireturn:
        setting = await self.environment_setting_get(env, key)
        return 200, {"value": setting.settings[key], "metadata": setting.definition}

    @handle(methods.delete_setting, env="tid", key="id")
    async def delete_setting(self, env: data.Environment, key: str) -> Apireturn:
        if env.settings.is_protected(key):
            raise Forbidden(
                f"Cannot delete environment setting {key} because it's protected"
                f" (reason={env.settings.get_protected_by_description(key)})."
            )
        try:
            original_env = env.to_dto()
            await env.unset(key)
            warnings = await self._setting_change(env, key)
            await self.notify_listeners(environmentlistener.EnvironmentAction.updated, env.to_dto(), original_env)
            return attach_warnings(200, None, warnings)
        except KeyError:
            raise NotFound()

    # v2 handlers
    @handle(methods_v2.environment_create)
    async def environment_create(
        self,
        project_id: uuid.UUID,
        name: str,
        repository: str,
        branch: str,
        environment_id: Optional[uuid.UUID],
        description: str = "",
        icon: str = "",
    ) -> Environment:
        # check if an environment with this name is already defined in this project
        envs = await data.Environment.get_list(project=project_id, name=name)
        if len(envs) > 0:
            raise BadRequest(f"Project with id={project_id} already has an environment with name {name}")

        if environment_id is None:
            environment_id = uuid.uuid4()

        if (repository is None and branch is not None) or (repository is not None and branch is None):
            raise BadRequest("Repository and branch should be set together.")

        repository = repository.strip() if repository else ""
        branch = branch.strip() if branch else ""
        self.validate_repository(repository)
        self.validate_branch(branch)

        # fetch the project first
        project = await data.Project.get_by_id(project_id)
        if project is None:
            raise NotFound("The project id for the environment does not exist.")

        # check if an environment with this name is already defined in this project
        envs = await data.Environment.get_list(project=project_id, name=name)
        if len(envs) > 0:
            raise ServerError(f"Project {project.name} (id={project.id}) already has an environment with name {name}")

        self.validate_icon(icon)

        env = data.Environment(
            id=environment_id,
            name=name,
            project=project_id,
            repo_url=repository,
            repo_branch=branch,
            description=description,
            icon=icon,
            settings=data.EnvironmentSettingsContainer(settings=data.Environment.get_default_settings()),
        )
        try:
            await env.insert()
        except StringDataRightTruncationError:
            raise BadRequest("Maximum size of the icon data url or the description exceeded")
        await self.notify_listeners(environmentlistener.EnvironmentAction.created, env.to_dto())
        await self._enable_schedules(env)
        return env.to_dto()

    def validate_icon(self, icon: str) -> None:
        """Check if the icon is in the supported format, raise an exception otherwise"""
        if icon == "":
            return
        match = self.icon_regex.match(icon)
        if match and len(match.groups()) == 3:
            encoded_image = match.groups()[2]
            try:
                base64.b64decode(encoded_image, validate=True)
            except binascii.Error:
                raise BadRequest("The icon is not a valid base64 encoded string")
        else:
            raise BadRequest("The value supplied for the icon parameter is invalid")

    def validate_repository(self, repository: str) -> None:
        """
        Raise a BadRequest when the given repository is not a remote git url with an allowed scheme or an scp-like
        git url. An empty string is accepted, it indicates that the environment has no repository.
        """
        if repository == "":
            return
        # The compiler passes the repository as a command line argument to git. A value starting with '-' would be
        # interpreted as an option (e.g. --upload-pack=<command>), which can execute arbitrary commands.
        if repository.startswith("-") or self.transport_helper_repository_url_regex.match(repository):
            raise BadRequest(f"The repository url {repository} is not allowed.")
        if "://" in repository:
            parsed_url = urllib.parse.urlsplit(repository)
            if parsed_url.scheme.lower() not in self.allowed_repository_url_schemes or not parsed_url.netloc:
                raise BadRequest(
                    f"The repository url {repository} has an invalid schema. Supported url schemes:"
                    f" {', '.join(sorted(self.allowed_repository_url_schemes))}."
                )
            return
        if not self.scp_like_repository_url_regex.match(repository):
            raise BadRequest(
                f"The repository url {repository} is not allowed. Use an url or the scp-like syntax [user@]host:path."
            )

    def validate_branch(self, branch: str) -> None:
        """
        Raise a BadRequest when the given branch could be interpreted as a command line option by git.

        The compiler passes the branch as a command line argument to git (git clone -b <branch>,
        git checkout <branch>). A value starting with '-' would be interpreted as an option.
        """
        if branch.startswith("-"):
            raise BadRequest(f"The branch name {branch} is not allowed: it must not start with '-'.")

    @handle(methods_v2.environment_modify, environment_id="id")
    async def environment_modify(
        self,
        environment_id: uuid.UUID,
        name: str,
        repository: Optional[str],
        branch: Optional[str],
        project_id: Optional[uuid.UUID] = None,
        description: Optional[str] = None,
        icon: Optional[str] = None,
    ) -> Environment:
        env = await data.Environment.get_by_id(environment_id)
        if env is None:
            raise NotFound("The environment id does not exist.")
        original_env = env.to_dto()

        project = project_id or env.project

        # check if an environment with this name is already defined in this project
        envs = await data.Environment.get_list(project=project, name=name)
        if len(envs) > 0 and envs[0].id != environment_id:
            raise BadRequest(f"Project with id={project} already has an environment with name {name}")

        fields: dict[str, str | int | uuid.UUID] = {"name": name}
        if repository is not None:
            repository = repository.strip()
            self.validate_repository(repository)
            fields["repo_url"] = repository

        if branch is not None:
            branch = branch.strip()
            self.validate_branch(branch)
            fields["repo_branch"] = branch

        # Update the project field if requested and the project exists
        if project_id is not None:
            project_from_db = await data.Project.get_by_id(project_id)
            if not project_from_db:
                raise BadRequest(f"Project with id={project_id} doesn't exist")
            fields["project"] = project_id

        if description is not None:
            fields["description"] = description

        if icon is not None:
            self.validate_icon(icon)
            fields["icon"] = icon

        try:
            await env.update_fields(connection=None, **fields)
        except StringDataRightTruncationError:
            raise BadRequest("Maximum size of the icon data url or the description exceeded")
        await self.notify_listeners(environmentlistener.EnvironmentAction.updated, env.to_dto(), original_env)
        return env.to_dto()

    @handle(methods_v2.environment_get, environment_id="id", api_version=2)
    async def environment_get(self, environment_id: uuid.UUID, details: bool = False) -> Environment:
        env = await data.Environment.get_by_id(environment_id, details=details)

        if env is None:
            raise NotFound("The environment id does not exist.")

        return env.to_dto()

    @handle(methods_v2.environment_list)
    async def environment_list(self, details: bool = False) -> list[Environment]:
        # data access framework does not support multi-column order by, but multi-environment projects are rare
        # (and discouraged)
        # => sort by primary column in SQL, then do full sort in Python, cheap because mostly sorted already by this point
        env_list = await data.Environment.get_list(details=details, order_by_column="project")
        return sorted((env.to_dto() for env in env_list), key=lambda e: (e.project_id, e.name, e.id))

    @handle(methods_v2.environment_delete, environment_id="id")
    async def environment_delete(self, environment_id: uuid.UUID) -> None:
        async with self.environment_state_operation_lock:
            async with data.Environment.get_connection() as connection:
                env = await data.Environment.get_by_id(environment_id, connection=connection)
                if env is None:
                    raise NotFound("The environment with given id does not exist.")

                is_protected_environment = await env.get(data.PROTECTED_ENVIRONMENT, connection)
                if is_protected_environment:
                    raise Forbidden(
                        f"Environment {environment_id} is protected. See environment setting: {data.PROTECTED_ENVIRONMENT}"
                    )

                await env.mark_for_deletion(connection=connection)

                # Check if the environment is halted; if not, halt it
                if not env.halted:
                    LOGGER.info("Halting Environment %s", str(environment_id))
                    await self._halt(env, connection=connection, delete_agent_venv=True)

                self._disable_schedules(env)
                await self.server_slice.compiler.cancel_compile(env.id)
                # Delete the environment directory before deleting the database records. This ensures that
                # this operation can be retried if the deletion of the environment directory fails. Otherwise,
                # the environment directory would be left in an inconsistent state. This can cause problems if
                # the user later on recreates an environment with the same environment id.
                await self._delete_environment_dir(environment_id)
                await env.delete_cascade(connection=connection)

            await self.notify_listeners(environmentlistener.EnvironmentAction.deleted, env.to_dto())

    @handle(methods_v2.environment_clear, env="id")
    async def environment_clear(self, env: data.Environment) -> None:
        """
        Clear the environment
        """
        async with self.environment_state_operation_lock:
            async with data.Environment.get_connection() as connection:
                is_protected_environment = await env.get(data.PROTECTED_ENVIRONMENT, connection=connection)
                if is_protected_environment:
                    raise Forbidden(f"Environment {env.id} is protected. See environment setting: {data.PROTECTED_ENVIRONMENT}")

                initial_halted_state = env.halted

                # Check if the environment is halted; if not, halt it
                if not env.halted:
                    LOGGER.info("Halting environment %s for clear operation", str(env.id))
                    await self._halt(env, connection=connection, delete_agent_venv=True)

                # Keep this method call under the self.environment_state_operation_lock lock, because cancel_compile()
                # must be called on halted environments only.
                await self.server_slice.compiler.cancel_compile(env.id)
                # Delete the environment directory before deleting the database records. This ensures that
                # this operation can be retried if the deletion of the environment directory fails. Otherwise,
                # the environment directory would be left in an inconsistent state. This can cause problems if
                # the user later on recreates an environment with the same environment id.
                await self._delete_environment_dir(env.id)
                await env.clear(connection=connection)

                await self.notify_listeners(environmentlistener.EnvironmentAction.cleared, env.to_dto())

                if not initial_halted_state:
                    # Make sure to restore the environment to its initial state
                    LOGGER.info("Resume environment %s because clear operation finished", str(env.id))
                    await self._resume(env, connection=connection)

    @handle(methods_v2.environment_create_token, env="tid")
    async def environment_create_token(
        self, env: data.Environment, client_types: list[str], expire: int | None, context: CallContext
    ) -> str:
        """
        Create a new auth token for this environment
        """
        if not config.Config.getboolean("server", "auth", False):
            raise BadRequest("Authentication is disabled, generating a token is not allowed")
        if const.ClientType.agent.value in client_types:
            raise BadRequest(f"Creating a token for client type {const.ClientType.agent.value} is not allowed")
        if expire is not None and expire <= 0:
            raise BadRequest("expire must be a positive number of seconds")
        # Attribute the token to the user that created it so that actions performed with it are not
        # anonymous in the access log. When the token is minted using another attributed token rather
        # than an interactive session, carry over its creator so attribution survives token chains.
        # This is a claim only; it is deliberately not stored in sub because the policy engine
        # authorizes on sub.
        created_by = context.auth_username
        if not created_by and context.auth_token is not None:
            inherited_creator = context.auth_token.get(const.INMANTA_CREATED_BY_URN)
            if isinstance(inherited_creator, str):
                created_by = inherited_creator
        custom_claims: dict[str, str] = {}
        if created_by:
            custom_claims[const.INMANTA_CREATED_BY_URN] = created_by

        # Give the token a unique jti and register it so it can be listed and individually revoked
        # without rotating the signing key.
        jti = uuid.uuid4()
        custom_claims["jti"] = str(jti)
        # Resolve the effective lifetime once and feed it to both the token and the registry, so the JWT
        # exp claim and the recorded expires_at cannot drift: an explicit expire wins, otherwise the
        # signing config's expire governs, and if neither applies the token never expires. The expires_at
        # field is informational (for listing and cleanup); token expiry itself is enforced by the exp
        # claim, not by the registry.
        sign_cfg = auth.AuthJWTConfig.get_sign_config()
        effective_expire: int | None
        match expire, sign_cfg:
            case int() as explicit_expire, _:
                effective_expire = explicit_expire
            case None, cfg if cfg is not None and cfg.expire > 0:
                effective_expire = cfg.expire
            case _:
                effective_expire = None
        token = encode_token(client_types, str(env.id), expire=effective_expire, custom_claims=custom_claims)
        now = datetime.datetime.now(tz=datetime.timezone.utc)
        expires_at = now + datetime.timedelta(seconds=effective_expire) if effective_expire is not None else None
        async with data.get_session() as session:
            await TokenRepository(session).add(
                Token(
                    jti=jti,
                    created_by=created_by,
                    client_types=[const.ClientType(ct) for ct in client_types],
                    environment=env.id,
                    issued_at=now,
                    expires_at=expires_at,
                )
            )
            await session.commit()
        return token

    @handle(methods_v2.environment_token_list, env="tid")
    async def environment_token_list(self, env: data.Environment) -> list[dto_auth.Token]:
        """
        List the registered (revocable) tokens for this environment.
        """
        async with data.get_session() as session:
            tokens = await TokenRepository(session).list_for_environment(env.id)
            return [token.to_dto() for token in tokens]

    @handle(methods_v2.environment_token_revoke, env="tid")
    async def environment_token_revoke(self, env: data.Environment, jti: uuid.UUID) -> None:
        """
        Revoke a registered token by its jti. The token is rejected on subsequent requests.
        """
        async with data.get_session() as session:
            if not await TokenRepository(session).revoke(jti, env.id):
                raise NotFound(f"No token with jti {jti} exists in environment {env.id}.")
            await session.commit()
        auth.invalidate_jti(jti)

    @handle(methods_v2.environment_settings_list, env="tid")
    async def environment_settings_list(self, env: data.Environment) -> EnvironmentSettingsReponse:
        setting_details: dict[str, EnvironmentSettingDetails] = {
            k: env.settings.get(k) for k in sorted(env.settings.settings.keys()) if k in data.Environment._settings.keys()
        }
        settings = {setting_name: details.value for setting_name, details in setting_details.items()}
        setting_definitions = dict(sorted(data.Environment.get_setting_definitions_for_api(setting_details).items()))
        return EnvironmentSettingsReponse(settings=settings, definition=setting_definitions)

    @handle(methods_v2.environment_settings_set, env="tid", key="id")
    async def environment_settings_set(self, env: data.Environment, key: str, value: EnvSettingType) -> ReturnValue[None]:
        if env.settings.is_protected(key):
            raise Forbidden(
                f"Cannot update environment setting {key} because it's protected"
                f" (reason={env.settings.get_protected_by_description(key)})."
            )
        try:
            original_env = env.to_dto()
            await env.set(key, value)
            warnings = await self._setting_change(env, key)
            result: ReturnValue[None] = ReturnValue(response=None)
            if warnings:
                result.add_warnings(warnings)
            await self.notify_listeners(environmentlistener.EnvironmentAction.updated, env.to_dto(), original_env)
            return result
        except KeyError:
            raise NotFound()
        except ValueError:
            raise ServerError("Invalid value")

    @handle(methods_v2.environment_setting_get, env="tid", key="id")
    async def environment_setting_get(self, env: data.Environment, key: str) -> EnvironmentSettingsReponse:
        try:
            value = await env.get(key)
            setting_definitions = data.Environment.get_setting_definitions_for_api(env.settings.get_all())
            return EnvironmentSettingsReponse(
                settings={key: value},
                definition=setting_definitions,
            )
        except KeyError:
            raise NotFound()

    @handle(methods_v2.environment_setting_delete, env="tid", key="id")
    async def environment_setting_delete(self, env: data.Environment, key: str) -> ReturnValue[None]:
        if env.settings.is_protected(key):
            raise Forbidden(
                f"Cannot delete environment setting {key} because it's protected"
                f" (reason={env.settings.get_protected_by_description(key)})."
            )
        try:
            original_env = env.to_dto()
            await env.unset(key)
            warnings = await self._setting_change(env, key)
            result: ReturnValue[None] = ReturnValue(response=None)
            if warnings:
                result.add_warnings(warnings)
            await self.notify_listeners(environmentlistener.EnvironmentAction.updated, env.to_dto(), original_env)
            return result
        except KeyError:
            raise NotFound()

    @handle(methods_v2.protected_environment_settings_set_batch, env="tid")
    async def protected_environment_settings_set_batch(
        self, env: data.Environment, settings: dict[str, EnvSettingType], protected_by: ProtectedBy
    ) -> None:
        await env.set_protected_environment_settings(protected_settings=settings, protected_by=protected_by)

    def register_listener_for_multiple_actions(
        self, current_listener: environmentlistener.EnvironmentListener, actions: Set[environmentlistener.EnvironmentAction]
    ) -> None:
        """
            Should only be called during pre-start
        :param current_listener: The listener to register
        :param actions: type of actions the listener is interested in
        """
        for action in actions:
            self.register_listener(current_listener, action)

    def register_listener(
        self, current_listener: environmentlistener.EnvironmentListener, action: environmentlistener.EnvironmentAction
    ) -> None:
        """
            Should only be called during pre-start
        :param current_listener: The listener to register
        :param action: type of action the listener is interested in
        """
        self.listeners[action].append(current_listener)

    def remove_listener(
        self, action: environmentlistener.EnvironmentAction, current_listener: environmentlistener.EnvironmentListener
    ) -> None:
        self.listeners[action].remove(current_listener)

    async def _delete_environment_dir(self, environment_id: uuid.UUID) -> None:
        """
        Deletes an environment from the server's state_dir directory. This method should be called after
        notify_listeners() to ensure that the listeners are notified.

        :param environment_id: The uuid of the environment to remove from the state directory.

        :raises ServerError: When a file or directory has been created by a user different than the
        one running the Inmanta server inside the environment directory marked for removal.
        """
        state_dir = config.state_dir.get()
        environment_dir = os.path.join(state_dir, "server", str(environment_id))

        if os.path.exists(environment_dir):
            loop = asyncio.get_running_loop()
            try:
                # This call might fail when someone manually creates a directory or file that is owned
                # by another user than the user running the inmanta server.
                await loop.run_in_executor(
                    self.thread_pool,
                    shutil.rmtree,
                    environment_dir,
                )
            except PermissionError:
                raise ServerError(
                    f"Environment {environment_id} cannot be deleted because it contains files owned"
                    " by a different user than the one running the Inmanta server."
                )

    async def notify_listeners(
        self,
        action: environmentlistener.EnvironmentAction,
        updated_env: Environment,
        original_env: Optional[Environment] = None,
    ) -> None:
        for current_listener in self.listeners[action]:
            try:
                if action == environmentlistener.EnvironmentAction.created:
                    await current_listener.environment_action_created(updated_env)
                if action == environmentlistener.EnvironmentAction.deleted:
                    await current_listener.environment_action_deleted(updated_env)
                if action == environmentlistener.EnvironmentAction.cleared:
                    await current_listener.environment_action_cleared(updated_env)
                if action == environmentlistener.EnvironmentAction.updated and original_env:
                    await current_listener.environment_action_updated(updated_env, original_env)
            except Exception:
                LOGGER.warning("Notifying listener of %s failed with the following exception", action.value, exc_info=True)

    async def register_setting(self, setting: Setting) -> None:
        """
        Should only be called during pre-start
        Adds a new setting to the environments from outside inmanta-core.
        As example, inmanta-lsm can use this method to add settings that are only
        relevant for inmanta-lsm but that are needed in the environment.
        :param setting: the setting that should be added to the existing settings
        """
        warnings.warn(
            "Registering environment settings via the inmanta.server.services.environmentservice.register_setting endpoint "
            "is deprecated. Environment settings defined by an extension should be advertised via the "
            "register_environment_settings method of the inmanta_ext.<extension_name>.extension.py file of an extension.",
            category=DeprecationWarning,
        )
        data.Environment.register_setting(setting)
