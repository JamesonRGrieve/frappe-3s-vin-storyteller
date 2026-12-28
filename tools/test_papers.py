# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for tools/papers.py: a bad and a good example of everything it judges. The gate runs them in its lint
step, before it counts."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import papers

AT = "app/fixtures/custom_field.json"
LISTED = 'zc_meant_for_outsiders = {"Sales Order": ["app_note"]}\n'


def field(paper: str = "Sales Order", kind: str = "Data", **more: object) -> dict[str, object]:
	about = {"doctype": "Custom Field", "dt": paper, "fieldname": "app_note", "fieldtype": kind}
	return {**about, "name": f"{paper}-app_note", **more}


class Papers(unittest.TestCase):
	def found(self, *fields: dict[str, object], hooks: str = "", **more: str) -> list[tuple[str, str]]:
		texts = {"app/hooks.py": hooks} | {f"app/{name}.py": text for name, text in more.items()}
		found = papers.findings(texts, {AT: json.dumps(list(fields), indent=1)})
		return [(one.message, one.source) for one in found]

	def test_a_printed_field_is_found(self) -> None:
		for paper in ("Sales Order", "Sales Invoice Item", "Purchase Invoice", "Timesheet"):
			for more in ({}, {"hidden": 1}, {"print_hide": 0}, {"permlevel": 1}):
				with self.subTest(paper=paper, more=more):
					expected = [(papers.PRINTED, f"{paper}, app_note")]
					self.assertEqual(self.found(field(paper, "Data", **more)), expected)

	def test_these_are_not_found(self) -> None:
		for one in (
			field(print_hide=1),
			field(kind="Section Break"),
			field(kind="Button"),
			field("Customer"),
			{**field(), "doctype": "Property Setter"},
		):
			with self.subTest(one=one):
				self.assertEqual(self.found(one), [])

	def test_a_field_that_is_meant_for_them(self) -> None:
		self.assertEqual(self.found(field(), hooks=LISTED), [])
		names = 'NOTE = "app_note"\n'
		by_name = 'from app.names import NOTE\nzc_meant_for_outsiders = {"Sales Order": [NOTE]}\n'
		self.assertEqual(self.found(field(), hooks=by_name, names=names), [])

	def test_a_list_that_is_no_longer_true(self) -> None:
		expected = [(papers.USELESS, "Sales Order, app_note")]
		self.assertEqual(self.found(hooks=LISTED), expected)
		self.assertEqual(self.found(field(print_hide=1), hooks=LISTED), expected)

	def test_fields_that_a_module_writes_out(self) -> None:
		for row, found in (
			('{"fieldname": "app_note", "fieldtype": "Data"}', 1),
			('{"fieldname": "app_note", "fieldtype": "Data", "print_hide": 1}', 0),
			('{"fieldname": "app_note", "fieldtype": "Column Break"}', 0),
			('{"label": "no field"}', 0),
			("made(1)", 0),
		):
			with self.subTest(row=row):
				self.assertEqual(len(self.found(fields=f'FIELDS = {{"Sales Order": [{row}]}}\n')), found)
		other = 'NAMES = {"Sales Order": "x", "Customer": [{"fieldname": "a"}]}\n'
		self.assertEqual(self.found(other=other), [])

	def test_it_names_the_line(self) -> None:
		text = json.dumps([field()], indent=1)
		(one,) = papers.findings({}, {AT: text})
		self.assertIn('"Sales Order-app_note"', text.splitlines()[one.line - 1])
		(one,) = papers.findings({}, {AT: json.dumps([{**field(), "name": "another"}], indent=1)})
		self.assertEqual(one.line, 1)

	def test_other_json_is_left_alone(self) -> None:
		records = {"app/app/notes.json": json.dumps([field()]), "app/fixtures/role.json": "[]"}
		self.assertEqual(list(papers.findings({}, records)), [])


class Command(unittest.TestCase):
	def run_on(self, hooks: str, *lines: str) -> tuple[int, str]:
		with tempfile.TemporaryDirectory() as folder:
			for name, text in {"app/hooks.py": hooks, AT: json.dumps([field()])}.items():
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
				status = papers.main(given)
		return status, output.getvalue()

	def test_it_says_how_many_and_stops_the_gate(self) -> None:
		status, said = self.run_on("")
		self.assertEqual(status, 1)
		self.assertTrue(said.endswith("fields on papers: 1 found\n"))
		self.assertEqual(self.run_on(LISTED), (0, "fields on papers: 0 found\n"))

	def test_a_fork_answers_for_its_own_fields(self) -> None:
		self.assertEqual(self.run_on("", AT)[0], 1)
		self.assertEqual(self.run_on("", "app/hooks.py")[0], 0)

	def test_it_needs_a_folder(self) -> None:
		with contextlib.redirect_stdout(io.StringIO()):
			self.assertEqual(papers.main([]), 2)


if __name__ == "__main__":
	unittest.main()
