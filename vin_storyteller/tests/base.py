# SPDX-License-Identifier: AGPL-3.0-or-later
"""Site tests against a real MariaDB production record.

The production record is its own MariaDB database in production (site config `vin_storyteller_db_*`). On the
throwaway bench the test site's own database stands in for it: each class loads the CAPS-shaped run of
production_record.py into it (migrated, unless the class migrates it itself), points the site config at it, and
drops exactly the tables it made when the class ends. Frappe's tables all start with `tab` or `__`, so none of
the record's names can collide with them.
"""

from contextlib import closing
from unittest.mock import patch

import frappe
import pymysql
from frappe.tests import IntegrationTestCase

from vin_storyteller.migrations import migrate
from vin_storyteller.tests.production_record import add_history, load_caps


def site_database() -> dict:
	"""The test site's own MariaDB database, as pymysql.connect's keywords."""
	conf = frappe.conf
	return {
		"host": conf.db_host or "127.0.0.1",
		"port": int(conf.db_port or 3306),
		"user": conf.db_user or conf.db_name,
		"password": conf.db_password,
		"database": conf.db_name,
	}


def record_config(port: int | None = None) -> dict:
	"""The site config keys the app reads, pointed at the site's database (or at `port` on the same host)."""
	db = site_database()
	return {
		"vin_storyteller_db_host": db["host"],
		"vin_storyteller_db_port": port or db["port"],
		"vin_storyteller_db_user": db["user"],
		"vin_storyteller_db_password": db["password"],
		"vin_storyteller_db_name": db["database"],
	}


def admin_connection():
	return pymysql.connect(charset="utf8mb4", **site_database())


def _tables(connection) -> set[str]:
	with connection.cursor() as cursor:
		cursor.execute("SHOW TABLES")
		return {row[0] for row in cursor.fetchall()}


class ProductionRecordTestCase(IntegrationTestCase):
	"""Loads the production run into the site's database for the class; `migrated = False` leaves it as the CAPS
	dump was loaded, for a test that runs the migrations itself."""

	migrated = True

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		with closing(admin_connection()) as connection:
			cls._frappe_tables = _tables(connection)
			load_caps(connection, "mariadb")
			if cls.migrated:
				migrate(connection, "mariadb")
				add_history(connection, "mariadb")

	@classmethod
	def tearDownClass(cls):
		with closing(admin_connection()) as connection:
			with connection.cursor() as cursor:
				cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
				for table in sorted(_tables(connection) - cls._frappe_tables):
					cursor.execute(f"DROP TABLE `{table}`")
			connection.commit()
		super().tearDownClass()

	def setUp(self):
		super().setUp()
		config = patch.dict(frappe.conf, record_config())
		config.start()
		self.addCleanup(config.stop)
		self.clear_cache()

	@staticmethod
	def clear_cache():
		"""The app's rate-limit counters and cached answers, so each test starts with none."""
		frappe.cache.delete_keys("vin_storyteller:")

	def query(self, sql: str, params: tuple = ()) -> list[tuple]:
		"""Rows read from the record by a session of its own (the app's sessions are closed by then)."""
		with closing(admin_connection()) as connection, connection.cursor() as cursor:
			cursor.execute(sql, params)
			rows = list(cursor.fetchall())
			connection.commit()
			return rows
