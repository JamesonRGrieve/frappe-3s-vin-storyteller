// SPDX-License-Identifier: AGPL-3.0-or-later
// The gate's check on the `options` that desk scripts give a field:
//
//   - Select: Frappe draws the options' labels as HTML (form/controls/select.js:125), so a label is fixed text,
//     `__("…")` or frappe.utils.escape_html(…).
//   - HTML: Frappe renders the options as a template (form/controls/html.js, get_content), so they are fixed text and
//     nothing else; escape_html isn't enough. Leave them empty and fill the field with `$wrapper.html(…)` or
//     `$wrapper.text(…)`, with the values escaped. The field's own set_value stores into its options, and a dialog
//     hands it each `default` by field name (ui/field_group.js, make): the same rule, also for the default of another
//     field with the same name.
//
// A clean result doesn't prove a form safe. Not seen, so look at these yourself:
//   - any script that isn't a .js file: a `<script>` inside an .html template, or one kept in a record
//   - Select: a list built somewhere else (a variable, the server's answer), and options given as plain strings,
//     `["a", name]` or `names.join("\n")`
//   - HTML: a field whose fieldtype isn't written out as "HTML" beside its options, or that the server describes
//   - HTML: options, a value or a default for a field whose name isn't written out (two fields of one name in a dialog
//     too: the last one's default goes to both), a dialog's `values`, or a field declared neither in the same script,
//     nor in the DocType's JSON beside it, nor in the app's custom_field.json. Text with a tag written out in it is
//     found anyway where it goes to set_df_property(…, "options", …) or `….options = …`.
//
//     node option_labels.cjs --self-test             a bad and a good example of everything it judges
//     node option_labels.cjs <root> [<fork lines>]   count what it finds in each script; exit 1 when there is any
//     SECURITY_DETAILS=1 node option_labels.cjs …    list each line and what is wrong with it: for a private run only,
//                                                    since a forge's log can be read by anyone
//
// It reads TypeScript's syntax tree, so comments never count. Select labels are judged where `{ …, label: … }` is
// written out: in the list itself, in a list spread into it, and in what a `.map(…)` over it returns; an option without
// a label is judged by its value. The words of a list of strings written out right there, `["Letter", …].map((one) => …)`,
// are fixed text; those of a list kept under a name count, since the check doesn't look up what the name holds. What is meant has a marker on its line, with the reason: `// html: …`.
"use strict";

const { execFileSync } = require("node:child_process");
const { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } = require("node:fs");
const { tmpdir } = require("node:os");
const { join } = require("node:path");
const ts = require("typescript");

const MARKER = /\/\/\s*html:\s*\S.{9,}/;
const UNSCANNED = ["/public/dist/", "/node_modules/", "/vendor/"];
const LABEL = "an option label Frappe draws as HTML";
const TEMPLATE = "text an HTML field renders as a template: fill its $wrapper instead";
const HOW_TO_SEE = "Only counts are shown here. For the lines, run this check privately with SECURITY_DETAILS=1.";
const { SyntaxKind } = ts;
const JOINS = new Set([SyntaxKind.PlusToken, SyntaxKind.BarBarToken, SyntaxKind.QuestionQuestionToken, SyntaxKind.AmpersandAmpersandToken]);

/** The name a call or property goes by, whatever it is reached through. */
const last_name = (node) => (ts.isIdentifier(node) ? node.text : ts.isPropertyAccessExpression(node) ? node.name.text : "");

/** The expression inside its parentheses. */
const bare = (node) => (node && ts.isParenthesizedExpression(node) ? bare(node.expression) : node);

/** The text of a string that is written out, else "". */
const written = (node) => (node && ts.isStringLiteralLike(bare(node)) ? bare(node).text : "");

/** Whether an expression is fixed text; with `escaped`, escaped values count too, and `word` is a name that holds fixed text. */
function is_fixed(expression, escaped, word = "") {
	const node = bare(expression);
	const fixed = (each) => is_fixed(each, escaped, word);
	if (ts.isStringLiteralLike(node) || ts.isNumericLiteral(node)) return true;
	if (ts.isIdentifier(node)) return node.text !== "" && node.text === word;
	if (ts.isTemplateExpression(node)) return node.templateSpans.every((span) => fixed(span.expression));
	if (ts.isArrayLiteralExpression(node)) return node.elements.every(fixed);
	if (ts.isConditionalExpression(node)) return fixed(node.whenTrue) && fixed(node.whenFalse);
	if (ts.isBinaryExpression(node)) return JOINS.has(node.operatorToken.kind) && fixed(node.left) && fixed(node.right);
	if (!ts.isCallExpression(node)) return false;
	const name = last_name(node.expression);
	if (name === "escape_html") return escaped;
	return name === "__" && node.arguments.length > 0 && node.arguments.every(fixed);
}

