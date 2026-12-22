# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reports finished before the app closed the editors' to-dos lose theirs too."""

import frappe
from vin_storyteller.reports import DOCTYPE, close_to_dos


def execute() -> None:
	waiting = {"reference_type": DOCTYPE, "status": "Open"}
	named = set(frappe.get_all("ToDo", filters=waiting, pluck="reference_name"))
	finished = {"name": ["in", sorted(str(name) for name in named)], "status": ["in", ["Added", "Rejected"]]}
	for name in frappe.get_all(DOCTYPE, filters=finished, pluck="name"):
		close_to_dos(str(name))
