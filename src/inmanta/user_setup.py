"""
Copyright 2023 Inmanta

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
import secrets
import socket

import click
from asyncpg import PostgresError

import nacl.pwhash
from inmanta import config, data
from inmanta.data import start_engine, stop_engine
from inmanta.dto.auth import AuthMethod
from inmanta.protocol.auth import auth
from inmanta.server import config as server_config
from inmanta.util import password_policy_violation


class ConnectionPoolException(Exception):
    """Exception that is raised if the connection to the connection pool fails"""


def generate_signing_config() -> str:
    hostname = socket.gethostname()
    return f"""[auth_jwt_default]
algorithm=HS256
sign=true
client_types=agent,compiler,api
key={secrets.token_urlsafe()}
expire=0
issuer=https://{hostname}:{server_config.server_bind_port.get()}/
audience=https://{hostname}:{server_config.server_bind_port.get()}/
"""


def validate_server_setup() -> None:
    """Validate the server configuration so that authentication is setup correctly."""
    config.Config.load_config(config_dir="/etc/inmanta/inmanta.d")

    value = click.confirm(
        "This command should be executed locally on the orchestrator you want to configure. Are you "
        "running this command locally?"
    )
    if value:
        # make sure auth is on
        if not server_config.server_enable_auth.get():
            raise click.ClickException(
                "Server authentication should be enabled before running the initial user setup. "
                "The option auth in the server section should be enabled."
            )

        click.echo(f"{'Server authentication: ' : <50}{click.style('enabled', fg='green')}")

        # The database user is the primary credential when auth_method=database, and a break-glass
        # fallback account when auth_method is oidc or jwt (used via the web-console local login
        # fallback). Any other value is rejected to catch typos.
        auth_method = server_config.server_auth_method.get()
        allowed_auth_methods = ("database", "oidc", "jwt")
        if auth_method not in allowed_auth_methods:
            raise click.ClickException(
                f"The server authentication method (auth_method in the server section) is '{auth_method}', "
                f"expected one of {', '.join(allowed_auth_methods)}."
            )

        click.echo(f"{'Server authentication method: ' : <50}{click.style(auth_method, fg='green')}")

        if auth_method != "database":
            click.echo(
                f"Note: auth_method is '{auth_method}'. Creating a break-glass database user for the web-console "
                "local login fallback. Make sure web-ui.oidc_local_fallback is enabled so it can be used."
            )

        # make sure there is auth config that supports signing tokens
        cfg = auth.AuthJWTConfig.get_sign_config()
        if cfg is None:
            click.echo("Error: No signing config available in the configuration.")
            click.echo("To use a new config, add the following to the configuration in /etc/inmanta/inmanta.d/auth.cfg:\n")
            click.echo(generate_signing_config())
            raise click.ClickException(
                "Make sure signing configuration is added to the config. See the documentation for details."
            )

        click.echo(f"{'Authentication signing config: ' : <50}{click.style('found', fg='green')}")

    else:
        raise click.ClickException("The user setup was aborted as it was not executed locally on the orchestrator")


async def connect_to_db() -> None:
    """
    Connect to the database
    """

    connection_pool_min_size = server_config.server_db_connection_pool_min_size.get()
    connection_pool_max_size = server_config.server_db_connection_pool_max_size.get()
    connection_timeout = server_config.server_db_connection_timeout.get()

    await start_engine(
        database_username=server_config.db_username.get(),
        database_password=server_config.db_password.get(),
        database_host=server_config.db_host.get(),
        database_port=server_config.db_port.get(),
        database_name=server_config.db_name.get(),
        create_db_schema=False,
        connection_pool_min_size=connection_pool_min_size,
        connection_pool_max_size=connection_pool_max_size,
        connection_timeout=connection_timeout,
    )


async def do_user_setup() -> None:
    """Perform the user setup that requires the database interaction"""
    try:
        click.echo(
            f"{'Trying to connect to DB:': <50}"
            f"{('%s (%s:%s)' % (server_config.db_name.get(), server_config.db_host.get(), server_config.db_port.get()))}"
        )
        await connect_to_db()
        click.echo(f"{'Connection to database' : <50}{click.style('success', fg='green')}")
        users = await data.User.get_list()

        if len(users):
            raise click.ClickException("There are already users in the database")

        username = click.prompt("What username do you want to use?", default="admin")
        if not username:
            raise click.ClickException("the username cannot be an empty string")

        password = click.prompt("What password do you want to use?", hide_input=True)
        password_violation = password_policy_violation(password)
        if password_violation is not None:
            raise click.ClickException(password_violation)

        pw_hash = nacl.pwhash.str(password.encode())

        # insert the user
        user = data.User(username=username, password_hash=pw_hash.decode(), auth_method=AuthMethod.database, is_admin=True)
        await user.insert()

        click.echo(f"{'User %s: ' % username : <50}{click.style('created', fg='green')}")
    except ConnectionPoolException as e:
        click.echo(f"{f'Connection to database {server_config.db_host.get()}' : <50}" f"{click.style('failed', fg='red')}")
        raise e
    except PostgresError:
        raise click.ClickException(
            "The version of the database is out of date: start the server to upgrade the database "
            "schema to the lastest version."
        )

    finally:
        await stop_engine()

    click.echo("Make sure to (re)start the orchestrator to activate all changes.")


@click.command(help="Do the initial user setup. This command should be executed on the orchestrator and not remotely.")
def cmd() -> None:
    # validate the setup so that we can setup a new user
    validate_server_setup()
    # check if there are already users
    asyncio.run(do_user_setup())


def main() -> None:
    cmd()


if __name__ == "__main__":
    main()
