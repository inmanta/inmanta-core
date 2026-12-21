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

import os.path
import uuid

import pytest

import nacl
import utils
from inmanta import config, const, data
from inmanta.dto.auth import AuthMethod
from inmanta.protocol import endpoints
from inmanta.protocol.auth import auth
from inmanta.server.config import AuthorizationProviderName


@pytest.fixture
async def create_project_and_envs(server) -> dict[str, str]:
    """
    Create a project with the environments env1 and env2 and return a dictionary that maps the name of each
    environment to its id.
    """
    global_admin_client = utils.get_auth_client(env_to_role_dct={}, is_admin=True)
    result = await global_admin_client.project_create(name="test")
    assert result.code == 200
    project_id = result.result["data"]["id"]
    env_ids: dict[str, str] = {}
    for env_name in ["env1", "env2"]:
        result = await global_admin_client.environment_create(project_id=project_id, name=env_name)
        assert result.code == 200
        env_ids[env_name] = result.result["data"]["id"]
    return env_ids


@pytest.mark.parametrize("enable_auth", [True])
@pytest.mark.parametrize("authentication_method", [AuthMethod.database])
@pytest.mark.parametrize("authorization_provider", [AuthorizationProviderName.policy_engine])
@pytest.mark.parametrize(
    "access_policy",
    [
        utils.read_file(
            os.path.join(os.path.dirname(__file__), "..", "src", "inmanta", "protocol", "auth", "default_policy.rego")
        )
    ],
)
@pytest.mark.parametrize(
    "role,is_admin,expected_response_codes",
    [
        ("read-only", False, [200, 403, 403, 403, 403, 403]),
        ("noc", False, [200, 200, 200, 403, 403, 403]),
        ("environment-admin", False, [200, 200, 200, 200, 200, 403]),
        (None, True, [200, 200, 200, 200, 200, 200]),
    ],
)
async def test_default_policy(server, client, role: str | None, is_admin: bool, expected_response_codes: int) -> None:
    """
    Test the behavior of the default policy.
    """
    # Verify default roles, defined in the policy, are synchronized to the database.
    result = await client.list_roles()
    assert result.code == 200
    assert result.result["data"] == sorted(["read-only", "noc", "operator", "environment-admin", "environment-expert-admin"])

    # Create a user
    user = data.User(
        username="user",
        password_hash=nacl.pwhash.str("user".encode()).decode(),
        auth_method=AuthMethod.database,
    )
    await user.insert()

    global_admin_client = utils.get_auth_client(
        env_to_role_dct={},
        is_admin=True,
        client_types=[const.ClientType.api],
    )

    # Create project and environment
    result = await global_admin_client.project_create(name="test")
    assert result.code == 200
    project_id = result.result["data"]["id"]

    result = await global_admin_client.environment_create(project_id=project_id, name="test")
    assert result.code == 200
    env_id = result.result["data"]["id"]

    client = utils.get_auth_client(
        env_to_role_dct={env_id: [role]} if role else {},
        is_admin=is_admin,
        client_types=[const.ClientType.api],
    )

    (
        read_only_op_expected_response,
        noc_op_expected_response,
        noc_trigger_compile_response,
        noc_trigger_update_and_recompile_response,
        env_admin_op_expected_response,
        global_admin_op_expected_response,
    ) = expected_response_codes

    # Read-only operation
    result = await client.environment_list()
    assert result.code == read_only_op_expected_response

    # Noc operation
    result = await client.all_agents_action(tid=env_id, action=const.AgentAction.unpause.value)
    assert result.code == noc_op_expected_response

    # Noc users can only trigger compiles without update
    result = await client.notify_change(id=env_id, update=False)
    assert result.code == noc_trigger_compile_response

    result = await client.notify_change_get(id=env_id, update=False)
    assert result.code == noc_trigger_compile_response

    result = await client.notify_change(id=env_id, update=True)
    assert result.code == noc_trigger_update_and_recompile_response

    result = await client.notify_change_get(id=env_id, update=True)
    assert result.code == noc_trigger_update_and_recompile_response

    # Environment admin operation
    result = await client.environment_settings_set(tid=env_id, id=data.AUTO_DEPLOY, value=True)
    assert result.code == env_admin_op_expected_response

    # Global admin operation
    result = await client.project_create(name="new-project", project_id=uuid.uuid4())
    assert result.code == global_admin_op_expected_response


