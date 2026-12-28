# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for tools/web_types.py: a bad and a good example of everything it judges. The gate runs them in its lint step,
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
import web_types

FUTURE = "from __future__ import annotations\n"
HIDDEN = "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n\tfrom shop.stall import Stall\n"
WEB = "@frappe.whitelist()\n"
IN_A_CLASS = """class Shop:
	if TYPE_CHECKING:
		from frappe.types import DF

	@frappe.whitelist()
	def add(self, day: DF.Date): ...
"""


class Modules(unittest.TestCase):
	def messages(self, text: str) -> list[str]:
		return [finding.message for finding in web_types.module_findings("app/api.py", text)]

	def test_types_frappe_cannot_read_are_found(self) -> None:
		for text, message in (
			(FUTURE + WEB + "def add(count: int) -> None: ...\n", web_types.FUTURE),
			(FUTURE + "@frappe.whitelist\nasync def add(count: int): ...\n", web_types.FUTURE),
			(FUTURE + "class Stall:\n\t@whitelist()\n\tdef add(self, count: int): ...\n", web_types.FUTURE),
			(WEB + "def add(count: 'int'): ...\n", web_types.QUOTED),
			(WEB + "def add(*, count: list['int']): ...\n", web_types.QUOTED),
			(HIDDEN + WEB + "def add(stall: Stall): ...\n", web_types.UNKNOWN),
			(HIDDEN + WEB + "def add(stall: list[Stall] | None): ...\n", web_types.UNKNOWN),
			(HIDDEN + WEB + "def add(count: int) -> Stall: ...\n", web_types.UNKNOWN),
			(HIDDEN + WEB + "def add(*stalls: Stall, **more: int): ...\n", web_types.UNKNOWN),
			(HIDDEN + WEB + "def add(stall: Annotated[Stall, 'note']): ...\n", web_types.UNKNOWN),
			(IN_A_CLASS, web_types.UNKNOWN),
			(
				"if typing.TYPE_CHECKING:\n\timport stall.kinds\n" + WEB + "def add(one: stall.Stall): ...\n",
				web_types.UNKNOWN,
			),
		):
			with self.subTest(text=text):
				self.assertEqual(self.messages(text), [message])

	def test_types_frappe_can_read_pass(self) -> None:
		for text in (
			WEB + "def add(count: int, note: str | None = None) -> dict[str, int]: ...\n",
			WEB + "def add(count, /, *rest): ...\n",
			WEB + "def add(kind: Literal['Letter', 'Email']): ...\n",
			WEB + "def add(count: Annotated[int, 'how many']): ...\n",
			FUTURE + "def add(count: int): ...\n",
			"from __future__ import generator_stop\n" + WEB + "def add(count: int): ...\n",
			HIDDEN + "def add(stall: Stall): ...\n",
			HIDDEN + WEB + "def add(name: str):\n\tstall = cast('Stall', name)\n",
			HIDDEN + "else:\n\tStall = object\n" + WEB + "def add(stall: Stall): ...\n",
			HIDDEN + "try:\n\tpass\nexcept OSError:\n\tStall = int\n" + WEB + "def add(stall: Stall): ...\n",
			HIDDEN + "type Stall = dict[str, int]\n" + WEB + "def add(stall: Stall): ...\n",
			HIDDEN + "Stall: type = int\na.b = 1\n" + WEB + "def add(stall: Stall): ...\n",
			HIDDEN + "class Stall: ...\n" + WEB + "def add(stall: Stall): ...\n",
		):
			with self.subTest(text=text):
				self.assertEqual(self.messages(text), [])


