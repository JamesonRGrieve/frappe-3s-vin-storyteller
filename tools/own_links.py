#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A link that only the app's own steps should fill in, and that a later step believes.

    own_links.py <root> [<fork lines>]      count them, for the ratchet: its last line is the number
    SECURITY_DETAILS=1 own_links.py …       name each record type and field: for a private run only

Read-only or hidden keeps a field from being typed on the form, not from being sent. So a closed Link or Dynamic
Link that the app reads when a record is submitted, cancelled or deleted stands in hooks.py, and zephyrex_core
keeps it as stored:

    zc_own_steps = {"Rental": ["sales_invoice"]}

Asked are the app's own record types that somebody besides System Manager may write, and the fields it adds to
other types. What such a step reads is followed through the controller's methods, the functions in `doc_events`
and the app's functions that they hand the record to. Where the link is right as it is sent, say so in the
record type's own module, or in hooks.py for an added field: `# own steps: <field>: <why>`.

The number is a ratchet's: each app's baseline holds what it has today, which may well be right (a field that
the record works out anew on every save counts too), so only a new one has to say which it is.

Not seen: a row's fields, closed fields that aren't links, a field that is read by a name put together, a job
that finds the record later, and fields that a module writes out for create_custom_fields.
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

BELIEVED = "a step believes this closed link, and it can be sent: name it in zc_own_steps"
HOOK, EVENTS = "zc_own_steps", "doc_events"
STEPS = frozenset(
	{
		"before_submit",
		"on_submit",
		"before_cancel",
		"on_cancel",
		"on_update_after_submit",
		"on_trash",
		"after_delete",
	}
)
LINKS = frozenset({"Link", "Dynamic Link"})
# Frappe's own; zephyrex_core.amended asks about it.
FRAPPES = frozenset({"amended_from"})


@dataclass(frozen=True)
class Closed:
	"""A closed link of a record type, and where it is written."""

	path: str
	line: int
	record_type: str
	field: str
	module: str


def line_of(text: str, key: str, value: str) -> int:
	at = re.search(rf'"{key}":\s*{re.escape(json.dumps(value))}', text)
	return text.count("\n", 0, at.start()) + 1 if at else 1


def is_closed(field: Mapping[str, object]) -> bool:
	return (
		field.get("fieldtype") in LINKS
		and bool(field.get("read_only") or field.get("hidden"))
		and field.get("fieldname") not in FRAPPES
	)


def closed_links(records: Mapping[str, str]) -> Iterator[Closed]:
	open_types = stored.own_types(records)
	for path, text in records.items():
		if '"DocType"' not in text and '"Custom Field"' not in text:
			continue
		data: object = json.loads(text)
		if ratchet.is_object(data) and data.get("doctype") == "DocType" and not data.get("istable"):
			name = str(data.get("name"))
			if open_types[name].closed:
				continue
			module = f"{path.removesuffix('.json')}.py"
			for field in filter(is_closed, stored.objects(data.get("fields"))):
				called = str(field.get("fieldname"))
				yield Closed(path, line_of(text, "fieldname", called), name, called, module)
		for field in stored.objects(data):
			if field.get("doctype") == "Custom Field" and is_closed(field):
				name, called = str(field.get("dt")), str(field.get("fieldname"))
				yield Closed(path, line_of(text, "name", f"{name}-{called}"), name, called, "")


def texts_in(node: ast.expr, known: dict[str, str]) -> list[str]:
	each = node.elts if isinstance(node, ast.List | ast.Tuple | ast.Set) else [node]
	return [text for one in each if (text := ratchet.plain_text(one, known))]


def hook_dicts(texts: Mapping[str, str], hook: str) -> Iterator[tuple[ast.Dict, dict[str, str]]]:
	"""The dict that each hooks.py gives this hook, with the texts its names stand for."""
	for path, text in texts.items():
		if path.count("/") == 1 and path.endswith("/hooks.py"):
			tree = ast.parse(text)
			known = stored.known_texts(tree, texts)
			for name, value in stored.assigned(tree):
				if name == hook and isinstance(value, ast.Dict):
					yield value, known


def named(texts: Mapping[str, str]) -> set[tuple[str, str]]:
	return {
		(ratchet.plain_text(key, known) or "", field)
		for one, known in hook_dicts(texts, HOOK)
		for key, fields in zip(one.keys, one.values, strict=True)
		for field in texts_in(fields, known)
	}


def events(texts: Mapping[str, str]) -> dict[str, set[str]]:
	"""Of each record type: the functions that hooks.py names for the steps."""
	found: dict[str, set[str]] = {}
	for one, known in hook_dicts(texts, EVENTS):
		for key, steps in zip(one.keys, one.values, strict=True):
			if not isinstance(steps, ast.Dict):
				continue
			for types in texts_in(key, known) if key else ():
				for step, functions in zip(steps.keys, steps.values, strict=True):
					if ratchet.plain_text(step, known) in STEPS:
						found.setdefault(types, set()).update(texts_in(functions, known))
	return found


def only_read(app: stored.App) -> stored.App:
	"""The app's functions without the places that only give a field its value."""
	for module in app.modules.values():
		for function in module.functions.values():
			forget_writes(function)
	return app


def forget_writes(tree: ast.AST) -> None:
	for node in ast.walk(tree):
		if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store):
			node.attr = f"{node.attr} written"


def methods(text: str) -> list[stored.Function]:
	"""The steps of the controllers in a module, with the methods of their own that they call."""
	found: list[stored.Function] = []
	for one in ast.parse(text).body:
		if not isinstance(one, ast.ClassDef):
			continue
		own = {node.name: node for node in one.body if isinstance(node, ast.FunctionDef)}
		wanted = [name for name in own if name in STEPS]
		for name in wanted:
			forget_writes(own[name])
			found.append(own[name])
			for node in ast.walk(own[name]):
				match node:
					case ast.Call(func=ast.Attribute(value=ast.Name(id="self"), attr=called)) if (
						called in own and called not in wanted
					):
						wanted.append(called)
					case _:
						pass
	return found


def read_in_steps(app: stored.App, texts: Mapping[str, str], path: str, hooked: set[str]) -> set[str]:
	"""The fields of a record that its steps read."""
	read = set[str]()
	module = app.modules.get(stored.module_name(path)) if path in texts else None
	if module:
		for function in methods(texts[path]):
			read |= app.looks_at(module, function, 0)[0]
	for full in hooked:
		there = app.find(full)
		if there:
			read |= app.looks_at(*there, 0)[0]
	return read


def is_marked(text: str, field: str) -> bool:
	return bool(re.search(rf"#\s*own steps:\s*{re.escape(field)}:\s*[^\s#][^#\n]{{9,}}", text))


def findings(texts: Mapping[str, str], records: Mapping[str, str]) -> Iterator[escaping.Finding]:
	app, steps, kept = only_read(stored.App(texts)), events(texts), named(texts)
	hooks = "\n".join(text for path, text in texts.items() if path.endswith("/hooks.py"))
	read: dict[str, set[str]] = {}
	for one in closed_links(records):
		if one.record_type not in read or one.module:
			functions = steps.get(one.record_type, set()) | steps.get("*", set())
			read[one.record_type] = read_in_steps(app, texts, one.module, functions)
		if one.field not in read[one.record_type] or (one.record_type, one.field) in kept:
			continue
		if not is_marked(texts.get(one.module, "") if one.module else hooks, one.field):
			yield escaping.Finding(one.path, one.line, BELIEVED, f"{one.record_type}, {one.field}")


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
	print(f"links of own steps: {len(found)} found")
	return escaping.EXIT_FOUND if found else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
