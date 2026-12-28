# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for tools/stored.py: a bad and a good example of everything it judges. The gate runs them in its
lint step, before it runs the check."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import stored

HOOKS = """
from app.names import NOTE
DESK = "app.desk"
has_permission = {NOTE: f"{DESK}.may_open", "Shelf": "app.desk.may_open"}
"""
NAMES = 'NOTE = "Note"\nCOUNT = 3\n'


def record(name: str, role: str, kind: str = "DocType") -> str:
	rows = [{"role": role, "read": 1, "write": 1}, {"role": "Guest", "read": 1}]
	return json.dumps({"doctype": kind, "name": name, "permissions": rows})


class Stored(unittest.TestCase):
	def found(
		self, desk: str, hooks: str = HOOKS, records: dict[str, str] | None = None, **more: str
	) -> list[str]:
		texts = {"app/hooks.py": hooks, "app/names.py": NAMES, "app/desk.py": desk}
		texts |= {f"app/{name}.py": text for name, text in more.items()}
		return [
			f"{one.path}:{one.line} {one.source}"
			for one in stored.findings(texts, records or {"note.json": record("Note", "Desk User")})
		]

	def test_one_that_decides_by_the_given_document_is_found(self) -> None:
		for rule in (
			"return doc.team in teams(user)",
			'return doc.get("team") in teams(user)',
			'return getattr(doc, "team", None) in teams(user)',
			'note = cast("Note", doc)\n\treturn note.team in teams(user)',
			"return doc.owner == user",
			"return doc.team in teams(user) and frappe.has_permission('Team', 'read', doc.team)",
			"return bool(frappe.db.get_value('Team', doc.team, 'is_open'))",
		):
			with self.subTest(rule=rule):
				self.assertEqual(
					self.found(f"def may_open(doc, user=None):\n\t{rule}\n"), ["app/desk.py:1 may_open"]
				)

	def test_one_that_asks_the_stored_record_isnt(self) -> None:
		for rule in (
			"return allowed_both(doc, is_mine)",
			"stored = own_steps.as_stored(doc) or doc\n\treturn stored.team == doc.team",
			"return doc.team in teams(user) and companies.has_permission(doc, ptype, user)",
			"team = frappe.db.get_value('Note', doc.name, 'team')\n\treturn {team, doc.team} <= teams(user)",
			"name = str(doc.name or '')\n\treturn frappe.get_doc('Note', name).team == doc.team",
			"mine = {'parent': str(doc.name)}\n\treturn doc.team in frappe.get_all('Row', filters=mine)",
			"return doc.get_doc_before_save().team == doc.team",
		):
			with self.subTest(rule=rule):
				desk = f"from zephyrex_core import companies\ndef may_open(doc, ptype=None, user=None):\n\t{rule}\n"
				self.assertEqual(self.found(desk), [])

	def test_one_that_reads_only_the_name_isnt(self) -> None:
		for rule in (
			"return is_seen(doc.name, user)",
			"return doc.is_new()",
			"return not doc.get('name')",
			"return False",
		):
			with self.subTest(rule=rule):
				self.assertEqual(self.found(f"def may_open(doc, user=None):\n\t{rule}\n"), [])

	def test_what_the_apps_own_functions_do_counts(self) -> None:
		hook = "from app import rules\nfrom app.rules import both as two\ndef may_open(doc, user=None):\n\treturn "
		rules = (
			"def by_team(note):\n\treturn note.team\n"
			"def both(note):\n\treturn note.team == frappe.db.get_value('Note', note.name, 'team')\n"
			"def team_of(name):\n\treturn frappe.db.get_value('Note', name, 'team')\n"
			"def again(note):\n\treturn again(note)\n"
		)
		for call, found in (
			("rules.by_team(doc)", ["app/desk.py:3 may_open"]),
			("rules.by_team(note=doc)", ["app/desk.py:3 may_open"]),
			("two(doc)", []),
			("rules.team_of(doc.name) == doc.team", []),
			("rules.again(doc)", []),
			("rules.by_team(other)", []),
			("rules.by_team(1, doc)", []),
			("elsewhere.by_team(doc)", []),
		):
			with self.subTest(call=call):
				self.assertEqual(self.found(f"{hook}{call}\n", rules=rules), found)

	def test_the_function_is_found_where_it_is_written(self) -> None:
		body = "def may_open(doc):\n\treturn doc.team\n"
		self.assertEqual(
			self.found("from app.rules import may_open\n", rules=body), ["app/rules.py:1 may_open"]
		)
		self.assertEqual(self.found("from .rules import may_open\n", rules=body), ["app/rules.py:1 may_open"])
		self.assertEqual(self.found("from other.rules import may_open\n"), [])
		self.assertEqual(self.found("import app.rules as rules\nmay_open = rules.may_open\n", rules=body), [])

	def test_every_way_to_name_it_in_hooks_counts(self) -> None:
		desk = "def may_open(user, doc):\n\treturn doc.team\n"
		for hook in (
			'has_permission: dict[str, str] = {"Note": "app.desk.may_open"}',
			'has_permission = dict.fromkeys(zc_company_verdicts, "app.desk.may_open")',
			'has_permission = {**dict.fromkeys(TYPES, "other.rule"), "Note": "app.desk.may_open"}',
		):
			with self.subTest(hook=hook):
				self.assertEqual(self.found(desk, hook), ["app/desk.py:1 may_open"])
		for hook in (
			'doc_events = {"Note": "app.desk.may_open"}',
			"has_permission = {'Note': rules[0]}",
			"has_permission = make()\na, b = 1, 2\nhas_permission: dict[str, str]",
		):
			with self.subTest(hook=hook):
				self.assertEqual(self.found(desk, hook), [])

	def test_a_type_that_only_a_system_manager_writes_is_left_out(self) -> None:
		desk = "def may_open(doc):\n\treturn doc.team\n"
		shelf = {"shelf.json": record("Shelf", "System Manager"), "other.json": "[]"}
		closed = {**shelf, "note.json": record("Note", "System Manager")}
		self.assertEqual(self.found(desk, records=closed), [])
		self.assertEqual(self.found(desk, records=shelf), ["app/desk.py:1 may_open"])
		custom = {**shelf, "note.json": record("Note", "System Manager", "Custom DocPerm of a DocType")}
		self.assertEqual(self.found(desk, records=custom), ["app/desk.py:1 may_open"])

	def test_a_field_that_stays_as_it_was_first_set_is_enough(self) -> None:
		def kept(name: str, *constant: str, **rights: int) -> str:
			fields = [
				{"fieldname": field, "set_only_once": int(field in constant)} for field in ("team", "home")
			]
			rows = [{"role": "Desk User", "write": 1}, {"role": "Guest", "read": 1, **rights}]
			return json.dumps({"doctype": "DocType", "name": name, "fields": fields, "permissions": rows})

		def said(desk: str, *records: str) -> list[str]:
			texts = {"app/hooks.py": HOOKS, "app/names.py": NAMES, "app/desk.py": desk}
			return [
				one.message
				for one in stored.findings(texts, {f"{at}.json": one for at, one in enumerate(records)})
			]

		team = "def may_open(doc):\n\treturn doc.team\n"
		both = (
			"def may_open(doc):\n\treturn by_home(doc) and doc.team\ndef by_home(note):\n\treturn note.home\n"
		)
		note, shelf = kept("Note", "team"), kept("Shelf", "team")
		self.assertEqual(said(team, note, shelf), [])
		self.assertEqual(said(both, note, shelf), [stored.GIVEN_ONLY])
		self.assertEqual(said(both, kept("Note", "team", "home"), kept("Shelf", "team", "home")), [])
		self.assertEqual(said("def may_open(doc):\n\treturn doc.owner\n", note, shelf), [stored.GIVEN_ONLY])
		for other in (kept("Shelf"), kept("Another App's", "team")):
			with self.subTest(other=other):
				self.assertEqual(said(team, note, other), [stored.GIVEN_ONLY])
		self.assertEqual(said(team, note, kept("Shelf", "team", if_owner=1)), [stored.OWNER_ONLY])
		self.assertEqual(
			said(f"# stored: the owner is asked elsewhere\n{team}", note, kept("Shelf", "team", if_owner=1)),
			[],
		)

	def test_a_reason_above_the_function_lets_it_pass(self) -> None:
		body = "def may_open(doc):\n\treturn doc.team\n"
		self.assertEqual(self.found(f"# stored: nobody may change a note once it is there\n{body}"), [])
		self.assertEqual(self.found(f"# stored: nobody may change a note\n@cached\n{body}"), [])
		self.assertEqual(self.found(f"# stored:\n{body}"), ["app/desk.py:2 may_open"])


