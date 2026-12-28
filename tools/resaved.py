# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests that save a record again after Frappe refused to save it, without reading it again first.

The refused save has already set `modified` on the object in memory: in frappe/model/document.py, `_save`
calls `set_user_and_timestamp` before `check_if_latest` and before the app's own checks. So the next save of
the same object ends in a TimestampMismatchError. A test that expects it to pass fails; one that expects any
ValidationError passes, whatever the app does. `doc.reload()` or a new read into the name puts both right.

web_types.py runs this with its own checks. Each function is read from top to bottom, a loop twice. A helper
such as `self.refused(doc, "Reasons")` counts as what its own body does with the record.

Not reported: a refused insert, since nothing is stored yet; a PermissionError, which Frappe mostly raises
before it sets the time. Reported though it would pass: a save that is refused only after the record was
written, in on_update or on_submit.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

import escaping

AGAIN = "this record is saved again after a refused save; reload() it first"
REFUSED_AGAIN = "after a refused save the timestamp refuses this one, not the app; reload() the record first"

SAVES = {"save", "submit", "cancel"}
READS = {"reload", "load_from_db"}
# The arguments before the function that has to fail.
RAISES = {"assertRaises": 1, "assertRaisesRegex": 2}
PERMISSION = "PermissionError"

type Function = ast.FunctionDef | ast.AsyncFunctionDef


@dataclass(frozen=True)
class Helper:
	"""What a function of the tests does with the records it is given, and whether it gives back a new one."""

	parameters: tuple[str, ...]
	refused: frozenset[str]
	saved: frozenset[str]
	new: bool


def called(node: ast.expr) -> str:
	return node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else ""


def record(node: ast.expr) -> str:
	"""The record's name in the test, `doc` or `self.doc`; nothing for one that has no name."""
	return ast.unparse(node) if isinstance(node, ast.Name | ast.Attribute) else ""


def expected(node: ast.expr) -> str:
	"""The error that an assertRaises waits for; nothing for any other call."""
	if isinstance(node, ast.Call) and called(node.func) in RAISES and node.args:
		return called(node.args[0]) or "one of several"
	return ""


def calls_in(node: ast.AST) -> list[ast.Call]:
	"""The calls of one statement in the order they are made. A function written there runs later."""
	found: list[ast.Call] = []
	for child in ast.iter_child_nodes(node):
		if not isinstance(child, ast.Lambda):
			found += calls_in(child)
	return [*found, node] if isinstance(node, ast.Call) else found