class Addresses(unittest.TestCase):
	"""An argument in the address of a function that takes only POST."""

	POST = '@frappe.whitelist(allow_guest=True, methods=["POST"])\n'
	TAKE = POST + "def take(stall: str, note: str = ''): ...\n"
	LINK = "link = f'/api/method/app.api.take?stall={name}'\n"
	READS = "def by_address(function):\n\treturn frappe.request.args['stall']\n"

	def found(self, *modules: str) -> list[str]:
		texts = {f"app/part_{number}.py": text for number, text in enumerate(modules)}
		return [finding.source for finding in web_types.address_findings(texts)]

	def test_an_argument_in_the_functions_address_is_found(self) -> None:
		for address in (
			self.LINK,
			"link = '/api/method/app.api.take?stall=1'\n",
			"link = f'{site}/api/method/app.api.take?day=1&stall={name}'\n",
			"link = '/api/method/app.api.take?' + urlencode({'stall': name, **more})\n",
			"METHOD: str = 'app.api.take'\nlink = f'/api/method/{METHOD}?{urlencode({'stall': name})}'\n",
			"APP = 'app'\nMETHOD = f'{APP}.api.'\nlink = '/api/method/' + METHOD + 'take?stall=' + name\n",
			"link = f'/api/method/{paths.METHOD}?stall={name}'\n",
			"link = f'/api/method/app.api.{action.lower()}?stall={name}'\n",
		):
			with self.subTest(address=address):
				self.assertEqual(self.found(self.TAKE, address), ["take: stall"])

	def test_another_address_passes(self) -> None:
		for address in (
			"link = f'/stall?stall={name}'\n",
			"link = get_url(f'/stall?{urlencode({'stall': name})}')\n",
			"link = f'{base}?stall={name}'\n",
			"link = f'/api/method/app.api.show?stall={name}'\n",
			"link = f'/api/method/app.api.take?day={day}'\n",
			"link = '/api/method/app.api.take?' + urlencode(form) + urlencode()\n",
			"link = '/api/method/app.api.take'\n",
			"total = 1 + 2\n",
		):
			with self.subTest(address=address):
				self.assertEqual(self.found(self.TAKE, address), [])

	def test_a_name_from_another_module_is_followed_when_it_has_one_meaning(self) -> None:
		link = "link = f'/api/method/{paths.METHOD}?stall={name}'\n"
		show, take = "METHOD = 'app.api.show'\n", "METHOD = 'app.api.take'\n"
		self.assertEqual(self.found(self.TAKE, link, show), [])
		self.assertEqual(self.found(self.TAKE, link, show, show), [])
		self.assertEqual(self.found(self.TAKE, link, show, take), ["take: stall"])
		self.assertEqual(self.found(self.TAKE, show + link, take), [])

	def test_only_a_function_for_guests_that_takes_nothing_but_post_counts(self) -> None:
		for decorator in (
			"@frappe.whitelist\n",
			"@frappe.whitelist(methods=['POST'])\n",
			"@frappe.whitelist(allow_guest=False, methods=['POST'])\n",
			"@frappe.whitelist(allow_guest=True)\n",
			"@frappe.whitelist(allow_guest=True, methods=['GET', 'POST'])\n",
		):
			with self.subTest(decorator=decorator):
				self.assertEqual(self.found(self.LINK + decorator + "def take(stall: str): ...\n"), [])
		decorator = "@limit()\n@frappe.whitelist(allow_guest=1, methods=('POST',))\n"
		self.assertEqual(
			self.found(self.LINK + decorator + "async def take(*, stall): ...\n"), ["take: stall"]
		)

	def test_a_function_that_reads_the_address_itself_passes(self) -> None:
		own = self.POST + "def take(stall=''):\n\treturn request.args\n"
		self.assertEqual(self.found(self.LINK + own), [])
		self.assertEqual(self.found(self.LINK + "@by_address\n" + self.TAKE, self.READS), [])
		self.assertEqual(self.found(self.LINK + "@kept.by_address('stall')\n" + self.TAKE, self.READS), [])
		silent = self.READS.replace("request.args", "form_dict")
		self.assertEqual(self.found(self.LINK + "@by_address\n" + self.TAKE, silent), ["take: stall"])

	def test_a_reason_above_the_function_passes(self) -> None:
		reason = "# address: the page posts a form here\n"
		self.assertEqual(self.found(self.LINK + reason + self.TAKE), [])
		self.assertEqual(self.found(reason + self.TAKE + self.LINK), [])
		self.assertEqual(self.found(self.LINK + "# address: fine\n" + self.TAKE), ["take: stall"])


