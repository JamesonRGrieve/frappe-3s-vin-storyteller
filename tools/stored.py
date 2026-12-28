# SPDX-License-Identifier: AGPL-3.0-or-later
"""The gate's check that a permission hook asks the stored record too, and not only the one it is given.

    stored.py <root> [<fork lines>]      count what each module has; exit 1 when there is any
    SECURITY_DETAILS=1 stored.py …       name each function: for a private run only

Frappe asks for the right to save before it has read the stored record (`_save` in frappe/model/document.py), so a
function in the hook `has_permission` is given the values of the form. One that decides by a field asks both: the
document it was given, and the stored one. zephyrex_core has a helper for each way to write it:

    return allowed_both(doc, is_mine)       # the rule holds for both
    stored = as_stored(doc) or doc          # the values as they are in the database

A finding is a function of the app's own that reads a field of the document, itself or through the app's functions it
hands the document to, and never reads the stored one. Right as they are: a function that reads only the document's
name; one that asks `zephyrex_core.companies.has_permission`, which looks at both; one that reads the record again by
its name; the hook of a record type of the app's that only a System Manager may write; and one that reads only fields
with "Set Only Once", which Frappe refuses to change on a save. If the type also gives a right to the owner only
(`if_owner`), such a hook is named apart: Frappe takes the owner of the form for that, and the field says nothing about
it. Where the given values are right, say so above the function: `# stored: <why>`.

Not seen: a function that reads one field from the stored record and another only from the given one; what a function
of another app does with the document, or one of the app's reads by a field name that it is given; a function whose name
hooks.py puts together in more than plain texts; a customization that takes "Set Only Once" away; a method that works on
the document of a form without a save, for which "Set Only Once" is no check. A fork answers for the functions on its
own lines.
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

GIVEN_ONLY = "this permission hook decides by the document it is given; ask the stored one too"
OWNER_ONLY = "its fields can't change once set, but the type has a right for the owner only, whom the form names; ask the stored one"
HOOK = "has_permission"
MARKER = re.compile(r"#\s*stored:\s*[^\s#][^#]{9,}")
HELPERS = frozenset({"as_stored", "allowed_both", "get_doc_before_save"})
CORE = "zephyrex_core.companies"
READS = frozenset(
	{
		"get_value",
		"get_values",
		"get_cached_value",
		"get_doc",
		"get_cached_doc",
		"get_lazy_doc",
		"get_all",
	}
)
# What a document says of itself that no form can change into another record's.
FIXED = frozenset({"name", "doctype", "meta", "flags"})
ALONE = frozenset({"System Manager", "Administrator"})
DEEPEST = 6

type Function = ast.FunctionDef | ast.AsyncFunctionDef


@dataclass
class Module:
	path: str
	lines: list[str]
	functions: dict[str, Function]
	taken_over: dict[str, str]


def module_name(path: str) -> str:
	return path.removesuffix(".py").removesuffix("/__init__").replace("/", ".")


def read_module(path: str, text: str) -> Module:
	"""Its functions, and the full name of each thing it imports, wherever in the file."""
	tree = ast.parse(text)
	name = module_name(path)
	package = name.split(".") if path.endswith("/__init__.py") else name.split(".")[:-1]
	taken_over: dict[str, str] = {}
	for node in ast.walk(tree):
		if isinstance(node, ast.ImportFrom):
			above = package[: len(package) - node.level + 1] if node.level else []
			source = ".".join([*above, *([node.module] if node.module else [])])
			taken_over |= {alias.asname or alias.name: f"{source}.{alias.name}" for alias in node.names}
		elif isinstance(node, ast.Import):
			taken_over |= {alias.asname: alias.name for alias in node.names if alias.asname}
	functions = {
		node.name: node for node in tree.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
	}
	return Module(path, text.splitlines(), functions, taken_over)


def assigned(tree: ast.Module) -> Iterator[tuple[str, ast.expr]]:
	"""Each name that a module gives a value at its top."""
	for node in tree.body:
		match node:
			case (
				ast.Assign(targets=[ast.Name(id=name)], value=value)
				| ast.AnnAssign(target=ast.Name(id=name), value=ast.expr() as value)
			):
				yield name, value
			case _:
				pass


def constants(tree: ast.Module, known: dict[str, str]) -> dict[str, str]:
	"""The texts that a module names at its top, beside the `known` ones."""
	found = dict(known)
	for name, value in assigned(tree):
		said = ratchet.plain_text(value, found)
		if said is not None:
			found[name] = said
	return found


def known_texts(tree: ast.Module, texts: Mapping[str, str]) -> dict[str, str]:
	"""The texts that a module's names stand for: its own, and those it takes over from another module of the app."""
	known: dict[str, str] = {}
	for node in tree.body:
		if isinstance(node, ast.ImportFrom) and node.module:
			there = constants(ast.parse(texts.get(f"{node.module.replace('.', '/')}.py", "")), {})
			known |= {name.asname or name.name: there[name.name] for name in node.names if name.name in there}
	return constants(tree, known)


