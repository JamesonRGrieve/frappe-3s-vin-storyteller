# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for tools/own_links.py: a bad and a good example of everything it judges. The gate runs them in its
lint step, before it counts."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import own_links

NOTE = "app/app/doctype/note/note"
ADDED = "app/fixtures/custom_field.json"
UNDO = 'frappe.get_doc("Sales Invoice", self.invoice).cancel()'
STEPS = 'def undo(doc, method=None):\n\tfrappe.get_doc("Sales Invoice", doc.invoice).cancel()\n'


def note(role: str = "Desk User", table: int = 0, **field: object) -> str:
	invoice = {"fieldname": "invoice", "fieldtype": "Link", "options": "Invoice", "read_only": 1, **field}
	rows = [{"role": role, "read": 1, "write": 1}]
	about = {"doctype": "DocType", "name": "Note", "istable": table, "permissions": rows}
	return json.dumps({**about, "fields": [{"fieldname": "title", "fieldtype": "Data"}, invoice]}, indent=1)


def controller(step: str, body: str, more: str = "") -> str:
	return f"class Note(Document):\n\tdef {step}(self):\n\t\t{body}\n{more}"


def found(module: str, record: str = "", hooks: str = "", **more: str) -> list[str]:
	texts = {"app/hooks.py": hooks, f"{NOTE}.py": module}
	texts |= {f"app/{name}.py": text for name, text in more.items()}
	return [one.source for one in own_links.findings(texts, {f"{NOTE}.json": record or note()})]


class Links(unittest.TestCase):
	def test_a_closed_link_that_a_step_reads_is_found(self) -> None:
		for step in sorted(own_links.STEPS):
			with self.subTest(step=step):
				self.assertEqual(found(controller(step, UNDO)), ["Note, invoice"])
		self.assertEqual(found(controller("on_cancel", 'end(self.get("invoice"))')), ["Note, invoice"])
		for record in (note(read_only=0, hidden=1), note(fieldtype="Dynamic Link")):
			with self.subTest(record=record):
				self.assertEqual(found(controller("on_cancel", UNDO), record), ["Note, invoice"])

	def test_it_is_followed_to_where_it_is_read(self) -> None:
		method = f"\tdef undo(self):\n\t\t{UNDO}\n"
		self.assertEqual(found(controller("on_cancel", "self.undo()", method)), ["Note, invoice"])
		by_function = f"from app.steps import undo\n{controller('on_cancel', 'undo(self)')}"
		self.assertEqual(found(by_function, steps=STEPS), ["Note, invoice"])
		for hooks in (
			'doc_events = {"Note": {"on_cancel": "app.steps.undo"}}\n',
			'doc_events = {("Note", "Shelf"): {"on_trash": ["app.steps.undo"]}}\n',
			'doc_events = {"*": {"on_submit": "app.steps.undo"}}\n',
		):
			with self.subTest(hooks=hooks):
				self.assertEqual(found("", hooks=hooks, steps=STEPS), ["Note, invoice"])

	def test_these_arent(self) -> None:
		for module in (
			controller("validate", UNDO),
			controller("on_cancel", "self.invoice = None"),
			controller("on_cancel", "end(self.title)"),
			controller("on_cancel", "elsewhere.undo(self)"),
			"def on_cancel(self):\n\treturn self.invoice\n",
		):
			with self.subTest(module=module):
				self.assertEqual(found(module), [])
		for record in (
			note(read_only=0),
			note(fieldtype="Data"),
			note(role="System Manager"),
			note(table=1),
		):
			with self.subTest(record=record):
				self.assertEqual(found(controller("on_cancel", UNDO), record), [])
		amended = controller("on_cancel", "end(self.amended_from)")
		self.assertEqual(found(amended, note(fieldname="amended_from")), [])
		steps = '{"validate": "app.steps.undo", "on_trash": "other.undo"}'
		hooks = f'doc_events = {{"Note": {steps}, "Shelf": SHELF}}\n'
		self.assertEqual(found("", hooks=hooks, steps=STEPS), [])

	def test_one_that_core_keeps_isnt(self) -> None:
		module = controller("on_cancel", UNDO)
		self.assertEqual(found(module, hooks='zc_own_steps = {"Note": ["invoice"]}\n'), [])
		self.assertEqual(found(module, hooks='zc_own_steps = {"Note": ["other"]}\n'), ["Note, invoice"])

	def test_a_reason_lets_it_pass(self) -> None:
		module = controller("on_cancel", UNDO)
		self.assertEqual(found(f"# own steps: invoice: the step asks for the right again\n{module}"), [])
		other = f"# own steps: other: the step asks for the right\n{module}"
		self.assertEqual(found(other), ["Note, invoice"])

	def test_a_field_added_to_another_type(self) -> None:
		about = {"doctype": "Custom Field", "dt": "Load", "fieldname": "invoice", "fieldtype": "Link"}
		text = json.dumps([{**about, "name": "Load-invoice", "read_only": 1}], indent=1)
		hooks = 'doc_events = {"Load": {"on_cancel": "app.steps.undo"}}\n'
		reason = "# own steps: invoice: only shown to its driver\n"
		for more, sources in (("", ["Load, invoice"]), (reason, [])):
			with self.subTest(more=more):
				texts = {"app/hooks.py": hooks + more, "app/steps.py": STEPS}
				one = list(own_links.findings(texts, {ADDED: text}))
				self.assertEqual([each.source for each in one], sources)
				for each in one:
					self.assertIn('"Load-invoice"', text.splitlines()[each.line - 1])

	def test_it_names_the_fields_line(self) -> None:
		record = note()
		texts = {f"{NOTE}.py": controller("on_cancel", UNDO)}
		(one,) = own_links.findings(texts, {f"{NOTE}.json": record, "app/other.json": "{}"})
		self.assertIn('"invoice"', record.splitlines()[one.line - 1])
		self.assertEqual(own_links.line_of("{}", "fieldname", "invoice"), 1)


