# SPDX-License-Identifier: AGPL-3.0-or-later
"""The email of somebody who sent in a VIN tag is read by the editors only: it sits at permission level 1. Frappe shows a
record's history unfiltered to everybody who may open the record, so the address itself is left out of the history."""

import json
from typing import cast

import frappe
from frappe.model.document import Document
from vin_storyteller.reports import DOCTYPE

EMAIL = "email"
# What the history says in place of the address: that it changed, and not from what to what.
UNSAID = "***"


def without_email(data: str | None) -> str | None:
	"""A stored history with the address left out. Who changed it, and when, stays."""
	history = cast("dict[str, object]", json.loads(data or "{}"))
	# A record made by an import has a history that names no fields.
	if "changed" not in history:
		return data
	for change in cast("list[list[object]]", history["changed"]):
		if change[0] == EMAIL:
			change[1:] = [UNSAID, UNSAID]
	return frappe.as_json(history, indent=None, separators=(",", ":"))


def leave_out_of_history(doc: Document, method: str | None = None) -> None:
	del method
	if doc.get("ref_doctype") == DOCTYPE:
		doc.set("data", without_email(cast("str | None", doc.get("data"))))
