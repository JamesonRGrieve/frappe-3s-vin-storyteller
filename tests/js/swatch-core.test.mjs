// SPDX-License-Identifier: AGPL-3.0-or-later
// Unit tests for the swatches' pure logic. Run: node --test 'tests/js/*.test.mjs'
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const source = readFileSync(new URL("../../vin_storyteller/public/js/swatch-core.js", import.meta.url), "utf8");
const sandbox = {};
vm.createContext(sandbox);
vm.runInContext(readFileSync(new URL("../../vin_storyteller/public/js/translate.js", import.meta.url), "utf8"), sandbox);
vm.runInContext(source, sandbox);
const core = sandbox.VinSwatchCore;
const plain = (value) => JSON.parse(JSON.stringify(value));
// The interior tones ship in swatches.json (swatches.py INTERIOR_TONES).
const TONES = JSON.parse(readFileSync(new URL("../../vin_storyteller/public/data/swatches.json", import.meta.url), "utf8")).interior_tones;
const near = (a, b, eps = 1e-6) => assert.ok(Math.abs(a - b) < eps, `${a} ≉ ${b}`);

test("exposes a frozen helper set", () => {
	assert.ok(Object.isFrozen(core));
	assert.ok(Object.isFrozen(core.FINISHES.pearl));
});

test("parseHex and toHex round-trip and reject anything but 6-digit hex", () => {
	assert.deepEqual(plain(core.parseHex("#FF8000")), { r: 1, g: 128 / 255, b: 0 });
	assert.deepEqual(plain(core.parseHex("ff8000")), plain(core.parseHex("#FF8000")));
	assert.equal(core.toHex(core.parseHex("#1a2b3c")), "#1A2B3C");
	for (const bad of [null, undefined, "", "#FFF", "#GGGGGG", "MISSING", "#1234567"]) {
		assert.equal(core.parseHex(bad), null, String(bad));
	}
	assert.equal(core.toHex({ r: 2, g: -1, b: 0.5 }), "#FF0080");
});

test("sRGB transfer functions invert each other and hit known points", () => {
	near(core.srgbToLinear(0), 0);
	near(core.srgbToLinear(1), 1);
	near(core.srgbToLinear(0.5), 0.214041, 1e-5);
	for (const v of [0, 0.02, 0.2, 0.5, 0.9, 1]) near(core.linearToSrgb(core.srgbToLinear(v)), v);
});

test("mix works in linear light; luminance follows WCAG", () => {
	const black = { r: 0, g: 0, b: 0 };
	const white = { r: 1, g: 1, b: 1 };
	assert.equal(core.toHex(core.mix(black, white, 0)), "#000000");
	assert.equal(core.toHex(core.mix(black, white, 1)), "#FFFFFF");
	// Half-way in linear light is brighter than sRGB 0.5.
	assert.equal(core.toHex(core.mix(black, white, 0.5)), "#BCBCBC");
	near(core.luminance(white), 1);
	near(core.luminance(black), 0);
	near(core.luminance(core.parseHex("#FF0000")), 0.2126);
});

test("HSL round-trips and rotates hue", () => {
	for (const hex of ["#4F8EBF", "#AF1F41", "#808080", "#00FF00"]) {
		assert.equal(core.toHex(core.hslToRgb(core.rgbToHsl(core.parseHex(hex)))), hex);
	}
	assert.equal(core.toHex(core.rotateHue(core.parseHex("#FF0000"), 120)), "#00FF00");
	assert.equal(core.toHex(core.rotateHue(core.parseHex("#FF0000"), -120)), "#0000FF");
});

test("finishFromName reads Mitsubishi's Mica and Dodge's Pearl/Metallic", () => {
	assert.equal(core.finishFromName("Danube Blue Mica"), "pearl");
	assert.equal(core.finishFromName("Galaxy White Pearl"), "pearl");
	assert.equal(core.finishFromName("Fiji Blue Metallic"), "metallic");
	assert.equal(core.finishFromName("Caracas Red"), "solid");
	assert.equal(core.finishFromName("MISSING"), "");
	assert.equal(core.finishFromName(""), "");
	assert.equal(core.finishFromName(null), "");
});

