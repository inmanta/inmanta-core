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

import subprocess
import sys
from collections.abc import Sequence

import pytest

# Packages a compile must not load. Each one was taken off the import path deliberately, and each is cheap to put back by
# accident, because a single module scope import anywhere in the reachable graph is enough.
#
# inmanta.data                the database access layer, which drags sqlalchemy and the DAO with it
# sqlalchemy                  only reachable through inmanta.data
# inmanta.agent.agent_new     the scheduler entry point, which reaches inmanta.data
# inmanta.server.bootloader   the server, which reaches inmanta.data through server.extensions
# strawberry                  a graphql annotation in inmanta/graphql/result.py used to pull this in
# cookiecutter                only used by the project and module scaffolding commands
# asyncpg                     the database driver, only needed by the server and the scheduler
FORBIDDEN_ON_COMPILE_PATH = (
    "inmanta.data",
    "sqlalchemy",
    "asyncpg",
    "inmanta.agent.agent_new",
    "inmanta.server.bootloader",
    "strawberry",
    "cookiecutter",
)


# Packages that importing the CLI entry point must not load on top of the ones above. An executor does load them, when it
# creates its client.
#
# inmanta.protocol.methods      the API method definitions, only needed once a client is created
# inmanta.protocol.methods_v2   same, and it drags the graphql library with it
# graphql                       only reachable through inmanta.protocol.methods_v2
FORBIDDEN_ON_CLI_IMPORT = (
    "inmanta.protocol.methods",
    "inmanta.protocol.methods_v2",
    "graphql",
)


def forbidden_modules_loaded_by(entry_point: str, forbidden: Sequence[str] = FORBIDDEN_ON_COMPILE_PATH) -> list[str]:
    """
    Import entry_point in a subprocess and return the forbidden packages that this loaded.

    Run in a subprocess, because by the time a test executes the pytest process has imported most of the code base.
    """
    result = subprocess.run(
        [sys.executable, "-c", f"import sys; import {entry_point}; print('\\n'.join(sys.modules))"],
        capture_output=True,
        text=True,
        check=True,
    )
    loaded: set[str] = set(result.stdout.split())
    assert entry_point in loaded, f"the subprocess did not import {entry_point}: {result.stderr}"
    return [package for package in forbidden if any(module == package or module.startswith(f"{package}.") for module in loaded)]


@pytest.mark.parametrize("entry_point", ["inmanta.app", "inmanta.agent.forking_executor"])
def test_entry_point_does_not_load_the_database_or_the_server(entry_point: str) -> None:
    """
    Importing the CLI entry point or the executor must not load the database access layer, the server or the scheduler.

    A compile and an executor need none of them, but they sit one module scope import away: the compiler imports the
    protocol layer for Context.get_client(), and the handler API for the Commander registry. Both used to reach
    inmanta.data.
    """
    found = forbidden_modules_loaded_by(entry_point)
    assert not found, (
        f"{', '.join(found)} is loaded by importing {entry_point}."
        " Something gained a module scope import of it; move that import into the function that needs it,"
        f" or under TYPE_CHECKING if it is only an annotation. See {__file__} for why each entry is listed."
    )


def test_cli_entry_point_does_not_load_the_api_methods() -> None:
    """
    Importing the CLI entry point must not load the API method definitions: a client loads them when it is created.
    """
    found = forbidden_modules_loaded_by("inmanta.app", FORBIDDEN_ON_CLI_IMPORT)
    assert not found, (
        f"{', '.join(found)} is loaded by importing inmanta.app."
        " Something gained a module scope import of it; move that import into the function that needs it."
    )


def test_client_loads_the_api_methods() -> None:
    """
    A client created in a process that only imported the CLI entry point can call the API methods of core.
    """
    script = (
        "import inmanta.app; from inmanta import protocol;"
        " client = protocol.Client('compiler');"
        " assert callable(client.get_param) and callable(client.environment_list);"
        " assert protocol.methods.get_param and protocol.methods_v2.environment_list"
    )
    subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True)
