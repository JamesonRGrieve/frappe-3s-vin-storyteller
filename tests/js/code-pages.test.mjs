// SPDX-License-Identifier: AGPL-3.0-or-later
// Unit tests for the per-code pages' pure helpers (card 330). Run: node --test 'tests/js/*.test.mjs'
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const source = readFileSync(new URL("../../vin_storyteller/public/js/storyteller-core.js", import.meta.url), "utf8");
const sandbox = { URLSearchParams };
vm.createContext(sandbox);
vm.runInContext(readFileSync(new URL("../../vin_storyteller/public/js/translate.js", import.meta.url), "utf8"), sandbox);
vm.runInContext(readFileSync(new URL("../../vin_storyteller/tests/cars_3s/public/js/platform.js", import.meta.url), "utf8"), sandbox);
vm.runInContext(source, sandbox);
const core = sandbox.VinStorytellerCore;
const plain = (value) => JSON.parse(JSON.stringify(value));

test("codeHref writes query addresses by default and path addresses on request", () => {
	assert.equal(core.codeHref("paint", "t87"), "/storyteller/paint?code=T87");
	assert.equal(core.codeHref("interior", " 12a ", "Z16A"), "/storyteller/interior?code=12A");
	assert.equal(core.codeHref("option", "302", "z16a"), "/storyteller/option?model=Z16A&code=302");
	assert.equal(core.codeHref("paint", "T87", "", "path"), "/storyteller/paint/T87");
	assert.equal(core.codeHref("option", "302", "Z16A", "path"), "/storyteller/option/Z16A/302");
	assert.equal(core.indexHref("option"), "/storyteller/option");
});

test("codeHref has no address for what is no code page", () => {
	for (const [kind, code, model] of [
		["paint", "", ""],
		["paint", "EXT", ""],
		["interior", "INT", ""],
		["option", "EQU", "Z16A"],
		["option", "302", ""],
		["option", "302", "Z16"],
		["paint", "T8&7", ""],
		["paint", "<b>", ""],
		["wheels", "T87", ""],
		["paint", null, null],
	]) {
		assert.equal(core.codeHref(kind, code, model), null, `${kind} ${code} ${model}`);
	}
});

test("parseCodeRoute reads both address styles", () => {
	assert.deepEqual(plain(core.parseCodeRoute("/storyteller/paint", "?code=t87")), { kind: "paint", code: "T87", model: "" });
	assert.deepEqual(plain(core.parseCodeRoute("/storyteller/paint/T87", "")), { kind: "paint", code: "T87", model: "" });
	assert.deepEqual(plain(core.parseCodeRoute("/storyteller/option/", "?model=Z16A&code=302")), {
		kind: "option",
		code: "302",
		model: "Z16A",
	});
	assert.deepEqual(plain(core.parseCodeRoute("/storyteller/option/z16a/302", "")), {
		kind: "option",
		code: "302",
		model: "Z16A",
	});
	assert.deepEqual(plain(core.parseCodeRoute("/storyteller/interior/12A/", "?code=99Z")), {
		kind: "interior",
		code: "12A",
		model: "",
	});
});

test("parseCodeRoute: an index, an invalid code, and not a code page", () => {
	assert.deepEqual(plain(core.parseCodeRoute("/storyteller/interior", "")), { kind: "interior", code: "", model: "" });
	for (const [path, search] of [
		["/storyteller/paint", "?code=EXT"],
		["/storyteller/paint/%E0%A4%A", ""],
		["/storyteller/option", "?code=302"],
		["/storyteller/option/Z16A", ""],
		["/storyteller/paint", "?code=<script>"],
	]) {
		assert.deepEqual(plain(core.parseCodeRoute(path, search)), { kind: path.split("/")[2], code: "", model: "", invalid: true }, path + search);
	}
	assert.equal(core.parseCodeRoute("/storyteller", ""), null);
	assert.equal(core.parseCodeRoute("/storyteller/wheels/T87", ""), null);
	assert.equal(core.parseCodeRoute("/about", "?code=T87"), null);
});

test("a name's source is cited, each manufacturer's where they differ", () => {
	const names = [
		{ manufacturer: "Mitsubishi", name: "Lamp Black", source: "Not recorded" },
		{ manufacturer: "Dodge", name: "Jet Black", source: "1994 Dodge Stealth brochure" },
	];
	assert.equal(core.codeSourceText({ names }), "Name source: Mitsubishi: Not recorded · Dodge: 1994 Dodge Stealth brochure");
	assert.equal(core.codeSourceText({ names: names.slice(0, 1) }), "Name source: Not recorded");
	assert.equal(core.codeSourceText({ names: [], source: "Factory document", basis: "A window sticker" }), "Name source: Factory document. A window sticker");
	assert.equal(core.codeSourceText({}), "");
	assert.equal(core.nameSourceText(undefined), "");
	const items = [{ source: "CAPS 2004" }, { source: "CAPS 2004" }, {}, { source: "ASA Japan 2008" }];
	assert.equal(core.namesSourceText(items), "Name source: CAPS 2004, ASA Japan 2008");
	assert.equal(core.namesSourceText([{ code: "ZZ1", description: "MISSING" }]), "");
});

