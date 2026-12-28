# SPDX-License-Identifier: AGPL-3.0-or-later
"""The gate's check that each screen asks a web function in a way that the function answers.

    http_methods.py <root> [<fork lines>]    count what each file has; exit 1 when a call is refused
    SECURITY_DETAILS=1 http_methods.py …     list each call, and each that a person has to look at: for a private run

`@frappe.whitelist(methods=["GET"])` answers nothing else (is_valid_http_method in frappe/handler.py), and
`frappe.xcall`, `frappe.call` and `frm.call` send POST unless they are told otherwise. Whoever presses the button then
reads that they have no permission. Tests that send GET themselves don't notice, so this holds the two texts against
each other.

- A finding: the function and the way it is asked are both known, and don't fit. The repair is in the caller:
  `frappe.call({ method, type: "GET", args })`. An app's own wrapper is known by its name: how it asks is read where it
  is defined, and the finding names it.
- To look at, which stops nothing: the function is only partly named (`${PLACE}.${what}`); its wrapper asks in more than
  one way or isn't defined in the app; the server hands its name to a page; `override_whitelisted_methods` puts another
  function in its place; or the function's methods aren't plain text.

Read are the scripts, pages and Vue files, the scripts kept in records (Client Script, Custom HTML Block, Web Page),
number cards and charts with a method, and names and addresses in Python.

Not seen: a call of another app's function, Frappe's too. A fork answers for the calls on its own lines.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path

import escaping
import ratchet

SCRIPTS = (".js", ".ts", ".tsx", ".jsx", ".mjs", ".cjs")
PAGES = (".html", ".vue")
LEFT_OUT = re.compile(
	r"(^|/)(node_modules|dist|tests?|e2e|tools|cypress|__tests__|\.\w+)/"
	r"|\.d\.ts$|\.test\.\w+$|\.spec\.\w+$|\.min\.js$"
)
BIGGEST = 900_000
EVERY = frozenset({"GET", "POST", "PUT", "DELETE", "QUERY"})
GAP = "\0"  # a part of a text that only the running script knows

# How each known caller asks when it isn't told.
POSTS = frozenset(
	{"xcall", "call", "post", "open_url_post", "createResource", "createListResource", "frappeRequest"}
)
GETS = frozenset(
	{"fetch", "ajax", "get", "getJSON", "useCall", "useFetch", "open", "assign", "replace", "EventSource"}
)
CALLER = re.compile(r"(?<![\w$])((?:\??\.)?(?:[\w$]+(?:\?\.|\.))*)([\w$]+)\s*(?:<[^()<>]*>)?\s*\(")
FRAPPES = re.compile(r"(^|\.)(frappe|frm|cur_frm|\$|window)\??\.$|^\??\.$")
HELPER = re.compile(
	r"\bfunction\s+([\w$]+)\s*(?:<[^()]*>)?\s*(?=\()"
	r"|\b(?:const|let|var)\s+([\w$]+)\s*=\s*(?:async\s*)?(?:function\s*)?(?:<[^()]*>)?\s*(?=\()"
	r"|^\s+(?:async\s+)?([\w$]+)\s*(?=\([^()]*\)\s*(?::[^{};]*)?\{)",
	re.M,
)
CHART = re.compile(r"\bchart_sources\[[^\]]*\]\s*=\s*\{")
NOT_HELPERS = frozenset({"if", "for", "while", "switch", "catch", "function", "return"})
# Python that takes a function's name and runs it itself, so that no request asks for it.
RUNS_ITSELF = frozenset(
	{"enqueue", "enqueue_doc", "get_attr", "get_method", "import_string", "is_job_enqueued"}
)
NAME = re.compile(r"^[\w$]+$")
DOTTED = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*){2,}")
ADDRESS = re.compile(r"/api/(?:v\d/)?method/([A-Za-z_][\w.]*)")
CONSTANT = re.compile(r"\b(?:const|let|var)\s+([\w$]+)\s*=\s*")
ATTRIBUTE = re.compile(r"""\b(href|src|action)\s*=\s*["'][^"'<>]*?/api/(?:v\d/)?method/([A-Za-z_][\w.]*)""")
SCRIPT = re.compile(r"<script\b[^>]*>(.*?)</script>", re.S | re.I)
REMARK = re.compile(r"\{#.*?#\}|<!--.*?-->", re.S)
QUERY_FIELD = re.compile(r"\bquery\s*:\s*[\"'`]$")


@dataclass(frozen=True)
class Found:
	is_refused: bool
	path: str
	line: int
	name: str
	said: str

	def finding(self) -> escaping.Finding:
		return escaping.Finding(self.path, self.line, self.said, self.name)


@dataclass
class Functions:
	"""Every web function by its full name, with what it answers; a class's own under its bare name."""

	answers: dict[str, frozenset[str]] = field(default_factory=dict[str, frozenset[str]])
	of_records: dict[str, frozenset[str]] = field(default_factory=dict[str, frozenset[str]])
	taken_over: dict[str, str] = field(default_factory=dict[str, str])
	unread: list[Found] = field(default_factory=list[Found])

	def of(self, name: str) -> frozenset[str] | None:
		for _step in range(4):
			if name in self.answers:
				return self.answers[name]
			if name not in self.taken_over:
				return None
			name = self.taken_over[name]
		return None

	def limited(self) -> dict[str, frozenset[str]]:
		return {name: verbs for name, verbs in self.answers.items() if verbs != EVERY}


# ---- the functions


def verbs_of(decorator: ast.expr) -> frozenset[str] | None:
	"""What a whitelist line lets in; None for another decorator, nothing for one that can't be read."""
	target = decorator.func if isinstance(decorator, ast.Call) else decorator
	match target:
		case ast.Attribute(attr=named) | ast.Name(id=named) if named.endswith("whitelist"):
			pass
		case _:
			return None
	if not isinstance(decorator, ast.Call):
		return EVERY
	given = {word.arg: word.value for word in decorator.keywords}
	said = given.get("methods") or (decorator.args[2] if len(decorator.args) > 2 else None)
	if said is None:
		return EVERY
	written = said.elts if isinstance(said, ast.List | ast.Tuple | ast.Set) else [said]
	names = {ratchet.plain_text(one, {}) or "" for one in written}
	if "" in names:
		return frozenset()
	verbs = {name.upper() for name in names}
	return frozenset(verbs | ({"QUERY"} if "GET" in verbs else set[str]())) or EVERY


def read_module(functions: Functions, path: str, text: str) -> None:
	tree = ast.parse(text)
	module = path.removesuffix(".py").removesuffix("/__init__").replace("/", ".")
	for node in tree.body:
		if isinstance(node, ast.ImportFrom) and node.module and not node.level:
			for name in node.names:
				functions.taken_over[f"{module}.{name.asname or name.name}"] = f"{node.module}.{name.name}"
	owners: list[tuple[ast.AST, bool]] = [(tree, False)]
	owners += [(node, True) for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
	for owner, of_a_record in owners:
		for node in ast.iter_child_nodes(owner):
			if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
				continue
			for verbs in map(verbs_of, node.decorator_list):
				if verbs is None:
					continue
				if not verbs:
					said = "its methods aren't plain text"
					functions.unread.append(Found(False, path, node.lineno, node.name, said))
				elif of_a_record:
					functions.of_records[node.name] = functions.of_records.get(node.name, EVERY) & verbs
				else:
					functions.answers[f"{module}.{node.name}"] = verbs


# ---- reading a script


def after_text(text: str, at: int) -> int:
	"""The place after the text in quotes that begins here."""
	quote, at = text[at], at + 1
	while at < len(text):
		if text[at] == "\\":
			at += 2
		elif text[at] == quote:
			return at + 1
		elif quote == "`" and text.startswith("${", at):
			at = after_bracket(text, at + 1)
		elif text[at] == "\n" and quote != "`":
			return at
		else:
			at += 1
	return at


def begins_pattern(text: str, at: int) -> bool:
	"""Whether the slash here begins a regular expression and divides nothing."""
	before = text[max(at - 200, 0) : at].rstrip()
	return (
		not before
		or before[-1] in "(,=:[!&|?{};\n+"
		or re.search(r"\b(return|typeof|case)$", before) is not None
	)


def after_pattern(text: str, at: int) -> int:
	at, in_class = at + 1, False
	while at < len(text) and text[at] != "\n":
		if text[at] == "\\":
			at += 1
		elif text[at] == "[":
			in_class = True
		elif text[at] == "]":
			in_class = False
		elif text[at] == "/" and not in_class:
			return at + 1
		at += 1
	return at


def step(text: str, at: int) -> int:
	"""The next place, past a whole text, comment or pattern when one begins here."""
	if text[at] in "\"'`":
		return after_text(text, at)
	if text.startswith("//", at):
		end = text.find("\n", at)
		return len(text) if end < 0 else end
	if text.startswith("/*", at):
		end = text.find("*/", at + 2)
		return len(text) if end < 0 else end + 2
	if text[at] == "/" and begins_pattern(text, at):
		return after_pattern(text, at)
	return at + 1


def after_bracket(text: str, at: int) -> int:
	"""The place after the bracket that closes the one here."""
	depth = 0
	while at < len(text):
		if text[at] in "([{":
			depth += 1
		elif text[at] in ")]}":
			depth -= 1
			if not depth:
				return at + 1
		at = step(text, at)
	return at


def split(text: str, mark: str) -> list[str]:
	"""The pieces between these marks, but not inside a text or a bracket."""
	pieces, begin, at = list[str](), 0, 0
	while at < len(text):
		if text[at] in "([{":
			at = after_bracket(text, at)
		elif text[at] == mark:
			pieces.append(text[begin:at])
			begin = at = at + 1
		else:
			at = step(text, at)
	return [piece.strip() for piece in (*pieces, text[begin:]) if piece.strip()]


def blank(text: str) -> str:
	return re.sub(r"[^\n]", " ", text)


def without_comments(text: str) -> str:
	"""The script with the same places, and blanks for its comments."""
	out, at = list[str](), 0
	while at < len(text):
		end = step(text, at)
		piece = text[at:end]
		out.append(blank(piece) if piece.startswith(("//", "/*")) else piece)
		at = end
	return "".join(out)


def unwrapped(said: str) -> str:
	"""Without the brackets around all of it."""
	said = said.strip()
	while said.startswith("(") and after_bracket(said, 0) == len(said):
		said = said[1:-1].strip()
	return said


def properties(text: str) -> dict[str, str]:
	"""What an object written in a script names, each as it is written."""
	inner = unwrapped(text)
	if not inner.startswith("{"):
		return {}
	found: dict[str, str] = {}
	for piece in split(inner[1 : after_bracket(inner, 0) - 1], ","):
		key, colon, value = piece.partition(":")
		key = key.strip().strip("\"'")
		if NAME.match(key):
			found[key] = value.strip() if colon else key
	return found


def texts_of(said: str, constants: Mapping[str, str]) -> list[str]:
	"""What this piece of a script can read as, with GAP for what isn't known."""
	said = unwrapped(said)
	chosen = split(said, "?")
	if len(chosen) == 2 and "??" not in said and "?." not in said:
		return [text for piece in split(chosen[1], ":") for text in texts_of(piece, constants)]
	added = split(said, "+")
	if len(added) > 1:
		whole = [""]
		for piece in added:
			whole = [first + second for first in whole for second in texts_of(piece, constants)]
		return whole
	if said[:1] in ("'", '"') and after_text(said, 0) == len(said):
		return [said[1:-1]]
	if said.startswith("`") and after_text(said, 0) == len(said):
		return [re.sub(r"\$\{([^{}]*)\}", lambda one: constants.get(one[1].strip(), GAP), said[1:-1])]
	return [constants.get(said, GAP)]


def constants_of(script: str) -> dict[str, str]:
	"""The texts that a script names once."""
	found: dict[str, str] = {}
	for one in CONSTANT.finditer(script):
		at = one.end()
		if script[at : at + 1] in ("'", '"', "`"):
			(text,) = texts_of(script[at : after_text(script, at)], found)
			if GAP not in text or ("/method/" in text and GAP not in text.partition("?")[0]):
				found[one[1]] = text
	return found


# ---- the calls


@dataclass(frozen=True)
class Call:
	begin: int
	end: int
	target: str
	verb: str  # "" when nobody knows
	through: str = ""  # the app's own wrapper


def told(value: str | None, constants: Mapping[str, str]) -> str | None:
	"""The way a call names, "" when it can't be read, None when it names none."""
	if value is None:
		return None
	first, *more = texts_of(value, constants)
	return "" if more or GAP in first else first.upper()


def asked_with_xcall(given: list[str], constants: Mapping[str, str]) -> tuple[str, str]:
	way = told(given[2], constants) if len(given) > 2 else None
	more = told(properties(given[3]).get("type"), constants) if len(given) > 3 else None
	return given[0], more or way or "POST"


def asked_by(caller: str, given: list[str], constants: Mapping[str, str]) -> tuple[str, str] | None:
	"""What is asked, as written, and how, for the callers that everybody uses."""
	if caller == "xcall":
		return asked_with_xcall(given, constants)
	usual = "POST" if caller in POSTS else "GET"
	first, options = properties(given[0]), properties(given[1]) if len(given) > 1 else {}
	if first:
		target = (first.get("method") if caller == "call" else None) or first.get("url")
		if target is None:
			return None
		way = told(first.get("type"), constants)
		if way is None and target != first.get("method"):
			way = told(first.get("method"), constants)
		return target, usual if way is None else way
	way = None
	if caller in ("fetch", "ajax", "useCall"):
		way = told(options.get("method") or options.get("type"), constants)
	if way is None and caller == "fetch" and len(given) > 1 and (not options or "..." in given[1]):
		way = ""  # the options come from elsewhere
	return given[0], usual if way is None else way


@dataclass(frozen=True, order=True)
class Helper:
	"""An app's own function that passes a name on: which argument has it, under which key, and how it asks."""

	at: int
	key: str
	verb: str


type Helpers = Mapping[str, set[Helper]]


@dataclass(frozen=True)
class Asked:
	begin: int
	end: int
	said: str  # what is asked, as written
	verb: str
	through: str


def asked_in(script: str, constants: Mapping[str, str], helpers: Helpers) -> Iterator[Asked]:
	for one in CALLER.finditer(script):
		own = set[Helper]() if FRAPPES.search(one[1]) else helpers.get(one[2], set[Helper]())
		if not own and one[2] not in POSTS | GETS:
			continue
		if script[max(one.start() - 9, 0) : one.start()] == "function ":
			continue
		begin = one.end() - 1
		end = after_bracket(script, begin)
		given = split(script[begin + 1 : end - 1], ",")
		if len({helper.verb for helper in own}) > 1:  # it decides by something else that it is given
			own = {Helper(helper.at, helper.key, "") for helper in own}
		for helper in sorted(own):
			if len(given) > helper.at:
				named = given[helper.at]
				said = properties(named).get(helper.key) if helper.key else named
				if said:
					yield Asked(one.start(), end, said, helper.verb, one[2])
		asked = asked_by(one[2], given, constants) if given and not own else None
		if asked:
			yield Asked(one.start(), end, *asked, "")


def calls_in(script: str, constants: Mapping[str, str], helpers: Helpers) -> Iterator[Call]:
	for one in CHART.finditer(script):  # chart_widget.js, fetch
		end = after_bracket(script, one.end() - 1)
		said = properties(script[one.end() - 1 : end]).get("method", "")
		yield from (Call(one.start(), end, target, "QUERY") for target in texts_of(said, constants))
	for asked in asked_in(script, constants, helpers):
		for target in texts_of(asked.said, constants):
			yield Call(asked.begin, asked.end, target, asked.verb, asked.through)


def body_after(script: str, at: int) -> str:
	"""What a function does whose arguments end here."""
	arrow, brace = script.find("=>", at), script.find("{", at)
	is_short = 0 <= arrow and (brace < 0 or arrow < brace)
	if is_short and script[arrow + 2 : arrow + 200].lstrip()[:1] != "{":
		return next(iter(split(script[arrow + 2 : arrow + 4000], ";")), "")
	return script[brace : after_bracket(script, brace)] if brace >= 0 else ""


def words_given(arguments: str) -> dict[str, tuple[int, str]]:
	"""Each name that a function's arguments give: which argument it is, and the key when that is an object."""
	words: dict[str, tuple[int, str]] = {}
	for at, given in enumerate(split(arguments, ",")):
		keys = properties(given)
		words |= {word: (at, word) for word in keys} or {re.split(r"[\s:=?]", given.lstrip("."))[0]: (at, "")}
	return words


def helpers_of(script: str, constants: Mapping[str, str], known: Helpers) -> dict[str, set[Helper]]:
	found: dict[str, set[Helper]] = {}
	for one in HELPER.finditer(script):
		name = one[1] or one[2] or one[3]
		if name in NOT_HELPERS:
			continue
		end = after_bracket(script, one.end())
		words = words_given(script[one.end() + 1 : end - 1])
		for asked in asked_in(body_after(script, end), constants, known):
			said = re.sub(r"\?.*", "", asked.said)
			for word, (at, key) in words.items():
				if word and re.search(rf"(?<![\w$.]){re.escape(word)}(?![\w$(])", said):
					found.setdefault(name, set()).add(Helper(at, key, asked.verb))
	return found


def matching(target: str, functions: Functions) -> list[str]:
	"""The limited functions that a partly known name can mean."""
	if len(target.replace(GAP, "")) < 4 or "." not in target:
		return []
	pattern = re.compile(r"[\w.]*".join(re.escape(piece) for piece in target.split(GAP)))
	return [name for name in functions.limited() if pattern.fullmatch(name)]


def answers(verbs: frozenset[str]) -> str:
	return f"answers {'/'.join(sorted(verbs - {'QUERY'}))}"


def judge(path: str, line: int, call: Call, functions: Functions) -> Iterator[Found]:
	address = ADDRESS.search(call.target)
	target = call.target.partition("/method/")[2].partition("?")[0] if address else call.target
	if GAP in target:
		names = [name for name in matching(target, functions) if call.verb not in functions.answers[name]]
		if names:
			said = f"asked with {call.verb or '?'}; can be {', '.join(names)}"
			yield Found(False, path, line, target.replace(GAP, "…"), said)
		return
	verbs = functions.of(target)
	if verbs is None and "." not in target:
		verbs = functions.of_records.get(target)
	if verbs is not None and call.verb not in verbs:
		through = f", through {call.through}()" if call.through else ""
		said = f"{answers(verbs)}, asked with {call.verb or '?'}{through}"
		yield Found(bool(call.verb), path, line, target, said)


@dataclass
class Shared:
	"""What the scripts of one app share: texts and helpers whose name means one thing in all of them."""

	texts: dict[str, str] = field(default_factory=dict[str, str])
	helpers: dict[str, set[Helper]] = field(default_factory=dict[str, set[Helper]])


def script_findings(path: str, line: int, text: str, functions: Functions, shared: Shared) -> Iterator[Found]:
	script = without_comments(text)
	constants = {**shared.texts, **constants_of(script)}
	helpers = shared.helpers
	for _step in range(3):
		helpers = {**shared.helpers, **helpers_of(script, constants, helpers)}
	calls = list(calls_in(script, constants, helpers))
	used = {call.target.partition("?")[0] for call in calls}
	for call in calls:
		yield from judge(path, line + script.count("\n", 0, call.begin), call, functions)
	# A name that no known caller takes: a helper's, or a constant whose use wasn't read.
	for one in DOTTED.finditer(script):
		verbs = functions.of(one[0])
		if verbs is None or verbs == EVERY or any(call.begin <= one.start() < call.end for call in calls):
			continue
		before = script[: one.start()]
		if not before.endswith(("'", '"', "`", "/method/")) or {one[0], f"/api/method/{one[0]}"} & used:
			continue
		around = before[before.rfind("\n") + 1 :].strip()[-70:]
		if not QUERY_FIELD.search(around):
			said = f"{answers(verbs)}, asked with ?, after: {around}"
			yield Found(False, path, line + before.count("\n"), one[0], said)


# ---- the files


def record_texts(value: object, about: str = "") -> Iterator[tuple[str, str, dict[str, object]]]:
	"""Each text in a record's file, with its field and its record."""
	if ratchet.is_array(value):
		for one in value:
			yield from record_texts(one, about)
	elif ratchet.is_object(value):
		for key, one in value.items():
			if isinstance(one, str):
				yield key, one, value
			else:
				yield from record_texts(one, key)


def record_findings(path: str, text: str, functions: Functions, shared: Shared) -> Iterator[Found]:
	try:
		data: object = json.loads(text)
	except ValueError:
		return
	for key, said, record in record_texts(data):
		where = f"{path} [{record.get('name')}: {key}]"
		if key == "method" and record.get("doctype") == "Number Card":
			# number_card_widget.js, get_data
			yield from judge(where, 1, Call(0, 0, said, "QUERY"), functions)
		elif "call" in said or "/api/" in said or "fetch" in said:
			yield from script_findings(where, 1, said, functions, shared)


def page_findings(path: str, text: str, functions: Functions, shared: Shared) -> Iterator[Found]:
	for one in SCRIPT.finditer(text):
		yield from script_findings(path, text.count("\n", 0, one.start(1)) + 1, one[1], functions, shared)
	rest = SCRIPT.sub(lambda one: blank(one[0]), text)
	for one in ATTRIBUTE.finditer(rest):
		form = rest[rest.rfind("<", 0, one.start()) : rest.find(">", one.start())]
		verb = "POST" if re.search(r"method\s*=\s*[\"']?post", form, re.I) else "GET"
		yield from judge(path, rest.count("\n", 0, one.start()) + 1, Call(0, 0, one[2], verb), functions)
	for one in DOTTED.finditer(REMARK.sub(lambda one: blank(one[0]), rest)):
		verbs = functions.of(one[0])
		if verbs is not None and verbs != EVERY and not rest[: one.start()].endswith("/method/"):
			line = rest.count("\n", 0, one.start()) + 1
			yield Found(False, path, line, one[0], f"{answers(verbs)}, named in the page")


def overrides(tree: ast.Module) -> Iterator[tuple[int, str, str]]:
	"""(line, function, the one that answers in its place) for each entry of the hook."""
	for node in tree.body:
		match node:
			case (
				ast.Assign(targets=[ast.Name(id="override_whitelisted_methods")], value=ast.Dict() as hook)
				| ast.AnnAssign(target=ast.Name(id="override_whitelisted_methods"), value=ast.Dict() as hook)
			):
				for key, value in zip(hook.keys, hook.values, strict=True):
					name = ast.unparse(key).strip("'\"") if key else "**"
					yield value.lineno, name, ast.unparse(value).strip("'\"")
			case _:
				pass


def python_findings(path: str, text: str, functions: Functions) -> Iterator[Found]:
	"""What the server hands out: a function's name, or its address (a link is opened with GET, another service may
	post)."""
	tree = ast.parse(text)
	if path.endswith("/hooks.py"):  # its other names are run by the server itself
		for line, name, other in overrides(tree):
			verbs = functions.of(other)
			way = answers(verbs) if verbs else "isn't read here"
			yield Found(False, path, line, name, f"{other} answers in its place, and {way}")
		return
	for one in ADDRESS.finditer(text):
		verbs = functions.of(one[1].strip("."))
		if verbs is not None and "GET" not in verbs:
			line = text.count("\n", 0, one.start()) + 1
			yield Found(False, path, line, one[1], f"{answers(verbs)}, an address in Python")
	run = {
		id(inner)
		for node in ast.walk(tree)
		if isinstance(node, ast.Call) and escaping.called(node) in RUNS_ITSELF
		for inner in ast.walk(node)
	}
	for node in ast.walk(tree):
		if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in run:
			verbs = functions.of(node.value)
			if verbs is not None and verbs != EVERY:
				yield Found(False, path, node.lineno, node.value, f"{answers(verbs)}, a name in Python")


def shared_by(texts: Mapping[str, str]) -> Shared:
	"""What the scripts share, those inside a page too."""
	everything = [without_comments(text) for path, text in texts.items() if path.endswith(SCRIPTS)]
	everything += [
		without_comments(one[1])
		for path, text in texts.items()
		if path.endswith(PAGES)
		for one in SCRIPT.finditer(text)
	]
	named: dict[str, set[str]] = {}
	for text in everything:
		for name, said in constants_of(text).items():
			named.setdefault(name, set()).add(said)
	shared = Shared({name: next(iter(said)) for name, said in named.items() if len(said) == 1})
	for _step in range(2):
		found: dict[str, set[Helper]] = {}
		for text in everything:
			for name, helpers in helpers_of(text, shared.texts, shared.helpers).items():
				found.setdefault(name, set()).update(helpers)
		shared.helpers = {name: helpers for name, helpers in found.items() if len(helpers) == 1}
	return shared


def findings(texts: Mapping[str, str]) -> list[Found]:
	"""For all files of the app together: one asks, another answers."""
	functions = Functions()
	for path, text in texts.items():
		if path.endswith(".py"):
			read_module(functions, path, text)
	shared = shared_by(texts)
	found = list(functions.unread)
	for path, text in texts.items():
		if path.endswith(SCRIPTS):
			found += script_findings(path, 1, text, functions, shared)
		elif path.endswith(PAGES):
			found += page_findings(path, text, functions, shared)
		elif path.endswith(".json"):
			found += record_findings(path, text, functions, shared)
		else:
			found += python_findings(path, text, functions)
	return list(dict.fromkeys(found))


def read_texts(root: Path) -> dict[str, str]:
	return {
		path: (root / path).read_text(encoding="utf-8", errors="replace")
		for path in ratchet.own_files(root)
		if path.endswith((*SCRIPTS, *PAGES, ".json", ".py"))
		and not LEFT_OUT.search(path)
		and (root / path).stat().st_size < BIGGEST
	}


def main(argv: list[str]) -> int:
	if len(argv) not in (1, 2):
		print(__doc__)
		return ratchet.EXIT_USAGE
	everything = findings(read_texts(Path(argv[0])))
	refused = [one.finding() for one in everything if one.is_refused]
	to_look_at = [one.finding() for one in everything if not one.is_refused]
	if len(argv) == 2:
		fork = ratchet.read_fork(Path(argv[1]))
		refused, to_look_at = escaping.owned(refused, fork), escaping.owned(to_look_at, fork)
	for line in escaping.printed([], refused):
		print(line)
	if ratchet.details_shown():
		for finding in to_look_at:
			print(f"to look at: {finding}")
	print(f"http methods, for a person to look at: {len(to_look_at)}")
	print(f"http methods: {len(refused)} found")
	return escaping.EXIT_FOUND if refused else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
