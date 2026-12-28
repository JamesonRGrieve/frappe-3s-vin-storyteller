// SPDX-License-Identifier: AGPL-3.0-or-later
// The made-up Norvane Tarn and Castrelle Quill as the storyteller's pages need them, and a pattern for a real platform's
// script. Loaded after translate.js and before the page's other scripts. example/platform.py is the server's half.

/** @typedef {import("../js/storyteller-core.js").PlatformProfile} PlatformProfile */
(() => {
	"use strict";

	// This script's own ?v=, so a CDN never pairs a new page with an old colour chart.
	const version = /** @type {HTMLScriptElement | null | undefined} */ (globalThis.document?.currentScript)?.src.split("?v=")[1];
	/** @type {typeof globalThis & {VinPlatform: PlatformProfile}} */ (globalThis).VinPlatform = Object.freeze({
		swatches: `/assets/vin_storyteller/example/swatches.json${version ? `?v=${version}` : ""}`,
		models: Object.freeze(["Tarn", "Quill"]),
		plurals: Object.freeze({ Tarn: __("Tarns"), Quill: __("Quills") }),
		recordNames: Object.freeze({ "Example record": __("a made-up factory record") }),
		optionSources: Object.freeze({}),
		numbers: Object.freeze([]),
		missingNumber: /^$/, // no number but a VIN
		catalogueSources: Object.freeze({}),
		text: Object.freeze({
			invalidNumber: __("Check the number: a VIN has 17 characters and never the letters I, O or Q."),
			/** @param {string} recordedIn */
			uncounted: (recordedIn) => __("This car is on record from {0}, so it isn't counted in the production totals.", [recordedIn]),
			/** @param {string} recordedIn */
			unknownBuild: (recordedIn) => __("This car is on record from {0}, so its build date, colours and equipment aren't known.", [recordedIn]),
			/** @param {number} count */
			catalogueCars: (count) => (count === 1 ? __("car with this code, counted apart from the factory record") : __("cars with this code, counted apart from the factory record")),
			/** @param {string} name */
			catalogueSource: (name) => __("Source: {0}.", [name]),
			/** @param {string} year */
			everyModel: (year) => __("built for the {0} model year (every Tarn and Quill, every market)", [year]),
			optionShares: __("Each cell is the share of a region's cars whose option code includes the item."),
			noPaintCode: __("The record holds no paint code for these cars."),
			noInteriorCode: __("The record holds no interior code for these cars."),
		}),
		seriesNames: Object.freeze({ home: __("North American cars"), export: __("Export cars") }),
		seriesMarkets: Object.freeze({ home: __("for North America"), export: __("for the export markets") }),
		missingMarkets: Object.freeze({ home: __("North America") }),
		marketOrder: Object.freeze(["North America", "Export"]),
		storytellerAddress: "storyteller@example.com",
		lostVinAddress: "lost-vins@example.com",
		sheetPrefix: "EXA",
		placeholders: Object.freeze({ paint: "UNK", interior: "UNK", option: "UNK" }), // as in example/platform.py
		modelCode: /^[NC][TQ][0-9]{2}$/,
		sheetReference: "example-build-sheet-v1",
	});
})();
