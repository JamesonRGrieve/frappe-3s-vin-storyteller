# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reports finished before the app closed the editors' to-dos lose theirs too. Each to-do closed here says so in a
comment, so that anybody can find and reopen it."""

import frappe
from vin_storyteller.messages import _
from vin_storyteller.reports import DOCTYPE, close_to_dos


def execute() -> None:
	closed = _("This to-do was open. An update of VIN Storyteller closed it: its report was finished.")
	waiting = {"reference_type": DOCTYPE, "status": "Open"}
	named = set(frappe.get_all("ToDo", filters=waiting, pluck="reference_name"))
	finished = {"name": ["in", sorted(str(name) for name in named)], "status": ["in", ["Added", "Rejected"]]}
	for name in frappe.get_all(DOCTYPE, filters=finished, pluck="name"):
		to_dos = frappe.get_all("ToDo", filters={**waiting, "reference_name": str(name)}, pluck="name")
		close_to_dos(str(name))
		for to_do in to_dos:
			frappe.get_doc("ToDo", to_do).add_comment("Comment", closed)
