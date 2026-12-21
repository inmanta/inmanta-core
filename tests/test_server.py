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

import asyncio
import functools
import json
import logging
import os
import sys
import uuid
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime, timedelta
from functools import partial

import asyncpg
import pytest
from dateutil import parser
from tornado.httpclient import AsyncHTTPClient, HTTPRequest

from inmanta import config, const, data, util
from inmanta.agent import executor
from inmanta.const import ParameterSource
from inmanta.data import AUTO_DEPLOY, ResourcePersistentState
from inmanta.db.models import AgentModules, ConfigurationModelModules, InmantaModule, ModuleFiles
from inmanta.db.repository.code import CodeRepository
from inmanta.deploy import persistence
from inmanta.dto import resource_state as dto_resource_state
from inmanta.dto.code import InmantaModule as InmantaModuleDTO
from inmanta.dto.diff import AttributeStateChange
from inmanta.dto.install import PipConfig
from inmanta.dto.log import LogLine
from inmanta.protocol import Client
from inmanta.protocol.auth import auth
from inmanta.resources import Id
from inmanta.server import SLICE_AGENT_MANAGER, SLICE_ORCHESTRATION, SLICE_SERVER
from inmanta.server import config as opt
from inmanta.server.bootloader import InmantaBootloader
from inmanta.server.protocol import ServerStartFailure
from inmanta.server.services.databaseservice import DatabaseStatusChecker, PostgreSQLVersion
from inmanta.types import ResourceIdStr, ResourceVersionIdStr
from sqlalchemy import func, select
from utils import insert_with_link_to_configuration_model, log_contains, log_doesnt_contain, make_inmanta_module, retry_limited

LOGGER = logging.getLogger(__name__)


@pytest.mark.parametrize("no_agent", [True])
@pytest.mark.parametrize(
    "n_versions_to_keep, n_versions_to_create",
    [
        (2, 4),
        (4, 2),
        (2, 2),
    ],
)
async def test_create_too_many_versions(client, server, no_agent, n_versions_to_keep, n_versions_to_create):
    """
    - set AVAILABLE_VERSIONS_TO_KEEP environment setting to <n_versions_to_keep>
    - create <n_versions_to_create> versions
    - check the actual number of versions before and after cleanup
    """

    # Create project
    result = await client.create_project("env-test")
    assert result.code == 200
    project_id = result.result["project"]["id"]

    # Create environment
    result = await client.create_environment(project_id=project_id, name="env_1")
    env_1_id = result.result["environment"]["id"]
    result = await client.set_setting(tid=env_1_id, id=data.AVAILABLE_VERSIONS_TO_KEEP, value=n_versions_to_keep)
    assert result.code == 200
    # Perform release manually using the release_version() endpoint to prevent race conditions.
    result = await client.set_setting(env_1_id, AUTO_DEPLOY, False)
    assert result.code == 200

    # make a second environment to be sure we don't do cross env deletes
    # as it is empty, if it leaks, it will likely take everything with it on the other one
    await client.create_environment(project_id=project_id, name="env_2")

    # Check value was set
    result = await client.get_setting(tid=env_1_id, id=data.AVAILABLE_VERSIONS_TO_KEEP)
    assert result.code == 200
    assert result.result["value"] == n_versions_to_keep

    for _ in range(n_versions_to_create):
        version = (await client.reserve_version(env_1_id)).result["data"]

        resources = [
            # First one is fixed
            {
                "id": f"std::testing::NullResource[vm1.dev.inmanta.com,name=network],v={version}",
                "owner": "root",
                "path": "/etc/sysconfig/network",
                "permissions": 644,
                "purged": False,
                "requires": [],
            },
            # This one changes ID every version
            {
                "id": f"std::testing::NullResource[vm1.dev.inmanta.com,name=network{version}],v={version}",
                "owner": "root",
                "path": "/etc/sysconfig/network",
                "permissions": 644,
                "purged": False,
                "requires": [],
            },
        ]

        res = await client.put_version(
            tid=env_1_id,
            version=version,
            resources=resources,
            unknowns=[],
            version_info={},
            module_version_info={},
        )
        assert res.code == 200

        res = await client.release_version(tid=env_1_id, id=version)
        assert res.code == 200

    versions = await client.list_versions(tid=env_1_id)
    assert versions.result["count"] == n_versions_to_create

    prvs = await ResourcePersistentState.get_list()
    assert len(prvs) == n_versions_to_create + 1

    # Ensure we don't clean too much
    await ResourcePersistentState.trim(env_1_id)

    prvs = await ResourcePersistentState.get_list()
    assert len(prvs) == n_versions_to_create + 1

    await server.get_slice(SLICE_ORCHESTRATION)._purge_versions()

    versions = await client.list_versions(tid=env_1_id)
    # Add +1, because the latest released version is not included in the AVAILABLE_VERSIONS_TO_KEEP setting.
    assert versions.result["count"] == min(n_versions_to_keep + 1, n_versions_to_create)

    prvs = await ResourcePersistentState.get_list()
    # 1 variable resource per version + 1 fixed resource per version
    assert len(prvs) == min(n_versions_to_keep + 2, n_versions_to_create + 1)


@pytest.mark.parametrize(
    "has_released_versions",
    [True, False],
)
async def test_purge_versions(server, client, environment, has_released_versions: bool, agent_no_state_check) -> None:
    """
    Verify that the `OrchestrationService._purge_versions()` method works correctly and that it doesn't cleanup
    the latest released version.
    """
    result = await client.set_setting(tid=environment, id=data.AUTO_DEPLOY, value="false")
    assert result.code == 200

    versions = []
    for _ in range(5):
        version = (await client.reserve_version(environment)).result["data"]
        versions.append(version)
        res = await client.put_version(
            tid=environment,
            version=version,
            resources=[
                {
                    "id": f"unittest::Resource[internal,name=ok],v={version}",
                    "name": "root",
                    "desired_value": "ok",
                    "send_event": "false",
                    "purged": False,
                    "requires": [],
                }
            ],
            unknowns=[],
            version_info={},
            module_version_info={},
        )
        assert res.code == 200

    if has_released_versions:
        for v in versions[0:2]:
            result = await client.release_version(environment, id=v)
            assert result.code == 200

    result = await client.set_setting(tid=environment, id=data.AVAILABLE_VERSIONS_TO_KEEP, value=3)
    assert result.code == 200
    await server.get_slice(SLICE_ORCHESTRATION)._purge_versions()

    result = await client.list_versions(environment)
    assert result.code == 200
    assert result.result["count"] == (4 if has_released_versions else 3)
    if has_released_versions:
        assert {v["version"] for v in result.result["versions"]} == {versions[1], *versions[2:]}
    else:
        assert {v["version"] for v in result.result["versions"]} == {*versions[2:]}

    result = await client.set_setting(tid=environment, id=data.AVAILABLE_VERSIONS_TO_KEEP, value=1)
    assert result.code == 200
    await server.get_slice(SLICE_ORCHESTRATION)._purge_versions()

    result = await client.list_versions(environment)
    assert result.code == 200
    assert result.result["count"] == (2 if has_released_versions else 1)
    if has_released_versions:
        assert {v["version"] for v in result.result["versions"]} == {versions[1], *versions[4:]}
    else:
        assert {v["version"] for v in result.result["versions"]} == {*versions[4:]}


async def test_n_versions_env_setting_scope(client, server):
    """
    The AVAILABLE_VERSIONS_TO_KEEP environment setting used to be a global config option.
    This test checks that a specific environment setting can be set for each environment
    """

    n_versions_to_keep_env1 = 5
    n_versions_to_keep_env2 = 2

    n_many_versions = n_versions_to_keep_env1 + n_versions_to_keep_env2

    # Create project
    result = await client.create_project("env-test")
    assert result.code == 200
    project_id = result.result["project"]["id"]

    # Create environments
    result = await client.create_environment(project_id=project_id, name="env_1")
    env_1_id = result.result["environment"]["id"]
    result = await client.set_setting(tid=env_1_id, id=data.AVAILABLE_VERSIONS_TO_KEEP, value=n_versions_to_keep_env1)
    assert result.code == 200
    # Make sure we don't have a released version. _purge_versions() always keeps the latest released version.
    result = await client.set_setting(env_1_id, AUTO_DEPLOY, False)
    assert result.code == 200

    result = await client.create_environment(project_id=project_id, name="env_2")
    env_2_id = result.result["environment"]["id"]
    result = await client.set_setting(tid=env_2_id, id=data.AVAILABLE_VERSIONS_TO_KEEP, value=n_versions_to_keep_env2)
    assert result.code == 200
    # Make sure we don't have a released version. _purge_versions() always keeps the latest released version.
    result = await client.set_setting(env_2_id, AUTO_DEPLOY, False)
    assert result.code == 200

    # Create a lot of versions in both environments
    for _ in range(n_many_versions):
        env1_version = (await client.reserve_version(env_1_id)).result["data"]
        env2_version = (await client.reserve_version(env_2_id)).result["data"]

        res = await client.put_version(
            tid=env_1_id,
            version=env1_version,
            resources=[],
            unknowns=[],
            version_info={},
            module_version_info={},
        )
        assert res.code == 200

        res = await client.put_version(
            tid=env_2_id,
            version=env2_version,
            resources=[],
            unknowns=[],
            version_info={},
            module_version_info={},
        )
        assert res.code == 200

    # Before cleanup we have too many versions in both envs
    versions = await client.list_versions(tid=env_1_id)
    assert versions.result["count"] == n_many_versions

    versions = await client.list_versions(tid=env_2_id)
    assert versions.result["count"] == n_many_versions

    # Cleanup
    await server.get_slice(SLICE_ORCHESTRATION)._purge_versions()

    # After cleanup each env should have its specific number of version
    versions = await client.list_versions(tid=env_1_id)
    assert versions.result["count"] == n_versions_to_keep_env1

    versions = await client.list_versions(tid=env_2_id)
    assert versions.result["count"] == n_versions_to_keep_env2