@pytest.mark.parametrize("enable_auth", [True])
@pytest.mark.parametrize("authentication_method", [AuthMethod.database])
@pytest.mark.parametrize("authorization_provider", [AuthorizationProviderName.policy_engine])
@pytest.mark.parametrize(
    "access_policy",
    [
        utils.read_file(
            os.path.join(os.path.dirname(__file__), "..", "src", "inmanta", "protocol", "auth", "default_policy.rego")
        )
    ],
)
async def test_default_policy_change_password(server, client) -> None:
    """
    Verify that regular users can only change their own password
    and admins can change any user's password.
    """
    # Create a user
    username1 = "user1"
    username2 = "user2"
    for username in [username1, username2]:
        user = data.User(
            username=username,
            password_hash=nacl.pwhash.str("password".encode()).decode(),
            auth_method=AuthMethod.database,
        )
        await user.insert()

    global_admin_client = utils.get_auth_client(
        env_to_role_dct={},
        is_admin=True,
        client_types=[const.ClientType.api],
    )

    result = await client.login(username=username1, password="password")
    assert result.code == 200
    token = result.result["data"]["token"]

    config.Config.set("client_rest_transport", "token", token)
    client_user1 = endpoints.Client("client")

    # A user can change their own password (self-service requires the current password)
    result = await client_user1.set_password(username=username1, password="Str0ng-Pass!", current_password="password")
    assert result.code == 200

    # A user cannot change the password of another user
    result = await client_user1.set_password(username=username2, password="Str0ng-Pass!")
    assert result.code == 403

    # A global admin can change any user's password
    result = await global_admin_client.set_password(username=username2, password="Str0ng-Pass!")
    assert result.code == 200


@pytest.mark.parametrize("enable_auth", [True])
@pytest.mark.parametrize("authentication_method", [AuthMethod.database])
@pytest.mark.parametrize("authorization_provider", [AuthorizationProviderName.policy_engine])
@pytest.mark.parametrize(
    "access_policy",
    [
        utils.read_file(
            os.path.join(os.path.dirname(__file__), "..", "src", "inmanta", "protocol", "auth", "default_policy.rego")
        )
    ],
)
@pytest.mark.parametrize(
    "environment_scoped,sub,is_admin,expected_response_code",
    [
        (False, "user1", False, 200),
        (True, "user1", False, 403),
        (False, None, True, 200),
        (True, None, True, 403),
    ],
)
async def test_default_policy_change_password_environment_scoped_token(
    create_project_and_envs: dict[str, str],
    environment_scoped: bool,
    sub: str | None,
    is_admin: bool,
    expected_response_code: int,
) -> None:
    """
    Verify that the default policy only allows changing the password of a user using a token that is not scoped
    to an environment, both for the user itself and for a global admin.
    """
    user = data.User(
        username="user1",
        password_hash=nacl.pwhash.str("password".encode()).decode(),
        auth_method=AuthMethod.database,
    )
    await user.insert()

    custom_claims: dict[str, str | bool] = {const.INMANTA_IS_ADMIN_URN: is_admin}
    if sub is not None:
        custom_claims["sub"] = sub
    token = auth.encode_token(
        client_types=[const.ClientType.api.value],
        environment=create_project_and_envs["env1"] if environment_scoped else None,
        custom_claims=custom_claims,
    )
    config.Config.set("client_rest_transport", "token", token)
    token_client = endpoints.Client("client")

    result = await token_client.set_password(username="user1", password="Str0ng-Pass!", current_password="password")
    assert result.code == expected_response_code


