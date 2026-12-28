# SPDX-License-Identifier: AGPL-3.0-or-later
"""The gate's check that Frappe can read what the app's web functions (`@frappe.whitelist()`) are given, that
every one the app's screens call is there, and that every record type says who may read it.

    web_types.py <root> [<fork lines>]    count what each module has; exit 1 when there is any
    SECURITY_DETAILS=1 web_types.py …     list each function and what is wrong with it: for a private run only

Frappe reads those types when the function is called (frappe/utils/typing_validations.py). So in a module with one:

- there is no `from __future__ import annotations`, which turns every type into text;
- none of the function's types is written in quotes;
- every name in them, the returned one's too, is imported or defined when the module runs, not only under TYPE_CHECKING.

Frappe also drops what follows "?" in an address when the body is JSON (make_form_dict in frappe/app.py), as
another service's calls are. So a web function that is open to guests and takes only POST has no argument that
the app itself puts into its address, unless the function, or a decorator of it that the app defines, reads
`request.args`. Where only a form is ever posted, say so above the function: `# address: <why>`.

A screen file (.js, .ts, .vue, .html) or a record's "method" that names one of the app's functions in full
names a web function that exists; else the button fails only when somebody presses it.

A DocType's file has a row in "permissions", except for a table inside another record (`istable`).

It also reports what resaved.py finds in the app's tests, a record saved again after a refused save, and what
imported.py finds everywhere: a name that is there for the type checker and not when the app runs.

Not seen: a function made a web function by other means than its decorator; a type that says less than the
function needs, such as `object`; a function for guests that doesn't name its methods; an address typed by hand
in the other service, or one whose code doesn't show that it goes to "/api/method/"; a function's name that a
screen puts together. A fork answers for the functions and the screens' names on its own lines.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from pathlib import Path
from typing import cast

import escaping
import imported
import ratchet
import resaved

FUTURE = "`from __future__ import annotations` turns this web function's types into text"
QUOTED = "a type of this web function is written in quotes"
UNKNOWN = "a type of this web function is imported only under TYPE_CHECKING"
ADDRESS = "this web function takes only POST, and an address of the app's names one of its arguments"
CALLED = "this screen calls a web function that isn't there"
READERS = "Name who may read it: with an empty list Frappe gives System Managers every right."

SCREENS = (".js", ".ts", ".vue", ".html")
# In quotes a name needs its module too: "app.word" is an event's name, or an object's.
NAMED = re.compile(r"""(?:["'`](?=\w+\.\w+\.)|/api/method/)([a-z_]\w*(?:\.[A-Za-z_]\w*)+)(?=["'`?&])""")
# What looks like a call in a screen and isn't: a comment, and the name of an object that frappe.provide makes
# for the app's scripts to share. Strings come first, for an address in one holds "//" too.
NO_CALL = re.compile(
	r"""\bfrappe\s*\.\s*provide\(\s*(["'`])[\w.]+\1"""
	r"""|(?P<string>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)"""
	r"""|//[^\n]*|/\*.*?\*/|<!--.*?-->""",
	re.S,
)
ASKED = re.compile(r"[?&]([A-Za-z_]\w*)=")
MARKER = re.compile(r"#\s*address:\s*[^\s#][^#]{9,}")
WORKED_OUT = "\0"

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


def arguments(function: Function) -> set[str]:
	given = function.args
	return {each.arg for each in (*given.posonlyargs, *given.args, *given.kwonlyargs)}


def guests_only_post(function: Function) -> bool:
	for decorator in function.decorator_list:
		if isinstance(decorator, ast.Call) and last_name(decorator) == "whitelist":
			said = {keyword.arg: ast.unparse(keyword.value) for keyword in decorator.keywords}
			if said.get("allow_guest") in ("True", "1") and said.get("methods") in ("['POST']", "('POST',)"):
				return True
	return False


def written(node: ast.expr, constants: Mapping[str, str]) -> str:
	"""A text as it reads, with the app's own constants filled in and a mark for each other value."""
	match node:
		case ast.Constant(value=str(text)):
			return text
		case ast.JoinedStr():
			return "".join(written(piece, constants) for piece in node.values)
		case ast.BinOp(left=left, op=ast.Add(), right=right):
			return written(left, constants) + written(right, constants)
		case ast.FormattedValue(value=value):
			return written(value, constants)
		case _:
			return constants.get(last_name(node), WORKED_OUT)


def constants_of(tree: ast.Module) -> dict[str, str]:
	"""The texts this module names once, at its top."""
	found: dict[str, str] = {}
	for node in tree.body:
		match node:
			case (
				ast.Assign(targets=[ast.Name(id=name)], value=value)
				| ast.AnnAssign(target=ast.Name(id=name), value=ast.expr() as value)
			) if WORKED_OUT not in (text := written(value, found)):
				found[name] = text
			case _:
				pass
	return found


def answered_by(address: str) -> str | None:
	"""The web function an address calls, "" where the code doesn't say which, None for any other address."""
	_site, calls, rest = address.partition("/api/method/")
	method = rest.partition("?")[0]
	return ("" if WORKED_OUT in method else method.rpartition(".")[2]) if calls else None


def encoded(node: ast.AST) -> set[str]:
	"""The names in each `urlencode({...})` of this piece of code."""
	return {
		str(key.value)
		for call in ast.walk(node)
		if isinstance(call, ast.Call) and last_name(call) == "urlencode" and call.args
		for key in (call.args[0].keys if isinstance(call.args[0], ast.Dict) else [])
		if isinstance(key, ast.Constant)
	}


def in_addresses(tree: ast.Module, constants: Mapping[str, str]) -> set[tuple[str, str]]:
	"""Each name this module puts after "?" or "&" in a web function's address, with that function."""
	names: set[tuple[str, str]] = set()
	done: set[int] = set()
	for node in ast.walk(tree):
		if id(node) in done or not isinstance(node, ast.Constant | ast.JoinedStr | ast.BinOp):
			continue
		address = written(node, constants)
		function = answered_by(address)
		if function is not None:
			names.update((function, name) for name in (*ASKED.findall(address), *encoded(node)))
			done.update(id(inner) for inner in ast.walk(node))
	return names


def address_readers(tree: ast.Module) -> set[str]:
	"""The functions that read an address's names from the request itself."""
	return {
		function.name
		for function in ast.walk(tree)
		if isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef)
		and any(
			isinstance(node, ast.Attribute) and node.attr == "args" and last_name(node.value) == "request"
			for node in ast.walk(function)
		)
	}


def is_marked(function: Function, lines: list[str]) -> bool:
	"""A comment above the function, or among its decorators, that says why its address is right."""
	first = min(decorator.lineno for decorator in function.decorator_list)
	return any(MARKER.search(line) for line in lines[max(first - 2, 0) : function.lineno])


def address_findings(texts: Mapping[str, str]) -> list[escaping.Finding]:
	"""For all modules of the app together: one builds the address, another answers it."""
	trees = {path: ast.parse(text) for path, text in texts.items()}
	own = {path: constants_of(tree) for path, tree in trees.items()}
	said = {(name, text) for constants in own.values() for name, text in constants.items()}
	times = Counter(name for name, _text in said)
	shared = {name: text for name, text in said if times[name] == 1}
	asked = {pair for path, tree in trees.items() for pair in in_addresses(tree, shared | own[path])}
	readers = {name for tree in trees.values() for name in address_readers(tree)}
	return [
		escaping.Finding(path, function.lineno, ADDRESS, f"{function.name}: {', '.join(sorted(lost))}")
		for path, tree in trees.items()
		for function in web_functions(tree)
		if (lost := arguments(function) & {name for answers, name in asked if answers in ("", function.name)})
		and guests_only_post(function)
		and not readers & {function.name, *map(last_name, function.decorator_list)}
		and not is_marked(function, texts[path].splitlines())
	]


def is_answered(name: str, trees: Mapping[str, ast.Module]) -> bool:
	"""Whether this full name may be called from outside. Two more pass: a module's own name, for a screen
	that adds the function's to it, and a name the module takes over from elsewhere."""
	path, _slash, function = name.replace(".", "/").rpartition("/")
	if {f"{path}/{function}.py", f"{path}/{function}/__init__.py"} & trees.keys():
		return True
	tree = trees.get(f"{path}.py") or trees.get(f"{path}/__init__.py")
	if tree is None:
		return False
	own = [node for node in tree.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)]
	taken_over = {name for name, _hidden in bound(tree.body)} - {node.name for node in own}
	# A decorator of an app's own that adds to frappe's is named after it, as in Insights.
	return function in taken_over | {
		node.name for node in own if any(last_name(one).endswith("whitelist") for one in node.decorator_list)
	}