async def test_resource_update(postgresql_client, client, clienthelper, server, environment, async_finalizer, null_agent):
    """
    Test updating resources and logging
    """

    version = await clienthelper.get_version()

    resources = []
    for j in range(10):
        resources.append(
            {
                "group": "root",
                "hash": "89bf880a0dc5ffc1156c8d958b4960971370ee6a",
                "id": "std::testing::NullResource[vm1,name=file%d],v=%d" % (j, version),
                "owner": "root",
                "path": "/tmp/file%d" % j,
                "permissions": 644,
                "purged": False,
                "reload": False,
                "requires": [],
            }
        )

    res = await client.put_version(
        tid=environment,
        version=version,
        resources=resources,
        unknowns=[],
        version_info={},
        module_version_info={},
    )
    assert res.code == 200

    result = await client.release_version(environment, version)
    assert result.code == 200

    # Start the deploy
    update_manager = persistence.ToDbUpdateManager(client, uuid.UUID(environment))
    deploy_ids = []
    for res in resources:
        id = res["id"]
        action_id = uuid.uuid4()
        await update_manager.send_in_progress(action_id, Id.parse_id(id))
        assert result.code == 200
        deploy_ids.append((res, action_id))

    # Get the status from a resource
    result = await client.get_resource(tid=environment, id=deploy_ids[0][0]["id"], logs=True)
    assert result.code == 200
    logs = {x["action"]: x for x in result.result["logs"]}

    assert "deploy" in logs
    assert logs["deploy"]["finished"] is None
    assert "messages" in logs["deploy"]
    assert len(logs["deploy"]["messages"]) == 1
    assert logs["deploy"]["messages"][0]["msg"] == "Resource deploy started on agent vm1, setting status to deploying"
    assert logs["deploy"]["changes"] is None

    # Finish the deploy
    now = datetime.now()
    for res, action_id in deploy_ids:
        rid = Id.parse_id(res["id"])
        await update_manager.send_deploy_done(
            attribute_hash=util.make_attribute_hash(resource_id=rid.resource_str(), attributes=res),
            result=executor.DeployReport(
                rvid=rid.resource_version_str(),
                action_id=action_id,
                resource_state=const.HandlerResourceState.deployed,
                messages=[],
                changes={"attr1": AttributeStateChange(current=None, desired="test")},
                change=const.Change.purged,
            ),
            state=dto_resource_state.ResourceState(
                compliance=dto_resource_state.Compliance.COMPLIANT,
                last_handler_run=dto_resource_state.HandlerResult.SUCCESSFUL,
                blocked=dto_resource_state.Blocked.NOT_BLOCKED,
                last_deployed=now,
                last_handler_run_compliant=True,
            ),
            started=now,
            finished=now,
        )
    assert await clienthelper.done_count() == 10


async def test_get_resource_on_invalid_resource_id(server, client, environment) -> None:
    """
    Verify that a clear error message is returned when the resource version id passed to the
    get_resource() endpoint has an invalid structure.
    """
    invalid_resource_version_id = "invalid resource version id"
    result = await client.get_resource(tid=environment, id=invalid_resource_version_id)
    assert result.code == 400
    assert f"{invalid_resource_version_id} is not a valid resource version id" in result.result["message"]


async def test_list_versions_limit(client, environment) -> None:
    """
    list_versions rejects a limit lower than 1.
    """
    result = await client.list_versions(tid=environment, start=0, limit=0)
    assert result.code == 400
    assert result.result["message"] == "Invalid request: limit parameter must be at least 1, got 0."

    result = await client.list_versions(tid=environment, start=0, limit=1)
    assert result.code == 200


async def get_module_code_row_counts(environment: str) -> dict[str, int]:
    """
    The number of rows that each of the tables holding the code of the inmanta modules has for the given environment.
    """
    async with data.get_session() as session:
        return {
            table.__tablename__: (
                await session.execute(
                    select(func.count()).select_from(table).where(table.environment == uuid.UUID(environment))
                )
            ).scalar_one()
            for table in (AgentModules, ConfigurationModelModules, InmantaModule, ModuleFiles)
        }


@pytest.mark.parametrize("no_agent", [True])
async def test_clear_environment(client, server, clienthelper, environment):
    """
    Test clearing out an environment
    """
    module = await make_inmanta_module(
        client,
        name="test",
        version="abc",
        python_files={"inmanta_plugins/test/dummy_file.py": "file content"},
        load_on_agents=["agent1"],
    )
    version = await clienthelper.get_version()
    result = await client.put_version(
        tid=environment,
        version=version,
        # A resource for the agent the module is registered for: an agent only exists once a resource is assigned to it.
        resources=[
            {
                "id": f"test::Test[agent1,name=test],v={version}",
                "purged": False,
                "requires": [],
                "name": "test",
            }
        ],
        unknowns=[],
        version_info={},
        module_version_info={module.name: module},
    )
    assert result.code == 200

    result = await client.environment_get(id=environment)
    assert result.code == 200
    versions = await client.list_versions(tid=environment)
    assert versions.code == 200
    assert versions.result["count"] == 1

    assert await get_module_code_row_counts(environment) == {
        "agent_modules": 1,
        "configurationmodel_modules": 1,
        "inmanta_module": 1,
        "module_files": 3,  # The dummy file, the setup.cfg and the pyproject.toml of the module
    }

    # trigger multiple compiles and wait for them to complete in order to test cascade deletion of collapsed compiles (#2350)
    result = await client.notify_change_get(id=environment)
    assert result.code == 200
    result = await client.notify_change_get(id=environment)
    assert result.code == 200
    result = await client.notify_change_get(id=environment)
    assert result.code == 200

    async def compile_done():
        return (await client.is_compiling(environment)).code == 204

    await retry_limited(compile_done, 10)

    # Wait for env directory to appear
    slice = server.get_slice(SLICE_SERVER)
    env_dir = os.path.join(slice._server_storage["server"], environment, "compiler")

    while not os.path.exists(env_dir):
        await asyncio.sleep(0.1)

    result = await client.clear_environment(id=environment)
    assert result.code == 200

    assert not os.path.exists(env_dir)

    result = await client.list_desired_state_versions(tid=environment)
    assert result.code == 200
    assert len(result.result["data"]) == 0
    versions = await client.list_versions(tid=environment)
    assert versions.code == 200
    assert versions.result["count"] == 0

    assert await get_module_code_row_counts(environment) == {
        "agent_modules": 0,
        "configurationmodel_modules": 0,
        "inmanta_module": 0,
        "module_files": 0,
    }


