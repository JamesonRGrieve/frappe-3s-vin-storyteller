# SPDX-License-Identifier: AGPL-3.0-or-later
"""The gate's check that nothing is looked for by an empty list on a field that can be empty.

    empty_lists.py <root> <apps folder> [<fork lines>]    count what each file has; exit 1 when there is any
    SECURITY_DETAILS=1 empty_lists.py …                   name each place: for a private run only

    orders = frappe.get_all("Sales Order", filters={"customer": customer}, pluck="name")
    frappe.db.set_value("Task", {"sales_order": ["in", orders]}, "status", "Cancelled")

Frappe turns an empty list into `[""]`, and its "in" then finds every record whose field is empty as well (`func_in` in
frappe/database/operator_map.py). So with no orders, every task without an order is cancelled here. That holds for each
way of asking: get_all, get_list, get_value, exists, count, set_value, delete. Don't ask when there is nothing to ask for:

    if orders:
        frappe.db.set_value(…)

A finding is a list that can be empty and that nothing above asks about, for a field that can be empty. Where every
record without a value is meant, say so on the line or the one above it: `# empty: <why>`, or write `["", None]`.

Right as they are: a field that is never empty (the name, the parent, a required one); a filter that also asks for names
or parents by a list; and a lookup that fetches the field it looks for, whose caller sees which records have none.

Not seen: a list, a field or a record type that can't be read from the file (a function's argument, another app's type
beside Frappe's and ERPNext's in the apps folder); "not in"; filters built by a function. A fork answers for its own lines.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

import escaping
import ratchet

EMPTY = (
	"an empty list also finds every record whose field is empty; don't ask when there is nothing to ask for"
)
MARKER = re.compile(r"#\s*empty:\s*[^\s#][^#]{9,}")
READS = frozenset({"get_all", "get_list", "get_values"})
ASKS = READS | {"get_value", "exists", "count", "delete", "set_value", "get_last_doc"}
# Where a call says which fields it fetches: by name, or as its third argument.
FETCHED = frozenset({"fields", "pluck", "fieldname"})
NUMBERS = frozenset({"Check", "Float", "Int", "Currency", "Percent"})
LAYOUT = frozenset(
	{"Section Break", "Column Break", "Tab Break", "HTML", "Button", "Heading", "Table", "Fold"}
)
# Calls whose result is empty exactly when what they are given is.
SAME = frozenset({"sorted", "list", "set", "tuple", "frozenset", "fromkeys", "keys", "cast", "reversed"})
FOUND = READS | {"sql", "sql_list", "run"}
BOUND = frozenset({"name", "parent"})
DEEPEST = 8

type Fields = dict[str, set[str]]


# ---- which fields can be empty


def fields_that_can_be_empty(texts: Iterable[str]) -> Fields:
	"""By record type, from the files of DocTypes and Custom Fields."""
	found: Fields = {}
	for text in texts:
		if '"DocType"' not in text and '"Custom Field"' not in text:
			continue
		data: object = json.loads(text)
		for record in data if ratchet.is_array(data) else [data]:
			if not ratchet.is_object(record):
				continue
			rows, owner = record.get("fields"), record.get("name")
			if record.get("doctype") == "Custom Field":
				rows, owner = [record], record.get("dt")
			elif record.get("doctype") != "DocType":
				continue
			fields = found.setdefault(str(owner), set())
			for row in rows if ratchet.is_array(rows) else []:
				if not ratchet.is_object(row) or row.get("reqd") or row.get("not_nullable"):
					continue
				if row.get("fieldtype") not in NUMBERS | LAYOUT:
					fields.add(str(row.get("fieldname")))
	return found


# ---- what the names of a module stand for


def module_name(path: str) -> str:
	return path.removesuffix(".py").removesuffix("/__init__").replace("/", ".")


class Names:
	"""The constants of the app's modules."""

	def __init__(self, trees: Mapping[str, ast.Module]) -> None:
		self.values: dict[str, dict[str, ast.expr]] = {}
		self.imports: dict[str, dict[str, str]] = {}
		for path, tree in trees.items():
			module = module_name(path)
			package = module.split(".") if path.endswith("/__init__.py") else module.split(".")[:-1]
			values = self.values.setdefault(module, {})
			imports = self.imports.setdefault(module, {})
			for node in ast.walk(tree):
				if isinstance(node, ast.ImportFrom):
					above = package[: len(package) - node.level + 1] if node.level else []
					source = ".".join([*above, *([node.module] if node.module else [])])
					imports |= {one.asname or one.name: f"{source}.{one.name}" for one in node.names}
			for node in tree.body:
				match node:
					case (
						ast.Assign(targets=[ast.Name(id=name)], value=value)
						| ast.AnnAssign(target=ast.Name(id=name), value=ast.expr() as value)
					):
						values[name] = value
					case _:
						pass
			self.imports[module] = imports

	def value(self, module: str, node: ast.expr | None) -> tuple[str, ast.expr] | None:
		"""The constant that a name stands for, with the module it stands in."""
		match node:
			case ast.Name(id=name):
				full = f"{module}.{name}" if name in self.values.get(module, {}) else ""
				full = full or self.imports.get(module, {}).get(name, "")
			case ast.Attribute(value=ast.Name(id=name), attr=there):
				full = f"{self.imports.get(module, {}).get(name, '')}.{there}"
			case _:
				return None
		for _step in range(DEEPEST):
			where, _dot, name = full.rpartition(".")
			if name in self.values.get(where, {}):
				return where, self.values[where][name]
			full = self.imports.get(where, {}).get(name, "")
		return None

	def text(self, module: str, node: ast.expr | None, depth: int = 0) -> str:
		"""The text that this expression says; nothing where it can't be read."""
		if isinstance(node, ast.Constant):
			return node.value if isinstance(node.value, str) else ""
		found = self.value(module, node) if depth < DEEPEST else None
		return self.text(found[0], found[1], depth + 1) if found else ""


