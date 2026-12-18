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

from typing import Callable

import pytest

from inmanta import compiler, env, module, util
from inmanta.agent.cache import AgentCache
from inmanta.agent.handler import Commander, HandlerAPI, cache, provider


@pytest.mark.parametrize(
    "use, parameter, replacement",
    [
        (lambda: cache(timeout=10), "timeout", "use evict_after_creation instead"),
        (lambda: cache(for_version=True), "for_version", "use evict_after_creation or evict_after_last_access instead"),
        (lambda: cache(cacheNone=False), "cacheNone", "use cache_none instead"),
        (lambda: AgentCache().get_or_else("key", lambda: 1, timeout=10), "timeout", "use evict_after_creation instead"),
        (
            lambda: AgentCache().get_or_else("key", lambda: 1, for_version=True),
            "for_version",
            "use evict_after_creation or evict_after_last_access instead",
        ),
        (lambda: module.ModuleV2Source(urls=[]), "urls", "it is ignored"),
        (lambda: compiler.Compiler(cf_file="main.cf"), "cf_file", "it is ignored"),
    ],
)
def test_deprecated_parameter(use: Callable[[], object], parameter: str, replacement: str) -> None:
    """
    Passing a deprecated parameter raises a deprecation warning that points at the call.
    """
    with pytest.warns(DeprecationWarning, match=f"The {parameter} parameter of .* is deprecated.*{replacement}") as record:
        use()
    assert record[0].filename == __file__


@pytest.mark.parametrize(
    "use",
    [
        lambda: cache(evict_after_creation=10, cache_none=False),
        lambda: AgentCache().get_or_else("key", lambda: 1, evict_after_creation=10),
        lambda: module.ModuleV2Source(),
        lambda: compiler.Compiler(),
    ],
)
def test_no_warning_without_deprecated_parameter(use: Callable[[], object], recwarn: pytest.WarningsRecorder) -> None:
    """
    The same calls without a deprecated parameter raise no deprecation warning.
    """
    use()
    assert not [warning for warning in recwarn.list if issubclass(warning.category, DeprecationWarning)]


def test_cache_decorator_resolves_deprecated_parameters(recwarn: pytest.WarningsRecorder) -> None:
    """
    A method cached with deprecated parameters warns once at decoration time, not on each call.
    """

    class Handler:
        def __init__(self) -> None:
            self.cache = AgentCache()

        @cache(timeout=10, for_version=False)
        def value(self) -> int:
            return 1

    assert len([warning for warning in recwarn.list if issubclass(warning.category, DeprecationWarning)]) == 2
    recwarn.clear()
    handler = Handler()
    with handler.cache:
        assert handler.value() == 1
        assert handler.value() == 1
    assert not recwarn.list


def test_deprecated_strict_deps_check(tmp_path) -> None:
    """
    The strict_deps_check parameter of Project raises a deprecation warning.
    """
    (tmp_path / "project.yml").write_text("name: test\nmodulepath: libs\ndownloadpath: libs\n")
    (tmp_path / "main.cf").write_text("")
    with pytest.warns(DeprecationWarning, match="The strict_deps_check parameter of Project is deprecated.*it is ignored"):
        module.Project(str(tmp_path), strict_deps_check=True)


def test_deprecated_get_index_urls() -> None:
    """
    ProjectMetadata.get_index_urls raises a deprecation warning.
    """
    metadata = module.ProjectMetadata(name="test", pip={"index_url": "https://a", "extra_index_url": ["https://b"]})
    with pytest.warns(DeprecationWarning, match="ProjectMetadata.get_index_urls is deprecated") as record:
        assert metadata.get_index_urls() == ["https://a", "https://b"]
    assert record[0].filename == __file__


async def test_deprecated_int_schedule() -> None:
    """
    An int as the schedule of Scheduler.add_action raises a deprecation warning.
    """

    async def action() -> None:
        pass

    scheduler = util.Scheduler("test")
    try:
        with pytest.warns(DeprecationWarning, match="Passing an int as the schedule of Scheduler.add_action") as record:
            scheduler.add_action(action, 100)
        assert record[0].filename == __file__
    finally:
        await scheduler.stop()


class Agent:
    eventloop = None


class HandlerWithoutIo(HandlerAPI):
    def execute(self, ctx: object, resource: object, dry_run: bool = False) -> None:
        pass

    def check_facts(self, ctx: object, resource: object) -> dict[str, object]:
        return {}


class HandlerWithIo(HandlerWithoutIo):
    def __init__(self, agent: object, io: object = None) -> None:
        super().__init__(agent, io)


def test_deprecated_handler_io(recwarn: pytest.WarningsRecorder) -> None:
    """
    Passing io to the handler constructor raises a deprecation warning, also when it is None.
    """
    HandlerWithoutIo(Agent())
    assert not [warning for warning in recwarn.list if issubclass(warning.category, DeprecationWarning)]

    with pytest.warns(DeprecationWarning, match="The io parameter of the handler constructor is deprecated") as record:
        HandlerWithIo(Agent())
    assert record[0].filename == __file__


def test_deprecated_handler_io_at_registration(recwarn: pytest.WarningsRecorder) -> None:
    """
    Registering a handler whose constructor takes io raises a deprecation warning that points at the registration.
    """
    try:
        provider("test::WithoutIo")(HandlerWithoutIo)
        assert not [warning for warning in recwarn.list if issubclass(warning.category, DeprecationWarning)]

        with pytest.warns(
            DeprecationWarning, match="The io parameter of the constructor of handler HandlerWithIo is deprecated"
        ) as record:
            provider("test::WithIo")(HandlerWithIo)
        assert record[0].filename == __file__
    finally:
        for resource_type in ("test::WithoutIo", "test::WithIo"):
            Commander.get_handlers().pop(resource_type, None)


@pytest.mark.parametrize("method, arguments", [("install_from_index", [[]]), ("install_from_list", [[]])])
def test_deprecated_env_install_methods(method: str, arguments: list[object]) -> None:
    """
    The ISO6 install methods raise a deprecation warning. Without requirements they fail before installing anything.
    """
    with pytest.warns(DeprecationWarning, match=f"{method} is deprecated.*use install_for_config instead") as record:
        with pytest.raises(Exception, match="requires at least one requirement"):
            getattr(env.process_env, method)(*arguments)
    assert record[0].filename == __file__
