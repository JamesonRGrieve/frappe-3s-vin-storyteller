# SPDX-License-Identifier: AGPL-3.0-or-later
"""Production-record maintenance from bench, with admin credentials from the environment only:

- `bench --site <site> vin-storyteller-migrate`: apply pending schema migrations.

A platform's app adds its own with `with_admin_connection`.

Host, port and database come from the site config (as the API uses them). The schema changes need a user
that may ALTER and CREATE, which the read-only API user must not be, so those credentials come only from
the environment: VIN_STORYTELLER_DB_ADMIN_USER and VIN_STORYTELLER_DB_ADMIN_PASSWORD.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from contextlib import closing
from typing import TYPE_CHECKING, cast

import click

from frappe.commands import get_site, pass_context

if TYPE_CHECKING:
	from frappe import _dict
	from vin_storyteller.dbapi import Connection

CONNECT_TIMEOUT_S = 10


def with_admin_connection[T](context: _dict[str, object], work: Callable[[Connection], T]) -> T:
	"""Run `work(connection)` on the production record as the admin user named in the environment."""
	import pymysql

	import frappe
	from vin_storyteller.migrations import MissingCredentials, admin_credentials
	from vin_storyteller.platforms import current

	try:
		user, password = admin_credentials(os.environ)
	except MissingCredentials as error:
		raise click.UsageError(str(error)) from error
	frappe.init(site=cast("str", get_site(context)))
	try:
		conf = frappe.conf
		connection = pymysql.connect(
			host=conf.get("vin_storyteller_db_host", "localhost"),
			port=int(conf.get("vin_storyteller_db_port", 3306)),
			user=user,
			password=password,
			database=conf.get("vin_storyteller_db_name", current().database),
			charset="utf8mb4",
			connect_timeout=CONNECT_TIMEOUT_S,
		)
		with closing(connection):
			return work(connection)
	finally:
		frappe.destroy()


@click.command("vin-storyteller-migrate")
@pass_context
def migrate_production_record(context: _dict[str, object]) -> None:
	"""Apply pending VIN Storyteller schema migrations."""
	from vin_storyteller.migrations import migrate_platform
	from vin_storyteller.platforms import current

	ran = with_admin_connection(
		context, lambda connection: migrate_platform(connection, "mariadb", current())
	)
	click.echo(f"applied: {', '.join(ran)}" if ran else "up to date")


commands: list[click.Command] = [migrate_production_record]