test("codeTitle and codeNamesText", () => {
	const paint = { kind: "paint", code: "T87", model_code: "", description: "Fiji Blue", names: [{ manufacturer: "Mitsubishi", name: "Fiji Blue" }, { manufacturer: "Dodge", name: "Bright Blue" }] };
	assert.equal(core.codeTitle(paint), "Paint T87 · Fiji Blue");
	assert.equal(core.codeNamesText(paint), "Mitsubishi: Fiji Blue · Dodge: Bright Blue");
	const interior = { kind: "interior", code: "04H", model_code: "", description: "MISSING", names: [] };
	assert.equal(core.codeTitle(interior), "Interior 04H");
	assert.match(core.codeNamesText(interior), /^Not yet decoded/);
	assert.equal(core.codeNamesText({ ...interior, description: "Grey cloth" }), "Grey cloth");
	assert.equal(core.codeTitle({ kind: "option", code: "302", model_code: "Z16A", description: "MISSING", names: [] }), "Option 302 · Z16A");
});

test("spanText and shareText", () => {
	const page = { first_built: "the 1st production period of May, 1992", last_built: "the 3rd production period of July, 2000" };
	assert.equal(core.spanText(page), "The first was built in the 1st production period of May, 1992, and the last in the 3rd production period of July, 2000.");
	assert.equal(core.spanText({ first_built: "x", last_built: "x" }), "Every one was built in x.");
	assert.equal(core.spanText({ first_built: "", last_built: "" }), "");
	assert.equal(core.shareText(16889, 25626), "66%");
	assert.equal(core.shareText(43, 25626), "0.2%");
	assert.equal(core.shareText(1, 0), "");
});

test("pairingText, fitParts and indexEntryParts", () => {
	assert.equal(core.pairingText({ code: "12A", description: "Grey", count: 5 }), "Grey · 12A");
	assert.equal(core.pairingText({ code: "39H", description: "MISSING", count: 5 }), "39H");
	assert.equal(core.pairingText({ code: "", description: "MISSING", count: 1 }), "Not on record");
	assert.deepEqual(
		plain(
			core.fitParts({
				classification: { code: "MNGF", description: "GTO TWIN-TURBO,5FM/T" },
				model_year: "1992",
				items: [{ code: "K03", description: "LEATHER SEAT & ROOM TRIM" }, { code: "ZZ1", description: "MISSING" }],
				cars: 1204,
				source: "ASA Japan 2008",
			}),
		),
		{ grade: "1992 · GTO TWIN-TURBO,5FM/T · MNGF", items: ["LEATHER SEAT & ROOM TRIM · K03", "Not yet decoded · ZZ1"], cars: "1,204 cars built so" },
	);
	assert.deepEqual(
		plain(core.indexEntryParts({ code: "302", model_code: "Z16A", description: "MISSING", total: 2699, by_model: [{ model: "GTO", count: 2699 }] })),
		{ code: "302 · Z16A", description: "Not yet decoded", total: "2,699", models: "2,699 GTOs" },
	);
});

test("modelNoun names a model count without its number", () => {
	assert.equal(core.modelNoun({ model: "GTO", count: 1 }), "GTO");
	assert.equal(core.modelNoun({ model: "Stealth", count: 2 }), "Stealths");
	assert.equal(core.modelNoun({ model: "3000GT", count: 5 }), "3000GTs");
});

// Card 388: an option code's cars on record from a parts catalogue, counted apart from the factory records.
test("an index row counts catalogue cars apart from the factory total", () => {
	const row = (total, by_model, catalogue_cars) =>
		plain(core.indexEntryParts({ code: "T60", model_code: "Z16A", description: "MISSING", total, by_model, catalogue_cars }));
	assert.deepEqual(row(0, [], 293), { code: "T60 · Z16A", description: "Not yet decoded", total: "0", models: "293 on record from the parts catalogue" });
	assert.equal(row(5, [{ model: "3000GT", count: 5 }], 61).models, "5 3000GTs; 61 more on record from the parts catalogue");
	assert.equal(row(5, [{ model: "3000GT", count: 5 }], 0).models, "5 3000GTs");
});

