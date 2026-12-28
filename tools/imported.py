# SPDX-License-Identifier: AGPL-3.0-or-later
"""Names that are there for the type checker, and not when the app runs.

Two mistakes the type checker can't see, and that stop the module, or the function, the moment it runs:

- a module takes a name from Frappe, from an app or from itself that isn't there: `Row` is in the stubs only
  (tools/types/python), so a test file that imported it stopped every test of its app;
- a name imported only under `if TYPE_CHECKING:` is used by code that runs: `list[Line]()`, a base class,
  a decorator, a default. A type after ":" or "->" is only read when somebody asks for it; for a web function
  web_types.py looks at those, for a hook's function ratchet.py.

web_types.py runs this with its own checks. It reads the files of Frappe and of the apps beside it, and runs none
of them. An app or a library that isn't installed is left alone, as is an import that the code expects to fail
(`try: … except ImportError:`).

Not seen: a name reached through its module, as in `frappe.db.no_such`; a function that uses a name of its own
before it is given; a module that makes its names while it runs (`__getattr__`, `globals()`).
"""

from __future__ import annotations

import ast
import importlib.util
from collections.abc import Iterable, Iterator, Mapping
from pathlib import Path

import escaping

NOT_THERE = "this name isn't there when the app runs; one that only the stubs have goes under TYPE_CHECKING"
ONLY_TYPES = "this name is imported only under TYPE_CHECKING, and the code here uses it when it runs"

NOTHING: frozenset[str] = frozenset()
# What every module has.
ALWAYS = frozenset({"__all__", "__doc__", "__file__", "__name__", "__package__", "__path__", "__spec__"})
EXPECTED = {"ImportError", "ModuleNotFoundError", "Exception", "BaseException"}

KINDS = (ast.TypeVar, ast.ParamSpec, ast.TypeVarTuple)

type Function = ast.FunctionDef | ast.AsyncFunctionDef


# ---- what a piece of code binds and uses when it runs


def name_of(node: ast.AST | None) -> str:
	return node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else ""


def for_types(node: ast.If) -> bool:
	return name_of(node.test) == "TYPE_CHECKING"


def blocks(node: ast.stmt) -> Iterator[ast.stmt]:
	"""The statements directly inside this one, its `except` and `case` parts included."""
	for child in ast.iter_child_nodes(node):
		if isinstance(child, ast.stmt):
			yield child
		elif isinstance(child, ast.ExceptHandler | ast.match_case):
			yield from child.body


def run(body: Iterable[ast.stmt]) -> Iterator[ast.stmt]:
	"""Each statement that runs with these, without those only the type checker reads. What a function or a class
	holds is a matter of its own."""
	for node in body:
		yield node
		if isinstance(node, ast.If) and for_types(node):
			yield from run(node.orelse)
		elif not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
			yield from run(blocks(node))


def worked_out(node: ast.AST) -> Iterator[ast.expr]:
	"""What this statement itself works out as it runs: no types, and nothing of the statements inside it."""
	match node:
		case ast.FunctionDef() | ast.AsyncFunctionDef():
			yield from (*node.decorator_list, *node.args.defaults)
			yield from (default for default in node.args.kw_defaults if default is not None)
		case ast.ClassDef():
			yield from (*node.decorator_list, *node.bases, *(keyword.value for keyword in node.keywords))
		case ast.AnnAssign(target=target, value=ast.expr() as value):
			yield from (target, value)
		case ast.AnnAssign() | ast.TypeAlias():
			pass
		case _:
			for child in ast.iter_child_nodes(node):
				if isinstance(child, ast.expr):
					yield child
				elif not isinstance(child, ast.stmt):
					yield from worked_out(child)


def caught(pattern: ast.pattern) -> Iterator[str]:
	for node in ast.walk(pattern):
		match node:
			case (
				ast.MatchAs(name=str(name)) | ast.MatchStar(name=str(name)) | ast.MatchMapping(rest=str(name))
			):
				yield name
			case _:
				pass


def bound(statements: Iterable[ast.stmt]) -> set[str]:
	"""Every name these statements give a value. One of a comprehension or a lambda counts too: the same name may
	mean something else there, so nothing is said about it."""
	names: set[str] = set()
	for node in statements:
		match node:
			case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name) | ast.ClassDef(name=name):
				names.add(name)
			case ast.Import() | ast.ImportFrom():
				names.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
			case ast.TypeAlias(name=ast.Name(id=name)):
				names.add(name)
			case ast.Global() | ast.Nonlocal():
				names.update(node.names)
			case ast.Try() | ast.TryStar():
				names.update(handler.name for handler in node.handlers if handler.name)
			case ast.Match():
				names.update(name for case in node.cases for name in caught(case.pattern))
			case _:
				pass
		for inner in (inner for value in worked_out(node) for inner in ast.walk(value)):
			if isinstance(inner, ast.Name) and isinstance(inner.ctx, ast.Store):
				names.add(inner.id)
			elif isinstance(inner, ast.arg):
				names.add(inner.arg)
	return names


def given_to(node: Function | ast.ClassDef) -> set[str]:
	"""The parameters of a function, and the names in the square brackets after a function's or a class's own."""
	kinds = {each.name for each in node.type_params if isinstance(each, KINDS)}
	if isinstance(node, ast.ClassDef):
		return kinds
	return kinds | {each.arg for each in ast.walk(node.args) if isinstance(each, ast.arg)}


