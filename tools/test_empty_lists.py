# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for tools/empty_lists.py: a bad and a good example of everything it judges. The gate runs them in its
lint step, before it runs the check."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import empty_lists

TASK = json.dumps(
	{
		"doctype": "DocType",
		"name": "Task",
		"fields": [
			{"fieldname": "order", "fieldtype": "Link"},
			{"fieldname": "status", "fieldtype": "Select", "reqd": 1},
			{"fieldname": "hours", "fieldtype": "Float"},
			{"fieldname": "place", "fieldtype": "Link", "not_nullable": 1},
			{"fieldname": "more", "fieldtype": "Section Break"},
		],
	}
)
CUSTOM = json.dumps(
	[{"doctype": "Custom Field", "dt": "Task", "fieldname": "app_visit", "fieldtype": "Data"}, 1]
)
OTHER = ('{"doctype": "Report", "name": "DocType"}', '{"name": "Task"}')
NAMES = 'TASK = "Task"\nORDER = "order"\nFIELDS = ["name", "order"]\nOPEN = ("New", "Begun")\nMOST: int = 3\n'
ORDERS = 'orders = frappe.get_all("Order", pluck="name")'


class Case(unittest.TestCase):
	def found(self, *lines: str, more: str = "") -> list[str]:
		"""What is found in a function with these lines."""
		body = "".join(f"\t{line}\n" for line in lines)
		head = f"from app import names\nfrom app.names import OPEN, ORDER, TASK, FIELDS\n{more}\n"
		texts = {"app/names.py": NAMES, "app/tasks.py": f"{head}def run(given, person):\n{body}"}
		fields = empty_lists.fields_that_can_be_empty([TASK, CUSTOM, *OTHER])
		return [one.source.partition(" in ")[0] for one in empty_lists.findings(texts, fields)]


class Found(Case):
	def test_each_way_of_asking(self) -> None:
		for how, said in (
			('frappe.db.set_value("Task", {"order": ["in", orders]}, "status", "Open")', "set_value"),
			('frappe.db.delete("Task", {"order": ["in", orders]})', "delete"),
			('frappe.db.exists("Task", {"order": ("in", orders)})', "exists"),
			('frappe.db.count("Task", filters={"order": ["IN", orders]})', "count"),
			('frappe.db.get_value("Task", {"order": ["in", orders]}, "order")', "get_value"),
			('frappe.get_all("Task", filters={"order": ["in", orders]}, pluck="name")', "get_all"),
			('frappe.get_all("Task", filters=[["order", "in", orders]])', "get_all"),
			('frappe.get_list("Task", filters=[["Task", "order", "in", orders]])', "get_list"),
			('frappe.get_all(TASK, filters={ORDER: ["in", orders]})', "get_all"),
			('frappe.get_all(names.TASK, filters={names.ORDER: ["in", orders]})', "get_all"),
			('frappe.get_all(doctype="Task", filters={"order": ["in", orders]})', "get_all"),
		):
			with self.subTest(how=how):
				self.assertEqual(self.found(ORDERS, how), [f"{said} Task.order"])

	def test_each_list_that_can_be_empty(self) -> None:
		for wanted in (
			"orders",
			'orders or [""]',
			"sorted(orders)",
			'cast("list[str]", orders)',
			"dict.fromkeys(orders).keys()",
			"[one for one in orders]",
			"[one for one in given if one]",
			"[*orders]",
			'[*given] or [""]',
			"set(given) - {person}",
			"orders + orders",
			"orders if person else given",
			"person and orders",
			"orders or orders",
			"(rows := orders)",
			'frappe.db.sql_list("select name")',
			"{}.keys()",
		):
			with self.subTest(wanted=wanted):
				asked = f'frappe.db.delete("Task", {{"order": ["in", {wanted}]}})'
				self.assertEqual(self.found(ORDERS, asked), ["delete Task.order"])

	def test_filters_that_have_a_name(self) -> None:
		ask = 'frappe.db.delete("Task", about)'
		for lines in (
			('about = {"order": ["in", orders]}', ask),
			('about: dict[str, object] = {"order": ["in", orders]}', ask),
			("about = {}", 'about["order"] = ["in", orders]', ask),
			('wanted = ["in", orders]', 'frappe.db.delete("Task", {"order": wanted})'),
		):
			with self.subTest(lines=lines):
				self.assertEqual(self.found(ORDERS, *lines), ["delete Task.order"])

	def test_a_field_that_another_file_adds(self) -> None:
		asked = 'frappe.db.delete("Task", {"app_visit": ["in", orders]})'
		self.assertEqual(self.found(ORDERS, asked), ["delete Task.app_visit"])

	def test_outside_a_function(self) -> None:
		more = f'{ORDERS}\nfrappe.db.delete("Task", {{"order": ["in", orders]}})'
		self.assertEqual(self.found("pass", more=more), ["delete Task.order"])