def hooked(text: str, texts: Mapping[str, str]) -> dict[str, set[str]]:
	"""Each function that hooks.py names for this hook, with the record types it is for; "" for one it can't read."""
	tree = ast.parse(text)
	known = known_texts(tree, texts)
	found: dict[str, set[str]] = {}
	for name, hook in assigned(tree):
		for one in ast.walk(hook) if name == HOOK else ():
			if isinstance(one, ast.Dict):
				for key, value in zip(one.keys, one.values, strict=True):
					function, record_type = ratchet.plain_text(value, known), ratchet.plain_text(key, known)
					if function:
						found.setdefault(function, set()).add(record_type or "")
			elif isinstance(one, ast.Call) and one.args:
				function = ratchet.plain_text(one.args[-1], known)
				if function:
					found.setdefault(function, set()).add("")
	return found


@dataclass
class Kind:
	"""What a record type of the app's says of itself."""

	closed: bool
	constant: set[str]
	for_owners: bool


def objects(value: object) -> list[dict[str, object]]:
	return [row for row in value if ratchet.is_object(row)] if ratchet.is_array(value) else []


def own_types(records: Mapping[str, str]) -> dict[str, Kind]:
	"""Of each: whether nobody but a System Manager may write it, which fields stay as they were first set, and whether a
	row of its rights is for the owner only."""
	found: dict[str, Kind] = {}
	for text in records.values():
		record: object = json.loads(text) if '"DocType"' in text else None
		if not ratchet.is_object(record) or record.get("doctype") != "DocType":
			continue
		rows = objects(record.get("permissions"))
		writers = {row.get("role") for row in rows if row.get("write") or row.get("create")}
		constant = {
			str(field.get("fieldname"))
			for field in objects(record.get("fields"))
			if field.get("set_only_once")
		}
		for_owners = any(row.get("if_owner") for row in rows)
		found[str(record.get("name"))] = Kind(writers <= ALONE, constant, for_owners)
	return found


def judged(given: set[str], types: set[str], own: Mapping[str, Kind]) -> str:
	"""What is wrong with a hook that reads these fields of the given document and never the stored one."""
	open_types = [own.get(name) for name in types if name not in own or not own[name].closed]
	if not given or not open_types:
		return ""
	if any(kind is None or not given <= kind.constant for kind in open_types):
		return GIVEN_ONLY
	return OWNER_ONLY if any(kind and kind.for_owners for kind in open_types) else ""


class App:
	def __init__(self, texts: Mapping[str, str]) -> None:
		self.modules = {module_name(path): read_module(path, text) for path, text in texts.items()}

	def find(self, full: str) -> tuple[Module, Function] | None:
		"""A function by its full name, also where the module it is named in took it over from another."""
		for _step in range(DEEPEST):
			where, _dot, name = full.rpartition(".")
			module = self.modules.get(where)
			if module is None:
				return None
			if name in module.functions:
				return module, module.functions[name]
			full = module.taken_over.get(name, "")
		return None

	def full_name(self, module: Module, called: ast.expr) -> str:
		"""What a call names, as far as the module's own functions and imports say it."""
		written = ast.unparse(called)
		first, dot, rest = written.partition(".")
		if first in module.taken_over:
			return module.taken_over[first] + dot + rest
		return f"{module_name(module.path)}.{written}" if written in module.functions else written

	def looks_at(self, module: Module, function: Function, at: int, depth: int = 0) -> tuple[set[str], bool]:
		"""Which fields of its argument number `at` this function reads, and whether it reads the stored record."""
		names = arguments(function)
		if at >= len(names) or depth > DEEPEST:
			return set(), False
		documents, keys = {names[at]}, set[str]()
		for node in ast.walk(function):
			match node:
				case ast.Assign(targets=[ast.Name(id=name)], value=value):
					source = (
						value.args[-1]
						if isinstance(value, ast.Call) and last_name(value) == "cast"
						else value
					)
					if is_word(source, documents):
						documents.add(name)
					elif names_it(source, documents, keys):
						keys.add(name)
				case _:
					pass
		given, stored = set[str](), False
		for node in ast.walk(function):
			given |= {field} if (field := field_of(node, documents)) else set()
			if isinstance(node, ast.Call):
				one = self.call(module, node, documents, keys, depth)
				given, stored = given | one[0], stored or one[1]
		return given, stored

	def call(
		self, module: Module, node: ast.Call, documents: set[str], keys: set[str], depth: int
	) -> tuple[set[str], bool]:
		full = self.full_name(module, node.func)
		name = full.rpartition(".")[2]
		if name in HELPERS or full.startswith(f"{CORE}."):
			return set(), True
		words = [*node.args, *(word.value for word in node.keywords)]
		by_name = any(names_it(word, documents, keys) for word in words)
		if name in READS and by_name:
			return set(), True
		there = self.find(full)
		if there is None:
			return set(), False
		inner, function = there
		named = arguments(function)
		places = [at for at, word in enumerate(node.args) if is_word(word, documents)]
		places += [
			named.index(word.arg)
			for word in node.keywords
			if is_word(word.value, documents) and word.arg in named
		]
		answers = [self.looks_at(inner, function, at, depth + 1) for at in places]
		# A function that is given the record's name can read what is stored under it.
		stored = by_name and reads(function)
		return set[str]().union(*(answer[0] for answer in answers)), stored or any(
			answer[1] for answer in answers
		)