def name_of(node: ast.AST) -> str:
	return escaping.called(node) if isinstance(node, ast.Call) else ""


def named(node: ast.AST) -> set[str]:
	return {one.id for one in ast.walk(node) if isinstance(one, ast.Name)}


# ---- can this list be empty, and does something above ask about it?


def says_nothing(node: ast.expr) -> bool:
	"""`[]`, `[""]`, `("",)` or `[None]`."""
	return isinstance(node, ast.List | ast.Tuple | ast.Set) and all(
		isinstance(one, ast.Constant) and one.value in ("", None) for one in node.elts
	)


def source_of(call: ast.Call) -> ast.expr | None:
	"""What `sorted(x)`, `cast("list[str]", x)` or `x.keys()` is made from."""
	if call.args:
		return call.args[-1] if name_of(call) == "cast" else call.args[0]
	return call.func.value if isinstance(call.func, ast.Attribute) else None


def filters_nothing_out(node: ast.expr) -> ast.expr | None:
	"""What a comprehension without a condition goes over: it is empty exactly when that is."""
	match node:
		case (
			ast.ListComp(generators=[loop])
			| ast.SetComp(generators=[loop])
			| ast.GeneratorExp(generators=[loop])
			| ast.DictComp(generators=[loop])
		) if not loop.ifs:
			return loop.iter
		case _:
			return None


