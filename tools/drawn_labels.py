#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A choice's label that a screen makes from data and doesn't escape.

    drawn_labels.py <root> [<fork lines>]      count what each file has; exit 1 when there is any
    SECURITY_DETAILS=1 drawn_labels.py …       name each place: for a private run only

Frappe draws the label of a choice in a Select, an Autocomplete or a MultiCheck as HTML. So in a script every
object with a `label` and a `value` has a label that is fixed text, or escaped where it is made:

    rows.map((row) => ({ value: row.name, label: frappe.utils.escape_html(row.title) }))

Fixed are texts in quotes, `__()` of them, a name in capitals, numbers, amounts and dates, a choice between
such (`open ? __("Open") : ""`), and what a list of such hands on (`["By phone"].map((value) => …)`). A function
of the app's own that only hands its text to escape_html counts as escaping. Where a label from data can hold no
markup for another reason, say so on its line or the one above: `// html: <why>`. A script that escapes all its
choices in one place, or draws them as text itself, says so once: `// all labels: <why>`.

Not seen: a label that is set later or comes whole from the server, choices written as plain text, and Vue
files. Left out are the scripts of front ends with their own controls, which draw text: those below `frontend/`,
and Frappe CRM's form scripts (`crm_form_script.js`).
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterator, Mapping, Set
from pathlib import Path

import escaping
import ratchet

DATA = "a choice's label made from data: Frappe draws it as HTML, so escape it with frappe.utils.escape_html"
MARKER = re.compile(r"(?://|/\*)\s*html:\s*[^\s*][^*]{9,}")
FOR_ALL = re.compile(r"(?://|/\*)\s*all labels:\s*[^\s*][^*]{9,}")
# Texts and comments, each as one piece.
PIECE = re.compile(
	r"""(?P<text>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)"""
	r"|(?P<note>//[^\n]*|/\*.*?\*/)",
	re.S,
)
FILLED_IN = re.compile(r"\$\{(.*?)\}", re.S)
SAFE = frozenset(
	{
		"escape_html",
		"escapeHtml",
		"cint",
		"flt",
		"Number",
		"parseInt",
		"parseFloat",
		"str_to_user",
		"global_date_format",
		"format_currency",
		"format_number",
	}
)
# A function of the app's own that hands on what one of these gives back, and any other way to name a value.
OWN_SAFE = re.compile(
	r"\b(?:const|let|function)\s+([\w$]+)\s*"
	r"(?:=\s*(?:(?:\([^()]*\)|[\w$]+)\s*=>\s*)?|\([^()]*\)\s*\{\s*return\s+)"
	rf"(?:frappe\.utils\.)?(?:{'|'.join(sorted(SAFE))})\b"
)
NAMED = re.compile(r"\b(?:const|let|function)\s+([\w$]+)")
COUNT = re.compile(r"[\w$.]+\.(?:length|idx)\b")
# `({ value, label }) => …` and `const { value, label } = …` take an object apart, they don't make one.
TAKEN_APART = re.compile(r"\}\s*\]*\s*(?:\)\s*=>|=(?![=>]))")
# `[…].map((value) =>`, `WAYS.map(([value, label]) =>`, `Object.entries(WAYS).map(…`
HANDS_ON = re.compile(
	r"(?:(?P<list>\])|\b[A-Z][A-Z0-9_]+|\bObject\.\w+\(\s*[A-Z][A-Z0-9_]+\s*\))"
	r"\s*\.map\((?P<names>[^=()]*\(?[^=()]*\)?)\s*=>"
)
NAME = re.compile(r"(?<![\w$.])[A-Za-z_$][\w$]*")
PLAIN = frozenset({"__", "true", "false", "null", "undefined"})
KEY = re.compile(r"""\s*(?:(["']?)([\w$]+)\1\s*:|([\w$]+)\s*$)""")
OPENS, CLOSES = "([{", ")]}"


def without_notes(text: str) -> str:
	"""The script with each comment blanked, so that every place keeps its number."""

	def blank(found: re.Match[str]) -> str:
		return re.sub(r"[^\n]", " ", found[0]) if found["note"] else found[0]

	return PIECE.sub(blank, text)


def signs(code: str, start: int = 0) -> Iterator[tuple[int, str]]:
	"""Every character that isn't inside a text, with its place."""
	at = start
	while at < len(code):
		text = PIECE.match(code, at) if code[at] in "\"'`" else None
		if text:
			at = text.end()
			continue
		yield at, code[at]
		at += 1


def split(code: str, separator: str) -> list[tuple[int, str]]:
	"""The parts between the separators that stand outside every bracket, each with its place."""
	parts: list[tuple[int, str]] = []
	depth = start = 0
	for at, sign in signs(code):
		depth += (sign in OPENS) - (sign in CLOSES)
		if sign == separator and depth == 0:
			parts.append((start, code[start:at]))
			start = at + 1
	return [*parts, (start, code[start:])]


def objects(code: str) -> Iterator[tuple[int, str]]:
	"""The inside of every pair of braces, with its place."""
	opened: list[int] = []
	for at, sign in signs(code):
		if sign == "{":
			opened.append(at + 1)
		elif sign == "}" and opened:
			start = opened.pop()
			yield start, code[start:at]