def arguments(function: Function) -> list[str]:
	given = function.args
	return [each.arg for each in (*given.posonlyargs, *given.args, *given.kwonlyargs)]


def last_name(node: ast.expr) -> str:
	match node:
		case ast.Call(func=func):
			return last_name(func)
		case ast.Attribute(attr=name) | ast.Name(id=name):
			return name
		case _:
			return ""


def is_word(node: ast.expr, names: set[str]) -> bool:
	return isinstance(node, ast.Name) and node.id in names


def names_it(node: ast.expr, documents: set[str], keys: set[str]) -> bool:
	"""Whether the expression has the document's name in it: `doc.name`, `doc.get("name")`, `{"parent": str(doc.name)}`."""
	for one in ast.walk(node):
		match one:
			case ast.Attribute(value=value, attr="name") if is_word(value, documents):
				return True
			case ast.Call(
				func=ast.Attribute(value=value, attr="get"), args=[ast.Constant(value="name"), *_]
			) if is_word(value, documents):
				return True
			case ast.Name(id=name) if name in keys:
				return True
			case _:
				pass
	return False


def field_of(node: ast.AST, documents: set[str]) -> str:
	"""The field that `doc.status`, `doc.get("status")` or `getattr(doc, "status")` reads, or ""; a method of the
	document's is none."""
	match node:
		case (
			ast.Call(func=ast.Attribute(value=value, attr="get"), args=[ast.Constant(value=str(field)), *_])
			| ast.Call(func=ast.Name(id="getattr"), args=[value, ast.Constant(value=str(field)), *_])
			| ast.Attribute(value=value, attr=field)
		):
			return (
				field
				if is_word(value, documents) and field not in FIXED | {"get", "is_new", *HELPERS}
				else ""
			)
		case _:
			return ""


def reads(function: Function) -> bool:
	return any(
		isinstance(node, ast.Call) and last_name(node) in READS | HELPERS for node in ast.walk(function)
	)


def is_marked(module: Module, function: Function) -> bool:
	first = min([function.lineno, *(decorator.lineno for decorator in function.decorator_list)])
	return any(MARKER.search(line) for line in module.lines[max(first - 2, 0) : function.lineno])


def findings(texts: Mapping[str, str], records: Mapping[str, str]) -> Iterator[escaping.Finding]:
	app = App(texts)
	own = own_types(records)
	for path, text in texts.items():
		if path.count("/") != 1 or not path.endswith("/hooks.py"):
			continue
		for full, types in hooked(text, texts).items():
			there = app.find(full)
			if there is None:
				continue
			module, function = there
			names = arguments(function)
			given, stored = app.looks_at(module, function, names.index("doc") if "doc" in names else 0)
			wrong = judged(given, types, own)
			if wrong and not stored and not is_marked(module, function):
				yield escaping.Finding(module.path, function.lineno, wrong, function.name)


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
	found = list(dict.fromkeys(findings(texts, {path: read[path] for path in read.keys() - texts.keys()})))
	if len(argv) == 2:
		found = escaping.owned(found, ratchet.read_fork(Path(argv[1])))
	for line in escaping.printed([], found):
		print(line)
	print(f"stored records: {len(found)} found")
	return escaping.EXIT_FOUND if found else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
