# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for tools/report_cells.py: a bad and a good example of everything it judges. The gate runs them in its
lint step, before it counts."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import report_cells

AT = "app/app/report/late/late"
TEXT = 'COLUMNS = [{"fieldname": "title", "label": _("Title"), "fieldtype": "Data"}]\n'
ESCAPES = "formatter(value, row, column, data, usual) {\n\treturn usual(escape_html(value), row);\n}\n"


def record(kind: str = "Script Report") -> str:
	return json.dumps({"doctype": "Report", "name": "Late", "report_type": kind})


def count(module: str, script: str = "", kind: str = "Script Report") -> int:
	texts = {f"{AT}.json": record(kind), f"{AT}.py": module, f"{AT}.js": script}
	return len(report_cells.findings(texts))


class Cells(unittest.TestCase):
	def test_a_report_with_a_text_column_counts(self) -> None:
		for module in (
			TEXT,
			'COLUMNS = [{"fieldname": "title", "label": "Title"}]\n',
			'COLUMNS = [{"fieldname": "title", "label": "Title", "fieldtype": kind()}]\n',
			'COLUMNS = ["Title:Data:200"]\n',
			"COLUMNS = columns_of(meta)\n",
		):
			with self.subTest(module=module):
				self.assertEqual(count(module), 1)
				self.assertEqual(count(module, kind="Query Report"), 1)
		self.assertEqual(len(report_cells.findings({f"{AT}.json": record()})), 1)

	def test_one_without_text_doesnt(self) -> None:
		for module in (
			'COLUMNS = [{"fieldname": "amount", "label": "Amount", "fieldtype": "Currency"}]\n',
			'COLUMNS = ["Customer:Link/Customer:120", "Amount:Currency"]\n',
		):
			with self.subTest(module=module):
				self.assertEqual(count(module), 0)

	def test_one_that_escapes_doesnt(self) -> None:
		self.assertEqual(count(TEXT, ESCAPES), 0)
		self.assertEqual(count(TEXT, "formatter(value) {\n\treturn value;\n}\n"), 1)
		self.assertEqual(count(f"{TEXT}def cell(text):\n\treturn frappe.utils.escape_html(text)\n"), 0)

	def test_a_reason_lets_it_pass(self) -> None:
		self.assertEqual(count(f"# html: a fixed list of our own words\n{TEXT}"), 0)
		self.assertEqual(count(f"# html:\n{TEXT}"), 1)
		self.assertEqual(count(TEXT, "// html: the page draws these cells itself\n"), 0)

	def test_other_records_are_left_alone(self) -> None:
		self.assertEqual(count(TEXT, kind="Report Builder"), 0)
		self.assertEqual(report_cells.findings({"app/app/report/late/more.json": "[]"}), [])
		self.assertEqual(report_cells.findings({"app/fixtures/report.json": record()}), [])


class Command(unittest.TestCase):
	def run_on(self, script: str, *lines: str) -> tuple[int, str]:
		with tempfile.TemporaryDirectory() as folder:
			for name, text in {f"{AT}.json": record(), f"{AT}.py": TEXT, f"{AT}.js": script}.items():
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
				status = report_cells.main(given)
		return status, output.getvalue()

	def test_its_last_line_is_the_number(self) -> None:
		status, said = self.run_on("")
		self.assertEqual(status, 1)
		self.assertTrue(said.endswith("report cells: 1 found\n"))
		self.assertEqual(self.run_on(ESCAPES), (0, "report cells: 0 found\n"))

	def test_a_fork_answers_for_its_own_reports(self) -> None:
		self.assertEqual(self.run_on("", f"{AT}.json")[0], 1)
		self.assertEqual(self.run_on("", "app/hooks.py")[0], 0)

	def test_it_needs_a_folder(self) -> None:
		with contextlib.redirect_stdout(io.StringIO()):
			self.assertEqual(report_cells.main([]), 2)


if __name__ == "__main__":
	unittest.main()