def fields(inside: str) -> dict[str, tuple[int, str]]:
	"""What an object says: each key with its value and the value's place."""
	found: dict[str, tuple[int, str]] = {}
	for start, part in split(inside, ","):
		key = KEY.match(part)
		if key and key[2]:
			found[key[2]] = start + key.end(), part[key.end() :]
		elif key:
			found[key[3]] = start + key.start(3), key[3]
	return found


def closing(code: str, start: int) -> int:
	"""The place after the bracket that ends what was opened just before `start`."""
	depth = 1
	for at, sign in signs(code, start):
		depth += (sign in OPENS) - (sign in CLOSES)
		if depth == 0:
			return at + 1
	return len(code)


def safe_names(texts: Mapping[str, str]) -> dict[str, frozenset[str]]:
	"""Of each script: the functions that escape. Another's counts where this one has none of that name."""
	own = {path: set(OWN_SAFE.findall(text)) for path, text in texts.items()}
	everywhere = set[str]().union(*own.values())
	return {path: SAFE | own[path] | (everywhere - set(NAMED.findall(text))) for path, text in texts.items()}


def handed_on(code: str) -> list[tuple[int, int, set[str]]]:
	"""Where a list of fixed texts hands its values on: from, to, and the names they have there."""
	opened: list[int] = []
	opening: dict[int, int] = {}
	for at, sign in signs(code):
		if sign == "[":
			opened.append(at)
		elif sign == "]" and opened:
			opening[at] = opened.pop()
	found: list[tuple[int, int, set[str]]] = []
	for one in HANDS_ON.finditer(code):
		end = one.start()
		if one["list"]:
			listed = code[opening[end] + 1 : end] if end in opening else "unknown"
			if not is_fixed(shown(listed, SAFE), set()):
				continue
		start = one.start("names")
		found.append((start, closing(code, start), set(NAME.findall(one["names"]))))
	return found


def shown(expression: str, safe: Set[str]) -> str:
	"""The expression without what can't bring markup: fixed texts, and calls that escape or give a number."""
	safe_call = re.compile(rf"(?:\b[\w$]+\.)*(?<![\w$])(?:{'|'.join(map(re.escape, sorted(safe)))})\s*\(")

	def plain(found: re.Match[str]) -> str:
		if not found[0].startswith("`"):
			return "0"
		return f"({' + '.join(f'({PIECE.sub(plain, part)})' for part in FILLED_IN.findall(found[0])) or '0'})"

	code = PIECE.sub(plain, expression)
	while found := safe_call.search(code):
		code = f"{code[: found.start()]}0{code[closing(code, found.end()) :]}"
	return COUNT.sub("0", code).replace("?.", ".").replace("??", "||")


def is_fixed(expression: str, fixed: Set[str]) -> bool:
	"""Whether nothing of what this shows is data. What is only asked (`open ? … : …`) isn't shown."""
	code = expression.strip()
	while code.startswith("(") and closing(code, 1) == len(code):
		code = code[1:-1].strip()
	asked = split(code, "?")
	if len(asked) > 1:
		return all(is_fixed(part, fixed) for _place, part in split(code[asked[1][0] :], ":"))
	return all(name.isupper() for name in set(NAME.findall(code)) - PLAIN - fixed)


def script_findings(path: str, text: str, safe: Set[str]) -> Iterator[escaping.Finding]:
	lines, code = text.splitlines(), without_notes(text)
	lists = handed_on(code)
	for start, inside in objects(code):
		said = fields(inside)
		if "label" not in said or "value" not in said or TAKEN_APART.match(code, start + len(inside)):
			continue
		fixed = set[str]().union(*(names for begin, end, names in lists if begin <= start < end))
		if is_fixed(shown(said["label"][1], safe), fixed):
			continue
		place, value = said["label"]
		number = code.count("\n", 0, start + place + len(value) - len(value.lstrip())) + 1
		if not any(MARKER.search(line) for line in lines[max(number - 2, 0) : number]):
			yield escaping.Finding(path, number, DATA, lines[number - 1])


def draws_text(path: str) -> bool:
	"""Whether the script belongs to a front end whose controls draw a label as text."""
	return "frontend" in Path(path).parts or path.endswith("/crm_form_script.js")


def findings(texts: Mapping[str, str]) -> list[escaping.Finding]:
	safe = safe_names(texts)
	asked = {path: text for path, text in texts.items() if not draws_text(path) and not FOR_ALL.search(text)}
	found = {finding for path, text in asked.items() for finding in script_findings(path, text, safe[path])}
	return sorted(found, key=lambda finding: (finding.path, finding.line))


def main(argv: list[str]) -> int:
	if len(argv) not in (1, 2):
		print(__doc__)
		return ratchet.EXIT_USAGE
	root = Path(argv[0])
	paths = [path for path in escaping.shipped(root) if path.endswith(".js")]
	found = findings({path: (root / path).read_text(encoding="utf-8") for path in paths})
	if len(argv) == 2:
		found = escaping.owned(found, ratchet.read_fork(Path(argv[1])))
	for line in escaping.printed([], found):
		print(line)
	print(f"choices' labels: {len(found)} found")
	return escaping.EXIT_FOUND if found else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
