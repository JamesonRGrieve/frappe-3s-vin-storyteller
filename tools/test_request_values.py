# SPDX-License-Identifier: AGPL-3.0-or-later
"""request_values.py: what a page may do with a value from the request."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import request_values

WWW = "shop/www/order.py"
READ = (
	"def serve():\n\treturn page()\ndef page():\n\treturn find(form_dict.key)\n"
	"def other():\n\treturn form_dict.key\n"
)


def lines(text: str, path: str = WWW, hooks: str = "") -> list[int]:
	found = request_values.findings({"shop/hooks.py": hooks, path: text})
	return [finding.line for finding in found if finding.path == path]


class TestRequestValues(unittest.TestCase):
	def test_a_value_as_it_was_sent(self) -> None:
		for code in (
			'name = frappe.form_dict.get("order")',
			'name = frappe.form_dict.get("order") or ""',
			'find(cast("str", frappe.form_dict.key))',
			'find(frappe.local.form_dict["key"])',
			'find(form_dict.pop("key", None))',
			'sent = frappe.form_dict\nfind(sent.get("key"))',
			'sent = cast("dict[str, str]", frappe.form_dict)\nfind(sent["key"])',
			"sent = frappe._dict(frappe.form_dict or {})\nfind(sent.key)",
			"if frappe.form_dict.key == stored: pass",
			"str(find(frappe.form_dict.key))",
			'name = frappe.form_dict.key if ready else ""',
		):
			with self.subTest(code=code):
				self.assertEqual(lines(f"import frappe\n{code}\n"), [2 + code.count("\n")])

	def test_text_a_number_or_only_looked_at(self) -> None:
		for code in (
			'name = str(frappe.form_dict.get("order") or "")',
			'name = str(cast("object", frappe.form_dict.order))',
			'page = cint(frappe.form_dict.get("page"))',
			'shown = frappe.form_dict.get("embed") == "1"',
			'shown = frappe.form_dict.get("show") in ("all", "open")',
			"if frappe.form_dict.key and ready: pass",
			"if not frappe.form_dict.key: pass",
			'shown = "a" if frappe.form_dict.key else "b"',
			'said = f"{frappe.form_dict.key}"',
			'frappe.form_dict.pop("key", None)',
			'frappe.form_dict.key = "a"',
			'frappe.form_dict.update({"key": "a"})',
			"for name, value in frappe.form_dict.items(): pass",
			'there = "key" in frappe.form_dict',
			"text = isinstance(frappe.form_dict.key, str)",
		):
			with self.subTest(code=code):
				self.assertEqual(lines(f"import frappe\n{code}\n"), [])

	def test_only_pages(self) -> None:
		self.assertEqual(lines(READ, "shop/templates/pages/order.py"), [4, 6])
		self.assertEqual(lines(READ, "shop/site.py"), [])
		hook = 'public_site_pages: list[object] = [{"paths": ["/order"], "serve": "shop.site.serve"}]'
		self.assertEqual(lines(READ, "shop/site.py", hook), [4])
		self.assertEqual(lines(READ, "shop/site/__init__.py", hook.replace(": list[object]", "")), [4])
		self.assertEqual(lines(READ, "shop/elsewhere.py", hook), [])

	def run_on(self, code: str, *lines: str) -> tuple[int, str]:
		"""The check as the gate runs it, on an app with this one page."""
		with tempfile.TemporaryDirectory() as folder:
			page = Path(folder) / WWW
			page.parent.mkdir(parents=True)
			page.write_text(code)
			subprocess.run(["git", "-C", folder, "init", "-q"], check=True)
			subprocess.run(["git", "-C", folder, "add", "."], check=True)
			given = [folder]
			if lines:
				fork = {"root": folder, "lines": {lines[0]: None}}
				(Path(folder) / "fork.json").write_text(json.dumps(fork))
				given.append(f"{folder}/fork.json")
			with contextlib.redirect_stdout(io.StringIO()) as output:
				status = request_values.main(given)
		return status, output.getvalue()

	def test_its_last_line_is_the_number(self) -> None:
		status, said = self.run_on("name = form_dict.key\n")
		self.assertEqual(status, 1)
		self.assertTrue(said.endswith("values of the request: 1 found\n"))
		self.assertEqual(self.run_on("name = str(form_dict.key)\n"), (0, "values of the request: 0 found\n"))

	def test_a_fork_answers_for_its_own_pages(self) -> None:
		self.assertEqual(self.run_on("name = form_dict.key\n", WWW)[0], 1)
		self.assertEqual(self.run_on("name = form_dict.key\n", "shop/hooks.py")[0], 0)

	def test_it_needs_a_folder(self) -> None:
		with contextlib.redirect_stdout(io.StringIO()):
			self.assertEqual(request_values.main([]), 2)


if __name__ == "__main__":
	unittest.main()