@dataclass
class Place:
	"""A function with what stands above each piece of it, and what its names stand for."""

	module: str
	names: Names
	up: Mapping[ast.AST, ast.AST]
	known: Mapping[str, ast.expr]
	changed: set[str]

	def text(self, node: ast.expr | None) -> str:
		return self.names.text(self.module, node)

	def can_be_empty(self, node: ast.expr, depth: int = 0) -> bool:
		"""Only where the file shows it; what can't be read counts as filled."""
		if depth > DEEPEST:
			return False

		def ask(one: ast.expr) -> bool:
			return self.can_be_empty(one, depth + 1)

		match node:
			case ast.List(elts=parts) | ast.Tuple(elts=parts) | ast.Set(elts=parts):
				# A "" beside others is meant so.
				return says_nothing(node) or all(
					isinstance(one, ast.Starred) and ask(one.value) for one in parts
				)
			case ast.Dict(keys=keys):
				return not keys
			case ast.BoolOp(op=ast.Or(), values=[*before, last]) if says_nothing(last):
				# Whoever writes `or [""]` knows that it can be empty.
				return not any(self.is_filled(one) for one in before)
			case ast.BoolOp(op=ast.Or(), values=parts):
				return all(map(ask, parts))
			case ast.BoolOp(values=parts):
				return any(map(ask, parts))
			case ast.IfExp(body=body, orelse=orelse):
				return ask(body) or ask(orelse)
			case ast.BinOp(op=ast.Add() | ast.BitOr(), left=left, right=right):
				return ask(left) and ask(right)
			case ast.BinOp(op=ast.Sub() | ast.BitAnd()):
				return True
			case ast.ListComp() | ast.SetComp() | ast.GeneratorExp() | ast.DictComp():
				source = filters_nothing_out(node)
				return source is None or ask(source)
			case ast.NamedExpr(value=value):
				return ask(value)
			case ast.Call() if name_of(node) in FOUND:
				return True
			case ast.Call() if name_of(node) in SAME:
				source = source_of(node)
				return source is None or ask(source)
			case ast.Name(id=name) if name in self.known and name not in self.changed:
				return ask(self.known[name])
			case _:
				return False

	def is_filled(self, node: ast.expr) -> bool:
		"""Whether the file shows that it can't be empty. What `[*rows]` holds is as unknown as `rows`."""
		if not isinstance(node, ast.List | ast.Tuple | ast.Set):
			return False
		return any(not isinstance(one, ast.Starred) or self.is_filled(one.value) for one in node.elts)

	def sources(self, node: ast.expr, depth: int = 0) -> Iterator[str]:
		"""The expressions that are empty exactly when this one is."""
		yield ast.unparse(node)
		further: list[ast.expr | None] = [filters_nothing_out(node)]
		match node:
			case ast.BoolOp(op=ast.Or(), values=[first, last]) if says_nothing(last):
				further = [first]
			case ast.List(elts=[ast.Starred(value=value)]) | ast.Tuple(elts=[ast.Starred(value=value)]):
				further = [value]
			case ast.NamedExpr(target=target, value=value):
				further = [target, value]
			case ast.Call() if name_of(node) in SAME:
				further = [source_of(node)]
			case ast.Name(id=name) if name not in self.changed:
				further = [self.known.get(name)]
			case _:
				pass
		for one in further:
			if one is not None and depth < DEEPEST:
				yield from self.sources(one, depth + 1)

	def is_asked_about(self, node: ast.AST, wanted: ast.expr) -> bool:
		"""Whether a condition on the way here has to do with the list: then a person thought of it."""
		about = named(wanted) | {one for one in self.sources(wanted) if one.isidentifier()}
		at = node
		while at in self.up:
			above = self.up[at]
			if any(about & named(test) for test in tests(above, at)):
				return True
			at = above
		return False


def tests(above: ast.AST, at: ast.AST) -> Iterator[ast.expr]:
	"""What was asked before `at` is reached."""
	match above:
		case ast.If(test=test) | ast.While(test=test) | ast.IfExp(test=test) if at is not test:
			yield test
		case ast.BoolOp(values=parts):
			yield from parts[: next(place for place, one in enumerate(parts) if one is at)]
		case ast.ListComp() | ast.SetComp() | ast.GeneratorExp() | ast.DictComp():
			for loop in above.generators:
				yield from loop.ifs if loop is not at else []
		case _:
			pass
	for block in ("body", "orelse", "finalbody"):
		statements: object = getattr(above, block, None)
		if not ratchet.is_array(statements) or at not in statements:
			continue
		for earlier in statements[: statements.index(at)]:
			if isinstance(earlier, ast.Assert) or (isinstance(earlier, ast.If) and leaves(earlier.body)):
				yield earlier.test


