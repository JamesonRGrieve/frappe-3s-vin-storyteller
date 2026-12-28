# SPDX-License-Identifier: AGPL-3.0-or-later
"""Lost VIN reports stored earlier get the form new ones are stored in: the visitor's texts as plain words. No word is
taken out, and a report's last change stays as it was."""

import frappe
from vin_storyteller.lost_reports import as_words
from vin_storyteller.reports import DOCTYPE

FIELDS = ("reporter_name", "email", "details")


def execute() -> None:
	for report in frappe.get_all(DOCTYPE, fields=["name", *FIELDS]):
		texts = {field: str(report.get(field) or "") for field in FIELDS}
		plain = {field: as_words(text) for field, text in texts.items() if as_words(text) != text}
		if plain:
			frappe.db.set_value(DOCTYPE, str(report.name), plain, update_modified=False)