@pytest.mark.parametrize("enable_auth", [True])
@pytest.mark.parametrize("authentication_method", [AuthMethod.database])
@pytest.mark.parametrize("authorization_provider", [AuthorizationProviderName.policy_engine])
@pytest.mark.parametrize(
    "access_policy",
    [
        utils.read_file(
            os.path.join(os.path.dirname(__file__), "..", "src", "inmanta", "protocol", "auth", "default_policy.rego")
        )
    ],
)
async def test_default_policy_create_token(server) -> None:
    """
    Verify that users can only create tokens for the environment they are authorized for.
    """
    # Create a user
    user = data.User(
        username="user",
        password_hash=nacl.pwhash.str("user".encode()).decode(),
        auth_method=AuthMethod.database,
    )
    await user.insert()

    global_admin_client = utils.get_auth_client(
        env_to_role_dct={},
        is_admin=True,
        client_types=[const.ClientType.api],
    )

    # Create project and environment
    result = await global_admin_client.project_create(name="test")
    assert result.code == 200
    project_id = result.result["data"]["id"]

    env_ids = []
    for i in range(3):
        result = await global_admin_client.environment_create(project_id=project_id, name=f"test{i}")
        assert result.code == 200
        env_ids.append(result.result["data"]["id"])

    env_id1, env_id2, env_id3 = env_ids

    client = utils.get_auth_client(
        env_to_role_dct={
            env_id1: ["environment-expert-admin"],
            env_id2: ["operator"],
        },
        is_admin=False,
        client_types=[const.ClientType.api],
    )

    result = await client.environment_create_token(tid=env_id1, client_types=[const.ClientType.api.value])
    assert result.code == 200

    result = await client.environment_create_token(tid=env_id2, client_types=[const.ClientType.api.value])
    assert result.code == 403

    result = await client.environment_create_token(tid=env_id3, client_types=[const.ClientType.api.value])
    assert result.code == 403


@pytest.mark.parametrize("enable_auth", [True])
@pytest.mark.parametrize("authentication_method", [AuthMethod.database])
@pytest.mark.parametrize("authorization_provider", [AuthorizationProviderName.policy_engine])
@pytest.mark.parametrize(
    "access_policy",
    [
        utils.read_file(
            os.path.join(os.path.dirname(__file__), "..", "src", "inmanta", "protocol", "auth", "default_policy.rego")
        )
    ],
)
@pytest.mark.parametrize(
    "creator_roles,creator_is_admin,expected_token_roles,expected_token_is_admin",
    [
        (
            {"env1": ["environment-expert-admin"], "env2": ["environment-expert-admin"]},
            False,
            {"env1": ["environment-expert-admin"]},
            None,
        ),
        ({}, True, None, True),
        ({"env2": ["environment-expert-admin"]}, True, None, True),
    ],
)
async def test_default_policy_environment_scoped_token(
    create_project_and_envs: dict[str, str],
    creator_roles: dict[str, list[str]],
    creator_is_admin: bool,
    expected_token_roles: dict[str, list[str]] | None,
    expected_token_is_admin: bool | None,
) -> None:
    """
    Ensure that a token created using the environment_create_token endpoint carries the roles its creator has in the
    environment of the token and the is_admin claim of its creator, and that the default policy grants that token
    access to that environment, but not to environment independent endpoints that modify state.
    """
    creator_client = utils.get_auth_client(
        env_to_role_dct={create_project_and_envs[env_name]: roles for env_name, roles in creator_roles.items()},
        is_admin=creator_is_admin,
    )
    result = await creator_client.environment_create_token(
        tid=create_project_and_envs["env1"], client_types=[const.ClientType.api.value]
    )
    assert result.code == 200
    token = result.result["data"]

    claims, _ = auth.decode_token(token)
    assert claims.get(const.INMANTA_ROLES_URN) == (
        {create_project_and_envs[env_name]: roles for env_name, roles in expected_token_roles.items()}
        if expected_token_roles
        else None
    )
    assert claims.get(const.INMANTA_IS_ADMIN_URN) == expected_token_is_admin

    config.Config.set("client_rest_transport", "token", token)
    token_client = endpoints.Client("client")
    result = await token_client.list_versions(tid=create_project_and_envs["env1"])
    assert result.code == 200
    result = await token_client.project_create(name="other")
    assert result.code == 403


