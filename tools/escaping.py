#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The gate's check that pages, emails and prints show values as text.

    escaping.py <root> [<fork lines>]    count what each tracked file prints unescaped; exit 1 when there is any
    SECURITY_DETAILS=1 escaping.py …     list each line and what is wrong with it: for a private run only, since a
                                         forge's log can be read by anyone

Frappe's templates don't escape by themselves, so each value needs `| e`. The check reads Jinja's and Python's own
syntax trees:

- In a template (www, templates, web templates, emails, notifications, print formats; also the ones kept in a
  record's JSON), every `{{ … }}` is fixed text, a number, or ends in a filter or call that escapes.
- A page's title that isn't fixed text needs the page's own title block with `| e`.
- The title of `respond_as_web_page`, `redirect_to_message`, `throw` and `msgprint`, and the label of
  `get_link_to_form`, are fixed text or escaped: Frappe prints them as they are. (It cleans the messages themselves.)

HTML that was cleaned on the server is marked on its line, with the reason: `{# html: cleaned by sanitize_html on
save #}` in a template, `# html: …` in Python.

A template Jinja can't read is a script's own template, drawn in the browser: it is named and left out. With a fork's
lines (ratchet.py forklines) only the findings on those lines count.
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from jinja2 import Environment, TemplateSyntaxError, nodes

import ratchet

EXIT_FOUND = 1
UNREAD = "not read, Jinja refuses it"

PAGE_FOLDERS = frozenset({"www", "templates"})
TEMPLATE_FOLDERS = PAGE_FOLDERS | {"web_template", "email", "emails", "notification", "print_format"}
TEMPLATE_SUFFIXES = frozenset({".html", ".jinja", ".jinja2"})
RECORD_FOLDERS = frozenset({"fixtures", "web_template", "notification", "print_format", "email_template"})
# The fields of a standard record that Frappe renders with Jinja and prints as HTML.
RECORD_TEMPLATES = {
	"Email Template": ("response", "response_html"),
	"Notification": ("message",),
	"Print Format": ("html",),
	"Web Template": ("template",),
}

MARKER = re.compile(r"(?:\{#|#)\s*html:\s*[^\s#}][^#}]{9,}")
ESCAPING_FILTERS = frozenset(
	{"e", "escape", "forceescape", "tojson", "int", "float", "length", "count", "round"}
)
TRANSLATORS = frozenset({"_", "__"})
ESCAPING_CALLS = frozenset({"escape_html", "escape", "cint", "flt", "int", "float", "len"})
RENDERED_CALLS = frozenset({"include_script", "include_style", "super", "caller"})
LOOP_NUMBERS = frozenset({"index", "index0", "revindex", "revindex0", "length", "first", "last"})
FRAPPE_PAGES = frozenset({"templates/web.html", "templates/base.html"})
# Frappe prints these arguments as HTML: function → (position, name, what it is).
PRINTED_ARGUMENTS = {
	"respond_as_web_page": (0, "title", "page title"),
	"redirect_to_message": (0, "title", "page title"),
	"get_link_to_form": (2, "label", "link label"),
	"msgprint": (1, "title", "message title"),
	"throw": (2, "title", "message title"),
}


@dataclass(frozen=True)
class Finding:
	path: str
	line: int
	message: str
	source: str

	@property
	def file(self) -> str:
		"""The file alone: a record's template has the record's name after it."""
		return self.path.partition(" [")[0]

	def __str__(self) -> str:
		return f"{self.path}:{self.line}: {self.message}: {self.source.strip()[:160]}"


@dataclass(frozen=True)
class Drawn:
	"""What this template calls for HTML that is itself checked: its macros and the ones it imports."""

	macros: set[str] = field(default_factory=set[str])
	modules: set[str] = field(default_factory=set[str])


def tracked(root: Path) -> list[str]:
	listing = subprocess.run(
		["git", "-c", "safe.directory=*", "-C", str(root), "ls-files", "-z"],
		capture_output=True,
		check=True,
		text=True,
		timeout=60,
	).stdout
	paths = [path for path in listing.split("\0") if path and not ratchet.unscanned(path)]
	return [path for path in paths if not path.startswith("tools/") and not ratchet.is_test_path(path)]


# ---- templates


def drawn_names(tree: nodes.Template) -> Drawn:
	drawn = Drawn(macros={macro.name for macro in tree.find_all(nodes.Macro)})
	for found in tree.find_all(nodes.FromImport):
		drawn.macros.update(name if isinstance(name, str) else name[1] for name in found.names)
	drawn.modules.update(found.target for found in tree.find_all(nodes.Import))
	return drawn


def call_is_text(call: nodes.Call, drawn: Drawn) -> bool:
	target = call.node
	if isinstance(target, nodes.Name):
		if target.name in TRANSLATORS:
			return bool(call.args) and isinstance(call.args[0], nodes.Const)
		return target.name in ESCAPING_CALLS | RENDERED_CALLS | drawn.macros
	if not isinstance(target, nodes.Getattr):
		return False
	if target.attr == "format":
		given = [*call.args, *(pair.value for pair in call.kwargs)]
		return is_text(target.node, drawn) and all(is_text(each, drawn) for each in given)
	if isinstance(target.node, nodes.Name) and target.node.name in drawn.modules | {"self"}:
		return True
	return target.attr in ESCAPING_CALLS


def is_text(node: nodes.Node, drawn: Drawn) -> bool:
	"""Whether what the expression prints holds no markup of a value's own."""
	match node:
		case nodes.Const() | nodes.TemplateData() | nodes.Compare() | nodes.Not() | nodes.Test():
			return True
		case nodes.Filter():
			return node.name in ESCAPING_FILTERS
		case nodes.Call():
			return call_is_text(node, drawn)
		case nodes.Getattr():
			return (
				isinstance(node.node, nodes.Name) and node.node.name == "loop" and node.attr in LOOP_NUMBERS
			)
		case nodes.CondExpr():
			return is_text(node.expr1, drawn) and (node.expr2 is None or is_text(node.expr2, drawn))
		case nodes.Concat():
			return all(is_text(each, drawn) for each in node.nodes)
		case nodes.And() | nodes.Or() | nodes.Add() | nodes.Mod():
			return is_text(node.left, drawn) and is_text(node.right, drawn)
		case _:
			return False


def template_findings(path: str, text: str) -> list[Finding]:
	"""The values a template prints unescaped. Raises TemplateSyntaxError for a text Jinja can't read."""
	tree = Environment().parse(text)
	drawn = drawn_names(tree)
	lines = text.splitlines()
	found: list[Finding] = []
	for output in tree.find_all(nodes.Output):
		for node in output.nodes:
			if not is_text(node, drawn) and not MARKER.search(source := lines[node.lineno - 1]):
				found.append(Finding(path, node.lineno, "a value printed without | e", source))
	return found


def own_title(text: str) -> bool:
	"""Whether the page's title isn't printed by Frappe's own block: the page has its own, extends another of our pages,
	or is a whole document (template_page.py:200)."""
	if "</body>" in text:
		return True
	tree = Environment().parse(text)
	for parent in tree.find_all(nodes.Extends):
		if isinstance(parent.template, nodes.Const) and parent.template.value not in FRAPPE_PAGES:
			return True
	return any(
		block.name == "title"
		and not any(
			isinstance(call.node, nodes.Name) and call.node.name == "super"
			for call in block.find_all(nodes.Call)
		)
		for block in tree.find_all(nodes.Block)
	)


def record_templates(path: str, text: str) -> Iterator[tuple[str, str]]:
	"""(where, template) for each template a record file keeps."""
	data: object = json.loads(text)
	for record in data if ratchet.is_array(data) else [data]:
		if not ratchet.is_object(record) or record.get("print_format_type") == "JS":
			continue
		for name in RECORD_TEMPLATES.get(str(record.get("doctype")), ()):
			value = record.get(name)
			if isinstance(value, str) and value:
				yield f"{path} [{record.get('name')}: {name}]", value


# ---- Python


def called(call: ast.Call) -> str:
	"""The function's own name, whatever module it is reached through."""
	match call.func:
		case ast.Name(id=name) | ast.Attribute(attr=name):
			return name
		case _:
			return ""


def is_fixed(node: ast.expr, escaped: bool) -> bool:
	"""Whether the expression is fixed text; with `escaped`, escaped values count too."""
	match node:
		case ast.Constant():
			return True
		case ast.JoinedStr(values=parts) | ast.BoolOp(values=parts):
			return all(is_fixed(part, escaped) for part in parts)
		case ast.FormattedValue(value=value):
			return is_fixed(value, escaped)
		case ast.IfExp(body=body, orelse=orelse):
			return is_fixed(body, escaped) and is_fixed(orelse, escaped)
		case ast.BinOp(left=left, right=right):
			return is_fixed(left, escaped) and is_fixed(right, escaped)
		case ast.Call(func=ast.Attribute(value=words, attr="format"), args=args, keywords=keywords):
			given = [*args, *(keyword.value for keyword in keywords)]
			return is_fixed(words, escaped) and all(is_fixed(each, escaped) for each in given)
		case ast.Call(args=args):
			name = called(node)
			if name == "_":
				return bool(args) and isinstance(args[0], ast.Constant)
			return escaped and name in ESCAPING_CALLS
		case _:
			return False


def argument(call: ast.Call, position: int, name: str) -> ast.expr | None:
	if len(call.args) > position:
		return call.args[position]
	return next((keyword.value for keyword in call.keywords if keyword.arg == name), None)


def is_context(node: ast.expr) -> bool:
	return isinstance(node, ast.Name) and node.id == "context"


def names_title(target: ast.expr) -> bool:
	"""`context.title` or `context["title"]`."""
	match target:
		case ast.Attribute(value=holder, attr="title"):
			return is_context(holder)
		case ast.Subscript(value=holder, slice=ast.Constant(value="title")):
			return is_context(holder)
		case _:
			return False


def titles_in(node: ast.expr | None) -> list[ast.expr]:
	"""The title a dict written out in the source gives a page."""
	if not isinstance(node, ast.Dict):
		return []
	pairs = zip(node.keys, node.values, strict=True)
	return [value for key, value in pairs if isinstance(key, ast.Constant) and key.value == "title"]


def page_titles(tree: ast.Module) -> Iterator[ast.expr]:
	"""Every expression a page's Python gives its title."""
	for node in ast.walk(tree):
		match node:
			case ast.Assign(targets=targets, value=value) if any(names_title(target) for target in targets):
				yield value
			case ast.Return(value=value):
				yield from titles_in(value)
			case ast.Call(func=ast.Attribute(value=holder, attr="update")) if is_context(holder):
				for given in node.args:
					yield from titles_in(given)
				yield from (keyword.value for keyword in node.keywords if keyword.arg == "title")
			case _:
				pass


def python_findings(path: str, text: str, prints_title: bool) -> list[Finding]:
	"""What a module hands Frappe to print. `prints_title`: its page leaves the title to Frappe's own block."""
	lines = text.splitlines()
	found: list[Finding] = []

	def add(node: ast.expr, message: str) -> None:
		if not any(MARKER.search(line) for line in lines[node.lineno - 1 : node.end_lineno]):
			found.append(Finding(path, node.lineno, message, lines[node.lineno - 1]))

	tree = ast.parse(text)
	for node in ast.walk(tree):
		if isinstance(node, ast.Call) and (printed := PRINTED_ARGUMENTS.get(called(node))):
			position, name, what = printed
			value = argument(node, position, name)
			if value is not None and not is_fixed(value, escaped=True):
				add(value, f"a {what} that is neither fixed text nor escaped")
	for title in page_titles(tree) if prints_title else ():
		if not is_fixed(title, escaped=False):
			add(title, "a page title Frappe prints: give the page its own title block with | e")
	return found


def page_module(path: str) -> str:
	"""The module that gives a page its values: beside it under www and templates/pages, or the DocType's controller."""
	page = PurePosixPath(path)
	if page.parent.name == "templates" and page.parent.parent.parent.name == "doctype":
		folder = page.parent.parent
		return str(folder / f"{folder.name}.py")
	return str(page.with_name(f"{page.stem.replace('-', '_')}.py"))


# ---- the run


def findings(root: Path, unread: list[Finding]) -> list[Finding]:
	"""What the tracked files print unescaped. The templates Jinja refuses go into `unread`."""
	found: list[Finding] = []
	paths = tracked(root)
	prints_title: set[str] = set()

	def read(where: str, text: str) -> None:
		try:
			found.extend(template_findings(where, text))
		except TemplateSyntaxError as error:
			unread.append(Finding(where, error.lineno, UNREAD, error.message or ""))

	for path in paths:
		file = PurePosixPath(path)
		folders = set(file.parts[:-1])
		if file.suffix in TEMPLATE_SUFFIXES and folders & TEMPLATE_FOLDERS:
			text = (root / path).read_text(encoding="utf-8")
			before = len(unread)
			read(path, text)
			if folders & PAGE_FOLDERS and len(unread) == before and not own_title(text):
				prints_title.add(page_module(path))
		elif file.suffix == ".json" and folders & RECORD_FOLDERS:
			for where, template in record_templates(path, (root / path).read_text(encoding="utf-8")):
				read(where, template)
	for path in paths:
		if path.endswith(".py"):
			text = (root / path).read_text(encoding="utf-8")
			found.extend(python_findings(path, text, path in prints_title))
	return found


def owned(found: list[Finding], fork: ratchet.Fork) -> list[Finding]:
	"""The findings on a fork's own lines. A record's template has no lines of its own in the file, so a record the fork
	changed counts whole."""

	def owns(finding: Finding) -> bool:
		if finding.file != finding.path:
			return finding.file in fork.lines
		return fork.owns(finding.path, finding.line)

	return [finding for finding in found if owns(finding)]


def printed(unread: list[Finding], found: list[Finding]) -> list[str]:
	"""Each finding in a private run, else how many each file has."""
	if ratchet.details_shown():
		return [str(finding) for finding in [*unread, *found]]
	lines = [f"{file}: {UNREAD}" for file in dict.fromkeys(finding.file for finding in unread)]
	lines += [f"{file}: {count} found" for file, count in Counter(finding.file for finding in found).items()]
	return [*lines, ratchet.HOW_TO_SEE] if found else lines


def main(argv: list[str]) -> int:
	if len(argv) not in (1, 2):
		print(__doc__)
		return ratchet.EXIT_USAGE
	unread: list[Finding] = []
	found = findings(Path(argv[0]), unread)
	if len(argv) == 2:
		found = owned(found, ratchet.read_fork(Path(argv[1])))
	for line in printed(unread, found):
		print(line)
	print(f"escaping: {len(found)} found")
	return EXIT_FOUND if found else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