test("paintSwatch uses only a published hex; anything else is the neutral 'not on file' panel", () => {
	const sourced = core.paintSwatch({ hex: "#2C4F8C", finish: "pearl", name: "Danube Blue Mica", source: "https://x" }, "");
	assert.equal(sourced.status, "sourced");
	assert.equal(sourced.label, "Danube Blue Mica");
	assert.equal(core.toHex(sourced.base), "#2C4F8C");
	assert.equal(sourced.params, core.FINISHES.pearl);
	assert.ok(sourced.flake, "a pearl gets a derived interference colour");

	const published = core.paintSwatch({ hex: "#101010", flake_hex: "#C0A060", finish: "pearl" }, "Solano Black Pearl");
	assert.equal(core.toHex(published.flake), "#C0A060");

	for (const entry of [undefined, null, { name: "Fire Storm", finish: "solid" }, { hex: "MISSING" }]) {
		const missing = core.paintSwatch(entry, "Fire Storm");
		assert.equal(missing.status, "missing");
		assert.equal(missing.label, core.NOT_ON_FILE);
		assert.equal(core.toHex(missing.base), core.NEUTRAL);
		assert.equal(missing.flake, null);
		assert.equal(core.shaderMode(missing), core.MODES.plain);
	}
});

test("paintSwatch: the story's description names it and sets the finish when it says so", () => {
	const s = core.paintSwatch({ hex: "#3060A0", finish: "solid", name: "Old" }, "Fiji Blue Metallic");
	assert.equal(s.name, "Fiji Blue Metallic");
	assert.equal(s.finish, "metallic");
	const undecoded = core.paintSwatch({ hex: "#3060A0", finish: "pearl", name: "Table name" }, "MISSING");
	assert.equal(undecoded.name, "Table name");
	assert.equal(undecoded.finish, "pearl");
	assert.equal(core.paintSwatch({ hex: "#3060A0" }, "").finish, "solid");
});

test("paintSwatch says where the name it brings comes from", () => {
	const entry = { hex: "#182D58", mitsubishi_name: "Danube Blue Mica", dodge_name: "Dark Blue Pearl", dodge_name_source: "1994 Dodge Stealth brochure, Exterior Colors chart" };
	assert.equal(core.paintSwatch(entry, "MISSING", "Dodge").nameSource, "1994 Dodge Stealth brochure");
	assert.equal(core.paintSwatch(entry, "MISSING", "Mitsubishi").nameSource, "Not recorded");
	assert.equal(core.paintSwatch({ hex: "#112233", dodge_name: "Blue" }, "MISSING", "Dodge").nameSource, "Not recorded");
});

test("derivedFlake: metallic lifts toward white; a white pearl gets a warm tint", () => {
	const base = core.parseHex("#204080");
	assert.ok(core.luminance(core.derivedFlake(base, "metallic")) > core.luminance(base));
	const whitePearl = core.derivedFlake(core.parseHex("#F2F2F0"), "pearl");
	assert.ok(whitePearl.r > whitePearl.b, "warm");
	const blackPearl = core.derivedFlake(core.parseHex("#101010"), "pearl");
	assert.ok(core.luminance(blackPearl) < core.luminance(whitePearl), "a black pearl's tint stays darker than a white pearl's");
});

test("interiorMaterial: the description wins, then the table's decision, else unknown", () => {
	assert.deepEqual(plain(core.interiorMaterial({ material: "cloth", basis: "x" }, "Tan Leather, Power Seats")), {
		material: "leather",
		confidence: "decided",
		basis: "description",
	});
	assert.deepEqual(plain(core.interiorMaterial(null, "Charcoal Cloth, Power Seats")), {
		material: "cloth",
		confidence: "decided",
		basis: "description",
	});
	assert.deepEqual(
		plain(core.interiorMaterial({ material: "leather", confidence: "decided", basis: "K03 on all 1437 GTOs" }, "MISSING")),
		{ material: "leather", confidence: "decided", basis: "K03 on all 1437 GTOs" },
	);
	assert.equal(core.interiorMaterial({ material: "cloth" }, "").confidence, "inferred", "a table entry without one is not decided");
	const none = { material: "unknown", confidence: "", basis: "" };
	assert.deepEqual(plain(core.interiorMaterial({ material: "unknown" }, "")), none);
	assert.deepEqual(plain(core.interiorMaterial(undefined, undefined)), none);
});

