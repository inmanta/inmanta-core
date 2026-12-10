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

import importlib

import pytest

from inmanta import protocol
from inmanta.agent import handler
from inmanta.module import InstallMode
from inmanta.util import dict_path


@pytest.mark.parametrize(
    "module, name, replacement, expected",
    [
        ("inmanta.agent.handler", "CRUDHandlerGeneric", "CRUDHandler", handler.CRUDHandler),
        ("inmanta.module", "INSTALL_OPTS", "InstallMode", [mode.value for mode in InstallMode]),
    ],
)
def test_deprecated_module_attribute(module: str, name: str, replacement: str, expected: object) -> None:
    """
    A deprecated name of a module still resolves, with a deprecation warning that points at its use.
    """
    with pytest.warns(DeprecationWarning, match=f"{module}.{name} is deprecated.*use {replacement} instead") as record:
        value = getattr(importlib.import_module(module), name)
    assert value == expected
    assert record[0].filename == __file__
    with pytest.raises(AttributeError):
        importlib.import_module(module).does_not_exist


def test_deprecated_wildcard() -> None:
    """
    WildDictPath.WILDCARD still resolves on the class and on an instance, with a deprecation warning.
    """
    with pytest.warns(DeprecationWarning, match="WildDictPath.WILDCARD is deprecated") as record:
        assert dict_path.WildDictPath.WILDCARD == "*"
    assert record[0].filename == __file__
    with pytest.warns(DeprecationWarning, match="WildDictPath.WILDCARD is deprecated"):
        assert dict_path.to_wild_path("a.b").WILDCARD == "*"


def test_deprecated_sync_client_timeout() -> None:
    """
    SyncClient.timeout still returns the connection timeout, with a deprecation warning.
    """
    client = protocol.SyncClient("client", timeout=7)
    with pytest.warns(DeprecationWarning, match="SyncClient.timeout is deprecated") as record:
        assert client.timeout == 7
    assert record[0].filename == __file__
    assert client.connection_timeout == 7
