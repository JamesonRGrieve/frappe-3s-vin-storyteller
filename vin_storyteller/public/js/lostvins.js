// SPDX-License-Identifier: AGPL-3.0-or-later
// VIN Storyteller lost-VIN page (/storyteller/lost): the DOM part. Lists every known missing VIN range (the car
// search's missing=1 answer) grouped by market and model year, each range linking to the VIN tag form below with its
// VIN filled in, and checks a visitor's VIN or chassis number against the record. Pure helpers are in stats-core.js; page text is
// set with text nodes only.

/** @typedef {import("./stats-core.js").StatsCoreApi} StatsCoreApi */
/** @typedef {import("./storyteller-core.js").PlatformProfile} PlatformProfile */
/** @typedef {typeof globalThis & {VinStatsCore: StatsCoreApi}} LostGlobals */
(() => {
	"use strict";

	const core = /** @type {LostGlobals} */ (globalThis).VinStatsCore;
	// Every visitor-facing string goes through __() (translate.js), so the page can be translated later.
	const MESSAGES = {
		busy: __("Listing the missing ranges…"),
		failed: __("The production record is unavailable right now. Please try again later."),
		limited: __("You've opened a lot of storyteller pages this hour. Please try again later."),
		none: __("No missing ranges are listed right now."),
		checking: __("Checking the record…"),
		invalid: __("Type a VIN or chassis number: 6 to 17 letters and digits."),
	};
	const HTTP_TOO_MANY_REQUESTS = 429;
	const SEARCH_TEXT = /^[A-Z0-9]{6,17}$/;

	/**
	 * @template {keyof HTMLElementTagNameMap} K
	 * @param {K} tag
	 * @param {string} [className]
	 * @param {string} [text]
	 * @returns {HTMLElementTagNameMap[K]}
	 */
	function element(tag, className, text) {
		const node = document.createElement(tag);
		if (className) node.className = className;
		if (text !== undefined) node.textContent = text;
		return node;
	}

	// A translated sentence with nodes in it: "{0} is on record. {1}." with {1} a link. The whole sentence is one
	// string to translate, so a translation can move the link.
	/**
	 * @param {HTMLElement} parent
	 * @param {string} text the sentence, already through __(), with {0}, {1}… where the parts go
	 * @param {(string | Node)[]} parts
	 * @returns {void}
	 */
	function appendSentence(parent, text, parts) {
		for (const piece of text.split(/(\{\d+\})/)) {
			const slot = /^\{(\d+)\}$/.exec(piece);
			const part = slot ? parts[Number(slot[1])] : piece;
			if (part !== undefined && part !== "") parent.append(part);
		}
	}

	/**
	 * @param {string} text
	 * @param {string} href
	 * @param {string} [className]
	 * @returns {HTMLAnchorElement}
	 */
	function link(text, href, className) {
		const node = element("a", className, text);
		node.href = href;
		return node;
	}

	// A link to the VIN tag form (core.tagFormUrl). On this page a click fills the form in place (openReport) rather
	// than reloading the page; opened in a new tab, the address carries the VIN.
	/**
	 * @param {string} text
	 * @param {{vin: string, count: number}} entry
	 * @param {string} [className]
	 * @returns {HTMLAnchorElement}
	 */
	function tagLink(text, entry, className) {
		return link(text, core.tagFormUrl(entry), className ? `${className} vst-tag-link` : "vst-tag-link");
	}

	// Bring the VIN tag form into view, the VIN filled in when there is one, and focus the next field to fill.
	/**
	 * @param {HTMLElement} root
	 * @param {string} vin
	 * @returns {void}
	 */
	function openReport(root, vin) {
		const form = root.querySelector(".vst-lost-report");
		const heading = document.getElementById(core.REPORT_ANCHOR);
		if (!(form instanceof HTMLFormElement) || !heading) return;
		const field = form.elements.namedItem("vin");
		if (!(field instanceof HTMLInputElement)) return;
		if (vin) field.value = vin;
		heading.scrollIntoView({ block: "start" });
		const next = vin ? form.elements.namedItem("email") : field;
		if (next instanceof HTMLElement) next.focus({ preventScroll: true });
	}

	/** @param {HTMLElement} root */
	function tagLinks(root) {
		root.addEventListener("click", (event) => {
			const target = event.target instanceof Element ? event.target.closest("a.vst-tag-link") : null;
			if (!(target instanceof HTMLAnchorElement)) return;
			if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
			event.preventDefault();
			openReport(root, core.reportVin(new URL(target.href).search));
		});
		const vin = core.reportVin(globalThis.location.search);
		if (vin) openReport(root, vin);
	}

	/**
	 * @param {HTMLElement} status
	 * @param {string} text
	 * @param {string} [tone]
	 */
	function setStatus(status, text, tone = "notice") {
		status.textContent = text;
		status.dataset.tone = tone;
		status.hidden = !text;
	}

	/**
	 * @param {string} url
	 * @returns {Promise<SearchReply | undefined>}
	 */
	async function fetchJson(url) {
		const response = await fetch(url, { headers: { Accept: "application/json" }, credentials: "same-origin" });
		if (!response.ok) {
			/** @type {Error & {status?: number}} */
		const error = new Error(String(response.status));
			error.status = response.status;
			throw error;
		}
		return /** @type {{message?: SearchReply}} */ (await response.json()).message;
	}

	/**
	 * @param {unknown} error
	 * @returns {string}
	 */
	function failure(error) {
		return /** @type {{status?: number}} */ (error).status === HTTP_TOO_MANY_REQUESTS ? MESSAGES.limited : MESSAGES.failed;
	}

	/**
	 * @param {HTMLElement} list
	 * @param {string} value
	 * @param {string} label
	 */
	function tile(list, value, label) {
		const item = element("li");
		item.append(element("span", "vst-n", value), element("span", "vst-l", label));
		list.append(item);
	}

	/** @typedef {{market: string, model_year: string, vin: string, first: string, last: string, count: number, note: string}} MissingEntry */
	/** @typedef {{market: string, model_year: string, ranges: number, serials: number, notes: string[]}} MissingGroup */
	/** @typedef {{status?: string, message?: string, missing?: MissingEntry[], missing_groups?: MissingGroup[], missing_serials?: number, missing_total?: number, cars?: {vin: string}[], total?: number}} SearchReply The search API's answer */

	// A count in words: `one` ("1 car") or `many` ("{0} cars") with the number in; both already through __().
	/**
	 * @param {number} n
	 * @param {string} one
	 * @param {string} many
	 * @returns {string}
	 */
	function plural(n, one, many) {
		return n === 1 ? one : many.replace("{0}", core.formatNumber(n));
	}

	// One range: its VIN pattern, how many cars, and the link to the VIN tag form. A list item, not a table row, so it wraps on a phone.
	/**
	 * @param {MissingEntry} entry
	 * @returns {HTMLElement}
	 */
	function rangeItem(entry) {
		const item = element("li", "vst-lost-range");
		item.append(
			element("code", "vst-lost-vin", entry.vin),
			element("span", "vst-lost-count", plural(entry.count, __("1 car"), __("{0} cars"))),
			tagLink(__("Send your VIN tag"), entry, "vst-lost-send"),
		);
		return item;
	}

	// The group's ranges, asked for when it is first opened (a group can hold more ranges than one answer lists).
	/**
	 * @param {HTMLElement} root
	 * @param {MissingGroup} group
	 * @param {HTMLElement} list
	 * @param {HTMLElement} more
	 * @returns {Promise<boolean>}
	 */
	async function fillRanges(root, group, list, more) {
		list.replaceChildren(element("li", "vst-note", MESSAGES.busy));
		/** @type {SearchReply | undefined} */
		let body;
		try {
			body = await fetchJson(core.asked(`${root.dataset.searchEndpoint}?${core.groupQuery(group)}`));
		} catch (error) {
			list.replaceChildren(element("li", "vst-note", failure(error)));
			return false;
		}
		const ranges = body?.status === "found" ? core.rangesOf(body.missing || [], group) : [];
		if (!ranges.length) {
			list.replaceChildren(element("li", "vst-note", body?.message || MESSAGES.failed));
			return false;
		}
		list.replaceChildren(...ranges.map(rangeItem));
		if (ranges.length < group.ranges) {
			more.textContent = __("The first {0} of {1} ranges are listed. Check your VIN above to see if it falls in one of the rest.", [
				core.formatNumber(ranges.length),
				core.formatNumber(group.ranges),
			]);
			more.hidden = false;
		}
		return true;
	}

	/**
	 * @param {HTMLElement} root
	 * @param {MissingGroup} group
	 * @returns {HTMLDetailsElement}
	 */
	function groupBlock(root, group) {
		const block = document.createElement("details");
		block.className = "vst-lost-group";
		const name = core.MARKET_NAMES[group.market] || group.market;
		const title = group.model_year ? __("{0}, {1} model year", [name, group.model_year]) : __("{0}, model year not known", [name]);
		const size = __("{0} in {1}", [
			plural(group.serials, __("1 car"), __("{0} cars")),
			plural(group.ranges, __("1 range"), __("{0} ranges")),
		]);
		const summary = element("summary", "vst-lost-group-h");
		summary.append(element("span", "vst-lost-group-name", title), element("span", "vst-lost-group-size", size));
		block.append(summary);
		for (const note of group.notes || []) block.append(element("p", "vst-note", note));
		const list = element("ul", "vst-lost-ranges");
		const more = element("p", "vst-note");
		more.hidden = true;
		block.append(list, more);
		let loaded = false;
		block.addEventListener("toggle", async () => {
			if (block.open && !loaded) loaded = await fillRanges(root, group, list, more);
		});
		return block;
	}

	/**
	 * @param {HTMLElement} root
	 * @returns {Promise<void>}
	 */
	async function listMissing(root) {
		const status = /** @type {HTMLElement} */ (root.querySelector('[aria-labelledby="vst-lost-list-h"] .vst-status'));
		const totals = /** @type {HTMLElement} */ (root.querySelector(".vst-lost-totals"));
		const groups = /** @type {HTMLElement} */ (root.querySelector(".vst-lost-groups"));
		setStatus(status, MESSAGES.busy, "busy");
		/** @type {SearchReply | undefined} */
		let body;
		try {
			body = await fetchJson(core.asked(`${root.dataset.searchEndpoint}?missing=1`));
		} catch (error) {
			setStatus(status, failure(error), "error");
			return;
		}
		if (body?.status !== "found") {
			setStatus(status, body?.message || MESSAGES.failed, "error");
			return;
		}
		const summary = body.missing_groups || [];
		if (!summary.length) {
			setStatus(status, MESSAGES.none);
			return;
		}
		setStatus(status, "");
		totals.replaceChildren();
		// Every range counts here, not only the ones an answer lists (missing_groups and missing_serials cover them all).
		tile(totals, core.formatNumber(/** @type {number} */ (body.missing_serials)), __("cars missing from the factory records"));
		tile(totals, core.formatNumber(/** @type {number} */ (body.missing_total)), __("missing ranges"));
		totals.hidden = false;
		groups.replaceChildren(...summary.map((group) => groupBlock(root, group)));
	}

	/**
	 * @param {string} text
	 * @returns {boolean}
	 */
	const isFullVin = (text) => text.length === 17 || /** @type {typeof globalThis & {VinPlatform: PlatformProfile}} */ (globalThis).VinPlatform.missingNumber.test(text);

	// Whether a found car is exactly the one typed. A chassis number is typed without its hyphen (Z16A0011338); the
	// record has it (Z16A-0011338).
	/**
	 * @param {SearchReply} body
	 * @param {string} text
	 * @returns {boolean}
	 */
	const isOnRecord = (body, text) => (body.cars || []).some((car) => car.vin.replace(/-/g, "") === text);

	// Answers a VIN or serial the records were searched for: on record, partly matched, in a missing range, or unknown.
	/**
	 * @param {HTMLElement} answer
	 * @param {string} text
	 * @param {SearchReply} body
	 * @returns {void}
	 */
	function showAnswer(answer, text, body) {
		answer.replaceChildren();
		if (isOnRecord(body, text)) {
			const story = link(__("Read its story"), `${core.PAGES}?vin=${encodeURIComponent(text)}`);
			appendSentence(answer, __("{0} is on record. {1}. If anything in it looks wrong, a photo of the VIN tag helps us correct it."), [text, story]);
			return;
		}
		const range = (body.missing || [])[0];
		const fullVin = isFullVin(text);
		if (!fullVin && !range && body.total) {
			const see = link(__("See them"), `${core.PAGES}/stats?find_q=${encodeURIComponent(text)}#find`);
			const matches =
				body.total === 1
					? __("1 car on record matches {0}. {1}, or type the full VIN.")
					: __("{2} cars on record match {0}. {1}, or type the full VIN.");
			appendSentence(answer, matches, [text, see, core.formatNumber(body.total)]);
			return;
		}
		// A full VIN goes into the form as typed; a serial alone asks about its range, and the owner types the VIN in.
		const send = tagLink(__("Send us its VIN tag"), range && !fullVin ? range : { vin: text, count: 1 });
		if (range) {
			appendSentence(answer, __("{0} falls in a missing range: the factory records hold nothing about it. {1} and it goes back on the record."), [text, send]);
		} else appendSentence(answer, __("{0} isn't in the records we hold. {1} and we'll look into it."), [text, send]);
	}

	/** @param {HTMLElement} root */
	function checkVin(root) {
		const form = /** @type {HTMLFormElement & {elements: {q: HTMLInputElement}}} */ (root.querySelector(".vst-lost-check"));
		const answer = /** @type {HTMLElement} */ (root.querySelector(".vst-lost-answer"));
		form.addEventListener("submit", async (event) => {
			event.preventDefault();
			const text = form.elements.q.value.replace(/[\s-]/g, "").toUpperCase();
			if (!SEARCH_TEXT.test(text)) {
				answer.textContent = MESSAGES.invalid;
				return;
			}
			answer.textContent = MESSAGES.checking;
			/** @type {SearchReply | undefined} */
			let body;
			try {
				body = await fetchJson(core.asked(`${root.dataset.searchEndpoint}?q=${encodeURIComponent(text)}`));
			} catch (error) {
				answer.textContent = failure(error);
				return;
			}
			if (body?.status !== "found") {
				answer.textContent = body?.message || MESSAGES.failed;
				return;
			}
			showAnswer(answer, text, body);
		});
	}

	const REPORT_MESSAGES = {
		sending: __("Sending…"),
		human: __("Couldn't confirm you're a person. Please wait a moment and send again."),
		failed: __("Your report couldn't be sent. Please try again, or email it to {0}.", [/** @type {typeof globalThis & {VinPlatform: PlatformProfile}} */ (globalThis).VinPlatform.lostVinAddress]),
		limited: __("You've sent a lot of reports this hour. Please try again later."),
		large: __("That photo is too large. Send one up to 10 MB."),
	};
	const TOKEN_FIELD = "cf-turnstile-response";
	const TOKEN_WAIT_MS = 15000;
	const TOKEN_POLL_MS = 250;
	const PHOTO_MAX_BYTES = 10 * 1024 * 1024;
	const HTTP_FORBIDDEN = 403;

	/** @typedef {{getResponse(widget?: Element): string | undefined, reset(widget?: Element): void}} Turnstile */

	/** @returns {Turnstile | undefined} */
	function turnstile() {
		return /** @type {{turnstile?: Turnstile}} */ (/** @type {unknown} */ (globalThis)).turnstile;
	}

	// The token of the form's Turnstile widget (the site's loader adds the widget and loads Cloudflare's script on the
	// first focus in the form), waited for up to TOKEN_WAIT_MS; "" when the site has no widget or none came.
	/**
	 * @param {HTMLFormElement} form
	 * @returns {Promise<string>}
	 */
	async function humanToken(form) {
		form.dispatchEvent(new FocusEvent("focusin", { bubbles: true }));
		const started = Date.now();
		while (Date.now() - started < TOKEN_WAIT_MS) {
			const widget = /** @type {HTMLElement | null} */ (form.querySelector(".cf-turnstile"));
			const api = turnstile();
			const token = widget && api ? api.getResponse(widget) : "";
			if (token) return token;
			if (!widget) return "";
			await new Promise((done) => setTimeout(done, TOKEN_POLL_MS));
		}
		return "";
	}

	/** @param {HTMLFormElement} form */
	function resetHuman(form) {
		const widget = /** @type {HTMLElement | null} */ (form.querySelector(".cf-turnstile"));
		const api = turnstile();
		if (widget && api) api.reset(widget);
	}

	/**
	 * @param {Response} response
	 * @returns {string}
	 */
	function reportFailure(response) {
		if (response.status === HTTP_TOO_MANY_REQUESTS) return REPORT_MESSAGES.limited;
		if (response.status === HTTP_FORBIDDEN) return REPORT_MESSAGES.human;
		return REPORT_MESSAGES.failed;
	}

	/** @typedef {{status?: string, message?: string, reference?: string}} ReportAnswer */

	/**
	 * @param {ReportAnswer} body
	 * @returns {string}
	 */
	function reportAnswer(body) {
		if (body.status !== "sent") return body.message || REPORT_MESSAGES.failed;
		return body.reference
			? __("Thank you. Your report is {0}; we'll email you if we need anything else.", [body.reference])
			: __("Thank you. Your report was sent.");
	}

	// Post the form (multipart, the photo in `photo`) with its Turnstile token; what to tell the visitor, and whether
	// the report was sent.
	/**
	 * @param {HTMLFormElement} form
	 * @returns {Promise<{text: string, sent: boolean}>}
	 */
	async function sendReport(form) {
		const data = new FormData(form);
		const token = await humanToken(form);
		if (token) data.set(TOKEN_FIELD, token);
		const response = await fetch(core.asked(form.dataset.endpoint || ""), {
			method: "POST",
			body: data,
			headers: { Accept: "application/json" },
			credentials: "same-origin",
		});
		if (!response.ok) return { text: reportFailure(response), sent: false };
		/** @type {ReportAnswer} */
		const body = /** @type {{message?: ReportAnswer}} */ (await response.json()).message || {};
		return { text: reportAnswer(body), sent: body.status === "sent" };
	}

	/**
	 * @param {HTMLFormElement} form
	 * @returns {boolean}
	 */
	function photoTooLarge(form) {
		const input = /** @type {HTMLInputElement} */ (form.elements.namedItem("photo"));
		const photo = input.files?.[0];
		return Boolean(photo && photo.size > PHOTO_MAX_BYTES);
	}

	// The VIN tag form: the answer is the report's reference, or the reason it was refused.
	/** @param {HTMLElement} root */
	function reportForm(root) {
		const form = /** @type {HTMLFormElement | null} */ (root.querySelector(".vst-lost-report"));
		const answer = /** @type {HTMLElement} */ (root.querySelector(".vst-lost-report-answer"));
		if (!form || !answer) return;
		const button = /** @type {HTMLButtonElement} */ (form.querySelector('button[type="submit"]'));
		form.addEventListener("submit", async (event) => {
			event.preventDefault();
			if (photoTooLarge(form)) {
				answer.textContent = REPORT_MESSAGES.large;
				return;
			}
			if (!form.reportValidity()) return;
			button.disabled = true;
			answer.textContent = REPORT_MESSAGES.sending;
			try {
				const result = await sendReport(form);
				if (result.sent) form.reset();
				answer.textContent = result.text;
			} catch {
				answer.textContent = REPORT_MESSAGES.failed;
			} finally {
				resetHuman(form);
				button.disabled = false;
			}
		});
	}

	// On a phone the page links scroll sideways: bring the current page's link into view, the page itself staying put.
	/** @param {HTMLElement} root */
	function showCurrentLink(root) {
		const nav = /** @type {HTMLElement | null} */ (root.querySelector(".vst-code-nav"));
		const link = /** @type {HTMLElement | null | undefined} */ (nav?.querySelector('[aria-current="page"]'));
		if (nav && link) nav.scrollLeft += link.getBoundingClientRect().left - nav.getBoundingClientRect().left;
	}

	function boot() {
		/** @type {NodeListOf<HTMLElement>} */ (document.querySelectorAll(".vst-lost[data-search-endpoint]")).forEach((root) => {
			showCurrentLink(root);
			checkVin(root);
			listMissing(root);
			reportForm(/** @type {HTMLElement} */ (root));
			tagLinks(root);
		});
	}

	if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
	else boot();
})();