@pytest.mark.parametrize("no_agent", [True])
async def test_delete_version_cleans_up_module_code(client, server, environment, project_default) -> None:
    """
    Deleting a model version cleans up the code of the inmanta modules it used, except for the modules that are still
    used by another model version. A module version is shared by every model version that uses it, so it can only be
    deleted along with the last one. The cleanup stays within the environment of the deleted version: the same module
    version in another environment is a module of its own, with its own rows. A module that no agent loads is pinned by
    the model version like any other, and is cleaned up along with it.
    """
    # A second environment registering the very same module versions: its rows differ from the ones of the first
    # environment in nothing but their environment column.
    result = await client.create_environment(project_id=project_default, name="other")
    assert result.code == 200
    other_environment = result.result["environment"]["id"]

    # Keep every version unreleased: delete_version refuses to delete the active version.
    for env in (environment, other_environment):
        result = await client.set_setting(tid=env, id=AUTO_DEPLOY, value="false")
        assert result.code == 200

    shared_module = await make_inmanta_module(
        client,
        name="shared",
        version="abc",
        python_files={"inmanta_plugins/shared/dummy_file.py": "shared file content"},
        load_on_agents=["agent1"],
    )
    dropped_module = await make_inmanta_module(
        client,
        name="dropped",
        version="def",
        python_files={"inmanta_plugins/dropped/dummy_file.py": "dropped file content"},
        load_on_agents=["agent1"],
    )
    # An editable install module that no agent loads: it is installed on every agent of the versions that use it, so
    # such a version pins it, but it gets no load registration.
    unloaded_module = await make_inmanta_module(
        client,
        name="unloaded",
        version="ghi",
        python_files={"inmanta_plugins/unloaded/dummy_file.py": "unloaded file content"},
        load_on_agents=[],
    )

    async def put_version(tid: str, modules: Sequence[InmantaModuleDTO]) -> int:
        result = await client.reserve_version(tid=tid)
        assert result.code == 200
        version = result.result["data"]
        result = await client.put_version(
            tid=tid,
            version=version,
            resources=[
                {
                    "id": f"test::Test[agent1,name=test],v={version}",
                    "purged": False,
                    "requires": [],
                    "name": "test",
                }
            ],
            unknowns=[],
            version_info={},
            module_version_info={module.name: module for module in modules},
            pip_config=PipConfig(),
        )
        assert result.code == 200, result.result
        return version

    version_1 = await put_version(environment, [shared_module])
    version_2 = await put_version(environment, [shared_module, dropped_module, unloaded_module])
    other_version = await put_version(other_environment, [shared_module, dropped_module])

    # A module registered for no model version at all: the shape of the rows that leaked before this cleanup existed.
    leaked_module = await make_inmanta_module(
        client,
        name="leaked",
        version="jkl",
        python_files={"inmanta_plugins/leaked/dummy_file.py": "leaked file content"},
        load_on_agents=[],
    )
    async with data.Environment.get_connection() as connection:
        for env in (environment, other_environment):
            await CodeRepository(connection).register_modules(
                environment=uuid.UUID(env), modules={leaked_module.name: leaked_module}
            )

    assert await get_module_code_row_counts(environment) == {
        # 1 row per (cm, module_name, agent), for the modules that agent loads: the "unloaded" module has none
        "agent_modules": 3,  # [(v1, shared, agent1), (v2, shared, agent1), (v2, dropped, agent1)]
        "configurationmodel_modules": 4,  # 1 row per (cm, module_name): [(v1, shared), (v2, shared), (v2, dropped),
        # (v2, unloaded)]
        "inmanta_module": 4,  # 1 row per (module_name, module_version): [(shared, abc), (dropped, def),
        # (unloaded, ghi), (leaked, jkl)]
        "module_files": 12,  # 1 dummy file, 1 setup.cfg and 1 pyproject.toml per (module_name, module_version):
        # [(shared, abc), (dropped, def), (unloaded, ghi), (leaked, jkl)]
    }
    assert await get_module_code_row_counts(other_environment) == {
        "agent_modules": 2,  # 1 row per (cm, module_name, agent):
        # [(other_version, shared, agent1), (other_version, dropped, agent1)]
        "configurationmodel_modules": 2,  # 1 row per (cm, module_name): [(other_version, shared), (other_version, dropped)]
        "inmanta_module": 3,  # 1 row per (module_name, module_version): [(shared, abc), (dropped, def), (leaked, jkl)]
        "module_files": 9,  # 1 dummy file, 1 setup.cfg and 1 pyproject.toml per (module_name, module_version):
        # [(shared, abc), (dropped, def), (leaked, jkl)]
    }

    # Version 1 still uses the "shared" module, so only the code of the "dropped", "unloaded" and "leaked" modules are
    # cleaned up.
    result = await client.delete_version(tid=environment, id=version_2)
    assert result.code == 200
    assert await get_module_code_row_counts(environment) == {
        "agent_modules": 1,  # 1 row per (cm, module_name, agent): [(v1, shared, agent1)]
        "configurationmodel_modules": 1,  # 1 row per (cm, module_name): [(v1, shared)]
        "inmanta_module": 1,  # 1 row per (module_name, module_version): [(shared, abc)]
        "module_files": 3,  # 1 dummy file, 1 setup.cfg and 1 pyproject.toml per (module_name, module_version):
        # [(shared, abc)]
    }
    # The other environment is left alone, "leaked" module included.
    assert await get_module_code_row_counts(other_environment) == {
        "agent_modules": 2,
        "configurationmodel_modules": 2,
        "inmanta_module": 3,  # All unchanged, as expected
        "module_files": 9,
    }

    # The last version of the other environment: all of its code goes, and none of the code of the first environment.
    result = await client.delete_version(tid=other_environment, id=other_version)
    assert result.code == 200
    assert await get_module_code_row_counts(environment) == {
        "agent_modules": 1,
        "configurationmodel_modules": 1,
        "inmanta_module": 1,  # All unchanged, as expected
        "module_files": 3,
    }
    assert await get_module_code_row_counts(other_environment) == {
        "agent_modules": 0,
        "configurationmodel_modules": 0,
        "inmanta_module": 0,  # Nothing left, the modules used by other_version were cleaned up, as well as the "leaked" module
        "module_files": 0,
    }

    # Add a second version for the shared module, to make sure deletion is scoped per module version:
    shared_module_xyz = await make_inmanta_module(
        client,
        name="shared",
        version="XYZ",
        python_files={"inmanta_plugins/shared/dummy_file.py": "updated shared file content"},
        load_on_agents=["agent1"],
    )
    version_3 = await put_version(environment, [shared_module_xyz])

    assert await get_module_code_row_counts(environment) == {
        "agent_modules": 2,  # 1 row per (cm, module_name, agent): [(v1, shared, agent1), (v3, shared, agent1)]
        "configurationmodel_modules": 2,  # 1 row per (cm, module_name): [(v1, shared), (v3, shared)]
        "inmanta_module": 2,  # 1 row per (module_name, module_version): [(shared, abc), (shared, xyz)]
        "module_files": 6,  # 1 dummy file, 1 setup.cfg and 1 pyproject.toml per (module_name, module_version):
        # [(shared, abc), (shared, xyz)]
    }
    result = await client.delete_version(tid=environment, id=version_3)
    assert result.code == 200
    assert await get_module_code_row_counts(environment) == {
        "agent_modules": 1,
        "configurationmodel_modules": 1,
        "inmanta_module": 1,  # Only v1, shared should remain
        "module_files": 3,
    }

    # The last version using the "shared" module: its code goes as well.
    result = await client.delete_version(tid=environment, id=version_1)
    assert result.code == 200
    assert await get_module_code_row_counts(environment) == {
        "agent_modules": 0,
        "configurationmodel_modules": 0,
        "inmanta_module": 0,
        "module_files": 0,
    }


async def test_tokens(server_multi, client_multi, environment_multi, request):
    # Test using API tokens

    # Check the parameters of the 'server_multi' fixture
    if request.node.callspec.id in ["SSL", "Normal"]:
        # Generating tokens is not allowed if auth is not enabled
        return

    test_token = client_multi._transport_instance.token
    token = await client_multi.environment_create_token(environment_multi, ["compiler"])
    jot = token.result["data"]

    assert jot != test_token

    client_multi._transport_instance.token = jot

    # try to access a non environment call (global)
    result = await client_multi.stat_file(id="test")
    assert result.code == 404

    result = await client_multi.list_params(environment_multi)
    assert result.code == 200

    # Tokens with the agent client type cannot be created through the API.
    # Hence we create it directly via the encode_token() method.
    agent_jot = auth.encode_token([const.ClientType.agent.value], environment_multi)

    client_multi._transport_instance.token = agent_jot
    result = await client_multi.list_versions(environment_multi)
    assert result.code == 403


async def test_token_without_auth(server, client, environment):
    """Generating a token when auth is not enabled is not allowed"""
    token = await client.environment_create_token(environment, ["api"])
    assert token.code == 400


@pytest.mark.parametrize("auto_start_agent", [True])
async def test_resource_action_log(server, client, environment, clienthelper, snippetcompiler):
    await clienthelper.set_auto_deploy()

    snippetcompiler.setup_for_snippet(
        """\
        import std::testing

        std::testing::NullResource(name="network", agentname="internal")
        """,
        autostd=True,
    )

    version, _ = await snippetcompiler.do_export_and_deploy()

    await clienthelper.wait_for_released(version)
    await clienthelper.wait_for_deployed(version)
    resource_action_log = os.path.join(config.log_dir.get(), f"{opt.server_resource_action_log_prefix.get()}{environment}.log")
    print(resource_action_log)
    logging.root.warning("%s", resource_action_log)

    log = os.path.join(config.log_dir.get(), f"agent-{environment}.log")
    with open(log, "r") as fh:
        for line in fh:
            logging.warning(line)

    assert os.path.isfile(resource_action_log)
    assert os.stat(resource_action_log).st_size != 0
    with open(resource_action_log) as f:
        contents = f.read()
        parts = contents.split(" ")
        # Date and time
        parser.parse(f"{parts[0]} {parts[1]}")


async def test_get_param(server, client, environment):
    metadata = {"key1": "val1", "key2": "val2"}

    await client.set_param(environment, "param", ParameterSource.user, "val", "", metadata, False)
    await client.set_param(environment, "param2", ParameterSource.user, "val2", "", {"a": "b"}, False)

    res = await client.list_params(tid=environment, query={"key1": "val1"})
    assert res.code == 200

    assert datetime.fromisoformat(res.result["now"]).tzinfo is not None

    parameters = res.result["parameters"]
    assert len(parameters) == 1

    metadata_received = parameters[0]["metadata"]
    assert len(metadata_received) == 2
    for k, v in metadata.items():
        assert k in metadata_received
        assert metadata_received[k] == v

    res = await client.list_params(tid=environment, query={})
    assert res.code == 200
    parameters = res.result["parameters"]
    assert len(parameters) == 2


async def test_server_logs_address(server_config, caplog, async_finalizer):
    ibl = InmantaBootloader(configure_logging=True)
    with caplog.at_level(logging.INFO):
        async_finalizer.add(partial(ibl.stop, timeout=15))
        await ibl.start()

        client = Client("client")
        result = await client.create_project("env-test")
        assert result.code == 200
        address = "127.0.0.1"

        log_contains(caplog, "protocol.rest", logging.INFO, f"Server listening on {address}:")


@pytest.fixture
async def postgresql_version_from_db(postgresql_client) -> AsyncIterator[PostgreSQLVersion]:
    yield await PostgreSQLVersion.from_database(postgresql_client)


