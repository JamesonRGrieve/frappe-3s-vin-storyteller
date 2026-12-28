#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A report that shows text as HTML.

    report_cells.py <root> [<fork lines>]      count the reports, for the ratchet: its last line is the number
    SECURITY_DETAILS=1 report_cells.py …       name each one: for a private run only

A script or query report draws a text cell as it is. Fields that Frappe doesn't clean when it saves, and texts
that a report puts together, then become part of the page. So a report with a text column has a `formatter` in
its script that escapes text:

    formatter(value, row, column, data, default_formatter) {
        const text = typeof value === "string" ? frappe.utils.escape_html(value) : value;
        return default_formatter(text, row, column, data);
    },

or its module escapes its texts itself, with escape_html. Text columns are Data, Small Text, Text, Long Text,
Select, Autocomplete, Read Only and HTML, and a report whose columns this can't read counts as having one. Where
the report's own HTML is meant, or nobody's text can get into it, say so in the script or beside the column:
`// html: <why>`, `# html: <why>`.

The number is a ratchet's: each app's baseline holds what it has today, so a new report does it right from the
start.

Not seen: what a formatter does with a text besides escaping it, and which of its texts a module escapes.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from collections.abc import Iterator, Mapping
from pathlib import Path

import escaping
import ratchet
import web_types

NO_FORMATTER = "this report has a text column, and its script has no formatter that escapes text"
KINDS = frozenset({"Script Report", "Query Report"})
TEXTS = frozenset(
	{"Data", "Small Text", "Text", "Long Text", "Select", "Autocomplete", "Read Only", "HTML", ""}
)
ESCAPES = re.compile(r"\bformatter\b.*?\bescape_html\b", re.S)
SCRIPT_MARKER = re.compile(r"//\s*html:\s*[^\s][^\n]{9,}")
# "Customer:Link/Customer:120"
SHORT = re.compile(r"[^:\n]+:([A-Z][A-Za-z ]+)(?:/[^:\n]+)?(?::\d+)?")


def columns(text: str) -> Iterator[tuple[int, str]]:
	"""Each column that the report's module writes out: its line and type, "" for one that can't be read."""
	tree = ast.parse(text)
	known = web_types.constants_of(tree)
	for node in ast.walk(tree):
		match node:
			case ast.Dict():
				pairs = zip(node.keys, node.values, strict=True)
				said = {ratchet.plain_text(key, known): value for key, value in pairs}
				if {"fieldname", "label"} <= said.keys():
					yield node.lineno, ratchet.plain_text(said.get("fieldtype"), known) or ""
			case ast.Constant(value=str(words)) if short := SHORT.fullmatch(words):
				yield node.lineno, short[1]
			case _:
				pass


def escapes(text: str) -> bool:
	calls = (node for node in ast.walk(ast.parse(text)) if isinstance(node, ast.Call))
	return any(web_types.last_name(call) == "escape_html" for call in calls)


def shows_text(text: str) -> bool:
	if escapes(text):
		return False
	lines, found = text.splitlines(), list(columns(text))
	return not found or any(
		kind in TEXTS and not any(escaping.MARKER.search(line) for line in lines[max(at - 2, 0) : at])
		for at, kind in found
	)


def findings(texts: Mapping[str, str]) -> list[escaping.Finding]:
	found: list[escaping.Finding] = []
	for path, text in texts.items():
		if not path.endswith(".json") or "/report/" not in path:
			continue
		record: object = json.loads(text)
		if not ratchet.is_object(record) or record.get("report_type") not in KINDS:
			continue
		name = path.removesuffix(".json")
		script = texts.get(f"{name}.js", "")
		if ESCAPES.search(script) or SCRIPT_MARKER.search(script):
			continue
		if shows_text(texts.get(f"{name}.py", "")):
			found.append(escaping.Finding(path, 1, NO_FORMATTER, str(record.get("name"))))
	return found


def main(argv: list[str]) -> int:
	if len(argv) not in (1, 2):
		print(__doc__)
		return ratchet.EXIT_USAGE
	root = Path(argv[0])
	parts = (".py", ".js", ".json")
	paths = [path for path in escaping.shipped(root) if "/report/" in path and path.endswith(parts)]
	found = findings({path: (root / path).read_text(encoding="utf-8") for path in paths})
	if len(argv) == 2:
		found = escaping.owned(found, ratchet.read_fork(Path(argv[1])))
	for line in escaping.printed([], found):
		print(line)
	print(f"report cells: {len(found)} found")
	return escaping.EXIT_FOUND if found else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
