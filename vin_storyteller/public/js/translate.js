// SPDX-License-Identifier: AGPL-3.0-or-later
// Frappe's __() for the storyteller's public pages, which don't load Frappe's web bundle (the site's standalone pages
// leave it out). Every visitor-facing string goes through __() so the app can be translated later (SOP Language and
// Globalization); no translation is built. Without Frappe's own, __ returns the text with {0}, {1}… replaced by the
// values given. Loaded before the page's other scripts.
(() => {
	"use strict";

	const globals = /** @type {typeof globalThis & {__?: typeof __}} */ (globalThis);
	if (typeof globals.__ === "function") return;

	/** @type {typeof __} */
	globals.__ = (text, replace) => {
		if (!replace) return text;
		return text.replace(/\{(\d+)\}/g, (/** @type {string} */ placeholder, /** @type {string} */ index) => {
			const value = replace[Number(index)];
			return value === undefined || value === null ? placeholder : String(value);
		});
	};
})();