test("interiorTone finds the colour word; interiorSwatch says when nothing is on file", () => {
	assert.equal(core.interiorTone("Charcoal Cloth, Power Seats", TONES).word, "charcoal");
	assert.equal(core.interiorTone("Red Leather", TONES).word, "red");
	assert.equal(core.interiorTone("Redwood", TONES), null);
	assert.equal(core.interiorTone("MISSING", TONES), null);

	const named = core.interiorSwatch({ material: "cloth" }, "Red Cloth, Power Seats", TONES);
	assert.equal(named.status, "named");
	assert.equal(named.material, "cloth");
	assert.equal(core.shaderMode(named), core.MODES.cloth);

	const unnamed = core.interiorSwatch({ material: "leather", basis: "K03" }, "MISSING", TONES);
	assert.equal(unnamed.status, "missing");
	assert.equal(unnamed.material, "leather");
	assert.equal(unnamed.label, core.NOT_ON_FILE);
	assert.equal(core.toHex(unnamed.base), core.NEUTRAL);
	assert.equal(core.shaderMode(unnamed), core.MODES.leather, "the texture still shows the material");
	assert.equal(core.shaderMode(core.interiorSwatch(null, "", TONES)), core.MODES.plain);
});

test("uniformsFor gives linear colours and numeric finish parameters", () => {
	const u = core.uniformsFor(core.paintSwatch({ hex: "#FFFFFF", finish: "metallic" }, ""), 5);
	assert.equal(u.mode, core.MODES.paint);
	assert.deepEqual(plain(u.base), [1, 1, 1]);
	assert.equal(u.finish.length, 4);
	assert.equal(u.surface.length, 2);
	assert.ok(u.finish.every((v) => typeof v === "number" && Number.isFinite(v)));
	assert.equal(u.seed, 5);
	assert.equal(core.uniformsFor(core.paintSwatch(null, ""), -3).seed, 994);
});

test("seedFor is stable and bounded", () => {
	assert.equal(core.seedFor("W75"), core.seedFor("W75"));
	assert.notEqual(core.seedFor("W75"), core.seedFor("WA5"));
	for (const code of ["", "R71", "X94", null]) {
		const s = core.seedFor(code);
		assert.ok(Number.isInteger(s) && s >= 0 && s < 997);
	}
});

