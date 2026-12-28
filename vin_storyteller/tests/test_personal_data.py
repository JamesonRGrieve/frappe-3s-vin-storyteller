# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the app registers for access requests and erasures (hooks.pvc_personal_data) names fields that exist, and says
whose each record is."""

from typing import cast

import frappe
from frappe.tests import IntegrationTestCase
from vin_storyteller import hooks

WHO = {"Customer", "Supplier", "Email"}


class TestPersonalData(IntegrationTestCase):
	def test_every_field_is_there_and_says_whose_it_is(self) -> None:
		self.assertTrue(hooks.pvc_personal_data)
		for entry in (e for e in hooks.pvc_personal_data if "look_through" not in e):
			doctype = str(entry["doctype"])
			options = {field.fieldname: field.options for field in frappe.get_meta(doctype).fields}
			for person in cast("list[str]", entry["person"]):
				self.assertIn(options[person], WHO, f"{doctype}: {person}")
			self.assertLessEqual(set(cast("list[str]", entry["fields"])), set(options), doctype)

	def test_the_officer_is_sent_to_the_log_of_lookups(self) -> None:
		(entry,) = (e for e in hooks.pvc_personal_data if "look_through" in e)
		# Alone in its entry, or Privacy Compliance refuses it.
		self.assertEqual(list(entry), ["look_through"])
		self.assertIn("Stories Told", str(entry["look_through"]))
		self.assertTrue(frappe.db.exists("Report", "Stories Told"))