test("catalogueParts decodes by the 3-cars rule and says where the cars came from", () => {
	const catalogue = {
		source: "PartsSouq 2026-11", cars: 658, listed: 658, first_built: "June 1992", last_built: "March 1998",
		by_line: [{ manufacturer: "Mitsubishi", model: "3000GT", trim: "Twin Turbo (LHD)", model_code: "Z16A", count: 658, source: "ASA General 2008", name: "Mitsubishi 3000GT Twin Turbo (LHD)" }],
		items: [
			{ description: "GERMANY SPEC", cars: 658, decoded: true },
			{ description: "SEAT HEATER", cars: 65, decoded: false },
		],
	};
	const parts = plain(core.catalogueParts(catalogue));
	assert.equal(parts.total, "658");
	assert.match(parts.label, /^cars with this code on record from Mitsubishi's online parts catalogue, counted apart/);
	assert.equal(parts.span, "The first was built in June 1992, and the last in March 1998.");
	assert.deepEqual(parts.lines, [["Mitsubishi 3000GT Twin Turbo (LHD) (Z16A)", "658", "ASA General 2008"]]);
	assert.deepEqual(parts.items, ["GERMANY SPEC"]);
	assert.deepEqual(parts.some, ["SEAT HEATER · 65 of 658 cars"]);
	assert.match(parts.rule, /658 cars' own option lists: each item at least 3 of them, and at least half, list/);
	assert.match(parts.source, /PartsSouq, November 2026\)\. These cars are not in Mitsubishi's factory production records\.$/);

	const few = plain(core.catalogueParts({ ...catalogue, cars: 1, listed: 1, items: [], first_built: "July 1992", last_built: "July 1992" }));
	assert.equal(few.span, "It was built in July 1992.");
	assert.match(few.rule, /^Too few of these cars have their own option list/);
	assert.match(plain(core.catalogueParts({ ...catalogue, items: [catalogue.items[1]] })).rule, /agree on no item/);
	// Every car has a factory record: the contents stay, and nothing is counted apart.
	const own = plain(core.catalogueParts({ ...catalogue, cars: 0, by_line: [], first_built: "", last_built: "" }));
	assert.deepEqual([parts.counted, own.counted, own.items, own.rule], [true, false, parts.items, parts.rule]);
	assert.equal(parts.heading, "From the parts catalogue, not the factory records");
	assert.equal(own.heading, "From the cars' own option lists");
	assert.match(own.source, /^Source: .*PartsSouq/);
	assert.doesNotMatch(own.source, /not in/);
});

test("a catalogue car's equipment is headed and coded as the catalogue's", () => {
	const story = { partial: true, equipment_source: "PartsSouq 2026-11", equipment: { code: "T60", description: "MISSING" }, equipment_items: [{ code: "", description: "SUNROOF" }] };
	assert.equal(core.equipmentHeading(story), "Equipment in the parts catalogue");
	assert.equal(core.equipmentHeading({ ...story, partial: false }), "Equipment from the factory");
	assert.equal(core.equipmentCodeText(story), "T60 · contents listed below");
	assert.equal(core.equipmentCodeText({ ...story, equipment_items: [] }), "Not yet decoded · T60");
	assert.equal(core.equipmentCodeText({ ...story, equipment: { code: "302", description: "Leather" } }), "Leather · 302");
});

test("a code decoded only from the parts catalogue says so", () => {
	const page = { kind: "option", code: "T60", description: "MISSING", catalogue: { items: [{ description: "SUNROOF", cars: 3, decoded: true }] } };
	assert.equal(core.codeNamesText(page), "Decoded from the parts catalogue, below.");
	assert.match(core.codeNamesText({ ...page, catalogue: null }), /^Not yet decoded\./);
});

test("a platform with a key and pages of its own is named in every request, and its links stay on its pages", () => {
	const own = { URLSearchParams };
	vm.createContext(own);
	const file = (path) => readFileSync(new URL(`../../vin_storyteller/${path}`, import.meta.url), "utf8");
	for (const path of ["public/js/translate.js", "tests/cars_3s/public/js/platform.js"]) vm.runInContext(file(path), own);
	vm.runInContext('globalThis.VinPlatform = { ...globalThis.VinPlatform, key: "other", pages: "/history" };', own);
	vm.runInContext(source, own);
	const other = own.VinStorytellerCore;
	assert.equal(other.asked("/api?vin=1"), "/api?vin=1&platform=other");
	assert.equal(other.asked("/api"), "/api?platform=other");
	assert.equal(core.asked("/api"), "/api");
	assert.equal(other.storyAddress("https://example.com", "V"), "https://example.com/history?vin=V");
	assert.match(other.shareHref("https://example.com", "V"), /share\?vin=V&platform=other$/);
	assert.equal(other.codeHref("paint", "T87"), "/history/paint?code=T87");
	assert.deepEqual(plain(other.parseCodeRoute("/history/paint/T87", "")), { kind: "paint", code: "T87", model: "" });
	assert.equal(other.parseCodeRoute("/storyteller/paint/T87", ""), null);
	assert.equal(other.parseCodeRoute("/historypaint/T87", ""), null);
});
