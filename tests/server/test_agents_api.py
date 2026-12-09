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

import json
import uuid
from operator import itemgetter
from typing import Optional
from urllib.parse import parse_qs, urlsplit

import pytest
from tornado.httpclient import AsyncHTTPClient, HTTPRequest

from inmanta import data
from inmanta.data.dataview import AgentView
from inmanta.server import SLICE_AGENT_MANAGER, config


@pytest.fixture
async def env_with_agents(client, environment: str) -> None:

    env_uuid = uuid.UUID(environment)

    # create scheduler
    process_sid = uuid.uuid4()
    await data.SchedulerSession(hostname="localhost", environment=env_uuid, sid=process_sid).insert()

    async def create_agent(
        name: str,
        paused: bool = False,
        unpause_on_resume: Optional[bool] = None,
    ):
        await data.Agent(
            environment=env_uuid,
            name=name,
            paused=paused,
            unpause_on_resume=unpause_on_resume,
        ).insert()

    await create_agent(name="first_agent")  # up
    await create_agent(name="agent_with_instance1")  # up
    await create_agent(name="agent_with_instance2")  # up
    await create_agent(name="agent_with_instance3")  # up
    await create_agent(name="paused_agent", paused=True)  # paused
    await create_agent(name="paused_agent_with_instance", paused=True)  # paused
    await create_agent(name="unpause_on_resume", unpause_on_resume=True)  # up
    await create_agent(name="failover1")  # up
    await create_agent(name="failover2")  # up


@pytest.mark.parametrize("no_agent", [True])
async def test_agent_list_filters(client, environment: str, env_with_agents: None) -> None:
    result = await client.get_agents(environment)
    assert result.code == 200
    assert len(result.result["data"]) == 9

    # Test status filters
    result = await client.get_agents(environment, filter={"status": "down"})
    assert result.code == 200
    assert len(result.result["data"]) == 0

    result = await client.get_agents(environment, filter={"status": "up"})
    assert result.code == 200
    assert len(result.result["data"]) == 7
    assert all([agent["status"] == "up" for agent in result.result["data"]])

    result = await client.get_agents(environment, filter={"status": "paused"})
    assert result.code == 200
    assert len(result.result["data"]) == 2
    assert all([agent["status"] == "paused" for agent in result.result["data"]])

    result = await client.get_agents(environment, filter={"status": ["paused", "up"]})
    assert result.code == 200
    assert len(result.result["data"]) == 9
    assert all([agent["status"] == "paused" or agent["status"] == "up" for agent in result.result["data"]])

    result = await client.get_agents(environment, filter={"name": "with_instance"})
    assert result.code == 200
    assert len(result.result["data"]) == 4
    assert all(["with_instance" in agent["name"] for agent in result.result["data"]])

    result = await client.get_agents(environment, filter={"name": "agent", "status": "down"})
    assert result.code == 200
    assert len(result.result["data"]) == 0


def agent_names(agents: list[dict[str, str]]) -> list[str]:
    return [agent["name"] for agent in agents]


