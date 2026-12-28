// SPDX-License-Identifier: AGPL-3.0-or-later
// Paint and interior swatches: pure logic (no DOM). Colour maths, finish and material choice, the shader's
// parameters and the motion input. Loaded as a plain script before swatch.js, and by the Node unit tests;
// exposes globalThis.VinSwatchCore.

/** @typedef {{r: number, g: number, b: number}} RGB A colour in 0..1 */
/** @typedef {{h: number, s: number, l: number}} HSL */
/** @typedef {{flakeDensity?: number, flakeSize?: number, flakeStrength?: number, pearl?: number, gloss?: number, peel?: number}} SurfaceParams */
/** @typedef {{hex?: string, source?: string, models?: string[], name?: string, finish?: string, flake_hex?: string, approximate?: boolean, sampled?: boolean, also_codes?: string[]}} PaintEntry A paint's entry in swatches.json. What one maker published is in "<maker>_hex", "<maker>_source", "<maker>_name" and "<maker>_name_source", the maker in lower case */
/** @typedef {Record<string, string[]>} Makers Each maker's models, in display order: swatches.json's `makers` */
/** @typedef {{description?: string, material?: string, confidence?: string, basis?: string, colour?: string, colour_confidence?: string, sampled_hex?: string, sampled_cars?: number}} InteriorEntry An interior's entry in swatches.json */
/**
 * @typedef {{
 *   kind: "paint" | "interior", status: string, name: string, label: string, base: RGB, flake?: RGB | null,
 *   params?: SurfaceParams | null, finish?: string, approximate?: boolean, sampled?: boolean, alsoCodes?: string[],
 *   source?: string, nameSource?: string, material?: string, confidence?: string, basis?: string, colour?: string,
 *   colourConfidence?: string, sampledCars?: number,
 * }} Swatch What a swatch draws and says
 */
/** @typedef {{x: number, y: number}} Light */
/**
 * @typedef {{
 *   parseHex: (hex: unknown) => RGB | null, toHex: (c: RGB) => string, srgbToLinear: (v: number) => number,
 *   linearToSrgb: (v: number) => number, mix: (a: RGB, b: RGB, t: number) => RGB, luminance: (c: RGB) => number,
 *   rgbToHsl: (c: RGB) => HSL, hslToRgb: (c: HSL) => RGB, rotateHue: (c: RGB, degrees: number) => RGB,
 *   finishFromName: (name: unknown) => string, FINISHES: Record<"solid" | "metallic" | "pearl", SurfaceParams>,
 *   NOT_ON_FILE: string, NEUTRAL: string, derivedFlake: (base: RGB, finish: string) => RGB,
 *   paintSwatch: (entry: PaintEntry | undefined, description: string | null | undefined, make?: string, makers?: Makers) => Swatch,
 *   interiorMaterial: (entry: InteriorEntry | undefined, description: unknown) => {material: "leather" | "cloth" | "unknown", confidence: string, basis: string},
 *   interiorTone: (description: unknown, tones?: [string, string][]) => {word: string, hex: string} | null,
 *   interiorSwatch: (entry: InteriorEntry | undefined, description: string | null | undefined, tones?: [string, string][]) => Swatch,
 *   paintValue: (entry: PaintEntry | undefined, make: string | undefined, makers?: Makers) => {base: RGB | null, source: string},
 *   paintName: (entry: PaintEntry | undefined, make: string | undefined, makers?: Makers) => string,
 *   MODES: Record<"paint" | "leather" | "cloth" | "plain", number>, shaderMode: (swatch: Swatch) => number,
 *   uniformsFor: (swatch: Swatch, seed?: number) => {mode: number, base: number[], flake: number[], finish: number[], surface: number[], uvMap: number, seed: number},
 *   seedFor: (text: unknown) => number, staticBackground: (swatch: Swatch) => string, REST_LIGHT: Readonly<Light>,
 *   motionMode: (input: {reducedMotion: boolean, finePointer: boolean}) => "still" | "pointer" | "scroll",
 *   lightFromPointer: (x: number, y: number, width: number, height: number) => Light,
 *   lightFromScroll: (centerY: number, viewportHeight: number) => Light,
 *   approach: (current: Light, target: Light, dtSeconds: number, rate?: number) => Light,
 *   settled: (a: Light, b: Light, epsilon?: number) => boolean,
 *   canvasSize: (cssWidth: number, cssHeight: number, dpr: number | undefined, maxSide?: number) => {width: number, height: number},
 *   captionParts: (swatch: Swatch, code?: string | null) => {title: string, detail: string},
 * }} SwatchCoreApi The API on globalThis.VinSwatchCore
 */