@pytest.mark.parametrize("db_wait_time", ["2", "0"])
@pytest.mark.parametrize("minimal_pg_version", [0, sys.maxsize])
async def test_bootloader_connect_running_db(
    tmp_path,
    server_config,
    postgres_db,
    caplog,
    db_wait_time: str,
    minimal_pg_version: int,
    postgresql_version_from_db,
    postgresql_client,
    hard_clean_db,
    hard_clean_db_post,
    get_tables_in_db,
):
    """
    Tests that the bootloader can connect to a database and can start for both wait_up values
    """
    config.Config.set("database", "wait_time", db_wait_time)

    required_version = write_compatibility_json_file(dir=tmp_path, minimal_pg_version=minimal_pg_version)
    ibl: InmantaBootloader = InmantaBootloader(configure_logging=True)

    caplog.clear()
    caplog.set_level(logging.DEBUG)

    async def check_db_schema(check_empty: bool = False):
        table_names = await get_tables_in_db()
        if check_empty:
            assert table_names == []
        else:
            # Arbitrary check on some "stable" tables in core schema
            assert "compile" in table_names
            assert "resource_persistent_state" in table_names

    await check_db_schema(check_empty=True)

    def _check_database_connectivity_logs():
        if db_wait_time == "0":
            # If db_wait_time is "0", the wait_for_db method is not called,
            # hence "Successfully connected to the database." log message will not appear.
            log_doesnt_contain(
                caplog,
                "inmanta.server.services.databaseservice",
                logging.INFO,
                "Successfully reached database '%s' at %s:%s."
                % (
                    config.Config.get("database", "name"),
                    config.Config.get("database", "host"),
                    config.Config.get("database", "port"),
                ),
            )
            log_contains(
                caplog,
                "inmanta.server.services.databaseservice",
                logging.DEBUG,
                "Not waiting until the database server is up because database.wait_time option is set to 0.",
            )
        else:
            log_contains(
                caplog,
                "inmanta.server.services.databaseservice",
                logging.INFO,
                "Successfully reached database '%s' at %s:%s."
                % (
                    config.Config.get("database", "name"),
                    config.Config.get("database", "host"),
                    config.Config.get("database", "port"),
                ),
            )
        log_contains(
            caplog,
            "inmanta.server.services.databaseservice",
            logging.INFO,
            "Database replication is not active: couldn't find any standby server directly connected to the primary. "
            "If you intend to use database replication, please check the status and the configuration "
            "of the cluster before restarting the Inmanta server (More info in the 'HA setup' section of the "
            "documentation).",
        )

    try:
        if minimal_pg_version == sys.maxsize:
            unsupported_pg_version_error = (
                f"The database at {postgres_db.host} is using PostgreSQL version "
                f"{postgresql_version_from_db}. This version is not supported by this "
                "version of the Inmanta orchestrator. Please make sure to update to PostgreSQL "
                f"{required_version}."
            )

            with pytest.raises(ServerStartFailure) as exc_info:
                await ibl.start()
                _check_database_connectivity_logs()
                assert unsupported_pg_version_error in str(exc_info.value)

            # Check schema was not updated:
            await check_db_schema(check_empty=True)
            return

        else:
            await ibl.start()
            _check_database_connectivity_logs()
            log_contains(
                caplog,
                "inmanta.server.services.databaseservice",
                logging.INFO,
                f"Database is running PostgreSQL server version {postgresql_version_from_db}.",
            )

        log_contains(
            caplog,
            "inmanta.server.services.databaseservice",
            logging.INFO,
            "Successfully checked database before server start.",
        )
        log_contains(caplog, "inmanta.server.server", logging.INFO, "Starting server endpoint")

        # Check schema was populated:
        await check_db_schema(check_empty=False)

    finally:
        await ibl.stop(timeout=20)


async def test_collation_version_check(server_config, postgres_db, postgresql_client, caplog) -> None:
    """
    Verify that the database check before server start fails when the sort rules of the database's collation changed and
    an index depends on them, and that it records the new version when no index does.

    The database under test uses an ICU collation, because ICU is part of the PostgreSQL build, while a libc collation
    such as en_US.UTF-8 requires that locale to be installed on the database server.
    """
    db_name = "inmanta_collation_check"
    role = "inmanta_collation_check_user"
    checker = DatabaseStatusChecker()

    async def get_recorded_version() -> str:
        return await postgresql_client.fetchval("SELECT datcollversion FROM pg_database WHERE datname = $1", db_name)

    async def set_recorded_version(collation_version: str) -> None:
        """
        Pretend that the indexes were built with the given version of the collation.
        """
        await postgresql_client.execute(
            "UPDATE pg_database SET datcollversion = $1 WHERE datname = $2", collation_version, db_name
        )

    await postgresql_client.execute(
        f"CREATE DATABASE {db_name} LOCALE_PROVIDER icu ICU_LOCALE 'und' LOCALE 'C' TEMPLATE template0"
    )
    db_conn = await asyncpg.connect(
        host=postgres_db.host, port=postgres_db.port, user=postgres_db.user, password=postgres_db.password, database=db_name
    )
    try:
        config.Config.set("database", "name", db_name)
        actual_version = await get_recorded_version()
        assert actual_version is not None
        await db_conn.execute("""
            CREATE TABLE public.tab (c_key varchar COLLATE "C", key varchar, number integer);
            CREATE INDEX tab_c_key_index ON public.tab (c_key);
            CREATE INDEX tab_number_index ON public.tab (number);
            CREATE INDEX tab_key_index ON public.tab (number, key);
            CREATE INDEX tab_lower_c_key_index ON public.tab (lower(c_key));
            CREATE INDEX tab_lower_key_index ON public.tab (lower(key));
            """)

        # Versions match
        await checker.check_database_before_server_start()

        # An index depends on the default collation
        await set_recorded_version("0.1")
        with pytest.raises(ServerStartFailure) as exc_info:
            await checker.check_database_before_server_start()
        message = str(exc_info.value)
        assert f"The sort rules of the collation of database {db_name} changed from version 0.1 to {actual_version}" in message
        assert "may no longer find some of their rows: public.tab_key_index, public.tab_lower_key_index." in message
        assert f"`ALTER DATABASE {db_name} REFRESH COLLATION VERSION;`" in message
        assert "If a rebuild fails on a duplicated value, see the section about upgrading the operating system" in message
        assert await get_recorded_version() == "0.1"

        # Only indexes that compare bytewise or don't index text: a user that doesn't own the database can't record the
        # new version
        await db_conn.execute("DROP INDEX public.tab_key_index, public.tab_lower_key_index")
        await postgresql_client.execute(f"CREATE ROLE {role} LOGIN PASSWORD 'pw'")
        config.Config.set("database", "username", role)
        config.Config.set("database", "password", "pw")
        caplog.clear()
        with caplog.at_level(logging.WARNING):
            await checker.check_database_before_server_start()
        assert f"user {role} can't record the new version" in caplog.text
        assert await get_recorded_version() == "0.1"

        # The owner records the new version
        config.Config.set("database", "username", postgres_db.user)
        config.Config.set("database", "password", postgres_db.password or "")
        await checker.check_database_before_server_start()
        assert await get_recorded_version() == actual_version
    finally:
        await db_conn.close()
        await postgresql_client.execute(f"DROP DATABASE IF EXISTS {db_name}")
        await postgresql_client.execute(f"DROP ROLE IF EXISTS {role}")


async def test_bootloader_start_invalid_compatibility_file(tmp_path, server_config, postgres_db, caplog):
    """
    Make sure a proper exception is raised when an invalid compatibility file is
    being used during server startup.
    """

    # Write an invalid compatibility file (i.e. no 'system_requirements->postgres_version' section)
    json_data = {}
    compatibility_file = os.path.join(tmp_path, "compatibility.json")
    with open(compatibility_file, "w", encoding="utf-8") as fh:
        json.dump(json_data, fh)
    config.Config.set("server", "compatibility_file", compatibility_file)

    ibl: InmantaBootloader = InmantaBootloader(configure_logging=True)

    caplog.set_level(logging.INFO)

    try:
        invalid_compatibility_file_error = (
            "Invalid compatibility file schema. Missing 'system_requirements.postgres_version' section in file: %s"
            % compatibility_file
        )

        with pytest.raises(ServerStartFailure) as exc_info:
            await ibl.start()
            assert invalid_compatibility_file_error in str(exc_info.value)

    finally:
        await ibl.stop(timeout=20)


async def test_bootloader_start_no_compatibility_file(tmp_path, server_config, postgres_db, caplog, postgresql_version_from_db):
    """
    Make sure the minimal postgres version compatibility check is disabled
    when no compatibility file is set.
    """

    ibl: InmantaBootloader = InmantaBootloader(configure_logging=True)

    caplog.set_level(logging.DEBUG)

    try:
        await ibl.start()
        log_contains(
            caplog,
            "inmanta.server.services.databaseservice",
            logging.DEBUG,
            "Not waiting until the database server is up because database.wait_time option is set to 0.",
        )
        log_contains(
            caplog,
            "inmanta.server.services.databaseservice",
            logging.INFO,
            f"Database is running PostgreSQL server version {postgresql_version_from_db}",
        )

        log_contains(caplog, "inmanta.server.server", logging.INFO, "Starting server endpoint")

    finally:
        await ibl.stop(timeout=20)


