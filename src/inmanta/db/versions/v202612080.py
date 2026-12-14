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

from asyncpg import Connection


async def update(connection: Connection) -> None:
    """
    Add a GIN index on the requires relationships of the resources, so that the resources that require any of a given
    set of resources can be looked up without scanning all resources of a version.
    """
    schema = """
        CREATE INDEX resource_requires_index ON public.resource USING gin ((attributes->'requires') jsonb_ops);
    """
    await connection.execute(schema)