/** What a function gives back: its expression, or each of its own returns. */
function returned(callback) {
	if (!callback || !(ts.isArrowFunction(callback) || ts.isFunctionExpression(callback))) return [];
	if (!ts.isBlock(callback.body)) return [callback.body];
	const found = [];
	const walk = (node) => {
		if (ts.isFunctionLike(node)) return;
		if (ts.isReturnStatement(node) && node.expression) found.push(node.expression);
		ts.forEachChild(node, walk);
	};
	ts.forEachChild(callback.body, walk);
	return found;
}

const property = (object, name) => object.properties.find((each) => each.name && (ts.isIdentifier(each.name) || ts.isStringLiteral(each.name)) && each.name.text === name);

/**
 * What `(word) => …` calls each word of a list written out on the spot, as in `["Letter", "Email"].map(…)`, else "".
 * Only for a function that is one expression: a body with statements could give the name another value.
 */
function word_of(call) {
	const list = ts.isPropertyAccessExpression(call.expression) ? bare(call.expression.expression) : undefined;
	const callback = call.arguments[0];
	if (!list || !ts.isArrayLiteralExpression(list) || !list.elements.every((each) => ts.isStringLiteralLike(each))) return "";
	if (!callback || !ts.isArrowFunction(callback) || ts.isBlock(callback.body)) return "";
	const [first] = callback.parameters;
	return first && ts.isIdentifier(first.name) && !first.dotDotDotToken ? first.name.text : "";
}

/** The labels written out in an options list that aren't fixed or escaped text; `word` is a name that holds fixed text. */
function loose_labels(expression, word = "") {
	const node = bare(expression);
	const loose = (each) => loose_labels(each, word);
	if (!node) return [];
	if (ts.isArrayLiteralExpression(node)) return node.elements.flatMap(loose);
	if (ts.isSpreadElement(node)) return loose(node.expression);
	if (ts.isConditionalExpression(node)) return [node.whenTrue, node.whenFalse].flatMap(loose);
	if (ts.isCallExpression(node) && ["map", "flatMap"].includes(last_name(node.expression))) {
		return returned(node.arguments[0]).flatMap((each) => loose_labels(each, word_of(node)));
	}
	if (!ts.isObjectLiteralExpression(node)) return [];
	const label = property(node, "label") ?? property(node, "value"); // an option without a label is drawn as its value
	if (!label) return [];
	const given = ts.isShorthandPropertyAssignment(label) ? label.name : label.initializer;
	return given && is_fixed(given, true, word) ? [] : [label];
}

/** A field's type where it is written out, null where it is worked out, and "" for an object that has none. */
function type_of(object) {
	const type = property(object, "fieldtype");
	if (!type) return "";
	return ts.isPropertyAssignment(type) && ts.isStringLiteralLike(type.initializer) ? type.initializer.text : null;
}

/** Whether a tag is written out anywhere in the expression. */
function holds_a_tag(node) {
	const text = ts.isStringLiteralLike(node) || ts.isTemplateHead(node) || ts.isTemplateMiddle(node) || ts.isTemplateTail(node) ? node.text : "";
	return /<[a-z]/i.test(text) || Boolean(ts.forEachChild(node, holds_a_tag));
}

/** The field a control is, as in `fields_dict.name`, `fields_dict["name"]` and `get_field("name")`, else "". */
function field_of(expression) {
	const node = bare(expression);
	if (ts.isCallExpression(node)) return last_name(node.expression) === "get_field" ? written(node.arguments[0]) : "";
	if (!(ts.isPropertyAccessExpression(node) || ts.isElementAccessExpression(node)) || last_name(bare(node.expression)) !== "fields_dict") return "";
	return ts.isPropertyAccessExpression(node) ? node.name.text : written(node.argumentExpression);
}

/** The names of the HTML fields a script declares itself. */
function declared(source) {
	const names = [];
	const walk = (node) => {
		if (ts.isObjectLiteralExpression(node) && type_of(node) === "HTML") names.push(written(property(node, "fieldname")?.initializer));
		ts.forEachChild(node, walk);
	};
	walk(source);
	return names.filter(Boolean);
}