class Screens(unittest.TestCase):
	"""What a screen calls has to be there."""

	MODULES = {
		"app/hooks.py": "",
		"app/stall.py": "from app.sale import sell\n" + WEB + "def add(): ...\ndef own(): ...\n",
		"app/shed.py": "@app_whitelist()\ndef ask(): ...\n",
		"app/desk/__init__.py": WEB + "async def move(): ...\n",
	}

	def found(self, line: str, path: str = "app/public/js/stall.js") -> list[str]:
		findings = web_types.screen_findings(self.MODULES, {path: f"//\n{line}\n"})
		self.assertEqual({(finding.path, finding.line) for finding in findings} - {(path, 2)}, set())
		return [finding.source for finding in findings]

	def test_a_call_that_nobody_answers_is_found(self) -> None:
		for line, name in (
			('frappe.xcall("app.stall.ad")', "app.stall.ad"),
			("frappe.call({ method: 'app.stall.own' })", "app.stall.own"),
			('fetch("/api/method/app.stal.add?x=1")', "app.stal.add"),
			("call(`app.desk.gone`)", "app.desk.gone"),
		):
			with self.subTest(line=line):
				self.assertEqual(self.found(line), [name])
		self.assertEqual(self.found(' "method": "app.stall.gone",', "app/card.json"), ["app.stall.gone"])

	def test_a_call_that_is_answered_passes(self) -> None:
		for line in (
			'frappe.xcall("app.stall.add"); call("app.desk.move"); call("app.shed.ask")',
			'frappe.xcall("app.stall.sell")',  # taken over from another module
			'const base = "app.stall"; frappe.xcall(`${base}.add`)',
			'frappe.xcall("other.stall.gone")',  # another app's
			"{{ include_style('app.bundle.css') }}",
			'frappe.xcall("app.stall." + name)',
		):
			with self.subTest(line=line):
				self.assertEqual(self.found(line), [])
		self.assertEqual(self.found(' "note": "app.stall.gone",', "app/card.json"), [])

	def test_a_name_that_is_no_call_passes(self) -> None:
		for line in (
			"start(); // asks app.stall, see `app.stall.gone`",
			"/* `app.stall.gone`\n * 'app.stall.gone' */",
			"<!-- 'app.stall.gone' -->",
			'const event = "app.sold";',
			'frappe.provide("app.form");',
			"// frappe.provide('app.form') is in form.js",
			'/** Made by `frappe.provide("app.form")`. */',
			'frappe.provide("app.stall.gone")',
			'frappe.provide(\n\t"app.form"\n);',
		):
			with self.subTest(line=line):
				self.assertEqual(self.found(line), [])

	def test_a_call_is_found_beside_a_shared_object_of_the_same_name(self) -> None:
		for line in (
			'frappe.provide("app.stall.gone"); frappe.xcall("app.stall.gone");',
			'frappe.xcall("app.stall.gone"); // not frappe.provide("app.stall.gone")',
			'open("https://example.com/"); frappe.xcall("app.stall.gone");',
			"<p>Don't</p> <!-- a --> <a href='/api/method/app.stall.gone'>",
		):
			with self.subTest(line=line):
				self.assertEqual(self.found(line), ["app.stall.gone"])
		text = 'frappe.provide(\n\t"app.form"\n);\n/*\n*/ frappe.xcall("app.form.gone");\n'
		findings = web_types.screen_findings(self.MODULES, {"app/public/js/stall.js": text})
		self.assertEqual([(finding.line, finding.source) for finding in findings], [(5, "app.form.gone")])