(() => {
	"use strict";

	const HEX = /^#?([0-9a-f]{6})$/i;
	/**
	 * @param {number} x
	 * @param {number} [lo]
	 * @param {number} [hi]
	 * @returns {number}
	 */
	const clamp = (x, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, x));

	// "#RRGGBB" -> { r, g, b } in 0..1 (sRGB), or null when it isn't a 6-digit hex colour.
	/**
	 * @param {unknown} hex
	 * @returns {RGB | null}
	 */
	function parseHex(hex) {
		const match = HEX.exec(String(hex ?? "").trim());
		if (!match) return null;
		const n = Number.parseInt(/** @type {string} */ (match[1]), 16);
		return { r: ((n >> 16) & 255) / 255, g: ((n >> 8) & 255) / 255, b: (n & 255) / 255 };
	}
	/**
	 * @param {RGB} c
	 * @returns {string}
	 */
	const toHex = (c) =>
		`#${[c.r, c.g, c.b]
			.map((v) => Math.round(clamp(v) * 255).toString(16).padStart(2, "0"))
			.join("")
			.toUpperCase()}`;

	// sRGB transfer function, per channel.
	/**
	 * @param {number} v
	 * @returns {number}
	 */
	const srgbToLinear = (v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
	/**
	 * @param {number} v
	 * @returns {number}
	 */
	const linearToSrgb = (v) => (v <= 0.0031308 ? v * 12.92 : 1.055 * v ** (1 / 2.4) - 0.055);
	/**
	 * @param {RGB} c
	 * @returns {RGB}
	 */
	const toLinear = (c) => ({ r: srgbToLinear(c.r), g: srgbToLinear(c.g), b: srgbToLinear(c.b) });
	/**
	 * @param {RGB} c
	 * @returns {RGB}
	 */
	const fromLinear = (c) => ({ r: linearToSrgb(c.r), g: linearToSrgb(c.g), b: linearToSrgb(c.b) });
	// Mix in linear light (what paint mixing and lighting do), returning sRGB.
	/**
	 * @param {RGB} a
	 * @param {RGB} b
	 * @param {number} t
	 * @returns {RGB}
	 */
	function mix(a, b, t) {
		const la = toLinear(a);
		const lb = toLinear(b);
		return fromLinear({ r: la.r + (lb.r - la.r) * t, g: la.g + (lb.g - la.g) * t, b: la.b + (lb.b - la.b) * t });
	}
	// Relative luminance (WCAG), 0..1.
	/**
	 * @param {RGB} c
	 * @returns {number}
	 */
	function luminance(c) {
		const l = toLinear(c);
		return 0.2126 * l.r + 0.7152 * l.g + 0.0722 * l.b;
	}
	/**
	 * @param {RGB} c
	 * @returns {HSL}
	 */
	function rgbToHsl({ r, g, b }) {
		const max = Math.max(r, g, b);
		const min = Math.min(r, g, b);
		const l = (max + min) / 2;
		if (max === min) return { h: 0, s: 0, l };
		const d = max - min;
		const s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
		/** @type {number} */
		let h;
		if (max === r) h = (g - b) / d + (g < b ? 6 : 0);
		else if (max === g) h = (b - r) / d + 2;
		else h = (r - g) / d + 4;
		return { h: h * 60, s, l };
	}
	// One channel of an HSL colour: where `t` (its hue offset, in turns) falls on the ramp between `p` and `q`.
	/**
	 * @param {number} p
	 * @param {number} q
	 * @param {number} t
	 * @returns {number}
	 */
	function hueChannel(p, q, t) {
		const u = t < 0 ? t + 1 : t > 1 ? t - 1 : t;
		if (u < 1 / 6) return p + (q - p) * 6 * u;
		if (u < 1 / 2) return q;
		if (u < 2 / 3) return p + (q - p) * (2 / 3 - u) * 6;
		return p;
	}
	/**
	 * @param {HSL} c
	 * @returns {RGB}
	 */
	function hslToRgb({ h, s, l }) {
		const hue = (((h % 360) + 360) % 360) / 360;
		if (s === 0) return { r: l, g: l, b: l };
		const q = l < 0.5 ? l * (1 + s) : l + s - l * s;
		const p = 2 * l - q;
		return { r: hueChannel(p, q, hue + 1 / 3), g: hueChannel(p, q, hue), b: hueChannel(p, q, hue - 1 / 3) };
	}
	/**
	 * @param {RGB} c
	 * @param {number} degrees
	 * @returns {RGB}
	 */
	const rotateHue = (c, degrees) => {
		const hsl = rgbToHsl(c);
		return hslToRgb({ ...hsl, h: hsl.h + degrees });
	};

	// Finish from a paint name: some makers call their pearls "Mica".
	/**
	 * @param {unknown} name
	 * @returns {string}
	 */
	function finishFromName(name) {
		const text = String(name ?? "");
		if (!text || text === "MISSING") return "";
		if (/\b(pearl|mica)\b/i.test(text)) return "pearl";
		if (/\bmetallic\b/i.test(text)) return "metallic";
		return "solid";
	}

	// How each finish is drawn. flake: metallic/pearl flake coverage and sparkle; pearl: how strongly the
	// interference colour shifts with angle; gloss: clearcoat sharpness; peel: orange-peel bump height.
	const FINISHES = Object.freeze({
		solid: Object.freeze({ flakeDensity: 0, flakeSize: 1, flakeStrength: 0, pearl: 0, gloss: 0.9, peel: 0.35 }),
		metallic: Object.freeze({ flakeDensity: 0.75, flakeSize: 1.4, flakeStrength: 0.9, pearl: 0.08, gloss: 0.85, peel: 0.3 }),
		// Only metallics carry aluminium flake (operator 2026-10-27): a mica pearl's look is its interference shimmer,
		// banded along the platelet streaks of its own UV map, with no sparkling flake; solids have neither.
		pearl: Object.freeze({ flakeDensity: 0, flakeSize: 1.8, flakeStrength: 0, pearl: 0.6, gloss: 0.88, peel: 0.3 }),
	});
	// Visitor-facing text goes through __(), so the pages can be translated later: Frappe's, or translate.js's on the
	// storyteller pages. Other ERP pages load this file alone (README), so it keeps its own fallback.
	/** @typedef {(text: string, replace?: readonly FrappeValue[]) => string} Translate */
	/** @type {Translate} */
	const __ =
		/** @type {{__?: Translate}} */ (/** @type {unknown} */ (globalThis)).__ ||
		((text, replace) =>
			text.replace(/\{(\d+)\}/g, (/** @type {string} */ slot, /** @type {string} */ i) =>
				String(replace?.[Number(i)] ?? slot),
			));
	const NOT_ON_FILE = __("Colour not on file");
	const NEUTRAL = "#7A7C80"; // the "not on file" panel: a mid grey that claims no colour

	// The flake / highlight colour when no published one exists: a metallic's flake is its own colour lifted
	// toward white; a pearl's interference colour sits a little round the hue wheel (warm on a white pearl).
	/**
	 * @param {RGB} base
	 * @param {string} finish
	 * @returns {RGB}
	 */
	function derivedFlake(base, finish) {
		if (finish === "pearl") {
			const hsl = rgbToHsl(base);
			const shifted = hsl.s < 0.08 ? hslToRgb({ h: 40, s: 0.35, l: clamp(hsl.l + 0.3, 0.3, 0.85) }) : rotateHue(base, 28);
			return mix(shifted, { r: 1, g: 1, b: 1 }, 0.35);
		}
		return mix(base, { r: 1, g: 1, b: 1 }, 0.45);
	}

	// What a maker says of a paint: its "hex", "source", "name" or "name_source".
	/**
	 * @param {PaintEntry | undefined} entry
	 * @param {string} maker
	 * @param {string} field
	 * @returns {string}
	 */
	const makersOwn = (entry, maker, field) => String(/** @type {Record<string, unknown> | undefined} */ (entry)?.[`${maker.toLowerCase()}_${field}`] || "");

	// The one maker whose models alone wore a paint, "" when there is none.
	/**
	 * @param {PaintEntry | undefined} entry
	 * @param {Makers} makers
	 * @returns {string}
	 */
	function onlyMaker(entry, makers) {
		const wore = entry?.models || [];
		const found = Object.entries(makers).find(([, models]) => wore.length && wore.every((model) => models.includes(model)));
		return found ? found[0] : "";
	}

	// Which published value to draw: where makers publish different values for one code, a car is drawn in its own
	// maker's. With no car (a code page), a code that only one maker's models wore is that maker's.
	/**
	 * @param {PaintEntry | undefined} entry
	 * @param {string | undefined} make
	 * @param {Makers} [makers]
	 * @returns {{base: RGB | null, source: string}}
	 */
	function paintValue(entry, make, makers = {}) {
		const maker = make || onlyMaker(entry, makers);
		const own = maker ? parseHex(makersOwn(entry, maker, "hex")) : null;
		if (own) return { base: own, source: makersOwn(entry, maker, "source") };
		return { base: parseHex(entry?.hex), source: entry?.source || "" };
	}

	// One paint swatch from the shipped table entry for its code, the story's description (which may be newer
	// than the table) and the car's make. `status` is "sourced" with a published hex, "derived" with an
	// approximate value derived from named evidence (it says so); otherwise the swatch is the neutral
	// "colour not on file" panel and never a guess.
	// The paint's name: its own maker's for a car; with no car, every maker's where they differ, since one paint is one
	// swatch.
	/**
	 * @param {PaintEntry | undefined} entry
	 * @param {string | undefined} make
	 * @param {Makers} [makers]
	 * @returns {string}
	 */
	function paintName(entry, make, makers = {}) {
		const names = [...new Set(Object.keys(makers).map((maker) => makersOwn(entry, maker, "name")))].filter(Boolean);
		if (make && make in makers) return makersOwn(entry, make, "name") || names[0] || entry?.name || "";
		return names.join(" / ") || entry?.name || "";
	}

	// Where paintName's answer comes from: a maker's name that has a source says so (up to the comma).
	/**
	 * @param {PaintEntry | undefined} entry
	 * @param {string} make
	 * @returns {string}
	 */
	function paintNameSource(entry, make) {
		const cited = make && makersOwn(entry, make, "name") ? makersOwn(entry, make, "name_source") : "";
		return cited.split(",")[0] || "Not recorded";
	}

	/**
	 * @param {PaintEntry | undefined} entry
	 * @param {string | null | undefined} description
	 * @param {string} [make]
	 * @param {Makers} [makers]
	 * @returns {Swatch}
	 */
	function paintSwatch(entry, description, make = "", makers = {}) {
		const named = description && description !== "MISSING" ? description : "";
		const name = named || paintName(entry, make, makers);
		const finish = finishFromName(named) || entry?.finish || finishFromName(name) || "solid";
		const { base, source } = paintValue(entry, make, makers);
		if (!base) {
			return { kind: "paint", status: "missing", name, finish, label: NOT_ON_FILE, base: /** @type {RGB} */ (parseHex(NEUTRAL)), flake: null, params: null };
		}
		const flake = parseHex(/** @type {PaintEntry} */ (entry).flake_hex) || derivedFlake(base, finish);
		const status = /** @type {PaintEntry} */ (entry).approximate ? "derived" : "sourced";
		return { kind: "paint", status, approximate: Boolean(/** @type {PaintEntry} */ (entry).approximate), sampled: Boolean(/** @type {PaintEntry} */ (entry).sampled), alsoCodes: /** @type {PaintEntry} */ (entry).also_codes || [], name, finish, label: name, base, flake, params: FINISHES[/** @type {keyof typeof FINISHES} */ (finish)] || FINISHES.solid, source, nameSource: paintNameSource(entry, make) };
	}

	// Interior material. An explicit "Leather" / "Cloth" in the description wins; then the shipped table's
	// decision (which says how it was made); otherwise unknown.
	/**
	 * @param {InteriorEntry | undefined} entry
	 * @param {unknown} description
	 * @returns {{material: "leather" | "cloth" | "unknown", confidence: string, basis: string}}
	 */
	function interiorMaterial(entry, description) {
		const text = String(description ?? "");
		if (/\bleather\b/i.test(text)) return { material: "leather", confidence: "decided", basis: "description" };
		if (/\b(cloth|fabric|velour|tricot)\b/i.test(text)) return { material: "cloth", confidence: "decided", basis: "description" };
		if (entry && (entry.material === "leather" || entry.material === "cloth")) {
			return { material: entry.material, confidence: entry.confidence || "inferred", basis: entry.basis || "table" };
		}
		return { material: "unknown", confidence: "", basis: "" };
	}

	// The colour word in an interior description and its representative tone, from swatches.json's interior_tones
	// (swatches.py INTERIOR_TONES: generic shades for the word, not factory trim values; the caption says so).
	/**
	 * @param {unknown} description
	 * @param {[string, string][]} [tones]
	 * @returns {{word: string, hex: string} | null}
	 */
	function interiorTone(description, tones = []) {
		const text = String(description ?? "").toLowerCase();
		for (const [word, hex] of tones || []) {
			if (new RegExp(`\\b${word}\\b`).test(text)) return { word, hex };
		}
		return null;
	}
	const MATERIAL_PARAMS = Object.freeze({
		leather: Object.freeze({ gloss: 0.35, peel: 0.6 }),
		cloth: Object.freeze({ gloss: 0.05, peel: 0.8 }),
		unknown: Object.freeze({ gloss: 0.2, peel: 0.3 }),
	});
	// An interior measured from listing photos of cars with its code (operator 2026-10-27: sampled everywhere), or null.
	/**
	 * @param {InteriorEntry | undefined} entry
	 * @param {string} named
	 * @param {boolean} saysColour whether the name itself gives the colour
	 */
	function sampledLook(entry, named, saysColour) {
		const base = parseHex(entry?.sampled_hex);
		if (!base) return null;
		const colour = entry?.colour || "";
		return {
			status: "sampled",
			colour: saysColour ? "" : colour,
			sampledCars: entry?.sampled_cars || 0,
			label: named || colour || __("Interior"),
			base,
		};
	}

	// An interior drawn in its colour word's shade, or the neutral panel when no colour is on file.
	/**
	 * @param {InteriorEntry | undefined} entry
	 * @param {string} named
	 * @param {{hex: string} | null} ownTone
	 * @param {{hex: string} | null} tableTone
	 */
	function tonedLook(entry, named, ownTone, tableTone) {
		const tone = ownTone || tableTone;
		const colour = entry?.colour || "";
		return {
			status: tone ? "named" : "missing",
			colour: tableTone ? colour : "",
			label: tone ? named || colour : NOT_ON_FILE,
			base: /** @type {RGB} */ (parseHex(tone ? tone.hex : NEUTRAL)),
		};
	}

	// The colour word comes from the description when it names one, else from the shipped table (named, from
	// the catalogue's trim parts, or from the US trim letter); a letter-inferred colour is said to be likely.
	/**
	 * @param {InteriorEntry | undefined} entry
	 * @param {string | null | undefined} description
	 * @param {[string, string][]} [tones]
	 * @returns {Swatch}
	 */
	function interiorSwatch(entry, description, tones = []) {
		const named = description && description !== "MISSING" ? description : entry?.description || "";
		const { material, confidence, basis } = interiorMaterial(entry, named);
		const ownTone = interiorTone(named, tones);
		const tableTone = ownTone ? null : interiorTone(entry?.colour, tones);
		return {
			kind: "interior",
			material,
			confidence,
			basis,
			colourConfidence: ownTone ? "named" : (tableTone && entry?.colour_confidence) || "",
			name: named,
			params: MATERIAL_PARAMS[material],
			...(sampledLook(entry, named, Boolean(ownTone)) ?? tonedLook(entry, named, ownTone, tableTone)),
		};
	}

	// Shader mode per swatch: 0 paint, 1 perforated leather, 2 cloth weave, 3 plain (nothing on file).
	const MODES = Object.freeze({ paint: 0, leather: 1, cloth: 2, plain: 3 });
	/**
	 * @param {Swatch} swatch
	 * @returns {number}
	 */
	function shaderMode(swatch) {
		if (swatch.kind === "paint") return swatch.status === "missing" ? MODES.plain : MODES.paint;
		return MODES[/** @type {keyof typeof MODES} */ (swatch.material)] ?? MODES.plain;
	}
	// Uniform values for one swatch: colours in linear light, finish parameters as numbers.
	/**
	 * @param {Swatch} swatch
	 * @param {number} [seed]
	 */
	function uniformsFor(swatch, seed = 0) {
		const base = toLinear(swatch.base);
		const flake = toLinear(swatch.flake || swatch.base);
		/** @type {SurfaceParams} */
		const p = swatch.params || {};
		return {
			mode: shaderMode(swatch),
			base: [base.r, base.g, base.b],
			flake: [flake.r, flake.g, flake.b],
			finish: [p.flakeDensity ?? 0, p.flakeSize ?? 1, p.flakeStrength ?? 0, p.pearl ?? 0],
			surface: [p.gloss ?? 0.2, p.peel ?? 0.3],
			// Which texture coordinates the paint's flake and interference layers use: 1 for a pearl, whose mica
			// platelets lie in long swirled streaks, else 0 (the panel's own coordinates) (operator 2026-10-27).
			uvMap: swatch.kind === "paint" && swatch.finish === "pearl" ? 1 : 0,
			seed: ((seed % 997) + 997) % 997,
		};
	}
	// A stable seed per code, so each swatch's flake pattern differs but never changes between visits.
	/**
	 * @param {unknown} text
	 * @returns {number}
	 */
	function seedFor(text) {
		let h = 2166136261;
		for (const ch of String(text ?? "")) h = Math.imul(h ^ /** @type {number} */ (ch.codePointAt(0)), 16777619);
		return (h >>> 0) % 997;
	}

	// Without WebGL: a still CSS background in the swatch's colour, lit from the top left.
	/**
	 * @param {Swatch} swatch
	 * @returns {string}
	 */
	function staticBackground(swatch) {
		const hi = toHex(mix(swatch.base, { r: 1, g: 1, b: 1 }, swatch.kind === "paint" ? 0.35 : 0.15));
		const lo = toHex(mix(swatch.base, { r: 0, g: 0, b: 0 }, 0.35));
		return `linear-gradient(135deg, ${hi} 0%, ${toHex(swatch.base)} 45%, ${lo} 100%)`;
	}

	// Motion. The light is a point over the swatch in -1..1 on each axis (x right, y down).
	const REST_LIGHT = Object.freeze({ x: -0.45, y: -0.55 });
	// "still" under prefers-reduced-motion; "pointer" with a hovering fine pointer (desktop); "scroll" otherwise.
	/**
	 * @param {{reducedMotion: boolean, finePointer: boolean}} input
	 * @returns {"still" | "pointer" | "scroll"}
	 */
	function motionMode({ reducedMotion, finePointer }) {
		if (reducedMotion) return "still";
		return finePointer ? "pointer" : "scroll";
	}
	// Desktop: the cursor's place in the viewport moves the light across every swatch together.
	/**
	 * @param {number} x
	 * @param {number} y
	 * @param {number} width
	 * @param {number} height
	 * @returns {Light}
	 */
	function lightFromPointer(x, y, width, height) {
		if (!(width > 0 && height > 0)) return { ...REST_LIGHT };
		return { x: clamp((x / width) * 2 - 1, -1, 1), y: clamp((y / height) * 2 - 1, -1, 1) };
	}
	// Mobile: a swatch's place in the viewport as it scrolls by sweeps the light from top to bottom, with a
	// gentle sideways drift so the flake keeps catching it.
	/**
	 * @param {number} centerY
	 * @param {number} viewportHeight
	 * @returns {Light}
	 */
	function lightFromScroll(centerY, viewportHeight) {
		if (!(viewportHeight > 0)) return { ...REST_LIGHT };
		const t = clamp(centerY / viewportHeight, 0, 1);
		return { x: Math.sin(t * Math.PI * 2) * 0.6, y: t * 2 - 1 };
	}
	// Ease the light toward its target: frame-rate independent exponential smoothing.
	/**
	 * @param {Light} current
	 * @param {Light} target
	 * @param {number} dtSeconds
	 * @param {number} [rate]
	 * @returns {Light}
	 */
	function approach(current, target, dtSeconds, rate = 8) {
		const k = 1 - Math.exp(-rate * Math.max(0, dtSeconds));
		return { x: current.x + (target.x - current.x) * k, y: current.y + (target.y - current.y) * k };
	}
	/**
	 * @param {Light} a
	 * @param {Light} b
	 * @param {number} [epsilon]
	 * @returns {boolean}
	 */
	const settled = (a, b, epsilon = 0.002) => Math.abs(a.x - b.x) < epsilon && Math.abs(a.y - b.y) < epsilon;
	// Backing-store size for a swatch canvas: device pixels, capped so a big swatch stays cheap.
	/**
	 * @param {number} cssWidth
	 * @param {number} cssHeight
	 * @param {number | undefined} dpr
	 * @param {number} [maxSide]
	 * @returns {{width: number, height: number}}
	 */
	function canvasSize(cssWidth, cssHeight, dpr, maxSide = 640) {
		const scale = Math.min(Math.max(dpr || 1, 1), 2);
		let w = Math.max(1, Math.round(cssWidth * scale));
		let h = Math.max(1, Math.round(cssHeight * scale));
		const over = Math.max(w, h) / maxSide;
		if (over > 1) {
			w = Math.max(1, Math.round(w / over));
			h = Math.max(1, Math.round(h / over));
		}
		return { width: w, height: h };
	}

	// Caption lines for a swatch: what it is, and what's behind it.
	/** @type {Record<string, string>} */
	const FINISH_NAMES = { solid: __("Solid"), metallic: __("Metallic"), pearl: __("Pearl") };
	/** @type {Record<string, string>} */
	const MATERIAL_NAMES = { leather: __("Leather"), cloth: __("Cloth"), unknown: __("Trim material not on file") };
	const LIKELY = __("(likely)");
	/** @typedef {{title: string, detail: string}} Caption */

	/**
	 * @param {Swatch} swatch
	 * @param {boolean} onRecord whether the car's record has a paint code
	 * @returns {Caption}
	 */
	function paintCaption(swatch, onRecord) {
		const title = swatch.name || __("Paint");
		if (swatch.status === "missing") return { title, detail: onRecord ? NOT_ON_FILE : __("No colour on record") };
		const finish = FINISH_NAMES[/** @type {string} */ (swatch.finish)] || "";
		const how = swatch.sampled ? __("sampled from photos") : __("approximate colour");
		return { title, detail: swatch.approximate ? [finish, how].filter(Boolean).join(" · ") : finish };
	}

	// "Black leather", or "Black · Trim material not on file".
	/**
	 * @param {Swatch} swatch
	 * @param {string} colour
	 * @param {string} material
	 * @returns {string}
	 */
	const trimText = (swatch, colour, material) =>
		swatch.material === "unknown" ? `${colour} · ${material}` : `${colour} ${material.toLowerCase()}`;

	// Where an interior's colour comes from: photos of so many cars, or a representative shade.
	/**
	 * @param {Swatch} swatch
	 * @param {string} material
	 * @returns {string}
	 */
	function interiorDetail(swatch, material) {
		if (swatch.status === "sampled") {
			const what = swatch.colour ? trimText(swatch, swatch.colour, material) : material;
			return swatch.sampledCars === 1
				? __("{0} · sampled from 1 car's photos", [what])
				: __("{0} · sampled from {1} cars' photos", [what, swatch.sampledCars]);
		}
		const colour = swatch.colour && swatch.colour + (swatch.colourConfidence === "letter" ? ` ${LIKELY}` : "");
		return __("{0} · representative shade", [colour ? trimText(swatch, colour, material) : material]);
	}

	/**
	 * @param {Swatch} swatch
	 * @param {boolean} onRecord whether the car's record has an interior code
	 * @returns {Caption}
	 */
	function interiorCaption(swatch, onRecord) {
		// An inferred material (from the code's suffix letter) is said to be likely, not stated as fact.
		const material = MATERIAL_NAMES[/** @type {string} */ (swatch.material)] + (swatch.confidence === "inferred" ? ` ${LIKELY}` : "");
		// The name is the title, unless it says nothing the detail doesn't.
		/** @param {string | undefined} repeated */
		const title = (repeated) => (swatch.name && swatch.name !== repeated ? swatch.name : __("Interior"));
		if (swatch.status !== "named" && swatch.status !== "sampled") {
			return { title: title("MISSING"), detail: onRecord ? `${material} · ${NOT_ON_FILE}` : __("No interior on record") };
		}
		const detail = interiorDetail(swatch, material);
		if (swatch.status === "named" && !swatch.colour) return { title: swatch.name, detail };
		return { title: title(swatch.colour), detail };
	}

	/**
	 * @param {Swatch} swatch
	 * @param {string | null | undefined} [code]
	 * @returns {Caption}
	 */
	function captionParts(swatch, code) {
		const { title, detail } = swatch.kind === "paint" ? paintCaption(swatch, Boolean(code)) : interiorCaption(swatch, Boolean(code));
		// A paint shown once for all its codes is labelled with each (T87 / TA7).
		const codes = [code, ...(swatch.alsoCodes || [])].filter(Boolean).join(" / ");
		return { title: codes ? `${title} · ${codes}` : title, detail };
	}

	/** @type {typeof globalThis & {VinSwatchCore: SwatchCoreApi}} */ (globalThis).VinSwatchCore = Object.freeze({
		parseHex,
		toHex,
		srgbToLinear,
		linearToSrgb,
		mix,
		luminance,
		rgbToHsl,
		hslToRgb,
		rotateHue,
		finishFromName,
		FINISHES,
		NOT_ON_FILE,
		NEUTRAL,
		derivedFlake,
		paintSwatch,
		interiorMaterial,
		interiorTone,
		interiorSwatch,
		paintValue,
		paintName,
		MODES,
		shaderMode,
		uniformsFor,
		seedFor,
		staticBackground,
		REST_LIGHT,
		motionMode,
		lightFromPointer,
		lightFromScroll,
		approach,
		settled,
		canvasSize,
		captionParts,
	});
})();
