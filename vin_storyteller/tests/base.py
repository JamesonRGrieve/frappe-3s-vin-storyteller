# SPDX-License-Identifier: AGPL-3.0-or-later
"""Site tests against a real MariaDB production record.

The production record is its own MariaDB database in production (site config `vin_storyteller_db_*`). On the
throwaway bench the test site's own database stands in for it: each class loads the CAPS-shaped run of
production_record.py into it (migrated, unless the class migrates it itself), points the site config at it, and
drops exactly the tables it made when the class ends. Frappe's tables all start with `tab` or `__`, so none of
the record's names can collide with them.
"""

from collections.abc import Callable
from contextlib import closing
from typing import TypedDict, cast
from unittest.mock import patch

import pymysql
from pymysql.connections import Connection
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

import frappe
from frappe.tests import IntegrationTestCase
from vin_storyteller import platforms
from vin_storyteller.migrations import migrate_platform
from vin_storyteller.tests.cars_3s.platform import THREE_S
from vin_storyteller.tests.production_record import add_history, load_caps


class SiteDatabase(TypedDict):
	host: str
	port: int
	user: str
	password: str
	database: str


def site_database() -> SiteDatabase:
	"""The test site's own MariaDB database, as pymysql.connect's keywords."""
	conf = frappe.conf
	return {
		"host": cast("str", conf.db_host or "127.0.0.1"),
		"port": int(conf.db_port or 3306),
		"user": cast("str", conf.db_user or conf.db_name),
		"password": cast("str", conf.db_password),
		"database": cast("str", conf.db_name),
	}


def record_config(port: int | None = None) -> dict[str, str | int]:
	"""The site config keys the app reads, pointed at the site's database (or at `port` on the same host)."""
	db = site_database()
	return {
		"vin_storyteller_db_host": db["host"],
		"vin_storyteller_db_port": port or db["port"],
		"vin_storyteller_db_user": db["user"],
		"vin_storyteller_db_password": db["password"],
		"vin_storyteller_db_name": db["database"],
	}


def admin_connection() -> Connection:
	return pymysql.connect(charset="utf8mb4", **site_database())


TEST_CARS = "vin_storyteller.tests.cars_3s.platform.THREE_S"  # no app of a platform is installed here
KEYED_CARS = "vin_storyteller.tests.other_cars.KEYED"  # the test cars as a site with several names them
OTHER_CARS = "vin_storyteller.tests.other_cars.OTHER"  # a second platform, for a site with two
CLIENT = "203.0.113.7"  # the visitor: Frappe's request_ip, as the web server in front of Frappe sets it
FORGED = "198.51.100.1"  # a CF-Connecting-IP the visitor wrote themselves, which must never count
_UNSET = object()


def _restore(name: str, saved: object) -> None:
	"""Put frappe.local's attribute back as the test found it."""
	if saved is _UNSET:
		try:
			delattr(frappe.local, name)
		except AttributeError:
			pass
	else:
		setattr(frappe.local, name, saved)


def _tables(connection: Connection) -> set[str]:
	with connection.cursor() as cursor:
		cursor.execute("SHOW TABLES")
		return {row[0] for row in cursor.fetchall()}


class ProductionRecordTestCase(IntegrationTestCase):
	"""Loads the production run into the site's database for the class; `migrated = False` leaves it as the CAPS
	dump was loaded, for a test that runs the migrations itself."""

	migrated: bool = True

	@classmethod
	def setUpClass(cls) -> None:
		super().setUpClass()
		with closing(admin_connection()) as connection:
			cls._frappe_tables = _tables(connection)
		cls.load_record()

	@classmethod
	def load_record(cls) -> None:
		with closing(admin_connection()) as connection:
			load_caps(connection, "mariadb")
			if cls.migrated:
				migrate_platform(connection, "mariadb", THREE_S)
				add_history(connection, "mariadb")

	@classmethod
	def tearDownClass(cls) -> None:
		cls.drop_record()
		super().tearDownClass()

	@classmethod
	def drop_record(cls) -> None:
		with closing(admin_connection()) as connection:
			with connection.cursor() as cursor:
				cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
				for table in sorted(_tables(connection) - cls._frappe_tables):
					cursor.execute(f"DROP TABLE `{table}`")
			connection.commit()

	def setUp(self) -> None:
		super().setUp()
		config = patch.dict(frappe.conf, record_config())
		config.start()
		self.addCleanup(config.stop)
		cars = patch.object(platforms, "named", return_value=[TEST_CARS])
		cars.start()
		self.stop_naming: Callable[[], object] = cars.stop
		self.addCleanup(cars.stop)
		self.clear_cache()
		self.bind_request()

	def two_platforms(self) -> None:
		"""A site that tells of two platforms, whose records are the same one here."""
		self.stop_naming()
		cars = patch.object(platforms, "named", return_value=[KEYED_CARS, OTHER_CARS])
		cars.start()
		self.addCleanup(cars.stop)
		name = site_database()["database"]
		own = {"vin_storyteller_platforms": {key: {"db_name": name} for key in ("3s", "other")}}
		config = patch.dict(frappe.conf, own)
		config.start()
		self.addCleanup(config.stop)

	def bind_request(self, host: str = "localhost") -> None:
		"""A GET request from CLIENT to `host`, carrying a forged CF-Connecting-IP that must not count (the limits count per
		client); the test runner has no request of its own."""
		environ = EnvironBuilder(
			path="/api/method/vin_storyteller.api",
			base_url=f"http://{host}",
			headers=[("CF-Connecting-IP", FORGED)],
		)
		for name, value in (("request", Request(environ.get_environ())), ("request_ip", CLIENT)):
			self.addCleanup(_restore, name, getattr(frappe.local, name, _UNSET))
			setattr(frappe.local, name, value)

	@staticmethod
	def clear_cache() -> None:
		"""The app's rate-limit counters and cached answers, so each test starts with none."""
		frappe.cache.delete_keys("vin_storyteller:")

	def query(self, sql: str, params: tuple[object, ...] = ()) -> list[tuple[object, ...]]:
		"""Rows read from the record by a session of its own (the app's sessions are closed by then)."""
		with closing(admin_connection()) as connection, connection.cursor() as cursor:
			cursor.execute(sql, params)
			rows = list(cursor.fetchall())
			connection.commit()
			return rows