def leaves(body: list[ast.stmt]) -> bool:
	match body[-1]:
		case ast.Return() | ast.Raise() | ast.Continue() | ast.Break():
			return True
		case ast.Expr(value=value):
			return name_of(value) == "throw"
		case _:
			return False


# ---- which record type and field is it for?


def assigned(function: ast.AST) -> tuple[dict[str, ast.expr], set[str]]:
	"""What each name of a function stands for, and the names given a value more than once or from outside."""
	values: dict[str, ast.expr] = {}
	changed: set[str] = set()
	for node in ast.walk(function):
		targets: list[ast.expr] = []
		value: ast.expr | None = None
		match node:
			case ast.Assign():
				targets, value = node.targets, node.value
			case ast.AnnAssign() | ast.NamedExpr():
				targets, value = [node.target], node.value
			case ast.AugAssign() | ast.For() | ast.comprehension():
				changed |= named(node.target)
			case ast.arg():
				changed.add(node.arg)
			case ast.Call(
				func=ast.Attribute(value=ast.Name(id=name), attr="append" | "extend" | "add" | "update")
			):
				changed.add(name)
			case _:
				pass
		for target in targets:
			if isinstance(target, ast.Name) and value is not None:
				if target.id in values:
					changed.add(target.id)
				values[target.id] = value
			else:
				changed |= named(target)
	return values, changed


@dataclass
class Use:
	"""A call that a condition reaches, with the record type and the field that the condition is for."""

	call: ast.Call
	doctype: str
	field: str


def uses(node: ast.expr, place: Place, function: ast.AST, depth: int = 0) -> Iterator[Use]:
	"""Where a condition goes: a filter's value, a row of filters, or a name that is one of these later."""
	field, doctype, holder = "", "", ""
	if isinstance(node, ast.List | ast.Tuple) and len(node.elts) > 2:
		field = place.text(node.elts[-3])
		doctype = place.text(node.elts[-4]) if len(node.elts) == 4 else ""
	at: ast.AST = node
	while at in place.up and at is not function and not holder:
		child, at = at, place.up[at]
		match at:
			case ast.Dict(keys=keys, values=values) if child in values:
				pairs = list(zip(keys, values, strict=True))
				if any(is_bound(place.text(key), value) for key, value in pairs if value is not child):
					return
				field = field or next(place.text(key) for key, value in pairs if value is child)
			case ast.Call() if name_of(at) in ASKS:
				given = {word.arg: word.value for word in at.keywords}
				first = at.args[0] if at.args else given.get("doctype") or given.get("dt")
				yield Use(at, doctype or place.text(first), field)
				return
			case ast.Assign(targets=[target]) | ast.AnnAssign(target=target) | ast.AugAssign(target=target):
				if isinstance(target, ast.Subscript):
					field = field or place.text(target.slice)
					target = target.value
				holder = ast.unparse(target)
			case _:
				pass
	for one in ast.walk(function) if holder and depth < 3 else ():
		if not isinstance(one, ast.Name | ast.Attribute) or not isinstance(one.ctx, ast.Load):
			continue
		if ast.unparse(one) != holder or isinstance(place.up.get(one), ast.Subscript | ast.Attribute):
			continue
		for use in uses(one, place, function, depth + 1):
			yield Use(use.call, doctype or use.doctype, field or use.field)


def is_bound(field: str, value: ast.expr) -> bool:
	"""`"name": ["in", names]` beside it: only those records can be found, and an empty list there finds none."""
	return field in BOUND and wanted_by(value) is not None


