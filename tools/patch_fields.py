#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A patch that reads a custom field before the site has it.

    patch_fields.py <root> [<fork lines>]    exit 1 when there is any

`bench migrate` runs the patches first and brings the fixtures afterwards. So on a site that is updated, a patch that
reads one of the app's own custom fields finds no column, and the whole update stops; one that asks `has_field` first
does nothing, and never runs again. A test site doesn't show it, since an app that is installed runs no patches.

The patch brings the fields itself, before it reads them:

    from frappe.utils.fixtures import sync_fixtures

    def execute() -> None:
        sync_fixtures("my_app")

Where the field has been on every site since before the patch was written, or is only named in a sentence, the patch
says so in a comment: `# fields: <why it is there already>`.

Followed are the functions of the app that the patch calls, by their names. Not seen: a field whose name is put
together in the code, and one that another app brings.

Found as well: a patches.txt without [pre_model_sync] and [post_model_sync]. All its patches run before the DocTypes
are brought up to date.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

import escaping
import ratchet

EARLY = "the patch reads fields before the update brings them: call sync_fixtures first"
NO_SECTIONS = "without [post_model_sync] every patch runs before the DocTypes are up to date"
BRINGS = frozenset({"sync_fixtures", "create_custom_fields", "create_custom_field"})
MARKER = re.compile(r"#[ \t]*fields:[ \t]*\S.{9,}")
WORD = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)+")
FULL_NAME = re.compile(r"\w+(?:\.\w+)+")
LAYOUT = frozenset({"Section Break", "Column Break", "Tab Break", "HTML", "Heading", "Button"})

type Place = tuple[str, str]  # a module and a name at its top


@dataclass
class Module:
	path: str
	names: dict[str, ast.stmt] = field(default_factory=dict[str, ast.stmt])
	taken: dict[str, str] = field(default_factory=dict[str, str])


def read_module(path: str, text: str) -> Module:
	tree = ast.parse(text)
	module = Module(path)
	for node in tree.body:
		match node:
			case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name) | ast.ClassDef(name=name):
				module.names[name] = node
			case ast.Assign(targets=targets):
				module.names.update({one.id: node for one in targets if isinstance(one, ast.Name)})
			case ast.AnnAssign(target=ast.Name(id=name)):
				module.names[name] = node
			case _:
				pass
	for node in ast.walk(tree):
		if isinstance(node, ast.ImportFrom) and node.module and not node.level:
			module.taken.update({one.asname or one.name: f"{node.module}.{one.name}" for one in node.names})
		elif isinstance(node, ast.Import):
			module.taken.update({one.asname: one.name for one in node.names if one.asname})
	return module


def dotted(node: ast.AST) -> str:
	parts: list[str] = []
	while isinstance(node, ast.Attribute):
		parts.append(node.attr)
		node = node.value
	return ".".join(reversed([*parts, node.id])) if isinstance(node, ast.Name) else ""


def place(full: str, modules: Mapping[str, Module], steps: int = 0) -> Place | None:
	"""The module of the app and the name in it that this full name means. A module may take the name over from
	another."""
	parts = full.split(".")
	for cut in range(len(parts) - 1, 0, -1):
		module = modules.get(".".join(parts[:cut]))
		if module is None:
			continue
		if parts[cut] in module.names:
			return ".".join(parts[:cut]), parts[cut]
		taken = module.taken.get(parts[cut])
		return (
			place(".".join([taken, *parts[cut + 1 :]]), modules, steps + 1) if taken and steps < 9 else None
		)
	return None


def reached(start: Place, modules: Mapping[str, Module]) -> Iterator[tuple[str, ast.AST]]:
	"""Each piece of code that runs with this function, with the path of its file."""
	seen, waiting = {start}, [start]
	while waiting:
		name, top = waiting.pop()
		module = modules[name]
		for node in ast.walk(module.names[top]):
			yield module.path, node
			said = dotted(node)
			if (
				isinstance(node, ast.Constant)
				and isinstance(node.value, str)
				and FULL_NAME.fullmatch(node.value)
			):
				said = node.value
			if not said:
				continue
			first, _dot, rest = said.partition(".")
			full = module.taken.get(first, first)
			target = (
				(name, first) if first in module.names else place(f"{full}.{rest}" if rest else full, modules)
			)
			if target and target not in seen:
				seen.add(target)
				waiting.append(target)


def words(node: ast.AST) -> list[str]:
	match node:
		case ast.Constant(value=str(value)):
			return WORD.findall(value)
		case ast.Attribute(attr=name) | ast.keyword(arg=str(name)):
			return [name]
		case _:
			return []


def fixture_fields(texts: Mapping[str, str]) -> set[str]:
	"""The app's own custom fields. A name without an underscore is too often an ordinary word."""
	fields: set[str] = set()
	for path, text in texts.items():
		if not path.endswith("/fixtures/custom_field.json"):
			continue
		for row in cast("list[dict[str, object]]", json.loads(text)):
			if row.get("fieldtype") not in LAYOUT and "_" in str(row.get("fieldname")):
				fields.add(str(row.get("fieldname")))
	return fields


def patches(text: str) -> list[str]:
	lines = [line.split("#")[0].strip() for line in text.splitlines()]
	return [line.split()[0] for line in lines if line and not line.startswith(("[", "execute:"))]


def patch_findings(
	name: str, texts: Mapping[str, str], modules: Mapping[str, Module], fields: set[str]
) -> list[escaping.Finding]:
	module = modules.get(name)
	if module is None or "execute" not in module.names or MARKER.search(texts[module.path]):
		return []
	nodes = list(reached((name, "execute"), modules))
	if any(isinstance(node, ast.Call) and escaping.called(node) in BRINGS for _path, node in nodes):
		return []
	early = {word: path for path, node in nodes for word in words(node) if word in fields}
	if not early:
		return []
	where = ", ".join(f"{word} ({path})" for word, path in sorted(early.items()))
	return [escaping.Finding(module.path, module.names["execute"].lineno, EARLY, where)]


def findings(texts: Mapping[str, str]) -> list[escaping.Finding]:
	found: list[escaping.Finding] = []
	fields = fixture_fields(texts)
	modules = {
		path.removesuffix(".py").removesuffix("/__init__").replace("/", "."): read_module(path, text)
		for path, text in texts.items()
		if path.endswith(".py")
	}
	for listing, text in texts.items():
		if not listing.endswith("/patches.txt") or listing.count("/") != 1:
			continue
		named = patches(text)
		if named and "[post_model_sync]" not in text:
			found.append(escaping.Finding(listing, 1, NO_SECTIONS, listing))
		for name in dict.fromkeys(named):
			found += patch_findings(name, texts, modules, fields)
	return found


def main(argv: list[str]) -> int:
	if len(argv) not in (1, 2):
		print(__doc__)
		return ratchet.EXIT_USAGE
	root = Path(argv[0])
	paths = [
		path
		for path in escaping.shipped(root)
		if path.endswith((".py", "/patches.txt", "/custom_field.json"))
	]
	found = findings({path: (root / path).read_text(encoding="utf-8") for path in paths})
	if len(argv) == 2:
		found = escaping.owned(found, ratchet.read_fork(Path(argv[1])))
	for finding in found:
		print(finding)
	print(f"patches and fields: {len(found)} found")
	return escaping.EXIT_FOUND if found else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