class Fits(Case):
	def test_a_list_that_somebody_asked_about(self) -> None:
		ask = 'frappe.db.delete("Task", {"order": ["in", orders]})'
		for lines in (
			("if orders:", f"\t{ask}"),
			("if not orders:", "\treturn", ask),
			("if not orders:", '\tfrappe.throw("None")', ask),
			("assert orders", ask),
			("while len(orders) > 1:", f"\t{ask}"),
			(f"return orders and {ask}",),
			(f"return {ask} if orders else None",),
			(
				'about = {"order": ["in", orders]}',
				'return frappe.db.delete("Task", about) if orders else None',
			),
			(f"return [{ask} for one in given if orders]",),
			("for one in given:", "\tif not orders:", "\t\tcontinue", f"\t{ask}"),
		):
			with self.subTest(lines=lines):
				self.assertEqual(self.found(ORDERS, *lines), [])

	def test_a_list_that_has_something(self) -> None:
		for wanted in (
			'["a", "b"]',
			"OPEN",
			'["", *orders]',
			'[*orders, "a"]',
			'orders + ["a"]',
			'orders or ["a"]',
			'["a"] or [""]',
			"given",
			'["", None]',
			'[""]',
			"[one.name for one in given]",
			'{"a": 1}.keys()',
			"nobody.knows()",
		):
			with self.subTest(wanted=wanted):
				asked = f'frappe.db.delete("Task", {{"order": ["in", {wanted}]}})'
				self.assertEqual(self.found(ORDERS, asked), [])

	def test_a_list_that_is_filled_step_by_step(self) -> None:
		asked = 'frappe.db.delete("Task", {"order": ["in", orders]})'
		self.assertEqual(self.found("orders = []", "orders.append(person)", asked), [])
		self.assertEqual(self.found("orders = []", "orders = given", asked), [])
		self.assertEqual(self.found("orders, rest = given", asked), [])
		self.assertEqual(self.found("orders = given", "orders += person", asked), [])

	def test_a_field_that_is_never_empty(self) -> None:
		for field in ("status", "hours", "place", "more", "name", "unknown"):
			with self.subTest(field=field):
				self.assertEqual(
					self.found(ORDERS, f'frappe.db.delete("Task", {{"{field}": ["in", orders]}})'), []
				)
		self.assertEqual(self.found(ORDERS, 'frappe.db.delete("Elsewhere", {"order": ["in", orders]})'), [])
		self.assertEqual(self.found(ORDERS, 'frappe.db.delete(given, {"order": ["in", orders]})'), [])

	def test_a_filter_that_also_asks_for_names(self) -> None:
		both = '{"order": ["in", orders], "%s": ["in", given]}'
		self.assertEqual(self.found(ORDERS, f'frappe.db.delete("Task", {both % "name"})'), [])
		self.assertEqual(self.found(ORDERS, f'frappe.db.delete("Task", {both % "parent"})'), [])
		self.assertEqual(
			self.found(ORDERS, f'frappe.db.delete("Task", {both % "owner"})'), ["delete Task.order"]
		)

	def test_a_lookup_that_fetches_the_field(self) -> None:
		for fetched in (
			'pluck="order"',
			'fields=["name", "order"]',
			'fields=["`order` as sold"]',
			'fields=["*"]',
			"fields=FIELDS",
			"fields=names.FIELDS",
			"fields=mine",
		):
			with self.subTest(fetched=fetched):
				asked = f'frappe.get_all("Task", filters={{"order": ["in", orders]}}, {fetched})'
				self.assertEqual(self.found(ORDERS, 'mine = ["order"]', asked), [])
		self.assertEqual(
			self.found(ORDERS, 'frappe.db.get_values("Task", {"order": ["in", orders]}, ["name", "order"])'),
			[],
		)

	def test_another_condition(self) -> None:
		for lines in (
			('frappe.db.delete("Task", {"order": ["not in", orders]})',),
			('frappe.db.delete("Task", {"order": ["=", orders]})',),
			('found = ["in", orders]',),
			('found = {"order": ["in", orders]}', 'found["order"]', "found.keys()"),
			('nobody.asks("Task", {"order": ["in", orders]})',),
		):
			with self.subTest(lines=lines):
				self.assertEqual(self.found(ORDERS, *lines), [])

	def test_a_reason_lets_it_pass(self) -> None:
		asked = 'frappe.db.delete("Task", {"order": ["in", orders]})'
		self.assertEqual(self.found(ORDERS, "# empty: a task without an order goes too", asked), [])
		self.assertEqual(self.found(ORDERS, f"{asked}  # empty: a task without an order goes too"), [])
		self.assertEqual(self.found(ORDERS, "# empty:", asked), ["delete Task.order"])


