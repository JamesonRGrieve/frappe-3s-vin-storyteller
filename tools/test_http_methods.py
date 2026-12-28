# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for tools/http_methods.py: a call that its function refuses is found, whichever way it is written, and one that
fits isn't. The gate runs them in its lint step, before it runs the check."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import http_methods

MODULE = """import frappe
from app.shed import lend

@frappe.whitelist(methods=["GET"])
def read(): ...

@frappe.whitelist(methods=["POST"])
def write(): ...

@frappe.whitelist()
def either(): ...

@frappe.whitelist
def bare(): ...

@cached
def unlisted(): ...

class Stall(Document):
	@frappe.whitelist(methods=["GET"])
	def look_at(self): ...
"""
SHED = """import frappe

@frappe.whitelist(True, False, "GET")
def lend(): ...
"""
READ, WRITE = "app.stall.read", "app.stall.write"


class Case(unittest.TestCase):
	def all_of(self, files: dict[str, str]) -> list[http_methods.Found]:
		return http_methods.findings({"app/stall.py": MODULE, "app/shed.py": SHED, **files})

	def found(self, text: str, path: str = "app/public/js/stall.js") -> list[tuple[str, str]]:
		"""(refused or look, the function) for each finding in this one file."""
		return [
			("refused" if one.is_refused else "look", one.name)
			for one in self.all_of({path: text})
			if one.path.startswith(path)
		]


class Refused(Case):
	def test_a_post_to_a_function_that_only_reads(self) -> None:
		for text in (
			'frappe.xcall("app.stall.read", { a: 1 });',
			'frappe\n\t.xcall("app.stall.read")\n\t.then(show);',
			'frappe.xcall("app.stall.read", {}, "POST");',
			'frappe.xcall("app.stall.read", {}, undefined, { type: "POST" });',
			'frappe.call("app.stall.read", { a: 1 });',
			'frappe.call({ method: "app.stall.read", args: { type: "GET" } });',
			"/** @type {X} */ (frappe.call(/** @type {Y} */ ({ method: 'app.stall.read' })));",
			'const PLACE = "app.stall"; frappe.xcall(`${PLACE}.read`);',
			'const PLACE = "app.stall."; frappe.xcall(PLACE + "read");',
			'fetch("/api/method/app.stall.read", { method: "POST", body });',
			'call("app.stall.read", { a: 1 });',
			'createResource({ url: "app.stall.read", auto: true });',
		):
			with self.subTest(text=text):
				self.assertEqual(self.found(text), [("refused", READ)])

	def test_a_wrapper_is_known_by_its_name(self) -> None:
		through = "answers GET, asked with POST, through ask()"
		for wrapper in (
			"function ask(method, args) {\n\treturn frappe.xcall(method, args);\n}\n",
			"const ask = (method) => frappe.xcall(method);\n",
			"const ask = async (method) => {\n\treturn frappe.xcall(`${method}`);\n};\n",
			"class Page {\n\task(method) {\n\t\treturn frappe.xcall(method);\n\t}\n}\n",
		):
			with self.subTest(wrapper=wrapper):
				(one,) = self.all_of({"app/public/js/stall.js": f'{wrapper}ask("app.stall.read");'})
				self.assertEqual((one.is_refused, one.said), (True, through))
		page = "<script>\nfunction ask(method) { return frappe.xcall(method); }\n</script>"
		shown = {
			"app/templates/ask.html": page,
			"app/www/stall.html": '<script>ask("app.stall.read");</script>',
		}
		(one,) = self.all_of(shown)
		self.assertEqual((one.path, one.line, one.said), ("app/www/stall.html", 1, through))

	def test_a_wrapper_that_takes_an_object(self) -> None:
		wrapper = "function ask({ method, args }) {\n\treturn frappe.xcall(method, args);\n}\n"
		self.assertEqual(self.found(f'{wrapper}ask({{ method: "app.stall.read" }});'), [("refused", READ)])
		self.assertEqual(self.found(f'{wrapper}ask({{ method: "app.stall.write" }});'), [])

	def test_one_of_two_functions(self) -> None:
		self.assertEqual(
			self.found('frappe.xcall(a ? "app.stall.read" : "app.stall.write");'), [("refused", READ)]
		)

	def test_a_function_that_the_module_takes_over(self) -> None:
		self.assertEqual(self.found('frappe.xcall("app.stall.lend");'), [("refused", "app.stall.lend")])

	def test_a_function_of_a_record(self) -> None:
		self.assertEqual(self.found('frm.call("look_at");'), [("refused", "look_at")])

	def test_a_get_to_a_function_that_only_writes(self) -> None:
		for text in (
			'frappe.xcall("app.stall.write", {}, "GET");',
			'frappe.call({ method: "app.stall.write", type: "GET" });',
			'fetch("/api/method/app.stall.write?a=1");',
			"window.open(`/api/method/app.stall.write?name=${name}`);",
		):
			with self.subTest(text=text):
				self.assertEqual(self.found(text), [("refused", WRITE)])

	def test_pages_vue_files_and_scripts_kept_in_records(self) -> None:
		call = 'frappe.xcall("app.stall.read");'
		block = json.dumps([{"doctype": "Custom HTML Block", "name": "Stall", "script": call}], indent=1)
		for path, text in (
			("app/www/stall.html", f"<p>\n<script>\n{call}\n</script>"),
			("frontend/src/Stall.vue", f'<script setup lang="ts">\n{call}\n</script>'),
			("app/fixtures/custom_html_block.json", block),
		):
			with self.subTest(path=path):
				self.assertEqual(self.found(text, path), [("refused", READ)])
		link = '<a href="/api/method/app.stall.write?a=1">'
		self.assertEqual(self.found(link, "app/www/stall.html"), [("refused", WRITE)])
		self.assertEqual(self.found("{", "app/broken.json"), [])

	def test_the_line_is_the_calls(self) -> None:
		text = '// frappe.xcall("app.stall.read")\n/*\n*/\nfrappe.xcall("app.stall.read");\n'
		(one,) = self.all_of({"app/public/js/stall.js": text})
		self.assertEqual(one.line, 4)


