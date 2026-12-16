"""
Copyright 2021 Inmanta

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

import datetime
import uuid
from datetime import timezone

import pytest

import utils
from inmanta import const, data, resources, util
from inmanta.agent import executor
from inmanta.deploy import persistence
from inmanta.dto import resource as dto_resource
from inmanta.dto import resource_state as dto_resource_state
from inmanta.server import SLICE_RESOURCE
from inmanta.types import ResourceIdStr, ResourceVersionIdStr


@pytest.fixture
async def resource_deployer(client, environment, null_agent):
    env_id = uuid.UUID(environment)
    update_manager = persistence.ToDbUpdateManager(client, env_id)

    class ResourceDeploymentHelperFunctions:
        @classmethod
        async def start_deployment(cls, rvid: ResourceVersionIdStr) -> uuid.UUID:
            action_id = uuid.uuid4()
            await update_manager.send_in_progress(action_id, resources.Id.parse_id(rvid))
            return action_id

        @classmethod
        async def deployment_finished(
            cls,
            rvid: ResourceVersionIdStr,
            action_id: uuid.UUID,
            attribute_hash: str,
            change: const.Change = const.Change.created,
            status: const.HandlerResourceState = const.HandlerResourceState.deployed,
            deployment_result: dto_resource_state.HandlerResult = dto_resource_state.HandlerResult.SUCCESSFUL,
        ) -> None:
            await update_manager.send_deploy_done(
                attribute_hash=attribute_hash,
                result=executor.DeployReport(
                    rvid=rvid,
                    action_id=action_id,
                    resource_state=status,
                    messages=[],
                    changes={},
                    change=change,
                ),
                state=dto_resource_state.ResourceState(
                    compliance=dto_resource_state.Compliance.COMPLIANT,
                    last_handler_run=deployment_result,
                    blocked=dto_resource_state.Blocked.NOT_BLOCKED,
                    last_deployed=datetime.datetime.now().astimezone(),
                    last_handler_run_compliant=True,
                ),
                # not completely accurate but the exact time only really matters for some specifics of event propagation
                # so we keep the interface simple
                started=datetime.datetime.now().astimezone(),
                finished=datetime.datetime.now().astimezone(),
            )

        @classmethod
        async def deploy_resource(
            cls,
            rvid: ResourceVersionIdStr,
            attribute_hash: str,
            change: const.Change = const.Change.created,
            status: const.HandlerResourceState = const.HandlerResourceState.deployed,
            deployment_result: dto_resource_state.HandlerResult = dto_resource_state.HandlerResult.SUCCESSFUL,
        ) -> None:
            action_id = await cls.start_deployment(rvid)
            await cls.deployment_finished(rvid, action_id, attribute_hash, change, status, deployment_result)

    # Disable AUTO_DEPLOY
    result = await client.environment_settings_set(tid=environment, id=data.AUTO_DEPLOY, value=False)
    assert result.code == 200

    yield ResourceDeploymentHelperFunctions


async def test_events_api_endpoints_basic_case(server, client, environment, clienthelper, null_agent, resource_deployer):
    """
    Test whether the `get_resource_events` and the `resource_did_dependency_change`
    endpoints behave as expected
    """
    await clienthelper.set_auto_deploy(auto=True)
    version = await clienthelper.get_version()

    # a name that is hard to parse
    rid = r"""exec::Run[agent1,command=sh -c "git _%\/ clone \"https://codis.git\"  && chown -R centos:centos "]"""
    rid_r1_v1 = ResourceIdStr(rid)
    rvid_r1_v1 = ResourceVersionIdStr(f"{rid_r1_v1},v={version}")
    rid_r2_v1 = ResourceIdStr("std::testing::NullResource[agent1,name=file2]")
    rvid_r2_v1 = ResourceVersionIdStr(f"{rid_r2_v1},v={version}")
    rid_r3_v1 = ResourceIdStr("std::testing::NullResource[agent1,name=file3]")
    rvid_r3_v1 = ResourceVersionIdStr(f"{rid_r3_v1},v={version}")
    resources = [
        {"name": "file1", "id": rvid_r1_v1, "requires": [rvid_r2_v1, rvid_r3_v1], "purged": False, "send_event": False},
        {"name": "file2", "id": rvid_r2_v1, "requires": [], "purged": False, "send_event": False},
        {"name": "file3", "id": rvid_r3_v1, "requires": [], "purged": False, "send_event": False},
    ]
    attribute_has_r1 = util.make_attribute_hash(rid_r1_v1, resources[0])
    attribute_has_r2 = util.make_attribute_hash(rid_r2_v1, resources[1])
    attribute_has_r3 = util.make_attribute_hash(rid_r3_v1, resources[2])

    await clienthelper.put_version_simple(resources, version, wait_for_released=True)

    client = null_agent.session.get_client()

    result = await client.get_resource_events(tid=environment, rvid=rvid_r1_v1)
    assert result.code == 400, result.result
    assert "Fetching resource events only makes sense when the resource is currently deploying" in result.result["message"]
    result = await client.resource_did_dependency_change(tid=environment, rvid=rvid_r1_v1)
    assert result.code == 400
    assert "Fetching resource events only makes sense when the resource is currently deploying" in result.result["message"]

    # Perform deployment
    await resource_deployer.deploy_resource(rvid=rvid_r2_v1, attribute_hash=attribute_has_r2)
    await resource_deployer.deploy_resource(
        rvid=rvid_r3_v1, attribute_hash=attribute_has_r3, status=const.HandlerResourceState.failed
    )
    action_id = await resource_deployer.start_deployment(rvid=rvid_r1_v1)

    # Verify that events exist
    result = await client.get_resource_events(tid=environment, rvid=rvid_r1_v1)
    assert result.code == 200
    assert len(result.result["data"]) == 2
    assert len(result.result["data"][rid_r2_v1]) == 1
    assert result.result["data"][rid_r2_v1][0]["action"] == const.ResourceAction.deploy
    assert result.result["data"][rid_r2_v1][0]["status"] == const.ResourceState.deployed
    assert len(result.result["data"][rid_r3_v1]) == 1
    assert result.result["data"][rid_r3_v1][0]["action"] == const.ResourceAction.deploy
    assert result.result["data"][rid_r3_v1][0]["status"] == const.ResourceState.failed
    result = await client.resource_did_dependency_change(tid=environment, rvid=rvid_r1_v1)
    assert result.code == 200
    assert result.result["data"]

    # Finish first deployment
    await resource_deployer.deployment_finished(rvid=rvid_r1_v1, attribute_hash=attribute_has_r1, action_id=action_id)

    # Start new deployment r1
    action_id = await resource_deployer.start_deployment(rvid=rvid_r1_v1)

    # Assert no events anymore
    result = await client.get_resource_events(tid=environment, rvid=rvid_r1_v1)
    assert result.code == 200
    assert len(result.result["data"]) == 2
    assert len(result.result["data"][rid_r2_v1]) == 0
    assert len(result.result["data"][rid_r3_v1]) == 0
    result = await client.resource_did_dependency_change(tid=environment, rvid=rvid_r1_v1)
    assert result.code == 200
    assert not result.result["data"]

    # Finish deployment r1
    await resource_deployer.deployment_finished(rvid=rvid_r1_v1, attribute_hash=attribute_has_r1, action_id=action_id)

    # Deploy r2 and r3, but no changes occurred.
    await resource_deployer.deploy_resource(rvid=rvid_r2_v1, attribute_hash=attribute_has_r2, change=const.Change.nochange)
    await resource_deployer.deploy_resource(rvid=rvid_r3_v1, attribute_hash=attribute_has_r3, change=const.Change.nochange)

    # Start new deployment r1
    action_id = await resource_deployer.start_deployment(rvid=rvid_r1_v1)

    # Ensure events, but no reload deployment required
    result = await client.get_resource_events(tid=environment, rvid=rvid_r1_v1)
    assert result.code == 200
    assert len(result.result["data"]) == 2
    assert len(result.result["data"][rid_r2_v1]) == 1
    assert result.result["data"][rid_r2_v1][0]["action"] == const.ResourceAction.deploy
    assert result.result["data"][rid_r2_v1][0]["status"] == const.ResourceState.deployed
    assert len(result.result["data"][rid_r3_v1]) == 1
    assert result.result["data"][rid_r3_v1][0]["action"] == const.ResourceAction.deploy
    assert result.result["data"][rid_r3_v1][0]["status"] == const.ResourceState.deployed
    result = await client.resource_did_dependency_change(tid=environment, rvid=rvid_r1_v1)
    assert result.code == 200
    assert not result.result["data"]

    # Finish deployment r1
    await resource_deployer.deployment_finished(rvid=rvid_r1_v1, attribute_hash=attribute_has_r1, action_id=action_id)


async def test_events_api_endpoints_increment(server, client, environment, clienthelper, null_agent, resource_deployer):
    """
    Test whether the `get_resource_events` and the `resource_did_dependency_change`
    endpoints behave as expected. Also test the exclude_change parameter for get_resource_events
    """
    agent = null_agent

    rid = r"""exec::Run[agent1,command=sh -c "git _%\/ clone \"https://codis.git\"  && chown -R centos:centos "]"""
    rid_r1 = ResourceIdStr(rid)
    rid_r2 = ResourceIdStr("std::testing::NullResource[agent1,name=file2]")
    rid_r3 = ResourceIdStr("std::testing::NullResource[agent1,name=file3]")

    async def put_version() -> tuple[
        tuple[ResourceVersionIdStr, str],
        tuple[ResourceVersionIdStr, str],
        tuple[ResourceVersionIdStr, str],
    ]:
        version = await clienthelper.get_version()
        # a name that is hard to parse
        rvid_r1_v1 = ResourceVersionIdStr(f"{rid_r1},v={version}")
        rvid_r2_v1 = ResourceVersionIdStr(f"{rid_r2},v={version}")
        rvid_r3_v1 = ResourceVersionIdStr(f"{rid_r3},v={version}")
        resources = [
            {"name": "file1", "id": rvid_r1_v1, "requires": [rvid_r2_v1, rvid_r3_v1], "purged": False, "send_event": True},
            {"name": "file2", "id": rvid_r2_v1, "requires": [], "purged": False, "send_event": True},
            {"name": "file3", "id": rvid_r3_v1, "requires": [], "purged": False, "send_event": True},
        ]
        rid_r1_attribute_hash = util.make_attribute_hash(resource_id=rid_r1, attributes=resources[0])
        rid_r2_attribute_hash = util.make_attribute_hash(resource_id=rid_r2, attributes=resources[1])
        rid_r3_attribute_hash = util.make_attribute_hash(resource_id=rid_r3, attributes=resources[2])

        await clienthelper.put_version_simple(resources, version)
        result = await client.release_version(
            environment,
            version,
            push=False,
        )
        assert result.code == 200

        result = await client.release_version(
            environment,
            version,
            push=False,
        )
        # ensure we can only do it once
        assert result.code == 409

        return (rvid_r1_v1, rid_r1_attribute_hash), (rvid_r2_v1, rid_r2_attribute_hash), (rvid_r3_v1, rid_r3_attribute_hash)

    (
        (rvid_r1_v1, rvid_r1_v1_attribute_hash),
        (rvid_r2_v1, rvid_r2_v1_attribute_hash),
        (rvid_r3_v1, rvid_r3_v1_attribute_hash),
    ) = await put_version()

    # Perform deployment
    await resource_deployer.deploy_resource(rvid=rvid_r2_v1, attribute_hash=rvid_r2_v1_attribute_hash)
    await resource_deployer.deploy_resource(
        rvid=rvid_r3_v1, attribute_hash=rvid_r3_v1_attribute_hash, status=const.HandlerResourceState.failed
    )
    action_id = await resource_deployer.start_deployment(rvid=rvid_r1_v1)

    # Verify that events exist
    result = await agent._client.get_resource_events(tid=environment, rvid=rvid_r1_v1)
    assert result.code == 200
    assert len(result.result["data"]) == 2

    # Finish first deployment
    await resource_deployer.deployment_finished(rvid=rvid_r1_v1, attribute_hash=rvid_r1_v1_attribute_hash, action_id=action_id)

    print("pre event", datetime.datetime.now(timezone.utc))
    # Make events: deploy r2 and r3
    await resource_deployer.deploy_resource(
        rvid=rvid_r2_v1, attribute_hash=rvid_r2_v1_attribute_hash, change=const.Change.updated
    )
    await resource_deployer.deploy_resource(
        rvid=rvid_r3_v1, attribute_hash=rvid_r3_v1_attribute_hash, change=const.Change.updated
    )
    print("post event", datetime.datetime.now(timezone.utc))

    (
        (rvid_r1_v2, rvid_r1_v2_attribute_hash),
        (rvid_r2_v2, rvid_r2_v2_attribute_hash),
        (rvid_r3_v2, rvid_r3_v2_attribute_hash),
    ) = await put_version()

    # Start new deployment r1
    action_id = await resource_deployer.start_deployment(rvid=rvid_r1_v2)

    # Assert we find the events
    result = await agent._client.get_resource_events(tid=environment, rvid=rvid_r1_v2)
    assert result.code == 200
    assert len(result.result["data"]) == 2
    assert len(result.result["data"][rid_r2]) == 1
    assert result.result["data"][rid_r2][0]["action"] == const.ResourceAction.deploy
    assert result.result["data"][rid_r2][0]["status"] == const.ResourceState.deployed
    assert result.result["data"][rid_r2][0]["change"] == const.Change.updated
    assert len(result.result["data"][rid_r3]) == 1
    assert result.result["data"][rid_r3][0]["action"] == const.ResourceAction.deploy
    assert result.result["data"][rid_r3][0]["status"] == const.ResourceState.deployed
    assert result.result["data"][rid_r3][0]["change"] == const.Change.updated

    # Assert we find the events excluding the nochange changes
    # Make dummy no change
    await data.ResourceAction(
        environment=uuid.UUID(environment),
        version=2,
        resource_version_ids=[rvid_r1_v2],
        action=const.ResourceAction.deploy,
        action_id=uuid.uuid4(),
        started=datetime.datetime.now(),
        change=const.Change.nochange,
    ).insert()
    result = await agent._client.get_resource_events(tid=environment, rvid=rvid_r1_v2, exclude_change=const.Change.nochange)
    assert result.code == 200
    assert len(result.result["data"]) == 2
    assert len(result.result["data"][rid_r2]) == 1

    assert result.result["data"][rid_r2][0]["action"] == const.ResourceAction.deploy
    assert result.result["data"][rid_r2][0]["status"] == const.ResourceState.deployed
    assert result.result["data"][rid_r2][0]["change"] == const.Change.updated

    assert len(result.result["data"][rid_r3]) == 1

    assert result.result["data"][rid_r3][0]["action"] == const.ResourceAction.deploy
    assert result.result["data"][rid_r3][0]["status"] == const.ResourceState.deployed
    assert result.result["data"][rid_r3][0]["change"] == const.Change.updated

    # Finish deployment r1
    await resource_deployer.deployment_finished(rvid=rvid_r1_v2, attribute_hash=rvid_r1_v2_attribute_hash, action_id=action_id)


async def test_events_api_endpoints_events_across_versions(
    server, client, environment, clienthelper, null_agent, resource_deployer
):
    """
    Ensure that events are captured across versions.
    """
    await clienthelper.set_auto_deploy(auto=True)
    # Version 1
    version = await clienthelper.get_version()
    rvid_r1_v1 = ResourceVersionIdStr(f"std::testing::NullResource[agent1,name=file1],v={version}")
    rid_r2 = ResourceIdStr("std::testing::NullResource[agent1,name=file2]")
    rvid_r2_v1 = ResourceVersionIdStr(f"{rid_r2},v={version}")
    resources = [
        {"name": "file1", "id": rvid_r1_v1, "requires": [rvid_r2_v1], "purged": False, "send_event": False},
        {"name": "file2", "id": rvid_r2_v1, "requires": [], "purged": False, "send_event": False},
    ]
    await clienthelper.put_version_simple(resources, version, wait_for_released=True)

    # Deploy
    await resource_deployer.deploy_resource(
        rvid=rvid_r2_v1, attribute_hash=util.make_attribute_hash(rid_r2, attributes=resources[1])
    )

    # Version 2
    version = await clienthelper.get_version()
    rid_r1 = ResourceIdStr("std::testing::NullResource[agent1,name=file1]")
    rvid_r1_v2 = ResourceVersionIdStr(f"{rid_r1},v={version}")
    rid_r2 = ResourceIdStr("std::testing::NullResource[agent1,name=file2]")
    rvid_r2_v2 = ResourceVersionIdStr(f"{rid_r2},v={version}")
    rid_r3 = ResourceIdStr("std::testing::NullResource[agent1,name=file3]")
    rvid_r3_v2 = ResourceVersionIdStr(f"{rid_r3},v={version}")

    resources = [
        {"name": "file1", "id": rvid_r1_v2, "requires": [rvid_r2_v2, rvid_r3_v2], "purged": False, "send_event": False},
        {"name": "file2", "id": rvid_r2_v2, "requires": [], "purged": False, "send_event": False},
        {"name": "file3", "id": rvid_r3_v2, "requires": [], "purged": False, "send_event": False},
    ]
    await clienthelper.put_version_simple(resources, version, wait_for_released=True)

    # Deploy
    await resource_deployer.deploy_resource(
        rvid=rvid_r2_v2, attribute_hash=util.make_attribute_hash(resource_id=rid_r2, attributes=resources[1])
    )
    await resource_deployer.deploy_resource(
        rvid=rvid_r3_v2, attribute_hash=util.make_attribute_hash(resource_id=rid_r3, attributes=resources[2])
    )

    # Version 3
    version = await clienthelper.get_version()
    rid_r1_v3 = ResourceIdStr("std::testing::NullResource[agent1,name=file1]")
    rvid_r1_v3 = ResourceVersionIdStr(f"{rid_r1_v3},v={version}")
    rid_v3_v3 = ResourceIdStr("std::testing::NullResource[agent1,name=file3]")
    rvid_r3_v3 = ResourceVersionIdStr(f"{rid_v3_v3},v={version}")
    resources = [
        {"name": "file1", "id": rvid_r1_v3, "requires": [rvid_r3_v3], "purged": False, "send_event": False},
        {"name": "file3", "id": rvid_r3_v3, "requires": [], "purged": False, "send_event": False},
    ]
    await clienthelper.put_version_simple(resources, version, wait_for_released=True)

    # Deploy
    await resource_deployer.deploy_resource(
        rvid=rvid_r3_v3,
        attribute_hash=util.make_attribute_hash(resource_id=rid_v3_v3, attributes=resources[1]),
        status=const.HandlerResourceState.failed,
    )
    action_id = await resource_deployer.start_deployment(rvid=rvid_r1_v3)

    # Assert events
    result = await null_agent._client.get_resource_events(
        tid=environment, rvid=rvid_r1_v3, exclude_change=const.Change.nochange
    )
    assert result.code == 200
    assert len(result.result["data"]) == 1
    assert len(result.result["data"][rid_v3_v3]) == 2
    assert result.result["data"][rid_v3_v3][0]["action"] == const.ResourceAction.deploy
    assert result.result["data"][rid_v3_v3][0]["status"] == const.ResourceState.failed
    assert result.result["data"][rid_v3_v3][1]["action"] == const.ResourceAction.deploy
    assert result.result["data"][rid_v3_v3][1]["status"] == const.ResourceState.deployed
    result = await null_agent._client.resource_did_dependency_change(tid=environment, rvid=rvid_r1_v3)
    assert result.code == 200
    assert result.result["data"]

    # Mark deployment r1 as done
    await resource_deployer.deployment_finished(
        rvid=rvid_r1_v3,
        attribute_hash=util.make_attribute_hash(resource_id=rid_r1_v3, attributes=resources[0]),
        action_id=action_id,
    )

    # Start new deployment for r1
    await resource_deployer.start_deployment(rvid=rvid_r1_v3)

    # Assert no move events
    result = await null_agent._client.get_resource_events(
        tid=environment, rvid=rvid_r1_v3, exclude_change=const.Change.nochange
    )
    assert result.code == 200
    assert len(result.result["data"]) == 1
    assert len(result.result["data"][rid_v3_v3]) == 0
    result = await null_agent._client.resource_did_dependency_change(tid=environment, rvid=rvid_r1_v3)
    assert result.code == 200
    assert not result.result["data"]


async def test_events_resource_without_dependencies(
    server, client, environment, clienthelper, null_agent, resource_deployer
) -> None:
    """
    Ensure that events are captured across versions.
    """
    # Version 1
    version = await clienthelper.get_version()
    rvid_r1_v1 = ResourceVersionIdStr(f"std::testing::NullResource[agent1,name=file1],v={version}")
    resources = [
        {"name": "file1", "id": rvid_r1_v1, "requires": [], "purged": False, "send_event": False},
    ]
    await clienthelper.put_version_simple(resources, version)

    result = await client.release_version(tid=environment, id=version)
    assert result.code == 200

    # Start new deployment for r1
    await resource_deployer.start_deployment(rvid=rvid_r1_v1)

    result = await null_agent._client.get_resource_events(tid=environment, rvid=rvid_r1_v1)
    assert result.code == 200
    assert len(result.result["data"]) == 0
    result = await null_agent._client.resource_did_dependency_change(tid=environment, rvid=rvid_r1_v1)
    assert result.code == 200
    assert not result.result["data"]


async def test_last_non_deploying_status_field_on_resource(
    client, environment, clienthelper, resource_deployer, null_agent
) -> None:
    """
    Test whether the `last_non_deploying_status` field is updated correctly when a deployment of a resource is done.

    """
    version = await clienthelper.get_version()
    rid_r1 = ResourceIdStr("std::testing::NullResource[agent1,name=file1]")
    rvid_r1_v1 = ResourceVersionIdStr(f"{rid_r1},v={version}")
    rid_r2 = ResourceIdStr("std::testing::NullResource[agent1,name=file2]")
    rvid_r2_v1 = ResourceVersionIdStr(f"{rid_r2},v={version}")
    resources = [
        {"name": "file1", "id": rvid_r1_v1, "requires": [], "purged": False, "send_event": False},
        {"name": "file2", "id": rvid_r2_v1, "requires": [], "purged": False, "send_event": False},
    ]
    await clienthelper.put_version_simple(resources, version)

    result = await client.release_version(tid=environment, id=version)
    assert result.code == 200

    async def assert_status_fields(
        r1_status: const.ResourceState,
        r1_last_non_deploying_status: const.NonDeployingResourceState,
        r2_status: const.ResourceState,
        r2_last_non_deploying_status: const.NonDeployingResourceState,
    ) -> None:
        res_1_state = await data.Resource.get_current_resource_state(rid=rid_r1, env=environment)
        res_2_state = await data.Resource.get_current_resource_state(rid=rid_r2, env=environment)

        db_resource_state = await data.ResourcePersistentState.get_list(environment=environment)
        rid_to_resource_state = {res.resource_id: res for res in db_resource_state}

        assert res_1_state is r1_status
        assert rid_to_resource_state[rid_r1].last_non_deploying_status is r1_last_non_deploying_status
        assert res_2_state is r2_status
        assert rid_to_resource_state[rid_r2].last_non_deploying_status is r2_last_non_deploying_status

    # All resources in available state
    await assert_status_fields(
        r1_status=const.ResourceState.available,
        r1_last_non_deploying_status=const.NonDeployingResourceState.available,
        r2_status=const.ResourceState.available,
        r2_last_non_deploying_status=const.NonDeployingResourceState.available,
    )

    # Put R1 in deploying state
    action_id_r1 = await resource_deployer.start_deployment(rvid=rvid_r1_v1)
    await assert_status_fields(
        r1_status=const.ResourceState.deploying,
        r1_last_non_deploying_status=const.NonDeployingResourceState.available,
        r2_status=const.ResourceState.available,
        r2_last_non_deploying_status=const.NonDeployingResourceState.available,
    )

    # R1 finished deployment + R2 start deployment
    await resource_deployer.deployment_finished(
        rvid=rvid_r1_v1,
        action_id=action_id_r1,
        status=const.HandlerResourceState.deployed,
        attribute_hash=util.make_attribute_hash(resource_id=rid_r1, attributes=resources[0]),
        deployment_result=dto_resource_state.HandlerResult.SUCCESSFUL,
    )
    action_id_r2 = await resource_deployer.start_deployment(rvid=rvid_r2_v1)
    await assert_status_fields(
        r1_status=const.ResourceState.deployed,
        r1_last_non_deploying_status=const.NonDeployingResourceState.deployed,
        r2_status=const.ResourceState.deploying,
        r2_last_non_deploying_status=const.NonDeployingResourceState.available,
    )

    # R1 start deployment + R2 skipped
    action_id_r1 = await resource_deployer.start_deployment(rvid=rvid_r1_v1)
    await resource_deployer.deployment_finished(
        rvid=rvid_r2_v1,
        action_id=action_id_r2,
        attribute_hash=util.make_attribute_hash(resource_id=rid_r2, attributes=resources[1]),
        status=const.HandlerResourceState.skipped,
        deployment_result=dto_resource_state.HandlerResult.SKIPPED,
    )
    await assert_status_fields(
        r1_status=const.ResourceState.deploying,
        r1_last_non_deploying_status=const.NonDeployingResourceState.deployed,
        r2_status=const.ResourceState.skipped,
        r2_last_non_deploying_status=const.NonDeployingResourceState.skipped,
    )

    # R1 failed + R2 start deployment
    await resource_deployer.deployment_finished(
        rvid=rvid_r1_v1,
        action_id=action_id_r1,
        status=const.HandlerResourceState.failed,
        attribute_hash=util.make_attribute_hash(resource_id=rid_r1, attributes=resources[0]),
        deployment_result=dto_resource_state.HandlerResult.FAILED,
    )
    await resource_deployer.start_deployment(rvid=rvid_r2_v1)
    await assert_status_fields(
        r1_status=const.ResourceState.failed,
        r1_last_non_deploying_status=const.NonDeployingResourceState.failed,
        r2_status=const.ResourceState.deploying,
        r2_last_non_deploying_status=const.NonDeployingResourceState.skipped,
    )


async def test_log_deploy_start(server, client, environment, clienthelper, agent, resource_deployer):
    """
    Ensure that a message is logged when starting a deploy.
    """
    # Version 1
    version = await clienthelper.get_version()
    rid_r1 = ResourceIdStr("std::testing::NullResource[agent1,name=file1]")
    rvid_r1_v1 = ResourceVersionIdStr(f"{rid_r1},v={version}")
    resources = [
        {"name": "file1", "id": rvid_r1_v1, "requires": [], "purged": False, "send_event": False},
    ]
    await clienthelper.put_version_simple(resources, version)
    await data.ResourcePersistentState.populate_for_version(environment=uuid.UUID(environment), model_version=version)

    # Start new deployment for r1
    await resource_deployer.start_deployment(rvid=rvid_r1_v1)

    result = await client.resource_logs(environment, rid_r1)
    assert result.code == 200
    deploy_started_message = next(
        (log_message for log_message in result.result["data"] if "Resource deploy started on agent" in log_message["msg"]), None
    )
    assert deploy_started_message


@pytest.mark.parametrize(
    "compliance_reporting_enabled, content_features_file",
    [
        (
            False,
            f"""
            slices:
                {SLICE_RESOURCE}:
                    compliance_reporting: False
            """,
        ),
        (
            True,
            f"""
            slices:
                {SLICE_RESOURCE}:
                    compliance_reporting: True
            """,
        ),
    ],
)
async def test_compliance_reporting_feature(
    agent, resource_container, server, client, environment, compliance_reporting_enabled: bool, clienthelper
) -> None:
    """
    Verify that the deploy state of report_only resources is set to failed when the handler reports
    non_compliance while the compliance_reporting feature is disabled.
    """
    result = await client.get_compliance_report(tid=environment, resource_ids=[])
    if compliance_reporting_enabled:
        assert result.code == 200
    else:
        assert result.code == 403
        assert "The compliance reporting feature is not enabled" in result.result["message"]

    version = await clienthelper.get_version()
    rid_r1 = ResourceIdStr("test::Resource[agent1,name=file1]")
    rvid_r1_v1 = ResourceVersionIdStr(f"{rid_r1},v={version}")
    resources = [
        {
            "key": "key1",
            "value": "value1",
            "id": rvid_r1_v1,
            "send_event": False,
            "receive_events": False,
            "purged": False,
            "report_only": True,
            "requires": [],
        },
    ]
    await clienthelper.put_version_simple(resources, version)
    result = await client.release_version(
        tid=environment, id=version, push=True, agent_trigger_method=const.AgentTriggerMethod.push_full_deploy
    )
    assert result.code == 200
    await utils.wait_until_deployment_finishes(client, environment, version=version)

    resource_details = await client.resource_details(tid=environment, rid=rid_r1).value()
    expected_resource_state = (
        dto_resource.ReleasedResourceState.non_compliant
        if compliance_reporting_enabled
        else dto_resource.ReleasedResourceState.failed
    )
    assert resource_details.status is expected_resource_state

    resource_logs = await client.resource_logs(environment, rid_r1).value()
    error_logs = [
        log for log in resource_logs if log.level is const.LogLevel.ERROR and log.action is const.ResourceAction.deploy
    ]
    if compliance_reporting_enabled:
        assert len(error_logs) == 0
    else:
        assert len(error_logs) == 1
        assert (
            "The handler reported the non_compliant state, but the compliance_reporting feature is not enabled."
            " Please check your entitlements file."
        ) in error_logs[0].msg
