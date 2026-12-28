#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a person typed, run as a template or taken for an address.

    typed_texts.py <root> [<fork lines>]      count what each file has; exit 1 when there is any
    SECURITY_DETAILS=1 typed_texts.py …       name each place: for a private run only

- `render_template` runs its text. It gets a fixed text, a file of the app's, or an Email Template's or
  Notification's; what somebody types is filled in with `zephyrex_core.words.fill`, which replaces names and runs
  nothing.
- `validate_email_address` picks the address out of a text. A web function for visitors that only asks whether
  there is one goes on with everything beside it: keep what it gives back, or take `zephyrex_core`'s
  `one_address`.

Where the text is safe for another reason, say so on the line or the one above: `# typed: <why>`.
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

TEMPLATE = "render_template runs this text, and it isn't fixed: fill it in with zephyrex_core.words.fill"
ADDRESS = "a visitor's address is only asked about here: keep what comes back"
MARKER = re.compile(r"#\s*typed:\s*[^\s#][^#]{9,}")
# The fields of an Email Template and a Notification, which only their editors write.
WORDING = frozenset({"subject", "response", "response_html", "response_", "message"})
READS_FILE = frozenset({"read_text", "read_file", "get_template"})


def fixed_names(tree: ast.AST, constants: Mapping[str, str]) -> set[str]:
	"""The names that always hold a fixed text or a file's, wherever this module sets them."""
	fixed, other = set(constants), set[str]()
	for node in ast.walk(tree):
		match node:
			case (
				ast.Assign(targets=[ast.Name(id=name)], value=value)
				| ast.AnnAssign(target=ast.Name(id=name), value=ast.expr() as value)
			):
				(fixed if is_fixed(value, fixed) else other).add(name)
			case ast.arg(arg=name) | ast.For(target=ast.Name(id=name)):
				other.add(name)
			case _:
				pass
	return fixed - other


def is_fixed(node: ast.expr | None, fixed: set[str]) -> bool:
	match node:
		case ast.Constant():
			return True
		case ast.Name(id=name):
			return name in fixed or name.isupper()
		case ast.Attribute(attr=name):
			return name in WORDING or name.isupper()
		case ast.JoinedStr(values=values):
			return all(is_fixed(value, fixed) for value in values)
		case ast.FormattedValue(value=value):
			return is_fixed(value, fixed)
		case ast.BinOp(left=left, right=right):
			return is_fixed(left, fixed) and is_fixed(right, fixed)
		case ast.IfExp(body=body, orelse=orelse):
			return is_fixed(body, fixed) and is_fixed(orelse, fixed)
		case ast.BoolOp(values=values):
			return all(is_fixed(value, fixed) for value in values)
		case ast.Call(func=ast.Attribute(attr="get"), args=[ast.Constant(value=str(name)), *_]):
			return name in WORDING
		case ast.Call(func=ast.Name(id="str"), args=[value]):
			return is_fixed(value, fixed)
		case ast.Call(args=args):
			name = web_types.last_name(node)
			first = args[0] if args else None
			return name in READS_FILE or (name in escaping.TRANSLATORS and is_fixed(first, fixed))
		case _:
			return False


def is_test(node: ast.expr) -> bool:
	"""Whether validate_email_address is only asked for its truth here."""
	match node:
		case ast.UnaryOp(op=ast.Not(), operand=inner):
			return is_test(inner)
		case ast.BoolOp(values=values):
			return any(is_test(value) for value in values)
		case ast.Call():
			return web_types.last_name(node) == "validate_email_address"
		case _:
			return False


def for_visitors(function: web_types.Function) -> bool:
	return any(
		isinstance(decorator, ast.Call)
		and web_types.last_name(decorator) == "whitelist"
		and any(
			word.arg == "allow_guest" and ast.unparse(word.value) in ("True", "1")
			for word in decorator.keywords
		)
		for decorator in function.decorator_list
	)


def places(tree: ast.Module) -> Iterator[tuple[int, str]]:
	fixed = fixed_names(tree, web_types.constants_of(tree))
	for node in ast.walk(tree):
		if isinstance(node, ast.Call) and web_types.last_name(node) == "render_template":
			text = escaping.argument(node, 0, "template")
			if text and not is_fixed(text, fixed):
				yield node.lineno, TEMPLATE
	for function in filter(for_visitors, web_types.web_functions(tree)):
		for node in ast.walk(function):
			match node:
				case ast.Expr(value=test) | ast.If(test=test) | ast.IfExp(test=test) if is_test(test):
					yield test.lineno, ADDRESS
				case _:
					pass


def findings(texts: Mapping[str, str]) -> list[escaping.Finding]:
	found: list[escaping.Finding] = []
	for path, text in texts.items():
		if "render_template" not in text and "validate_email_address" not in text:
			continue
		lines = text.splitlines()
		for number, message in places(ast.parse(text)):
			if not any(MARKER.search(line) for line in lines[max(number - 2, 0) : number]):
				found.append(escaping.Finding(path, number, message, lines[number - 1]))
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
	print(f"typed texts: {len(found)} found")
	return escaping.EXIT_FOUND if found else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
