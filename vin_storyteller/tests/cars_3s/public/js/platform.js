// SPDX-License-Identifier: AGPL-3.0-or-later
// The 3000GT, Stealth and GTO as the storyteller's pages need them: model names, number formats, record names and
// addresses. Loaded after translate.js and before the page's other scripts, which read globalThis.VinPlatform and
// name no car themselves. platform.py is the server's half.

// The profile's shape, as the storyteller's storyteller-core.js declares it: this app is type-checked without it.
/** @typedef {{label: string, ready: string, typing: string, pattern: RegExp, soFar: RegExp | null, ignoreDashes: boolean}} PlatformNumber A number a platform's cars carry besides a VIN */
/**
 * @typedef {{
 *   models: readonly string[], plurals: Readonly<Record<string, string>>, recordNames: Readonly<Record<string, string>>,
 *   optionSources: Readonly<Record<string, string>>, numbers: readonly PlatformNumber[], missingNumber: RegExp,
 *   catalogueSources: Readonly<Record<string, string>>, seriesNames: Readonly<Record<string, string>>,
 *   seriesMarkets: Readonly<Record<string, string>>,
 *   missingMarkets: Readonly<Record<string, string>>, marketOrder: readonly string[],
 *   text: {invalidNumber: string, uncounted: (recordedIn: string) => string, unknownBuild: (recordedIn: string) => string,
 *     catalogueCars: (count: number) => string, catalogueSource: (name: string) => string,
 *     everyModel: (year: string) => string, optionShares: string, noPaintCode: string, noInteriorCode: string},
 *   sheetPrefix?: string, placeholders?: Readonly<Record<string, string>>, modelCode?: RegExp,
 *   swatches: string, storytellerAddress: string, lostVinAddress: string, sheetReference: string,
 * }} PlatformProfile What a platform's own script (its app's platform.js) says of its cars, on globalThis.VinPlatform
 */
