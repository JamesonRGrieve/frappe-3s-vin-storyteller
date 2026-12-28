# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for tools/typed_texts.py: a bad and a good example of everything it judges. The gate runs them in its
lint step, before it runs the check."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import typed_texts

BAD = "def letter(text):\n\treturn frappe.render_template(text, {})\n"
GUEST = "@frappe.whitelist(allow_guest=True)\n"


def found(text: str) -> list[tuple[int, str]]:
	return [(one.line, one.message) for one in typed_texts.findings({"app/desk.py": text})]


class Templates(unittest.TestCase):
	def test_a_text_that_somebody_types_is_found(self) -> None:
		for text in (
			"text",
			"doc.greeting",
			'doc.get("greeting")',
			'"Dear " + doc.greeting',
			'f"Dear {doc.greeting}"',
			'doc.greeting or "Dear {{ name }}"',
			"_(doc.greeting)",
			"str(doc.greeting)",
			"[text][0]",
		):
			with self.subTest(text=text):
				module = f"def letter(text, doc):\n\treturn frappe.render_template({text}, {{}})\n"
				self.assertEqual(found(module), [(2, typed_texts.TEMPLATE)])

	def test_a_fixed_one_isnt(self) -> None:
		for text in (
			'"Dear {{ name }}"',
			"GREETING",
			"words.GREETING",
			'_("Dear {{ name }}")',
			'"Dear " + GREETING',
			'"a.html" if doc.is_open else "b.html"',
			"doc.subject",
			'doc.get("message")',
			"str(doc.response)",
			"path.read_text()",
			'f"templates/{NAME}.html"',
		):
			with self.subTest(text=text):
				module = f"def letter(doc, path):\n\treturn frappe.render_template({text}, {{}})\n"
				self.assertEqual(found(module), [])

	def test_a_name_counts_by_all_it_is_given(self) -> None:
		body = "def letter(doc):\n\ttext = {}\n\ttext: str = {}\n\treturn render_template(text, {{}})\n"
		self.assertEqual(found(body.format('"a.html"', '"b.html"')), [])
		self.assertEqual(found(body.format('"a.html"', "doc.greeting")), [(4, typed_texts.TEMPLATE)])
		self.assertEqual(found("for text in texts:\n\trender_template(text)\n"), [(2, typed_texts.TEMPLATE)])

	def test_a_reason_lets_it_pass(self) -> None:
		marked = BAD.replace("\treturn", "\t# typed: only a System Manager writes it\n\treturn")
		self.assertEqual(found(marked), [])
		self.assertEqual(len(found(BAD.replace("\treturn", "\t# typed:\n\treturn"))), 1)


class Addresses(unittest.TestCase):
	def test_one_that_is_only_asked_about_is_found(self) -> None:
		for step in (
			"validate_email_address(email, throw=True)",
			"if not validate_email_address(email): return",
			"if name and utils.validate_email_address(email): return",
			"said = 1 if validate_email_address(email) else 2",
		):
			with self.subTest(step=step):
				self.assertEqual(found(f"{GUEST}def ask(email):\n\t{step}\n"), [(3, typed_texts.ADDRESS)])

	def test_one_that_is_kept_isnt(self) -> None:
		for step in ("email = validate_email_address(email)", "if len(email) > 9: return"):
			with self.subTest(step=step):
				self.assertEqual(found(f"{GUEST}def ask(email):\n\t{step}\n"), [])

	def test_only_visitors_functions_count(self) -> None:
		step = "def ask(email):\n\tvalidate_email_address(email, throw=True)\n"
		for above in ("", "@frappe.whitelist()\n", "@frappe.whitelist(allow_guest=False)\n", "@cached\n"):
			with self.subTest(above=above):
				self.assertEqual(found(f"{above}{step}"), [])


class Command(unittest.TestCase):
	def run_on(self, desk: str, *lines: str) -> tuple[int, str]:
		with tempfile.TemporaryDirectory() as folder:
			for name, text in {"app/desk.py": desk, "app/hooks.py": ""}.items():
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
				status = typed_texts.main(given)
		return status, output.getvalue()

	def test_it_says_how_many_and_stops_the_gate(self) -> None:
		status, said = self.run_on(BAD)
		self.assertEqual(status, 1)
		self.assertTrue(said.endswith("typed texts: 1 found\n"))
		self.assertEqual(self.run_on("TEXT = 1\n"), (0, "typed texts: 0 found\n"))

	def test_a_fork_answers_for_its_own_lines(self) -> None:
		self.assertEqual(self.run_on(BAD, "app/desk.py")[0], 1)
		self.assertEqual(self.run_on(BAD, "app/hooks.py")[0], 0)

	def test_it_needs_a_folder(self) -> None:
		with contextlib.redirect_stdout(io.StringIO()):
			self.assertEqual(typed_texts.main([]), 2)


if __name__ == "__main__":
	unittest.main()