/** The options and default a field written out hands to an HTML field: its own, or its namesake's default. */
function given_by(object, html) {
	const type = type_of(object);
	const names = type === "HTML" ? ["options", "default"] : type !== "" && html.has(written(property(object, "fieldname")?.initializer)) ? ["default"] : [];
	return names.map((name) => property(object, name)).filter(Boolean).map((each) => each.initializer ?? each);
}

/** The values a set_value or set_values call gives to HTML fields. */
function values_set(call, html) {
	const [first, second] = call.arguments;
	if (!first) return [];
	const own = ts.isPropertyAccessExpression(call.expression) ? field_of(call.expression.expression) : "";
	if (own) return html.has(own) ? [first] : [];
	const object = bare(first);
	if (!ts.isObjectLiteralExpression(object)) return second && html.has(written(first)) ? [second] : [];
	return object.properties.filter((each) => each.name && html.has(each.name.text)).map((each) => each.initializer ?? each);
}

/** The expressions a node hands to an HTML field as its options. */
function rendered(node, html) {
	if (ts.isObjectLiteralExpression(node)) return given_by(node, html);
	if (ts.isBinaryExpression(node) && node.operatorToken.kind === SyntaxKind.EqualsToken && ts.isPropertyAccessExpression(node.left) && last_name(node.left) === "options") {
		const holder = bare(node.left.expression);
		const known = ts.isPropertyAccessExpression(holder) && last_name(holder) === "df" && html.has(field_of(holder.expression));
		return known || holds_a_tag(node.right) ? [node.right] : [];
	}
	if (!ts.isCallExpression(node)) return [];
	const name = last_name(node.expression);
	if (name === "set_df_property") {
		const [field, what, value] = node.arguments;
		return value && written(what) === "options" && (html.has(written(field)) || holds_a_tag(value)) ? [value] : [];
	}
	return name === "set_value" || name === "set_values" ? values_set(node, html) : [];
}

/** Whether what an HTML field gets can't hold a value: fixed text, or an element, which it appends as it is. */
const is_safe = (node) => ts.isExpression(node) && (is_fixed(node, false) || (ts.isCallExpression(bare(node)) && jquery_root(node)));

/** Whether a chain of calls starts at `$(…)`, as in `$("<p>").text(name)`. */
function jquery_root(expression) {
	const node = bare(expression);
	if (!ts.isCallExpression(node)) return false;
	if (ts.isIdentifier(node.expression)) return node.expression.text === "$";
	return ts.isPropertyAccessExpression(node.expression) && node.arguments.length > 0 && jquery_root(node.expression.expression);
}

/** What a script gets wrong. `html_fields`: the HTML fields of its form, beside those it declares itself. */
function findings_in(name, text, html_fields = []) {
	const source = ts.createSourceFile(name, text, ts.ScriptTarget.Latest, true, ts.ScriptKind.JS);
	const lines = text.split("\n");
	const html = new Set([...html_fields, ...declared(source)]);
	const found = [];
	const add = (node, message) => {
		const at = source.getLineAndCharacterOfPosition(node.getStart(source)).line;
		if (!MARKER.test(lines[at])) found.push({ line: at + 1, message, source: lines[at].trim().slice(0, 160) });
	};
	const walk = (node) => {
		let options;
		if (ts.isObjectLiteralExpression(node) && ["Select", null].includes(type_of(node))) options = property(node, "options")?.initializer;
		if (ts.isCallExpression(node) && last_name(node.expression) === "set_df_property" && written(node.arguments[1]) === "options") options = node.arguments[2];
		for (const label of loose_labels(options)) add(label, LABEL);
		for (const value of rendered(node, html)) if (!is_safe(value)) add(value, TEMPLATE);
		ts.forEachChild(node, walk);
	};
	walk(source);
	return found;
}

/** The app's .js and .json files, as ratchet.py's own_files: a private run also reads those git doesn't track yet, and one that was deleted is skipped. */
function own_files(root, with_new) {
	const listed = (...which) => execFileSync("git", ["-c", "safe.directory=*", "-C", root, "ls-files", "-z", ...which, "--", "*.js", "*.json"], { encoding: "utf8", maxBuffer: 2 ** 26 }).split("\0");
	const names = [...listed(), ...(with_new ? listed("--others", "--exclude-standard") : [])];
	return names.filter((path) => path && !UNSCANNED.some((skip) => `/${path}`.includes(skip)) && existsSync(join(root, path)));
}

