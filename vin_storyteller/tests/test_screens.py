# SPDX-License-Identifier: AGPL-3.0-or-later
"""The editors' screens (Frappe Screen Standard) on a real site: the home page holds the counts and links it lays out,
an editor can open every page it links, the menu and the tile reach them and nobody else, and a report says what to do
next and moves on by its buttons."""

import json
from collections.abc import Callable
from typing import cast

import frappe
from vin_storyteller import home
from vin_storyteller.reports import DOCTYPE, EDITOR_ROLE
from vin_storyteller.tests.base import ProductionRecordTestCase
from vin_storyteller.vin_storyteller.doctype.lost_vin_report.lost_vin_report import LostVINReport

type Row = dict[str, object]

MODULE = "VIN Storyteller"
HOME = "VIN Tags Sent In"
CARDS = ["New VIN Tags to Read", "Cars to Put on the Record", "Cars Added From VIN Tags"]
VIN = "JB3AN74K9SY008484"
EDITOR = "tag-editor@example.com"
OTHER = "not-an-editor@example.com"
KEEPER = "site-keeper@example.com"


def desk(path: str) -> Callable[..., object]:
	"""One of the functions the desk calls to draw a page, which frappe's stubs leave out."""
	return cast("Callable[..., object]", frappe.get_attr(path))


def rows(doctype: str, name: str, table: str) -> list[Row]:
	return cast("list[Row]", frappe.get_doc(doctype, name).as_dict()[table])


def laid_out(block: str) -> list[Row]:
	content = cast("list[Row]", json.loads(str(frappe.db.get_value("Workspace", HOME, "content"))))
	return [cast("Row", row["data"]) for row in content if row["type"] == block]


def counts() -> list[int]:
	"""What the home page's cards show, in their order."""
	get_result = desk("frappe.desk.doctype.number_card.number_card.get_result")
	shown: list[int] = []
	for card in CARDS:
		doc = frappe.get_doc("Number Card", card)
		filters = cast("list[list[object]]", json.loads(str(doc.get("filters_json"))))
		shown.append(int(cast("float", get_result(doc.as_dict(), filters))))
	return shown


# On the app's typed IntegrationTestCase: frappe.tests has no stubs.
class ScreenTestCase(ProductionRecordTestCase):
	def setUp(self) -> None:
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")

	def user(self, email: str, role: str) -> str:
		if not frappe.db.exists("User", email):
			values: Row = {"doctype": "User", "email": email, "first_name": "Test", "send_welcome_email": 0}
			frappe.get_doc({**values, "roles": [{"role": role}]}).insert(ignore_permissions=True)
		return email

	def report(self) -> LostVINReport:
		values = {"doctype": DOCTYPE, "vin": VIN, "email": "owner@example.com"}
		name = frappe.get_doc(values).insert(ignore_permissions=True).name
		return cast("LostVINReport", frappe.get_doc(DOCTYPE, str(name)))


class TestHomePage(ScreenTestCase):
	def test_the_home_page_holds_what_it_lays_out(self) -> None:
		self.assertEqual(frappe.db.get_value("Workspace", HOME, "module"), MODULE)
		self.assertEqual([row["number_card_name"] for row in rows("Workspace", HOME, "number_cards")], CARDS)
		self.assertEqual([row["number_card_name"] for row in laid_out("number_card")], CARDS)
		labels = [row["label"] for row in rows("Workspace", HOME, "shortcuts")]
		self.assertEqual([row["shortcut_name"] for row in laid_out("shortcut")], labels)

	def test_an_editor_can_open_every_page_it_links(self) -> None:
		self.assertIn(EDITOR_ROLE, {row["role"] for row in rows("Workspace", HOME, "roles")})
		shortcuts = rows("Workspace", HOME, "shortcuts")
		self.report()
		self.report().db_set("status", "Read")
		frappe.set_user(self.user(EDITOR, EDITOR_ROLE))
		for row in shortcuts:
			with self.subTest(link=row["label"]):
				filters = json.loads(str(row["stats_filter"] or "[]"))
				self.assertTrue(frappe.get_list(str(row["link_to"]), filters=filters))

	def test_the_menu_and_the_tile_reach_the_editors(self) -> None:
		self.assertEqual([row["link_to"] for row in rows("Dock", "vin_storyteller", "items")], [MODULE])
		frappe.set_user(self.user(EDITOR, EDITOR_ROLE))
		self.assertTrue(home.may_open_app())
		menu = cast("dict[str, Row]", desk("frappe.boot.get_module_sidebars")())[MODULE]
		reached = {row.get("link_to") for row in cast("list[Row]", menu["items"])}
		self.assertTrue({HOME, DOCTYPE} <= reached)
		frappe.set_user(self.user(OTHER, "Website Manager"))
		self.assertFalse(home.may_open_app())

	def test_the_counts_follow_a_report(self) -> None:
		new, to_add, added = counts()
		report = self.report()
		self.assertEqual(counts(), [new + 1, to_add, added])
		report.mark("Read")
		self.assertEqual(counts(), [new, to_add + 1, added])
		report.mark("Added", VIN)
		self.assertEqual(counts(), [new, to_add, added + 1])


