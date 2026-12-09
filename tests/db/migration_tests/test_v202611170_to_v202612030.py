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

import os
import re
from collections import abc

import asyncpg
import pytest

file_name_regex = re.compile("test_v([0-9]{9})_to_v[0-9]{9}")
part = file_name_regex.match(__name__)[1]


async def get_collations(postgresql_client: asyncpg.Connection) -> dict[str, str]:
    """
    The collation of each text column, keyed by "table.column".
    """
    records = await postgresql_client.fetch("""
        SELECT c.relname AS table_name, a.attname AS column_name, coll.collname AS collation
        FROM pg_attribute AS a
        INNER JOIN pg_class AS c ON c.oid = a.attrelid
        INNER JOIN pg_namespace AS n ON n.oid = c.relnamespace
        INNER JOIN pg_collation AS coll ON coll.oid = a.attcollation
        WHERE n.nspname = 'public' AND c.relkind = 'r' AND a.attnum > 0 AND NOT a.attisdropped
        """)
    return {f"{r['table_name']}.{r['column_name']}": r["collation"] for r in records}


async def get_table_files(postgresql_client: asyncpg.Connection) -> dict[str, int]:
    """
    The file that stores each table. A table that is rewritten gets a new file.
    """
    records = await postgresql_client.fetch("""
        SELECT c.relname, c.relfilenode
        FROM pg_class AS c
        INNER JOIN pg_namespace AS n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public' AND c.relkind = 'r'
        """)
    return {r["relname"]: r["relfilenode"] for r in records}


async def get_text_values(postgresql_client: asyncpg.Connection, text_columns: abc.Iterable[str]) -> dict[str, list[str]]:
    """
    The values of the text columns of each table, one string per row, sorted in Python rather than by the database,
    because the database orders text by its collation.

    :param text_columns: the text columns, as "table.column".
    """
    columns_per_table: dict[str, list[str]] = {}
    for text_column in text_columns:
        table, column = text_column.split(".")
        columns_per_table.setdefault(table, []).append(column)
    return {
        table: sorted(
            str(list(record)) for record in await postgresql_client.fetch(f"SELECT {', '.join(columns)} FROM public.{table}")
        )
        for table, columns in columns_per_table.items()
    }


async def get_indexes(postgresql_client: asyncpg.Connection, table: str) -> set[str]:
    """
    The names of the indexes of the given table.
    """
    return {
        record["indexname"]
        for record in await postgresql_client.fetch(
            "SELECT indexname FROM pg_indexes WHERE schemaname = 'public' AND tablename = $1", table
        )
    }


@pytest.mark.db_restore_dump(os.path.join(os.path.dirname(__file__), f"dumps/v{part}.sql"))
async def test_text_columns_use_c_collation(
    postgresql_client: asyncpg.Connection, migrate_db_from: abc.Callable[[], abc.Awaitable[None]]
) -> None:
    """
    Verify that every text column moves to the C collation without rewriting its table or changing a row, and that the
    resource persistent state and discovered resource tables get the indexes for the lists users sort.
    """
    collations_before = await get_collations(postgresql_client)
    assert "C" not in collations_before.values()
    table_files_before = await get_table_files(postgresql_client)
    # The dump predates an earlier migration that changes other columns, so only the text values are compared
    text_values_before = await get_text_values(postgresql_client, collations_before)
    assert text_values_before["resource_persistent_state"]
    rps_indexes_before = await get_indexes(postgresql_client, "resource_persistent_state")
    discovered_indexes_before = await get_indexes(postgresql_client, "discoveredresource")

    await migrate_db_from()

    collations_after = await get_collations(postgresql_client)
    assert collations_after.keys() == collations_before.keys()
    assert set(collations_after.values()) == {"C"}
    assert await get_table_files(postgresql_client) == table_files_before
    assert await get_text_values(postgresql_client, collations_before) == text_values_before

    replaced_indexes = {
        "resource_persistent_state_environment_agent_resource_id_idx",
        "resource_persistent_state_environment_resource_id_value_res_idx",
        "resource_persistent_state_environment_resource_type_resourc_idx",
    }
    assert replaced_indexes <= rps_indexes_before
    assert await get_indexes(postgresql_client, "resource_persistent_state") == (rps_indexes_before - replaced_indexes) | {
        "resource_persistent_state_env_lower_agent_index",
        "resource_persistent_state_env_lower_resource_type_index",
        "resource_persistent_state_env_lower_resource_id_value_index",
        "resource_persistent_state_env_lower_resource_id_index",
    }
    assert await get_indexes(postgresql_client, "discoveredresource") == discovered_indexes_before | {
        "discoveredresource_env_lower_discovered_resource_id_index"
    }