def without_other_names(text: str) -> str:
	"""The screen with the same lines, but without the places that only look like a call."""
	return NO_CALL.sub(lambda found: found["string"] or "\n" * found[0].count("\n"), text)


def screen_findings(texts: Mapping[str, str], screens: Mapping[str, str]) -> list[escaping.Finding]:
	"""Each of the app's functions that a screen, or the "method" of a record, names and nobody can call."""
	trees = {path: ast.parse(text) for path, text in texts.items()}
	apps = {path.partition("/")[0] for path in texts if path.count("/") == 1 and path.endswith("/hooks.py")}
	return [
		escaping.Finding(path, number, CALLED, name)
		for path, text in screens.items()
		for number, line in enumerate(without_other_names(text).splitlines(), 1)
		if not path.endswith(".json") or '"method"' in line
		for name in NAMED.findall(line)
		if name.partition(".")[0] in apps and ".bundle." not in name and not is_answered(name, trees)
	]


def readers_findings(screens: Mapping[str, str]) -> list[escaping.Finding]:
	found: list[escaping.Finding] = []
	for path, text in screens.items():
		if not path.endswith(".json") or '"DocType"' not in text:
			continue
		loaded: object = json.loads(text)
		record = cast("dict[str, object]", loaded) if isinstance(loaded, dict) else {}
		if record.get("doctype") != "DocType":
			continue
		if record.get("istable") or record.get("permissions"):
			continue
		at = max(text.find('"permissions":'), 0)
		found.append(escaping.Finding(path, text.count("\n", 0, at) + 1, READERS, str(record.get("name"))))
	return found


def main(argv: list[str]) -> int:
	if len(argv) not in (1, 2):
		print(__doc__)
		return ratchet.EXIT_USAGE
	root = Path(argv[0])
	paths = escaping.shipped(root)
	texts = {path: (root / path).read_text(encoding="utf-8") for path in paths if path.endswith(".py")}
	drawn = [path for path in paths if path.endswith((*SCREENS, ".json"))]
	screens = {path: (root / path).read_text(encoding="utf-8") for path in drawn}
	found = [finding for path, text in texts.items() for finding in module_findings(path, text)]
	found += address_findings(texts) + screen_findings(texts, screens) + readers_findings(screens)
	own = [path for path in ratchet.own_files(root) if path.endswith(".py") and not path.startswith("tools/")]
	code = {path: (root / path).read_text(encoding="utf-8") for path in own}
	found += resaved.findings({path: text for path, text in code.items() if ratchet.is_test_path(path)})
	found += imported.findings(root, code)
	if len(argv) == 2:
		found = escaping.owned(found, ratchet.read_fork(Path(argv[1])))
	for line in escaping.printed([], found):
		print(line)
	print(f"web types: {len(found)} found")
	return escaping.EXIT_FOUND if found else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
