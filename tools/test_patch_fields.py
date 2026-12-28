# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for tools/patch_fields.py. The gate runs them in its lint step, before it runs the check."""

from __future__ import annotations

import json
import unittest

import patch_fields

PATCH = "app/patches/fill.py"
LISTING = "app/patches.txt"
SECTIONS = (
	"[pre_model_sync]\n\n[post_model_sync]\n# comment\napp.patches.fill\nexecute:frappe.clear_cache()\n"
)
FIELDS = [
	{"dt": "Customer", "fieldname": "app_level", "fieldtype": "Data"},
	{"dt": "Customer", "fieldname": "app_section", "fieldtype": "Section Break"},
	{"dt": "Customer", "fieldname": "level", "fieldtype": "Data"},
]
LEVELS = """
FIELD: str = "app_level"
OLD = "old_level"

def level(name):
	return frappe.db.get_value("Customer", name, FIELD)

def other(name):
	return OLD
"""
READS = 'def execute():\n\tfrappe.get_all("Customer", fields=["app_level"])\n'


class PatchFields(unittest.TestCase):
	def found(self, patch: str, listing: str = SECTIONS, **more: str) -> list[tuple[str, int, str, str]]:
		texts = {
			PATCH: patch,
			LISTING: listing,
			"app/fixtures/custom_field.json": json.dumps(FIELDS),
			"app/levels.py": LEVELS,
			"app/__init__.py": "from app.levels import level as grade\n",
			**{f"app/{name}.py": text for name, text in more.items()},
		}
		return [(one.path, one.line, one.message, one.source) for one in patch_fields.findings(texts)]

	def early(self, patch: str, where: str) -> None:
		line = patch.splitlines().index("def execute():") + 1
		self.assertEqual(self.found(patch), [(PATCH, line, patch_fields.EARLY, f"app_level ({where})")])

	def test_a_field_that_the_patch_reads_itself(self) -> None:
		for reads in (
			'frappe.get_all("Customer", fields=["app_level"])',
			'frappe.db.sql("select app_level from tabCustomer")',
			"print(customer.app_level)",
			"customer.update(dict(app_level=1))",
			'frappe.db.has_column("Customer", "app_level")',
		):
			with self.subTest(reads=reads):
				self.early(f"def execute():\n\t{reads}\n", PATCH)

	def test_a_field_that_a_function_of_the_app_reads(self) -> None:
		for patch in (
			"from app import levels\n\ndef execute():\n\tlevels.level('Ada')\n",
			"from app.levels import level\n\ndef execute():\n\tlevel('Ada')\n",
			"import app.levels as levels\n\ndef execute():\n\tlevels.level('Ada')\n",
			"from app import grade\n\ndef execute():\n\tgrade('Ada')\n",
			"def execute():\n\tfrappe.enqueue('app.levels.level', name='Ada')\n",
			"from app.levels import level\n\ndef one():\n\tlevel('Ada')\n\ndef execute():\n\tone()\n",
		):
			with self.subTest(patch=patch):
				self.early(patch, "app/levels.py")

	def test_a_patch_that_brings_its_fields_is_right(self) -> None:
		for brings in (
			'sync_fixtures("app")',
			"fixtures.sync_fixtures('app')",
			"create_custom_fields(FIELDS)",
		):
			with self.subTest(brings=brings):
				patch = f"def execute():\n\t{brings}\n\tfrappe.get_all('Customer', ['app_level'])\n"
				self.assertEqual(self.found(patch), [])

	def test_a_reason_is_enough(self) -> None:
		self.assertEqual(self.found(f"# fields: on every site since the first version\n{READS}"), [])
		self.assertEqual(len(self.found(f"# fields:\n{READS}")), 1)

	def test_other_words_are_no_fields(self) -> None:
		for patch in (
			"from app import levels\n\ndef execute():\n\tlevels.other('Ada')\n",
			"def execute():\n\tprint('level', 'app_section', 'an_app_level')\n",
			"def execute():\n\tfrom elsewhere.levels import level\n\n\tlevel('Ada')\n",
			"def run():\n\tprint('app_level')\n",
		):
			with self.subTest(patch=patch):
				self.assertEqual(self.found(patch), [])

	def test_functions_that_call_each_other_end(self) -> None:
		circle = "from app.b import two\n\ndef one():\n\ttwo()\n"
		back = "from app.a import one\n\ndef two():\n\tone()\n"
		self.assertEqual(
			self.found("from app.a import one\n\ndef execute():\n\tone()\n", a=circle, b=back), []
		)
		lost = {"a": "from app.b import lost\n", "b": "from app.a import lost\n"}
		self.assertEqual(self.found("from app.a import lost\n\ndef execute():\n\tlost()\n", **lost), [])

	def test_a_listing_without_sections(self) -> None:
		found = self.found("def execute():\n\tpass\n", listing="app.patches.fill\n")
		self.assertEqual([one[:3] for one in found], [(LISTING, 1, patch_fields.NO_SECTIONS)])
		self.assertEqual(self.found(READS, listing="# none yet\n"), [])

	def test_only_patches_that_are_listed_and_there(self) -> None:
		self.assertEqual(self.found(READS, listing="[post_model_sync]\nother.patches.fill\n"), [])


if __name__ == "__main__":
	unittest.main()