(() => {
	"use strict";

	// This script's own ?v=, so a CDN never pairs a new page with an old colour chart.
	const version = /** @type {HTMLScriptElement | null | undefined} */ (globalThis.document?.currentScript)?.src.split("?v=")[1];
	/** @type {typeof globalThis & {VinPlatform: PlatformProfile}} */ (globalThis).VinPlatform = Object.freeze({
		swatches: `/assets/vin_storyteller_3s/data/swatches.json${version ? `?v=${version}` : ""}`, // the colour chart
		// In display order: a model keeps its colour slot whatever the filter.
		models: Object.freeze(["3000GT", "Stealth", "GTO"]),
		// Model.Model as a count: "1 GTO", "2 Stealths".
		plurals: Object.freeze({ "3000GT": __("3000GTs"), Stealth: __("Stealths"), GTO: __("GTOs") }),
		recordNames: Object.freeze({
			"CAPS 1999": __("Mitsubishi's factory production record (the 1999 CAPS export)"),
			"CAPS 2004": __("Mitsubishi's factory production record (the 2004 CAPS build, which holds cars the 1999 export lost)"),
			"ASA Japan 2008": __("Mitsubishi's factory record of every Japanese-market GTO (the 2008 ASA Japan parts catalogue)"),
			"PartsSouq EU": __("Mitsubishi's European parts catalogue, read per VIN on PartsSouq in November 2026"),
		}),
		// Where a car's own option list was read (VehicleOption.Source), when it stands in for the catalogue's contents.
		optionSources: Object.freeze({
			"PartsSouq 2026-11": __("this car's own page in Mitsubishi's online parts catalogue (PartsSouq, November 2026)"),
		}),
		// The numbers its cars carry besides a 17-character VIN.
		numbers: Object.freeze([
			// A Japanese-market GTO's chassis number: Z15A- or Z16A- and seven digits, the dash optional.
			{
				label: __("Chassis number"),
				ready: __("JDM chassis"),
				typing: __("chassis?"),
				pattern: /^Z1[56]A-?[0-9]{7}$/,
				soFar: /^Z(1([56](A(-?[0-9]{0,7})?)?)?)?$/,
				ignoreDashes: false,
			},
			// An early export 3000GT's frame number (1992-94, e.g. DMNZ16APY00001): 14 characters, dashes ignored.
			{
				label: __("Frame number"),
				ready: __("frame no."),
				typing: "",
				pattern: /^(?=[A-Z0-9]{14}$)[A-Z]{2,3}Z16A[A-Z0-9]+$/,
				soFar: null,
				ignoreDashes: true,
			},
		]),
		// A whole number the known missing ranges hold, besides a VIN: a GTO's, typed without its dash.
		missingNumber: /^Z1[56]A0[0-9]{6}$/,
		// Each car's own option list, as an option code's page names its source (VehicleOption.Source).
		catalogueSources: Object.freeze({
			"PartsSouq 2026-11": __("each car's own page in Mitsubishi's online parts catalogue (PartsSouq, November 2026)"),
		}),
		// Sentences a page fills in: whole here, because Frappe's message extractor reads one literal per __().
		text: Object.freeze({
			invalidNumber: __("Check the number: a VIN has 17 characters and never the letters I, O or Q; a Japanese-market GTO's chassis number starts with Z15A- or Z16A-; an export car's frame number has 14 characters."),
			/** @param {string} recordedIn */
			uncounted: (recordedIn) => __("Not in Mitsubishi's factory export: this car is on record from {0}, so it isn't counted in the production totals.", [recordedIn]),
			/** @param {string} recordedIn */
			unknownBuild: (recordedIn) => __("Not in Mitsubishi's factory export: this car is on record from {0}, so its build date, colours and equipment aren't known yet.", [recordedIn]),
			/** @param {number} count */
			catalogueCars: (count) =>
				count === 1
					? __("car with this code on record from Mitsubishi's online parts catalogue, counted apart from the factory records")
					: __("cars with this code on record from Mitsubishi's online parts catalogue, counted apart from the factory records"),
			/** @param {string} name */
			catalogueSource: (name) => __("Source: {0}. These cars are not in Mitsubishi's factory production records.", [name]),
			/** @param {string} year */
			everyModel: (year) => __("built for the {0} model year (every 3000GT, Stealth and GTO, every market)", [year]),
			optionShares: __("Each cell is the share of a region's cars whose option code includes the item, out of the region's cars whose option contents are in Mitsubishi's catalogues (Japanese GTOs and export 3000GTs; the catalogues hold no option contents for North American cars)."),
			noPaintCode: __("The record holds no paint code for these cars (CAPS writes EXT)."),
			noInteriorCode: __("The record holds no interior code for these cars (CAPS writes INT)."),
		}),
		// A numbering series (the scope a story's counts run in), as a search names it.
		seriesNames: Object.freeze({
			us: __("North American cars"),
			jdm: __("Japanese-market GTOs"),
			export: __("Export cars"),
			au: __("Australian-delivered cars"),
		}),
		// The same scopes behind a count: "built in the same production period for Japan".
		seriesMarkets: Object.freeze({
			us: __("for North America"),
			jdm: __("for Japan"),
			export: __("for the export markets"),
			au: __("for Australia"),
		}),
		// The markets of the known missing ranges, and the order the market filter lists markets in.
		missingMarkets: Object.freeze({ us: __("North America"), au: __("Australia"), jp: __("Japan") }),
		marketOrder: Object.freeze(["North America", "Japan", "Export", "Australia"]),
		storytellerAddress: "storyteller@3shub.com",
		lostVinAddress: "lostvin@3shub.ca", // operator, 2026-11-12
		sheetPrefix: "3SH", // begins a build sheet's reference: 3SH-1A2B-3C4D
		placeholders: Object.freeze({ paint: "EXT", interior: "INT", option: "EQU" }), // as in platform.py
		modelCode: /^[A-Z][0-9]{2}[A-Z]$/,
		sheetReference: "3shub-build-sheet-v1", // starts what a build sheet's reference is computed from: never change it
	});
})();
