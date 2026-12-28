# SPDX-License-Identifier: AGPL-3.0-or-later
"""The gate's check that a company which Frappe copies from a linked record is asked for by way of that link.

    fetched_company.py <root> [<fork lines>]     count what each record type has; exit 1 when there is any
    SECURITY_DETAILS=1 fetched_company.py …      name each record type and field: for a private run only

A DocType's Company field may have `fetch_from: "order.company"`. Frappe fills it in after it has asked for the right to
save (`_save` and `run_before_save_methods` in frappe/model/document.py). So one of these says whose the record is:

- hooks.py names the way over the link, and a function for the type in the hook `has_permission`:
  `zc_company_paths = {"Delivery Slot": "order"}`;
- the DocType's own module calls `companies.settle(self)` or `companies.require_record(…)` of zephyrex_core;
- the DocType's own module says where else it is asked: `# fetched company: <why>`.

Not seen: whether such a call runs at every save; a Company field added by a Custom Field; a path that hooks.py puts
together in more than plain texts. A table is left out, since its parent's rights decide. A fork answers for the fields
on its own lines.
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

UNASKED = "this company is copied from a linked record; name the way over the link in zc_company_paths"
PATHS = "zc_company_paths"
MARKER = re.compile(r"#\s*fetched company:\s*[^\s#][^#]{9,}")
ASKING = frozenset({f"{stored.CORE}.settle", f"{stored.CORE}.require_record"})


def ways(texts: Mapping[str, str]) -> dict[str, set[str]]:
	"""Of each record type that Frappe asks the app about: the links that its ways to a company begin with."""
	found: dict[str, set[str]] = {}
	for path, text in texts.items():
		if path.count("/") != 1 or not path.endswith("/hooks.py"):
			continue
		tree = ast.parse(text)
		known = stored.known_texts(tree, texts)
		asked = set[str]().union(*stored.hooked(text, texts).values())
		for name, value in stored.assigned(tree):
			for one in ast.walk(value) if name == PATHS else ():
				for key, way in zip(one.keys, one.values, strict=True) if isinstance(one, ast.Dict) else ():
					record_type = ratchet.plain_text(key, known) or ""
					if record_type in asked or "" in asked:
						each = way.elts if isinstance(way, ast.List | ast.Tuple) else [way]
						said = [ratchet.plain_text(step, known) or "" for step in each]
						found.setdefault(record_type, set()).update(
							re.split(r"[.:]", step)[0] for step in said
						)
	return found


def asks(path: str, text: str) -> bool:
	"""Whether the DocType's module asks core itself, or says where it is asked."""
	module = stored.read_module(path, text)
	if any(MARKER.search(line) for line in module.lines):
		return True
	app = stored.App({})
	calls = (node for node in ast.walk(ast.parse(text)) if isinstance(node, ast.Call))
	return any(app.full_name(module, call.func) in ASKING for call in calls)


def line_of(text: str, source: str) -> int:
	at = re.search(rf'"fetch_from":\s*{re.escape(json.dumps(source))}', text)
	return text.count("\n", 0, at.start()) + 1 if at else 1


def findings(texts: Mapping[str, str], records: Mapping[str, str]) -> Iterator[escaping.Finding]:
	named = ways(texts)
	for path, text in records.items():
		record: object = json.loads(text) if '"fetch_from"' in text else None
		if not ratchet.is_object(record) or record.get("doctype") != "DocType" or record.get("istable"):
			continue
		name, module = str(record.get("name")), f"{path.removesuffix('.json')}.py"
		for field in stored.objects(record.get("fields")):
			source = str(field.get("fetch_from") or "")
			if field.get("fieldtype") != "Link" or field.get("options") != "Company" or not source:
				continue
			if source.partition(".")[0] not in named.get(name, ()) and not asks(
				module, texts.get(module, "")
			):
				yield escaping.Finding(
					path, line_of(text, source), UNASKED, f"{name}, {field.get('fieldname')}"
				)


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
	print(f"fetched companies: {len(found)} found")
	return escaping.EXIT_FOUND if found else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