/** What own_files gets wrong in a repository with a staged, a deleted, a new and an ignored script. */
function wrong_files() {
	const root = mkdtempSync(join(tmpdir(), "option-labels-"));
	try {
		for (const name of ["staged.js", "gone.js", "new.js", "ignored.js"]) writeFileSync(join(root, name), "");
		writeFileSync(join(root, ".gitignore"), "ignored.js\n");
		for (const words of [["init", "-q"], ["add", "staged.js", "gone.js"]]) execFileSync("git", ["-C", root, ...words]);
		rmSync(join(root, "gone.js"));
		const cases = [
			[false, "staged.js"],
			[true, "staged.js new.js"],
		];
		return cases.map(([with_new, expected]) => [own_files(root, with_new).join(" "), expected]).filter(([read, expected]) => read !== expected).map(([read, expected]) => `read "${read}", not "${expected}"`);
	} finally {
		rmSync(root, { recursive: true });
	}
}

function self_test() {
	const select = (options) => `const f = { fieldtype: "Select", options: ${options} };`;
	const html = (options) => `const f = { fieldname: "note", fieldtype: "HTML", options: ${options} };`;
	const bad = [
		select("[{ value: 1, label: name }]"),
		select("[{ value: 1, label }]"),
		select("[{ value: name }]"),
		select("rows.map((row) => ({ value: row.name, label: row.title }))"),
		select("rows.map((row) => { const a = 1; return { value: a, label: row.title }; })"),
		select("rows.map(function (row) { return { label: row.title }; })"),
		select("[{ value: '', label: '' }, ...rows.map((row) => ({ label: row.title }))]"),
		select("some ? [{ label: name }] : []"),
		select("[{ label: __(name) }]"),
		select('[{ label: __("For {0}", [name]) }]'),
		select("[{ label: `For ${name}` }]"),
		select('[{ label: name || "None" }]'),
		select('["Letter", name].map((one) => ({ value: one, label: __(one) }))'),
		select('["Letter"].map((one) => ({ value: one, label: name }))'),
		select('["Letter"].map((one, at) => ({ value: one, label: names[at] }))'),
		select('["Letter"].map((one) => { one = name; return { value: one, label: one }; })'),
		select('["Letter"].flatMap((one) => rows.map((one) => ({ label: one })))'),
		select('["Letter"].map((...one) => ({ label: one }))'),
		select("WORDS.map((one) => ({ value: one, label: __(one) }))"),
		select("[{ label: name }] /* below */ }; // html: ok\nconst g = {"),
		"const f = { fieldtype, options: [{ label: name }] };",
		'frm.set_df_property("kind", "options", [{ label: name }]);',
		html("name"),
		html("`<p>${name}</p>`"),
		html("`<p>${frappe.utils.escape_html(name)}</p>`"),
		html('__("For {0}", [frappe.utils.escape_html(name)])'),
		html('"<p>" + name + "</p>"'),
		html("line_html(row)"),
		'const f = { fieldtype: "HTML", options };',
		'const f = { fieldtype: "HTML", default: name };',
		'const both = [{ fieldname: "note", fieldtype: "HTML" }, { fieldname: "note", fieldtype: "Data", default: name }];',
		'frappe.prompt([{ fieldtype: "HTML", options: help }], run);',
		'frm.set_df_property("form_note", "options", name);',
		'frm.set_df_property(field, "options", `<p>${name}</p>`);',
		'frm.set_value("form_note", name);',
		"frm.set_value({ form_note: name, other: name });",
		"dialog.set_values({ form_note: name });",
		"dialog.fields_dict.form_note.set_value(name);",
		'dialog.fields_dict["form_note"]?.set_value(name);',
		'frm.get_field("form_note").set_value(name);',
		'frm.get_field("form_note").set_value($("<p>").text(name).html());',
		'frm.get_field("form_note").df.options = name;',
		"field.options = `<p>${name}</p>`;",
		`${html('""')} dialog.set_value("note", name);`,
	];
	const good = [
		select('[{ value: 1, label: "One" }]'),
		select('[{ value: 1, label: __("One") }]'),
		select('[{ label: __("For {0}", [frappe.utils.escape_html(name)]) }]'),
		select("rows.map((row) => ({ label: frappe.utils.escape_html(row.title) }))"),
		select('[{ label: some ? __("Yes") : "No" }]'),
		select('[{ label: `${__("One")} (${2})` }]'),
		select('[{ value: "One" }, { disabled: name }]'),
		select('[{ value: name, label: "One" }]'),
		select("rows.map((row) => { rows.map(() => { return { label: name }; }); return { value: 1 }; })"),
		select('["Letter", "Email"].map((one) => ({ value: one, label: __(one) }))'),
		select('["Letter", "Email"].map((value) => ({ value }))'),
		select('[{ value: "" }, ...["Letter"].map((one) => ({ value: one, label: `${__(one)} (1)` }))]'),
		select("WORDS.map((one) => ({ value: one, label: __(one) })) // html: our own fixed list of words\n"),
		select("rows"),
		select("[{ label: name }] // html: names from our own fixed list\n"),
		"// { fieldtype: 'Select', options: [{ label: name }] }",
		"/** @type {{ fieldtype: string, options: { label: string }[] }} */ let f;",
		'const f = { fieldtype: "Table", options: [{ label: name }] };',
		"const chart = { options: [{ label: name }] };",
		'frm.set_df_property("kind", "label", name);',
		'const f = { fieldtype: "HTML" };',
		'const f = { fieldtype: "HTML", default: "<p>Fixed</p>" };',
		'const f = { fieldname: "who", fieldtype: "Data", default: name };',
		html('"<p>Fixed</p>"'),
		html('`<p>${__("Fixed")}</p>`'),
		html('some ? __("Fixed") : ""'),
		html("name // html: braces are written as entities\n"),
		'frm.get_field("form_note").$wrapper.html(`<p>${name}</p>`);',
		'frm.get_field("form_note").set_value($("<p>").text(name));',
		'frm.set_df_property("form_note", "options", "");',
		'frm.set_df_property("customer", "options", names);',
		'frm.set_value("customer", name);',
		"frm.set_value({ customer: name });",
		"dialog.fields_dict.customer.set_value(name);",
		"frm.set_value();",
		"chart.options = name;",
	];
	const count = (text) => findings_in("a.js", text, ["form_note"]).length;
	const wrong = [...bad.filter((text) => count(text) !== 1).map((text) => `not found once: ${text}`), ...good.filter(count).map((text) => `found: ${text}`), ...wrong_files()];
	for (const line of wrong) console.log(line);
	console.log(`field options self-test: ${bad.length + good.length} examples, ${wrong.length} wrong`);
	return wrong.length ? 1 : 0;
}

