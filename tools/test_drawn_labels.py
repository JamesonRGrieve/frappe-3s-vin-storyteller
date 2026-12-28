# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for tools/drawn_labels.py: a bad and a good example of everything it judges. The gate runs them in its
lint step, before it runs the check."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import drawn_labels

AT = "app/public/js/desk.js"
BAD = "const options = rows.map((row) => ({ value: row.name, label: row.title }));\n"


def lines_of(script: str, path: str = AT, **others: str) -> list[int]:
	texts = {path: script} | {f"app/public/js/{name}.js": text for name, text in others.items()}
	return [one.line for one in drawn_labels.findings(texts) if one.path == path]


def a_label(label: str) -> str:
	return f"const options = rows.map((row) => ({{ value: row.name, label: {label} }}));\n"


class Labels(unittest.TestCase):
	def test_a_label_from_data_is_found(self) -> None:
		for label in (
			"row.title",
			"`${row.title} (${row.code})`",
			'__("Open") + row.title',
			'row.is_open ? row.title : ""',
			'__("{0} open", [row.title])',
			"unknown(row.title)",
			"(row.title || row.name)",
		):
			with self.subTest(label=label):
				self.assertEqual(lines_of(a_label(label)), [1])

	def test_fixed_and_escaped_ones_arent(self) -> None:
		for label in (
			'"Open"',
			'__("Open")',
			'row.is_open ? __("Open") : ""',
			"TITLE",
			"row.names.length",
			"format_currency(row.amount, row.currency)",
			"frappe.utils.escape_html(row.title)",
			"`${frappe.utils.escape_html(row.title)} (${cint(row.count)})`",
			'`${__("Whole Tab")}: ${flt(row.amount)}`',
			"``",
		):
			with self.subTest(label=label):
				self.assertEqual(lines_of(a_label(label)), [])

	def test_only_a_choice_counts(self) -> None:
		for script in (
			"const field = { fieldname: row.name, label: row.title };\n",
			"rows.forEach(({ value, label }) => draw(value, label));\n",
			"const { value, label } = row;\n",
			"// { value: row.name, label: row.title }\n",
			'const text = "{ value: row.name, label: row.title }";\n',
		):
			with self.subTest(script=script):
				self.assertEqual(lines_of(script), [])
		self.assertEqual(lines_of("const options = rows.map(([value, label]) => ({ value, label }));\n"), [1])

	def test_a_function_of_the_apps_own_that_escapes(self) -> None:
		for own in (
			"const tidy = frappe.utils.escape_html;",
			"const tidy = (text) => frappe.utils.escape_html(text);",
			"function tidy(text) {\n\treturn frappe.utils.escape_html(text);\n}",
		):
			with self.subTest(own=own):
				self.assertEqual(lines_of(f"{own}\n{a_label('tidy(row.title)')}"), [])
				self.assertEqual(lines_of(a_label("tidy(row.title)"), other=own), [])
		other = "const tidy = frappe.utils.escape_html;"
		script = f"const tidy = (text) => text;\n{a_label('tidy(row.title)')}"
		self.assertEqual(lines_of(script, other=other), [2])

	def test_what_a_list_of_fixed_texts_hands_on(self) -> None:
		for script in (
			'const ways = ["In person", "By phone"].map((value) => ({ value, label: __(value) }));\n',
			"const ways = WAYS.map(([value, label]) => ({ value, label }));\n",
			"const ways = Object.entries(WAYS).map(([value, label]) => ({ value, label }));\n",
		):
			with self.subTest(script=script):
				self.assertEqual(lines_of(script), [])
		script = "const ways = [row.title].map((value) => ({ value, label: value }));\n"
		self.assertEqual(lines_of(script), [1])

	def test_it_names_the_labels_line(self) -> None:
		self.assertEqual(lines_of("const one = {\n\tvalue: row.name,\n\tlabel:\n\t\trow.title,\n};\n"), [4])

	def test_a_reason_lets_it_pass(self) -> None:
		self.assertEqual(lines_of(f"// html: the server escapes these titles\n{BAD}"), [])
		self.assertEqual(lines_of(f"// html:\n{BAD}"), [2])
		self.assertEqual(lines_of(f"// html: the server escapes these titles\n\n\n{BAD}"), [4])
		self.assertEqual(lines_of(f"// all labels: draw() escapes each of them\n\n\n{BAD}{BAD}"), [])

	def test_front_ends_that_draw_text_are_left_out(self) -> None:
		self.assertEqual(lines_of(BAD, path="frontend/src/desk.js"), [])
		self.assertEqual(lines_of(BAD, path="app/public/js/crm_form_script.js"), [])


class Command(unittest.TestCase):
	def run_on(self, script: str, *lines: str) -> tuple[int, str]:
		with tempfile.TemporaryDirectory() as folder:
			for name, text in {AT: script, "app/hooks.py": ""}.items():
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
				status = drawn_labels.main(given)
		return status, output.getvalue()

	def test_it_says_how_many_and_stops_the_gate(self) -> None:
		status, said = self.run_on(BAD)
		self.assertEqual(status, 1)
		self.assertTrue(said.endswith("choices' labels: 1 found\n"))
		self.assertEqual(self.run_on(a_label('__("Open")')), (0, "choices' labels: 0 found\n"))

	def test_a_fork_answers_for_its_own_lines(self) -> None:
		self.assertEqual(self.run_on(BAD, AT)[0], 1)
		self.assertEqual(self.run_on(BAD, "app/hooks.py")[0], 0)

	def test_it_needs_a_folder(self) -> None:
		with contextlib.redirect_stdout(io.StringIO()):
			self.assertEqual(drawn_labels.main([]), 2)


if __name__ == "__main__":
	unittest.main()