test("staticBackground is a CSS gradient in the swatch colour", () => {
	const css = core.staticBackground(core.paintSwatch({ hex: "#AF1F41" }, ""));
	assert.match(css, /^linear-gradient\(135deg, #[0-9A-F]{6} 0%, #AF1F41 45%, #[0-9A-F]{6} 100%\)$/);
});

test("motionMode: still under reduced motion, pointer on desktop, scroll on touch", () => {
	assert.equal(core.motionMode({ reducedMotion: true, finePointer: true }), "still");
	assert.equal(core.motionMode({ reducedMotion: false, finePointer: true }), "pointer");
	assert.equal(core.motionMode({ reducedMotion: false, finePointer: false }), "scroll");
});

test("lightFromPointer maps the viewport to -1..1 and clamps", () => {
	assert.deepEqual(plain(core.lightFromPointer(0, 0, 200, 100)), { x: -1, y: -1 });
	assert.deepEqual(plain(core.lightFromPointer(100, 50, 200, 100)), { x: 0, y: 0 });
	assert.deepEqual(plain(core.lightFromPointer(400, -50, 200, 100)), { x: 1, y: -1 });
	assert.deepEqual(plain(core.lightFromPointer(1, 1, 0, 0)), plain(core.REST_LIGHT));
});

test("lightFromScroll sweeps top to bottom as the swatch crosses the viewport", () => {
	const top = core.lightFromScroll(0, 800);
	const mid = core.lightFromScroll(400, 800);
	const bottom = core.lightFromScroll(2000, 800);
	near(top.y, -1);
	near(mid.y, 0);
	near(bottom.y, 1);
	near(mid.x, 0);
	assert.deepEqual(plain(core.lightFromScroll(10, 0)), plain(core.REST_LIGHT));
});

test("approach eases toward the target, frame-rate independently", () => {
	const from = { x: 0, y: 0 };
	const to = { x: 1, y: -1 };
	assert.deepEqual(plain(core.approach(from, to, 0)), { x: 0, y: 0 });
	const one = core.approach(from, to, 0.032);
	const two = core.approach(core.approach(from, to, 0.016), to, 0.016);
	near(one.x, two.x);
	assert.ok(core.settled(core.approach(from, to, 5), to));
	assert.equal(core.settled(from, to), false);
});

test("canvasSize uses device pixels up to 2x and caps the longest side", () => {
	assert.deepEqual(plain(core.canvasSize(160, 100, 1)), { width: 160, height: 100 });
	assert.deepEqual(plain(core.canvasSize(160, 100, 3)), { width: 320, height: 200 });
	assert.deepEqual(plain(core.canvasSize(600, 300, 2)), { width: 640, height: 320 });
	assert.deepEqual(plain(core.canvasSize(0, 0, undefined)), { width: 1, height: 1 });
});

test("captionParts names the swatch and never implies a colour that isn't on file", () => {
	const paint = core.paintSwatch({ hex: "#AF1F41", finish: "pearl" }, "Morocco Red Mica");
	assert.deepEqual(plain(core.captionParts(paint, "R25")), { title: "Morocco Red Mica · R25", detail: "Pearl" });
	assert.deepEqual(plain(core.captionParts(core.paintSwatch(null, "Fire Storm"), "R38")), {
		title: "Fire Storm · R38",
		detail: "Colour not on file",
	});
	assert.deepEqual(plain(core.captionParts(core.paintSwatch(null, ""), "")), { title: "Paint", detail: "No colour on record" });
	assert.deepEqual(plain(core.captionParts(core.interiorSwatch(null, "Tan Leather, Power Seats", TONES), "18T")), {
		title: "Tan Leather, Power Seats · 18T",
		detail: "Leather · representative shade",
	});
	assert.deepEqual(plain(core.captionParts(core.interiorSwatch({ material: "cloth", confidence: "decided" }, "MISSING", TONES), "04H")), {
		title: "Interior · 04H",
		detail: "Cloth · Colour not on file",
	});
	assert.deepEqual(plain(core.captionParts(core.interiorSwatch({ material: "leather", confidence: "inferred" }, "MISSING", TONES), "14T")), {
		title: "Interior · 14T",
		detail: "Leather (likely) · Colour not on file",
	});
	assert.deepEqual(plain(core.captionParts(core.interiorSwatch(null, "", TONES), "")), { title: "Interior", detail: "No interior on record" });
});

test("pearl paints use their own texture coordinates; metallic, solid and interiors don't", () => {
	assert.equal(core.uniformsFor(core.paintSwatch({ hex: "#F2F2EE", finish: "pearl" }, "")).uvMap, 1);
	assert.equal(core.uniformsFor(core.paintSwatch({ hex: "#4F8EBF", finish: "metallic" }, "")).uvMap, 0);
	assert.equal(core.uniformsFor(core.paintSwatch({ hex: "#AA0000", finish: "solid" }, "")).uvMap, 0);
});

test("the swatch data carries its script's version", () => {
	assert.equal(core.versionOf("https://3shub.ca/assets/vin_storyteller/js/swatch.js?v=03006d8"), "03006d8");
	assert.equal(core.versionOf("/assets/vin_storyteller/js/swatch.js"), "");
	assert.equal(core.versionOf(undefined), "");
	assert.equal(core.versionedUrl("/assets/x.json", "abc1234"), "/assets/x.json?v=abc1234");
	assert.equal(core.versionedUrl("/assets/x.json", ""), "/assets/x.json");
});

test("paintSwatch draws a Dodge car in Dodge's published value; a code page draws a Stealth-only code in Dodge's", () => {
	const b34 = { hex: "#4B69A1", source: "https://m", dodge_hex: "#0E2888", dodge_source: "https://d", finish: "pearl", models: ["3000GT", "Stealth"] };
	assert.equal(core.toHex(core.paintSwatch(b34, "", "Mitsubishi").base), "#4B69A1");
	const dodge = core.paintSwatch(b34, "", "Dodge");
	assert.equal(core.toHex(dodge.base), "#0E2888");
	assert.equal(dodge.source, "https://d");
	assert.equal(core.toHex(core.paintSwatch(b34, "").base), "#4B69A1");
	assert.equal(core.toHex(core.paintSwatch({ ...b34, models: ["Stealth"] }, "").base), "#0E2888");
	// No Dodge value: a Dodge car keeps the one published value.
	assert.equal(core.toHex(core.paintSwatch({ hex: "#F9FBFD", finish: "solid" }, "", "Dodge").base), "#F9FBFD");
});

test("a derived paint is drawn but captioned as an approximate colour", () => {
	const s = core.paintSwatch({ hex: "#F9FBFD", finish: "solid", name: "Patrol-car White", approximate: true, source: "https://x" }, "");
	assert.equal(s.status, "derived");
	assert.equal(core.shaderMode(s), core.MODES.paint);
	assert.equal(core.captionParts(s, "W9X").detail, "Solid · approximate colour");
	assert.equal(core.captionParts(core.paintSwatch({ hex: "#F9FBFD", finish: "solid", name: "W" }, ""), "W32").detail, "Solid");
});

test("an interior's colour word comes from its description, else the table, a letter-inferred one said to be likely", () => {
	const fromTable = core.interiorSwatch({ material: "cloth", confidence: "decided", basis: "b", colour: "Charcoal", colour_confidence: "letter" }, "", TONES);
	assert.equal(fromTable.status, "named");
	assert.equal(core.toHex(fromTable.base), "#3A3B3E");
	assert.equal(core.captionParts(fromTable, "05H").detail, "Charcoal (likely) cloth · representative shade");
	const catalogue = core.interiorSwatch({ material: "unknown", colour: "Tan", colour_confidence: "catalogue" }, "", TONES);
	assert.equal(core.captionParts(catalogue, "13T").detail, "Tan · Trim material not on file · representative shade");
	const described = core.interiorSwatch({ material: "leather", colour: "Charcoal", colour_confidence: "letter" }, "Red Leather, Power Seats", TONES);
	assert.equal(core.toHex(described.base), "#7E1F24");
	assert.equal(described.colour, "");
	assert.equal(core.interiorSwatch({ material: "cloth" }, "", TONES).status, "missing");
});

test("only metallic paint has flake; pearls shimmer without it and solids have neither", () => {
	assert.ok(core.FINISHES.metallic.flakeDensity > 0 && core.FINISHES.metallic.flakeStrength > 0);
	for (const finish of ["solid", "pearl"]) {
		assert.equal(core.FINISHES[finish].flakeDensity, 0, finish);
		assert.equal(core.FINISHES[finish].flakeStrength, 0, finish);
	}
	assert.ok(core.FINISHES.pearl.pearl > 0 && core.FINISHES.solid.pearl === 0);
});

test("a paint sampled from listing photos says so", () => {
	const s = core.paintSwatch({ hex: "#27365C", finish: "pearl", name: "Danube Blue Mica", approximate: true, sampled: true, source: "https://x" }, "");
	assert.equal(core.captionParts(s, "BA4").detail, "Pearl · sampled from photos");
});

test("an interior with a photo sample is drawn in it and says how many cars it came from", () => {
	const s = core.interiorSwatch({ material: "leather", confidence: "decided", basis: "b", colour: "Charcoal", colour_confidence: "named", sampled_hex: "#383A3E", sampled_cars: 39 }, "", TONES);
	assert.equal(s.status, "sampled");
	assert.equal(core.toHex(s.base), "#383A3E");
	assert.equal(core.shaderMode(s), core.MODES.leather);
	assert.equal(core.captionParts(s, "18W").detail, "Charcoal leather · sampled from 39 cars' photos");
	const one = core.interiorSwatch({ material: "unknown", sampled_hex: "#525152", sampled_cars: 1 }, "", TONES);
	assert.equal(core.captionParts(one, "41A").detail, "Trim material not on file · sampled from 1 car's photos");
});

test("a paint shown once for all its codes lists each in its caption", () => {
	const s = core.paintSwatch({ hex: "#4F8EBF", finish: "metallic", name: "Fiji Blue Metallic", also_codes: ["TA7"], source: "https://x" }, "");
	assert.equal(core.captionParts(s, "T87").title, "Fiji Blue Metallic · T87 / TA7");
});

test("one paint, both names: a car gets its brand's name, a page with no car gets both", () => {
	const t87 = { hex: "#4F8EBF", finish: "metallic", name: "Fiji Blue Metallic", mitsubishi_name: "Fiji Blue Metallic", dodge_name: "Mystic Blue Metallic", also_codes: ["TA7"], source: "https://x" };
	assert.equal(core.paintSwatch(t87, "").name, "Fiji Blue Metallic / Mystic Blue Metallic");
	assert.equal(core.paintSwatch(t87, "", "Dodge").name, "Mystic Blue Metallic");
	assert.equal(core.paintSwatch(t87, "", "Mitsubishi").name, "Fiji Blue Metallic");
	assert.equal(core.captionParts(core.paintSwatch(t87, ""), "T87").title, "Fiji Blue Metallic / Mystic Blue Metallic · T87 / TA7");
	assert.equal(core.paintName({ mitsubishi_name: "Lamp Black", dodge_name: "Lamp Black" }, ""), "Lamp Black");
	assert.equal(core.paintName({ name: "Seattle Silver Metallic", mitsubishi_name: "Seattle Silver Metallic", dodge_name: "" }, "Dodge"), "Seattle Silver Metallic");
});
