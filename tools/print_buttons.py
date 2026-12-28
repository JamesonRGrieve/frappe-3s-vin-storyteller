#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A print button that opens Frappe's plain layout instead of the app's own paper.

    print_buttons.py <root> [<fork lines>]    exit 1 when there is any

`frm.print_doc()` and `frappe.set_route("print", …)` open Frappe's print page, and that page chooses only the DocType's
`default_print_format`. A DocType with a print format in the app and no default prints as a list of its fields. The
repair is `"default_print_format"` in the DocType's file.

Judged are the scripts in a DocType's own folder, since only there the DocType is known. A default that names no print
format of the app is found as well: a name that is spelled wrong opens the plain layout too.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Mapping
from pathlib import Path, PurePosixPath
from typing import cast

import escaping
import ratchet

PLAIN = "opens Frappe's plain layout: name the paper as default_print_format in the DocType's file"
UNKNOWN = "this default_print_format is no print format of the app"
OPENS = re.compile(r"""\.print_doc\(\)|set_route\(\s*\[?\s*["']print["']""")


def records(texts: Mapping[str, str], kind: str) -> dict[str, dict[str, object]]:
	"""The app's records of this kind, by the path of their files."""
	found: dict[str, dict[str, object]] = {}
	for path, text in texts.items():
		if not path.endswith(".json") or f"/{kind.lower().replace(' ', '_')}/" not in path:
			continue
		loaded: object = json.loads(text)
		if isinstance(loaded, dict):
			record = cast("dict[str, object]", loaded)
			if record.get("doctype") == kind:
				found[path] = record
	return found


def findings(texts: Mapping[str, str]) -> list[escaping.Finding]:
	papers: dict[str, set[str]] = {}
	for record in records(texts, "Print Format").values():
		if not record.get("disabled"):
			papers.setdefault(str(record.get("doc_type")), set()).add(str(record.get("name")))
	found: list[escaping.Finding] = []
	for path, record in records(texts, "DocType").items():
		name = str(record.get("name"))
		default = str(record.get("default_print_format") or "")
		if name not in papers or default in papers[name]:
			continue
		if default:
			at = texts[path].count("\n", 0, texts[path].find('"default_print_format"')) + 1
			found.append(escaping.Finding(path, at, UNKNOWN, default))
			continue
		folder = str(PurePosixPath(path).parent)
		for script, text in texts.items():
			if script.endswith(".js") and str(PurePosixPath(script).parent) == folder:
				found += [
					escaping.Finding(script, number, PLAIN, line)
					for number, line in enumerate(text.splitlines(), 1)
					if OPENS.search(line)
				]
	return found


def main(argv: list[str]) -> int:
	if len(argv) not in (1, 2):
		print(__doc__)
		return ratchet.EXIT_USAGE
	root = Path(argv[0])
	paths = [path for path in escaping.shipped(root) if path.endswith((".js", ".json"))]
	found = findings({path: (root / path).read_text(encoding="utf-8") for path in paths})
	if len(argv) == 2:
		found = escaping.owned(found, ratchet.read_fork(Path(argv[1])))
	for finding in found:
		print(finding)
	print(f"print buttons: {len(found)} found")
	return escaping.EXIT_FOUND if found else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
