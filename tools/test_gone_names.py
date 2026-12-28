# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for tools/gone_names.py: a bad and a good example of everything it judges. The gate runs them in its
lint step, before it runs the check."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import gone_names

STAYS = 'ignore_links_on_delete = ["Sent"]\n'
NOTE = "app/app/doctype/note/note.json"
READS = "def before(doc):\n\treturn frappe.get_doc(doc.doctype, doc.amended_from)\n"


def record(name: str, rule: str, *links: str) -> str:
	fields = [{"fieldname": "about", "fieldtype": "Link", "options": link} for link in links]
	return json.dumps({"doctype": "DocType", "name": name, "autoname": rule, "fields": fields}, indent=1)


class Reused(unittest.TestCase):
	def found(self, rule: str = "NOTE-.#####", hooks: str = STAYS) -> list[str]:
		records = {NOTE: record("Note", rule), "app/sent.json": record("Sent", "hash", "Note", "Customer")}
		texts = {"app/hooks.py": hooks, "app/desk.py": 'ignore_links_on_delete = ["Note"]\n'}
		return [one.source for one in gone_names.findings(texts, {**records, "app/more.json": "[]"})]

	def test_a_numbered_type_that_rows_outlive_is_found(self) -> None:
		for rule in ("NOTE-.#####", "naming_series:"):
			with self.subTest(rule=rule):
				self.assertEqual(self.found(rule), ["Note"])

	def test_these_arent(self) -> None:
		for rule in ("hash", "field:title", "format:NOTE-{#####}", ""):
			with self.subTest(rule=rule):
				self.assertEqual(self.found(rule), [])
		self.assertEqual(self.found(hooks=""), [])
		self.assertEqual(self.found(hooks='ignore_links_on_delete = ["Another App\'s"]\n'), [])
		self.assertEqual(self.found(hooks=f'{STAYS}zc_numbers_used_once = ["Note"]\n'), [])

	def test_a_reason_lets_it_pass(self) -> None:
		for name, sources in (("Note", []), ("Sent", ["Note"])):
			with self.subTest(name=name):
				hooks = f"{STAYS}# numbers: {name}: its rows are cleared in after_delete\n"
				self.assertEqual(self.found(hooks=hooks), sources)

	def test_it_names_the_line(self) -> None:
		note = record("Note", "NOTE-.#####")
		records = {NOTE: note, "app/sent.json": record("Sent", "hash", "Note")}
		(one,) = gone_names.findings({"app/hooks.py": STAYS}, records)
		self.assertIn('"autoname"', note.splitlines()[one.line - 1])


class Replaced(unittest.TestCase):
	def found(self, text: str, hooks: str = "", path: str = "app/desk.py") -> list[tuple[int, str]]:
		texts = {"app/hooks.py": hooks, path: text}
		return [(one.line, one.source) for one in gone_names.findings(texts, {})]

	def test_a_function_that_believes_it_is_found(self) -> None:
		self.assertEqual(self.found(READS), [(1, "before")])
		self.assertEqual(self.found('def before(doc):\n\treturn doc.get("amended_from")\n'), [(1, "before")])

	def test_these_arent(self) -> None:
		for text in (
			"def before(doc):\n\tdoc.amended_from = None\n",
			"def before(doc):\n\treturn company_of(doc.amended_from) == doc.company\n",
			f"# amended: only its title is shown\n{READS}",
			f"# amended: only its title is shown\n@cached\n{READS}",
			"def before(doc):\n\treturn doc.status\n",
		):
			with self.subTest(text=text):
				self.assertEqual(self.found(text), [])
		self.assertEqual(self.found(READS, path="app/patches/v1/fill.py"), [])

	def test_core_asks_for_every_app_that_requires_it(self) -> None:
		self.assertEqual(self.found(READS, hooks='required_apps = ["erpnext", "zephyrex_core"]\n'), [])
		self.assertEqual(self.found(READS, hooks='required_apps = ["erpnext"]\n'), [(1, "before")])
		self.assertEqual(self.found(READS, path="zephyrex_core/amended.py"), [])


class Command(unittest.TestCase):
	def run_on(self, desk: str, *lines: str) -> tuple[int, str]:
		with tempfile.TemporaryDirectory() as folder:
			for name, text in {"app/hooks.py": "", "app/desk.py": desk, "app/more.json": "[]"}.items():
				(Path(folder) / name).parent.mkdir(exist_ok=True)
				(Path(folder) / name).write_text(text, encoding="utf-8")
			subprocess.run(["git", "-C", folder, "init", "-q"], check=True)
			subprocess.run(["git", "-C", folder, "add", "."], check=True)
			given = [folder]
			if lines:
				fork = {"root": folder, "lines": {lines[0]: None}}
				(Path(folder) / "fork.json").write_text(json.dumps(fork))
				given.append(f"{folder}/fork.json")
			with contextlib.redirect_stdout(io.StringIO()) as output:
				status = gone_names.main(given)
		return status, output.getvalue()

	def test_it_says_how_many_and_stops_the_gate(self) -> None:
		status, said = self.run_on(READS)
		self.assertEqual(status, 1)
		self.assertTrue(said.endswith("names of gone records: 1 found\n"))
		self.assertEqual(self.run_on(""), (0, "names of gone records: 0 found\n"))

	def test_a_fork_answers_for_its_own_lines(self) -> None:
		self.assertEqual(self.run_on(READS, "app/desk.py")[0], 1)
		self.assertEqual(self.run_on(READS, "app/hooks.py")[0], 0)

	def test_it_needs_a_folder(self) -> None:
		with contextlib.redirect_stdout(io.StringIO()):
			self.assertEqual(gone_names.main([]), 2)


if __name__ == "__main__":
	unittest.main()
