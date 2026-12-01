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

Benchmark put_partial with many resources spread over many resource sets.
"""

import collections
import functools
import os
import time

import pytest

from inmanta import data
from inmanta.server.services.orchestrationservice import OrchestrationService, PartialUpdateMerger

NB_RESOURCES = int(os.environ.get("NB_RESOURCES", "20000"))
NB_AGENTS = 20


def make_resource(key: str, version: int, value: str, requires: list[str]) -> dict[str, object]:
    return {
        "key": key,
        "value": value,
        "id": f"test::Resource[agent{sum(key.encode()) % NB_AGENTS},key={key}],v={version}",
        "send_event": False,
        "purged": False,
        "requires": requires,
    }


def resource_id(key: str) -> str:
    return f"test::Resource[agent{sum(key.encode()) % NB_AGENTS},key={key}]"


NB_SHARED = 1000
NB_RENAMED = 15


def requires_for(mode: str, s: int, i: int, shift: int = 0) -> list[str]:
    if mode == "shifting":
        return [resource_id(f"shared-{(i + shift) % NB_SHARED}")]
    if mode == "chain":
        return [resource_id(f"set{s}-{i - 1}")] if i > 0 else []
    if mode == "shared":
        return [resource_id(f"shared-{i % NB_SHARED}")]
    if mode == "rename":
        return [resource_id(f"shared-{s % NB_SHARED}")] if NB_RENAMED <= i < NB_RENAMED + 5 else []
    if mode == "cross":
        return [resource_id(f"set{s - 1}-{i}")] if s > 0 else []
    return []


def set_resources(s: int, per_set: int, version: int, value: str, mode: str, shift: int = 0) -> list[dict[str, object]]:
    def key(i: int) -> str:
        if mode == "rename" and i < NB_RENAMED:
            return f"set{s}-g{shift}-{i}"
        return f"set{s}-{i}"

    result = [make_resource(key(i), version, value, requires_for(mode, s, i, shift)) for i in range(per_set)]
    if mode in ("shared", "shifting", "rename"):
        result += [make_resource(f"shared-{i}", version, "shared", []) for i in range(NB_SHARED)]
    return result


def timed(timings: dict[str, list[float]], name: str, func):
    @functools.wraps(func)
    async def wrapper(*args, **kwargs):
        start = time.perf_counter()
        try:
            return await func(*args, **kwargs)
        finally:
            timings[name].append(time.perf_counter() - start)

    return wrapper


@pytest.mark.parametrize("nb_sets", [int(s) for s in os.environ.get("NB_SETS", "1,5,100").split(",")])
@pytest.mark.parametrize("mode", os.environ.get("MODES", "none,chain,shared,cross").split(","))
async def test_put_partial_sets_scaling(server, client, environment, clienthelper, monkeypatch, nb_sets, mode) -> None:
    per_set = NB_RESOURCES // nb_sets
    version = await clienthelper.get_version()
    by_id = {}
    resource_sets = {}
    for s in range(nb_sets):
        for r in set_resources(s, per_set, version, "a", mode):
            by_id[r["id"]] = r
            if "shared-" not in str(r["id"]):
                resource_sets[str(r["id"]).rsplit(",v=", 1)[0]] = f"set-{s}"
    resources = list(by_id.values())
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
    full = time.perf_counter() - start

    timings: dict[str, list[float]] = collections.defaultdict(list)
    for owner, name in [
        (data.ResourceSet, "get_requires_that_can_form_cycle"),
        (data.ResourceSet, "get_requires_on_removed_resources"),
        (data.ResourceSet, "insert_sets_and_resources"),
        (PartialUpdateMerger, "create"),
        (OrchestrationService, "_put_version"),
    ]:
        if hasattr(owner, name):
            monkeypatch.setattr(owner, name, timed(timings, name, getattr(owner, name)))

    if os.environ.get("ANALYZE"):
        async with data.Resource.get_connection() as con:
            await con.execute("ANALYZE")
    if os.environ.get("EXPLAIN"):
        original_fetch = data.ResourceSet._fetch_query.__func__

        async def explaining_fetch(cls, query, *values, connection=None):
            if "new_requires AS" in query or "resource_id_dependency = ANY" in query:
                plan = await connection.fetch("EXPLAIN (ANALYZE, BUFFERS) " + query, *values)
                with open(os.environ["EXPLAIN"], "a") as fh:
                    fh.write(f"=== {NB_RESOURCES} resources, {nb_sets} sets, mode={mode}\n")
                    fh.write("\n".join(r[0] for r in plan) + "\n")
            return await original_fetch(cls, query, *values, connection=connection)

        monkeypatch.setattr(data.ResourceSet, "_fetch_query", classmethod(explaining_fetch))

    partial_times = []
    for i in range(int(os.environ.get("NB_PARTIALS", "3"))):
        partial_by_id = {}
        partial_sets = {}
        for s in range(nb_sets) if mode == "rename" else [i % nb_sets]:
            for r in set_resources(s, per_set, 0, f"b{i}", mode, shift=i + 1):
                partial_by_id[r["id"]] = r
                if "shared-" not in str(r["id"]):
                    partial_sets[str(r["id"]).rsplit(",v=", 1)[0]] = f"set-{s}"
        partial = list(partial_by_id.values())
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
        partial_times.append(time.perf_counter() - start)

    print(f"\n=== {NB_RESOURCES} resources, {nb_sets} sets, mode={mode}: full {full:.2f}s")
    print("put_partial: " + ", ".join(f"{t:.2f}s" for t in partial_times))
    for name in ("get_requires_that_can_form_cycle", "get_requires_on_removed_resources", "_put_version"):
        print(f"  {name} per call: " + ", ".join(f"{t:.2f}" for t in timings[name]))
    for name, values in sorted(timings.items(), key=lambda kv: -sum(kv[1])):
        print(f"  {name:36} avg {sum(values) / len(values):.3f}s")
