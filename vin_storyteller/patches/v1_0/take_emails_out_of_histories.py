# SPDX-License-Identifier: AGPL-3.0-or-later
"""Histories stored before the reporter's email was left out of them lose the address too."""

from typing import cast

import frappe
from vin_storyteller.private_history import EMAIL, without_email
from vin_storyteller.reports import DOCTYPE


def execute() -> None:
	naming_it = {"ref_doctype": DOCTYPE, "data": ["like", f'%"{EMAIL}"%']}
	for name in frappe.get_all("Version", filters=naming_it, pluck="name"):
		stored = cast("str | None", frappe.db.get_value("Version", name, "data"))
		frappe.db.set_value("Version", name, "data", without_email(stored), update_modified=False)
