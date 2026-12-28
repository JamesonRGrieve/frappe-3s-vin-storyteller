#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A web page's value from the request that isn't made text or a number.

    request_values.py <root> [<fork lines>]      count them: its last line is the number
    SECURITY_DETAILS=1 request_values.py …       name each one: for a private run only

Frappe fills `frappe.form_dict` from a JSON body too, so a value in it can be a list or an object, and Frappe's
database functions take such a value as a filter instead of a name. Web functions refuse it by their types; a page
has none. So where a page reads a value, it makes it text or a number at once:

    name = str(frappe.form_dict.get("order") or "")
    page = cint(frappe.form_dict.get("page"))

`cast` changes nothing when the app runs. Comparing with fixed text, asking whether there is a value at all, and
writing it into an f-string are fine too.

Pages are the modules in www/ and templates/pages/, and the functions that the hook `public_site_pages` names, with
the functions of the same module that they use.

Not seen: a value that a page hands on inside the whole form_dict, or reads by going through all of its items; one
read by a function of another module. `frappe.request.args` holds only text.
"""

from __future__ import annotations

import ast
import re
import sys
from collections.abc import Iterator, Mapping
from pathlib import Path

import escaping
import ratchet
import web_types

SENT = "this page's value from the request can be a list or an object: make it text with str(), or a number"
PAGE = re.compile(r"(?:^|/)(?:www|templates/pages)/.*\.py$")
HOOK = "public_site_pages"
MADE = frozenset({"str", "cstr", "int", "cint", "float", "flt", "bool", "sbool", "isinstance"})
# Asked of the whole form_dict; none of them is one value of it.
WHOLE = frozenset({"copy", "items", "keys", "update", "values"})
READS = frozenset({"get", "pop", "setdefault"})


def is_sent(node: ast.expr, names: set[str]) -> bool:
	"""Whether this is the form_dict itself, under its own name or one the module gave it."""
	match node:
		case ast.Attribute(attr="form_dict"):
			return True
		case ast.Name(id=name):
			return name == "form_dict" or name in names
		case ast.BoolOp(values=values):
			return any(is_sent(value, names) for value in values)
		case ast.Call(args=[*_, last]) if web_types.last_name(node) in {"cast", "dict", "_dict"}:
			return is_sent(last, names)
		case _:
			return False


def named(tree: ast.AST) -> set[str]:
	"""The names that stand for the form_dict here: `sent = frappe.form_dict`."""
	names: set[str] = set()
	while True:
		found = {
			target.id
			for node in ast.walk(tree)
			if isinstance(node, ast.Assign | ast.AnnAssign | ast.NamedExpr)
			and node.value is not None
			and is_sent(node.value, names)
			for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
			if isinstance(target, ast.Name)
		}
		if found <= names:
			return names
		names |= found


def values(tree: ast.AST, names: set[str]) -> Iterator[ast.expr]:
	"""Each place that reads one value out of it."""
	called = {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}
	for node in ast.walk(tree):
		match node:
			case ast.Call(func=ast.Attribute(value=whole, attr=attr)) if attr in READS and is_sent(
				whole, names
			):
				yield node
			case ast.Subscript(value=whole, ctx=ast.Load()) if is_sent(whole, names):
				yield node
			case ast.Attribute(value=whole, attr=attr, ctx=ast.Load()) if (
				attr not in WHOLE and id(node) not in called and is_sent(whole, names)
			):
				yield node
			case _:
				pass


def is_fixed(node: ast.expr) -> bool:
	return isinstance(node, ast.Constant) or (
		isinstance(node, ast.Tuple | ast.List | ast.Set) and all(is_fixed(each) for each in node.elts)
	)


def is_made(node: ast.AST, parents: Mapping[int, ast.AST]) -> bool:
	"""Whether what is read becomes text or a number, or is only looked at, before anything else has it."""
	parent = parents.get(id(node))
	match parent:
		case ast.Call() if node is not parent.func:
			name = web_types.last_name(parent)
			return name in MADE or (name == "cast" and is_made(parent, parents))
		case ast.Compare():
			return all(is_fixed(each) for each in (parent.left, *parent.comparators) if each is not node)
		case ast.IfExp() | ast.If() | ast.While() if node is parent.test:
			return True
		case ast.UnaryOp(op=ast.Not()) | ast.Assert() | ast.FormattedValue() | ast.Expr():
			return True
		case ast.BoolOp() | ast.IfExp():
			return is_made(parent, parents)
		case _:
			return False


def page_functions(text: str) -> set[str]:
	"""The functions that this hooks.py names as pages, in full."""
	return {
		value.value
		for node in ast.walk(ast.parse(text))
		if isinstance(node, ast.Assign | ast.AnnAssign)
		and node.value is not None
		and HOOK
		in map(web_types.last_name, [node.target] if isinstance(node, ast.AnnAssign) else node.targets)
		for row in ast.walk(node.value)
		if isinstance(row, ast.Dict)
		for key, value in zip(row.keys, row.values, strict=True)
		if isinstance(key, ast.Constant) and key.value == "serve"
		if isinstance(value, ast.Constant) and isinstance(value.value, str)
	}


def used_by(tree: ast.Module, first: set[str]) -> list[ast.AST]:
	"""These functions of a module, and the ones of the same module that they use."""
	own = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)}
	todo, done = sorted(first & own.keys()), list[str]()
	while todo:
		name = todo.pop()
		done.append(name)
		used = {node.id for node in ast.walk(own[name]) if isinstance(node, ast.Name)}
		todo += sorted((used & own.keys()) - {*done, *todo})
	return [own[name] for name in done]


def findings(texts: Mapping[str, str]) -> list[escaping.Finding]:
	serving = {
		name for path, text in texts.items() if path.endswith("/hooks.py") for name in page_functions(text)
	}
	found: list[escaping.Finding] = []
	for path, text in texts.items():
		module = path.removesuffix(".py").removesuffix("/__init__").replace("/", ".")
		own = {name.rpartition(".")[2] for name in serving if name.rpartition(".")[0] == module}
		if not own and not PAGE.search(path):
			continue
		tree = ast.parse(text)
		parents = {id(child): node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
		names, lines = named(tree), text.splitlines()
		for part in [tree] if PAGE.search(path) else used_by(tree, own):
			places = {value.lineno for value in values(part, names) if not is_made(value, parents)}
			found += [escaping.Finding(path, line, SENT, lines[line - 1]) for line in sorted(places)]
	return found


def main(argv: list[str]) -> int:
	if len(argv) not in (1, 2):
		print(__doc__)
		return ratchet.EXIT_USAGE
	root = Path(argv[0])
	paths = [path for path in escaping.shipped(root) if path.endswith(".py")]
	found = findings({path: (root / path).read_text(encoding="utf-8") for path in paths})
	if len(argv) == 2:
		found = escaping.owned(found, ratchet.read_fork(Path(argv[1])))
	for line in escaping.printed([], found):
		print(line)
	print(f"values of the request: {len(found)} found")
	return escaping.EXIT_FOUND if found else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
