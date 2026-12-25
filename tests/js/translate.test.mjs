// SPDX-License-Identifier: AGPL-3.0-or-later
// Unit tests for the public pages' __() fallback. Run: node --test 'tests/js/*.test.mjs'
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const source = readFileSync(new URL("../../vin_storyteller/public/js/translate.js", import.meta.url), "utf8");

test("__ returns the text, with {0}, {1}… replaced by the values given", () => {
	const sandbox = {};
	vm.createContext(sandbox);
	vm.runInContext(source, sandbox);
	assert.equal(sandbox.__("Tell its story"), "Tell its story");
	assert.equal(sandbox.__("#{0} of {1}", ["1", "20"]), "#1 of 20");
	assert.equal(sandbox.__("{1} before {0}", ["a", "b"]), "b before a");
	assert.equal(sandbox.__("{0} and {2}", ["a"]), "a and {2}");
	assert.equal(sandbox.__("{0} cars", [0]), "0 cars");
});

test("a page's own __ (Frappe's) is kept", () => {
	const frappe = (text) => `fr:${text}`;
	const sandbox = { __: frappe };
	vm.createContext(sandbox);
	vm.runInContext(source, sandbox);
	assert.equal(sandbox.__, frappe);
});
