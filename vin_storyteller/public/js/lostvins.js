// SPDX-License-Identifier: AGPL-3.0-or-later
// VIN Storyteller lost-VIN page (/storyteller/lost): the DOM part. Lists every known missing VIN range (the car
// search's missing=1 answer) grouped by market and model year, each range a mailto asking for a photo of the VIN tag,
// and checks a visitor's VIN or chassis number against the record. Pure helpers are in stats-core.js; page text is
// set with text nodes only.
(() => {
	"use strict";

	const core = globalThis.VinStatsCore;
	const MESSAGES = {
		busy: "Listing the missing ranges…",
		failed: "The production record is unavailable right now. Please try again later.",
		limited: "You've opened a lot of storyteller pages this hour. Please try again later.",
		none: "No missing ranges are listed right now.",
		checking: "Checking the record…",
		invalid: "Type a VIN or chassis number: 6 to 17 letters and digits.",
	};
	const HTTP_TOO_MANY_REQUESTS = 429;
	const SEARCH_TEXT = /^[A-Z0-9]{6,17}$/;

	function element(tag, className, text) {
		const node = document.createElement(tag);
		if (className) node.className = className;
		if (text !== undefined) node.textContent = text;
		return node;
	}

	function link(text, href, className) {
		const node = element("a", className, text);
		node.href = href;
		return node;
	}

	function setStatus(status, text, tone = "notice") {
		status.textContent = text;
		status.dataset.tone = tone;
		status.hidden = !text;
	}

	async function fetchJson(url) {
		const response = await fetch(url, { headers: { Accept: "application/json" }, credentials: "same-origin" });
		if (!response.ok) {
			const error = new Error(String(response.status));
			error.status = response.status;
			throw error;
		}
		return (await response.json()).message;
	}

	function failure(error) {
		return error.status === HTTP_TOO_MANY_REQUESTS ? MESSAGES.limited : MESSAGES.failed;
	}

	function tile(list, value, label) {
		const item = element("li");
		item.append(element("span", "vst-n", value), element("span", "vst-l", label));
		list.append(item);
	}

	function groupTable(group) {
		const figure = element("section", "vst-lost-group");
		const heading = `${group.marketName}${group.year ? `, ${group.year} model year` : ", model year not known"}`;
		figure.append(
			element("h4", "vst-lost-group-h", heading),
			element(
				"p",
				"vst-note",
				`${core.formatNumber(group.serials)} ${group.serials === 1 ? "serial" : "serials"} in ${group.ranges.length} ${group.ranges.length === 1 ? "range" : "ranges"}`,
			),
		);
		const wrap = element("div", "vst-stats-table-wrap");
		const table = element("table", "vst-spec vst-stats-table vst-stats-results vst-lost-table");
		const head = element("tr");
		for (const title of ["VIN or range", "Serials", "Note", ""]) {
			const th = element("th", "", title);
			th.scope = "col";
			head.append(th);
		}
		table.append(element("thead"), element("tbody"));
		table.tHead.append(head);
		for (const entry of group.ranges) {
			const tr = element("tr", "vst-missing");
			const vin = element("th");
			vin.scope = "row";
			vin.textContent = entry.vin;
			const send = element("td");
			send.append(link("Send your VIN tag", core.tagMailto(entry)));
			tr.append(vin, element("td", "vst-num", core.formatNumber(entry.count)), element("td", "", entry.note), send);
			table.tBodies[0].append(tr);
		}
		wrap.append(table);
		figure.append(wrap);
		return figure;
	}

	async function listMissing(root) {
		const status = root.querySelector('[aria-labelledby="vst-lost-list-h"] .vst-status');
		const totals = root.querySelector(".vst-lost-totals");
		const groups = root.querySelector(".vst-lost-groups");
		setStatus(status, MESSAGES.busy, "busy");
		let body;
		try {
			body = await fetchJson(`${root.dataset.searchEndpoint}?missing=1`);
		} catch (error) {
			setStatus(status, failure(error), "error");
			return;
		}
		if (body?.status !== "found") {
			setStatus(status, body?.message || MESSAGES.failed, "error");
			return;
		}
		const missing = core.missingGroups(body.missing || []);
		if (!missing.ranges) {
			setStatus(status, MESSAGES.none);
			return;
		}
		const listed = body.missing_total > missing.ranges ? ` (the first ${core.formatNumber(missing.ranges)} listed)` : "";
		setStatus(status, listed ? `${core.formatNumber(body.missing_total)} missing ranges${listed}.` : "");
		totals.replaceChildren();
		tile(totals, core.formatNumber(missing.serials), "cars missing from the factory records");
		tile(totals, core.formatNumber(body.missing_total), "missing ranges");
		tile(totals, core.formatNumber(missing.groups.length), "market and model year groups");
		totals.hidden = false;
		groups.replaceChildren(...missing.groups.map(groupTable));
	}

	function checkVin(root) {
		const form = root.querySelector(".vst-lost-check");
		const answer = root.querySelector(".vst-lost-answer");
		form.addEventListener("submit", async (event) => {
			event.preventDefault();
			const text = form.elements.q.value.replace(/[\s-]/g, "").toUpperCase();
			if (!SEARCH_TEXT.test(text)) {
				answer.textContent = MESSAGES.invalid;
				return;
			}
			answer.textContent = MESSAGES.checking;
			let body;
			try {
				body = await fetchJson(`${root.dataset.searchEndpoint}?q=${encodeURIComponent(text)}`);
			} catch (error) {
				answer.textContent = failure(error);
				return;
			}
			if (body?.status !== "found") {
				answer.textContent = body?.message || MESSAGES.failed;
				return;
			}
			answer.replaceChildren();
			const exact = (body.cars || []).find((car) => car.vin === text);
			if (exact) {
				answer.append(
					`${text} is on record. `,
					link("Read its story", `/storyteller?vin=${encodeURIComponent(text)}`),
					". If anything in it looks wrong, a photo of the VIN tag helps us correct it.",
				);
				return;
			}
			const range = (body.missing || [])[0];
			const fullVin = text.length === 17;
			if (!fullVin && !range && body.total) {
				answer.append(
					`${core.formatNumber(body.total)} ${body.total === 1 ? "car" : "cars"} on record match ${text}. `,
					link("See them", `/storyteller/stats?find_q=${encodeURIComponent(text)}#find`),
					", or type the full VIN.",
				);
				return;
			}
			// A full VIN asks about that car; a serial alone asks about its range (the owner types the VIN in).
			const ask = range && !fullVin ? range : { vin: text, count: 1 };
			answer.append(
				range
					? `${text} falls in a missing range: the factory records hold nothing about it. `
					: `${text} isn't in the records we hold. `,
				link("Send us its VIN tag", core.tagMailto(ask)),
				range ? " and it goes back on the record." : " and we'll look into it.",
			);
		});
	}

	function boot() {
		document.querySelectorAll(".vst-lost[data-search-endpoint]").forEach((root) => {
			checkVin(root);
			listMissing(root);
		});
	}

	if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
	else boot();
})();
