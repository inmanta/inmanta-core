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
    Make every text column use the C collation, which compares bytewise.

    An index on a text column is sorted by the collation of the column. The default collation of the database follows the
    sort rules of the operating system's C library, and those rules can change when the operating system of the database
    server is upgraded. An index built with the old rules then fails to find some of its rows. The C collation never
    changes its order.

    Changing the collation of a column doesn't rewrite the table, it only rebuilds the indexes on that column.

    The lists that users see sort text on (lower(col), col), and resource lists break ties on the resource id in the same
    way. The indexes that only served to sort the resource lists are replaced by indexes in that order, and discovered
    resources get one for their default sort. The resource list indexes end on lower(resource_id): the database only
    sorts on resource_id itself among resource ids that differ only in case, so it doesn't need to be in the index.
    """
    schema = """
        -- Some databases that installed v202403280 don't have these indexes
        DROP INDEX IF EXISTS public.resource_persistent_state_environment_agent_resource_id_idx;
        DROP INDEX IF EXISTS public.resource_persistent_state_environment_resource_id_value_res_idx;
        DROP INDEX IF EXISTS public.resource_persistent_state_environment_resource_type_resourc_idx;

        ALTER TABLE public.agent
            ALTER COLUMN name TYPE varchar COLLATE "C";

        ALTER TABLE public.agent_modules
            ALTER COLUMN agent_name TYPE varchar COLLATE "C",
            ALTER COLUMN inmanta_module_name TYPE varchar COLLATE "C";

        ALTER TABLE public.compile
            ALTER COLUMN removed_resource_sets TYPE varchar[] COLLATE "C",
            ALTER COLUMN failed_compile_message TYPE varchar COLLATE "C",
            ALTER COLUMN exporter_plugin TYPE varchar COLLATE "C";

        ALTER TABLE public.configurationmodel
            ALTER COLUMN project_constraints TYPE varchar COLLATE "C";

        ALTER TABLE public.configurationmodel_modules
            ALTER COLUMN inmanta_module_name TYPE varchar COLLATE "C",
            ALTER COLUMN inmanta_module_version TYPE varchar COLLATE "C",
            ALTER COLUMN extras TYPE varchar[] COLLATE "C";

        ALTER TABLE public.discoveredresource
            ALTER COLUMN discovered_resource_id TYPE varchar COLLATE "C",
            ALTER COLUMN discovery_resource_id TYPE varchar COLLATE "C",
            ALTER COLUMN resource_type TYPE varchar COLLATE "C",
            ALTER COLUMN resource_id_value TYPE varchar COLLATE "C",
            ALTER COLUMN agent TYPE varchar COLLATE "C";

        ALTER TABLE public.dryrun_resource
            ALTER COLUMN resource_id TYPE varchar COLLATE "C",
            ALTER COLUMN diff_status TYPE varchar COLLATE "C";

        ALTER TABLE public.environment
            ALTER COLUMN name TYPE varchar COLLATE "C",
            ALTER COLUMN repo_url TYPE varchar COLLATE "C",
            ALTER COLUMN repo_branch TYPE varchar COLLATE "C",
            ALTER COLUMN description TYPE varchar(255) COLLATE "C",
            ALTER COLUMN icon TYPE varchar(65535) COLLATE "C";

        ALTER TABLE public.environmentmetricsgauge
            ALTER COLUMN metric_name TYPE varchar COLLATE "C",
            ALTER COLUMN category TYPE varchar COLLATE "C";

        ALTER TABLE public.environmentmetricstimer
            ALTER COLUMN metric_name TYPE varchar COLLATE "C",
            ALTER COLUMN category TYPE varchar COLLATE "C";

        ALTER TABLE public.file
            ALTER COLUMN content_hash TYPE varchar COLLATE "C";

        ALTER TABLE public.inmanta_module
            ALTER COLUMN name TYPE varchar COLLATE "C",
            ALTER COLUMN version TYPE varchar COLLATE "C",
            ALTER COLUMN requirements TYPE varchar[] COLLATE "C";

        ALTER TABLE public.inmanta_user
            ALTER COLUMN username TYPE varchar COLLATE "C",
            ALTER COLUMN password_hash TYPE varchar COLLATE "C";

        ALTER TABLE public.module_files
            ALTER COLUMN inmanta_module_name TYPE varchar COLLATE "C",
            ALTER COLUMN inmanta_module_version TYPE varchar COLLATE "C",
            ALTER COLUMN file_content_hash TYPE varchar COLLATE "C",
            ALTER COLUMN path TYPE varchar COLLATE "C";

        ALTER TABLE public.notification
            ALTER COLUMN title TYPE varchar COLLATE "C",
            ALTER COLUMN message TYPE varchar COLLATE "C",
            ALTER COLUMN uri TYPE varchar COLLATE "C";

        ALTER TABLE public.parameter
            ALTER COLUMN name TYPE varchar COLLATE "C",
            ALTER COLUMN value TYPE varchar COLLATE "C",
            ALTER COLUMN resource_id TYPE varchar COLLATE "C",
            ALTER COLUMN source TYPE varchar COLLATE "C";

        ALTER TABLE public.project
            ALTER COLUMN name TYPE varchar COLLATE "C";

        ALTER TABLE public.report
            ALTER COLUMN command TYPE varchar COLLATE "C",
            ALTER COLUMN name TYPE varchar COLLATE "C",
            ALTER COLUMN errstream TYPE varchar COLLATE "C",
            ALTER COLUMN outstream TYPE varchar COLLATE "C";

        ALTER TABLE public.resource
            ALTER COLUMN resource_id TYPE varchar COLLATE "C",
            ALTER COLUMN agent TYPE varchar COLLATE "C",
            ALTER COLUMN attribute_hash TYPE varchar COLLATE "C",
            ALTER COLUMN resource_type TYPE varchar COLLATE "C",
            ALTER COLUMN resource_id_value TYPE varchar COLLATE "C";

        ALTER TABLE public.resource_diff
            ALTER COLUMN resource_id TYPE varchar COLLATE "C";

        ALTER TABLE public.resource_persistent_state
            ALTER COLUMN resource_id TYPE varchar COLLATE "C",
            ALTER COLUMN last_deployed_attribute_hash TYPE varchar COLLATE "C",
            ALTER COLUMN resource_type TYPE varchar COLLATE "C",
            ALTER COLUMN agent TYPE varchar COLLATE "C",
            ALTER COLUMN resource_id_value TYPE varchar COLLATE "C",
            ALTER COLUMN current_intent_attribute_hash TYPE varchar COLLATE "C",
            ALTER COLUMN last_handler_run TYPE varchar COLLATE "C",
            ALTER COLUMN blocked TYPE varchar COLLATE "C";

        ALTER TABLE public.resource_set
            ALTER COLUMN name TYPE varchar COLLATE "C";

        ALTER TABLE public.resourceaction
            ALTER COLUMN resource_version_ids TYPE varchar[] COLLATE "C";

        ALTER TABLE public.resourceaction_resource
            ALTER COLUMN resource_id TYPE varchar COLLATE "C";

        ALTER TABLE public.role
            ALTER COLUMN name TYPE varchar COLLATE "C";

        ALTER TABLE public.schedulersession
            ALTER COLUMN hostname TYPE varchar COLLATE "C";

        ALTER TABLE public.schemamanager
            ALTER COLUMN name TYPE varchar COLLATE "C";

        ALTER TABLE public.token
            ALTER COLUMN created_by TYPE varchar COLLATE "C",
            ALTER COLUMN client_types TYPE varchar[] COLLATE "C";

        ALTER TABLE public.unknownparameter
            ALTER COLUMN name TYPE varchar COLLATE "C",
            ALTER COLUMN source TYPE varchar COLLATE "C",
            ALTER COLUMN resource_id TYPE varchar COLLATE "C";

        CREATE INDEX resource_persistent_state_env_lower_agent_index
            ON public.resource_persistent_state (environment, lower(agent), agent, lower(resource_id));
        CREATE INDEX resource_persistent_state_env_lower_resource_type_index
            ON public.resource_persistent_state (environment, lower(resource_type), resource_type, lower(resource_id));
        CREATE INDEX resource_persistent_state_env_lower_resource_id_value_index
            ON public.resource_persistent_state (environment, lower(resource_id_value), resource_id_value, lower(resource_id));
        CREATE INDEX resource_persistent_state_env_lower_resource_id_index
            ON public.resource_persistent_state (environment, lower(resource_id), resource_id);
        CREATE INDEX discoveredresource_env_lower_discovered_resource_id_index
            ON public.discoveredresource (environment, lower(discovered_resource_id), discovered_resource_id);
    """
    await connection.execute(schema)
