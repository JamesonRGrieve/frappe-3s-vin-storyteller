# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for tools/exists_name.py. The gate runs them in its lint step, before it runs the check."""

from __future__ import annotations

import unittest

import exists_name


class ExistsName(unittest.TestCase):
	def found(self, code: str) -> list[int]:
		return [one.line for one in exists_name.findings({"app/a.py": f"import frappe\n{code}\n"})]

	def test_a_question_without_a_name_is_found(self) -> None:
		for code in (
			'frappe.db.exists("Customer")',
			"frappe.db.exists(CUSTOMER)",
			"frappe.db.exists(names.CUSTOMER)",
			"db.exists(doctype, cache=True)",
		):
			with self.subTest(code=code):
				self.assertEqual(self.found(code), [2])

	def test_one_with_a_name_is_right(self) -> None:
		for code in (
			'frappe.db.exists("Customer", "Ada")',
			'frappe.db.exists("Customer", {"disabled": 0})',
			'frappe.db.exists({"doctype": "Customer", "disabled": 0})',
			'frappe.db.exists("Customer", name=name)',
			'frappe.db.exists("Customer", dn=name)',
			"frappe.db.exists(*asked)",
			'frappe.db.exists("Customer", **asked)',
			"path.exists(name)",
		):
			with self.subTest(code=code):
				self.assertEqual(self.found(code), [])


if __name__ == "__main__":
	unittest.main()
