# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for tools/escaping.py: a bad and a good example of everything it judges. The gate runs them in its lint step,
before it runs the check."""

from __future__ import annotations

import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import escaping
import ratchet

PAGE = "app/www/shop.html"
MODULE = "app/www/shop.py"
WEB = '{% extends "templates/web.html" %}\n'


class Templates(unittest.TestCase):
	def printed(self, text: str) -> list[int]:
		return [finding.line for finding in escaping.template_findings(PAGE, text)]

	def test_a_value_printed_as_it_is_is_found(self) -> None:
		for text in (
			"{{ title }}",
			"{{ doc.customer_name }}",
			'{{ doc.get("name") }}',
			"{{ title | upper }}",
			"{{ note | safe }}",
			"{{ title | e | replace('a', 'b') }}",
			"{{ _(title) }}",
			"{{ title or 'Shop' }}",
			"{{ title if title else 'Shop' }}",
			"{{ 'Hello ' ~ name }}",
			"{{ '%s' % name }}",
			"{{ _('Hello {0}').format(name) }}",
			"{{ _('Hello {name}').format(name=name) }}",
			"{{ unknown() }}",
			"{{ (one or two)() }}",
			"{{ item.index }}",
			"{{ loop.previtem }}",
		):
			with self.subTest(text=text):
				self.assertEqual(self.printed(text), [1])

	def test_text_numbers_and_escaped_values_pass(self) -> None:
		for text in (
			"plain words",
			"{{ title | e }}",
			"{{ title | escape }}",
			"{{ title | upper | e }}",
			"{{ (title or 'Shop') | e }}",
			"{{ words | tojson }}",
			"{{ count | int }}",
			"{{ _('Shop') }}",
			"{{ __('Shop') }}",
			"{{ 'on' if chosen else 'off' }}",
			"{{ 'on' if chosen }}",
			"{{ 'a' ~ 'b' }}",
			"{{ 'a' + 'b' }}",
			"{{ chosen == 1 }}",
			"{{ not chosen }}",
			"{{ _('Hello {0}').format(name | e) }}",
			"{{ frappe.utils.escape_html(name) }}",
			"{{ include_style('shop.css') }}",
			"{{ include_script('shop.js') }}",
			"{% block head %}{{ super() }}{% endblock %}",
			"{% block head %}{% endblock %}{{ self.head() }}",
			"{% for each in rows %}{{ loop.index }}{% endfor %}",
			"{% macro card(name) %}<b>{{ name | e }}</b>{% endmacro %}{{ card(title) }}",
			"{% macro card() %}{{ caller() }}{% endmacro %}",
			"{% from 'app/cards.html' import card, row as line %}{{ card(a) }}{{ line(b) }}",
			"{% import 'app/cards.html' as cards %}{{ cards.card(a) }}",
			"{% raw %}{{ title }}{% endraw %}",
			"{# {{ title }} #}",
		):
			with self.subTest(text=text):
				self.assertEqual(self.printed(text), [])

	def test_a_marker_needs_a_reason_and_covers_its_own_line(self) -> None:
		cleaned = "{# html: cleaned by sanitize_html on save #}"
		self.assertEqual(self.printed(f"{{{{ note }}}} {cleaned}"), [])
		self.assertEqual(self.printed(f"{cleaned}\n{{{{ note }}}}"), [2])
		self.assertEqual(self.printed("{{ note }} {# html: #}"), [1])
		self.assertEqual(self.printed("{{ note }} {# html: ok #}"), [1])

	def test_a_macros_own_body_is_judged(self) -> None:
		self.assertEqual(self.printed("{% macro card(name) %}\n{{ name }}\n{% endmacro %}"), [2])


class Titles(unittest.TestCase):
	def test_which_pages_leave_the_title_to_frappe(self) -> None:
		for text, own in (
			(WEB, False),
			("<h1>Shop</h1>", False),
			("{% extends base %}", False),
			(WEB + "{% block title %}{{ super() }}{% endblock %}", False),
			(WEB + "{% block page_content %}{% endblock %}", False),
			(WEB + "{% block title %}{{ title | e }}{% endblock %}", True),
			('{% extends "app/templates/shop_base.html" %}', True),
			("<html><body></body></html>", True),
		):
			with self.subTest(text=text):
				self.assertIs(escaping.own_title(text), own)

	def test_a_title_frappe_prints_is_fixed_text(self) -> None:
		for line, lines in (
			("context.title = doc.title", [2]),
			('context["title"] = frappe.form_dict.get("title")', [2]),
			("context.title = escape_html(doc.title)", [2]),
			('context.update({"title": doc.title, "note": note})', [2]),
			("context.update(title=doc.title)", [2]),
			('return {"title": doc.title}', [2]),
			('context.title = _("Shop")', []),
			('context.title = "Shop"', []),
			('context.title = _("Shop {0}").format(2)', []),
			("context.note = doc.title", []),
			("context.update(values)", []),
			("other.title = doc.title", []),
			('row["title"] = doc.title', []),
			("title, note = doc.title, doc.note", []),
			("return context", []),
			("return", []),
			("context.title = doc.title  # html: fixed names from our own list", []),
		):
			source = f"def get_context(context):\n\t{line}\n"
			with self.subTest(line=line):
				found = escaping.python_findings(MODULE, source, prints_title=True)
				self.assertEqual([finding.line for finding in found], lines)
				self.assertEqual(escaping.python_findings(MODULE, source, prints_title=False), [])

	def test_which_module_gives_a_page_its_title(self) -> None:
		for page, module in (
			("app/www/my-shop.html", "app/www/my_shop.py"),
			("app/templates/pages/order.html", "app/templates/pages/order.py"),
			("app/sales/doctype/stall/templates/stall.html", "app/sales/doctype/stall/stall.py"),
		):
			self.assertEqual(escaping.page_module(page), module)


class PrintedArguments(unittest.TestCase):
	def found(self, source: str) -> list[str]:
		return [finding.message for finding in escaping.python_findings("app/api.py", source, False)]

	def test_a_message_pages_title(self) -> None:
		bad = ["a page title that is neither fixed text nor escaped"]
		for title, found in (
			("name", bad),
			('f"Hello {name}"', bad),
			("_(name)", bad),
			('"Hello " + name', bad),
			('_("Hello {0}").format(name)', bad),
			("name if name else 'Shop'", bad),
			('"Shop"', []),
			('_("Shop")', []),
			('f"Hello {escape_html(name)}"', []),
			('_("Hello {0}").format(frappe.utils.escape_html(name))', []),
			('_("Yes") if chosen else _("No")', []),
			("escape_html(name)", []),
		):
			for function in ("respond_as_web_page", "redirect_to_message"):
				with self.subTest(title=title, function=function):
					self.assertEqual(self.found(f"frappe.{function}({title}, html)"), found)
					self.assertEqual(self.found(f"frappe.{function}(html=html, title={title})"), found)

	def test_a_links_label(self) -> None:
		bad = ["a link label that is neither fixed text nor escaped"]
		self.assertEqual(self.found('get_link_to_form("Item", code, item_name)'), bad)
		self.assertEqual(self.found('get_link_to_form("Item", code, label=item_name)'), bad)
		self.assertEqual(self.found('get_link_to_form("Item", code, _("Open the Item"))'), [])
		self.assertEqual(self.found('get_link_to_form("Item", code, escape_html(item_name))'), [])
		self.assertEqual(self.found('get_link_to_form("Item", code)'), [])

	def test_a_messages_title(self) -> None:
		bad = ["a message title that is neither fixed text nor escaped"]
		self.assertEqual(self.found("frappe.throw(words, title=name)"), bad)
		self.assertEqual(self.found("frappe.throw(words, frappe.PermissionError, name)"), bad)
		self.assertEqual(self.found("frappe.msgprint(words, name)"), bad)
		self.assertEqual(self.found('frappe.msgprint(words, title=_("Part {0}").format(name))'), bad)
		self.assertEqual(self.found('frappe.throw(words, title=_("Parts"))'), [])
		self.assertEqual(self.found("frappe.throw(words, frappe.PermissionError)"), [])
		self.assertEqual(self.found("frappe.msgprint(name)"), [])

	def test_a_marker_with_a_reason_allows_one(self) -> None:
		self.assertEqual(
			self.found('get_link_to_form("Item", code, name)  # html: our own list of names'), []
		)

	def test_other_calls_are_left_alone(self) -> None:
		self.assertEqual(self.found("respond(name)\n(one or two)(name)\n"), [])


class Records(unittest.TestCase):
	def test_the_templates_a_record_keeps(self) -> None:
		records = [
			{"doctype": "Print Format", "name": "Label", "html": "{{ doc.name }}"},
			{"doctype": "Print Format", "name": "Script", "print_format_type": "JS", "html": "{{ name }}"},
			{"doctype": "Print Format", "name": "Built", "html": None},
			{"doctype": "Email Template", "name": "Hello", "subject": "{{ x }}", "response_html": "{{ y }}"},
			{"doctype": "Custom Field", "name": "Item-x"},
			"not a record",
		]
		kept = list(escaping.record_templates("app/fixtures/all.json", json.dumps(records)))
		self.assertEqual(
			kept,
			[
				("app/fixtures/all.json [Label: html]", "{{ doc.name }}"),
				("app/fixtures/all.json [Hello: response_html]", "{{ y }}"),
			],
		)
		one = json.dumps({"doctype": "Notification", "name": "Told", "message": "{{ doc.name }}"})
		self.assertEqual(len(list(escaping.record_templates("app/x.json", one))), 1)


class Runs(unittest.TestCase):
	FILES = {
		"app/www/shop.html": WEB + "{{ note }}\n",
		"app/www/shop.py": "def get_context(context):\n\tcontext.title = context.doc.name\n",
		"app/www/fine.html": WEB + "{% block title %}{{ title | e }}{% endblock %}",
		"app/www/fine.py": "def get_context(context):\n\tcontext.title = context.doc.name\n",
		"app/templates/includes/drawn.html": "{% if (a) { %}{{ a }}{% } %}",
		"app/fixtures/print_format.json": json.dumps(
			[{"doctype": "Print Format", "name": "Label", "html": "{{ doc.name }}"}]
		),
		"app/fixtures/bad.json": json.dumps(
			[{"doctype": "Notification", "name": "Bad", "message": "{% if %}"}]
		),
		"app/sales/doctype/stall/stall.html": "{{ name }}",
		"app/data/rows.json": "[]",
		"app/tests/test_shop.py": "respond_as_web_page(name, html)\n",
		"app/public/dist/www/built.html": "{{ name }}",
		"tools/www/ours.html": "{{ name }}",
	}

	def run_on(self, folder: str, *more: str, details: str = "") -> tuple[int, list[str]]:
		shown = patch.dict(os.environ, {"SECURITY_DETAILS": details})
		with shown, redirect_stdout(io.StringIO()) as output:
			status = escaping.main([folder, *more])
		return status, output.getvalue().splitlines()

	def repository(self, folder: str, files: dict[str, str]) -> None:
		for name, text in files.items():
			(Path(folder) / name).parent.mkdir(parents=True, exist_ok=True)
			(Path(folder) / name).write_text(text, encoding="utf-8")
		subprocess.run(["git", "-C", folder, "init", "-q"], check=True)
		subprocess.run(["git", "-C", folder, "add", "."], check=True)

	def test_a_run_counts_what_each_file_has_and_fails(self) -> None:
		with tempfile.TemporaryDirectory() as folder:
			self.repository(folder, {**self.FILES, "app/www/shop.html": WEB + "{{ note }}\n{{ name }}\n"})
			status, lines = self.run_on(folder)
		self.assertEqual(status, escaping.EXIT_FOUND)
		self.assertEqual(
			lines,
			[
				"app/fixtures/bad.json: not read, Jinja refuses it",
				"app/templates/includes/drawn.html: not read, Jinja refuses it",
				"app/fixtures/print_format.json: 1 found",
				"app/www/shop.html: 2 found",
				"app/www/shop.py: 1 found",
				ratchet.HOW_TO_SEE,
				"escaping: 4 found",
			],
		)

	def test_a_private_run_lists_each_line(self) -> None:
		with tempfile.TemporaryDirectory() as folder:
			self.repository(folder, self.FILES)
			status, lines = self.run_on(folder, details="1")
		self.assertEqual(status, escaping.EXIT_FOUND)
		bad, drawn, record, page, title, total = lines
		self.assertTrue(
			bad.startswith("app/fixtures/bad.json [Bad: message]:1: not read, Jinja refuses it: ")
		)
		self.assertTrue(drawn.startswith("app/templates/includes/drawn.html:1: not read, Jinja refuses it: "))
		self.assertEqual(
			record,
			"app/fixtures/print_format.json [Label: html]:1: a value printed without | e: {{ doc.name }}",
		)
		self.assertEqual(page, "app/www/shop.html:2: a value printed without | e: {{ note }}")
		self.assertTrue(title.startswith("app/www/shop.py:2: a page title Frappe prints: "))
		self.assertEqual(total, "escaping: 3 found")

	def test_a_private_run_reads_what_isnt_committed_yet(self) -> None:
		with tempfile.TemporaryDirectory() as folder:
			gone, new, ignored = (
				Path(folder) / f"app/www/{name}.html" for name in ("gone", "new", "ignored")
			)
			self.repository(folder, {".gitignore": "ignored.html\n", "app/www/gone.html": "{{ name }}"})
			gone.unlink()
			new.write_text("{{ name }}", encoding="utf-8")
			ignored.write_text("{{ name }}", encoding="utf-8")
			gate, private = self.run_on(folder), self.run_on(folder, details="1")
		self.assertEqual(gate, (0, ["escaping: 0 found"]))
		self.assertEqual(
			private,
			(
				escaping.EXIT_FOUND,
				["app/www/new.html:1: a value printed without | e: {{ name }}", "escaping: 1 found"],
			),
		)

	def test_a_clean_app_passes(self) -> None:
		with tempfile.TemporaryDirectory() as folder:
			self.repository(folder, {"app/www/fine.html": "{{ title | e }}"})
			self.assertEqual(self.run_on(folder), (0, ["escaping: 0 found"]))

	def test_a_fork_answers_for_its_own_lines(self) -> None:
		with tempfile.TemporaryDirectory() as folder:
			self.repository(folder, self.FILES)
			lines = Path(folder) / "lines.json"
			for owned, count in (
				({"app/www/shop.html": [2], "app/www/shop.py": [1]}, 1),
				({"app/fixtures/print_format.json": [1]}, 1),
				({"app/www/shop.html": None, "app/www/shop.py": None}, 2),
				({}, 0),
			):
				lines.write_text(json.dumps({"root": folder, "lines": owned}))
				with self.subTest(owned=owned):
					status, printed = self.run_on(folder, str(lines))
					self.assertEqual(printed[-1], f"escaping: {count} found")
					self.assertEqual(status, escaping.EXIT_FOUND if count else 0)

	def test_a_wrong_call_says_how_it_is_used(self) -> None:
		with redirect_stdout(io.StringIO()) as output:
			self.assertEqual(escaping.main([]), ratchet.EXIT_USAGE)
		self.assertIn("escaping.py <root>", output.getvalue())


if __name__ == "__main__":
	unittest.main()