async def test_get_resource_actions(postgresql_client, client, clienthelper, server, environment, null_agent):
    """
    Test querying resource actions via the API
    """

    agentmanager = server.get_slice(SLICE_AGENT_MANAGER)
    await retry_limited(lambda: len(agentmanager.sessions) == 1, 10)

    version = await clienthelper.get_version()

    resources = []
    for j in range(10):
        resources.append(
            {
                "group": "root",
                "hash": "89bf880a0dc5ffc1156c8d958b4960971370ee6a",
                "id": "std::testing::NullResource[vm1,name=file%d],v=%d" % (j, version),
                "owner": "root",
                "path": "/tmp/file%d" % j,
                "permissions": 644,
                "purged": False,
                "reload": False,
                "requires": [],
            }
        )

    #  adding a resource action with its change field set to "created" to test the get_resource_actions
    #  filtering on resources with changes

    rvid_r1_v1 = f"std::testing::NullResource[agent1,name=file200],v={version}"
    resources.append(
        {
            "group": "root",
            "hash": "89bf880a0dc5ffc1156c8d958b4960971370ee6a",
            "id": rvid_r1_v1,
            "owner": "root",
            "path": "/tmp/file200",
            "permissions": 644,
            "purged": False,
            "reload": False,
            "requires": [],
        }
    )

    res = await client.put_version(
        tid=environment,
        version=version,
        resources=resources,
        unknowns=[],
        version_info={},
        module_version_info={},
    )
    assert res.code == 200

    result = await client.release_version(environment, version)
    assert result.code == 200

    resource_ids_nochange = [x["id"] for x in resources[0:-1]]
    resource_ids_created = [resources[-1]["id"]]

    # Start the deploy
    now = datetime.now().astimezone()
    env = uuid.UUID(environment)
    update_manager = persistence.ToDbUpdateManager(client, env)
    action_id = uuid.uuid4()
    await update_manager.send_in_progress(action_id, Id.parse_id(resource_ids_created[0]))
    # The change of the resource action generated by the `send_in_progress` is only
    # populated when we call `send_deploy_done`, this is a shortcut for testing purposes
    ra = await data.ResourceAction.get_one(environment=env, action_id=action_id)
    await ra.update_fields(change=const.Change.created)

    action_id = uuid.uuid4()
    await data.ResourceAction(
        environment=env,
        version=version,
        resource_version_ids=resource_ids_nochange,
        action_id=uuid.uuid4(),
        action=const.ResourceAction.deploy,
        change=const.Change.nochange,
        started=now,
    ).insert()

    # Get the status from a resource
    result = await client.get_resource_actions(tid=environment)
    assert result.code == 200
    assert len(result.result["data"]) == 3

    result = await client.get_resource_actions(tid=environment, attribute="path")
    assert result.code == 400
    result = await client.get_resource_actions(tid=environment, attribute_value="/tmp/file")
    assert result.code == 400
    result = await client.get_resource_actions(tid=environment, attribute="path", attribute_value="/tmp/file1")
    assert result.code == 200
    assert len(result.result["data"]) == 2
    # Query actions happening earlier than the deploy
    result = await client.get_resource_actions(tid=environment, last_timestamp=now)
    assert result.code == 200
    assert len(result.result["data"]) == 1
    assert result.result["data"][0]["action"] == "store"
    # Query actions happening later than the start of the test case
    result = await client.get_resource_actions(tid=environment, first_timestamp=now - timedelta(minutes=1))
    assert result.code == 200
    assert len(result.result["data"]) == 3
    result = await client.get_resource_actions(tid=environment, first_timestamp=now - timedelta(minutes=1), last_timestamp=now)
    assert result.code == 400
    result = await client.get_resource_actions(tid=environment, action_id=action_id)
    assert result.code == 400
    result = await client.get_resource_actions(tid=environment, first_timestamp=now - timedelta(minutes=1), action_id=action_id)
    assert result.code == 200
    assert len(result.result["data"]) == 3
    result = await client.get_resource_actions(tid=environment, limit=0)
    assert result.code == 400
    assert result.result["message"] == "Invalid request: limit parameter must be at least 1, got 0."

    exclude_changes = [const.Change.nochange.value, const.Change.created.value]
    result = await client.get_resource_actions(tid=environment, exclude_changes=exclude_changes)
    assert result.code == 200
    assert len(result.result["data"]) == 0

    exclude_changes = []
    result = await client.get_resource_actions(tid=environment, exclude_changes=exclude_changes)
    assert result.code == 200
    assert len(result.result["data"]) == 3

    exclude_changes = [const.Change.nochange.value]
    result = await client.get_resource_actions(tid=environment, exclude_changes=exclude_changes)
    assert result.code == 200
    assert len(result.result["data"]) == 1  # only one of the 3 resource_actions has change != nochange

    exclude_changes = ["error"]
    result = await client.get_resource_actions(tid=environment, exclude_changes=exclude_changes)
    assert result.code == 400
    assert "Failed to validate argument" in result.result["message"]


async def test_resource_action_pagination(postgresql_client, client, clienthelper, server, agent):
    """Test querying resource actions via the API, including the pagination links."""
    project = data.Project(name="test")
    await project.insert()

    env = data.Environment(name="dev", project=project.id, repo_url="", repo_branch="")
    await env.insert()

    # Add multiple versions of model
    for i in range(1, 12):
        cm = data.ConfigurationModel(
            environment=env.id,
            version=i,
            date=datetime.now(),
            total=1,
            version_info={},
        )
        await cm.insert()
        resource_set = data.ResourceSet(environment=env.id, id=uuid.uuid4())
        await insert_with_link_to_configuration_model(resource_set, versions=[i])
        res1 = data.Resource.new(
            environment=env.id,
            resource_version_id="std::testing::NullResource[agent1,name=motd],v=%s" % str(i),
            resource_set=resource_set,
            attributes={"attr": [{"a": 1, "b": "c"}], "path": "/etc/motd"},
        )
        await res1.insert()

    # Add resource actions for motd
    motd_first_start_time = datetime.now()
    earliest_action_id = uuid.uuid4()
    resource_action = data.ResourceAction(
        environment=env.id,
        version=1,
        resource_version_ids=[f"std::testing::NullResource[agent1,name=motd],v={1}"],
        action_id=earliest_action_id,
        action=const.ResourceAction.deploy,
        started=motd_first_start_time - timedelta(minutes=1),
    )
    await resource_action.insert()
    resource_action.add_logs([LogLine.log(logging.INFO, "Successfully stored version %(version)d", version=1)])
    await resource_action.save()

    action_ids_with_the_same_timestamp = []
    for i in range(2, 7):
        action_id = uuid.uuid4()
        action_ids_with_the_same_timestamp.append(action_id)
        resource_action = data.ResourceAction(
            environment=env.id,
            version=i,
            resource_version_ids=[f"std::testing::NullResource[agent1,name=motd],v={i}"],
            action_id=action_id,
            action=const.ResourceAction.deploy,
            started=motd_first_start_time,
        )
        await resource_action.insert()
        resource_action.add_logs([LogLine.log(logging.INFO, "Successfully stored version %(version)d", version=i)])
        await resource_action.save()
    action_ids_with_the_same_timestamp = sorted(action_ids_with_the_same_timestamp, reverse=True)
    later_action_id = uuid.uuid4()
    resource_action = data.ResourceAction(
        environment=env.id,
        version=6,
        resource_version_ids=[f"std::testing::NullResource[agent1,name=motd],v={6}"],
        action_id=later_action_id,
        action=const.ResourceAction.deploy,
        started=motd_first_start_time + timedelta(minutes=6),
    )
    await resource_action.insert()
    resource_action.add_logs([LogLine.log(logging.INFO, "Successfully stored version %(version)d", version=6)])
    await resource_action.save()

    result = await client.get_resource_actions(
        tid=env.id,
        resource_type="std::testing::NullResource",
        attribute="path",
        attribute_value="/etc/motd",
        last_timestamp=motd_first_start_time + timedelta(minutes=7),
        limit=2,
    )
    assert result.code == 200
    resource_actions = result.result["data"]
    expected_action_ids = [later_action_id] + action_ids_with_the_same_timestamp[:1]
    assert [uuid.UUID(resource_action["action_id"]) for resource_action in resource_actions] == expected_action_ids

    # Use the next link for pagination
    next_page = result.result["links"]["next"]
    port = opt.server_bind_port.get()
    base_url = f"http://localhost:{port}"
    url = f"{base_url}{next_page}"
    client = AsyncHTTPClient()
    request = HTTPRequest(
        url=url,
        headers={"X-Inmanta-tid": str(env.id)},
    )
    response = await client.fetch(request, raise_error=False)
    assert response.code == 200
    response = json.loads(response.body.decode("utf-8"))
    second_page_action_ids = [uuid.UUID(resource_action["action_id"]) for resource_action in response["data"]]
    assert second_page_action_ids == action_ids_with_the_same_timestamp[1:3]
    next_page = response["links"]["next"]
    url = f"{base_url}{next_page}"
    request.url = url
    response = await client.fetch(request, raise_error=False)
    assert response.code == 200
    response = json.loads(response.body.decode("utf-8"))
    third_page_action_ids = [uuid.UUID(resource_action["action_id"]) for resource_action in response["data"]]
    assert third_page_action_ids == action_ids_with_the_same_timestamp[3:5]
    # Go back to the previous page
    prev_page = response["links"]["prev"]
    url = f"{base_url}{prev_page}"
    request.url = url
    response = await client.fetch(request, raise_error=False)
    assert response.code == 200
    response = json.loads(response.body.decode("utf-8"))
    action_ids = [uuid.UUID(resource_action["action_id"]) for resource_action in response["data"]]
    assert action_ids == second_page_action_ids
    # And back to the third
    prev_page = response["links"]["next"]
    url = f"{base_url}{prev_page}"
    request.url = url
    response = await client.fetch(request, raise_error=False)
    assert response.code == 200
    response = json.loads(response.body.decode("utf-8"))
    action_ids = [uuid.UUID(resource_action["action_id"]) for resource_action in response["data"]]
    assert action_ids == third_page_action_ids