class Fits(Case):
	def test_calls_that_are_answered(self) -> None:
		for text in (
			'frappe.xcall("app.stall.read", {}, "GET");',
			'frappe.call({ method: "app.stall.read", args: { a: 1 }, type: "GET" });',
			'frappe.xcall("app.stall.write"); frappe.xcall("app.stall.either"); frappe.xcall("app.stall.bare");',
			'fetch("/api/method/app.stall.read?a=1", { headers });',
			'fetch("/api/method/app.stall.write", { method: "POST" });',
			'frappe.xcall("other.stall.read"); frappe.xcall("app.stall.unlisted");',
			'// frappe.xcall("app.stall.read")',
			'function got(method) { return frappe.call({ method, type: "GET" }); }\ngot("app.stall.read");',
			'const address = "/api/method/app.stall.read"; fetch(address);',
			'const pattern = /["\\/]/; const half = a / 2; frappe.xcall("app.stall.write");',
			'const odd = /[/"]\\//; frappe.xcall("app.stall.write");',
			'const said = "a\\"b"; const open = "a\n; frappe.xcall("app.stall.write");',
			'frm.set_query("a", () => ({ query: "app.stall.read" }));',
			"frappe.call({ args: {} }); frappe.call();",
			"/* never closed",
			"// the last line",
		):
			with self.subTest(text=text):
				self.assertEqual(self.found(text), [])

	def test_frappe_asks_number_cards_and_charts_with_query(self) -> None:
		def card(name: str) -> str:
			return json.dumps({"doctype": "Number Card", "name": "Stalls", "method": name})

		self.assertEqual(self.found(card(READ), "app/card.json"), [])
		self.assertEqual(self.found(card(WRITE), "app/card.json"), [("refused", WRITE)])
		chart = 'frappe.dashboards.chart_sources["Stalls"] = { method: "app.stall.%s", filters: [] };'
		self.assertEqual(self.found(chart % "read"), [])
		self.assertEqual(self.found(chart % "write"), [("refused", WRITE)])

	def test_a_form_that_posts(self) -> None:
		form = '<form method="post" action="/api/method/app.stall.write">'
		self.assertEqual(self.found(form, "app/www/stall.html"), [])

	def test_names_that_the_server_runs_itself(self) -> None:
		for text in ('frappe.enqueue("app.stall.write")', 'frappe.get_attr("app.stall.read")()'):
			with self.subTest(text=text):
				self.assertEqual(self.found(text, "app/jobs.py"), [])
		self.assertEqual(self.found('told = ["app.stall.write"]', "app/hooks.py"), [])