class Command(unittest.TestCase):
	def run_on(self, module: str, *lines: str) -> tuple[int, str]:
		with tempfile.TemporaryDirectory() as folder:
			for name, text in {"app/hooks.py": "", f"{NOTE}.json": note(), f"{NOTE}.py": module}.items():
				(Path(folder) / name).parent.mkdir(parents=True, exist_ok=True)
				(Path(folder) / name).write_text(text, encoding="utf-8")
			subprocess.run(["git", "-C", folder, "init", "-q"], check=True)
			subprocess.run(["git", "-C", folder, "add", "."], check=True)
			given = [folder]
			if lines:
				fork = {"root": folder, "lines": {lines[0]: None}}
				(Path(folder) / "fork.json").write_text(json.dumps(fork))
				given.append(f"{folder}/fork.json")
			with contextlib.redirect_stdout(io.StringIO()) as output:
				status = own_links.main(given)
		return status, output.getvalue()

	def test_its_last_line_is_the_number(self) -> None:
		status, said = self.run_on(controller("on_cancel", UNDO))
		self.assertEqual(status, 1)
		self.assertTrue(said.endswith("links of own steps: 1 found\n"))
		self.assertEqual(self.run_on(""), (0, "links of own steps: 0 found\n"))

	def test_a_fork_answers_for_its_own_fields(self) -> None:
		bad = controller("on_cancel", UNDO)
		self.assertEqual(self.run_on(bad, f"{NOTE}.json")[0], 1)
		self.assertEqual(self.run_on(bad, "app/hooks.py")[0], 0)

	def test_it_needs_a_folder(self) -> None:
		with contextlib.redirect_stdout(io.StringIO()):
			self.assertEqual(own_links.main([]), 2)


if __name__ == "__main__":
	unittest.main()
