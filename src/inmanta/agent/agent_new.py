"""
Copyright 2024 Inmanta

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
import datetime
import logging
import os
import uuid
from collections.abc import Sequence
from concurrent.futures.thread import ThreadPoolExecutor
from typing import Optional

import inmanta.server.config as opt
from inmanta import config, const, data, protocol
from inmanta.agent import config as cfg
from inmanta.agent import executor, forking_executor
from inmanta.agent.reporting import collect_report
from inmanta.const import AGENT_SCHEDULER_ID
from inmanta.deploy import scheduler
from inmanta.dto.scheduler import SchedulerStatusReport
from inmanta.dto.status import DataBaseReport
from inmanta.protocol import SessionEndpoint, methods, methods_v2
from inmanta.resources import Id
from inmanta.server.services.databaseservice import DatabaseMonitor
from inmanta.types import Apireturn, ResourceIdStr
from inmanta.util import ensure_directory_exist, join_threadpools

LOGGER = logging.getLogger("inmanta.scheduler")


class Agent(SessionEndpoint):
    """
    This is the new scheduler, adapted to the agent protocol

    It serves a single endpoint that allows communications with the scheduler
    """

    def __init__(
        self,
        environment: Optional[uuid.UUID | str] = None,
        token: str | None = None,
    ):
        """
        :param environment: environment id
        :param token: The token used to authenticate to the Inmanta server. If None,
                      the token will be used that is configured in the agent_rest_transport
                      section of the configuration.
        """
        if environment is None:
            environment = cfg.environment.get()

        if environment is None:
            raise Exception("The agent requires an environment to be set.")

        if isinstance(environment, str):
            environment = uuid.UUID(environment)

        super().__init__(
            name="agent",
            environment=environment,
            timeout=cfg.server_timeout.get(),
            reconnect_delay=cfg.agent_reconnect_delay.get(),
            token=token,
        )

        self.thread_pool = ThreadPoolExecutor(1, thread_name_prefix="mainpool")
        self._storage = self.check_storage()

        self.executor_manager: executor.ExecutorManager[executor.Executor] = self.create_executor_manager()
        assert self.session is not None
        self.scheduler = scheduler.ResourceScheduler(self._environment_id, self.executor_manager, self.session.get_client())

        self.working = False
        # Prevents that the start_working() and stop_working() methods execute concurrently.
        self._working_lock = asyncio.Lock()
        self._stopping = False
        self._client = self.session.get_client()
        self._db_monitor: DatabaseMonitor | None = None

    @property
    def sessionid(self) -> uuid.UUID:
        assert self._session
        return self._session.id

    async def start(self) -> None:
        self._db_monitor = DatabaseMonitor(
            data.get_connection_pool(),
            opt.db_name.get(),
            opt.db_host.get(),
        )
        self._db_monitor.start()

        await super().start()

    def create_executor_manager(self) -> executor.ExecutorManager[executor.Executor]:
        assert self._environment_id is not None
        return forking_executor.MPManager(
            self.thread_pool,
            self._environment_id,
            config.log_dir.get(),
            self._storage["executors"],
            LOGGER.level,
            cli_log=False,
        )

    async def stop(self) -> None:
        self._stopping = True
        await self.stop_working()
        if self._db_monitor:
            await self._db_monitor.stop()
        threadpools_to_join = [self.thread_pool]
        await self.executor_manager.join(threadpools_to_join, const.SHUTDOWN_GRACE_IOLOOP * 0.9)
        self.thread_pool.shutdown(wait=False)
        await join_threadpools(threadpools_to_join)
        await super().stop()

    async def start_working(self) -> None:
        """Start working, once we have a session"""
        async with self._working_lock:
            if self.working:
                return
            if self._stopping:
                LOGGER.warning(
                    "Ignoring start_working request on scheduler for environment %s, because scheduler is shutting down.",
                    self.environment,
                )
                return
            try:
                await self.executor_manager.start()
                await self.scheduler.start()
                self.working = True
            except Exception:
                await self._stop_working()
                raise
            else:
                LOGGER.info("Scheduler started for environment %s", self.environment)

    async def stop_working(self, timeout: float = 0.0) -> None:
        """Stop working, connection lost"""
        async with self._working_lock:
            if not self.working:
                return
            await self._stop_working(timeout=timeout)

    async def _stop_working(self, timeout: float = 0.0) -> None:
        """
        This method must execute under the self._working_lock.
        """
        self.working = False
        await self.scheduler.stop()
        await self.executor_manager.stop()
        await self.executor_manager.join([], timeout=timeout)
        await self.scheduler.join()
        LOGGER.info("Scheduler stopped for environment %s", self.environment)

    @protocol.handle(methods_v2.remove_executor_venvs)
    async def remove_executor_venvs(self) -> None:
        """
        Remove all the venvs used by the executors of this agent.
        """
        try:
            await data.Notification(
                environment=self._environment_id,
                created=datetime.datetime.now().astimezone(),
                title="Agent operations suspended",
                message="Agent operations are temporarily suspended because the user requested to remove the agent venvs.",
                severity=const.NotificationSeverity.info,
            ).insert()
            # Stop all deployments and stop all executors
            await self.scheduler.suspend_deployments(reason="removing all agent venvs")
            await self.executor_manager.stop_all_executors()
            # Remove venvs
            await self._remove_executor_venvs()
        except Exception as e:
            await data.Notification(
                environment=self._environment_id,
                created=datetime.datetime.now().astimezone(),
                title="Agent venv removal failed",
                message=f"Failed to remove agent venvs: {e}",
                severity=const.NotificationSeverity.error,
            ).insert()
        else:
            await data.Notification(
                environment=self._environment_id,
                created=datetime.datetime.now().astimezone(),
                title="Agent venv removal finished",
                message="The agent venvs were successfully removed. Resuming agent operations.",
                severity=const.NotificationSeverity.info,
            ).insert()
        finally:
            # Resume deployments again
            await self.scheduler.resume_deployments()

    async def _remove_executor_venvs(self) -> None:
        """
        This method was created to be able to monkeypatch it in testing.
        """
        environment_manager: executor.VirtualEnvironmentManager | None = self.executor_manager.get_environment_manager()
        if not environment_manager:
            raise Exception(
                "Calling the remove_executor_venvs endpoint while running against an ExecutorManager that doesn't have"
                " a VirtualEnvironmentManager. This can happen while running the test suite using"
                " the agent fixture. In that case all executors run in the same process as the server."
                " So there are no venvs to cleanup."
            )
        await environment_manager.remove_all_venvs()

    @protocol.handle(methods.set_state)
    async def set_state(self, agent: Optional[str], enabled: bool) -> Apireturn:
        if agent == AGENT_SCHEDULER_ID:
            if enabled:
                if self.working != enabled:
                    await self.start_working()
                else:
                    # Special case that the server considers us disconnected, but the Scheduler thinks we are still connected.
                    # In that case, the Scheduler may have missed some event, therefore, we need to refresh everything
                    # (Scheduler side) to make sure we are up to date when the server considers that the Scheduler
                    # is back online
                    await self.scheduler.read_version()
                    await self.scheduler.refresh_all_agent_states_from_db()
            else:
                # We want the request to not end in a 500 error:
                # if the scheduler is being shut down, it cannot respond to the request
                await self.stop_working(timeout=const.EXECUTOR_GRACE_HARD)

            return 200, "Scheduler has been notified!"
        else:
            if agent is None:
                await self.scheduler.refresh_all_agent_states_from_db()
                return 200, "All agents have been notified!"
            else:
                await self.scheduler.refresh_agent_state_from_db(name=agent)
                return 200, f"Agent `{agent}` has been notified!"

    async def on_reconnect(self) -> None:
        await super().on_reconnect()
        result = await self._client.get_state(tid=self._environment_id, agent=AGENT_SCHEDULER_ID)
        if result.code == 200 and result.result is not None:
            state = result.result
            # The server wraps the response in a "data" envelope
            if "data" in state and isinstance(state["data"], dict):
                state = state["data"]
            if "enabled" in state and isinstance(state["enabled"], bool):
                if state["enabled"]:
                    await self.start_working()
                else:
                    assert not self.working
            else:
                LOGGER.warning("Server reported invalid state %s", repr(state))
        else:
            LOGGER.warning("could not get state from the server")

    async def on_disconnect(self) -> None:
        await super().on_disconnect()
        LOGGER.warning("Connection to server lost, stopping scheduler in environment %s", self.environment)
        await self.stop_working()

    @protocol.handle(methods.trigger, env="tid", agent="id")
    async def trigger_update(
        self, env: uuid.UUID, agent: None | str, incremental_deploy: bool, resources: Sequence[ResourceIdStr] | None = None
    ) -> Apireturn:
        """
        Trigger an update for a specific agent, or for ALL agents in the environment when <agent> param is None.
        When <resources> is given, only those resources are considered (intersected with the agent filter).
        """
        if agent == const.AGENT_SCHEDULER_ID:
            agent = None

        if agent is None:
            agent_id = "All agents"
        else:
            agent_id = f"Agent {agent}"

        # slightly inaccurate in case the resources list contains resources that don't exist (on the given agent),
        # but we want to keep the log line concise.
        nb_resources: str = str(len(resources)) if resources is not None else "all"

        if incremental_deploy:
            LOGGER.info("%s got a trigger to run deploy for %s resources in environment %s", agent_id, nb_resources, env)
            await self.scheduler.deploy(reason="user requested a deploy", agent=agent, resources=resources)
        else:
            LOGGER.info("%s got a trigger to run repair for %s resources in environment %s", agent_id, nb_resources, env)
            await self.scheduler.repair(reason="user requested a repair", agent=agent, resources=resources)
        return 200

    @protocol.handle(methods.trigger_read_version, env="tid", agent="id")
    async def read_version(self, env: uuid.UUID) -> Apireturn:
        """
        Send a notification to the scheduler that a new version has been released
        """
        assert env == self.environment
        await self.scheduler.read_version()
        return 200

    @protocol.handle(methods.do_dryrun, env="tid", dry_run_id="id")
    async def run_dryrun(
        self,
        env: uuid.UUID,
        dry_run_id: uuid.UUID,
        agent: str,
        version: int,
        resources: Sequence[ResourceIdStr] | None = None,
    ) -> Apireturn:
        """
        Run a dryrun of the given version. When <resources> is given, only those resources are considered.

        Undefined resources and the resources of paused agents are not dry-run.
        The scheduler saves their diff status and skips them.
        """
        assert env == self.environment
        assert agent == AGENT_SCHEDULER_ID

        # slightly inaccurate in case the resources list contains resources that are not part of the given version,
        # but we want to keep the log line concise.
        nb_resources: str = str(len(resources)) if resources is not None else "all"

        LOGGER.info(
            "Agent %s got a trigger to run dryrun %s for %s resources in version %s in environment %s",
            agent,
            dry_run_id,
            nb_resources,
            version,
            env,
        )

        await self.scheduler.dryrun(dry_run_id, version=version, resources=resources)
        return 200

    @protocol.handle(methods.get_parameter, env="tid")
    async def get_facts(self, env: uuid.UUID, agent: str, resource_id: ResourceIdStr) -> Apireturn:
        assert env == self.environment
        assert agent == AGENT_SCHEDULER_ID
        LOGGER.info("Agent %s got a trigger to run get_facts for resource %s in environment %s", agent, resource_id, env)
        id = Id.parse_id(resource_id)
        await self.scheduler.get_facts(id)
        return 200

    @protocol.handle(methods.get_status)
    async def get_status(self) -> Apireturn:
        return 200, collect_report(self)

    @protocol.handle(methods_v2.trigger_get_status, env="tid")
    async def get_scheduler_resource_state(self, env: data.Environment) -> SchedulerStatusReport:
        assert env.id == self.environment
        report = await self.scheduler.get_resource_state()
        return report

    @protocol.handle(methods_v2.notify_timer_update, env="tid")
    async def notify_timer_update(self, env: data.Environment) -> None:
        assert env == self.environment
        await self.scheduler.load_timer_settings()

    @protocol.handle(methods_v2.get_db_status)
    async def get_db_status(self) -> DataBaseReport:
        if self._db_monitor is None:
            return DataBaseReport(
                connected=False,
                database="",
                host="",
                max_pool=0,
                free_pool=0,
                open_connections=0,
                free_connections=0,
                pool_exhaustion_time=0,
            )
        return await self._db_monitor.get_status()

    def check_storage(self) -> dict[str, str]:
        """
        Check if the server storage is configured and ready to use. Ultimately, this is
        what the layout on disk will look like:

            /var/lib/inmanta/
                ├─ server
                    ├─ env_uuid
                        ├─ executors/
                        │   ├─ venvs/
                        │   │   ├─ venv_blueprint_hash_1/
                        │   │   ├─ venv_blueprint_hash_2/
                        │   │   ├─ ...
                        │   │
                        │   ├─ code/
                        │       ├─ executor_blueprint_hash_1/
                        │       ├─ executor_blueprint_hash_2/
                        │       ├─ ...
                        │
                        ├─ compiler/
                        │
                        ├─ scheduler.cfg

        """

        state_dir = config.state_dir.get()
        if not os.path.exists(state_dir):
            os.mkdir(state_dir)

        dir_map = {
            "executors": ensure_directory_exist(state_dir, "executors"),
        }
        return dir_map