function main([root, fork]) {
	if (root === "--self-test") return self_test();
	if (!root) {
		console.log("usage: option_labels.cjs --self-test | <root> [<fork lines>]");
		return 2;
	}
	// ratchet.py forklines: path → its changed lines, or null for a file the fork added.
	const owned = fork ? JSON.parse(readFileSync(fork, "utf8")).lines : null;
	const owns = (path, line) => !owned || (path in owned && (owned[path] === null || owned[path].includes(line)));
	const paths = own_files(root, Boolean(process.env.SECURITY_DETAILS));
	const present = new Set(paths);
	const read = (path) => readFileSync(join(root, path), "utf8");
	const html_names = (fields) => fields.filter((field) => field.fieldtype === "HTML").map((field) => field.fieldname);
	const custom = paths.filter((path) => path.endsWith("/fixtures/custom_field.json")).flatMap((path) => html_names(JSON.parse(read(path))));
	let count = 0;
	for (const path of paths.filter((each) => each.endsWith(".js"))) {
		const beside = `${path}on`; // the DocType's own JSON: stall.js, stall.json
		const own = path.includes("/doctype/") && present.has(beside) ? html_names(JSON.parse(read(beside)).fields ?? []) : [];
		const found = findings_in(path, read(path), [...custom, ...own]).filter(({ line }) => owns(path, line));
		count += found.length;
		if (process.env.SECURITY_DETAILS) for (const { line, message, source } of found) console.log(`${path}:${line}: ${message}: ${source}`);
		else if (found.length) console.log(`${path}: ${found.length} found`);
	}
	if (count && !process.env.SECURITY_DETAILS) console.log(HOW_TO_SEE);
	console.log(`field options: ${count} found`);
	return count ? 1 : 0;
}

process.exitCode = main(process.argv.slice(2));