class Runs(unittest.TestCase):
	FILES = {
		"app/api.py": FUTURE + WEB + "def add(count: int): ...\n" + WEB + "def take(count: int): ...\n",
		"app/fine.py": WEB + "def add(count: int): ...\n",
		"app/tests/test_api.py": FUTURE + WEB + "def add(count: int): ...\n",
		"app/notes.txt": "words",
	}

	def run_on(self, *arguments: str, details: str = "") -> tuple[int, list[str]]:
		shown = patch.dict(os.environ, {"SECURITY_DETAILS": details})
		with shown, redirect_stdout(io.StringIO()) as output:
			status = web_types.main([*arguments])
		return status, output.getvalue().splitlines()

	def repository(self, folder: str, files: dict[str, str]) -> None:
		for name, text in files.items():
			(Path(folder) / name).parent.mkdir(parents=True, exist_ok=True)
			(Path(folder) / name).write_text(text, encoding="utf-8")
		subprocess.run(["git", "-C", folder, "init", "-q"], check=True)
		subprocess.run(["git", "-C", folder, "add", "."], check=True)

	def test_a_run_counts_and_a_private_one_names_the_functions(self) -> None:
		with tempfile.TemporaryDirectory() as folder:
			self.repository(folder, self.FILES)
			counted = self.run_on(folder)
			_status, listed = self.run_on(folder, details="1")
		lines = ["app/api.py: 2 found", ratchet.HOW_TO_SEE, "web types: 2 found"]
		self.assertEqual(counted, (escaping.EXIT_FOUND, lines))
		self.assertEqual(listed[0], f"app/api.py:3: {web_types.FUTURE}: add")

	def test_a_run_reads_the_screens_too(self) -> None:
		screen = {"app/hooks.py": "", "app/public/js/stall.js": 'frappe.xcall("app.stall.gone");\n'}
		with tempfile.TemporaryDirectory() as folder:
			self.repository(folder, screen)
			_status, listed = self.run_on(folder, details="1")
		self.assertEqual(listed[0], f"app/public/js/stall.js:1: {web_types.CALLED}: app.stall.gone")

	def test_a_record_type_names_who_may_read_it(self) -> None:
		stall: dict[str, object] = {"doctype": "DocType", "name": "Stall"}
		fine: list[object] = [
			{**stall, "permissions": [{"role": "Sales User", "read": 1}]},
			{**stall, "permissions": [], "istable": 1},
			{"doctype": "Report", "name": "Stalls", "ref_doctype": "DocType"},
			[stall],
		]
		for record in fine:
			with self.subTest(record=record):
				self.assertEqual(web_types.readers_findings({"app/stall.json": json.dumps(record)}), [])
		self.assertEqual(web_types.readers_findings({"app/stall.js": '"DocType"'}), [])
		bad: list[tuple[object, int]] = [(stall, 1), ({**stall, "permissions": []}, 4)]
		for record, line in bad:
			with self.subTest(record=record):
				found = web_types.readers_findings({"app/stall.json": json.dumps(record, indent=1)})
				self.assertEqual([(one.line, one.message) for one in found], [(line, web_types.READERS)])

	def test_a_clean_app_passes(self) -> None:
		with tempfile.TemporaryDirectory() as folder:
			self.repository(folder, {"app/fine.py": self.FILES["app/fine.py"]})
			self.assertEqual(self.run_on(folder), (0, ["web types: 0 found"]))

	def test_a_fork_answers_for_its_own_functions(self) -> None:
		with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as other:
			self.repository(folder, self.FILES)
			fork = Path(other) / "fork.json"
			fork.write_text(json.dumps({"root": folder, "lines": {"app/api.py": [5]}}), encoding="utf-8")
			status, lines = self.run_on(folder, str(fork))
		self.assertEqual((status, lines[0]), (escaping.EXIT_FOUND, "app/api.py: 1 found"))

	def test_no_folder_says_how_to_use_it(self) -> None:
		self.assertEqual(self.run_on()[0], ratchet.EXIT_USAGE)


if __name__ == "__main__":
	unittest.main()
