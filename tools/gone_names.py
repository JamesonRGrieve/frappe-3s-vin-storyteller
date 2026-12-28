#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a new document takes over from one that is gone.

    gone_names.py <root> [<fork lines>]      count what each file has; exit 1 when there is any
    SECURITY_DETAILS=1 gone_names.py …       name each place: for a private run only

- Frappe gives the number of a deleted record to the next one. A row that isn't deleted along would then belong
  to that next one. So a numbered record type that a type in `ignore_links_on_delete` links to stands in hooks.py
  too: `zc_numbers_used_once = ["Booking Occurrence"]` (zephyrex_core.gone_records). Where papers must have no
  gaps, or the rows are cleared in another way, say so in hooks.py: `# numbers: Booking Occurrence: <why>`.
- Whoever saves a document may name any cancelled one in `amended_from`. zephyrex_core asks whether both belong to
  the same company, for every app that requires it. A function of another app that reads `amended_from` compares
  the company itself, or says above it why it needn't: `# amended: <why>`.

Not seen: a Dynamic Link to a numbered type, a name that is kept as plain text or goes into a signed link, and
whether a comparison of companies is right.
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
import stored

REUSED = "rows outlive this numbered type, and its numbers are given again: name it in zc_numbers_used_once"
REPLACED = "this reads amended_from without asking whether the cancelled document is the same company's"
CORE = "zephyrex_core"
AMENDED = "amended_from"
MARKER = re.compile(r"#\s*amended:\s*[^\s#][^#]{9,}")


def hook_lists(texts: Mapping[str, str], hook: str) -> set[str]:
	"""The texts that hooks.py lists under this name."""
	found = set[str]()
	for path, text in texts.items():
		if path.count("/") != 1 or not path.endswith("/hooks.py"):
			continue
		tree = ast.parse(text)
		known = stored.known_texts(tree, texts)
		for name, value in stored.assigned(tree):
			if name == hook and isinstance(value, ast.List | ast.Tuple | ast.Set):
				found |= {said for one in value.elts if (said := ratchet.plain_text(one, known))}
	return found


def is_numbered(record: Mapping[str, object]) -> bool:
	"""Whether Frappe takes a number of this type back. It doesn't for `format:`."""
	rule = str(record.get("autoname") or "")
	return rule.startswith("naming_series:") or (".#" in rule and not rule.startswith("format:"))


def reused(texts: Mapping[str, str], records: Mapping[str, str]) -> Iterator[escaping.Finding]:
	types: dict[str, tuple[str, dict[str, object]]] = {}
	for path, text in records.items():
		record: object = json.loads(text) if '"DocType"' in text else None
		if ratchet.is_object(record) and record.get("doctype") == "DocType":
			types[str(record.get("name"))] = path, record
	staying = hook_lists(texts, "ignore_links_on_delete") & types.keys()
	fields = [field for name in staying for field in stored.objects(types[name][1].get("fields"))]
	targets = {str(field.get("options")) for field in fields if field.get("fieldtype") == "Link"}
	hooks = "\n".join(text for path, text in texts.items() if path.endswith("/hooks.py"))
	for name in sorted(targets & types.keys() - hook_lists(texts, "zc_numbers_used_once")):
		path, record = types[name]
		said = re.search(rf"#\s*numbers:\s*{re.escape(name)}:\s*[^\s#][^#\n]{{9,}}", hooks)
		if is_numbered(record) and not said:
			at = records[path].find('"autoname"')
			yield escaping.Finding(path, records[path].count("\n", 0, at) + 1, REUSED, name)


def reads_amended(node: ast.AST) -> bool:
	match node:
		case ast.Attribute(attr=name, ctx=ast.Load()) | ast.Constant(value=str(name)):
			return name == AMENDED
		case _:
			return False


def replaced(texts: Mapping[str, str]) -> Iterator[escaping.Finding]:
	if CORE in hook_lists(texts, "required_apps") or any(path.startswith(f"{CORE}/") for path in texts):
		return
	for path, text in texts.items():
		if AMENDED not in text or "/patches/" in path:
			continue
		lines = text.splitlines()
		for function in ast.walk(ast.parse(text)):
			if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
				continue
			if not any(map(reads_amended, ast.walk(function))) or "company" in ast.unparse(function):
				continue
			above = min([function.lineno, *(one.lineno for one in function.decorator_list)]) - 2
			if not any(MARKER.search(line) for line in lines[max(above, 0) : function.lineno]):
				yield escaping.Finding(path, function.lineno, REPLACED, function.name)


def findings(texts: Mapping[str, str], records: Mapping[str, str]) -> list[escaping.Finding]:
	return [*reused(texts, records), *replaced(texts)]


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
	found = findings(texts, {path: read[path] for path in sorted(read.keys() - texts.keys())})
	if len(argv) == 2:
		found = escaping.owned(found, ratchet.read_fork(Path(argv[1])))
	for line in escaping.printed([], found):
		print(line)
	print(f"names of gone records: {len(found)} found")
	return escaping.EXIT_FOUND if found else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
