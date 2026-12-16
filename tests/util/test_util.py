"""
Copyright 2022 Inmanta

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
import dataclasses
import datetime
import logging
import uuid
import zoneinfo
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from queue import Queue
from threading import Event
from typing import Optional

import pytest

import inmanta
from inmanta import util
from inmanta.util import (
    CronSchedule,
    CycleException,
    IntervalSchedule,
    NamedLock,
    ScheduledTask,
    TaskSchedule,
    ensure_future_and_handle_exception,
    join_threadpools,
    stable_depth_first,
)
from utils import LogSequence, get_product_meta_data, log_contains, no_error_in_logs

LOGGER = logging.getLogger(__name__)


def test_interval_schedule() -> None:
    """
    Verifies that the IntervalSchedule class' primary methods work as expected.
    """
    simple: TaskSchedule = IntervalSchedule(interval=1.0)
    assert simple.get_initial_delay() == 1.0
    assert simple.get_next_delay() == 1.0
    with_delay: TaskSchedule = IntervalSchedule(interval=1.0, initial_delay=0.0)
    assert with_delay.get_initial_delay() == 0.0
    assert with_delay.get_next_delay() == 1.0


def test_interval_schedule_equals() -> None:
    """
    Verifies that the IntervalSchedule class' equality checks work as expected.
    """
    assert IntervalSchedule(interval=1.0) == IntervalSchedule(interval=1.0)
    assert IntervalSchedule(interval=1.0) != IntervalSchedule(interval=2.0)
    assert IntervalSchedule(interval=1.0, initial_delay=0.5) == IntervalSchedule(interval=1.0, initial_delay=0.5)
    assert IntervalSchedule(interval=1.0, initial_delay=0.5) != IntervalSchedule(interval=1.0, initial_delay=0.0)


def test_cron_schedule(monkeypatch) -> None:
    """
    Verifies that the CronSchedule class' primary methods work as expected.
    """

    def freeze_time(time: datetime.datetime) -> None:
        """
        Freeze time to a given value to avoid race conditions.
        """

        class frozendatetime(datetime.datetime):
            @classmethod
            def now(cls, tz: Optional[datetime.tzinfo] = None) -> datetime.datetime:
                if tz is None:
                    return time if time.tzinfo is None else time.astimezone(datetime.timezone.utc).replace(tzinfo=None)
                else:
                    aware: datetime.datetime = time if time.tzinfo is not None else time.replace(tzinfo=datetime.timezone.utc)
                    return aware.astimezone(tz)

        monkeypatch.setattr(datetime, "datetime", frozendatetime)

    # min hour day month dow
    schedule: TaskSchedule = CronSchedule(cron="1 2 * * *")

    # year month day hour min sec ms
    now: datetime.datetime = datetime.datetime(2022, 6, 16, 10, 15, 3, 0)
    freeze_time(now)
    next_delta: datetime.timedelta = datetime.datetime(2022, 6, 17, 2, 1, 0, 0) - now
    assert schedule.get_initial_delay() == schedule.get_next_delay() == next_delta.total_seconds()

    tomorrow: datetime.datetime = now + datetime.timedelta(days=1, seconds=42)
    freeze_time(tomorrow)
    assert schedule.get_initial_delay() == schedule.get_next_delay() == next_delta.total_seconds() - 42


def test_cron_schedule_equals() -> None:
    """
    Verifies that the CronSchedule class' equality checks work as expected.
    """
    assert CronSchedule(cron="1 2 * * *") == CronSchedule(cron="1 2 * * *")
    assert CronSchedule(cron="1 2 * * *") != CronSchedule(cron="0 2 * * *")


async def test_scheduler_remove(caplog):
    scheduler = util.Scheduler("remove")

    i = []

    async def action():
        i.append(0)

    schedule: IntervalSchedule = IntervalSchedule(0.05, 0)
    scheduler.add_action(action, schedule)

    while len(i) == 0:
        await asyncio.sleep(0.01)

    assert ScheduledTask(action=action, schedule=schedule) in scheduler._scheduled
    scheduler.remove(ScheduledTask(action=action, schedule=schedule))
    length = len(i)
    await asyncio.sleep(0.1)
    assert len(i) == length
    assert not scheduler._executing_tasks[action]
    assert not (action, schedule) in scheduler._scheduled
    no_error_in_logs(caplog)


async def test_scheduler_remove_same_action() -> None:
    """
    Verify that removing an action from the scheduler works as intended in the presence of other similar scheduled actions.
    As long as there exists no other scheduled action for exactly the same action and schedule, removal should be unambiguous.
    This test includes verification of potential edge cases such as `partial` of the same function, locally defined functions
    within a body that gets evaluated twice, ...
    """

    scheduler = util.Scheduler("remove_same_action")

    async def myaction() -> None:
        pass

    schedule_one: TaskSchedule = IntervalSchedule(100)
    schedule_two: TaskSchedule = IntervalSchedule(200)

    # same action, different schedule => expect distinct tasks
    scheduler.add_action(myaction, schedule_one)
    scheduler.add_action(myaction, schedule_two)

    # same action wrapped in `partial`, same schedule => expect distinct tasks
    partial_one = partial(myaction)
    partial_two = partial(myaction)
    assert partial_one != partial_two
    scheduler.add_action(partial_one, schedule_one)
    scheduler.add_action(partial_two, schedule_one)

    locally_defined: list[object] = []

    def add_locally_defined() -> None:
        async def myaction() -> None:
            pass

        assert ScheduledTask(action=myaction, schedule=schedule_one) not in scheduler._scheduled
        scheduler.add_action(myaction, schedule_one)
        locally_defined.append(myaction)

    add_locally_defined()
    add_locally_defined()

    scheduler.add_action(myaction, schedule_two)
    assert ScheduledTask(action=myaction, schedule=schedule_one) in scheduler._scheduled
    assert ScheduledTask(action=myaction, schedule=schedule_two) in scheduler._scheduled
    assert ScheduledTask(action=partial_one, schedule=schedule_one) in scheduler._scheduled
    assert ScheduledTask(action=partial_two, schedule=schedule_one) in scheduler._scheduled
    assert ScheduledTask(action=locally_defined[0], schedule=schedule_one) in scheduler._scheduled
    assert ScheduledTask(action=locally_defined[1], schedule=schedule_one) in scheduler._scheduled

    scheduler.remove(ScheduledTask(action=myaction, schedule=schedule_one))
    assert ScheduledTask(action=myaction, schedule=schedule_one) not in scheduler._scheduled
    assert ScheduledTask(action=myaction, schedule=schedule_two) in scheduler._scheduled
    assert ScheduledTask(action=partial_one, schedule=schedule_one) in scheduler._scheduled
    assert ScheduledTask(action=partial_two, schedule=schedule_one) in scheduler._scheduled
    assert ScheduledTask(action=locally_defined[0], schedule=schedule_one) in scheduler._scheduled
    assert ScheduledTask(action=locally_defined[1], schedule=schedule_one) in scheduler._scheduled

    scheduler.remove(ScheduledTask(action=myaction, schedule=schedule_two))
    assert ScheduledTask(action=myaction, schedule=schedule_two) not in scheduler._scheduled
    assert ScheduledTask(action=partial_one, schedule=schedule_one) in scheduler._scheduled
    assert ScheduledTask(action=partial_two, schedule=schedule_one) in scheduler._scheduled
    assert ScheduledTask(action=locally_defined[0], schedule=schedule_one) in scheduler._scheduled
    assert ScheduledTask(action=locally_defined[1], schedule=schedule_one) in scheduler._scheduled

    scheduler.remove(ScheduledTask(action=partial_one, schedule=schedule_one))
    assert ScheduledTask(action=partial_one, schedule=schedule_one) not in scheduler._scheduled
    assert ScheduledTask(action=partial_two, schedule=schedule_one) in scheduler._scheduled
    assert ScheduledTask(action=locally_defined[0], schedule=schedule_one) in scheduler._scheduled
    assert ScheduledTask(action=locally_defined[1], schedule=schedule_one) in scheduler._scheduled

    scheduler.remove(ScheduledTask(action=partial_two, schedule=schedule_one))
    assert ScheduledTask(action=partial_two, schedule=schedule_one) not in scheduler._scheduled
    assert ScheduledTask(action=locally_defined[0], schedule=schedule_one) in scheduler._scheduled
    assert ScheduledTask(action=locally_defined[1], schedule=schedule_one) in scheduler._scheduled

    scheduler.remove(ScheduledTask(action=locally_defined[0], schedule=schedule_one))
    assert ScheduledTask(action=locally_defined[0], schedule=schedule_one) not in scheduler._scheduled
    assert ScheduledTask(action=locally_defined[1], schedule=schedule_one) in scheduler._scheduled

    scheduler.remove(ScheduledTask(action=locally_defined[1], schedule=schedule_one))
    assert ScheduledTask(action=locally_defined[1], schedule=schedule_one) not in scheduler._scheduled


async def test_scheduler_stop(caplog):
    sched = util.Scheduler("stop")

    i = []

    async def action():
        i.append(0)
        return "A"

    sched.add_action(action, IntervalSchedule(0.05, 0))

    while len(i) == 0:
        await asyncio.sleep(0.01)

    await sched.stop()

    length = len(i)
    await asyncio.sleep(0.1)
    assert len(i) == length
    no_error_in_logs(caplog)

    caplog.clear()
    sched.add_action(action, IntervalSchedule(0.05, 0))
    assert "Scheduling action 'action', while scheduler is stopped" in caplog.messages
    assert not sched._executing_tasks[action]


async def test_scheduler_async_run_fail(caplog):
    sched = util.Scheduler("xxx")

    i = []

    async def action():
        i.append(0)
        await asyncio.sleep(0)
        raise Exception("Marker")

    sched.add_action(action, IntervalSchedule(0.05, 0))

    while len(i) == 0:
        await asyncio.sleep(0.01)

    await sched.stop()

    length = len(i)
    await asyncio.sleep(0.1)
    assert len(i) == length
    assert not sched._executing_tasks[action]

    print(caplog.messages)

    log_contains(caplog, "inmanta.util", logging.ERROR, "Uncaught exception while executing scheduled action")


async def test_scheduler_run_async(caplog):
    sched = util.Scheduler("xxx")

    i = []

    async def action():
        i.append(0)

    sched.add_action(action, IntervalSchedule(0.05, 0))

    while len(i) == 0:
        await asyncio.sleep(0.01)

    await sched.stop()

    length = len(i)
    await asyncio.sleep(0.1)
    assert len(i) == length
    assert not sched._executing_tasks[action]
    no_error_in_logs(caplog)


async def test_scheduler_cancel_executing_tasks() -> None:
    """
    Verify that executing tasks are cancelled when the scheduler is stopped.
    """

    @dataclasses.dataclass
    class TaskStatus:
        task_is_executing: bool = False
        task_was_cancelled: bool = False

    task_status = TaskStatus()

    async def action():
        task_status.task_is_executing = True
        try:
            await asyncio.sleep(1000)
        except asyncio.CancelledError:
            task_status.task_was_cancelled = True
            raise

    sched = util.Scheduler("xxx")
    sched.add_action(action, IntervalSchedule(interval=1000, initial_delay=0))
    await util.retry_limited(lambda: task_status.task_is_executing, timeout=10)
    assert task_status.task_is_executing
    assert not task_status.task_was_cancelled
    assert sched._executing_tasks[action]
    await sched.stop()
    await util.retry_limited(lambda: task_status.task_was_cancelled, timeout=10)
    assert not sched._executing_tasks[action]


@pytest.mark.parametrize("cancel_on_stop", [True, False])
async def test_scheduler_waits_on_shutdown(cancel_on_stop) -> None:
    """
    Verify that tasks can be tagged to be awaited when the scheduler is stopped.
    """

    @dataclasses.dataclass
    class TaskStatus:
        task_is_executing: bool = False
        task_was_cancelled: bool = False
        task_was_executed: bool = False

    task_status = TaskStatus()

    async def action():
        task_status.task_is_executing = True
        try:
            await asyncio.sleep(0.2)
        except asyncio.CancelledError:
            task_status.task_was_cancelled = True
            raise
        task_status.task_was_executed = True

    sched = util.Scheduler("test_await_tasks_on_shutdown")
    sched.add_action(action, IntervalSchedule(interval=1000, initial_delay=0), cancel_on_stop=cancel_on_stop)
    await util.retry_limited(lambda: task_status.task_is_executing, timeout=3)

    await sched.stop()

    if cancel_on_stop:
        await util.retry_limited(lambda: task_status.task_was_cancelled, timeout=3)
        assert not task_status.task_was_executed
    else:
        await util.retry_limited(lambda: task_status.task_was_executed, timeout=3)
        assert not task_status.task_was_cancelled


async def test_ensure_future_and_handle_exception(caplog):
    caplog.set_level(logging.INFO)

    async def success():
        LOGGER.info("Success")

    async def fail():
        LOGGER.info("Fail")
        raise Exception("message F")

    ensure_future_and_handle_exception(LOGGER, "marker 1", success(), notify_done_callback=lambda x: None)
    ensure_future_and_handle_exception(LOGGER, "marker 2", fail(), notify_done_callback=lambda x: None)

    await asyncio.sleep(0.2)

    LogSequence(caplog).contains("test_util", logging.INFO, "Success")
    final = (
        LogSequence(caplog).contains("test_util", logging.INFO, "Fail").contains("test_util", logging.ERROR, "marker 2").index
        - 1
    )
    exception = caplog.get_records("call")[final].exc_info[1]
    assert str(exception) == "message F"


def test_stable_dfs():
    def expand_graph(gs):
        """expand a graph od the form
        a: a b c d
        """
        nodes = set()
        edges = {}

        for line in gs.split("\n"):
            if not line.strip():
                continue
            f, t = line.split(":")
            f = f.strip()
            if not f:
                continue
            nodes.add(f)
            t = t.strip()
            if not t:
                continue
            ts = [target.strip() for target in t.split(" ") if target.strip()]
            for target in ts:
                nodes.add(target)
            edges[f] = ts
        return list(nodes), edges

    graph = expand_graph("""
    e: f
    ab: b c
    b: c d
    h: i
    0:
    """)
    seq = stable_depth_first(*graph)
    assert seq == ["0", "c", "d", "b", "ab", "f", "e", "i", "h"]

    graph = expand_graph("""
        e: f
        b: c d
        ab: c b
        h: i
        0:
        """)
    seq = stable_depth_first(*graph)
    assert seq == ["0", "c", "d", "b", "ab", "f", "e", "i", "h"]

    with pytest.raises(CycleException) as e:
        stable_depth_first(*expand_graph("ab: ab"))

    assert e.value.nodes == ["ab"]

    with pytest.raises(CycleException) as e:
        stable_depth_first(*expand_graph("""ab: b
        b: ab"""))

    assert e.value.nodes == ["b", "ab"]

    # missing nodes
    graph, edges = expand_graph("""ab: b""")
    graph.remove("b")

    seq = stable_depth_first(graph, edges)
    assert seq == ["b", "ab"]


def test_is_sub_dict():
    identifier = uuid.uuid4()
    now = datetime.datetime.now()
    dct = {1: 2, "test": False, "date": now, "id": identifier, "str": "string"}

    assert util.is_sub_dict({}, dct)
    assert util.is_sub_dict({1: 2}, dct)
    assert util.is_sub_dict({"test": False}, dct)
    assert util.is_sub_dict({"date": now}, dct)
    assert util.is_sub_dict({"id": identifier}, dct)
    assert util.is_sub_dict({"str": "string"}, dct)
    assert util.is_sub_dict({"test": False, "date": now}, dct)
    assert not util.is_sub_dict({"test": True, "date": now}, dct)
    assert not util.is_sub_dict({"test": False, "date": datetime.datetime.now()}, dct)
    assert not util.is_sub_dict({1: 2, "test": False, "date": now, "id": identifier, "val": "val"}, dct)


def test_get_product_meta_data():
    """Basic smoke test for testing utils"""
    assert get_product_meta_data() is not None


async def test_named_lock():
    lock = NamedLock()
    await lock.acquire("a")
    await lock.acquire("b")
    await lock.release("b")
    fut = asyncio.create_task(lock.acquire("a"))
    assert not fut.done()
    await lock.release("a")
    await fut
    await lock.release("a")
    # Don't leak
    assert not lock._named_locks


async def test_named_lock_global_exclusive_lock_no_named_locks_held():
    """
    When no named lock is held, the global exclusive lock can be entered immediately.
    """
    lock = NamedLock()
    async with lock.global_exclusive_lock():
        pass
    # No state is leaked
    assert not lock._named_locks


async def test_named_lock_global_exclusive_lock_waits_for_held_named_locks():
    """
    When named locks are held at the time the global exclusive lock is requested, entering its
    context is delayed until all those named locks are released.
    """
    lock = NamedLock()
    await lock.acquire("a")
    await lock.acquire("b")

    entered = asyncio.Event()

    async def enter_global_exclusive_lock() -> None:
        async with lock.global_exclusive_lock():
            entered.set()

    fut = asyncio.create_task(enter_global_exclusive_lock())

    # Give the task a chance to run: it must block because named locks are still held
    await asyncio.sleep(0)
    assert not entered.is_set()

    # Releasing one of the two named locks is not enough
    await lock.release("a")
    await asyncio.sleep(0)
    assert not entered.is_set()

    # Releasing the last named lock unblocks the global exclusive lock
    await lock.release("b")
    await asyncio.wait_for(fut, timeout=1)
    assert entered.is_set()


async def test_named_lock_global_exclusive_lock_blocks_new_acquisitions():
    """
    While the global exclusive lock is held, no named lock can be acquired. New acquisitions
    block until the global exclusive lock is released.
    """
    lock = NamedLock()

    release_global_lock = asyncio.Event()
    holding_global_lock = asyncio.Event()

    async def hold_global_exclusive_lock() -> None:
        async with lock.global_exclusive_lock():
            holding_global_lock.set()
            await release_global_lock.wait()

    global_lock_task = asyncio.create_task(hold_global_exclusive_lock())
    # No named locks are held, so the global exclusive lock is entered immediately
    await asyncio.wait_for(holding_global_lock.wait(), timeout=1)

    # An attempt to acquire a named lock must block while the global exclusive lock is held
    acquire_fut = asyncio.create_task(lock.acquire("a"))
    await asyncio.sleep(0)
    assert not acquire_fut.done()

    # Releasing the global exclusive lock unblocks the named lock acquisition
    release_global_lock.set()
    await asyncio.wait_for(global_lock_task, timeout=1)
    await asyncio.wait_for(acquire_fut, timeout=1)

    await lock.release("a")
    # Don't leak
    assert not lock._named_locks


async def test_named_lock_global_exclusive_lock_mutual_exclusion():
    """
    The global exclusive lock guarantees that no named lock is held while its context executes:
    a named lock acquired before the global exclusive lock must be released before the context
    is entered, and a named lock acquired after the global exclusive lock is released cannot be
    held while the context executes.
    """
    lock = NamedLock()
    events: list[str] = []

    await lock.acquire("a")

    async def use_global_exclusive_lock() -> None:
        async with lock.global_exclusive_lock():
            events.append("global-enter")
            # Yield control to give any (incorrectly) unblocked named lock acquisition a chance to run
            await asyncio.sleep(0)
            events.append("global-exit")

    async def use_named_lock() -> None:
        # Wait until the global exclusive lock is requested, then attempt to acquire a named lock
        await lock.acquire("b")
        events.append("named-acquired")
        await lock.release("b")

    global_task = asyncio.create_task(use_global_exclusive_lock())
    # Make sure the global exclusive lock is requested first and is blocked on the held "a" lock
    await asyncio.sleep(0)
    named_task = asyncio.create_task(use_named_lock())
    await asyncio.sleep(0)

    # Neither task can make progress while "a" is held
    assert events == []

    # Releasing "a" lets the global exclusive lock proceed; the named lock acquisition must wait
    # until the global exclusive lock context has fully completed.
    await lock.release("a")
    await asyncio.wait_for(asyncio.gather(global_task, named_task), timeout=1)

    assert events == ["global-enter", "global-exit", "named-acquired"]
    # Don't leak
    assert not lock._named_locks


def test_running_test_fixture():
    """
    Assert that the RUNNING_TESTS variable is set to True when we run the tests
    """
    assert inmanta.RUNNING_TESTS


async def test_threadpool_join():
    tp = ThreadPoolExecutor()

    hanglock = Event()
    done = Queue()

    eventloop = asyncio.get_event_loop()

    async def cor():
        await asyncio.sleep(0.02)

    def worker():
        # hang on lock
        hanglock.wait()
        # hang on ioloop
        block = asyncio.run_coroutine_threadsafe(cor(), loop=eventloop)
        block.result()
        done.put("A")

    for i in range(5):
        tp.submit(worker)

    tp.shutdown(wait=False)
    assert done.qsize() == 0
    hanglock.set()
    assert done.qsize() == 0
    await join_threadpools([tp])
    # verify we are done
    tp.shutdown(wait=True)
    assert done.qsize() == 5


def test_datetime_iso_format(time_machine):
    """
    Unit test for the util.datetime_iso_format function
    """
    # Daylight saving time date (UTC+2)
    time_machine.move_to(
        datetime.datetime(2023, 10, 3, 9, 00, 00, 000000, tzinfo=zoneinfo.ZoneInfo("Europe/Brussels")), tick=False
    )
    # Naive timestamp:
    timestamp = datetime.datetime.now()

    timestamp_iso_str = util.datetime_iso_format(timestamp=timestamp, tz_aware=True)
    assert timestamp_iso_str == "2023-10-03T09:00:00.000000+00:00"
    timestamp_iso_str = util.datetime_iso_format(timestamp=timestamp, tz_aware=False)
    assert timestamp_iso_str == "2023-10-03T09:00:00.000000"  # Naive timestamps are assumed UTC

    # Aware timestamp:
    timestamp = datetime.datetime.now().astimezone()

    timestamp_iso_str = util.datetime_iso_format(timestamp=timestamp, tz_aware=True)
    assert timestamp_iso_str == "2023-10-03T09:00:00.000000+02:00"
    timestamp_iso_str = util.datetime_iso_format(timestamp=timestamp, tz_aware=False)
    assert timestamp_iso_str == "2023-10-03T07:00:00.000000"

    # Non-daylight saving time date (UTC+1)
    time_machine.move_to(
        datetime.datetime(2023, 12, 3, 9, 00, 00, 000000, tzinfo=zoneinfo.ZoneInfo("Europe/Brussels")), tick=False
    )
    # Naive timestamp
    timestamp = datetime.datetime.now()

    timestamp_iso_str = util.datetime_iso_format(timestamp=timestamp, tz_aware=True)
    assert timestamp_iso_str == "2023-12-03T09:00:00.000000+00:00"
    timestamp_iso_str = util.datetime_iso_format(timestamp=timestamp, tz_aware=False)
    assert timestamp_iso_str == "2023-12-03T09:00:00.000000"

    # Aware timestamp
    timestamp = datetime.datetime.now().astimezone()

    timestamp_iso_str = util.datetime_iso_format(timestamp=timestamp, tz_aware=True)
    assert timestamp_iso_str == "2023-12-03T09:00:00.000000+01:00"
    timestamp_iso_str = util.datetime_iso_format(timestamp=timestamp, tz_aware=False)
    assert timestamp_iso_str == "2023-12-03T08:00:00.000000"


def test_natural_sort_key() -> None:
    """
    Verify that natural_sort_key sorts on the lowercase form first and on the value itself second, and that it only
    lowercases the letters A to Z.
    """
    names = ["agent1", "Agent2", "agent-a", "agent_b", "Zeta", "alpha", "Alpha", "éa", "Éb"]
    # "Éb" sorts before "éa": "É" isn't lowercased, and it sorts before "é"
    assert sorted(names, key=util.natural_sort_key) == [
        "agent-a",
        "agent1",
        "Agent2",
        "agent_b",
        "Alpha",
        "alpha",
        "Zeta",
        "Éb",
        "éa",
    ]
