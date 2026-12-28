# SPDX-License-Identifier: AGPL-3.0-or-later
"""The gate's check of the fields that an app adds to a paper which customers or suppliers get.

    papers.py <root> [<fork lines>]      count them, for the ratchet: its last line is the number
    SECURITY_DETAILS=1 papers.py …       name each record type and field: for a private run only

The standard print of an order, an invoice or a delivery note shows every filled field, a hidden one as well,
unless the field has "Print Hide". So each of an app's Custom Fields on these papers and on their rows either has
`"print_hide": 1` or stands in hooks.py among the fields that are meant for whoever gets the paper:

    zc_meant_for_outsiders = {"Sales Invoice": ["app_contract"], "Sales Invoice Item": ["app_period_from"]}

A field named there that the app doesn't add, or that isn't printed anyway, is found too, so the list stays true.
Breaks and buttons are never printed.

The number is a ratchet's: each app's baseline holds what it has today, so a new field says it from the start.

Read are the app's fixtures, and the fields that a module writes out below the paper's name, as
create_custom_fields takes them. Not seen: fields that a module puts together in another way, the app's own
record types, a "Print Hide" that somebody takes away on a site, and print formats of a site's own. A fork
answers for the fields on its own lines.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

import escaping
import ratchet
import stored

PRINTED = "customers or suppliers get this field printed; hide it there or name it in zc_meant_for_outsiders"
USELESS = "zc_meant_for_outsiders names a field that isn't printed or that the app doesn't add; take it out"
MEANT = "zc_meant_for_outsiders"
PAPERS = frozenset(
	{
		"Quotation",
		"Sales Order",
		"Sales Invoice",
		"POS Invoice",
		"Delivery Note",
		"Request for Quotation",
		"Supplier Quotation",
		"Purchase Order",
		"Purchase Receipt",
		"Purchase Invoice",
		"Subcontracting Order",
		"Subcontracting Receipt",
		"Payment Entry",
		"Payment Request",
		"Dunning",
		"Timesheet",
		"Issue",
		"Project",
	}
)
ROWS = frozenset(
	{f"{paper} Item" for paper in PAPERS} | {"Timesheet Detail", "Payment Entry Reference", "Packed Item"}
)
NEVER_PRINTED = frozenset({"Section Break", "Column Break", "Tab Break", "Fold", "Button"})


@dataclass(frozen=True)
class Added:
	"""A field that the app adds to a paper, and where it says so."""

	path: str
	line: int
	paper: str
	name: str
	printed: bool


def in_fixtures(path: str, text: str) -> Iterator[Added]:
	for record in stored.objects(json.loads(text)):
		paper, name = str(record.get("dt")), str(record.get("fieldname"))
		if record.get("doctype") == "Custom Field" and paper in PAPERS | ROWS:
			at = re.search(rf'"name":\s*{re.escape(json.dumps(f"{paper}-{name}"))}', text)
			line = text.count("\n", 0, at.start()) + 1 if at else 1
			shown = not record.get("print_hide") and record.get("fieldtype") not in NEVER_PRINTED
			yield Added(path, line, paper, name, shown)


def in_module(path: str, text: str, texts: Mapping[str, str]) -> Iterator[Added]:
	tree = ast.parse(text)
	known = stored.known_texts(tree, texts)
	for node in ast.walk(tree):
		for key, value in zip(node.keys, node.values, strict=True) if isinstance(node, ast.Dict) else ():
			paper = ratchet.plain_text(key, known) or ""
			if paper in PAPERS | ROWS and isinstance(value, ast.List | ast.Tuple):
				for row in value.elts:
					yield from written_out(path, paper, row, known)


def written_out(path: str, paper: str, row: ast.expr, known: dict[str, str]) -> Iterator[Added]:
	if not isinstance(row, ast.Dict):
		return
	said = {ratchet.plain_text(key, known): value for key, value in zip(row.keys, row.values, strict=True)}
	if "fieldname" in said:
		hidden = said.get("print_hide", ast.Constant(value=0))
		kind = ratchet.plain_text(said.get("fieldtype"), known)
		shown = kind not in NEVER_PRINTED and isinstance(hidden, ast.Constant) and not hidden.value
		name = ratchet.plain_text(said["fieldname"], known) or ast.unparse(said["fieldname"])
		yield Added(path, row.lineno, paper, name, shown)


def meant(texts: Mapping[str, str]) -> Iterator[Added]:
	"""What hooks.py lists as meant for whoever gets the paper."""
	for path, text in texts.items():
		if path.count("/") != 1 or not path.endswith("/hooks.py"):
			continue
		tree = ast.parse(text)
		known = stored.known_texts(tree, texts)
		for hook, value in stored.assigned(tree):
			for one in ast.walk(value) if hook == MEANT else ():
				for key, names in zip(one.keys, one.values, strict=True) if isinstance(one, ast.Dict) else ():
					paper = ratchet.plain_text(key, known) or ""
					for name in names.elts if isinstance(names, ast.List | ast.Tuple) else ():
						field = ratchet.plain_text(name, known) or ""
						yield Added(path, name.lineno, paper, field, printed=True)


def findings(texts: Mapping[str, str], records: Mapping[str, str]) -> Iterator[escaping.Finding]:
	added: list[Added] = []
	for path, text in records.items():
		if "/fixtures/" in path and '"Custom Field"' in text:
			added.extend(in_fixtures(path, text))
	for path, text in texts.items():
		added.extend(in_module(path, text, texts))
	listed = list(meant(texts))
	allowed = {(one.paper, one.name) for one in listed}
	printed = {(one.paper, one.name) for one in added if one.printed}
	for one in added:
		if one.printed and (one.paper, one.name) not in allowed:
			yield escaping.Finding(one.path, one.line, PRINTED, f"{one.paper}, {one.name}")
	for one in listed:
		if (one.paper, one.name) not in printed:
			yield escaping.Finding(one.path, one.line, USELESS, f"{one.paper}, {one.name}")


def main(argv: list[str]) -> int:
	if len(argv) not in (1, 2):
		print(__doc__)
		return ratchet.EXIT_USAGE
	root = Path(argv[0])
	read = {
		path: (root / path).read_text(encoding="utf-8")
		for path in escaping.shipped(root)
		if path.endswith((".py", ".json"))
	}
	texts = {path: text for path, text in read.items() if path.endswith(".py")}
	found = list(findings(texts, {path: read[path] for path in sorted(read.keys() - texts.keys())}))
	if len(argv) == 2:
		found = escaping.owned(found, ratchet.read_fork(Path(argv[1])))
	for line in escaping.printed([], found):
		print(line)
	print(f"fields on papers: {len(found)} found")
	return escaping.EXIT_FOUND if found else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