class Command(unittest.TestCase):
	def run_on(self, desk: str, *lines: str) -> tuple[int, str]:
		files = {
			"app/hooks.py": HOOKS,
			"app/names.py": NAMES,
			"app/desk.py": desk,
			"app/note.json": record("Note", "Desk User"),
		}
		with tempfile.TemporaryDirectory() as folder:
			for name, text in files.items():
				(Path(folder) / name).parent.mkdir(exist_ok=True)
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
				status = stored.main(given)
		return status, output.getvalue()

	def test_it_says_how_many_and_stops_the_gate(self) -> None:
		bad, good = "def may_open(doc):\n\treturn doc.team\n", "def may_open(doc):\n\treturn True\n"
		status, said = self.run_on(bad)
		self.assertEqual(status, 1)
		self.assertTrue(said.endswith("stored records: 1 found\n"))
		self.assertEqual(self.run_on(good), (0, "stored records: 0 found\n"))

	def test_a_fork_answers_for_its_own_functions(self) -> None:
		bad = "def may_open(doc):\n\treturn doc.team\n"
		self.assertEqual(self.run_on(bad, "app/desk.py")[0], 1)
		self.assertEqual(self.run_on(bad, "app/names.py")[0], 0)

	def test_it_needs_a_folder(self) -> None:
		with contextlib.redirect_stdout(io.StringIO()):
			self.assertEqual(stored.main([]), 2)


if __name__ == "__main__":
	unittest.main()
