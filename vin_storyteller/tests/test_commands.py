# SPDX-License-Identifier: AGPL-3.0-or-later
"""The bench commands on a real site, against a real MariaDB production record loaded as the CAPS dump was
(base.py, unmigrated): the migrations applied and then up to date, and no command without the admin credentials in
the environment."""

import importlib
import os
from contextlib import contextmanager
from unittest.mock import patch

from click import Command
from click.testing import CliRunner, Result

import frappe
from vin_storyteller import commands, migrations
from vin_storyteller.dbapi import Connection
from vin_storyteller.migrations import ADMIN_PASSWORD_ENV, ADMIN_USER_ENV, SCHEMA_DIR, SHARED
from vin_storyteller.tests.base import ProductionRecordTestCase, site_database
from vin_storyteller.tests.cars_3s.updates import available
from vin_storyteller.tests.production_record import CARS

# The first one holds the tables, which this platform's own files make.
SHARED_FILES = [f"{SHARED}{path.stem}" for path in migrations.available(SCHEMA_DIR)[1:]]


class TestCommands(ProductionRecordTestCase):
	migrated = False

	def setUp(self) -> None:
		super().setUp()
		self.drop_record()  # another test may have migrated it
		self.load_record()

	@contextmanager
	def admin_environment(self):
		"""The admin credentials as bench reads them, and the command in this test's site (its init and teardown
		are the test's own)."""
		db = site_database()
		environment = {ADMIN_USER_ENV: db["user"], ADMIN_PASSWORD_ENV: db["password"]}
		with (
			patch.dict(os.environ, environment),
			patch.object(frappe, "init"),
			patch.object(frappe, "destroy"),
		):
			yield

	def invoke(self, command: Command, *args: str) -> Result:
		# The context object bench passes: frappe's pass_context reads its profile flag as an attribute.
		context: dict[str, object] = frappe._dict(sites=[frappe.local.site], profile=False, force=False)
		return CliRunner().invoke(command, list(args), obj=context)

	def test_the_command_module(self) -> None:
		# bench imports the app's commands at start-up, before coverage starts: read them again here.
		reloaded = importlib.reload(commands)
		self.assertEqual(
			[c.name for c in reloaded.commands], ["vin-storyteller-migrate", "vin-storyteller-example"]
		)

	def test_no_command_without_the_admin_credentials(self) -> None:
		with patch.dict(os.environ, {ADMIN_USER_ENV: "", ADMIN_PASSWORD_ENV: ""}):
			ran = self.invoke(commands.migrate_production_record)
		self.assertEqual(ran.exit_code, 2)
		self.assertIn(f"Set {ADMIN_USER_ENV} and {ADMIN_PASSWORD_ENV} in the environment.", ran.output)

	def test_the_record_is_migrated_once(self) -> None:
		with self.admin_environment():
			ran = self.invoke(commands.migrate_production_record)
			self.assertEqual(ran.exit_code, 0, ran.output)
			files = [*(path.stem for path in available()), *SHARED_FILES]
			self.assertEqual(ran.output.strip(), "applied: " + ", ".join(files))
			self.assertEqual(self.query("SELECT Cars FROM SummaryStamp"), [(len(CARS),)])
			self.assertEqual(self.invoke(commands.migrate_production_record).output.strip(), "up to date")

	def test_a_platforms_app_works_on_its_own_record(self) -> None:
		self.two_platforms()

		def count(connection: Connection) -> int:
			cursor = connection.cursor()
			cursor.execute("SELECT COUNT(*) FROM Production")
			return int(cursor.fetchall()[0][0])

		context: dict[str, object] = frappe._dict(sites=[frappe.local.site], profile=False)
		with self.admin_environment():
			self.assertEqual(commands.with_admin_connection(context, count, "other"), len(CARS))

	def test_every_platforms_record_is_migrated_or_the_one_asked_for(self) -> None:
		self.two_platforms()
		with self.admin_environment():
			first = self.invoke(commands.migrate_production_record, "--platform", "other")
			self.assertEqual((first.exit_code, first.output[:9]), (0, "applied: "), first.output)
			every = self.invoke(commands.migrate_production_record)
			self.assertEqual(every.output.splitlines(), ["3s: up to date", "other: up to date"])
			self.assertNotEqual(
				self.invoke(commands.migrate_production_record, "--platform", "x").exit_code, 0
			)
