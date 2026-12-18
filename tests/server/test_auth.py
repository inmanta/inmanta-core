"""
Copyright 2025 Inmanta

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

import os
import uuid
from dataclasses import dataclass
from functools import partial
from typing import Mapping

import pytest

import nacl.pwhash
import utils
from inmanta import config, const, data
from inmanta.dto.auth import AuthMethod, RoleAssignmentsPerEnvironment
from inmanta.protocol import common, exceptions
from inmanta.protocol.auth import auth, decorators, policy_engine, providers
from inmanta.protocol.decorators import handle, method, typedmethod
from inmanta.protocol.endpoints import Client
from inmanta.server import config as server_config
from inmanta.server import protocol
from inmanta.server.bootloader import InmantaBootloader
from inmanta.server.protocol import Server, SliceStartupException


class SupportAuthorizationLabel(const.AuthorizationLabel):
    """
    Mirrors the AuthorizationLabel enum defined by the inmanta-support extension. It's redefined here so that the
    default policy can be tested against a support-archive-like endpoint without depending on that extension.
    """

    SUPPORT_SUPPORT_ARCHIVE_READ = "support.support-archive.read"


@pytest.fixture
async def server_with_test_slice(
    tmpdir,
    access_policy: str,
    path_policy_engine_executable: str,
    authorization_provider: server_config.AuthorizationProviderName,
) -> protocol.Server:
    """
    A fixture that returns a server with authentication and authorization enabled
    that has a TestSlice with several different API endpoints that require authorization
    through the policy engine.
    """
    # Configure server
    state_dir = os.path.join(tmpdir, "state")
    log_dir = os.path.join(tmpdir, "logs")
    for directory in [state_dir, log_dir]:
        os.mkdir(directory)

    config.Config.set("server", "auth", "true")
    config.Config.set("server", "auth_method", "database")
    config.Config.set("auth_jwt_default", "algorithm", "HS256")
    config.Config.set("auth_jwt_default", "sign", "true")
    config.Config.set("auth_jwt_default", "client_types", "agent,compiler,api")
    config.Config.set("auth_jwt_default", "key", "eciwliGyqECVmXtIkNpfVrtBLutZiITZKSKYhogeHMM")
    config.Config.set("auth_jwt_default", "expire", "0")
    config.Config.set("auth_jwt_default", "issuer", "https://localhost:8888/")
    config.Config.set("auth_jwt_default", "audience", "https://localhost:8888/")
    config.Config.set("config", "state-dir", state_dir)
    config.Config.set("config", "log-dir", log_dir)
    config.state_dir.set(str(tmpdir))

    # Configure authorization
    config.Config.set("server", "authorization-provider", authorization_provider.value)
    os.mkdir(os.path.join(tmpdir, "policy_engine"))
    access_policy_file = os.path.join(tmpdir, "policy_engine", "policy.rego")
    with open(access_policy_file, "w") as fh:
        fh.write(access_policy)
    policy_engine.policy_file.set(access_policy_file)
    policy_engine.policy_engine_log_level.set("info")
    policy_engine.path_opa_executable.set(path_policy_engine_executable)

    # Define the TestSlice and its API endpoints
    @decorators.auth(auth_label=const.CoreAuthorizationLabel.TEST, read_only=True)
    @typedmethod(path="/read-only", operation="GET", client_types=[const.ClientType.api, const.ClientType.compiler])
    def read_only_method() -> None:  # NOQA
        pass

    @decorators.auth(auth_label=const.CoreAuthorizationLabel.TEST, read_only=False, environment_param="env")
    @typedmethod(path="/environment-scoped", operation="POST", client_types=[const.ClientType.api])
    def environment_scoped_method(env: uuid.UUID) -> None:  # NOQA
        pass

    @decorators.auth(auth_label=const.CoreAuthorizationLabel.TEST_2, read_only=False, environment_param="env")
    @typedmethod(path="/user-endpoint", operation="POST", client_types=[const.ClientType.api])
    def user_method(env: uuid.UUID) -> None:  # NOQA
        pass

    @decorators.auth(auth_label=const.CoreAuthorizationLabel.TEST_3, read_only=False)
    @typedmethod(path="/admin-only", operation="POST", client_types=[const.ClientType.api])
    def admin_only_method() -> None:  # NOQA
        pass

    # An environment-independent, read-only endpoint that carries the support-archive label,
    # mimicking the download-support-archive endpoints of the inmanta-support extension.
    @decorators.auth(auth_label=SupportAuthorizationLabel.SUPPORT_SUPPORT_ARCHIVE_READ, read_only=True)
    @typedmethod(path="/support-archive", operation="GET", client_types=[const.ClientType.api])
    def support_archive_method() -> None:  # NOQA
        pass

    # An environment-independent, read-only endpoint that carries the internal_api label,
    # mimicking the endpoints used for the communication between the server and the agents/scheduler.
    @decorators.auth(auth_label=const.CoreAuthorizationLabel.INTERNAL_API, read_only=True)
    @typedmethod(path="/internal-api", operation="GET", client_types=[const.ClientType.api])
    def internal_api_method() -> None:  # NOQA
        pass

    @decorators.auth(auth_label=const.CoreAuthorizationLabel.TEST, read_only=False)
    @typedmethod(path="/enforce-auth-disabled", operation="GET", client_types=[const.ClientType.api], enforce_auth=False)
    def enforce_auth_disabled_method() -> None:  # NOQA
        pass

    @decorators.auth(auth_label=const.CoreAuthorizationLabel.TEST, read_only=True)
    @typedmethod(
        path="/env-scoped-tokens-allowed", operation="GET", client_types=[const.ClientType.api], allow_env_scoped_tokens=True
    )
    def env_scoped_tokens_allowed_method() -> None:  # NOQA
        pass

    @decorators.auth(auth_label=const.CoreAuthorizationLabel.TEST, read_only=False, environment_param="tid")
    @typedmethod(
        path="/method-with-call-context",
        operation="GET",
        client_types=[const.ClientType.api],
        arg_options={"tid": common.ArgOption(header=const.INMANTA_MT_HEADER, reply_header=True)},
    )
    def call_context_method(tid: uuid.UUID, arg1: uuid.UUID, arg2: str) -> None:  # NOQA
        pass

    # An endpoint that accepts the environment using a header or a query parameter. Its auth_label
    # is one the read-only role has access to in the default policy.
    @decorators.auth(
        auth_label=const.CoreAuthorizationLabel.DOCS_READ, read_only=True, environment_param=("tid", "environment")
    )
    @typedmethod(
        path="/multiple-environment-params",
        operation="GET",
        client_types=[const.ClientType.api],
        arg_options={"tid": common.ArgOption(header=const.INMANTA_MT_HEADER, reply_header=True)},
    )
    def multiple_environment_params_method(tid: uuid.UUID | None = None, environment: uuid.UUID | None = None) -> None:  # NOQA
        pass

    class TestSlice(protocol.ServerSlice):
        @handle(read_only_method)
        async def handle_read_only_method(self) -> None:  # NOQA
            return

        @handle(environment_scoped_method)
        async def handle_environment_scoped_method(self, env: uuid.UUID) -> None:  # NOQA
            return

        @handle(user_method)
        async def handle_user_method(self, env: uuid.UUID) -> None:  # NOQA
            return

        @handle(admin_only_method)
        async def handle_admin_only_method(self, context: common.CallContext) -> None:  # NOQA
            return

        @handle(support_archive_method)
        async def handle_support_archive_method(self) -> None:  # NOQA
            return

        @handle(internal_api_method)
        async def handle_internal_api_method(self) -> None:  # NOQA
            return

        @handle(enforce_auth_disabled_method)
        async def handle_enforce_auth_disabled(self) -> None:  # NOQA
            return

        @handle(env_scoped_tokens_allowed_method)
        async def handle_env_scoped_tokens_allowed_method(self) -> None:  # NOQA
            return

        @handle(call_context_method, test="arg1")
        async def handle_call_context_method(
            self, call_context: common.CallContext, tid: uuid.UUID, test: uuid.UUID, arg2: str
        ) -> None:  # NOQA
            return

        @handle(multiple_environment_params_method)
        async def handle_multiple_environment_params_method(
            self, tid: uuid.UUID | None, environment: uuid.UUID | None
        ) -> None:  # NOQA
            return

    # Start the server
    rs = protocol.Server()
    test_slice = TestSlice(name="testslice")
    rs.add_slice(test_slice)
    await rs.start()

    yield rs

    # Stop the server
    await test_slice.stop()
    await rs.stop()


async def test_no_dashes_in_env_variables():
    """
    Assert that ENV_AUTH_JWT_SETTINGS does not contain a setting with a dash in its name
    """
    for setting in auth.ENV_AUTH_JWT_SETTINGS:
        assert "-" not in setting


async def create_client_for_user(client, username: str, password: str) -> Client:
    """
    Create a client for the given user that uses a token containing the roles
    the user has at the moment this method is called.
    """
    result = await client.login(username=username, password=password)
    assert result.code == 200
    config.Config.set("client_rest_transport", "token", result.result["data"]["token"])
    return Client("client")


@pytest.mark.parametrize(
    "access_policy",
    ["""
        package policy

        default allow := false

        # Write the information about the endpoint into a variable
        # to make the policy easier to read.
        endpoint_data := data.endpoints[input.request.endpoint_id]

        # The environment used in the request
        request_environment := input.request.parameters[endpoint_data.environment_param] if {
            endpoint_data.environment_param != null
        } else := null

        # Any user can make read-only calls.
        allow if {
            endpoint_data.read_only
        }

        # If the API endpoint is environment-scoped, users can call it if
        # they have the read-write role on that environment.
        allow if {
            request_environment != null
            "read-write" in input.token["urn:inmanta:roles"][request_environment]
        }

        # Users with the test2 role in a given environment can execute API endpoints
        # with auth_label="test2" in that environment.
        allow if {
            endpoint_data.auth_label == "test2"
            request_environment != null
            "user" in input.token["urn:inmanta:roles"][request_environment]
        }

        # Users marked as is-admin can execute any API endpoint.
        allow if {
            input.token["urn:inmanta:is_admin"]
        }
        """.strip()],
)
async def test_policy_evaluation(server_with_test_slice: protocol.Server) -> None:
    """
    Verify that the server correctly takes into account the defined access policy.
    """
    env_id = "11111111-1111-1111-1111-111111111111"

    client = utils.get_auth_client(env_to_role_dct={env_id: ["read-only"]}, is_admin=False)
    result = await client.read_only_method()
    assert result.code == 200
    result = await client.environment_scoped_method(env_id)
    assert result.code == 403
    result = await client.user_method(env_id)
    assert result.code == 403
    result = await client.admin_only_method()
    assert result.code == 403

    client = utils.get_auth_client(env_to_role_dct={env_id: ["read-write"]}, is_admin=False)
    result = await client.read_only_method()
    assert result.code == 200
    result = await client.environment_scoped_method(env_id)
    assert result.code == 200
    result = await client.user_method(env_id)
    assert result.code == 200
    result = await client.admin_only_method()
    assert result.code == 403

    client = utils.get_auth_client(env_to_role_dct={env_id: ["user"]}, is_admin=False)
    result = await client.read_only_method()
    assert result.code == 200
    result = await client.environment_scoped_method(env_id)
    assert result.code == 403
    result = await client.user_method(env_id)
    assert result.code == 200
    result = await client.admin_only_method()
    assert result.code == 403

    client = utils.get_auth_client(env_to_role_dct={}, is_admin=True)
    result = await client.read_only_method()
    assert result.code == 200
    result = await client.environment_scoped_method(env_id)
    assert result.code == 200
    result = await client.user_method(env_id)
    assert result.code == 200
    result = await client.admin_only_method()
    assert result.code == 200

    log_dir = config.log_dir.get()
    policy_engine_log_file = os.path.join(log_dir, "policy_engine.log")
    assert os.path.isfile(policy_engine_log_file)
    with open(policy_engine_log_file, "r") as fh:
        assert fh.read(1)


@pytest.mark.parametrize(
    "access_policy",
    [
        utils.read_file(
            os.path.join(os.path.dirname(__file__), "..", "..", "src", "inmanta", "protocol", "auth", "default_policy.rego")
        )
    ],
)
async def test_default_policy_support_archive(
    init_dataclasses_and_load_schema, server_with_test_slice: protocol.Server
) -> None:
    """
    Verify that the default policy only allows global admins to download the support archive. The support-archive
    endpoints are environment-independent, read-only endpoints, but unlike other such endpoints they must not be
    accessible to regular (even environment-admin) users.
    """
    env_id = "11111111-1111-1111-1111-111111111111"

    # A user with the read-only role cannot download the support archive, even though it's a read-only endpoint.
    client = utils.get_auth_client(env_to_role_dct={env_id: ["read-only"]}, is_admin=False)
    result = await client.support_archive_method()
    assert result.code == 403

    # Not even a user with the environment-admin or environment-expert-admin role can download the support archive.
    for role in ["environment-admin", "environment-expert-admin"]:
        client = utils.get_auth_client(env_to_role_dct={env_id: [role]}, is_admin=False)
        result = await client.support_archive_method()
        assert result.code == 403

    # Only a global admin can download the support archive.
    client = utils.get_auth_client(env_to_role_dct={}, is_admin=True)
    result = await client.support_archive_method()
    assert result.code == 200


@pytest.mark.parametrize(
    "access_policy",
    [
        utils.read_file(
            os.path.join(os.path.dirname(__file__), "..", "..", "src", "inmanta", "protocol", "auth", "default_policy.rego")
        )
    ],
)
@pytest.mark.parametrize(
    "env_to_role_dct, is_admin, expected_return_code",
    [
        ({"11111111-1111-1111-1111-111111111111": ["read-only"]}, False, 403),
        ({"11111111-1111-1111-1111-111111111111": ["environment-expert-admin"]}, False, 403),
        ({}, True, 200),
    ],
)
async def test_default_policy_internal_api(
    init_dataclasses_and_load_schema,
    server_with_test_slice: protocol.Server,
    env_to_role_dct: dict[str, list[str]],
    is_admin: bool,
    expected_return_code: int,
) -> None:
    """
    Verify that the default policy only allows global admins to call the environment-independent,
    read-only endpoints that have the internal_api label.
    """
    client = utils.get_auth_client(env_to_role_dct=env_to_role_dct, is_admin=is_admin)
    result = await client.internal_api_method()
    assert result.code == expected_return_code


@pytest.mark.parametrize(
    "access_policy",
    [
        utils.read_file(
            os.path.join(os.path.dirname(__file__), "..", "..", "src", "inmanta", "protocol", "auth", "default_policy.rego")
        )
    ],
)
@pytest.mark.parametrize(
    "call_kwargs, expected_return_code",
    [
        ({"tid": "11111111-1111-1111-1111-111111111111"}, 200),
        ({"environment": "11111111-1111-1111-1111-111111111111"}, 200),
        ({"tid": "11111111-1111-1111-1111-111111111111", "environment": "11111111-1111-1111-1111-111111111111"}, 200),
        ({"tid": "22222222-2222-2222-2222-222222222222"}, 403),
        ({"environment": "22222222-2222-2222-2222-222222222222"}, 403),
        ({"tid": "11111111-1111-1111-1111-111111111111", "environment": "22222222-2222-2222-2222-222222222222"}, 403),
        ({}, 403),
    ],
)
async def test_default_policy_multiple_environment_params(
    init_dataclasses_and_load_schema,
    server_with_test_slice: protocol.Server,
    call_kwargs: dict[str, object],
    expected_return_code: int,
) -> None:
    """
    Verify that the default policy determines the environment of a request using any of the parameters
    in the environment_param of the @auth annotation, and denies the request if these parameters contain
    different environments.
    """
    client = utils.get_auth_client(env_to_role_dct={"11111111-1111-1111-1111-111111111111": ["read-only"]}, is_admin=False)
    result = await client.multiple_environment_params_method(**call_kwargs)
    assert result.code == expected_return_code


@pytest.mark.parametrize(
    "access_policy",
    ["""
        package policy

        default allow := false
        """],
)
async def test_fallback_to_legacy_provider(server_with_test_slice: protocol.Server) -> None:
    """
    Verify that service tokens are not evaluated using the policy engine, but a fallback is done
    to the legacy authorization provider.
    """
    # ClientType == api -> Use policy engine authorization provider
    client = utils.get_auth_client(env_to_role_dct={}, is_admin=False, client_types=[const.ClientType.api])
    result = await client.read_only_method()
    assert result.code == 403

    # ClientType == compiler -> Use legacy authorization provider
    client = utils.get_auth_client(env_to_role_dct={}, is_admin=False, client_types=[const.ClientType.compiler])
    result = await client.read_only_method()
    assert result.code == 200


@pytest.mark.parametrize(
    "authorization_provider, return_code",
    [
        # policy_engine provider -> enforce_auth=False is ignored
        (server_config.AuthorizationProviderName.policy_engine, 401),
        # legacy provider -> enforce_auth=False is taken into account
        (server_config.AuthorizationProviderName.legacy, 200),
    ],
)
async def test_enforce_auth_method_property(
    server_with_test_slice: protocol.Server, authorization_provider: server_config.AuthorizationProviderName, return_code: int
) -> None:
    """
    Ensure that the enforce_auth method property is taken into account by the legacy authorization provider,
    but not by the policy engine authorization provider.
    """
    # Create a client that doesn't include an authorization token in its requests to the server.
    config.Config.get("client_rest_transport", "token", None) is None
    client = Client("client")
    result = await client.enforce_auth_disabled_method()
    assert result.code == return_code


@pytest.mark.parametrize(
    "access_policy",
    ["""
        package policy

        default allow := false
        """],
)
@pytest.mark.parametrize(
    "authorization_provider",
    [a for a in server_config.AuthorizationProviderName],
)
async def test_authorization_providers(
    server_with_test_slice: protocol.Server, authorization_provider: server_config.AuthorizationProviderName
) -> None:
    """
    Verify the behavior of the different authorization providers.
    """
    client = utils.get_auth_client(env_to_role_dct={}, is_admin=False, client_types=[const.ClientType.api])
    result = await client.read_only_method()
    match server_config.AuthorizationProviderName(authorization_provider.value):
        case server_config.AuthorizationProviderName.legacy:
            assert result.code == 200
        case server_config.AuthorizationProviderName.policy_engine:
            assert result.code == 403
        case _:
            raise Exception(f"Unknown authorization_provider: {authorization_provider.value}")


TOKEN_ENVIRONMENT_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
OTHER_ENVIRONMENT_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")


@pytest.mark.parametrize("authorization_provider", [server_config.AuthorizationProviderName.legacy])
@pytest.mark.parametrize(
    "method_name, call_kwargs, expected_return_code",
    [
        # Environment provided as a regular parameter
        ("environment_scoped_method", {"env": TOKEN_ENVIRONMENT_ID}, 200),
        ("environment_scoped_method", {"env": OTHER_ENVIRONMENT_ID}, 403),
        # Environment provided as a header parameter
        ("call_context_method", {"tid": TOKEN_ENVIRONMENT_ID, "arg1": uuid.uuid4(), "arg2": "test"}, 200),
        ("call_context_method", {"tid": OTHER_ENVIRONMENT_ID, "arg1": uuid.uuid4(), "arg2": "test"}, 403),
        # Environment can be provided using a header parameter or a regular parameter
        ("multiple_environment_params_method", {"tid": TOKEN_ENVIRONMENT_ID}, 200),
        ("multiple_environment_params_method", {"environment": TOKEN_ENVIRONMENT_ID}, 200),
        ("multiple_environment_params_method", {"tid": TOKEN_ENVIRONMENT_ID, "environment": TOKEN_ENVIRONMENT_ID}, 200),
        ("multiple_environment_params_method", {"tid": OTHER_ENVIRONMENT_ID}, 403),
        ("multiple_environment_params_method", {"environment": OTHER_ENVIRONMENT_ID}, 403),
        ("multiple_environment_params_method", {"tid": TOKEN_ENVIRONMENT_ID, "environment": OTHER_ENVIRONMENT_ID}, 403),
        ("multiple_environment_params_method", {}, 403),
        # Environment-independent endpoint
        ("read_only_method", {}, 403),
        # Environment-independent endpoint that allows environment-scoped tokens
        ("env_scoped_tokens_allowed_method", {}, 200),
    ],
)
async def test_legacy_provider_environment_scoped_token(
    server_with_test_slice: protocol.Server, method_name: str, call_kwargs: dict[str, object], expected_return_code: int
) -> None:
    """
    Verify that the legacy authorization provider uses the environment_param of the @auth annotation
    to determine whether an environment-scoped token is allowed to call an API endpoint.
    """
    token = auth.encode_token(client_types=[const.ClientType.api.value], environment=str(TOKEN_ENVIRONMENT_ID), expire=None)
    config.Config.set("client_rest_transport", "token", token)
    client = Client("client")
    result = await getattr(client, method_name)(**call_kwargs)
    assert result.code == expected_return_code


@pytest.mark.parametrize("enable_auth", [True])
@pytest.mark.parametrize("authorization_provider", [server_config.AuthorizationProviderName.legacy])
@pytest.mark.parametrize(
    "method_name, other_call_kwargs, environment_arg_name, use_token_environment, expected_return_code",
    [
        ("is_compiling", {}, "id", True, 204),
        ("is_compiling", {}, "id", False, 403),
        ("list_agent_processes", {}, "environment", True, 200),
        ("list_agent_processes", {}, "environment", False, 403),
        ("list_agent_processes", {}, None, None, 403),
        ("modify_environment", {"name": "new-name"}, "id", True, 200),
        ("modify_environment", {"name": "new-name"}, "id", False, 403),
        ("delete_environment", {}, "id", True, 200),
        ("delete_environment", {}, "id", False, 403),
        ("environment_modify", {"name": "new-name"}, "id", True, 200),
        ("environment_modify", {"name": "new-name"}, "id", False, 403),
        ("environment_delete", {}, "id", True, 200),
        ("environment_delete", {}, "id", False, 403),
        # Creating an environment is not scoped to the environment being created
        ("create_environment", {"project_id": uuid.uuid4(), "name": "env"}, "environment_id", True, 403),
        ("environment_create", {"project_id": uuid.uuid4(), "name": "env"}, "environment_id", True, 403),
    ],
)
async def test_legacy_provider_environment_scoped_token_core_endpoints(
    server: protocol.Server,
    environment: str,
    method_name: str,
    other_call_kwargs: dict[str, object],
    environment_arg_name: str | None,
    use_token_environment: bool | None,
    expected_return_code: int,
) -> None:
    """
    Verify that the legacy authorization provider allows an environment-scoped token to call core API endpoints
    on the environment the token is scoped to, and denies the call on another environment or on all environments.
    """
    token = auth.encode_token(client_types=[const.ClientType.api.value], environment=environment, expire=None)
    config.Config.set("client_rest_transport", "token", token)
    client = Client("client")
    call_kwargs = dict(other_call_kwargs)
    if environment_arg_name is not None:
        call_kwargs[environment_arg_name] = environment if use_token_environment else OTHER_ENVIRONMENT_ID
    result = await getattr(client, method_name)(**call_kwargs)
    assert result.code == expected_return_code


async def test_input_for_policy_engine(server_with_test_slice: protocol.Server, monkeypatch) -> None:
    """
    Verify that the protocol layer correctly composes the JSON document that is fed into the policy
    engine as input for the policy evaluation.
    """
    # Monkeypatch the does_satisfy_access_policy() method of the PolicyEngineSlice so that we can
    # intercept the value of the input_data dictionary.
    input_policy_engine = None
    _old_does_satisfy_access_policy = policy_engine.PolicyEngine.does_satisfy_access_policy

    async def save_input_data(self, input_data: dict[str, object]) -> bool:
        """
        Save the value of the input_data parameter, passed to the PolicyEngineSlice.does_satisfy_access_policy()
        method, into the local input_policy_engine variable.
        """
        nonlocal input_policy_engine
        input_policy_engine = input_data
        return _old_does_satisfy_access_policy(self, input_data)

    monkeypatch.setattr(policy_engine.PolicyEngine, "does_satisfy_access_policy", save_input_data)

    env_id = "11111111-1111-1111-1111-111111111111"
    client = utils.get_auth_client(env_to_role_dct={env_id: ["read-write"]}, is_admin=False)
    result = await client.environment_scoped_method(env_id)
    assert result.code == 200
    assert input_policy_engine is not None
    assert "input" in input_policy_engine
    assert "request" in input_policy_engine["input"]
    request = input_policy_engine["input"]["request"]
    assert request == {
        "endpoint_id": "POST /api/v1/environment-scoped",
        "parameters": {
            "env": uuid.UUID(env_id),
        },
    }
    assert "token" in input_policy_engine["input"]
    token = input_policy_engine["input"]["token"]
    assert token["urn:inmanta:ct"] == ["api"]
    assert token[const.INMANTA_ROLES_URN] == {env_id: ["read-write"]}
    assert token[const.INMANTA_IS_ADMIN_URN] is False

    client = utils.get_auth_client(env_to_role_dct={}, is_admin=True)
    input_policy_engine = None
    result = await client.read_only_method()
    assert result.code == 200
    assert "input" in input_policy_engine
    assert "request" in input_policy_engine["input"]
    request = input_policy_engine["input"]["request"]
    assert request == {
        "endpoint_id": "GET /api/v1/read-only",
        "parameters": {},
    }
    assert "token" in input_policy_engine["input"]
    token = input_policy_engine["input"]["token"]
    assert token["urn:inmanta:ct"] == ["api"]
    assert token[const.INMANTA_ROLES_URN] == {}
    assert token[const.INMANTA_IS_ADMIN_URN] is True


@pytest.mark.parametrize(
    "access_policy",
    ["""
        package policy

        default allow := false
        """],
)
@pytest.mark.parametrize(
    "authorization_provider",
    [server_config.AuthorizationProviderName.policy_engine],
)
async def test_authorize_request_custom_handler(server_with_test_slice: protocol.Server, monkeypatch) -> None:
    """
    Verify the authorize_request_custom_handler() entrypoint. This entrypoint is used to authorize
    API calls towards endpoints that are served by a custom Tornado handler, for which no
    CallArguments object is available.

    It should behave like the regular authorize_request() entrypoint:
      * Service (agent/compiler) tokens are authorized by the legacy authorization provider.
      * All other tokens are evaluated against the access policy.
    """
    authorization_provider = server_with_test_slice.get_authorization_provider()
    assert isinstance(authorization_provider, providers.PolicyEngineAuthorizationProvider)

    # A method definition representing an endpoint served by a custom Tornado handler.
    @decorators.auth(auth_label=const.CoreAuthorizationLabel.TEST, read_only=True)
    @typedmethod(path="/custom-handler", operation="GET", client_types=[const.ClientType.api, const.ClientType.compiler])
    def custom_handler_method() -> None:  # NOQA
        pass

    method_properties = custom_handler_method.__method_properties__[0]

    def encode_and_decode_token(client_types: list[const.ClientType]) -> auth.claim_type:
        token = auth.encode_token(
            client_types=[c.value for c in client_types],
            expire=None,
            custom_claims={const.INMANTA_ROLES_URN: {}, const.INMANTA_IS_ADMIN_URN: False},
        )
        claims, _ = auth.decode_token(token)
        return claims

    # Intercept the policy engine so we can observe whether (and with which input) it is consulted,
    # without depending on the outcome of the policy evaluation.
    policy_engine_input: dict[str, object] | None = None

    async def capture_policy_engine_input(self, input_data: dict[str, object]) -> bool:
        nonlocal policy_engine_input
        policy_engine_input = input_data
        # Deny the request so we can assert the Forbidden is propagated.
        return False

    monkeypatch.setattr(policy_engine.PolicyEngine, "does_satisfy_access_policy", capture_policy_engine_input)

    # 1. A service (compiler) token bypasses the policy engine and is authorized by the legacy provider.
    await authorization_provider.authorize_request_custom_handler(
        auth_token=encode_and_decode_token([const.ClientType.compiler]),
        method_properties=method_properties,
        call_args_dct={},
    )
    assert policy_engine_input is None, "Service tokens should not be evaluated against the access policy."

    # 2. A non-service (api) token is evaluated against the access policy, and a denial is propagated
    #    as a Forbidden exception. The call arguments are forwarded verbatim to the policy engine.
    with pytest.raises(exceptions.Forbidden):
        await authorization_provider.authorize_request_custom_handler(
            auth_token=encode_and_decode_token([const.ClientType.api]),
            method_properties=method_properties,
            call_args_dct={"key": "value"},
        )
    assert policy_engine_input is not None
    request = policy_engine_input["input"]["request"]
    assert request == {
        "endpoint_id": "GET /api/v1/custom-handler",
        "parameters": {"key": "value"},
    }


async def test_policy_engine_data() -> None:
    """
    Verify that the data provided to the policy engine, containing
    authorization metadata about the endpoints, is correct.
    """

    @decorators.auth(auth_label=const.CoreAuthorizationLabel.TEST, read_only=True)
    @typedmethod(path="/read-only", operation="GET", client_types=[const.ClientType.api])
    def test_read_only() -> None:  # NOQA
        pass

    @decorators.auth(auth_label=const.CoreAuthorizationLabel.TEST_2, read_only=False, environment_param="tid")
    @typedmethod(path="/read-write", operation="POST", client_types=[const.ClientType.api, const.ClientType.agent])
    def test_read_write(tid: uuid.UUID) -> None:  # NOQA
        pass

    @decorators.auth(auth_label=const.CoreAuthorizationLabel.TEST_3, read_only=False, environment_param="tid")
    @typedmethod(path="/read-write2/<tid>", operation="POST", client_types=[const.ClientType.api, const.ClientType.agent])
    def test_param(tid: uuid.UUID) -> None:  # NOQA
        pass

    data: dict[str, object] = common.MethodProperties.get_open_policy_agent_data()
    endpoint_id = "GET /api/v1/read-only"
    assert endpoint_id in data["endpoints"]
    read_only_method_metadata = data["endpoints"][endpoint_id]
    assert read_only_method_metadata["auth_label"] == "test"
    assert read_only_method_metadata["read_only"] is True
    assert read_only_method_metadata["client_types"] == ["api"]
    assert read_only_method_metadata["environment_param"] is None

    endpoint_id = "POST /api/v1/read-write"
    assert endpoint_id in data["endpoints"]
    read_write_method_metadata = data["endpoints"][endpoint_id]
    assert read_write_method_metadata["auth_label"] == "test2"
    assert read_write_method_metadata["read_only"] is False
    assert read_write_method_metadata["client_types"] == ["api", "agent"]
    assert read_write_method_metadata["environment_param"] == "tid"

    endpoint_id = "POST /api/v1/read-write2/<tid>"
    assert endpoint_id in data["endpoints"]
    read_write_method_metadata = data["endpoints"][endpoint_id]
    assert read_write_method_metadata["auth_label"] == "test3"
    assert read_write_method_metadata["read_only"] is False
    assert read_write_method_metadata["client_types"] == ["api", "agent"]
    assert read_write_method_metadata["environment_param"] == "tid"


@pytest.mark.parametrize(
    "method_kwargs",
    [
        {},
        {"agent_server": True},
        {"server_agent": True, "enforce_auth": False, "client_types": []},
        {"client_types": [const.ClientType.agent]},
        {"client_types": [const.ClientType.compiler]},
        {"client_types": [const.ClientType.agent, const.ClientType.compiler]},
    ],
)
async def test_missing_auth_annotation(method_kwargs: dict[str, object]) -> None:
    """
    Ensure that the validation logic of the server raises an Exception if an API endpoint
    is missing an @auth annotation, including the endpoints for machine-to-machine communication.
    """

    @method(path="/test/<id>", operation="GET", **method_kwargs)
    def missing_auth_annotation(id: str):
        pass

    with pytest.raises(Exception) as excinfo:
        protocol.Server()._validate()

    assert "API endpoint missing_auth_annotation is missing an @auth annotation." in str(excinfo.value)


async def test_provide_token_as_parameter(server: protocol.Server, client) -> None:
    """
    Validate whether the authorization token is handled correctly
    when provided using a parameter instead of a header.
    """
    config.Config.set("server", "auth", "true")
    config.Config.set("server", "auth_method", "database")
    user = data.User(
        username="admin",
        password_hash=nacl.pwhash.str("adminadmin".encode()).decode(),
        auth_method=AuthMethod.database,
    )
    await user.insert()

    # No authorization token provided
    result = await client.get_api_docs()
    assert result.code == 401

    response = await client.login("admin", "adminadmin")
    assert response.code == 200
    token = response.result["data"]["token"]

    result = await client.get_api_docs(token=token)
    assert result.code == 200


async def test_auth_annotation() -> None:
    """
    Validate whether the logic behind the @auth annotation works correctly.
    """

    @decorators.auth(auth_label=const.CoreAuthorizationLabel.TEST, read_only=True, environment_param="id")
    @method(path="/test1/<id>", operation="GET")
    def method_1(id: str) -> None:
        pass

    @decorators.auth(auth_label=const.CoreAuthorizationLabel.TEST_2, read_only=False)
    @method(path="/test2", operation="POST", client_types=[const.ClientType.api, const.ClientType.agent])
    def method_2(id: str) -> None:
        pass

    @decorators.auth(auth_label=const.CoreAuthorizationLabel.TEST_3, read_only=True, environment_param="id")
    @typedmethod(path="/test3/<id>", operation="GET")
    def method_3(id: str) -> None:
        pass

    @decorators.auth(auth_label=const.CoreAuthorizationLabel.TEST_4, read_only=False)
    @typedmethod(path="/test4", operation="POST", client_types=[const.ClientType.api, const.ClientType.agent])
    def method_4(id: str) -> None:
        pass

    @decorators.auth(auth_label=const.CoreAuthorizationLabel.TEST, read_only=True, environment_param=("tid", "environment"))
    @typedmethod(
        path="/test5",
        operation="GET",
        arg_options={"tid": common.ArgOption(header=const.INMANTA_MT_HEADER, reply_header=True)},
    )
    def method_5(tid: uuid.UUID | None = None, environment: uuid.UUID | None = None) -> None:
        pass

    data: dict[str, object] = common.MethodProperties.get_open_policy_agent_data()
    assert data["endpoints"]["GET /api/v1/test1/<id>"] == {
        "client_types": ["api"],
        "auth_label": "test",
        "read_only": True,
        "environment_param": "id",
    }
    assert data["endpoints"]["POST /api/v1/test2"] == {
        "client_types": ["api", "agent"],
        "auth_label": "test2",
        "read_only": False,
        "environment_param": None,
    }
    assert data["endpoints"]["GET /api/v1/test3/<id>"] == {
        "client_types": ["api"],
        "auth_label": "test3",
        "read_only": True,
        "environment_param": "id",
    }
    assert data["endpoints"]["POST /api/v1/test4"] == {
        "client_types": ["api", "agent"],
        "auth_label": "test4",
        "read_only": False,
        "environment_param": None,
    }
    assert data["endpoints"]["GET /api/v1/test5"] == {
        "client_types": ["api"],
        "auth_label": "test",
        "read_only": True,
        "environment_param": [const.INMANTA_MT_HEADER, "environment"],
    }


@pytest.mark.parametrize(
    "environment_param, expected_error",
    [
        ("unknown", "environment_param unknown is not a parameter of the API endpoint invalid_method"),
        (("tid", "unknown"), "environment_param unknown is not a parameter of the API endpoint invalid_method"),
        ((), "environment_param of the API endpoint invalid_method must not be an empty tuple"),
    ],
)
async def test_auth_annotation_invalid_environment_param(
    clean_reset, environment_param: str | tuple[str, ...], expected_error: str
) -> None:
    """
    Verify that the @auth annotation rejects an environment_param that doesn't refer to parameters of the API endpoint.
    """
    with pytest.raises(Exception, match=expected_error):

        @decorators.auth(auth_label=const.CoreAuthorizationLabel.TEST, read_only=True, environment_param=environment_param)
        @typedmethod(path="/invalid-environment-param", operation="GET")
        def invalid_method(tid: uuid.UUID) -> None:
            pass


@dataclass
class CapturedInput:
    """
    Object that contains the output of the `PolicyEngineAuthorizationProvider._get_input_for_policy_engine()` method.
    """

    value: dict[str, object] | None = None


@pytest.fixture
def capture_input_for_policy_engine(monkeypatch) -> CapturedInput:
    """
    Fixture that monkeypatches the PolicyEngineAuthorizationProvider._get_input_for_policy_engine() method to
    capture its return value. After each invocation of the _get_input_for_policy_engine() method, the value
    is stored in the returned CapturedInput object.
    """
    captured_input = CapturedInput()

    original_get_input_for_policy_engine = providers.PolicyEngineAuthorizationProvider._get_input_for_policy_engine

    def _get_input_for_policy_engine_wrapper(
        self,
        auth_token: auth.claim_type,
        method_properties: common.MethodProperties,
        call_args_dct: dict[str, object],
    ) -> Mapping[str, object]:
        result = original_get_input_for_policy_engine(self, auth_token, method_properties, call_args_dct)
        captured_input.value = result
        return result

    monkeypatch.setattr(
        providers.PolicyEngineAuthorizationProvider, "_get_input_for_policy_engine", _get_input_for_policy_engine_wrapper
    )

    return captured_input


async def test_get_input_for_policy_engine(capture_input_for_policy_engine: CapturedInput, server_with_test_slice):
    """
    Verify that the input, provided to the policy engine, looks as expected.
    """
    env_id = str(uuid.uuid4())
    client = utils.get_auth_client(env_to_role_dct={env_id: ["test"]}, is_admin=False, client_types=[const.ClientType.api])

    tid = uuid.uuid4()
    arg1 = uuid.uuid4()
    arg2 = "test"
    assert capture_input_for_policy_engine.value is None
    result = await client.call_context_method(tid=tid, arg1=arg1, arg2=arg2)
    assert result.code == 200
    pe_input = capture_input_for_policy_engine.value
    assert pe_input["input"]["request"]["endpoint_id"] == "GET /api/v1/method-with-call-context"
    assert pe_input["input"]["request"]["parameters"] == {const.INMANTA_MT_HEADER: tid, "arg1": arg1, "arg2": arg2}
    assert pe_input["input"]["token"]["urn:inmanta:ct"] == ["api"]
    assert pe_input["input"]["token"][const.INMANTA_ROLES_URN] == {env_id: ["test"]}
    assert pe_input["input"]["token"][const.INMANTA_IS_ADMIN_URN] is False


@pytest.mark.parametrize(
    "access_policy",
    ["""
        package policy

        # Write the information about the endpoint into a variable
        # to make the policy easier to read.
        endpoint_data := data.endpoints[input.request.endpoint_id]

        # The environment used in the request
        request_environment := input.request.parameters[endpoint_data.environment_param] if {
            endpoint_data.environment_param != null
        } else := null

        default allow := false

        # Allow access if the user has the role a_role.
        allow if {
            "a_role" in input.token["urn:inmanta:roles"][request_environment]
        }

        # Allow access to admin user.
        allow if {
            input.token["urn:inmanta:is_admin"]
        }
        """],
)
@pytest.mark.parametrize("authentication_method", [AuthMethod.database])
@pytest.mark.parametrize("enable_auth", [True])
async def test_role_assignment(server: protocol.Server, client) -> None:
    """
    Verify that roles set for a user can be used in the access policy.
    """
    env1_id = uuid.UUID("11111111-1111-1111-1111-111111111111")
    env2_id = uuid.UUID("22222222-2222-2222-2222-222222222222")
    # Create client with admin privileges, that can update role assignment.
    admin_client = utils.get_auth_client(env_to_role_dct={}, is_admin=True)

    result = await admin_client.project_create(name="proj")
    assert result.code == 200
    project_id = result.result["data"]["id"]
    for env_id in [env1_id, env2_id]:
        result = await admin_client.environment_create(project_id=project_id, name=f"env-{env_id}", environment_id=env_id)
        assert result.code == 200

    # Create users
    username1 = "user1"
    username2 = "user2"
    password = "password"
    for username in [username1, username2]:
        user = data.User(
            username=username,
            password_hash=nacl.pwhash.str(password.encode()).decode(),
            auth_method=AuthMethod.database,
        )
        await user.insert()

    async def verify_role_assignment(username: str, expected_assignments: RoleAssignmentsPerEnvironment) -> None:
        result = await admin_client.list_roles_for_user(username=username)
        assert result.code == 200
        assert {
            uuid.UUID(env_id): roles for env_id, roles in result.result["data"]["assignments"].items()
        } == expected_assignments.assignments

    async def verify_roles_on_list_user(expected_assignments: dict[str, RoleAssignmentsPerEnvironment]) -> None:
        """
        Assert that the role assignments returned by the list_users API endpoint correspond to the
        role assignments given in expected_assignments.

        :param expected_assignments: The expected role assignments. Maps the username to the list of role assignments.
        """
        result = await admin_client.list_users()
        assert result.code == 200
        actual_assignments = {
            user["username"]: RoleAssignmentsPerEnvironment(assignments=user["roles"]) for user in result.result["data"]
        }
        assert expected_assignments == actual_assignments

    # Verify initial state
    for username in [username1, username2]:
        result = await admin_client.list_roles_for_user(username=username)
        assert result.code == 200
        assert not result.result["data"]["assignments"]

        client_for_user = await create_client_for_user(client, username, password)
        for env_id in [env1_id, env2_id]:
            result = await client_for_user.environment_get(env_id)
            assert result.code == 403

    result = await admin_client.list_roles()
    assert result.code == 200
    assert not result.result["data"]

    # Create role
    result = await admin_client.create_role(name="a_role")
    assert result.code == 200

    result = await admin_client.list_roles()
    assert result.code == 200
    assert result.result["data"] == ["a_role"]

    # Assign roles
    result = await admin_client.assign_role(username=username1, environment=env1_id, role="a_role")
    assert result.code == 200
    result = await admin_client.assign_role(username=username1, environment=env2_id, role="a_role")
    assert result.code == 200
    result = await admin_client.assign_role(username=username2, environment=env1_id, role="a_role")
    assert result.code == 200

    # Verify role assignment
    expected_role_assignments_username1 = RoleAssignmentsPerEnvironment(assignments={env1_id: ["a_role"], env2_id: ["a_role"]})
    await verify_role_assignment(username=username1, expected_assignments=expected_role_assignments_username1)
    expected_role_assignments_username2 = RoleAssignmentsPerEnvironment(assignments={env1_id: ["a_role"]})
    await verify_role_assignment(username=username2, expected_assignments=expected_role_assignments_username2)
    await verify_roles_on_list_user(
        expected_assignments={username1: expected_role_assignments_username1, username2: expected_role_assignments_username2}
    )

    user1_client = await create_client_for_user(client, username=username1, password=password)
    for env_id in [env1_id, env2_id]:
        result = await user1_client.list_notifications(tid=env_id)
        assert result.code == 200
    user2_client = await create_client_for_user(client, username=username2, password=password)
    for env_id in [env1_id, env2_id]:
        result = await user2_client.list_notifications(tid=env_id)
        assert result.code == (200 if env_id == env1_id else 403)

    # Unassign role
    result = await admin_client.unassign_role(username=username1, environment=env2_id, role="a_role")
    assert result.code == 200
    result = await admin_client.unassign_role(username=username2, environment=env1_id, role="a_role")
    assert result.code == 200

    # Verify role assignment
    expected_role_assignments_username1 = RoleAssignmentsPerEnvironment(assignments={env1_id: ["a_role"]})
    await verify_role_assignment(username=username1, expected_assignments=expected_role_assignments_username1)
    expected_role_assignments_username2 = RoleAssignmentsPerEnvironment(assignments={})
    await verify_role_assignment(username=username2, expected_assignments=expected_role_assignments_username2)
    await verify_roles_on_list_user(
        expected_assignments={username1: expected_role_assignments_username1, username2: expected_role_assignments_username2}
    )

    result = await admin_client.list_roles()
    assert result.code == 200
    assert result.result["data"] == ["a_role"]

    user1_client = await create_client_for_user(client, username=username1, password=password)
    for env_id in [env1_id, env2_id]:
        result = await user1_client.list_notifications(tid=env_id)
        assert result.code == (200 if env_id == env1_id else 403)
    user2_client = await create_client_for_user(client, username=username2, password=password)
    for env_id in [env1_id, env2_id]:
        result = await user2_client.list_notifications(tid=env_id)
        assert result.code == 403

    # Remove last role assignment for role a_role
    result = await admin_client.unassign_role(username=username1, environment=env1_id, role="a_role")
    assert result.code == 200
    # Remove role a_role
    result = await admin_client.delete_role(name="a_role")
    assert result.code == 200

    result = await admin_client.list_roles()
    assert result.code == 200
    assert not result.result["data"]


@pytest.mark.parametrize("authentication_method", [AuthMethod.database])
@pytest.mark.parametrize("enable_auth", [True])
async def test_multiple_roles_assigned(server: protocol.Server, client) -> None:
    """
    Verify that all roles are correctly set into the token.
    """
    env_id = uuid.UUID("11111111-1111-1111-1111-111111111111")
    # Create client with admin privileges, that can update role assignment.
    admin_client = utils.get_auth_client(env_to_role_dct={}, is_admin=True)

    result = await admin_client.project_create(name="proj")
    assert result.code == 200
    project_id = result.result["data"]["id"]
    result = await admin_client.environment_create(project_id=project_id, name="env", environment_id=env_id)
    assert result.code == 200

    # Create users
    username = "username"
    password = "password"
    user = data.User(
        username=username,
        password_hash=nacl.pwhash.str(password.encode()).decode(),
        auth_method=AuthMethod.database,
    )
    await user.insert()

    result = await admin_client.create_role(name="role1")
    assert result.code == 200
    result = await admin_client.create_role(name="role2")
    assert result.code == 200

    result = await admin_client.assign_role(username=username, environment=env_id, role="role1")
    assert result.code == 200
    result = await admin_client.assign_role(username=username, environment=env_id, role="role2")
    assert result.code == 200

    result = await client.login(username=username, password=password)
    assert result.code == 200
    token = result.result["data"]["token"]
    claims, _ = auth.decode_token(token)
    assert set(claims[const.INMANTA_ROLES_URN][str(env_id)]) == {"role1", "role2"}
    assert not claims[const.INMANTA_IS_ADMIN_URN]

    # Verify roles returned by the list_users API endpoint
    result = await admin_client.list_users()
    assert result.code == 200
    assert len(result.result["data"]) == 1
    actual_role_assignments = {uuid.UUID(env_id): roles for env_id, roles in result.result["data"][0]["roles"].items()}
    expected_role_assignments = {env_id: ["role1", "role2"]}
    assert actual_role_assignments == expected_role_assignments


@pytest.mark.parametrize("enable_auth", [True])
async def test_roles_failure_scenarios(server: protocol.Server, client, environment) -> None:
    """
    Test the failure scenario's when manipulating roles and role assignments.
    """
    result = await client.add_user(username="user", password="Str0ng-Pass!")
    assert result.code == 200

    # Create role that already exists
    result = await client.create_role(name="role")
    assert result.code == 200
    result = await client.create_role(name="role")
    assert result.code == 400
    assert "Role role already exists." in result.result["message"]

    # Delete non-existing role
    result = await client.delete_role(name="missing")
    assert result.code == 400
    assert "Role missing doesn't exist" in result.result["message"]

    # Delete role still assigned to user
    result = await client.assign_role(username="user", environment=environment, role="role")
    assert result.code == 200
    result = await client.delete_role(name="role")
    assert result.code == 400
    assert "Role role cannot be delete because it's still assigned to a user." in result.result["message"]

    # Assign role: user doens't exist
    result = await client.assign_role(username="missing", environment=environment, role="role")
    assert result.code == 400
    assert (
        "Cannot assign role role to user missing."
        f" Role role, environment {environment} or user missing doesn't exist." in result.result["message"]
    )

    # Assign role: role doesn't exist
    result = await client.assign_role(username="user", environment=environment, role="missing")
    assert result.code == 400
    assert (
        "Cannot assign role missing to user user."
        f" Role missing, environment {environment} or user user doesn't exist." in result.result["message"]
    )

    # Assign role: environment doesn't exist
    id_non_existing_env = uuid.uuid4()
    result = await client.assign_role(username="user", environment=id_non_existing_env, role="role")
    assert result.code == 400
    assert (
        "Cannot assign role role to user user."
        f" Role role, environment {id_non_existing_env} or user user doesn't exist." in result.result["message"]
    )

    # Unassign role: user doesn't exist
    result = await client.unassign_role(username="missing", environment=environment, role="role")
    assert result.code == 400
    assert f"Role role (environment={environment}) is not assigned to user missing" in result.result["message"]

    # Unassign role: role doesn't exist
    result = await client.unassign_role(username="user", environment=environment, role="missing")
    assert result.code == 400
    assert f"Role missing (environment={environment}) is not assigned to user user" in result.result["message"]

    # Unassign role: environment doesn't exist
    result = await client.unassign_role(username="user", environment=id_non_existing_env, role="role")
    assert result.code == 400
    assert f"Role role (environment={id_non_existing_env}) is not assigned to user user" in result.result["message"]


@pytest.mark.parametrize(
    "access_policy",
    ["""
        package policy

        roles := ["role_a", "role_b"]

        default allow := true
        """],
)
@pytest.mark.parametrize("authentication_method", [AuthMethod.database])
@pytest.mark.parametrize("enable_auth", [True])
async def test_synchronization_roles_with_db(server: protocol.Server, client, async_finalizer) -> None:
    """
    Verify that the roles defined in the access policy are correctly synchronized into the database.
    """
    result = await client.list_roles()
    assert result.code == 200
    assert result.result["data"] == ["role_a", "role_b"]

    # Ensure that updates to the roles list are correctly reflected into the database.
    await server.stop()
    policy_file = policy_engine.policy_file.get()
    with open(policy_file, "w") as fh:
        fh.write("""
        package policy

        roles := ["role_a", "role_c"]

        default allow := true
        """)
    ibl = InmantaBootloader(configure_logging=False)
    async_finalizer.add(partial(ibl.stop, timeout=20))
    await ibl.start()

    result = await client.list_roles()
    assert result.code == 200
    assert result.result["data"] == ["role_a", "role_b", "role_c"]

    # Ensure that the absence of the roles list doesn't update anything in the database.
    await ibl.stop()
    with open(policy_file, "w") as fh:
        fh.write("""
        package policy

        default allow := true
        """)
    ibl = InmantaBootloader(configure_logging=False)
    async_finalizer.add(partial(ibl.stop, timeout=20))
    await ibl.start()

    result = await client.list_roles()
    assert result.code == 200
    assert result.result["data"] == ["role_a", "role_b", "role_c"]


@pytest.mark.parametrize(
    "access_policy",
    ["""
        package policy

        default allow := false

        # Users marked as is-admin can execute any API endpoint.
        allow if {
            input.token["urn:inmanta:is_admin"]
        }
        """.strip()],
)
@pytest.mark.parametrize("authentication_method", [AuthMethod.database])
@pytest.mark.parametrize("enable_auth", [True])
async def test_is_admin_role(server: protocol.Server, client: Client) -> None:
    admin_user = "admin"
    regular_user = "user"
    for username in [admin_user, regular_user]:
        user = data.User(
            username=username,
            password_hash=nacl.pwhash.str(username.encode()).decode(),
            auth_method=AuthMethod.database,
            is_admin=(username == "admin"),
        )
        await user.insert()

    admin_client = await create_client_for_user(client, username=admin_user, password=admin_user)

    user_client = await create_client_for_user(client, username=regular_user, password=regular_user)
    result = await user_client.environment_list()
    assert result.code == 403

    result = await admin_client.set_is_admin(username=regular_user, is_admin=True)
    assert result.code == 200

    user_client = await create_client_for_user(client, username=regular_user, password=regular_user)
    result = await user_client.environment_list()
    assert result.code == 200

    result = await admin_client.set_is_admin(username=regular_user, is_admin=False)
    assert result.code == 200

    user_client = await create_client_for_user(client, username=regular_user, password=regular_user)
    result = await user_client.environment_list()
    assert result.code == 403

    result = await admin_client.set_is_admin(username="non_existing_user", is_admin=True)
    assert result.code == 400


@pytest.mark.parametrize("authentication_method", [AuthMethod.database])
@pytest.mark.parametrize("enable_auth", [True])
async def test_login_failed(server, client) -> None:
    """
    Ensure that a meaningful error message is returned when incorrect
    credentials are provided to the login endpoint.
    """
    user = data.User(
        username="admin",
        password_hash=nacl.pwhash.str("admin".encode()).decode(),
        auth_method=AuthMethod.database,
    )
    await user.insert()

    # Invalid username
    result = await client.login(username="test", password="test")
    assert result.code == 401
    assert "Invalid username or password" == result.result["message"]

    # Invalid password
    result = await client.login(username="admin", password="test")
    assert result.code == 401
    assert "Invalid username or password" == result.result["message"]


async def test_ssl_key_encrypted(inmanta_config, server_config, postgres_db, database_name):
    """
    Test that the server produces a cleaner exception if something goes wrong when loading the certificate
    """
    utils.configure_auth(auth=True, ca=False, ssl=True, use_encrypted_ssl_key=True)
    rs = Server()
    with pytest.raises(
        SliceStartupException,
        match="Failed to load ssl certificate. "
        "Please check if you provided the correct certificate/key path and make sure that these files are not encrypted.",
    ):
        await rs.start()
