"""
Copyright 2026 Inmanta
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

import dataclasses
import uuid
from collections.abc import Mapping
from typing import Optional, Sequence

import asyncpg

from inmanta.db.models import AgentModules, ConfigurationModelModules, InmantaModule, ModuleFiles
from inmanta.dto.code import InmantaModule as InmantaModuleDTO
from inmanta.dto.code import InmantaModuleName, InmantaModuleVersion, LoadOnAgents

# Subquery selecting the inmanta modules of one environment ($1) that no model version uses any more. A module version
# is shared by every model version that uses it, so it can only be deleted along with the last one.
# configurationmodel_modules is the only table that references inmanta_module with ON DELETE RESTRICT, which makes
# deleting what this returns safe.
_UNUSED_INMANTA_MODULES = """
    SELECT unused_module.environment, unused_module.name, unused_module.version
    FROM public.inmanta_module AS unused_module
    WHERE unused_module.environment=$1
    AND NOT EXISTS (
        SELECT 1
        FROM public.configurationmodel_modules AS cm_module
        WHERE cm_module.environment=unused_module.environment
        AND cm_module.inmanta_module_name=unused_module.name
        AND cm_module.inmanta_module_version=unused_module.version
    )
"""


@dataclasses.dataclass(frozen=True, kw_only=True)
class ModulePin:
    """
    The version and extras of an inmanta module that a model version uses.

    :param version: The version of the module.
    :param extras: The extras of the module that get installed along with it, sorted.
    """

    version: InmantaModuleVersion
    extras: Sequence[str]


class CodeRepository:
    """
    Data access for the code registration tables: inmanta_module, module_files, configurationmodel_modules and
    agent_modules. Runs its statements on a caller-provided asyncpg connection, so that they take part in the
    transaction of the caller.

    Registering the code of a model version takes three phases, in this order: register_modules,
    register_modules_for_version and register_modules_for_agents.
    """

    def __init__(self, connection: asyncpg.Connection) -> None:
        self.connection = connection

    async def register_modules(self, environment: uuid.UUID, modules: Mapping[InmantaModuleName, InmantaModuleDTO]) -> None:
        """
        This is the first phase of code registration:
        For all provided modules, this method will write to the database:
            For a module whose code has to be transported (i.e. an editable v2 or a legacy v1):
                - the version being registered for this module. (This is a hash derived from
                    the path and content of the files in this module)
                - which files belong to this module for this version.
            For a module that will be installed via pip on the agent:
                - the pep 440 version
                - (no files, we fully delegate to pip and the agent will discover the files in its venv)

        Any attempt to register a module or file again is silently ignored.

        :param environment: The environment for which to register inmanta modules.
        :param modules: Map of module name to inmanta module data.
        """

        insert_modules_query = f"""
            INSERT INTO {InmantaModule.__tablename__}(
                name,
                version,
                environment,
                editable_install
            ) VALUES(
                $1,
                $2,
                $3,
                $4
            )
            ON CONFLICT DO NOTHING;
        """

        insert_files_query = f"""
            INSERT INTO {ModuleFiles.__tablename__}(
                inmanta_module_name,
                inmanta_module_version,
                environment,
                file_content_hash,
                path
            ) VALUES(
                $1,
                $2,
                $3,
                $4,
                $5
            )
            ON CONFLICT DO NOTHING;
        """
        async with self.connection.transaction():
            await self.connection.executemany(
                insert_modules_query,
                [
                    (
                        inmanta_module_name,
                        inmanta_module_data.version,
                        environment,
                        inmanta_module_data.editable_install,
                    )
                    for inmanta_module_name, inmanta_module_data in modules.items()
                ],
            )
            await self.connection.executemany(
                insert_files_query,
                [
                    (
                        inmanta_module_name,
                        inmanta_module_data.version,
                        environment,
                        file.hash_value,
                        file.path,
                    )
                    # A package installed module has no files to register: the agent installs it with pip
                    for inmanta_module_name, inmanta_module_data in modules.items()
                    if inmanta_module_data.files_in_module is not None
                    for file in inmanta_module_data.files_in_module
                ],
            )

    async def register_modules_for_version(
        self,
        model_version: int,
        environment: uuid.UUID,
        modules: Mapping[InmantaModuleName, InmantaModuleDTO],
        base_version: Optional[int],
    ) -> None:
        """
        This is phase 2 of code registration, expected to be called after register_modules.

        For a given model version, pin the version and extras of each inmanta module it uses.

        :param model_version: The model version for which to pin the modules.
        :param environment: The environment for which to pin the modules.
        :param modules: The inmanta modules used by this model version, keyed by name.
        :param base_version: For a partial compile, the model version this one is based on. Its pinned modules, version
            and extras, are carried forward, except for the modules in `modules`: the current export takes precedence,
            so a module it registers at another version is used at that version by this whole model version.
        """
        table = ConfigurationModelModules.__tablename__
        query = f"""
            INSERT INTO {table}(
                cm_version,
                environment,
                inmanta_module_name,
                inmanta_module_version,
                extras
            ) VALUES(
                $1,
                $2,
                $3,
                $4,
                $5
            );
        """
        carry_forward_query = f"""
            INSERT INTO {table}(
                cm_version,
                environment,
                inmanta_module_name,
                inmanta_module_version,
                extras
            )
            SELECT $1, environment, inmanta_module_name, inmanta_module_version, extras
            FROM {table}
            WHERE cm_version=$2 AND environment=$3
            ON CONFLICT DO NOTHING;
        """
        async with self.connection.transaction():
            await self.connection.executemany(
                query,
                [
                    (model_version, environment, inmanta_module_name, module.version, module.extras)
                    for inmanta_module_name, module in modules.items()
                ],
            )
            if base_version is not None:
                # Copy forward all module versions from base_version, except for versions that were updated
                # in the current export.
                await self.connection.execute(carry_forward_query, model_version, base_version, environment)

    async def register_modules_for_agents(
        self,
        model_version: int,
        environment: uuid.UUID,
        load_on_agents: Mapping[InmantaModuleName, LoadOnAgents],
        base_version: Optional[int],
    ) -> None:
        """
        This is phase 3 of code registration, expected to be called after register_modules_for_version, which pins
        every module this method registers an agent for.

        For a given model version, register which agents load which modules.

        :param model_version: The model version for which to register the load registrations.
        :param environment: The environment for which to register the load registrations.
        :param load_on_agents: Maps inmanta module names to the set of agents that load this module after
            installation for this model version.
        :param base_version: For a partial compile, the model version this one is based on. Its load registrations
            are carried forward, at the module versions that phase 2 pinned for this model version.
        """
        table = AgentModules.__tablename__
        query = f"""
            INSERT INTO {table}(
                cm_version,
                environment,
                agent_name,
                inmanta_module_name
            ) VALUES(
                $1,
                $2,
                $3,
                $4
            );
        """
        carry_forward_query = f"""
            INSERT INTO {table}(
                cm_version,
                environment,
                agent_name,
                inmanta_module_name
            )
            SELECT $1, environment, agent_name, inmanta_module_name
            FROM {table}
            WHERE cm_version=$2 AND environment=$3
            ON CONFLICT DO NOTHING;
        """
        async with self.connection.transaction():
            await self.connection.executemany(
                query,
                [
                    (model_version, environment, agent_name, inmanta_module_name)
                    for inmanta_module_name, agents in load_on_agents.items()
                    for agent_name in agents
                ],
            )
            if base_version is not None:
                await self.connection.execute(carry_forward_query, model_version, base_version, environment)

    async def get_module_pins(self, model_version: int, environment: uuid.UUID) -> dict[InmantaModuleName, ModulePin]:
        """
        Return the version and extras of each inmanta module that the given model version uses.
        """
        query = f"""
            SELECT inmanta_module_name, inmanta_module_version, extras
            FROM {ConfigurationModelModules.__tablename__}
            WHERE cm_version=$1 AND environment=$2
        """
        records = await self.connection.fetch(query, model_version, environment)
        result: dict[InmantaModuleName, ModulePin] = {}
        for record in records:
            extras = record["extras"]
            assert isinstance(extras, list)
            result[str(record["inmanta_module_name"])] = ModulePin(
                version=str(record["inmanta_module_version"]), extras=tuple(str(extra) for extra in extras)
            )
        return result

    async def delete_version(self, environment: uuid.UUID, model_version: int) -> None:
        """
        Delete what was registered for the given model version: which agents load which modules, then which modules
        the version uses. The modules themselves are shared between model versions, see delete_unused.
        """
        for table in (AgentModules.__tablename__, ConfigurationModelModules.__tablename__):
            await self.connection.execute(
                f"DELETE FROM {table} WHERE environment=$1 AND cm_version=$2", environment, model_version
            )

    async def delete_unused(self, environment: uuid.UUID) -> None:
        """
        Delete the inmanta modules of the given environment that no model version uses any more, and their files.
        Expected to be called after delete_version, as the last step of the cleanup of a model version.
        """
        # The files go first: a module still has to be there to be found unused.
        await self.connection.execute(
            f"""
            DELETE FROM {ModuleFiles.__tablename__}
            WHERE (environment, inmanta_module_name, inmanta_module_version) IN ({_UNUSED_INMANTA_MODULES})
            """,
            environment,
        )
        await self.connection.execute(
            f"""
            DELETE FROM {InmantaModule.__tablename__}
            WHERE (environment, name, version) IN ({_UNUSED_INMANTA_MODULES})
            """,
            environment,
        )

    async def delete_all(self, environment: uuid.UUID) -> None:
        """
        Delete all code registrations of the given environment. Does not rely on cascading deletes: the tables that
        refer to inmanta_module are emptied first.
        """
        for table in (
            AgentModules.__tablename__,
            ConfigurationModelModules.__tablename__,
            ModuleFiles.__tablename__,
            InmantaModule.__tablename__,
        ):
            await self.connection.execute(f"DELETE FROM {table} WHERE environment=$1", environment)
