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

Reproduces slow partial exports on a model with a large shared resource set (issue #10728).
The model mimics the mgmt orchestrator: ~9.9k resources, 3.7k of them shared, 108 resource sets.
"""

import collections
import functools
import json
import os
import time
from collections import abc

import pytest

from inmanta import data
from inmanta.server.services.orchestrationservice import OrchestrationService, PartialUpdateMerger

NB_SETS = 108
RESOURCES_PER_SET = 57
NB_AGENTS = 50
PADDING = "x" * 400

# Resources exported by a typical partial compile on mgmt
PARTIAL_SET_SIZE = 134
PARTIAL_SHARED = 87


def make_resource(key: str, version: int) -> dict[str, object]:
    agent = sum(key.encode()) % NB_AGENTS
    return {
        "key": key,
        "value": PADDING,
        "id": f"test::Resource[agent{agent},key={key}],v={version}",
        "send_event": False,
        "purged": False,
        "requires": [],
    }


def rid(resource: dict[str, object]) -> str:
    return str(resource["id"]).rsplit(",v=", 1)[0]


async def put_full(client, environment, clienthelper, nb_shared: int) -> float:
    version = await clienthelper.get_version()
    resources = [make_resource(f"shared-{i}", version) for i in range(nb_shared)]
    resource_sets: dict[str, str | None] = {}
    for s in range(NB_SETS):
        for i in range(RESOURCES_PER_SET):
            r = make_resource(f"set{s}-{i}", version)
            resources.append(r)
            resource_sets[rid(r)] = f"set-{s}"
    start = time.perf_counter()
    result = await client.put_version(
        tid=environment,
        version=version,
        resources=resources,
        resource_state={},
        unknowns=[],
        version_info={},
        resource_sets=resource_sets,
        module_version_info={},
    )
    assert result.code == 200, result.result
    return time.perf_counter() - start


async def put_partial(client, environment, nb_shared: int) -> float:
    """One set of PARTIAL_SET_SIZE resources plus a few shared resources, like the mgmt partial compiles."""
    partial = [make_resource(f"shared-{i}", 0) for i in range(min(PARTIAL_SHARED, nb_shared))]
    partial_sets: dict[str, str | None] = {}
    for i in range(PARTIAL_SET_SIZE):
        r = make_resource(f"set0-{i}", 0)
        partial.append(r)
        partial_sets[rid(r)] = "set-0"
    start = time.perf_counter()
    result = await client.put_partial(
        tid=environment,
        resources=partial,
        resource_state={},
        unknowns=[],
        version_info={},
        resource_sets=partial_sets,
        module_version_info={},
    )
    assert result.code == 200, result.result
    return time.perf_counter() - start


def timed(timings: dict[str, list[float]], name: str, func: abc.Callable) -> abc.Callable:
    @functools.wraps(func)
    async def wrapper(*args: object, **kwargs: object) -> object:
        start = time.perf_counter()
        try:
            return await func(*args, **kwargs)
        finally:
            timings[name].append(time.perf_counter() - start)

    return wrapper


def timed_sync(timings: dict[str, list[float]], name: str, func: abc.Callable) -> abc.Callable:
    @functools.wraps(func)
    def wrapper(*args: object, **kwargs: object) -> object:
        start = time.perf_counter()
        try:
            return func(*args, **kwargs)
        finally:
            timings[name].append(time.perf_counter() - start)

    return wrapper


def instrument(monkeypatch, timings: dict[str, list[float]]) -> None:
    for owner, name in [
        (PartialUpdateMerger, "create"),
        (data.ResourceSet, "insert_sets_and_resources"),
        (data.ConfigurationModel, "recalculate_total"),
        (data.UnknownParameter, "insert_many"),
        (data.ResourceAction, "insert"),
        (OrchestrationService, "_register_agent_code"),
        (OrchestrationService, "_put_version"),
    ]:
        monkeypatch.setattr(owner, name, timed(timings, name, getattr(owner, name)))
    monkeypatch.setattr(
        PartialUpdateMerger,
        "merge_updated_and_shared_resources",
        timed_sync(timings, "merge_updated_and_shared_resources", PartialUpdateMerger.merge_updated_and_shared_resources),
    )


@pytest.mark.parametrize("nb_shared, history", [(0, False), (3700, False), (0, True), (3700, True)])
async def test_put_partial_scaling(
    server, client, environment, clienthelper, monkeypatch, nb_shared: int, history: bool
) -> None:
    if history:
        # Mimic the retained history on mgmt: 100 versions, 39 full and 61 partial
        for i in range(39):
            await put_full(client, environment, clienthelper, nb_shared)
            for _ in range(2 if i < 22 else 1):
                await put_partial(client, environment, nb_shared)

    timings: dict[str, list[float]] = collections.defaultdict(list)
    instrument(monkeypatch, timings)
    full_time = await put_full(client, environment, clienthelper, nb_shared)
    timings.clear()
    partial_times = [await put_partial(client, environment, nb_shared) for _ in range(3)]

    async with data.Resource.get_connection() as con:
        nb_rows = await con.fetchval("SELECT count(*) FROM public.resource")

    print(f"\n=== nb_shared={nb_shared}, history={history}, resource rows in db={nb_rows}")
    report(full_time, partial_times, timings)


def report(full_time: float, partial_times: abc.Sequence[float], timings: abc.Mapping[str, abc.Sequence[float]]) -> None:
    print(f"full put_version: {full_time:.2f}s")
    print("put_partial: " + ", ".join(f"{t:.2f}s" for t in partial_times))
    for name, values in sorted(timings.items(), key=lambda kv: -sum(kv[1])):
        print(f"  {name:36} avg {sum(values) / len(values):.3f}s over {len(values)} calls")


@pytest.mark.skipif("MGMT_MODEL" not in os.environ, reason="Set MGMT_MODEL to a dump of a real desired state")
async def test_put_partial_replay(server, client, environment, clienthelper, monkeypatch) -> None:
    """
    Replay a real desired state: a list of {"id", "attributes", "resource_set"} entries.
    The partial updates the set PARTIAL_SET together with the shared resources its resources require.
    """
    with open(os.environ["MGMT_MODEL"]) as fh:
        model: list[dict[str, object]] = json.load(fh)
    partial_set = os.environ.get("PARTIAL_SET", "bc249eb3-cb59-54ae-b4f1-b21e0f8f2415")

    def to_resource(entry: dict[str, object], version: int) -> dict[str, object]:
        return {**entry["attributes"], "id": f"{entry['id']},v={version}"}

    async def full() -> float:
        version = await clienthelper.get_version()
        start = time.perf_counter()
        result = await client.put_version(
            tid=environment,
            version=version,
            resources=[to_resource(e, version) for e in model],
            resource_state={},
            unknowns=[],
            version_info={},
            resource_sets={e["id"]: e["resource_set"] for e in model if e["resource_set"] is not None},
            module_version_info={},
        )
        assert result.code == 200, result.result
        return time.perf_counter() - start

    in_set = [e for e in model if e["resource_set"] == partial_set]
    assert in_set, f"No resources in set {partial_set}"
    required = {r for e in in_set for r in e["attributes"].get("requires", [])}
    shared = [e for e in model if e["resource_set"] is None and e["id"] in required]

    async def partial() -> float:
        start = time.perf_counter()
        result = await client.put_partial(
            tid=environment,
            resources=[to_resource(e, 0) for e in in_set + shared],
            resource_state={},
            unknowns=[],
            version_info={},
            resource_sets={e["id"]: partial_set for e in in_set},
            module_version_info={},
        )
        assert result.code == 200, result.result
        return time.perf_counter() - start

    async def wal_bytes(action: abc.Callable[[], abc.Awaitable[float]]) -> tuple[float, int]:
        async with data.Resource.get_connection() as con:
            before = await con.fetchval("SELECT pg_current_wal_insert_lsn()")
            duration = await action()
            written = await con.fetchval("SELECT pg_wal_lsn_diff(pg_current_wal_insert_lsn(), $1)", before)
        return duration, int(written)

    await full()
    timings: dict[str, list[float]] = collections.defaultdict(list)
    instrument(monkeypatch, timings)
    full_time, full_wal = await wal_bytes(full)
    timings.clear()
    partial_runs = [await wal_bytes(partial) for _ in range(3)]

    print(f"\n=== replay of {len(model)} resources, partial of {len(in_set)} + {len(shared)} shared")
    print(f"WAL: full {full_wal / 1e6:.1f}MB, partial " + ", ".join(f"{w / 1e6:.1f}MB" for _, w in partial_runs))
    report(full_time, [t for t, _ in partial_runs], timings)
