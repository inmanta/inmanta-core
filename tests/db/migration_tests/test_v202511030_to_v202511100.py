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
import re
from collections import abc

import asyncpg
import pytest

from inmanta import data
from inmanta.dto.resource_state import HandlerResult

file_name_regex = re.compile("test_v([0-9]{9})_to_v[0-9]{9}")
part = file_name_regex.match(__name__)[1]


@pytest.mark.db_restore_dump(os.path.join(os.path.dirname(__file__), f"dumps/v{part}.sql"))
async def test_add_last_deploy_compliant_to_rps_table(
    postgresql_client: asyncpg.Connection, migrate_db_from: abc.Callable[[], abc.Awaitable[None]]
) -> None:
    """
    This adds the last_handler_run_compliant column to the rps table
    """
    await migrate_db_from()
    all_rps = await data.ResourcePersistentState.get_list()
    deployed_rps = {rps for rps in all_rps if rps.last_handler_run is HandlerResult.SUCCESSFUL}
    failed_skipped_rps = {rps for rps in all_rps if rps.last_handler_run in (HandlerResult.FAILED, HandlerResult.SKIPPED)}
    remaining_rps = set(all_rps) - deployed_rps - failed_skipped_rps
    assert all([rps.last_handler_run_compliant for rps in deployed_rps])
    assert all([not rps.last_handler_run_compliant for rps in failed_skipped_rps])
    assert all([rps.last_handler_run_compliant is None for rps in remaining_rps])
