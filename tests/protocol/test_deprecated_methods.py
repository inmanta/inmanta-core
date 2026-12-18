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

import logging
import uuid

import pytest

from inmanta import const
from inmanta.protocol import common, methods, methods_v2, rest
from utils import log_contains, log_doesnt_contain


def method_properties(function: object) -> common.MethodProperties:
    return function.__method_properties__[0]


def test_deprecation_notices() -> None:
    """
    A deprecated method always gives a notice, a deprecated argument only when the call sets it.
    """
    list_agents = method_properties(methods.list_agents)
    assert list_agents.get_deprecation_notices({}) == [
        "The list_agents API method is deprecated and will be removed in the next major version."
        " Use get_agents of the v2 API instead."
    ]

    assert list_agents.get_deprecation_notices({}, by_endpoint=True) == [
        "The GET /api/v1/agent API endpoint is deprecated and will be removed in the next major version."
        " Use get_agents of the v2 API instead."
    ]

    release_version = method_properties(methods.release_version)
    assert release_version.get_deprecation_notices({"tid": uuid.uuid4(), "id": 1}) == []
    assert release_version.get_deprecation_notices({"id": 1, "push": None}) == []
    assert release_version.get_deprecation_notices({"id": 1, "push": False}) == [
        "The push argument of the release_version API method is deprecated and will be removed in the next major version:"
        " it is ignored."
    ]
    assert release_version.get_deprecation_notices({"id": 1, "push": False}, by_endpoint=True) == [
        "The push argument of the POST /api/v1/version/<id> API endpoint is deprecated and will be removed in the next"
        " major version: it is ignored."
    ]
    assert len(release_version.get_deprecation_notices({"push": True, "agent_trigger_method": "push_full_deploy"})) == 2

    promote = method_properties(methods_v2.promote_desired_state_version)
    assert len(promote.get_deprecation_notices({"trigger_method": "no_push"})) == 1
    assert method_properties(methods.set_param).deprecated is not None
    assert method_properties(methods.create_token).deprecated is not None
    assert method_properties(methods_v2.get_agents).get_deprecation_notices({"tid": uuid.uuid4()}) == []


def test_unknown_deprecated_argument() -> None:
    """
    A deprecated argument has to be an argument of the method.
    """

    def api_method(tid: uuid.UUID) -> None:
        pass

    with pytest.raises(common.InvalidMethodDefinition, match="Deprecated arguments \\['other'\\] are no arguments"):
        common.MethodProperties(
            api_method,
            path="/test",
            operation="GET",
            reply=True,
            arg_options={},
            timeout=None,
            server_agent=False,
            api=True,
            agent_server=False,
            client_types=[const.ClientType.api],
            api_version=1,
            api_prefix="api",
            envelope=False,
            deprecated_arguments=["other"],
        )


async def test_deprecated_method_call(server, client, environment, caplog, recwarn: pytest.WarningsRecorder) -> None:
    """
    Calling a deprecated method or setting a deprecated argument raises a DeprecationWarning that points at the call
    in the client and logs a warning on the server, that names the endpoint. Other calls do neither. The server logs
    the warning once for each actor.
    """
    rest._reported_deprecations.clear()

    def deprecation_warnings() -> list[str]:
        return [str(warning.message) for warning in recwarn.list if issubclass(warning.category, DeprecationWarning)]

    with caplog.at_level(logging.WARNING):
        result = await client.get_agents(tid=environment)
        assert result.code == 200
        assert not [message for message in deprecation_warnings() if "API method" in message]
        log_doesnt_contain(caplog, "inmanta.protocol.rest", logging.WARNING, "API endpoint is deprecated")

        with pytest.warns(DeprecationWarning, match="The list_agents API method is deprecated.*Use get_agents") as record:
            result = await client.list_agents(tid=environment)
        assert result.code == 200
        assert record[0].filename == __file__
        log_contains(caplog, "inmanta.protocol.rest", logging.WARNING, "The GET /api/v1/agent API endpoint is deprecated")

        with pytest.warns(DeprecationWarning, match="The push argument of the release_version API method is deprecated"):
            result = await client.release_version(environment, 1, push=False)
        assert result.code == 404
        log_contains(
            caplog,
            "inmanta.protocol.rest",
            logging.WARNING,
            "The push argument of the POST /api/v1/version/<id> API endpoint is deprecated",
        )

    def server_warnings() -> list[str]:
        return [
            record.getMessage()
            for record in caplog.records
            if record.name == "inmanta.protocol.rest"
            and record.levelno == logging.WARNING
            and "is deprecated" in record.getMessage()
        ]

    with caplog.at_level(logging.DEBUG):
        assert len(server_warnings()) == 2
        with pytest.warns(DeprecationWarning, match="The list_agents API method is deprecated"):
            result = await client.list_agents(tid=environment)
        assert result.code == 200
        assert len(server_warnings()) == 2
        log_contains(caplog, "inmanta.protocol.rest", logging.DEBUG, "The GET /api/v1/agent API endpoint is deprecated")


async def test_deprecated_in_openapi(server, client) -> None:
    """
    The OpenAPI definition marks deprecated methods and deprecated arguments.
    """
    result = await client.get_api_docs("openapi")
    assert result.code == 200
    paths = result.result["data"]["paths"]

    assert paths["/api/v1/agent"]["get"]["deprecated"] is True
    assert paths["/api/v1/parameter/{id}"]["put"]["deprecated"] is True
    assert paths["/api/v1/environment_auth"]["post"]["deprecated"] is True
    assert "deprecated" not in paths["/api/v2/environment_auth"]["post"]
    assert "deprecated" not in paths["/api/v2/agents"]["get"]

    def body_properties(path: str) -> dict[str, dict[str, object]]:
        return paths[path]["post"]["requestBody"]["content"]["application/json"]["schema"]["properties"]

    release_version = body_properties("/api/v1/version/{id}")
    assert "deprecated" not in paths["/api/v1/version/{id}"]["post"]
    assert release_version["push"]["deprecated"] is True
    assert release_version["agent_trigger_method"]["deprecated"] is True
    assert body_properties("/api/v2/desiredstate/{version}/promote")["trigger_method"]["deprecated"] is True
