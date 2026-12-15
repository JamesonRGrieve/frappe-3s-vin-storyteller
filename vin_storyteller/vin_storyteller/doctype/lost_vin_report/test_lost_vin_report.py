# SPDX-License-Identifier: AGPL-3.0-or-later
"""Lost VIN Report: closed_on is stamped when a report is Added or Rejected, kept through later saves, and cleared
when it is opened again."""

import frappe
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