async def test_resource_action_default_limit(postgresql_client, client, clienthelper, environment) -> None:
    """
    Without a limit, get_resource_actions and the logs of get_resource return the 1000 newest resource actions.
    """
    version = await clienthelper.get_version()
    resource_id = "std::testing::NullResource[agent1,name=file1]"
    rvid = f"{resource_id},v={version}"
    await clienthelper.put_version_simple(
        resources=[
            {
                "id": rvid,
                "group": "root",
                "hash": "89bf880a0dc5ffc1156c8d958b4960971370ee6a",
                "owner": "root",
                "path": "/tmp/file1",
                "permissions": 644,
                "purged": False,
                "reload": False,
                "requires": [],
            }
        ],
        version=version,
    )

    # One action more than the default limit, all newer than the store action of put_version
    env_id = uuid.UUID(environment)
    start = datetime.now().astimezone()
    actions = [
        data.ResourceAction(
            environment=env_id,
            version=version,
            resource_version_ids=[rvid],
            action_id=uuid.uuid4(),
            action=const.ResourceAction.deploy,
            started=start + timedelta(seconds=i),
        )
        for i in range(1001)
    ]
    # Unlike ResourceAction.insert, insert_many doesn't link the actions to their resource
    await data.ResourceAction.insert_many(actions)
    await postgresql_client.execute(
        "INSERT INTO public.resourceaction_resource (resource_id, resource_version, environment, resource_action_id)"
        " SELECT $1, $2, $3, unnest($4::uuid[])",
        resource_id,
        version,
        env_id,
        [action.action_id for action in actions],
    )
    newest_action_ids = {action.action_id for action in actions[1:]}

    result = await client.get_resource_actions(tid=environment)
    assert result.code == 200
    assert {uuid.UUID(action["action_id"]) for action in result.result["data"]} == newest_action_ids

    result = await client.get_resource(tid=environment, id=rvid, logs=True)
    assert result.code == 200
    assert {uuid.UUID(action["action_id"]) for action in result.result["logs"]} == newest_action_ids

    result = await client.get_resource(tid=environment, id=rvid, logs=True, log_limit=0)
    assert result.code == 400
    assert result.result["message"] == "Invalid request: limit parameter must be at least 1, got 0."

    result = await client.get_resource(tid=environment, id=rvid, logs=True, log_limit=1001)
    assert result.code == 400
    assert result.result["message"] == "Invalid request: limit parameter can not exceed 1000, got 1001."


@pytest.mark.parametrize("no_agent", [True])
async def test_send_in_progress(server, client, environment, agent):
    """
    Ensure that the `ToDbUpdateManager.send_in_progress()` method outputs the expected ResourceActions
    """
    env_id = uuid.UUID(environment)

    model_version = 1
    cm = data.ConfigurationModel(
        environment=env_id,
        version=model_version,
        date=datetime.now().astimezone(),
        total=1,
        version_info={},
    )
    await cm.insert()

    model_version = 1
    rvid_r1 = "std::testing::NullResource[agent1,name=file1]"
    rvid_r2 = "std::testing::NullResource[agent1,name=file2]"
    rvid_r3 = "std::testing::NullResource[agent1,name=file3]"
    rvid_r1_v1 = f"{rvid_r1},v={model_version}"
    rvid_r2_v1 = f"{rvid_r2},v={model_version}"
    rvid_r3_v1 = f"{rvid_r3},v={model_version}"

    async def make_resource_with_last_non_deploying_status(
        last_non_deploying_status: const.NonDeployingResourceState,
        resource_version_id: str,
        attributes: dict[str, object],
        version: int,
    ) -> None:
        resource_set = data.ResourceSet(environment=env_id, id=uuid.uuid4())
        await insert_with_link_to_configuration_model(resource_set, versions=[version])
        r1 = data.Resource.new(
            environment=env_id,
            resource_version_id=resource_version_id,
            resource_set=resource_set,
            attributes=attributes,
        )
        await r1.insert()
        await data.ResourcePersistentState.populate_for_version(environment=uuid.UUID(environment), model_version=version)
        await data.ResourcePersistentState.update_persistent_state(
            environment=uuid.UUID(environment),
            resource_id=r1.resource_id,
            last_handler_run_at=datetime.now(tz=UTC),
            last_non_deploying_status=last_non_deploying_status,
        )

    await make_resource_with_last_non_deploying_status(
        last_non_deploying_status=const.NonDeployingResourceState.skipped,
        resource_version_id=rvid_r1_v1,
        attributes={"purge_on_delete": False, "requires": [rvid_r2, rvid_r3]},
        version=model_version,
    )
    await make_resource_with_last_non_deploying_status(
        last_non_deploying_status=const.NonDeployingResourceState.deployed,
        resource_version_id=rvid_r2_v1,
        attributes={"purge_on_delete": False, "requires": []},
        version=model_version,
    )
    await make_resource_with_last_non_deploying_status(
        last_non_deploying_status=const.NonDeployingResourceState.failed,
        resource_version_id=rvid_r3_v1,
        attributes={"purge_on_delete": False, "requires": []},
        version=model_version,
    )

    action_id = uuid.uuid4()

    update_manager = persistence.ToDbUpdateManager(client, env_id)
    await update_manager.send_in_progress(action_id, Id.parse_id(rvid_r1_v1))

    # Ensure that both API calls result in the same behavior
    result = await client.get_resource_actions(tid=env_id)
    assert result.code == 200
    assert len(result.result["data"]) == 1
    resource_action = result.result["data"][0]
    assert resource_action["environment"] == str(env_id)
    assert resource_action["version"] == model_version
    assert resource_action["resource_version_ids"] == [rvid_r1_v1]
    assert resource_action["action_id"] == str(action_id)
    assert resource_action["action"] == const.ResourceAction.deploy
    assert resource_action["started"] is not None
    assert resource_action["finished"] is None
    assert resource_action["status"] == const.ResourceState.deploying
    assert resource_action["changes"] is None
    assert resource_action["change"] is None


async def test_send_in_progress_action_id_conflict(server, client, environment, agent):
    """
    Ensure proper error handling when the same action_id is provided twice to the `ToDbUpdateManager.send_in_progress()` method.
    """
    env_id = uuid.UUID(environment)

    model_version = 1
    cm = data.ConfigurationModel(
        environment=env_id,
        version=model_version,
        date=datetime.now().astimezone(),
        total=1,
        version_info={},
    )
    await cm.insert()

    model_version = 1
    rvid_r1_v1 = ResourceVersionIdStr(f"std::testing::NullResource[agent1,name=file1],v={model_version}")

    resource_set = data.ResourceSet(environment=env_id, id=uuid.uuid4())
    await insert_with_link_to_configuration_model(resource_set, versions=[model_version])
    await data.Resource.new(
        environment=env_id,
        resource_version_id=rvid_r1_v1,
        resource_set=resource_set,
        attributes={"purge_on_delete": False, "requires": []},
    ).insert()

    await data.ResourcePersistentState.populate_for_version(environment=uuid.UUID(environment), model_version=model_version)

    action_id = uuid.uuid4()
    update_manager = persistence.ToDbUpdateManager(client, env_id)

    async def execute_send_in_progress(expect_exception: bool, resulting_nr_resource_actions: int) -> None:
        try:
            await update_manager.send_in_progress(action_id, Id.parse_id(rvid_r1_v1))
        except ValueError:
            assert expect_exception
        else:
            assert not expect_exception

        result = await client.get_resource_actions(tid=env_id)
        assert result.code == 200
        assert len(result.result["data"]) == resulting_nr_resource_actions

    await execute_send_in_progress(expect_exception=False, resulting_nr_resource_actions=1)
    await execute_send_in_progress(expect_exception=True, resulting_nr_resource_actions=1)


