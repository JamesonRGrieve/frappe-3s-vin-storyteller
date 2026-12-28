# SPDX-License-Identifier: AGPL-3.0-or-later
"""One command puts the made-up cars and their pages on an empty site, and takes them off again."""

from contextlib import closing
from unittest.mock import patch

from click.testing import CliRunner, Result

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import set_request
from frappe.website.serve import get_response_content
from vin_storyteller import commands, platforms
from vin_storyteller.api import tell
from vin_storyteller.example import site
from vin_storyteller.example.platform import EXAMPLE, FACTORY
from vin_storyteller.tests.base import TEST_CARS, admin_connection

FIRST = "0NVN2TA141Z000001"


class TestExampleSite(IntegrationTestCase):
	def setUp(self) -> None:
		super().setUp()
		self.addCleanup(site.take_off)
		set_request(method="GET", path="/storyteller")
		visitor = patch.object(frappe.local, "request_ip", "203.0.113.9", create=True)
		visitor.start()
		self.addCleanup(visitor.stop)

	def run_command(self, *args: str) -> Result:
		context: dict[str, object] = frappe._dict(sites=[frappe.local.site], profile=False, force=False)
		with patch.object(frappe, "init"), patch.object(frappe, "connect"), patch.object(frappe, "destroy"):
			return CliRunner().invoke(commands.example_cars, list(args), obj=context)

	def tables(self) -> list[str]:
		with closing(admin_connection()) as connection, connection.cursor() as cursor:
			cursor.execute("SHOW TABLES LIKE 'Production'")
			return [str(row[0]) for row in cursor.fetchall()]

	def test_one_command_shows_the_cars_and_another_takes_them_off(self) -> None:
		ran = self.run_command("--cars", "40")
		self.assertEqual(ran.exit_code, 0, ran.output)
		self.assertIn("/storyteller/stats", ran.output)
		self.assertIs(platforms.current(), EXAMPLE)
		self.assertEqual(tell(FIRST, "Visitor")["status"], "found")
		for page in ("storyteller", "storyteller/stats", "storyteller/lost", "storyteller/paint"):
			with self.subTest(page=page):
				self.assertIn("/assets/vin_storyteller/example/platform.js", get_response_content(page))
		again = self.run_command()
		self.assertEqual(again.exit_code, 0, again.output)
		off = self.run_command("--remove")
		self.assertEqual((off.exit_code, off.output.strip()), (0, "The made-up cars are off this site."))
		self.assertEqual(self.tables(), [])
		self.assertFalse(frappe.db.exists("Web Page", {"route": "storyteller"}))
		with self.assertRaisesRegex(frappe.ValidationError, "this site has none"):
			platforms.current()
		self.assertEqual(self.run_command("--remove").exit_code, 0)

	def test_a_record_of_real_cars_is_never_removed(self) -> None:
		site.put_on(10)
		for change, back in (
			(
				"UPDATE Production SET Provenance = 'A factory' WHERE ID = 1",
				f"UPDATE Production SET Provenance = '{FACTORY}'",
			),
			(
				"INSERT INTO SchemaMigration (Version) VALUES ('0001_real_cars')",
				"DELETE FROM SchemaMigration WHERE Version = '0001_real_cars'",
			),
		):
			with self.subTest(change=change):
				self.on_record(change)
				try:
					with self.assertRaisesRegex(frappe.ValidationError, "a record of real cars"):
						site.take_off()
					self.assertEqual(self.tables(), ["Production"])
					self.assertTrue(frappe.db.exists("Web Page", {"route": "storyteller"}))
				finally:
					self.on_record(back)

	def test_a_run_that_broke_before_it_made_a_table_is_taken_off(self) -> None:
		with (
			patch.object(site, "migrate_platform", side_effect=RuntimeError("no room")),
			self.assertRaisesRegex(RuntimeError, "no room"),
		):
			site.put_on(10)
		self.assertTrue(frappe.conf.get(platforms.EXAMPLE_CONFIG))
		site.take_off()
		self.assertIsNone(frappe.conf.get(platforms.EXAMPLE_CONFIG))

	def on_record(self, statement: str) -> None:
		with closing(admin_connection()) as connection, connection.cursor() as cursor:
			cursor.execute(statement)
			connection.commit()

	def test_a_site_with_cars_or_pages_of_its_own_is_left_alone(self) -> None:
		with (
			patch.object(platforms, "named", return_value=[TEST_CARS]),
			self.assertRaisesRegex(frappe.ValidationError, "real cars"),
		):
			site.put_on()
		page = frappe.get_doc({"doctype": "Web Page", "title": "Ours", "route": "storyteller/lost"}).insert()
		with self.assertRaisesRegex(frappe.ValidationError, "pages of its own at storyteller/lost"):
			site.put_on()
		page.delete()
		with closing(admin_connection()) as connection, connection.cursor() as cursor:
			cursor.execute("CREATE TABLE Production (ID INTEGER)")
			try:
				with self.assertRaisesRegex(frappe.ValidationError, "tables named Production"):
					site.put_on()
				self.assertEqual(self.tables(), ["Production"])
			finally:
				cursor.execute("DROP TABLE Production")