@pytest.mark.parametrize("no_agent", [True])
@pytest.mark.parametrize("order_by_column", ["name", "status", "paused"])
@pytest.mark.parametrize("order", ["DESC", "ASC"])
async def test_agents_paging(server, client, env_with_agents: None, environment: str, order_by_column: str, order: str) -> None:
    result = await client.get_agents(
        environment,
        filter={"status": ["up", "paused"]},
    )
    assert result.code == 200
    assert len(result.result["data"]) == 9
    all_agents = result.result["data"]
    all_agents_in_expected_order = sorted(all_agents, key=itemgetter(order_by_column, "name"), reverse=order == "DESC")
    all_agent_names_in_expected_order = agent_names(all_agents_in_expected_order)

    result = await client.get_agents(
        environment,
        limit=2,
        sort=f"{order_by_column}.{order}",
        filter={"status": ["up", "paused"]},
    )
    assert result.code == 200
    assert len(result.result["data"]) == 2

    assert agent_names(result.result["data"]) == all_agent_names_in_expected_order[:2]

    assert result.result["metadata"] == {"total": 9, "before": 0, "after": 7, "page_size": 2}
    assert result.result["links"].get("next") is not None
    assert result.result["links"].get("prev") is None

    port = config.server_bind_port.get()
    base_url = f"http://localhost:{port}"
    http_client = AsyncHTTPClient()

    # Test link for next page
    url = f"""{base_url}{result.result["links"]["next"]}"""
    assert "limit=2" in url
    assert "filter.status=" in url
    request = HTTPRequest(
        url=url,
        headers={"X-Inmanta-tid": str(environment)},
    )
    response = await http_client.fetch(request, raise_error=False)
    assert response.code == 200
    response = json.loads(response.body.decode("utf-8"))
    assert agent_names(response["data"]) == all_agent_names_in_expected_order[2:4]
    assert response["links"].get("prev") is not None
    assert response["links"].get("next") is not None
    assert response["metadata"] == {"total": 9, "before": 2, "after": 5, "page_size": 2}

    # Test link for next page
    url = f"""{base_url}{response["links"]["next"]}"""
    assert "limit=2" in url
    request = HTTPRequest(
        url=url,
        headers={"X-Inmanta-tid": str(environment)},
    )
    response = await http_client.fetch(request, raise_error=False)
    assert response.code == 200
    response = json.loads(response.body.decode("utf-8"))
    next_page_agent_names = agent_names(response["data"])
    assert next_page_agent_names == all_agent_names_in_expected_order[4:6]
    assert response["links"].get("prev") is not None
    assert response["links"].get("next") is not None
    assert response["metadata"] == {"total": 9, "before": 4, "after": 3, "page_size": 2}

    # Test link for previous page
    url = f"""{base_url}{response["links"]["prev"]}"""
    assert "limit=2" in url
    request = HTTPRequest(
        url=url,
        headers={"X-Inmanta-tid": str(environment)},
    )
    response = await http_client.fetch(request, raise_error=False)
    assert response.code == 200
    response = json.loads(response.body.decode("utf-8"))
    prev_page_agent_names = agent_names(response["data"])
    assert prev_page_agent_names == all_agent_names_in_expected_order[2:4]
    assert response["links"].get("prev") is not None
    assert response["links"].get("next") is not None
    assert response["metadata"] == {"total": 9, "before": 2, "after": 5, "page_size": 2}

    result = await client.get_agents(
        environment,
        limit=100,
        sort=f"{order_by_column}.{order}",
        filter={"status": ["up", "paused"]},
    )
    assert result.code == 200
    assert len(result.result["data"]) == 9
    assert agent_names(result.result["data"]) == all_agent_names_in_expected_order

    assert result.result["metadata"] == {"total": 9, "before": 0, "after": 0, "page_size": 100}

    if order_by_column != "name" or order != "ASC":
        return

    # verify that paging beyond the last page returns correct counts and links
    result = await client.get_agents(
        environment,
        limit=1,
        start="zz",
        first_id="zzzz",
        sort="name.asc",
        filter={"status": ["paused"]},
    )
    assert result.code == 200
    assert len(result.result["data"]) == 0
    assert result.result["links"] == {
        "first": "/api/v2/agents?limit=1&sort=name.asc&filter.status=paused",
        "prev": "/api/v2/agents?limit=1&sort=name.asc&filter.status=paused&end=zz&last_id=zzzz",
        "self": "/api/v2/agents?limit=1&sort=name.asc&filter.status=paused&first_id=zzzz&start=zz",
    }
    assert result.result["metadata"] == {"total": 2, "before": 2, "after": 0, "page_size": 1}

    all_agents = await client.get_agents(environment).value()
    assert len(all_agents) == 9

    result = await client.get_agents(environment)

    idx = 0
    async for item in result.all():
        assert item == all_agents[idx]
        idx += 1
    assert idx == len(all_agents)


@pytest.mark.parametrize("no_agent", [True])
@pytest.mark.parametrize("order", ["ASC", "DESC"])
@pytest.mark.parametrize("sort_key", ["name", "status"])
async def test_agents_paging_case_insensitive(server, client, environment: str, order: str, sort_key: str) -> None:
    """
    Verify that agents sort on the lowercase form of their name first and on the name itself second, and that paging
    through the links returns every agent once, across the case boundaries. All agents have the same status, so when
    sorting on status, the name alone decides the order.
    """
    names = ["agent1", "Agent2", "agent-a", "agent_b", "internal", "Internal2", "Zeta", "alpha", "Alpha"]
    for name in names:
        await data.Agent(environment=uuid.UUID(environment), name=name).insert()
    expected = ["agent-a", "agent1", "Agent2", "agent_b", "Alpha", "alpha", "internal", "Internal2", "Zeta"]
    if order == "DESC":
        expected.reverse()

    result = await client.get_agents(environment, limit=2, sort=f"{sort_key}.{order}")
    assert result.code == 200
    pages = [agent_names(result.result["data"])]
    links = result.result["links"]

    port = config.server_bind_port.get()
    http_client = AsyncHTTPClient()

    async def follow(link: str) -> dict[str, object]:
        response = await http_client.fetch(
            HTTPRequest(url=f"http://localhost:{port}{link}", headers={"X-Inmanta-tid": environment}), raise_error=False
        )
        assert response.code == 200
        return json.loads(response.body.decode("utf-8"))

    while "next" in links:
        page = await follow(links["next"])
        pages.append(agent_names(page["data"]))
        links = page["links"]
    assert [name for page_names in pages for name in page_names] == expected

    # Page back from the last page
    previous_pages = [pages[-1]]
    while "prev" in links:
        page = await follow(links["prev"])
        previous_pages.insert(0, agent_names(page["data"]))
        links = page["links"]
    assert previous_pages == pages