def wanted_by(node: ast.AST) -> ast.expr | None:
	"""The list in `["in", names]`, `["field", "in", names]` or `["Type", "field", "in", names]`."""
	match node:
		case (
			ast.List(elts=[*_before, ast.Constant(value=str() as how), wanted])
			| ast.Tuple(elts=[*_before, ast.Constant(value=str() as how), wanted])
		) if how.lower() == "in" and len(node.elts) <= 4:
			return wanted
		case _:
			return None


def fetches(use: Use, place: Place) -> bool:
	"""Whether the caller is given the field that it looked for, and so sees which records have none."""
	if name_of(use.call) not in READS:
		return False
	given = [word.value for word in use.call.keywords if word.arg in FETCHED]
	given += use.call.args[2:3]
	for one in given:
		whole = place.known.get(one.id, one) if isinstance(one, ast.Name) else one
		there = place.names.value(place.module, whole)
		for part in ast.walk(there[1] if there else whole):
			text = place.text(part) if isinstance(part, ast.expr) else ""
			if text == "*" or text.partition(" as ")[0].strip("`") == use.field:
				return True
	return False


# ---- the files


def outermost(node: ast.AST, up: Mapping[ast.AST, ast.AST]) -> ast.AST:
	"""The function a piece of code stands in, or the whole file."""
	found: ast.AST | None = None
	at = node
	while at in up:
		at = up[at]
		if isinstance(at, ast.FunctionDef | ast.AsyncFunctionDef):
			found = at
	return found or at


def is_marked(lines: list[str], line: int) -> bool:
	return any(MARKER.search(one) for one in lines[max(line - 2, 0) : line])


def findings(texts: Mapping[str, str], fields: Fields) -> Iterator[escaping.Finding]:
	trees = {path: ast.parse(text) for path, text in texts.items()}
	names = Names(trees)
	for path, tree in trees.items():
		lines = texts[path].splitlines()
		up = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
		for node in ast.walk(tree):
			wanted = wanted_by(node)
			if wanted is None or not isinstance(node, ast.expr) or is_marked(lines, node.lineno):
				continue
			function = outermost(node, up)
			place = Place(module_name(path), names, up, *assigned(function))
			if means_it(wanted) or not place.can_be_empty(wanted) or place.is_asked_about(node, wanted):
				continue
			for use in uses(node, place, function):
				can_be_empty = use.field in fields.get(use.doctype, set[str]())
				if can_be_empty and not fetches(use, place) and not place.is_asked_about(use.call, wanted):
					source = f"{name_of(use.call)} {use.doctype}.{use.field} in {ast.unparse(wanted)}"
					yield escaping.Finding(path, node.lineno, EMPTY, source)


def means_it(wanted: ast.expr) -> bool:
	"""`["", None]`, `[""]`: whoever writes that wants the records without a value."""
	return says_nothing(wanted) and isinstance(wanted, ast.List | ast.Tuple | ast.Set) and bool(wanted.elts)


def is_record(path: str) -> bool:
	return path.endswith(".json") and any(part in path for part in ("/doctype/", "/fixtures/", "/custom/"))


def main(argv: list[str]) -> int:
	if len(argv) not in (2, 3):
		print(__doc__)
		return ratchet.EXIT_USAGE
	root, apps = Path(argv[0]), Path(argv[1])
	own = escaping.shipped(root)
	records = [root / path for path in own if is_record(path)]
	for app in ("frappe", "erpnext"):
		records += sorted((apps / app / app).rglob("doctype/*/*.json"))
	fields = fields_that_can_be_empty(path.read_text(encoding="utf-8") for path in records)
	texts = {path: (root / path).read_text(encoding="utf-8") for path in own if path.endswith(".py")}
	found = list(dict.fromkeys(findings(texts, fields)))
	if len(argv) == 3:
		found = escaping.owned(found, ratchet.read_fork(Path(argv[2])))
	for line in escaping.printed([], found):
		print(line)
	print(f"empty lists: {len(found)} found")
	return escaping.EXIT_FOUND if found else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
