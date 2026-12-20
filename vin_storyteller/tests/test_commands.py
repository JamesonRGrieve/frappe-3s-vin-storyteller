# SPDX-License-Identifier: AGPL-3.0-or-later
"""The bench commands on a real site, against a real MariaDB production record loaded as the CAPS dump was
(base.py, unmigrated): the migrations applied and then up to date, a missing car added and refused, an owners'
listing added, and no command without the admin credentials in the environment."""

import importlib
import os
import tempfile
from contextlib import contextmanager
from unittest.mock import patch

from click import Command
from click.testing import CliRunner, Result

import frappe
from vin_storyteller import commands
from vin_storyteller.migrations import ADMIN_PASSWORD_ENV, ADMIN_USER_ENV, available
from vin_storyteller.story import check_digit
from vin_storyteller.tests.base import ProductionRecordTestCase, site_database

GAP_SERIAL = "JA3AM84J3NY000008"
GAP_VIN = (
	GAP_SERIAL[:8] + check_digit(GAP_SERIAL) + GAP_SERIAL[9:]
)  # 1992, between the run's serials 000007 and 000009
LISTED_VIN = "JMFJF5S24NJ000001"


class TestCommands(ProductionRecordTestCase):
	migrated = False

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
			[c.name for c in reloaded.commands],
			["vin-storyteller-migrate", "vin-storyteller-add-record", "vin-storyteller-add-listed"],
		)

	def test_no_command_without_the_admin_credentials(self) -> None:
		with patch.dict(os.environ, {ADMIN_USER_ENV: "", ADMIN_PASSWORD_ENV: ""}):
			ran = self.invoke(commands.migrate_production_record)
		self.assertEqual(ran.exit_code, 2)
		self.assertIn(f"Set {ADMIN_USER_ENV} and {ADMIN_PASSWORD_ENV} in the environment.", ran.output)

	def test_migrate_then_add_the_cars_the_export_is_missing(self) -> None:
		# One test, in order: the record is migrated once for the class, as production is.
		with self.admin_environment():
			ran = self.invoke(commands.migrate_production_record)
			self.assertEqual(ran.exit_code, 0, ran.output)
			self.assertEqual(ran.output.strip(), "applied: " + ", ".join(path.stem for path in available()))
			self.assertEqual(self.invoke(commands.migrate_production_record).output.strip(), "up to date")

			ran = self.invoke(commands.add_production_record, GAP_VIN, "Price label")
			self.assertEqual(ran.exit_code, 0, ran.output)
			self.assertEqual(
				ran.output.strip(),
				f"added {GAP_VIN} (92, line M1/Z16A from 92 CAPS cars), provenance 'Price label'",
			)
			ran = self.invoke(commands.add_production_record, GAP_VIN, "Price label")
			self.assertEqual(ran.exit_code, 1)
			self.assertIn(f"refused: {GAP_VIN} is already on record", ran.output)
			ran = self.invoke(commands.add_production_record, "not a vin", "Price label")
			self.assertEqual(ran.exit_code, 1)
			self.assertIn("refused: NOTAVIN", ran.output)

			with tempfile.NamedTemporaryFile("w", suffix=".tsv", delete_on_close=False) as listing:
				listing.write(
					"vin\tcolour\tlocation\turl\n"
					f"{LISTED_VIN}\tRed\tWA\thttps://example.com/listing\n"
					f"{GAP_VIN}\tWhite\tQLD\thttps://example.com/listing\n"
				)
				listing.close()
				ran = self.invoke(commands.add_listed_records, listing.name, "3SI listing", "3SI")
		self.assertEqual(ran.exit_code, 0, ran.output)
		self.assertEqual(
			ran.output.splitlines(),
			["added 1, refused 1", f"  refused: {GAP_VIN}: not an Australian (JMF) VIN"],
		)
		self.assertEqual(
			self.query(
				"SELECT VIN, Provenance FROM Production WHERE VIN IN (%s, %s) ORDER BY VIN",
				(GAP_VIN, LISTED_VIN),
			),
			[(GAP_VIN, "Price label"), (LISTED_VIN, "3SI listing")],
		)