class TestNextStep(ScreenTestCase):
	def test_an_editor_takes_a_report_from_new_to_added(self) -> None:
		report = self.report()
		frappe.set_user(self.user(EDITOR, EDITOR_ROLE))
		report.run_method("onload")
		self.assertEqual(report.get_onload("next_step"), home.next_step(report))
		self.assertEqual(home.next_step(report)["then"], "Read")
		report.mark("Read")
		self.assertEqual(home.next_step(report)["then"], "Added")
		report.mark("Added", f" {VIN.lower()} ")
		self.assertEqual((report.get("status"), report.get("record")), ("Added", VIN))
		self.assertTrue(report.get("closed_on"))
		self.assertEqual(home.next_step(report)["then"], "")
		self.assertIn(VIN, home.next_step(report)["say"])

	def test_a_rejected_report_needs_nothing_more(self) -> None:
		report = self.report()
		report.mark("Rejected")
		self.assertEqual((home.next_step(report)["colour"], home.next_step(report)["then"]), (home.GREY, ""))

	def test_finishing_a_report_closes_everybodys_to_do(self) -> None:
		editor, colleague = self.user(EDITOR, EDITOR_ROLE), self.user(OTHER, "Website Manager")
		for status, to_do_is in (("Read", "Open"), ("Added", "Closed"), ("Rejected", "Closed")):
			with self.subTest(status=status):
				frappe.set_user("Administrator")
				report = self.report()
				about = {"reference_type": DOCTYPE, "reference_name": report.name}
				for person in (editor, colleague):
					to_do = {"doctype": "ToDo", "allocated_to": person, "description": "Read it.", **about}
					frappe.get_doc(to_do).insert(ignore_permissions=True)
				frappe.set_user(editor)
				report.mark(status, VIN)
				self.assertEqual(frappe.get_all("ToDo", filters=about, pluck="status"), [to_do_is] * 2)

	def test_an_editor_may_email_the_sender_and_a_print_holds_only_what_they_sent(self) -> None:
		report = self.report()
		report.db_set({"missing_range": "1995 gap", "reporter_name": "Robin Owner"})
		frappe.set_user(self.user(EDITOR, EDITOR_ROLE))
		self.assertTrue(frappe.has_permission(DOCTYPE, "email", str(report.name)))
		printed = str(frappe.get_print(DOCTYPE, str(report.name)))
		self.assertIn("Robin Owner", printed)
		self.assertNotIn("1995 gap", printed)
		frappe.set_user("Administrator")
		other = self.user(OTHER, "Website Manager")
		frappe.set_user(other)
		self.assertFalse(frappe.has_permission(DOCTYPE, "email", str(report.name)))

	def test_a_closed_report_leads_to_the_next_one_waiting(self) -> None:
		for name in frappe.get_all(DOCTYPE, filters={"status": ["in", home.OPEN]}, pluck="name"):
			frappe.db.set_value(DOCTYPE, name, "status", "Rejected")
		first, second = self.report(), self.report()
		self.assertIsNone(home.next_report(first))
		first.mark("Rejected")
		first.run_method("onload")
		self.assertEqual(first.get_onload("next_report"), second.name)
		second.mark("Rejected")
		self.assertIsNone(home.next_report(second))

	def test_an_editor_is_told_who_to_ask_by_name(self) -> None:
		report = self.report()
		report.mark("Read")
		held = {"role": "System Manager", "parenttype": "User", "parent": ["!=", "Administrator"]}
		for name in frappe.get_all("Has Role", filters=held, pluck="parent"):
			frappe.db.set_value("User", str(name), "enabled", 0)
		self.assertIn("Ask your system administrator to add", home.next_step(report)["say"])
		keeper = self.user(KEEPER, "System Manager")
		frappe.db.set_value("User", keeper, {"enabled": 1, "full_name": "Robin Keeper"})
		self.assertIn("system administrator (Robin Keeper) to add", home.next_step(report)["say"])

	def test_added_needs_the_vin_and_only_known_steps_are_taken(self) -> None:
		report = self.report()
		with self.assertRaisesRegex(frappe.ValidationError, "Type the VIN"):
			report.mark("Added", " ")
		with self.assertRaisesRegex(frappe.ValidationError, "can be marked"):
			report.mark("New")

	def test_only_someone_who_may_change_a_report_moves_it(self) -> None:
		report = self.report()
		frappe.set_user(self.user(OTHER, "Website Manager"))
		with self.assertRaises(frappe.PermissionError):
			report.mark("Read")