class Reader:
	"""Reads one function, and keeps the records whose last save was refused."""

	def __init__(self, helpers: Mapping[str, Helper]) -> None:
		self.helpers = helpers
		self.new: set[str] = set()
		self.refused: set[str] = set()
		self.saved: set[str] = set()
		self.gives_new = False
		self.found: set[tuple[int, str, str]] = set()

	def is_new(self, value: ast.expr | None) -> bool:
		"""Whether this gives a record that isn't stored yet."""
		if not isinstance(value, ast.Call):
			return value is not None and record(value) in self.new
		name = called(value.func)
		if name == "cast" and value.args:
			return self.is_new(value.args[-1])
		if name == "get_doc":
			return len(value.args) < 2 and not any(isinstance(one, ast.Constant) for one in value.args)
		return name in {"new_doc", "copy_doc"} or (name in self.helpers and self.helpers[name].new)

	def save(self, name: str, line: int, refusing: bool) -> None:
		if name in self.refused:
			self.found.add((line, REFUSED_AGAIN if refusing else AGAIN, name))
		if not refusing:
			self.saved.add(name)
			self.refused.discard(name)
			self.new.discard(name)
		elif name and name not in self.new:
			self.refused.add(name)

	def use(self, function: ast.expr, given: ast.Call, before: int, refusing: bool) -> None:
		"""One call of `function`, with the arguments of `given` after the first `before`."""
		name, arguments = called(function), given.args[before:]
		on = record(function.value) if isinstance(function, ast.Attribute) else ""
		if name in SAVES and not arguments:
			self.save(on, given.lineno, refusing)
		elif name in READS:
			self.refused.discard(on)
		elif name == "insert" and not refusing:
			self.new.discard(on)
		elif name in self.helpers:
			helper = self.helpers[name]
			values = dict(zip(helper.parameters, arguments, strict=False))
			values |= {word.arg: word.value for word in given.keywords if word.arg}
			for parameter, value in values.items():
				if parameter in helper.refused | helper.saved:
					self.save(record(value), given.lineno, refusing or parameter in helper.refused)

	def expression(self, node: ast.AST | None, refusing: bool = False) -> None:
		for call in calls_in(node) if node else []:
			before = RAISES.get(called(call.func), 0)
			if not before:
				self.use(call.func, call, 0, refusing)
			elif len(call.args) > before and expected(call) != PERMISSION:
				self.use(call.args[before], call, before + 1, True)

	def forget(self, target: ast.expr) -> None:
		names = {record(node) for node in ast.walk(target) if isinstance(node, ast.expr)}
		if isinstance(target, ast.Attribute) and target.attr != "modified":
			names = {record(target)}
		self.refused -= names
		self.new -= names

	def assign(self, targets: list[ast.expr], value: ast.expr | None) -> None:
		new = self.is_new(value)
		for target in targets:
			self.forget(target)
			if new:
				self.new.add(record(target))

	def one_of(self, ways: Iterable[list[ast.stmt]]) -> None:
		"""Only one way is taken: a record counts as refused when it is so after each of them."""
		refused, new = set(self.refused), set(self.new)
		ends: list[set[str]] = []
		for way in ways:
			self.refused = set(refused)
			self.read(way)
			ends.append(self.refused)
			new |= self.new
		self.refused, self.new = set[str].intersection(*ends), new

	def read(self, body: list[ast.stmt], refusing: bool = False) -> None:
		"""Of a body that has to fail, the last statement is the one that does."""
		for node in body:
			self.statement(node, refusing and node is body[-1])

	def statement(self, node: ast.stmt, refusing: bool) -> None:
		match node:
			case ast.With() | ast.AsyncWith():
				for item in node.items:
					self.expression(item.context_expr)
					if item.optional_vars:
						self.forget(item.optional_vars)
				errors = {expected(item.context_expr) for item in node.items} - {""}
				if PERMISSION in errors:
					self.read(node.body[:-1])
				else:
					self.read(node.body, refusing or bool(errors))
			case ast.For() | ast.AsyncFor():
				self.expression(node.iter)
				for _time in range(2):
					self.forget(node.target)
					self.read(node.body)
				self.read(node.orelse)
			case ast.If():
				self.expression(node.test)
				self.one_of([node.body, node.orelse])
			case ast.Try():
				self.one_of([[*node.body, *node.orelse], *(handler.body for handler in node.handlers)])
				self.read(node.finalbody)
			case ast.Match():
				self.one_of([[], *(case.body for case in node.cases)])
			case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.ClassDef():
				pass
			case ast.Assign() | ast.AnnAssign():
				self.expression(node.value, refusing)
				self.assign(node.targets if isinstance(node, ast.Assign) else [node.target], node.value)
			case ast.Return():
				self.expression(node.value, refusing)
				self.gives_new = self.gives_new or self.is_new(node.value)
			case _:
				self.expression(node, refusing)


def functions(tree: ast.Module) -> list[Function]:
	return [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)]


def helpers_of(trees: Iterable[ast.Module]) -> dict[str, Helper]:
	"""By name. Two functions of one name count only where they do the same."""
	found: dict[str, Helper] = {}
	different: set[str] = set()
	for function in (function for tree in trees for function in functions(tree)):
		names = [argument.arg for argument in (*function.args.posonlyargs, *function.args.args)]
		names = [name for name in names if name not in ("self", "cls")]
		reader = Reader({})
		reader.read(function.body)
		given = frozenset(names)
		one = Helper(tuple(names), given & reader.refused, given & reader.saved, reader.gives_new)
		if found.setdefault(function.name, one) != one:
			different.add(function.name)
	return {name: one for name, one in found.items() if name not in different}


def findings(texts: Mapping[str, str]) -> list[escaping.Finding]:
	"""For all test modules of the app together: a helper is often in another file."""
	trees = {path: ast.parse(text) for path, text in texts.items()}
	shared = helpers_of(trees.values())
	found: list[escaping.Finding] = []
	for path, tree in trees.items():
		helpers = shared | helpers_of([tree])
		places: set[tuple[int, str, str]] = set()
		for function in functions(tree):
			reader = Reader(helpers)
			reader.read(function.body)
			places |= reader.found
		found += [escaping.Finding(path, line, said, name) for line, said, name in sorted(places)]
	return found
