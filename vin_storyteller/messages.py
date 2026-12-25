# SPDX-License-Identifier: AGPL-3.0-or-later
"""Visitor-facing text: marked for Frappe's message extractor, and translated in the visitor's language.

Frappe's extractor lists the string literals passed to `_` and `_lt`, so the app can be translated later (SOP
Language and Globalization; no translation is built). A message kept in a module constant is marked with `_lt`,
which returns it unchanged, and translated with `_` where an answer uses it, so each answer is in its request's
language and not the one the module was imported in. Outside a Frappe request (the unit tests, the bench CLI) both
return the text as given.
"""

from __future__ import annotations


def mark(text: str) -> str:
	"""Marks a module-level message for the extractor, as `_lt`; translate it with `_` where it is used."""
	return text


# Frappe's extractor looks for calls named _lt, so the modules call it by that name.
_lt = mark


def _(text: str) -> str:
	"""The text in the request's language: Frappe's translation inside a request, the text itself outside one."""
	try:
		import frappe
	except ImportError:
		return text
	if not getattr(frappe.local, "lang", None):
		return text
	return str(frappe._(text))