async def test_send_deploy_done(server, client, environment, null_agent, caplog, clienthelper):
    """
    Ensure that the `send_deploy_done` method emits the expected ResourceActions
    """
    result = await client.set_setting(environment, "auto_deploy", True)
    assert result.code == 200

    env_id = uuid.UUID(environment)
    model_version = await clienthelper.get_version()
    rid_r1 = ResourceIdStr("std::testing::NullResource[agent1,name=file1]")
    rvid_r1_v1 = ResourceVersionIdStr(f"{rid_r1},v={model_version}")
    attributes_r1 = {
        "name": "file1",
        "id": f"std::testing::NullResource[agent1,name=file1],v={model_version}",
        "purge_on_delete": False,
        "purged": True,
        "requires": [],
    }
    await clienthelper.put_version_simple(resources=[attributes_r1], version=model_version, wait_for_released=True)

    # Add parameter for resource
    parameter_id = "test_param"
    result = await client.set_param(
        tid=env_id,
        id=parameter_id,
        source=const.ParameterSource.user,
        value="val",
        resource_id="std::testing::NullResource[agent1,name=file1]",
    )
    assert result.code == 200

    update_manager = persistence.ToDbUpdateManager(client, env_id)
    action_id = uuid.uuid4()
    await update_manager.send_in_progress(action_id, Id.parse_id(rvid_r1_v1))

    # Assert initial state
    result = await client.get_resource_actions(tid=env_id)
    assert result.code == 200, result.result
    deploy_resource_actions = [r for r in result.result["data"] if r["action"] == const.ResourceAction.deploy.value]
    assert len(deploy_resource_actions) == 1
    resource_action = deploy_resource_actions[0]
    assert resource_action["environment"] == str(env_id)
    assert resource_action["version"] == model_version
    assert resource_action["resource_version_ids"] == [rvid_r1_v1]
    assert resource_action["action_id"] == str(action_id)
    assert resource_action["action"] == const.ResourceAction.deploy
    assert resource_action["started"] is not None
    assert resource_action["finished"] is None
    assert resource_action["status"] == const.ResourceState.deploying
    assert resource_action["changes"] is None
    assert resource_action["change"] is None

    result = await client.get_resource(tid=env_id, id=rvid_r1_v1)
    assert result.code == 200, result.result

    caplog.clear()
    with caplog.at_level(logging.DEBUG):
        # Mark deployment as done
        now = datetime.now().astimezone()
        messages = [
            LogLine.log(level=const.LogLevel.DEBUG, msg="message", timestamp=now, keyword=123, none=None),
            LogLine.log(level=const.LogLevel.INFO, msg="test", timestamp=now),
        ]
        await update_manager.send_deploy_done(
            attribute_hash=util.make_attribute_hash(resource_id=rid_r1, attributes=attributes_r1),
            result=executor.DeployReport(
                rvid=rvid_r1_v1,
                action_id=action_id,
                resource_state=const.HandlerResourceState.deployed,
                messages=messages,
                changes={
                    "attr1": AttributeStateChange(current=None, desired="test"),
                    "attr2": AttributeStateChange(current="old", desired="new"),
                },
                change=const.Change.purged,
            ),
            state=dto_resource_state.ResourceState(
                compliance=dto_resource_state.Compliance.COMPLIANT,
                last_handler_run=dto_resource_state.HandlerResult.SUCCESSFUL,
                blocked=dto_resource_state.Blocked.NOT_BLOCKED,
                last_deployed=now,
                last_handler_run_compliant=True,
            ),
            started=now,
            finished=now,
        )

    result = await client.get_resource_actions(tid=env_id)
    assert result.code == 200, result.result
    deploy_resource_actions = [r for r in result.result["data"] if r["action"] == const.ResourceAction.deploy.value]
    assert len(deploy_resource_actions) == 1
    resource_action = deploy_resource_actions[0]
    assert resource_action["environment"] == str(env_id)
    assert resource_action["version"] == model_version
    assert resource_action["resource_version_ids"] == [rvid_r1_v1]
    assert resource_action["action_id"] == str(action_id)
    assert resource_action["action"] == const.ResourceAction.deploy
    assert resource_action["started"] is not None
    assert resource_action["finished"] is not None

    expected_timestamp = now.astimezone().isoformat(timespec="microseconds")

    expected_resource_action_messages = [
        {
            "level": const.LogLevel.DEBUG.name,
            "msg": "message",
            "args": [],
            "kwargs": {"keyword": 123, "none": None},
            "timestamp": expected_timestamp,
        },
        {
            "level": const.LogLevel.INFO.name,
            "msg": "test",
            "args": [],
            "kwargs": {},
            "timestamp": expected_timestamp,
        },
    ]
    assert resource_action["messages"] == expected_resource_action_messages
    assert resource_action["status"] == const.ResourceState.deployed
    assert resource_action["changes"] == {
        rvid_r1_v1: {
            "attr1": AttributeStateChange(current=None, desired="test").dict(),
            "attr2": AttributeStateChange(current="old", desired="new").dict(),
        }
    }
    assert resource_action["change"] == const.Change.purged.value

    result = await client.resource_details(tid=env_id, rid=rid_r1)
    assert result.code == 200, result.result
    assert result.result["data"]["status"] == const.ResourceState.deployed

    result = await client.get_version(tid=env_id, id=1)
    assert result.code == 200, result.result

    # parameter was deleted due to purge operation
    result = await client.list_params(tid=env_id)
    assert result.code == 200
    assert len(result.result["parameters"]) == 0

    # A new send_deploy_done call for the same action_id should result in a ValueError
    with pytest.raises(ValueError):
        await update_manager.send_deploy_done(
            attribute_hash=util.make_attribute_hash(resource_id=rid_r1, attributes=attributes_r1),
            result=executor.DeployReport(
                rvid=rvid_r1_v1,
                action_id=action_id,
                resource_state=const.HandlerResourceState.deployed,
                messages=[],
                changes={"attr1": AttributeStateChange(current="test", desired="test2")},
                change=const.Change.created,
            ),
            state=dto_resource_state.ResourceState(
                compliance=dto_resource_state.Compliance.COMPLIANT,
                last_handler_run=dto_resource_state.HandlerResult.SUCCESSFUL,
                blocked=dto_resource_state.Blocked.NOT_BLOCKED,
                last_deployed=datetime.now().astimezone(),
                last_handler_run_compliant=True,
            ),
            started=datetime.now().astimezone(),
            finished=datetime.now().astimezone(),
        )


async def test_send_deploy_done_error_handling(server, client, environment, agent):
    env_id = uuid.UUID(environment)
    update_manager = persistence.ToDbUpdateManager(client, uuid.UUID(environment))

    model_version = 1
    cm = data.ConfigurationModel(
        environment=env_id,
        version=model_version,
        date=datetime.now().astimezone(),
        total=1,
        version_info={},
    )
    await cm.insert()

    rvid_r1_v1 = ResourceVersionIdStr(f"std::testing::NullResource[agent1,name=file1],v={model_version}")

    resource_set = data.ResourceSet(environment=env_id, id=uuid.uuid4())
    await insert_with_link_to_configuration_model(resource_set, versions=[model_version])
    # Create resource
    await data.Resource.new(
        environment=env_id,
        resource_version_id=rvid_r1_v1,
        resource_set=resource_set,
        attributes={"purge_on_delete": False, "requires": []},
    ).insert()

    # Resource action doesn't exist
    with pytest.raises(ValueError) as exec_info:
        await update_manager.send_deploy_done(
            attribute_hash="",
            result=executor.DeployReport(
                rvid=rvid_r1_v1,
                action_id=uuid.uuid4(),
                resource_state=const.HandlerResourceState.deployed,
                messages=[],
                changes={},
                change=const.Change.nochange,
            ),
            state=dto_resource_state.ResourceState(
                compliance=dto_resource_state.Compliance.COMPLIANT,
                last_handler_run=dto_resource_state.HandlerResult.SUCCESSFUL,
                blocked=dto_resource_state.Blocked.NOT_BLOCKED,
                last_deployed=datetime.now().astimezone(),
                last_handler_run_compliant=True,
            ),
            started=datetime.now().astimezone(),
            finished=datetime.now().astimezone(),
        )
    assert "No resource action exists for action_id" in str(exec_info.value)


async def test_start_location_no_redirect(server):
    """
    Ensure that there is no redirection for the "start" location. (issue #3497)
    """
    port = opt.server_bind_port.get()
    base_url = f"http://localhost:{port}/"
    http_client = AsyncHTTPClient()
    request = HTTPRequest(
        url=base_url,
    )
    response = await http_client.fetch(request, raise_error=False)
    assert base_url == response.effective_url


@pytest.mark.parametrize("path", ["", "/", "/test"])
async def test_redirect_dashboard_to_console(server, path):
    """
    Ensure that there is a redirection from the dashboard to the webconsole
    """
    port = opt.server_bind_port.get()
    base_url = f"http://localhost:{port}/dashboard{path}"
    result_url = f"http://localhost:{port}/console{path}"
    http_client = AsyncHTTPClient()
    request = HTTPRequest(
        url=base_url,
    )
    response = await http_client.fetch(request, raise_error=False)
    assert result_url == response.effective_url


@pytest.mark.parametrize("env1_halted", [True, False])
@pytest.mark.parametrize("env2_halted", [True, False])
async def test_cleanup_old_agents(server, client, env1_halted, env2_halted):
    """
    This test is testing the functionality of cleaning up old agents in the database.
    The test creates 2 environments and adds agents with various properties (some used in a version
    and some with the primary ID set), and then tests that the cleanup function correctly removes
    only the agents that meet the criteria for deletion. Also verifies that only agents in envs that
    are not halted are cleaned up
    """

    project = data.Project(name="test")
    await project.insert()

    env1 = data.Environment(name="env1", project=project.id)
    await env1.insert()
    env2 = data.Environment(name="env2", project=project.id)
    await env2.insert()

    if env1_halted:
        result = await client.halt_environment(env1.id)
        assert result.code == 200
    if env2_halted:
        result = await client.halt_environment(env2.id)
        assert result.code == 200

    version = 1
    await data.ConfigurationModel(
        environment=env1.id,
        version=version,
        date=datetime.now(),
        total=1,
        released=True,
        version_info={},
    ).insert()

    name = "file1"
    resource_id = f"std::testing::NullResource[agent4,name={name}]"

    resource_set = data.ResourceSet(environment=env1.id, id=uuid.uuid4())
    await insert_with_link_to_configuration_model(resource_set, versions=[version])
    await data.Resource.new(
        environment=env1.id,
        resource_version_id=ResourceVersionIdStr(f"{resource_id},v={version}"),
        resource_set=resource_set,
        attributes={"name": name},
    ).insert()

    # should get purged: not used by any resource
    await data.Agent(
        environment=env1.id,
        name="agent1",
        paused=False,
    ).insert()
    # should get purged: not used by any resource
    await data.Agent(environment=env1.id, name="agent2", paused=False).insert()
    # should not get purged as it is used in a version of the ConfigurationModel
    await data.Agent(
        environment=env1.id,
        name="agent4",
        paused=False,
    ).insert()
    # agent with "agent2" as name but in another env will get purged:
    await data.Agent(
        environment=env2.id,
        name="agent2",
        paused=False,
    ).insert()
    # agent with "agent1" as name but in another env will get purged:
    await data.Agent(
        environment=env2.id,
        name="agent1",
        paused=False,
    ).insert()

    agents_before_purge = await data.Agent.get_list()
    assert len(agents_before_purge) == 5

    await server.get_slice(SLICE_ORCHESTRATION)._purge_versions()

    agents_after_purge = [(agent.environment, agent.name) for agent in await data.Agent.get_list()]
    # In env1: agent1 and agent2 are not used by resources -> purged (unless halted)
    # In env1: agent4 is used by resources -> kept
    number_agents_env1_after_purge = 3 if env1_halted else 1
    number_agents_env2_after_purge = 2 if env2_halted else 0
    assert len(agents_after_purge) == number_agents_env1_after_purge + number_agents_env2_after_purge
    if not (env1_halted or env2_halted):
        expected_agents_after_purge = [
            (env1.id, "agent4"),
        ]
        assert sorted(agents_after_purge) == sorted(expected_agents_after_purge)