@pytest.mark.parametrize("enable_auth", [True])
@pytest.mark.parametrize("authentication_method", [AuthMethod.database])
@pytest.mark.parametrize("authorization_provider", [AuthorizationProviderName.policy_engine])
@pytest.mark.parametrize(
    "access_policy",
    [
        utils.read_file(
            os.path.join(os.path.dirname(__file__), "..", "src", "inmanta", "protocol", "auth", "default_policy.rego")
        )
    ],
)
@pytest.mark.parametrize(
    "token_roles,token_is_admin",
    [
        ({"env1": ["read-only"], "env2": ["read-only"]}, False),
        ({}, True),
    ],
)
async def test_default_policy_token_scoped_to_other_environment(
    create_project_and_envs: dict[str, str], token_roles: dict[str, list[str]], token_is_admin: bool
) -> None:
    """
    Verify that the default policy doesn't grant an environment-scoped token access to another environment, even when the
    token has roles in that other environment or the is_admin claim.
    """
    token = auth.encode_token(
        client_types=[const.ClientType.api.value],
        environment=create_project_and_envs["env1"],
        custom_claims={
            const.INMANTA_ROLES_URN: {create_project_and_envs[env_name]: roles for env_name, roles in token_roles.items()},
            const.INMANTA_IS_ADMIN_URN: token_is_admin,
        },
    )
    config.Config.set("client_rest_transport", "token", token)
    token_client = endpoints.Client("client")
    result = await token_client.list_versions(tid=create_project_and_envs["env1"])
    assert result.code == 200
    result = await token_client.list_versions(tid=create_project_and_envs["env2"])
    assert result.code == 403


@pytest.mark.parametrize("enable_auth", [True])
@pytest.mark.parametrize("authentication_method", [AuthMethod.database])
@pytest.mark.parametrize("authorization_provider", [AuthorizationProviderName.policy_engine])
@pytest.mark.parametrize(
    "access_policy",
    [
        utils.read_file(
            os.path.join(os.path.dirname(__file__), "..", "src", "inmanta", "protocol", "auth", "default_policy.rego")
        )
    ],
)
@pytest.mark.parametrize("environment_scoped", [False, True])
@pytest.mark.parametrize("token_is_admin", [False, True])
async def test_default_policy_environment_scoped_token_environment_independent_endpoint(
    create_project_and_envs: dict[str, str], environment_scoped: bool, token_is_admin: bool
) -> None:
    """
    Verify that the default policy grants an environment-scoped token read-only access on the environment
    independent endpoints, like a token that is not scoped to an environment.
    """
    env_id = create_project_and_envs["env1"]
    token = auth.encode_token(
        client_types=[const.ClientType.api.value],
        environment=env_id if environment_scoped else None,
        custom_claims={
            const.INMANTA_ROLES_URN: {} if token_is_admin else {env_id: ["read-only"]},
            const.INMANTA_IS_ADMIN_URN: token_is_admin,
        },
    )
    config.Config.set("client_rest_transport", "token", token)
    token_client = endpoints.Client("client")
    result = await token_client.project_list(environment_details=True)
    assert result.code == 200
    result = await token_client.list_users()
    assert result.code == 200
    result = await token_client.stat_files(files=[])
    assert result.code == 200


@pytest.mark.parametrize("enable_auth", [True])
@pytest.mark.parametrize("authentication_method", [AuthMethod.database])
@pytest.mark.parametrize("authorization_provider", [AuthorizationProviderName.policy_engine])
@pytest.mark.parametrize(
    "access_policy",
    [
        utils.read_file(
            os.path.join(os.path.dirname(__file__), "..", "src", "inmanta", "protocol", "auth", "default_policy.rego")
        )
    ],
)
async def test_default_policy_unauthorized_user(server, client) -> None:
    """
    Verify that an unauthorized user is denied access.
    """
    config.Config.get_instance().remove_option("client_rest_transport", "token")
    unauthorized_client = endpoints.Client("client")

    result = await unauthorized_client.environment_list()
    assert result.code == 401


