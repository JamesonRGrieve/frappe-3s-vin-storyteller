# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for tools/resaved.py: a bad and a good example of everything it judges. The gate runs them in its
lint step, before it runs the check."""

from __future__ import annotations

import textwrap
import unittest

import resaved

REFUSED = "with self.assertRaises(frappe.ValidationError):\n\tdoc.save()\n"
STORED = 'doc = frappe.get_doc("Lead", "Ada")\n'
HELPERS = """
class Base(unittest.TestCase):
	def refused(self, doc, said):
		with self.subTest(said), self.assertRaisesRegex(frappe.ValidationError, said):
			doc.save()

	def reread(self, doc):
		with self.assertRaises(frappe.ValidationError):
			doc.save()
		doc.reload()

	def move(self, doc, where):
		doc.set("place", where)
		doc.save()

	def made(self):
		return frappe.new_doc("Lead")

	def stored(self):
		return frappe.new_doc("Lead").insert()
"""


class Resaved(unittest.TestCase):
	def found(self, body: str) -> list[tuple[int, str]]:
		"""The lines of the body where something is found, and what."""
		text = "def test_it(self):\n" + textwrap.indent(body, "\t")
		findings = resaved.findings({"app/tests/base.py": HELPERS, "app/tests/test_lead.py": text})
		self.assertEqual({finding.path for finding in findings} - {"app/tests/test_lead.py"}, set())
		return [(finding.line - 1, finding.message) for finding in findings]

	def test_a_second_save_of_the_same_object_is_found(self) -> None:
		for again in (
			"doc.save()",
			"doc.submit()",
			"doc.cancel()",
			"name = doc.save(ignore_version=True).name",
		):
			with self.subTest(again=again):
				self.assertEqual(self.found(STORED + REFUSED + again), [(4, resaved.AGAIN)])

	def test_another_way_to_write_it_is_found(self) -> None:
		for body, line in (
			("self.assertRaises(frappe.ValidationError, doc.save)\ndoc.save()", 2),
			('self.assertRaisesRegex(frappe.ValidationError, "no", doc.submit)\ndoc.save()', 2),
			('self.refused(doc, "no")\ndoc.save()', 2),
			('self.refused(said="no", doc=doc)\ndoc.save()', 2),
			(REFUSED.replace("doc.save()", 'self.move(doc, "x")') + 'self.move(doc, "y")', 3),
			('self.assertRaises(frappe.ValidationError, self.move, doc, "x")\nself.move(doc, "y")', 2),
			("self.doc = doc\nself.refused(self.doc, 'no')\nself.doc.save()", 3),
			("with self.assertRaises((KeyError, OSError)):\n\tdoc.day = 1\n\tdoc.save()\ndoc.save()", 4),
			(REFUSED + "if late:\n\tdoc.note = 1\ndoc.save()", 5),
			(REFUSED + "try:\n\tpass\nexcept KeyError:\n\tpass\nfinally:\n\tdoc.save()", 8),
			(REFUSED + "for day in days:\n\tdoc.save()", 4),
			("doc = self.stored()\n" + REFUSED + "doc.save()", 4),
		):
			with self.subTest(body=body):
				self.assertEqual(self.found(body), [(line, resaved.AGAIN)])

	def test_a_refusal_that_only_the_timestamp_makes_is_found(self) -> None:
		self.assertEqual(self.found(STORED + REFUSED + REFUSED), [(5, resaved.REFUSED_AGAIN)])
		loop = 'for word in ("a", "b"):\n\tdoc.word = word\n' + textwrap.indent(REFUSED, "\t")
		self.assertEqual(self.found(STORED + loop), [(5, resaved.REFUSED_AGAIN)])

	def test_a_record_that_was_read_again_passes(self) -> None:
		for between in (
			"doc.reload()\n",
			"doc.load_from_db()\n",
			STORED,
			'doc: Lead = frappe.get_doc("Lead", "Ada")\n',
			"doc, other = self.pair()\n",
			"with self.pair() as doc:\n\tpass\n",
			"doc.modified = seen\n",
			"if late:\n\tdoc.reload()\n",
			"match day:\n\tcase 1:\n\t\tdoc.reload()\n",
			"try:\n\tpass\nexcept KeyError:\n\tdoc.reload()\n",
			"def later():\n\tpass\ndoc.reload()\n",
		):
			with self.subTest(between=between):
				self.assertEqual(self.found(STORED + REFUSED + between + "doc.save()"), [])
		self.assertEqual(self.found("self.reread(doc)\ndoc.save()"), [])
		loop = "for word in words:\n\tdoc = self.stored()\n" + textwrap.indent(REFUSED, "\t")
		self.assertEqual(self.found(loop), [])

	def test_a_refused_insert_passes(self) -> None:
		for new in (
			'frappe.get_doc({"doctype": "Lead"})',
			'frappe.get_doc(doctype="Lead")',
			'cast("Lead", frappe.new_doc("Lead"))',
			"frappe.copy_doc(other)",
			"self.made()",
		):
			with self.subTest(new=new):
				self.assertEqual(self.found(f"doc = {new}\n{REFUSED}doc.save()"), [])
				self.assertEqual(self.found(f"one = {new}\ndoc = one\n{REFUSED}doc.save()"), [])
				stored = self.found(f"doc = {new}\ndoc.insert()\n{REFUSED}doc.save()")
				self.assertEqual(stored, [(5, resaved.AGAIN)])
		self.assertEqual(self.found("self.assertRaises(frappe.ValidationError, doc.insert)\ndoc.save()"), [])

	def test_a_refused_permission_passes(self) -> None:
		inside = "with self.assertRaises(frappe.PermissionError):\n\tdoc.save()\n"
		self.assertEqual(self.found(STORED + inside + "doc.save()"), [])
		self.assertEqual(self.found(STORED + REFUSED + inside + "doc.reload()\ndoc.save()"), [])
		self.assertEqual(self.found("self.assertRaises(frappe.PermissionError, doc.save)\ndoc.save()"), [])

	def test_what_is_no_record_s_save_passes(self) -> None:
		for body in (
			"with self.assertRaises(frappe.ValidationError):\n\tjobs.cancel(name)\njobs.cancel(name)",
			REFUSED.replace("doc.save()", 'frappe.get_doc("Lead", "Ada").save()') + "doc.save()",
			"self.assertRaises(frappe.ValidationError, lambda: doc.save())\ndoc.save()",
			"self.assertEqual(self.unknown(doc), 1)\ndoc.save()",
			"self.assertRaises()\ndoc.save()",
		):
			with self.subTest(body=body):
				self.assertEqual(self.found(body), [])

	def test_two_helpers_of_one_name_count_only_where_they_do_the_same(self) -> None:
		test = "def test_it(self):\n\tself.refused(doc, 'no')\n\tdoc.save()\n"
		other = "def refused(self, doc, said):\n\tpass\n"
		three = {"app/tests/base.py": HELPERS, "app/tests/other.py": other, "app/tests/test_lead.py": test}
		self.assertEqual(resaved.findings(three), [])
		self.assertEqual(len(resaved.findings({**three, "app/tests/test_lead.py": HELPERS + test})), 1)
