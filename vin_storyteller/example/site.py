# SPDX-License-Identifier: AGPL-3.0-or-later
"""Puts the made-up cars and their pages on a site, and takes them off again. For a site that shows what the storyteller
does: it refuses a site whose apps bring real cars.

The record's tables go into the site's own database. Frappe's own all begin with `tab` or `__`, so none share a name."""

from __future__ import annotations

import re
from contextlib import closing
from typing import TYPE_CHECKING, cast

import pymysql

import frappe
from vin_storyteller import platforms
from vin_storyteller.example import record
from vin_storyteller.example.platform import EXAMPLE, FACTORY
from vin_storyteller.messages import _
from vin_storyteller.migrations import SCHEMA_DIR, SHARED, available, migrate_platform
from vin_storyteller.summary import make_summary

if TYPE_CHECKING:
	from collections.abc import Callable

	from pymysql.connections import Connection

TEMPLATES = "vin_storyteller/templates/example/"
KINDS = {"paint": "<code>", "interior": "<code>", "option": "<model>/<code>"}
# Route: (title, template). The code pages have an index and a page for each code.
PAGES = {
	"storyteller": ("VIN Storyteller", "storyteller.html"),
	"storyteller/stats": ("Production Statistics", "stats.html"),
	"storyteller/lost": ("Lost VINs", "lostvins.html"),
	**{f"storyteller/{kind}": (f"{kind.title()} Codes", "codes.html") for kind in KINDS},
	**{f"storyteller/{kind}/{code}": (f"{kind.title()} Code", "codes.html") for kind, code in KINDS.items()},
}
TABLE = re.compile(r"^CREATE TABLE (?:IF NOT EXISTS )?(\w+)", re.MULTILINE)


def tables() -> list[str]:
	"""The record's tables, as the shared schema names them, and the one that says which files ran."""
	return [
		*(name for path in available(SCHEMA_DIR) for name in TABLE.findall(path.read_text())),
		"SchemaMigration",
	]


def _connection() -> Connection:
	return pymysql.connect(charset="utf8mb4", **platforms.database(EXAMPLE), **platforms.login(EXAMPLE))


def _tables_there() -> list[str]:
	"""Which of the record's tables the site's database has already: somebody's real record, unless the setting is on."""
	with closing(_connection()) as connection, connection.cursor() as cursor:
		cursor.execute("SHOW TABLES")
		found = {str(row[0]).lower() for row in cursor.fetchall()}
	return [table for table in tables() if table.lower() in found]


def _refuse_real_cars() -> None:
	"""The setting can come from a copied config or a restored backup: only made-up cars are ever dropped."""
	there = _tables_there()
	with closing(_connection()) as connection, connection.cursor() as cursor:
		for table, column, ours in (
			("Production", "Provenance", FACTORY),
			("SchemaMigration", "Version", f"{SHARED}%"),
		):
			if table not in there:
				continue
			cursor.execute(f"SELECT 1 FROM {table} WHERE {column} NOT LIKE %s LIMIT 1", (ours,))
			if cursor.fetchall():
				frappe.throw(
					_(
						"This site's database has a record of real cars, so nothing was removed. Take {0} out of the site's config."
					).format(platforms.EXAMPLE_CONFIG)
				)


def _keep_setting(value: int | str) -> None:
	"""In the site's config file, and for this process."""
	from frappe.installer import update_site_config

	cast("Callable[[str, int | str], None]", update_site_config)(platforms.EXAMPLE_CONFIG, value)
	if value == "None":
		frappe.conf.pop(platforms.EXAMPLE_CONFIG, None)
	else:
		frappe.conf[platforms.EXAMPLE_CONFIG] = value


def _our_pages() -> list[str]:
	return frappe.get_all("Web Page", {"main_section_html": ["like", f"%{TEMPLATES}%"]}, pluck="name")


def put_on(cars: int = record.CARS) -> list[str]:
	"""Make the cars and their pages; the pages' addresses. A second time makes them anew."""
	if platforms.named():
		frappe.throw(_("This site has an app with real cars, so the made-up ones stay off it."))
	take_off()
	if taken := [route for route in PAGES if frappe.db.exists("Web Page", {"route": route})]:
		frappe.throw(_("This site has pages of its own at {0}.").format(", ".join(taken)))
	if there := _tables_there():
		frappe.throw(_("This site's database already has tables named {0}.").format(", ".join(there)))
	_keep_setting(1)  # first, so that what a broken run leaves can be taken off
	with closing(_connection()) as connection:
		migrate_platform(connection, "mariadb", EXAMPLE)
		record.load(connection, "mariadb", cars)
		make_summary(connection, "mariadb", EXAMPLE)
	for route, (title, template) in PAGES.items():
		page = {
			"doctype": "Web Page",
			"title": title,
			"route": route,
			"published": 1,
			"content_type": "HTML",
			"dynamic_template": 1,
			"dynamic_route": int("<" in route),
			"main_section_html": f'{{% include "{TEMPLATES}{template}" %}}',
		}
		frappe.get_doc(page).insert(ignore_permissions=True)
	frappe.cache.delete_keys("vin_storyteller:")
	return [route for route in PAGES if "<" not in route]


def take_off() -> None:
	"""Remove the made-up cars and their pages, and nothing else: only a site that has the setting has any."""
	if not frappe.conf.get(platforms.EXAMPLE_CONFIG):
		return
	_refuse_real_cars()
	for name in _our_pages():
		frappe.delete_doc("Web Page", name, ignore_permissions=True)
	frappe.db.commit()  # no page may be left without its tables
	with closing(_connection()) as connection, connection.cursor() as cursor:
		for table in tables():
			cursor.execute(f"DROP TABLE IF EXISTS `{table}`")
	_keep_setting("None")
	frappe.cache.delete_keys("vin_storyteller:")
