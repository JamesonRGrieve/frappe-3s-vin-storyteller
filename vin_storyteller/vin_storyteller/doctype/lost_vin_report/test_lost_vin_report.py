# SPDX-License-Identifier: AGPL-3.0-or-later
"""Lost VIN Report: closed_on is stamped when a report is Added or Rejected, kept through later saves, and cleared
when it is opened again. Its history says that the email changed, never the address."""

import json

import frappe
import vin_storyteller.patches.v1_0.close_finished_to_dos as close_finished_to_dos
import vin_storyteller.patches.v1_0.take_emails_out_of_histories as take_emails_out_of_histories
from vin_storyteller import private_history
from vin_storyteller.tests.base import ProductionRecordTestCase

VIN = "JB3AN74K9SY008484"


# On the app's typed IntegrationTestCase: frappe.tests has no stubs.
class TestLostVINReport(ProductionRecordTestCase):
	def test_closing_a_report_stamps_when_it_closed_once(self) -> None:
		report = frappe.get_doc({"doctype": "Lost VIN Report", "vin": VIN, "email": "owner@example.com"})
		report.insert(ignore_permissions=True)
		self.assertEqual(report.get("status"), "New")
		self.assertIsNone(report.get("closed_on"))
		report.set("status", "Added")
		with self.assertRaises(frappe.ValidationError):
			report.save(ignore_permissions=True)
		report.reload()
		report.update({"status": "Added", "record": VIN})
		report.save(ignore_permissions=True)
		closed = report.get("closed_on")
		self.assertIsNotNone(closed)
		report.set("record", "the car's record")
		report.save(ignore_permissions=True)
		report.reload()
		self.assertEqual(str(report.get("closed_on")), str(closed))
		report.set("closed_on", "2026-01-02 03:04:05")  # as the desk form sends it
		report.save(ignore_permissions=True)
		self.assertEqual(str(report.get("closed_on")), "2026-01-02 03:04:05")
		report.set("status", "Read")
		report.save(ignore_permissions=True)
		self.assertIsNone(report.get("closed_on"))

	def test_the_history_says_the_email_changed_and_not_to_what(self) -> None:
		report = frappe.get_doc({"doctype": "Lost VIN Report", "vin": VIN, "email": "owner@example.com"})
		report.insert(ignore_permissions=True)
		report.set("email", "moved@example.com")
		report.set("status", "Read")
		# Frappe writes no history in a test unless told to.
		report.save(ignore_permissions=True, ignore_version=False)
		filters = {"ref_doctype": "Lost VIN Report", "docname": report.name}
		(name,) = frappe.get_all("Version", filters=filters, pluck="name")
		unsaid = [private_history.UNSAID, private_history.UNSAID]
		kept = json.loads(str(frappe.db.get_value("Version", name, "data")))
		self.assertIn(["email", *unsaid], kept["changed"])
		self.assertIn(["status", "New", "Read"], kept["changed"])
		# One stored before the app left the address out: an update leaves it as it is.
		older = {**kept, "changed": [["email", "owner@example.com", "moved@example.com"], ["vin", "A", "B"]]}
		stored = json.dumps(older)
		frappe.db.set_value("Version", name, "data", stored)
		take_emails_out_of_histories.execute()
		self.assertEqual(frappe.db.get_value("Version", name, "data"), stored)

	def to_do(self, report: str) -> str:
		values = {"doctype": "ToDo", "allocated_to": "Administrator", "description": "Read it."}
		made = frappe.get_doc({**values, "reference_type": "Lost VIN Report", "reference_name": report})
		return str(made.insert(ignore_permissions=True).name)

	def test_reports_finished_earlier_lose_their_to_dos(self) -> None:
		made: list[str] = []
		for status in ("Read", "Rejected"):
			report = frappe.get_doc({"doctype": "Lost VIN Report", "vin": VIN, "email": "owner@example.com"})
			report.insert(ignore_permissions=True).db_set("status", status)
			made.append(self.to_do(str(report.name)))
		for _run in range(2):
			close_finished_to_dos.execute()
			left = [frappe.db.get_value("ToDo", name, "status") for name in made]
			self.assertEqual(left, ["Open", "Closed"])
		# The one the update closed says so, once; the other is untouched.
		on_to_dos = {"reference_doctype": "ToDo", "comment_type": "Comment"}
		untouched, closed = (
			frappe.get_all("Comment", filters={**on_to_dos, "reference_name": name}, pluck="content")
			for name in made
		)
		self.assertEqual((len(untouched), len(closed)), (0, 1))
		self.assertIn("This to-do was open.", str(closed[0]))

	def test_other_histories_are_left_alone(self) -> None:
		for doctype, data in (
			("Lost VIN Report", '{"data_import":"X"}'),
			("ToDo", '{"changed":[["email",1,2]]}'),
		):
			version = frappe.get_doc(
				{"doctype": "Version", "ref_doctype": doctype, "docname": "X", "data": data}
			)
			private_history.leave_out_of_history(version)
			self.assertEqual(version.get("data"), data)
