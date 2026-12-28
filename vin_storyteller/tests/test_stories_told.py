# SPDX-License-Identifier: AGPL-3.0-or-later
"""The report Stories Told on a real site: who may open it, that it shows nothing without something to search for, and the
same through Frappe's own report and export functions, which anybody signed in can call."""

from collections.abc import Callable
from datetime import datetime
from typing import cast
from unittest.mock import patch

import pymysql

import frappe
from vin_storyteller import api
from vin_storyteller.reports import EDITOR_ROLE
from vin_storyteller.repository import ProductionRecords
from vin_storyteller.tests.cars_3s.platform import THREE_S
from vin_storyteller.tests.test_screens import EDITOR, KEEPER, ScreenTestCase
from vin_storyteller.vin_storyteller.report.stories_told import stories_told

VIN = "JA3AM84J3NY000004"
VISITOR = "<b>Trevor</b> Macken"
OFFICER = "privacy-officer@example.com"
REPORT = "Stories Told"
# Read by path: the type stubs have none of these.
run: Callable[..., dict[str, object]] = cast(
	"Callable[..., dict[str, object]]", frappe.get_attr("frappe.desk.query_report.run")
)
export_query: Callable[[], None] = cast(
	"Callable[[], None]", frappe.get_attr("frappe.desk.query_report.export_query")
)


def exported(search: str) -> str:
	"""The file Frappe's export gives for a search."""
	kept = frappe.local.form_dict
	asked = {"report_name": REPORT, "file_format_type": "CSV", "filters": frappe.as_json({"search": search})}
	frappe.local.form_dict = frappe._dict(asked)
	try:
		export_query()
		return str(frappe.response.get("filecontent"))
	finally:
		frappe.local.form_dict = kept


class TestStoriesTold(ScreenTestCase):
	def setUp(self) -> None:
		super().setUp()
		self.query("DELETE FROM StoriesTold")
		self.query(
			"INSERT INTO StoriesTold (VIN, Name, DateHour, Time) VALUES (%s, %s, %s, %s)",
			(VIN, VISITOR, datetime(2026, 10, 26, 15), datetime(2026, 10, 26, 15, 42)),
		)
		if not frappe.db.exists("Role", stories_told.OFFICER):
			role = {"doctype": "Role", "role_name": stories_told.OFFICER}
			frappe.get_doc(role).insert(ignore_permissions=True)
		self.officer: str = self.user(OFFICER, stories_told.OFFICER)
		self.keeper: str = self.user(KEEPER, stories_told.KEEPER)

	def with_privacy_compliance(self) -> None:
		apps = [*frappe.get_installed_apps(), stories_told.PRIVACY_APP]
		installed = patch.object(frappe, "get_installed_apps", return_value=apps)
		installed.start()
		self.addCleanup(installed.stop)

	def found(self, search: str) -> list[object]:
		rows = cast("list[object]", run(REPORT, filters={"search": search})["result"])
		return [cast("dict[str, object]", row)["visitor"] for row in rows]

	def test_a_system_manager_finds_a_visitor_by_name_or_vin(self) -> None:
		frappe.set_user(self.keeper)
		self.assertEqual(self.found("macken"), [VISITOR])
		self.assertEqual(self.found(VIN.lower()), [VISITOR])
		self.assertIn("Macken", exported("macken"))

	def test_nothing_is_shown_without_enough_to_search_for(self) -> None:
		frappe.set_user(self.keeper)
		for search in ("", "ma", "%%%", VIN[:2]):
			with self.subTest(search=search):
				self.assertEqual(self.found(search), [])
				self.assertNotIn("Macken", exported(search))

	def test_a_privacy_officer_reads_it_only_beside_privacy_compliance(self) -> None:
		frappe.set_user(self.officer)
		with self.assertRaises(frappe.PermissionError):
			run(REPORT, filters={"search": "macken"})
		self.with_privacy_compliance()
		self.assertEqual(self.found("macken"), [VISITOR])
		with self.assertRaises(frappe.PermissionError):
			exported("macken")

	def test_an_editor_never_reads_it(self) -> None:
		self.with_privacy_compliance()
		frappe.set_user(self.user(EDITOR, EDITOR_ROLE))
		for ask in (lambda: run(REPORT, filters={"search": "macken"}), lambda: exported("macken")):
			with self.assertRaises(frappe.PermissionError):
				ask()
		with self.assertRaises(frappe.PermissionError):
			stories_told.execute({"search": "macken"})

	def test_a_full_list_and_an_unreadable_record_say_so(self) -> None:
		with patch.object(stories_told, "TOLD_MAX", 1):
			self.assertIn("newest 1", str(stories_told.execute({"search": "macken"})[2]))
		self.assertIsNone(stories_told.execute({"search": "macken"})[2])
		failure = pymysql.err.OperationalError(2013, "Lost connection")
		with (
			patch.object(ProductionRecords, "stories_told", side_effect=failure),
			patch.object(frappe, "log_error") as log_error,
		):
			self.assertIsNone(api.stories_told(THREE_S, "macken"))
			self.assertIn("can't be read", str(stories_told.execute({"search": "macken"})[2]))
		self.assertEqual(log_error.call_count, 2)

	def test_a_site_with_two_platforms_says_whose_story_it_was(self) -> None:
		alone, rows, _none = stories_told.execute({"search": "macken"})
		self.two_platforms()
		fields, both, _none = stories_told.execute({"search": "macken"})
		self.assertEqual([field["fieldname"] for field in fields], [*(f["fieldname"] for f in alone), "of"])
		self.assertEqual(len(both), 2 * len(rows))
		self.assertEqual({row["of"] for row in both}, {"3S Hub", "Other Cars"})
