// SPDX-License-Identifier: AGPL-3.0-or-later
// Unit tests for what the swatches' page script hands on of a platform's colour table. Run: node --test 'tests/js/*.test.mjs'
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const read = (path) => readFileSync(new URL(`../../vin_storyteller/public/${path}`, import.meta.url), "utf8");
// Its first two parts say only what the file is.
const { about: _about, version: _version, ...TABLE } = JSON.parse(read("example/swatches.json"));
const plain = (value) => JSON.parse(JSON.stringify(value));

/** The page script on a page without swatches, whose platform's table is answered with this. */
function page(answer) {
	const asked = [];
	const sandbox = {
		VinPlatform: { swatches: "/example/swatches.json" },
		document: { readyState: "complete", querySelectorAll: () => [] },
		fetch: async (address) => {
			asked.push(address);
			return answer();
		},
	};
	vm.createContext(sandbox);
	for (const script of ["translate.js", "swatch-core.js", "swatch.js"]) vm.runInContext(read(`js/${script}`), sandbox);
	return { asked, core: sandbox.VinSwatchCore, swatches: sandbox.VinSwatch };
}

test("the whole colour table arrives, asked for once", async () => {
	const { asked, swatches } = page(() => ({ ok: true, json: async () => TABLE }));
	assert.deepEqual(plain(await swatches.load()), TABLE);
	await swatches.load();
	assert.deepEqual(asked, ["/example/swatches.json"]);
});

test("a car's paint has its own maker's name and value", async () => {
	const { core, swatches } = page(() => ({ ok: true, json: async () => TABLE }));
	const { paint, makers } = await swatches.load();
	assert.equal(core.paintSwatch(paint.W30, "", "Castrelle", makers).name, "Linen White Pearl");
	assert.equal(core.paintSwatch(paint.W30, "", "Norvane", makers).name, "Birch White Pearl");
	assert.equal(core.toHex(core.paintValue(paint.W30, "Castrelle", makers).base), "#E6DECB");
});

test("without a table every part is empty", async () => {
	const empty = { paint: {}, interior: {}, interior_tones: [] };
	const refused = page(() => ({ ok: false }));
	assert.deepEqual(plain(await refused.swatches.load()), { makers: {}, ...empty });
	const silent = page(() => Promise.reject(new Error("no connection")));
	assert.deepEqual(plain(await silent.swatches.load()), empty);
});
