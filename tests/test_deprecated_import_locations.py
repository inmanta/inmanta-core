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

import ast
import importlib
import importlib.util
import subprocess
import sys

import pytest


def moved_names(module: str) -> list[tuple[str, str]]:
    """
    Returns the names a module declares as moved, each with its new module, read from the imports it keeps for type checkers.
    """
    spec = importlib.util.find_spec(module)
    assert spec is not None and spec.origin is not None
    with open(spec.origin) as fh:
        tree = ast.parse(fh.read())
    return [
        (alias.name, node.module)
        for statement in tree.body
        if isinstance(statement, ast.If) and isinstance(statement.test, ast.Name) and statement.test.id == "TYPE_CHECKING"
        for node in statement.body
        if isinstance(node, ast.ImportFrom) and node.module is not None
        for alias in node.names
        if alias.asname == alias.name
    ]


@pytest.mark.parametrize(
    "old_module, count",
    [
        ("inmanta.agent", 1),
        ("inmanta.agent.agent", 2),
        ("inmanta.data", 2),
        ("inmanta.data.model", 84),
        ("inmanta.deploy.state", 6),
        ("inmanta.execute.proxy", 2),
        ("inmanta.plugins", 1),
        ("inmanta.server.services.environmentservice", 2),
    ],
)
def test_moved_name(old_module: str, count: int) -> None:
    """
    Every moved name still resolves from its old location, with a deprecation warning that points at the import.
    """
    names = moved_names(old_module)
    assert len(names) == count
    old = importlib.import_module(old_module)
    for name, new_module in names:
        with pytest.warns(
            DeprecationWarning, match=f"Importing {name} from {old_module} is deprecated.*{new_module}"
        ) as record:
            value = getattr(old, name)
        assert value is getattr(importlib.import_module(new_module), name)
        assert record[0].filename == __file__


@pytest.mark.parametrize(
    "old_module, new_module, name",
    [
        ("inmanta.server.compilerservice", "inmanta.server.services.compilerservice", "CompilerService"),
        ("inmanta.data.sqlalchemy", "inmanta.db.models", "Environment"),
    ],
)
def test_moved_module(old_module: str, new_module: str, name: str) -> None:
    """
    A module that moved as a whole still resolves its public names, with a deprecation warning.
    """
    old = importlib.import_module(old_module)
    with pytest.warns(DeprecationWarning, match=f"Importing {name} from {old_module} is deprecated.*{new_module}"):
        value = getattr(old, name)
    assert value is getattr(importlib.import_module(new_module), name)
    with pytest.raises(AttributeError):
        old.does_not_exist
    with pytest.raises(AttributeError):
        old._private


def test_unknown_name() -> None:
    """
    A name that never moved is still reported as missing.
    """
    with pytest.raises(ImportError):
        from inmanta.data.model import DoesNotExist  # noqa: F401


def test_core_uses_no_deprecated_import_location() -> None:
    """
    Importing every module of core raises none of the deprecation warnings for moved or deprecated names.
    """
    script = """
import importlib
import pkgutil

import inmanta

for info in pkgutil.walk_packages(inmanta.__path__, "inmanta."):
    importlib.import_module(info.name)
"""
    subprocess.check_call(
        [sys.executable, "-W", "error:Importing:DeprecationWarning", "-W", "error:inmanta.:DeprecationWarning", "-c", script]
    )
