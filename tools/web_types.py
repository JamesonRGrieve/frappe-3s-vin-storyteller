# SPDX-License-Identifier: AGPL-3.0-or-later
"""The gate's check that Frappe can read the types of the app's web functions (`@frappe.whitelist()`).

    web_types.py <root> [<fork lines>]    count what each tracked module has; exit 1 when there is any
    SECURITY_DETAILS=1 web_types.py …     list each function and what is wrong with it: for a private run only

Frappe reads those types when the function is called (frappe/utils/typing_validations.py). So in a module with one:

- there is no `from __future__ import annotations`, which turns every type into text;
- none of the function's types is written in quotes;
- every name in them, the returned one's too, is imported or defined when the module runs, not only under TYPE_CHECKING.

Not seen: a function made a web function by other means than its decorator, and a type that says less than the function
needs, such as `object`. A fork answers for the functions on its own lines.
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path

import escaping
import ratchet

FUTURE = "`from __future__ import annotations` turns this web function's types into text"
QUOTED = "a type of this web function is written in quotes"
UNKNOWN = "a type of this web function is imported only under TYPE_CHECKING"

type Function = ast.FunctionDef | ast.AsyncFunctionDef


def last_name(node: ast.expr) -> str:
	"""The name something goes by, whatever it is reached through."""
	if isinstance(node, ast.Call):
		return last_name(node.func)
	if isinstance(node, ast.Attribute):
		return node.attr
	return node.id if isinstance(node, ast.Name) else ""


def web_functions(tree: ast.Module) -> list[Function]:
	return [
		node
		for node in ast.walk(tree)
		if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
		and any(last_name(decorator) == "whitelist" for decorator in node.decorator_list)
	]


def types_are_text(tree: ast.Module) -> bool:
	return any(
		isinstance(node, ast.ImportFrom)
		and node.module == "__future__"
		and any(name.name == "annotations" for name in node.names)
		for node in tree.body
	)


def types_of(function: Function) -> Iterator[ast.expr]:
	given = function.args
	for each in (*given.posonlyargs, *given.args, *given.kwonlyargs, given.vararg, given.kwarg):
		if each is not None and each.annotation is not None:
			yield each.annotation
	if function.returns is not None:
		yield function.returns


def parts(annotation: ast.expr) -> Iterator[ast.expr]:
	"""The names and quoted texts of a type. The words of a Literal and the notes of an Annotated are no types."""
	if isinstance(annotation, ast.Name | ast.Constant):
		yield annotation
	inner: Iterable[ast.AST] = ast.iter_child_nodes(annotation)
	if isinstance(annotation, ast.Subscript):
		kind = last_name(annotation.value)
		if kind == "Literal":
			inner = [annotation.value]
		elif kind == "Annotated" and isinstance(annotation.slice, ast.Tuple):
			inner = [annotation.value, annotation.slice.elts[0]]
	for child in inner:
		if isinstance(child, ast.expr):
			yield from parts(child)


def bound(body: Iterable[ast.stmt]) -> Iterator[tuple[str, bool]]:
	"""Each name these statements bind, and whether only a type checker sees it."""
	for node in body:
		match node:
			case ast.Import() | ast.ImportFrom():
				yield from (((name.asname or name.name).split(".")[0], False) for name in node.names)
			case ast.If():
				checker = last_name(node.test) == "TYPE_CHECKING"
				yield from ((name, checker or only) for name, only in bound(node.body))
				yield from bound(node.orelse)
			case ast.Try():
				yield from bound([*node.body, *node.orelse, *node.finalbody])
				for handler in node.handlers:
					yield from bound(handler.body)
			case ast.ClassDef():
				yield node.name, False
				yield from bound(node.body)
			case ast.TypeAlias(name=ast.Name(id=name)) | ast.AnnAssign(target=ast.Name(id=name)):
				yield name, False
			case ast.Assign():
				yield from ((target.id, False) for target in node.targets if isinstance(target, ast.Name))
			case _:
				pass


def problems(function: Function, hidden: set[str]) -> Iterator[str]:
	found = [part for annotation in types_of(function) for part in parts(annotation)]
	if any(isinstance(part, ast.Constant) and isinstance(part.value, str) for part in found):
		yield QUOTED
	if any(isinstance(part, ast.Name) and part.id in hidden for part in found):
		yield UNKNOWN


def module_findings(path: str, text: str) -> list[escaping.Finding]:
	tree = ast.parse(text)
	everywhere = [FUTURE] if types_are_text(tree) else []
	names = list(bound(tree.body))
	hidden = {name for name, only in names if only} - {name for name, only in names if not only}
	return [
		escaping.Finding(path, function.lineno, message, function.name)
		for function in web_functions(tree)
		for message in (*everywhere, *problems(function, hidden))
	]


def main(argv: list[str]) -> int:
	if len(argv) not in (1, 2):
		print(__doc__)
		return ratchet.EXIT_USAGE
	root = Path(argv[0])
	found = [
		finding
		for path in escaping.tracked(root)
		if path.endswith(".py")
		for finding in module_findings(path, (root / path).read_text(encoding="utf-8"))
	]
	if len(argv) == 2:
		found = escaping.owned(found, ratchet.read_fork(Path(argv[1])))
	for line in escaping.printed([], found):
		print(line)
	print(f"web types: {len(found)} found")
	return escaping.EXIT_FOUND if found else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