@pytest.mark.parametrize("v1_partial,v2_partial", [(False, False), (False, True)])
# the other two cases require a race condition to trigger
# as put_partial determines its own version number
async def test_put_stale_version(client, server, environment, clienthelper, caplog, v1_partial, v2_partial):
    """Put a version in with auto deploy on that is already stale"""
    await client.set_setting(environment, AUTO_DEPLOY, True)

    v0 = await clienthelper.get_version()
    v1 = await clienthelper.get_version()
    v2 = await clienthelper.get_version()

    async def put_version(version: int) -> int:
        partial = (version == v1 and v1_partial) or (version == v2 and v2_partial)

        if partial:
            version = 0

        resource_id = "test::Resource[agent1,key=key1]"
        resources = [
            {
                "id": f"{resource_id},v={version}",
                "att": "val",
                "send_event": False,
                "purged": False,
                "requires": [],
            }
        ]

        if partial:
            result = await client.put_partial(
                tid=environment,
                resources=resources,
                unknowns=[],
                version_info={},
                module_version_info={},
            )
            assert result.code == 200
            return result.result["data"]
        else:
            result = await client.put_version(
                tid=environment,
                version=version,
                resources=resources,
                unknowns=[],
                version_info={},
                module_version_info={},
            )
            assert result.code == 200
            return version

    v0 = await put_version(v0)
    await retry_limited(functools.partial(clienthelper.is_released, v0), timeout=1, interval=0.05)
    v2 = await put_version(v2)
    await retry_limited(functools.partial(clienthelper.is_released, v2), timeout=1, interval=0.05)
    v1 = await put_version(v1)
    # give it time to attempt to be release
    await asyncio.sleep(0.1)
    assert not await clienthelper.is_released(v1)


async def test_set_fact_v2(
    server,
    client,
    clienthelper,
    environment,
):
    """
    Test the set_fact endpoint. First create a fact with expires set to true.
    Then set expires to false for the same fact.
    """
    version = await clienthelper.get_version()
    resource_id = "test::MyDiscoveryResource[discovery_agent,key=key1]"
    resource_version_id = f"{resource_id},v={version}"

    resources = [
        {
            "key": "key1",
            "id": resource_version_id,
            "send_event": True,
            "purged": False,
            "requires": [],
        }
    ]

    # Put a new version containing a resource with id=resource_id, to make sure the fact is not cleaned up.
    result = await client.put_version(
        tid=environment,
        version=version,
        resources=resources,
        unknowns=[],
        version_info={},
        module_version_info={},
    )
    assert result.code == 200

    result = await client.set_fact(
        tid=environment,
        name="test",
        source=ParameterSource.fact.value,
        value="value1",
        resource_id="test::MyDiscoveryResource[discovery_agent,key=key1]",
    )

    assert result.code == 200
    fact = result.result["data"]
    assert fact["expires"] is True

    result = await client.get_facts(
        tid=environment,
        rid="test::MyDiscoveryResource[discovery_agent,key=key1]",
    )
    assert result.code == 200
    assert len(result.result["data"]) == 1
    assert result.result["data"][0] == fact

    result = await client.set_fact(
        tid=environment,
        name="test",
        source=ParameterSource.fact.value,
        value="value1",
        resource_id="test::MyDiscoveryResource[discovery_agent,key=key1]",
        expires=False,
    )
    assert result.code == 200
    fact = result.result["data"]
    assert fact["expires"] is False

    result = await client.get_facts(
        tid=environment,
        rid="test::MyDiscoveryResource[discovery_agent,key=key1]",
    )
    assert result.code == 200
    assert len(result.result["data"]) == 1
    assert result.result["data"][0] == fact


async def test_set_parameter_json_metadata(server, client, environment):
    """
    The metadata of a parameter or a fact can hold any json value, not only strings.
    """
    metadata = {"values": ["a", "b"], "nested": {"count": 1}, "flag": True}
    result = await client.set_parameter(
        tid=environment, name="param", source=ParameterSource.user, value="val", metadata=metadata
    )
    assert result.code == 200, result.result
    assert result.result["data"]["metadata"] == metadata

    result = await client.get_parameters(tid=environment)
    assert result.code == 200
    assert [parameter["metadata"] for parameter in result.result["data"]] == [metadata]


async def test_set_param_v2(server, client, environment):
    """
    Test the set_parameter endpoint. Create a parameters and verify that expires is set to false.
    Also test we can modify it and create a second one.
    """

    result = await client.set_parameter(
        tid=environment,
        name="param",
        source=ParameterSource.user,
        value="val",
        metadata={"key1": "val1", "key2": "val2"},
        recompile=False,
    )

    assert result.code == 200

    res = await client.list_params(tid=environment, query={})
    assert res.code == 200
    parameters = res.result["parameters"]
    assert len(parameters) == 1
    assert parameters[0]["name"] == "param"
    assert parameters[0]["value"] == "val"
    assert parameters[0]["expires"] is False

    await client.set_parameter(
        tid=environment,
        name="param",
        source=ParameterSource.user,
        value="val2",
        metadata={"key1": "val1", "key2": "val2"},
        recompile=False,
    )
    assert result.code == 200

    res = await client.list_params(tid=environment, query={})
    assert res.code == 200
    parameters = res.result["parameters"]
    assert len(parameters) == 1
    assert parameters[0]["name"] == "param"
    assert parameters[0]["value"] == "val2"
    assert parameters[0]["expires"] is False

    await client.set_parameter(
        tid=environment, name="param2", source=ParameterSource.user, value="val3", metadata={}, recompile=False
    )
    assert result.code == 200

    res = await client.list_params(tid=environment, query={})
    assert res.code == 200
    parameters = res.result["parameters"]
    assert len(parameters) == 2


async def test_delete_active_version(client, clienthelper, server, environment, null_agent):
    """
    Test that the active version cannot be deleted
    """
    version = await clienthelper.get_version()
    assert version == 1
    res1 = "test::Resource[agent1,key=key1]"
    res2 = "test::Resource[agent1,key=key2]"
    resources = [
        {"key": "key1", "value": "value", "id": f"{res1},v={version}", "requires": [], "purged": False, "send_event": False},
        {"key": "key2", "value": "value", "id": f"{res2},v={version}", "requires": [], "purged": False, "send_event": False},
    ]

    await clienthelper.put_version_simple(resources, version)

    result = await client.release_version(environment, version)
    assert result.code == 200

    # Remove version 1
    result = await client.delete_version(tid=environment, id=version)
    assert result.code == 400
    assert result.result["message"] == "Invalid request: Cannot delete the active version"


def write_compatibility_json_file(dir: str, minimal_pg_version: int) -> PostgreSQLVersion:
    compatibility_file = os.path.join(dir, "compatibility.json")
    json_data = {"system_requirements": {"postgres_version": minimal_pg_version}}
    with open(compatibility_file, "w", encoding="utf-8") as fh:
        json.dump(json_data, fh)

    config.Config.set("server", "compatibility_file", compatibility_file)

    required_version = PostgreSQLVersion.from_compatibility_file()

    return required_version


@pytest.mark.parametrize("minimal_pg_version", [0, sys.maxsize])
async def test_postgresqlversion_comparison(tmp_path, minimal_pg_version, postgresql_version_from_db):
    """
    Unit test for the PostgreSQLVersion utility class. This test checks the 'from_database' and the
    'from_compatibility_file' constructors as well as the class' comparison operator.
    """
    required_version = write_compatibility_json_file(dir=tmp_path, minimal_pg_version=minimal_pg_version)
    installed_version = postgresql_version_from_db

    if minimal_pg_version == 0:
        assert installed_version > required_version
    else:
        assert installed_version < required_version


async def test_postgresqlversion(tmp_path):
    """
    Unit test for the PostgreSQLVersion utility class. This test checks the correct parsing and conversion of
    the human-readable version (set in the compatibility file) into a machine-readable version by the 'from_compatibility_file'
    constructor.
    """
    human_readable_input = ["13", "16.10", "17.6"]
    expected_machine_readable_output = [130_000, 160_010, 170_006]

    for _input, _output in zip(human_readable_input, expected_machine_readable_output):
        version = write_compatibility_json_file(dir=tmp_path, minimal_pg_version=_input)
        assert version.version == _output
