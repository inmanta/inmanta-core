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

import pathlib
import re
from typing import ClassVar, Self

from pydantic import ConfigDict, field_validator, model_validator

from inmanta import const
from inmanta.dto.agent import AgentName
from inmanta.types import BaseModel as BaseModel
from packaging.utils import canonicalize_name


class ModuleFileMetadata(BaseModel):
    """
    Metadata of a file of an inmanta module, without its content: a python file or a packaging file (setup.cfg,
    pyproject.toml).

    :param path: the path of the file in its module's python package tree, in posix form, e.g. inmanta_plugins/mod/x.py
        or setup.cfg.
    :param hash_value: hash of the content of the file
    """

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)
    path: str
    hash_value: str

    def sort_key(self) -> tuple[str, str]:
        """Stable ordering key covering the full identity of this metadata."""
        return (self.path, self.hash_value)

    def is_python_source(self) -> bool:
        """Whether this file is a python file, i.e. one that defines a python module."""
        return pathlib.PurePosixPath(self.path).suffix in (".py", ".pyc")


class ModuleSourceMetadata(ModuleFileMetadata):
    """
    Metadata of a python file of an inmanta module, without its content.

    :param path: the path of the file in its module's python package tree, in posix form. It determines the python
        module the file defines:
          - inmanta_plugins/mod/x.py defines the module inmanta_plugins.mod.x;
          - inmanta_plugins/mod/x/__init__.py defines the package inmanta_plugins.mod.x;
          - a .pyc file holds byte code.
    :param hash_value: hash of the content of the file
    """

    @property
    def name(self) -> str:
        """
        The fully qualified name of the python module this file defines, e.g. inmanta_plugins.mod.x.

        It is the path without its extension and without a trailing __init__ (which defines the package of its
        directory), with `/` replaced by `.`. Two files can have the same name: inmanta_plugins/mod/x.py and
        inmanta_plugins/mod/x/__init__.py both define inmanta_plugins.mod.x. Only the path identifies a file.

        The agent only uses it for the code it installs on disk rather than in its venv (see the
        legacy_on_disk_module_sources of ExecutorBlueprint), to lay that code out and to import it. A module it installs in
        its venv is rebuilt from the paths of its files instead. It can be dropped together with that compatibility layer
        in iso11 (#10592).
        """
        parts: tuple[str, ...] = pathlib.PurePosixPath(self.path).with_suffix("").parts
        if parts[-1] == "__init__":
            parts = parts[:-1]
        return ".".join(parts)

    @property
    def is_byte_code(self) -> bool:
        """Whether this file holds python byte code rather than python source."""
        return self.path.endswith(".pyc")

    def get_inmanta_module_name(self) -> str:
        return self.name.split(".")[1]


class ModuleSource(BaseModel):
    """
    This class represents a python module (file metadata + the source itself).

    :param metadata: metadata describing the python module (path, content hash).
    :param source: the content of the file.
    """

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)
    metadata: ModuleSourceMetadata
    source: bytes

    def get_inmanta_module_name(self) -> str:
        return self.metadata.get_inmanta_module_name()

    def get_fq_module_name(self) -> str:
        return self.metadata.name


type InmantaModuleName = str
type InmantaModuleVersion = str
type LoadOnAgents = set[AgentName]

# A valid extra name, as defined for distribution names by PEP 508
VALID_EXTRA_NAME: re.Pattern[str] = re.compile(r"[A-Z0-9]|[A-Z0-9][A-Z0-9._-]*[A-Z0-9]", re.IGNORECASE | re.ASCII)


class InmantaModule(BaseModel):
    """
    This class represents an Inmanta module during code upload.

    :param name: Name of this inmanta module. e.g. std
    :param version: Version of this inmanta module. For editable install modules, this is a hash that is
        computed using the paths and hashes of the files in this module, its packaging files included.
        For packaged install modules, this is the plain pep 440 version to install e.g. "1.0.5".
    :param files_in_module: The files of this inmanta module, if it is installed in editable mode in the compiler venv:
        its python files and its packaging files (setup.cfg and pyproject.toml). The agent needs them to rebuild the
        module as a python package. None if the module is installed as a package: the agent then installs it with pip
        and finds its files in its venv.
    :param load_module_on_agents: List of agents on which we will attempt to load this inmanta module. The agents on which
        the module is installed are derived from this list by the server: an editable install module is installed on every
        agent of the model version, because it can only reach an agent through its transported source, while a package
        install module is only installed on the agents that load it. Every agent pins a package install module to its
        version, also when no agent loads it, because pip may install it as a dependency of another module.
    :param editable_install: Whether this inmanta module was installed in editable mode in the compiler venv.
    :param extras: The extras that the project selects for this inmanta module, e.g. `feature` in
        `inmanta-module-mymod[feature]`. The agents install them along with the module. They belong to the model version,
        not to the module version: two model versions may use the same module version with different extras. Only valid
        extra names are accepted, because the agents put them in a pip requirement. Normalized and sorted.
    """

    name: InmantaModuleName
    version: InmantaModuleVersion
    files_in_module: list[ModuleFileMetadata] | None
    load_module_on_agents: list[AgentName]
    editable_install: bool
    extras: list[str] = []

    @field_validator("extras")
    @classmethod
    def normalize_extras(cls, extras: list[str]) -> list[str]:
        invalid: list[str] = [extra for extra in extras if not VALID_EXTRA_NAME.fullmatch(extra)]
        if invalid:
            raise ValueError(f"Invalid extra name(s): {', '.join(repr(extra) for extra in invalid)}")
        return sorted({canonicalize_name(extra) for extra in extras})

    @model_validator(mode="after")
    def files_match_install_mode(self) -> Self:
        """
        Check that this module carries the files its install mode needs: an editable module carries its files, its
        setup.cfg and pyproject.toml included, and a package module carries none. An export that the agent can't install
        is then rejected when it is registered, instead of failing on every agent.
        """
        if self.editable_install:
            packaging_files: set[str] = {const.SETUP_CFG_FILE, const.PYPROJECT_TOML_FILE}
            if self.files_in_module is None or not packaging_files <= {file.path for file in self.files_in_module}:
                raise ValueError(
                    f"The editable installed inmanta module {self.name} has to carry its files, its {const.SETUP_CFG_FILE}"
                    f" and {const.PYPROJECT_TOML_FILE} included: the agent rebuilds it from them."
                )
        elif self.files_in_module is not None:
            raise ValueError(
                f"The package installed inmanta module {self.name} can not carry files: the agent installs it from the"
                " package index."
            )
        return self
