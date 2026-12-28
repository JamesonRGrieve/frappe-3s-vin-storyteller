# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for tools/print_buttons.py. The gate runs them in its lint step, before it runs the check."""

from __future__ import annotations

import json
import unittest

import print_buttons

FOLDER = "app/app/doctype/ticket"
SCRIPT = f"{FOLDER}/ticket.js"
RECORD = f"{FOLDER}/ticket.json"
PAPER = "app/app/print_format/ticket_paper/ticket_paper.json"
BUTTON = '\nfrm.add_custom_button(__("Print"), () => frm.print_doc());\n'


class PrintButtons(unittest.TestCase):
	def found(
		self, script: str = BUTTON, default: str | None = None, **paper: object
	) -> list[tuple[str, int, str]]:
		record = {"doctype": "DocType", "name": "Ticket"}
		if default is not None:
			record["default_print_format"] = default
		texts = {
			SCRIPT: script,
			RECORD: json.dumps(record, indent=1),
			PAPER: json.dumps(
				{"doctype": "Print Format", "name": "Ticket Paper", "doc_type": "Ticket", **paper}
			),
			"app/app/doctype/other/other.js": BUTTON,
			"app/app/doctype/ticket/rows.json": "[]",
		}
		return [(one.path, one.line, one.message) for one in print_buttons.findings(texts)]

	def test_a_button_for_a_type_without_a_default_is_found(self) -> None:
		for script in (
			BUTTON,
			'\nfrappe.set_route("print", frm.doctype, frm.doc.name);',
			"\nset_route(['print', a, b]);",
		):
			with self.subTest(script=script):
				self.assertEqual(self.found(script), [(SCRIPT, 2, print_buttons.PLAIN)])

	def test_a_default_that_is_the_apps_paper_is_right(self) -> None:
		self.assertEqual(self.found(default="Ticket Paper"), [])

	def test_a_default_that_the_app_does_not_have_is_found(self) -> None:
		self.assertEqual(self.found(default="Tickets Paper"), [(RECORD, 4, print_buttons.UNKNOWN)])

	def test_nothing_is_said_without_a_paper_or_a_button(self) -> None:
		self.assertEqual(self.found(disabled=1), [])
		self.assertEqual(self.found(doc_type="Sales Invoice"), [])
		self.assertEqual(self.found('frappe.set_route("List", "Ticket");'), [])


if __name__ == "__main__":
	unittest.main()