@pytest.mark.parametrize("no_agent", [True])
@pytest.mark.parametrize("order", ["ASC", "DESC"])
async def test_agents_paging_non_ascii(server, environment: str, order: str) -> None:
    """
    Verify that paging one agent at a time through names with non-ASCII capitals returns every agent once. The C
    collation only lowercases ASCII letters, so the paging boundary must be lowercased with that collation as well.

    The pages are requested from the agent view directly, with the paging parameters of each link, because the REST
    server decodes non-ASCII query parameters as Latin-1.
    """
    env = await data.Environment.get_by_id(uuid.UUID(environment))
    assert env is not None
    names = ["Emile", "Zeta", "École", "Ézra", "émile"]
    for name in names:
        await data.Agent(environment=env.id, name=name).insert()
    # Non-ASCII letters sort after "z", by character code, and keep their case
    expected = ["Emile", "Zeta", "École", "Ézra", "émile"]
    if order == "DESC":
        expected.reverse()

    async def get_page(link: str | None) -> tuple[list[str], dict[str, str]]:
        """
        Return the agent names of the page the given link points to, the first page if None, and the links of that page.
        """
        parameters = {key: values[0] for key, values in parse_qs(urlsplit(link).query).items()} if link else {}
        parameters.pop("limit", None)
        parameters.pop("sort", None)
        page = await AgentView(env, limit=1, sort=f"name.{order}", **parameters).execute()
        result = page.get_body(envelope=True, envelope_key="data")
        assert isinstance(result, dict)
        return [agent.name for agent in result["data"]], result.get("links", {})

    page_names, links = await get_page(None)
    pages = [page_names]
    # A wrong paging boundary can return the same page again, so the number of pages is bounded
    while "next" in links:
        assert len(pages) < len(names), f"More pages than agents: {pages}"
        page_names, links = await get_page(links["next"])
        pages.append(page_names)
    assert [name for page_names in pages for name in page_names] == expected

    # Page back from the last page
    previous_pages = [pages[-1]]
    while "prev" in links:
        assert len(previous_pages) < len(names), f"More pages than agents: {previous_pages}"
        page_names, links = await get_page(links["prev"])
        previous_pages.insert(0, page_names)
    assert previous_pages == pages


@pytest.mark.parametrize("no_agent", [True])
async def test_sorting_validation(client, environment: str, env_with_agents: None) -> None:
    sort_status_map = {
        "date.desc": 400,
        "name.asc": 200,
        "state.desc": 400,
        "state.dsc": 400,
        "failover": 400,
        "failover.asc": 400,
        "unpause_on_resume.asc": 400,
    }
    for sort, expected_status in sort_status_map.items():
        result = await client.get_agents(environment, sort=sort)
        assert result.code == expected_status


async def test_agent_process_details(client, environment: str) -> None:
    env_uuid = uuid.UUID(environment)
    process_sid = uuid.uuid4()
    await data.SchedulerSession(hostname="localhost-dummy", environment=env_uuid, sid=process_sid).insert()
    await data.Agent(
        environment=env_uuid,
        name="dummy-agent",
        paused=True,
    ).insert()

    result = await client.get_agent_process_details(environment, process_sid)
    assert result.code == 200
    assert result.result["data"]["state"] is None

    # Get with a random id
    result = await client.get_agent_process_details(environment, uuid.uuid4())
    assert result.code == 404

    # Get with report, but the process is not live
    result = await client.get_agent_process_details(environment, process_sid, report=True)
    assert result.code == 200
    assert result.result["data"]["state"] is None


async def test_agent_without_instance_or_process(server, client, environment):
    """
    This test case reproduces a bug where the `get_agents()` endpoint returns an empty list
    if there is no agent record for the scheduler ($__scheduler).
    """
    # Halt the environment to make sure we don't clean up the agent record we will create soon.
    result = await client.halt_environment(tid=environment)
    assert result.code == 200

    # Make sure the scheduler agent record is gone.
    await data.Agent._execute_query("DELETE FROM AGENT")

    # Create agent record in db
    env_dao = await data.Environment.get_by_id(uuid.UUID(environment))
    agent_manager = server.get_slice(SLICE_AGENT_MANAGER)
    agent_name = "test"
    await agent_manager.ensure_agent_registered(env=env_dao, nodename=agent_name)

    result = await client.get_agents(tid=environment)
    assert result.code == 200
    assert len(result.result["data"]) == 1
    assert result.result["data"][0]["environment"] == environment
    assert result.result["data"][0]["name"] == agent_name