def misused(
	body: Iterable[ast.stmt],
	hidden: frozenset[str] = NOTHING,
	around: frozenset[str] = NOTHING,
	given: Iterable[str] = (),
) -> Iterator[tuple[int, str]]:
	"""Each use, with its line, of a name that is there only for types. `hidden` are such names of the code around
	this one, `around` the names that are really there, `given` a function's own parameters."""
	statements = list(run(body))
	there = around | bound(statements) | set(given)
	only_types = (node for node in statements if isinstance(node, ast.If) and for_types(node))
	hidden = (hidden | bound(inner for node in only_types for inner in run(node.body))) - there
	for node in statements:
		for used in (inner for value in worked_out(node) for inner in ast.walk(value)):
			if isinstance(used, ast.Name) and used.id in hidden:
				yield used.lineno, used.id
		if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
			yield from misused(node.body, hidden, there, given_to(node))


# ---- what a module takes from another


def may_fail(node: ast.AST) -> bool:
	"""Whether the code expects an import in here to fail."""
	match node:
		case ast.Try():
			errors = [handler.type for handler in node.handlers]
		case ast.With():
			errors = [item.context_expr for item in node.items]
		case _:
			return False
	return any(error is None or EXPECTED & {name_of(one) for one in ast.walk(error)} for error in errors)


def imports(nodes: Iterable[ast.AST]) -> Iterator[ast.Import | ast.ImportFrom]:
	"""Every import that runs and has to work, wherever it stands."""
	for node in nodes:
		if isinstance(node, ast.Import | ast.ImportFrom):
			yield node
		elif isinstance(node, ast.If) and for_types(node):
			yield from imports(node.orelse)
		elif not may_fail(node):
			yield from imports(ast.iter_child_nodes(node))


def taken_from(node: ast.ImportFrom, path: Path) -> str:
	"""The full name of the module this import names, for the file at `path`, seen from the folder its app is in."""
	module = node.module or ""
	if not node.level:
		return module
	return ".".join((*path.parents[node.level - 1].parts, *filter(None, [module])))


def source(folder: Path) -> Path:
	"""The file of the module at this place. A folder without an __init__.py, such as an app's public/, gives way to
	a file of the same name."""
	package = folder / "__init__.py"
	return package if package.is_file() else folder.with_name(f"{folder.name}.py")


class Installed:
	"""The app itself, Frappe and the apps beside it, read as files."""

	def __init__(self, root: Path) -> None:
		self.root = root
		self.apps: dict[str, Path | None] = {}
		self.known: dict[Path, frozenset[str] | None] = {}

	def app(self, name: str) -> Path | None:
		"""The folder of a Frappe app; None for a library, or for an app that isn't here."""
		if name not in self.apps:
			spec = importlib.util.find_spec(name) if name else None
			places = [self.root / name, *map(Path, (spec and spec.submodule_search_locations) or ())]
			self.apps[name] = next(
				(place for place in places if name and (place / "hooks.py").is_file()), None
			)
		return self.apps[name]

	def has(self, module: str, name: str) -> bool:
		"""Whether the module is there and has the name; for "", only whether it is there. Yes where nobody can say."""
		app, *rest = module.split(".")
		top = self.app(app)
		if top is None:
			return True
		folder = top.joinpath(*rest)
		if name and ((folder / name).is_dir() or (folder / f"{name}.py").is_file()):
			return True
		file = source(folder)
		if not name or not file.is_file():
			return file.is_file() or (folder.is_dir() and not name)
		names = self.names(file, top.parent)
		return names is None or name in names

	def names(self, file: Path, above: Path) -> frozenset[str] | None:
		"""What the module has once it has run; None where only running it would tell."""
		if file not in self.known:
			self.known[file] = NOTHING  # for two modules that take everything from each other
			self.known[file] = self.read(file, above)
		return self.known[file]

	def read(self, file: Path, above: Path) -> frozenset[str] | None:
		tree = ast.parse(file.read_text(encoding="utf-8"))
		found = ALWAYS | bound(run(tree.body))
		for node in ast.walk(tree):
			match node:
				case ast.Global():
					found |= set(node.names)
				case ast.Call() if name_of(node.func) == "globals":
					return None
				case ast.ImportFrom(names=[ast.alias(name="*")]):
					app, *rest = taken_from(node, file.relative_to(above)).split(".")
					top = self.app(app)
					other = source((top or above / app).joinpath(*rest))
					more = self.names(other, top.parent) if top and other.is_file() else None
					if more is None:
						return None
					found |= more
				case _:
					pass
		return None if "__getattr__" in found else found


def missing(path: str, tree: ast.Module, installed: Installed) -> Iterator[tuple[int, str]]:
	for node in imports([tree]):
		for alias in node.names:
			if isinstance(node, ast.Import):
				module, name = alias.name, ""
			else:
				module, name = taken_from(node, Path(path)), alias.name.strip("*")
			if not installed.has(module, name):
				yield node.lineno, f"{module}.{name}".rstrip(".")


def findings(root: Path, texts: Mapping[str, str]) -> list[escaping.Finding]:
	installed = Installed(root)
	trees = {path: ast.parse(text) for path, text in texts.items()}
	return [
		escaping.Finding(path, line, message, name)
		for path, tree in trees.items()
		for message, found in ((NOT_THERE, missing(path, tree, installed)), (ONLY_TYPES, misused(tree.body)))
		for line, name in found
	]