@pytest.mark.parametrize("enable_auth", [True])
@pytest.mark.parametrize("authentication_method", [AuthMethod.database])
@pytest.mark.parametrize("authorization_provider", [AuthorizationProviderName.policy_engine])
@pytest.mark.parametrize(
    "access_policy",
    [
        utils.read_file(
            os.path.join(os.path.dirname(__file__), "..", "src", "inmanta", "protocol", "auth", "default_policy.rego")
        )
    ],
)
async def test_roles_in_default_policy(server) -> None:
    """
    Verify that the labels, used in the default policy, map to the labels defined in the AuthorizationLabel enum.
    """
    await utils.verify_authorization_labels_in_default_policy(
        const.CoreAuthorizationLabel, exclude_prefixes={"lsm.", "support.", "license.", "ui."}
    )


@pytest.mark.parametrize("enable_auth", [True])
@pytest.mark.parametrize("authentication_method", [AuthMethod.database])
@pytest.mark.parametrize("authorization_provider", [AuthorizationProviderName.policy_engine])
@pytest.mark.parametrize(
    "access_policy",
    [
        utils.read_file(
            os.path.join(os.path.dirname(__file__), "..", "src", "inmanta", "protocol", "auth", "default_policy.rego")
        )
    ],
)
@pytest.mark.parametrize("api_version", [1, 2])
@pytest.mark.parametrize(
    "repository, branch",
    [
        ("https://github.com/inmanta/other-project.git", "master"),
        ("https://github.com/inmanta/other-project.git", None),
        (None, "master"),
    ],
)
@pytest.mark.parametrize(
    "role, is_admin, env_scoped_token, expected_modify_repo_or_branch_response_code, expected_modify_name_response_code,"
    " expected_settings_set_response_code",
    [
        ("environment-admin", False, False, 200, 200, 200),
        ("environment-expert-admin", False, False, 200, 200, 200),
        (None, True, False, 200, 200, 200),
        (None, False, True, 403, 403, 403),
        ("environment-admin", False, True, 403, 200, 200),
        ("environment-expert-admin", False, True, 403, 200, 200),
        (None, True, True, 403, 200, 200),
    ],
)
async def test_default_policy_env_scoped_token_modify_environment(
    server,
    api_version: int,
    repository: str | None,
    branch: str | None,
    role: str | None,
    is_admin: bool,
    env_scoped_token: bool,
    expected_modify_repo_or_branch_response_code: int,
    expected_modify_name_response_code: int,
    expected_settings_set_response_code: int,
) -> None:
    """
    Verify that the default policy doesn't allow environment-scoped tokens to modify the repository or branch of an
    environment, even when the token has a role or the global admin claim that grants that permission, while the other
    permissions of that token, including modifying the name of the environment, are not affected.
    """
    global_admin_client = utils.get_auth_client(env_to_role_dct={}, is_admin=True, client_types=[const.ClientType.api])
    result = await global_admin_client.project_create(name="test")
    assert result.code == 200
    project_id = result.result["data"]["id"]
    result = await global_admin_client.environment_create(project_id=project_id, name="test")
    assert result.code == 200
    env_id = result.result["data"]["id"]

    client = utils.get_auth_client(
        env_to_role_dct={env_id: [role]} if role else {},
        is_admin=is_admin,
        client_types=[const.ClientType.api],
        environment=env_id if env_scoped_token else None,
    )

    modify_environment = client.modify_environment if api_version == 1 else client.environment_modify
    result = await modify_environment(id=env_id, name="test", repository=repository, branch=branch)
    assert result.code == expected_modify_repo_or_branch_response_code, result.result

    result = await modify_environment(id=env_id, name="renamed")
    assert result.code == expected_modify_name_response_code, result.result

    result = await client.environment_settings_set(tid=env_id, id=data.AUTO_DEPLOY, value=True)
    assert result.code == expected_settings_set_response_code, result.result
