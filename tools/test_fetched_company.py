# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for tools/fetched_company.py: a bad and a good example of everything it judges. The gate runs them in its
lint step, before it runs the check."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import fetched_company

ASKED = 'has_permission = {"Delivery Slot": "zephyrex_core.companies.has_permission"}\n'
WAY = 'zc_company_paths = {"Delivery Slot": "order"}\n'
CORE = "from zephyrex_core import companies\n"
AT = "app/app/doctype/delivery_slot/delivery_slot"


def record(source: str = "order.company", kind: str = "DocType", **more: object) -> str:
	company = {
		"fieldname": "company",
		"fieldtype": "Link",
		"options": "Company",
		"fetch_from": source,
		**more,
	}
	title = {"fieldname": "title", "fieldtype": "Data", "fetch_from": "order.title"}
	return json.dumps({"doctype": kind, "name": "Delivery Slot", "fields": [title, company]}, indent=1)


class FetchedCompany(unittest.TestCase):
	def found(self, hooks: str = "", module: str = "", text: str = "", **more: str) -> list[str]:
		texts = {"app/hooks.py": hooks, f"{AT}.py": module}
		texts |= {f"app/{name}.py": source for name, source in more.items()}
		return [one.source for one in fetched_company.findings(texts, {f"{AT}.json": text or record()})]

	def test_a_company_nobody_asks_for_is_found(self) -> None:
		for hooks in (
			"",
			WAY,
			ASKED,
			f'{ASKED}zc_company_paths = {{"Delivery Slot": "driver"}}\n',
			f'{ASKED}zc_company_paths = {{"Another Type": "order"}}\n',
			f"{ASKED}zc_company_paths = make()\n",
			f'{ASKED}another_hook = {{"Delivery Slot": "order"}}\n',
		):
			with self.subTest(hooks=hooks):
				self.assertEqual(self.found(hooks), ["Delivery Slot, company"])

	def test_a_way_over_the_link_is_enough(self) -> None:
		for way in ('"order"', '"order.project"', '["driver", "order"]', '["order:Sales Order"]', "ORDER"):
			with self.subTest(way=way):
				paths = f'from app.names import ORDER\nzc_company_paths = {{"Delivery Slot": {way}}}\n'
				self.assertEqual(self.found(ASKED + paths, names='ORDER = "order"\n'), [])
		every = 'has_permission = dict.fromkeys(TYPES, "zephyrex_core.companies.has_permission")\n'
		self.assertEqual(self.found(every + WAY), [])

	def test_a_module_that_asks_core_is_enough(self) -> None:
		for module, found in (
			(f"{CORE}def validate(self):\n\tcompanies.settle(self)\n", []),
			("from zephyrex_core.companies import settle\ndef validate(self):\n\tsettle(self)\n", []),
			(f"{CORE}def validate(self):\n\tcompanies.require_record('Order', self.order)\n", []),
			("# fetched company: orders.py asks for the order at every save\n", []),
			("# fetched company:\n", ["Delivery Slot, company"]),
			(
				"from app import companies\ndef validate(self):\n\tcompanies.settle(self)\n",
				["Delivery Slot, company"],
			),
			("def settle(doc): ...\ndef validate(self):\n\tsettle(self)\n", ["Delivery Slot, company"]),
		):
			with self.subTest(module=module):
				self.assertEqual(self.found(module=module), found)

	def test_other_fields_and_records_are_left_out(self) -> None:
		for text in (
			record(""),
			record(options="Customer"),
			record(kind="Report"),
			record().replace('"name"', '"istable": 1, "name"', 1),
			'[{"fetch_from": "order.company"}]',
		):
			with self.subTest(text=text):
				self.assertEqual(self.found(text=text), [])

	def test_it_names_the_line(self) -> None:
		(one,) = fetched_company.findings({}, {f"{AT}.json": record()})
		self.assertIn("order.company", record().splitlines()[one.line - 1])
		(one,) = fetched_company.findings({}, {f"{AT}.json": record().replace("order.c", "order\\u002ec")})
		self.assertEqual(one.line, 1)


class Command(unittest.TestCase):
	def run_on(self, hooks: str, *lines: str) -> tuple[int, str]:
		with tempfile.TemporaryDirectory() as folder:
			for name, text in {"app/hooks.py": hooks, f"{AT}.py": "", f"{AT}.json": record()}.items():
				(Path(folder) / name).parent.mkdir(parents=True, exist_ok=True)
				(Path(folder) / name).write_text(text, encoding="utf-8")
			subprocess.run(["git", "-C", folder, "init", "-q"], check=True)
			subprocess.run(["git", "-C", folder, "add", "."], check=True)
			given = [folder]
			if lines:
				(Path(folder) / "fork.json").write_text(
					json.dumps({"root": folder, "lines": {lines[0]: None}})
				)
				given.append(f"{folder}/fork.json")
			with contextlib.redirect_stdout(io.StringIO()) as output:
				status = fetched_company.main(given)
		return status, output.getvalue()

	def test_it_says_how_many_and_stops_the_gate(self) -> None:
		status, said = self.run_on("")
		self.assertEqual(status, 1)
		self.assertTrue(said.endswith("fetched companies: 1 found\n"))
		self.assertEqual(self.run_on(ASKED + WAY), (0, "fetched companies: 0 found\n"))

	def test_a_fork_answers_for_its_own_fields(self) -> None:
		self.assertEqual(self.run_on("", f"{AT}.json")[0], 1)
		self.assertEqual(self.run_on("", "app/hooks.py")[0], 0)

	def test_it_needs_a_folder(self) -> None:
		with contextlib.redirect_stdout(io.StringIO()):
			self.assertEqual(fetched_company.main([]), 2)


if __name__ == "__main__":
	unittest.main()
