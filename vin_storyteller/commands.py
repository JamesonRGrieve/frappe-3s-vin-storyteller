# SPDX-License-Identifier: AGPL-3.0-or-later
"""Production-record maintenance from bench, with admin credentials from the environment only:

- `bench --site <site> vin-storyteller-migrate [--platform <key>]`: apply pending schema migrations, to every
  platform's record or to one, and count its cars anew for the statistics page. Run it after every load of data.

- `bench --site <site> vin-storyteller-example [--cars <n>] [--remove]`: made-up cars with their pages, on a site with no
  real ones. They go into the site's own database, so this one needs no credentials.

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
	from vin_storyteller.platform import Platform

CONNECT_TIMEOUT_S = 10


def with_admin_connection[T](
	context: _dict[str, object], work: Callable[[Connection], T], platform: str = ""
) -> T:
	"""Run `work(connection)` on a platform's production record as the admin user named in the environment. `platform` is
	its key, which a site with one platform doesn't need."""
	return on_records(context, lambda _platform, connection: work(connection), lambda: [_of_key(platform)])[0]


def _of_key(key: str) -> Platform:
	from vin_storyteller.platforms import current

	return current(key)


def _every() -> list[Platform]:
	from vin_storyteller.platforms import installed

	return list(installed())


def on_records[T](
	context: _dict[str, object],
	work: Callable[[Platform, Connection], T],
	asked: Callable[[], list[Platform]],
) -> list[T]:
	"""`work` on each platform's record, one after the other; `asked` is called once the site is open."""
	import pymysql

	import frappe
	from vin_storyteller.migrations import MissingCredentials, admin_credentials
	from vin_storyteller.platforms import database

	try:
		user, password = admin_credentials(os.environ)
	except MissingCredentials as error:
		raise click.UsageError(str(error)) from error
	frappe.init(site=cast("str", get_site(context)))
	try:
		done: list[T] = []
		for platform in asked():
			connection = pymysql.connect(
				**database(platform),
				user=user,
				password=password,
				charset="utf8mb4",
				connect_timeout=CONNECT_TIMEOUT_S,
			)
			with closing(connection):
				done.append(work(platform, connection))
		return done
	finally:
		frappe.destroy()


@click.command("vin-storyteller-migrate")
@click.option(
	"--platform", default="", help="The key of one platform; every platform of the site without it."
)
@pass_context
def migrate_production_record(context: _dict[str, object], platform: str) -> None:
	"""Apply pending VIN Storyteller schema migrations, and count the cars anew for the statistics page."""
	from vin_storyteller.migrations import migrate_platform
	from vin_storyteller.summary import forget_summary, make_summary

	def migrated(of: Platform, connection: Connection) -> tuple[str, list[str]]:
		forget_summary(connection)
		ran = migrate_platform(connection, "mariadb", of)
		make_summary(connection, "mariadb", of)
		return of.key, ran

	every = on_records(context, migrated, lambda: [_of_key(platform)] if platform else _every())
	for key, ran in every:
		said = f"applied: {', '.join(ran)}" if ran else "up to date"
		click.echo(f"{key}: {said}" if len(every) > 1 else said)


@click.command("vin-storyteller-example")
@click.option("--cars", default=0, help="How many cars to make; 2,400 without it.")
@click.option("--remove", is_flag=True, help="Take the made-up cars and their pages off again.")
@pass_context
def example_cars(context: _dict[str, object], cars: int, remove: bool) -> None:
	"""Show the VIN Storyteller with made-up cars, on a site that has no real ones."""
	import frappe
	from vin_storyteller.example import record, site

	frappe.init(site=cast("str", get_site(context)))
	try:
		frappe.connect()
		if remove:
			site.take_off()
			said = "The made-up cars are off this site."
		else:
			said = "Made-up cars are at " + ", ".join(
				f"/{route}" for route in site.put_on(cars or record.CARS)
			)
		frappe.db.commit()
		click.echo(said)
	finally:
		frappe.destroy()


commands: list[click.Command] = [migrate_production_record, example_cars]
