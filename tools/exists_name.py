#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""`frappe.db.exists("Customer")`: a question without the record it asks for.

    exists_name.py <root> [<fork lines>]    exit 1 when there is any

Frappe takes a DocType without a name for a Single and answers with its own name, so the answer is always yes, whether
there is a record or not. "Is there any?" is `frappe.get_all("Customer", limit=1)`.

A call whose arguments are handed on (`*args`, `**kwargs`) is left alone, and so is one that asks with a dict.
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Mapping
from pathlib import Path

import escaping
import ratchet

ALWAYS_YES = "without a name the answer is always yes: ask with get_all(…, limit=1)"


def findings(texts: Mapping[str, str]) -> list[escaping.Finding]:
	found: list[escaping.Finding] = []
	for path, text in texts.items():
		lines = text.splitlines()
		for node in ast.walk(ast.parse(text)):
			match node:
				case ast.Call(
					func=ast.Attribute(attr="exists", value=ast.Attribute(attr="db") | ast.Name(id="db")),
					args=[ast.Constant() | ast.Attribute() | ast.Name()],
					keywords=keywords,
				) if not {keyword.arg for keyword in keywords} & {"name", "dn", None}:
					found.append(escaping.Finding(path, node.lineno, ALWAYS_YES, lines[node.lineno - 1]))
				case _:
					pass
	return found


def main(argv: list[str]) -> int:
	if len(argv) not in (1, 2):
		print(__doc__)
		return ratchet.EXIT_USAGE
	root = Path(argv[0])
	paths = [
		path for path in ratchet.own_files(root) if path.endswith(".py") and not path.startswith("tools/")
	]
	found = findings({path: (root / path).read_text(encoding="utf-8") for path in paths})
	if len(argv) == 2:
		found = escaping.owned(found, ratchet.read_fork(Path(argv[1])))
	for finding in found:
		print(finding)
	print(f"exists without a name: {len(found)} found")
	return escaping.EXIT_FOUND if found else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