class Look(Case):
	def test_what_cannot_be_matched_is_for_a_person(self) -> None:
		either = (
			"function ask(method, post) {\n"
			"\treturn fetch(`/api/method/${method}`, { method: post ? 'POST' : 'GET' });\n}\n"
		)
		for text, name in (
			("frappe.xcall(`app.stall.${what}`);", "app.stall.…"),
			(f'{either}ask("app.stall.write", true);', WRITE),
			('elsewhere("app.stall.read");', READ),
			('fetch("/api/method/app.stall.write", options);', WRITE),
			('frappe.call({ method: "app.stall.write", type: how });', WRITE),
		):
			with self.subTest(text=text):
				self.assertEqual(self.found(text), [("look", name)])

	def test_a_name_that_says_too_little_is_nobodys(self) -> None:
		self.assertEqual(self.found("frappe.xcall(`a${what}`); frappe.xcall(what);"), [])

	def test_a_name_that_the_server_hands_to_a_page(self) -> None:
		look = [("look", READ)]
		self.assertEqual(self.found('context.method = "app.stall.read"', "app/www/stall.py"), look)
		self.assertEqual(self.found('<form data-send="app.stall.read">', "app/www/stall.html"), look)
		self.assertEqual(
			self.found('<!-- app.stall.read --> {# "app.stall.read" #}', "app/www/stall.html"), []
		)
		address = 'context.link = "/api/method/app.stall.write"'
		self.assertEqual(self.found(address, "app/www/stall.py"), [("look", WRITE)])

	def test_an_override_is_listed(self) -> None:
		for kind in ("", ": dict[str, str]"):
			hooks = f'override_whitelisted_methods{kind} = {{"frappe.a": "app.stall.write", "erpnext.a": "b.c", **more}}'
			with self.subTest(kind=kind):
				self.assertEqual(
					[(one.is_refused, one.name, one.said) for one in self.all_of({"app/hooks.py": hooks})],
					[
						(False, "frappe.a", "app.stall.write answers in its place, and answers POST"),
						(False, "erpnext.a", "b.c answers in its place, and isn't read here"),
						(False, "**", "more answers in its place, and isn't read here"),
					],
				)

	def test_methods_that_are_no_plain_text_are_named(self) -> None:
		(one,) = self.all_of({"app/odd.py": "@frappe.whitelist(methods=WAYS)\ndef odd(): ...\n"})
		self.assertEqual((one.is_refused, one.line, one.said), (False, 2, "its methods aren't plain text"))


class Command(unittest.TestCase):
	def run_on(self, script: str, owned: str = "") -> tuple[int, str]:
		files = {
			"app/stall.py": MODULE,
			"app/public/js/stall.js": script,
			"app/tests/stall.js": 'frappe.xcall("app.stall.read");',
		}
		with tempfile.TemporaryDirectory() as folder:
			for name, text in files.items():
				(Path(folder) / name).parent.mkdir(parents=True, exist_ok=True)
				(Path(folder) / name).write_text(text, encoding="utf-8")
			subprocess.run(["git", "-C", folder, "init", "-q"], check=True)
			subprocess.run(["git", "-C", folder, "add", "."], check=True)
			given = [folder]
			if owned:
				(Path(folder) / "fork.json").write_text(json.dumps({"root": folder, "lines": {owned: None}}))
				given.append(f"{folder}/fork.json")
			with contextlib.redirect_stdout(io.StringIO()) as output:
				status = http_methods.main(given)
		return status, output.getvalue()

	def test_only_a_refused_call_stops_the_gate(self) -> None:
		status, said = self.run_on('frappe.xcall("app.stall.read");')
		self.assertEqual(status, 1)
		self.assertTrue(said.endswith("http methods: 1 found\n"))
		status, said = self.run_on('elsewhere("app.stall.read");')
		self.assertEqual(status, 0)
		self.assertTrue(said.endswith("to look at: 1\nhttp methods: 0 found\n"))

	def test_a_fork_answers_for_its_own_calls(self) -> None:
		script = 'frappe.xcall("app.stall.read");'
		self.assertEqual(self.run_on(script, "app/public/js/stall.js")[0], 1)
		self.assertEqual(self.run_on(script, "app/stall.py")[0], 0)

	def test_it_needs_a_folder(self) -> None:
		with contextlib.redirect_stdout(io.StringIO()):
			self.assertEqual(http_methods.main([]), 2)


if __name__ == "__main__":
	unittest.main()
