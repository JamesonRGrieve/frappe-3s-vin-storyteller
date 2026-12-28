# SPDX-License-Identifier: AGPL-3.0-or-later
"""Production-record maintenance from bench, with admin credentials from the environment only:

- `bench --site <site> vin-storyteller-migrate`: apply pending schema migrations;
- `bench --site <site> vin-storyteller-add-record <VIN> <PROVENANCE>`: add a car the CAPS export is missing, from
  another source (records.add_record), e.g. `vin-storyteller-add-record JB3AN74K1SY008527 "Price label"`;
- `bench --site <site> vin-storyteller-add-listed <TSV> <PROVENANCE> <SOURCE>`: add the Australian-delivered cars of an
  owners' listing, each cited to its listing page (records.add_listed_record).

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
	from vin_storyteller.records import AddedRecord

CONNECT_TIMEOUT_S = 10


def _with_admin_connection[T](context: _dict[str, object], work: Callable[[Connection], T]) -> T:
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

	ran = _with_admin_connection(
		context, lambda connection: migrate_platform(connection, "mariadb", current())
	)
	click.echo(f"applied: {', '.join(ran)}" if ran else "up to date")


@click.command("vin-storyteller-add-record")
@click.argument("vin")
@click.argument("provenance")
@pass_context
def add_production_record(context: _dict[str, object], vin: str, provenance: str) -> None:
	"""Add a car the CAPS export is missing, proven by another source named in PROVENANCE."""
	from vin_storyteller.records import RecordRefused, add_record
	from vin_storyteller.story import InvalidVin

	try:
		added = _with_admin_connection(context, lambda connection: add_record(connection, vin, provenance))
	except (RecordRefused, InvalidVin) as error:
		raise click.ClickException(f"refused: {error}") from error
	click.echo(
		f"added {added.vin} ({added.model_year}, line {added.model}/{added.model_code} from "
		f"{added.pattern_year} CAPS cars), provenance {added.provenance!r}"
	)


@click.command("vin-storyteller-add-listed")
@click.argument("listing", type=click.Path(exists=True, dir_okay=False))
@click.argument("provenance")
@click.argument("source")
@pass_context
def add_listed_records(context: _dict[str, object], listing: str, provenance: str, source: str) -> None:
	"""Add the Australian-delivered cars of an owners' listing: a TSV of vin, colour, location, url (the listing page),
	each car cited to that page. Cars already on record are skipped and reported."""
	import csv

	from vin_storyteller.records import Listed, RecordRefused, add_listed_record

	with open(listing, newline="") as handle:
		rows = [
			Listed(r["vin"], r["colour"], r["location"], r["url"])
			for r in csv.DictReader(handle, delimiter="\t")
		]

	def work(connection: Connection) -> tuple[list[AddedRecord], list[str]]:
		added: list[AddedRecord] = []
		refused: list[str] = []
		for row in rows:
			try:
				added.append(add_listed_record(connection, row, provenance, source))
			except RecordRefused as error:
				refused.append(str(error))
		return added, refused

	added, refused = _with_admin_connection(context, work)
	click.echo(f"added {len(added)}, refused {len(refused)}")
	for reason in refused:
		click.echo(f"  refused: {reason}")


commands: list[click.Command] = [migrate_production_record, add_production_record, add_listed_records]
