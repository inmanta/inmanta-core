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

import itertools
import logging
import sys
import uuid

import inmanta.data.sqlalchemy as models
from inmanta import data
from inmanta.agent import executor
from inmanta.agent.executor import EditableModuleInstall, InmantaModuleInstallSpec
from inmanta.dto.code import ModuleFileMetadata, ModuleSource, ModuleSourceMetadata
from inmanta.dto.install import LEGACY_PIP_DEFAULT, PipConfig
from inmanta.util import get_python_package_name_for
from inmanta.util.async_lru import async_lru_cache
from sqlalchemy import and_, or_, select

LOGGER = logging.getLogger(__name__)


class CouldNotResolveCode(Exception):

    def __init__(self, agent_name: str, version: int) -> None:
        self.msg = f"Failed to get source code for agent `{agent_name}` on version {version}."
        super().__init__(self.msg)


class CodeManager:
    """
    Helper responsible for translating resource versions into code

    Caches heavily
    """

    @async_lru_cache(maxsize=1024)
    async def get_code(self, environment: uuid.UUID, model_version: int, agent_name: str) -> list[InmantaModuleInstallSpec]:
        """
        Get the list of installation specifications (i.e. pip config, python package dependencies,
        Inmanta modules sources) required to deploy resources on a given agent for a given configuration
        model version.

        The constraints of each specification are the constraints of the project, plus a pin of every package install module
        of the model version to its version.

        :return: list of InmantaModuleInstallSpec for this agent and this model version.
        """
        module_install_specs = []

        modules_for_agent = (
            select(
                models.ConfigurationModelModules.inmanta_module_name,
                models.ConfigurationModelModules.inmanta_module_version,
                models.ConfigurationModelModules.extras,
                models.InmantaModule.requirements,
                models.InmantaModule.editable_install,
                models.ModuleFiles.path,
                models.ModuleFiles.file_content_hash,
                models.File.content.label("source_file_content"),
                models.AgentModules.agent_name.label("load_on_agent"),
                models.Configurationmodel.pip_config,
                models.Configurationmodel.project_constraints,
            )
            .join(
                models.InmantaModule,
                and_(
                    models.ConfigurationModelModules.inmanta_module_name == models.InmantaModule.name,
                    models.ConfigurationModelModules.inmanta_module_version == models.InmantaModule.version,
                    models.ConfigurationModelModules.environment == models.InmantaModule.environment,
                ),
            )
            .outerjoin(
                models.ModuleFiles,
                and_(
                    models.InmantaModule.name == models.ModuleFiles.inmanta_module_name,
                    models.InmantaModule.version == models.ModuleFiles.inmanta_module_version,
                    models.InmantaModule.environment == models.ModuleFiles.environment,
                ),
            )
            .outerjoin(
                models.File,
                models.ModuleFiles.file_content_hash == models.File.content_hash,
            )
            # A module is registered here only for the agents that load it, so this join tells whether this agent does.
            .outerjoin(
                models.AgentModules,
                and_(
                    models.ConfigurationModelModules.environment == models.AgentModules.environment,
                    models.ConfigurationModelModules.cm_version == models.AgentModules.cm_version,
                    models.ConfigurationModelModules.inmanta_module_name == models.AgentModules.inmanta_module_name,
                    models.AgentModules.agent_name == agent_name,
                ),
            )
            .join(
                models.Configurationmodel,
                and_(
                    models.ConfigurationModelModules.cm_version == models.Configurationmodel.version,
                    models.ConfigurationModelModules.environment == models.Configurationmodel.environment,
                ),
            )
            .where(
                models.ConfigurationModelModules.environment == environment,
                models.ConfigurationModelModules.cm_version == model_version,
                # This agent installs the modules it loads. On top of those, it installs every editable install
                # module of this model version: the transported source of such a module is the only way it can reach
                # an agent, and the handler of another module may import it. Each of them is part of the venv identity,
                # so a change to any editable module yields a new venv on every agent. Narrowing this down to the modules
                # that another module's handler imports would need that import graph, which the exporter doesn't record.
                or_(models.InmantaModule.editable_install.is_(True), models.AgentModules.agent_name.is_not(None)),
            )
            .order_by(models.ConfigurationModelModules.inmanta_module_name)
        )

        # Every package install module of this model version is pinned to its version, also the ones this agent doesn't
        # install: pip may still pull one in as a dependency of a module it installs. Each pin is part of the venv identity,
        # so a new version of any package install module yields a new venv on every agent. Narrowing the pins down to the
        # modules that pip may pull in on this agent would need the dependency graph of the modules, which the exporter
        # doesn't record. Editable install modules are left out: they are installed from their transported source, and
        # their version is not a pep 440 version.
        package_modules_for_version = (
            select(
                models.ConfigurationModelModules.inmanta_module_name,
                models.ConfigurationModelModules.inmanta_module_version,
            )
            .join(
                models.InmantaModule,
                and_(
                    models.ConfigurationModelModules.inmanta_module_name == models.InmantaModule.name,
                    models.ConfigurationModelModules.inmanta_module_version == models.InmantaModule.version,
                    models.ConfigurationModelModules.environment == models.InmantaModule.environment,
                ),
            )
            .where(
                models.ConfigurationModelModules.environment == environment,
                models.ConfigurationModelModules.cm_version == model_version,
                models.InmantaModule.editable_install.is_(False),
            )
            .order_by(models.ConfigurationModelModules.inmanta_module_name)
        )

        async with data.get_session() as session:
            module_pins: list[str] = [
                f"{get_python_package_name_for(row.inmanta_module_name)}=={row.inmanta_module_version}"
                for row in (await session.execute(package_modules_for_version)).all()
            ]
            result = await session.execute(modules_for_agent)
            for module_name, rows in itertools.groupby(result.all(), key=lambda r: r.inmanta_module_name):
                rows_list = list(rows)
                assert rows_list

                first_row = rows_list[0]
                _pip_config = first_row.pip_config
                for row in rows_list:
                    # The following attributes should be consistent across all modules in this version
                    assert row.inmanta_module_version == first_row.inmanta_module_version
                    assert row.extras == first_row.extras
                    assert row.pip_config == _pip_config
                    assert row.requirements == first_row.requirements
                    assert row.project_constraints == first_row.project_constraints
                    assert row.editable_install == first_row.editable_install
                    assert row.load_on_agent == first_row.load_on_agent

                pip_config = LEGACY_PIP_DEFAULT if _pip_config is None else PipConfig(**_pip_config)
                constraints: list[str] = [first_row.project_constraints] if first_row.project_constraints else []
                constraints.extend(module_pins)

                editable_install: bool | None = first_row.editable_install

                # The files of this module, as (path, content hash, content), for the install modes that transport them.
                # There are none for a package install module, which the outer join yields a single row without a file for.
                files: list[tuple[str, str, bytes]] = [
                    (row.path, row.file_content_hash, row.source_file_content) for row in rows_list if row.path is not None
                ]

                requirements: list[str] = []
                legacy_on_disk_module_sources: list[ModuleSource] = []
                editable_modules: list[EditableModuleInstall] = []

                if editable_install is None:
                    # Exported by an iso<10 orchestrator, which didn't record the install mode, or an editable module that
                    # was registered without a setup.cfg or a pyproject.toml (see migration v202610160). Install its python
                    # files on disk, together with the python requirements stored for the module. The packaging file it
                    # may carry is left out. Can be dropped in iso11 (#10592).
                    legacy_on_disk_module_sources = [
                        ModuleSource(metadata=ModuleSourceMetadata(path=path, hash_value=hash_value), source=content)
                        for path, hash_value, content in files
                        if ModuleFileMetadata(path=path, hash_value=hash_value).is_python_source()
                    ]
                    requirements = list(first_row.requirements)
                elif editable_install:
                    # pip resolves the module's requirements from its setup.cfg, which the API makes mandatory for an
                    # editable module.
                    editable_modules = [
                        EditableModuleInstall(
                            name=module_name,
                            version=first_row.inmanta_module_version,
                            files=[(path, content) for path, _, content in files],
                            extras=first_row.extras,
                        )
                    ]
                else:
                    # The agent installs this module with pip, which resolves its requirements, including what its extras
                    # require. Its python files are not transported: they are discovered in the venv of the executor when
                    # the module is loaded.
                    extras: str = f"[{','.join(first_row.extras)}]" if first_row.extras else ""
                    requirements = [f"{get_python_package_name_for(module_name)}{extras}=={first_row.inmanta_module_version}"]

                module_install_specs.append(
                    InmantaModuleInstallSpec(
                        module_name=module_name,
                        module_version=first_row.inmanta_module_version,
                        blueprint=executor.ExecutorBlueprint(
                            pip_config=pip_config,
                            requirements=requirements,
                            # This module is only loaded on the agents it was registered for. An agent may have to
                            # install a module it doesn't load: another module's handler may import it. A model version
                            # that was exported by an iso<10 orchestrator registered every agent that installs a module,
                            # so such a version keeps loading everything it transports.
                            inmanta_modules_to_load=[module_name] if first_row.load_on_agent is not None else [],
                            python_version=sys.version_info[:2],
                            environment_id=environment,
                            constraints="\n".join(constraints) if constraints else None,
                            editable_modules=editable_modules,
                            legacy_on_disk_module_sources=legacy_on_disk_module_sources,
                        ),
                    )
                )

        if not module_install_specs:
            raise CouldNotResolveCode(agent_name, model_version)
        return module_install_specs
