// SPDX-License-Identifier: AGPL-3.0-or-later
// The 3000GT, Stealth and GTO as the storyteller's pages need them: model names, number formats, record names and
// addresses. Loaded after translate.js and before the page's other scripts, which read globalThis.VinPlatform and
// name no car themselves. platform_3s.py is the server's half.
(() => {
	"use strict";

	/** @type {typeof globalThis & {VinPlatform: PlatformProfile}} */ (globalThis).VinPlatform = Object.freeze({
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
		lostVinAddress: "lostvin@3shub.ca", // operator, 2026-11-12
		sheetReference: "3shub-build-sheet-v1", // starts what a build sheet's reference is computed from: never change it
	});
})();