class Command(unittest.TestCase):
	def run_on(self, asked: str, owned: str = "") -> tuple[int, str]:
		module = f"def run():\n\t{ORDERS}\n\t{asked}\n"
		visit = TASK.replace('"Task"', '"Visit"')
		with tempfile.TemporaryDirectory() as folder:
			files = {
				"app/app/tasks.py": module,
				"app/app/stock/doctype/visit/visit.json": visit,
				"apps/frappe/frappe/core/doctype/task/task.json": TASK,
			}
			for name, text in files.items():
				(Path(folder) / name).parent.mkdir(parents=True, exist_ok=True)
				(Path(folder) / name).write_text(text, encoding="utf-8")
			root = f"{folder}/app"
			subprocess.run(["git", "-C", root, "init", "-q"], check=True)
			subprocess.run(["git", "-C", root, "add", "."], check=True)
			given = [root, f"{folder}/apps"]
			if owned:
				(Path(folder) / "fork.json").write_text(json.dumps({"root": root, "lines": {owned: None}}))
				given.append(f"{folder}/fork.json")
			with contextlib.redirect_stdout(io.StringIO()) as output:
				status = empty_lists.main(given)
		return status, output.getvalue()

	def test_frappes_types_and_the_apps_own_count(self) -> None:
		for name in ("Task", "Visit"):
			with self.subTest(name=name):
				status, said = self.run_on(f'frappe.db.delete("{name}", {{"order": ["in", orders]}})')
				self.assertEqual(status, 1)
				self.assertTrue(said.endswith("empty lists: 1 found\n"))
		self.assertEqual(self.run_on("return orders"), (0, "empty lists: 0 found\n"))

	def test_a_fork_answers_for_its_own_lines(self) -> None:
		asked = 'frappe.db.delete("Task", {"order": ["in", orders]})'
		self.assertEqual(self.run_on(asked, "app/tasks.py")[0], 1)
		self.assertEqual(self.run_on(asked, "app/other.py")[0], 0)

	def test_it_needs_two_folders(self) -> None:
		with contextlib.redirect_stdout(io.StringIO()):
			self.assertEqual(empty_lists.main(["app"]), 2)


if __name__ == "__main__":
	unittest.main()
