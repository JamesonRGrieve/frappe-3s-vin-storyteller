// SPDX-License-Identifier: AGPL-3.0-or-later
// VIN Storyteller front end: asks the storyteller API for a VIN's story and renders it as text nodes only.
// Pure helpers live in storyteller-core.js (globalThis.VinStorytellerCore), loaded first.

/** @typedef {import("./storyteller-core.js").StoryCoreApi} StoryCoreApi */
/** @typedef {import("./storyteller-core.js").Story} Story */
/** @typedef {import("./storyteller-core.js").PlatformProfile} PlatformProfile */
/** @typedef {import("./storyteller-core.js").Rarity} Rarity */
/** @typedef {import("./storyteller-core.js").HistoryRecord} HistoryRecord */
/** @typedef {import("./storyteller-core.js").Breakdown} Breakdown */
/** @typedef {import("./swatch.js").SwatchApi} SwatchApi */
/** @typedef {import("./swatch-core.js").SwatchCoreApi} SwatchCoreApi */
/** @typedef {import("./swatch-core.js").Swatch} Swatch */
/** @typedef {import("./storyteller-core.js").SwatchRequest} SwatchRequest */
/** @typedef {{addData(data: string): void, make(): void, createSvgTag(options: {cellSize: number, margin: number, scalable: boolean}): string}} QrCode */
/** @typedef {(typeNumber: number, errorCorrectionLevel: string) => QrCode} QrFactory The vendored qrcode library */
/** @typedef {typeof globalThis & {VinStorytellerCore: StoryCoreApi, VinSwatch?: SwatchApi, VinSwatchCore?: SwatchCoreApi, qrcode?: QrFactory}} StoryGlobals */
/** @typedef {HTMLElement & {currentStory?: Story}} StoryRoot The page's root, remembering the story shown */
/** @typedef {import("./storyteller-core.js").Explanation} Explanation */
/** @typedef {import("./storyteller-core.js").CodeMeaning} CodeMeaning */
/** @typedef {{status: string, message?: string, story?: Story, explanation?: Explanation}} StoryReply The storyteller API's answer */
/** @typedef {{status: string, message?: string, code?: string, meanings?: CodeMeaning[]}} MeaningReply */
(() => {
	"use strict";

	const globals = /** @type {StoryGlobals} */ (globalThis);
	const core = globals.VinStorytellerCore;
	// Every visitor-facing string goes through __() (translate.js), so the page can be translated later.
	const MESSAGES = {
		invalid: /** @type {typeof globalThis & {VinPlatform: PlatformProfile}} */ (globalThis).VinPlatform.text.invalidNumber,
		name: __("Please enter your name. Every story told is logged with the name given."),
		busy: __("Reading the production record…"),
		failed: __("The storyteller is unavailable right now. Please try again later."),
		/** @param {number} limit */
		limited: (limit) => __("You've used your {0} lookups for this hour. Please try again in an hour.", [limit]),
	};
	const BUTTON_LABEL = __("Tell its story");
	const BUSY_LABEL = __("Reading the record…");
	const DEFAULT_LIMIT = 3;
	const REDUCED_MOTION = "(prefers-reduced-motion: reduce)";
	const HTTP_TOO_MANY_REQUESTS = 429;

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

	// The status line: hidden when empty; `tone` (busy | error | notice) picks its colour.
	/**
	 * @param {HTMLElement} root
	 * @param {string} text
	 * @param {string} [tone]
	 */
	function setStatus(root, text, tone = "notice") {
		const status = /** @type {HTMLElement} */ (root.querySelector(".vst-status"));
		status.textContent = text;
		status.dataset.tone = tone;
		status.hidden = !text;
	}

	/**
	 * @param {HTMLElement} root
	 * @param {boolean} busy
	 */
	function setBusy(root, busy) {
		const button = /** @type {HTMLButtonElement} */ (root.querySelector(".vst-submit"));
		button.disabled = busy;
		button.setAttribute("aria-busy", String(busy));
		/** @type {HTMLElement} */ (button.querySelector(".vst-submit-label")).textContent = busy ? BUSY_LABEL : BUTTON_LABEL;
	}

	// Live feedback while typing: the character count and, once something is wrong, why.
	/**
	 * @param {HTMLElement} root
	 * @param {HTMLInputElement} input
	 */
	function showCheck(root, input) {
		const check = core.vinCheck(input.value);
		const count = /** @type {HTMLElement} */ (root.querySelector(".vst-count"));
		count.textContent = check.count;
		count.dataset.state = check.state;
		/** @type {HTMLElement} */ (root.querySelector(".vst-check")).textContent = check.message;
		if (check.state === "bad") input.setAttribute("aria-invalid", "true");
		else input.removeAttribute("aria-invalid");
	}

	/**
	 * @param {HTMLElement} root
	 * @param {string} field
	 * @param {string} text
	 */
	function setText(root, field, text) {
		/** @type {HTMLElement} */ (root.querySelector(`[data-field="${field}"]`)).textContent = text;
	}

	// A spec row; with an address, its value links to that code's page (card 330). A name's source goes under it.
	/**
	 * @param {string} label
	 * @param {string} value
	 * @param {string | null} [href]
	 * @param {string} [source]
	 * @returns {HTMLTableRowElement}
	 */
	function specRow(label, value, href = null, source = "") {
		const row = element("tr");
		const th = element("th", "", label);
		th.scope = "row";
		const td = element("td");
		if (href) {
			const link = element("a", "vst-code-link", value);
			link.href = href;
			td.append(link);
		} else {
			td.textContent = value;
		}
		const cited = core.nameSourceText(source);
		if (cited) td.append(element("span", "vst-spec-source", cited));
		row.append(th, td);
		return row;
	}

	// The car's number, marked so the styles keep it on one line.
	/**
	 * @param {Story} story
	 * @returns {HTMLTableRowElement}
	 */
	function numberRow(story) {
		const row = specRow(core.keyLabel(story.vin), story.vin);
		row.dataset.field = "number";
		return row;
	}

	// The paint's specification row, marked so a swatch that knows the paint's name can fill it in.
	/**
	 * @param {HTMLElement} root
	 * @param {Story} story
	 * @returns {HTMLTableRowElement}
	 */
	function exteriorRow(root, story) {
		const row = specRow(__("Exterior colour"), core.codedText(story.exterior), codeLink(root, "paint", story.exterior.code), story.exterior.source);
		row.dataset.field = "exterior";
		return row;
	}

	// The colour rank card's label: the paint's name, or its code while the record hasn't named it (never "MISSING").
	/**
	 * @param {Story} story
	 * @returns {string}
	 */
	function colourLabel(story) {
		const { code, description } = story.exterior;
		if (!code) return __("{0}s with no colour on record", [story.vehicle_name]);
		if (!description || description === "MISSING") return __("{0}s in paint {1}", [story.vehicle_name, code]);
		return __("{0}s in {1}", [story.vehicle_name, description]);
	}

	// A partial story's codes are unknown, so they link nowhere; codeHref refuses placeholders and empty codes.
	/**
	 * @param {HTMLElement} root
	 * @param {string} kind
	 * @param {string} code
	 * @param {string} [model]
	 * @returns {string | null}
	 */
	const codeLink = (root, kind, code, model = "") => core.codeHref(kind, code, model, root.dataset.codeRoutes);

	/**
	 * @param {Rarity} rarity
	 * @returns {HTMLLIElement}
	 */
	function badge(rarity) {
		const parts = core.badgeParts(rarity);
		const item = element("li", `vst-badge vst-tier-${rarity.tier}`);
		item.append(
			element("span", "vst-badge-tier", parts.tier),
			element("span", "vst-badge-count", parts.count),
			element("span", "vst-badge-scope", parts.scope),
		);
		return item;
	}

	/**
	 * @param {HistoryRecord} record
	 * @returns {HTMLLIElement}
	 */
	function historyItem(record) {
		const parts = core.historyParts(record);
		const item = element("li", "vst-history-item");
		item.append(element("span", "vst-history-meta", parts.meta));
		if (parts.url) {
			const link = element("a", "vst-history-title", parts.title);
			link.href = parts.url;
			link.rel = "noopener noreferrer nofollow";
			link.target = "_blank";
			item.append(link);
		} else {
			item.append(element("span", "vst-history-title", parts.title));
		}
		item.append(element("span", "vst-history-source", parts.source));
		return item;
	}

	/**
	 * @param {Breakdown} b
	 * @returns {HTMLLIElement}
	 */
	function breakdownItem(b) {
		const parts = core.breakdownParts(b);
		const item = element("li", "vst-breakdown");
		item.append(element("span", "vst-n", parts.total), element("span", "vst-l", parts.label));
		if (parts.models) item.append(element("span", "vst-breakdown-models", parts.models));
		return item;
	}

	// The record names some paints only by code, while the swatch table has their published name (H28, Gentile
	// Silver Metallic): the specification then gives that name too, so the table and the swatch beside it agree.
	/** @type {WeakMap<Story, Story["exterior"]>} The paint names so found, for the build sheet. */
	const foundPaints = new WeakMap();

	/**
	 * @param {HTMLElement} result
	 * @param {Story} story
	 * @param {SwatchRequest} request
	 * @param {Swatch} model
	 */
	function nameUndecodedPaint(result, story, request, model) {
		const named = request.description && request.description !== "MISSING";
		if (named || !model.name || model.status === "missing") return;
		foundPaints.set(story, { ...story.exterior, description: model.name, source: model.nameSource || "" });
		const cell = result.querySelector('.vst-spec [data-field="exterior"] td');
		const target = cell?.querySelector("a") || cell;
		if (!cell || !target) return;
		target.textContent = `${model.name} · ${request.code}`;
		cell.append(element("span", "vst-spec-source", core.nameSourceText(model.nameSource)));
	}

	// The car's paint and interior, drawn by swatch.js (globalThis.VinSwatch) when it has loaded; the
	// captions come from VinSwatchCore so they say plainly when a colour isn't on file.
	/**
	 * @param {HTMLElement} result
	 * @param {Story} story
	 */
	function renderSwatches(result, story) {
		const section = /** @type {HTMLElement} */ (result.querySelector(".vst-swatches"));
		const swatch = globals.VinSwatch;
		const swatchCore = globals.VinSwatchCore;
		section.hidden = !(swatch && swatchCore && core.swatchesShown(story));
		if (section.hidden) return;
		const figures = /** @type {NodeListOf<HTMLElement>} */ (section.querySelectorAll(".vst-swatch"));
		core.swatchRequests(story).forEach((request, i) => {
			const figure = /** @type {HTMLElement} */ (figures[i]);
			/** @type {HTMLElement} */ (figure.querySelector(".vst-swatch-title")).textContent = request.description === "MISSING" ? "" : request.description;
			/** @type {HTMLElement} */ (figure.querySelector(".vst-swatch-detail")).textContent = "";
			/** @type {SwatchApi} */ (swatch)
				.render(/** @type {HTMLElement} */ (figure.querySelector(".vst-swatch-chip")), request)
				.then((model) => {
					const parts = /** @type {SwatchCoreApi} */ (swatchCore).captionParts(model, request.code);
					/** @type {HTMLElement} */ (figure.querySelector(".vst-swatch-title")).textContent = parts.title;
					/** @type {HTMLElement} */ (figure.querySelector(".vst-swatch-detail")).textContent = parts.detail;
					if (request.kind === "paint") nameUndecodedPaint(result, story, request, model);
				})
				.catch(() => {
					figure.hidden = true;
				});
		});
	}

	// --- the printable build sheet (card 391) ---

	/** @type {Promise<QrFactory> | null} */
	let qrLoading = null;
	/**
	 * @param {string} src
	 * @returns {Promise<QrFactory>}
	 */
	function loadQr(src) {
		if (typeof globals.qrcode === "function") return Promise.resolve(globals.qrcode);
		qrLoading ||= new Promise((resolve, reject) => {
			const script = document.createElement("script");
			script.src = src;
			script.onload = () => resolve(/** @type {QrFactory} */ (globals.qrcode));
			script.onerror = reject;
			document.head.append(script);
		});
		return qrLoading;
	}

	/**
	 * @param {Story} story
	 * @returns {Promise<string>}
	 */
	async function reference(story) {
		if (!globalThis.crypto?.subtle) return "";
		const bytes = new TextEncoder().encode(core.referenceSource(story));
		const digest = await globalThis.crypto.subtle.digest("SHA-256", bytes);
		return core.formatReference([...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join(""));
	}

	/**
	 * @param {HTMLElement} root
	 * @param {Story} story
	 * @returns {Promise<void>}
	 */
	async function showReference(root, story) {
		const holder = /** @type {HTMLElement} */ (root.querySelector(".vst-reference"));
		const ref = await reference(story).catch(() => "");
		/** @type {HTMLElement} */ (holder.querySelector(".vst-reference-value")).textContent = ref;
		holder.hidden = !ref;
	}

	/**
	 * @param {HTMLElement} root
	 * @param {Story} story
	 * @returns {Promise<void>}
	 */
	async function fillSheet(root, story) {
		const sheet = /** @type {HTMLElement} */ (root.querySelector(".vst-sheet"));
		sheet.dataset.filled = "true"; // the print styles leave everything else out only now
		const address = core.storyAddress(location.origin, story.vin);
		/** @type {HTMLElement} */ (sheet.querySelector(".vst-sheet-name")).textContent = story.vehicle_name;
		/** @type {HTMLElement} */ (sheet.querySelector(".vst-sheet-table tbody")).replaceChildren(
			...core.sheetRows({ ...story, exterior: foundPaints.get(story) || story.exterior }).map(([label, value]) => {
				const tr = element("tr");
				const th = element("th", "", label);
				th.scope = "row";
				tr.append(th, element("td", "", value));
				return tr;
			}),
		);
		/** @type {HTMLElement} */ (sheet.querySelector(".vst-sheet-reference")).textContent = await reference(story).catch(() => "");
		/** @type {HTMLElement} */ (sheet.querySelector(".vst-sheet-address")).textContent = address;
		/** @type {HTMLElement} */ (sheet.querySelector(".vst-sheet-printed")).textContent = __("Printed {0}.", [
			core.dateText(new Date().toISOString().slice(0, 10)),
		]);
		const qrHolder = /** @type {HTMLElement} */ (sheet.querySelector(".vst-sheet-qr"));
		try {
			const qrcode = await loadQr(/** @type {string} */ (sheet.dataset.qrSrc));
			const code = qrcode(0, "M");
			code.addData(address);
			code.make();
			// The library's own SVG markup (paths only, no script), from a URL we built.
			qrHolder.innerHTML = code.createSvgTag({ cellSize: 4, margin: 0, scalable: true });
		} catch {
			qrHolder.replaceChildren();
		}
	}

	/**
	 * @param {StoryRoot} root
	 * @param {Story} story
	 */
	function render(root, story) {
		const result = /** @type {HTMLElement} */ (root.querySelector(".vst-result"));
		/** @type {HTMLElement} */ (result.querySelector(".vst-name")).textContent = story.vehicle_name;
		/** @type {HTMLElement} */ (result.querySelector(".vst-built")).textContent = core.builtText(story);
		/** @type {HTMLElement} */ (result.querySelector(".vst-stats")).hidden = Boolean(story.partial);
		/** @type {HTMLElement} */ (result.querySelector(".vst-timeline")).hidden = Boolean(story.partial);
		/** @type {HTMLElement} */ (result.querySelector(".vst-vin-label")).textContent = core.keyLabel(story.vin);
		/** @type {HTMLElement} */ (result.querySelector(".vst-vin-value")).textContent = story.vin;
		root.currentStory = story;
		showReference(root, story);
		const share = /** @type {HTMLButtonElement} */ (result.querySelector(".vst-share"));
		const shareStatus = /** @type {HTMLElement} */ (result.querySelector(".vst-share-status"));
		shareStatus.textContent = "";
		share.onclick = async () => {
			const url = core.shareHref(location.origin, /** @type {Story} */ (root.currentStory).vin);
			try {
				if (navigator.share) {
					await navigator.share({ title: /** @type {Story} */ (root.currentStory).vehicle_name, url });
					return;
				}
				await navigator.clipboard.writeText(url);
				shareStatus.textContent = __("Link copied: it shows this car's card wherever you paste it.");
			} catch (error) {
				if (/** @type {{name?: string} | null | undefined} */ (error)?.name !== "AbortError") shareStatus.textContent = url;
			}
		};
		const print = /** @type {HTMLButtonElement} */ (result.querySelector(".vst-print:not(.vst-share)"));
		print.onclick = async () => {
			print.disabled = true;
			await fillSheet(root, /** @type {Story} */ (root.currentStory));
			print.disabled = false;
			globalThis.print();
		};

		setText(result, "in_year", core.positionText(story.in_year));
		setText(
			result,
			"in_year_label",
			/** @type {typeof globalThis & {VinPlatform: PlatformProfile}} */ (globalThis).VinPlatform.text.everyModel(story.model_year),
		);
		setText(result, "in_model", core.positionText(story.in_model));
		setText(result, "in_model_label", __("{0}s built", [story.vehicle_name]));
		setText(result, "in_colour", core.positionText(story.in_colour));
		setText(result, "in_colour_label", colourLabel(story));
		setText(result, "among_identical", core.positionText(story.among_identical));
		setText(result, "built_in_period", core.formatNumber(story.built_in_period));
		setText(result, "built_in_month", core.formatNumber(story.built_in_month));
		setText(result, "built_in_period_label", core.builtLabel(story, "period"));
		setText(result, "built_in_month_label", core.builtLabel(story, "month"));
		// Card 391: each count opens the stats page's search for exactly those cars.
		/** @type {NodeListOf<HTMLAnchorElement>} */ (result.querySelectorAll(".vst-explore[data-explore]")).forEach((link) => {
			const href = core.exploreHref(story, /** @type {string} */ (link.dataset.explore));
			if (href) link.href = href;
			else link.removeAttribute("href");
			link.hidden = !href;
		});

		if (story.rarest) result.dataset.rarity = story.rarest;
		else delete result.dataset.rarity;
		const badges = /** @type {HTMLElement} */ (result.querySelector(".vst-badges"));
		badges.replaceChildren(...story.rarities.map(badge));
		badges.hidden = story.rarities.length === 0;
		renderSwatches(result, story);

		/** @type {HTMLElement} */ (result.querySelector(".vst-timeline")).textContent = core.timelineText(story);
		/** @type {HTMLElement} */ (result.querySelector(".vst-spec tbody")).replaceChildren(
			specRow(__("Model year"), story.model_year || __("Not known")),
			specRow(__("Manufacturer"), story.manufacturer),
			specRow(__("Model"), story.model, null, story.name_source),
			specRow(__("Trim"), story.trim || "—", null, story.trim ? story.name_source : ""),
			...(story.classification?.code ? [specRow(__("Grade"), core.codedText(story.classification), null, story.classification.source)] : []),
			exteriorRow(root, story),
			specRow(__("Interior colour"), core.codedText(story.interior), codeLink(root, "interior", story.interior.code), story.interior.source),
			specRow(
				__("Equipment"),
				core.equipmentCodeText(story),
				codeLink(root, "option", story.equipment.code, story.model_code),
			),
			numberRow(story),
		);
		const items = [...core.equipmentItemsText(story.equipment_items || []), ...core.featuresText(story.features)];
		const fitted = /** @type {HTMLElement} */ (result.querySelector(".vst-equipment"));
		const source = core.equipmentSourceText(story.equipment_source) || core.namesSourceText(story.equipment_items || []);
		/** @type {HTMLElement} */ (fitted.querySelector(".vst-equipment-list")).replaceChildren(
			...items.map((text) => element("li", "", text)),
			...(source && items.length ? [element("li", "vst-equipment-source", source)] : []),
		);
		/** @type {HTMLElement} */ (fitted.querySelector("#vst-equipment-h")).textContent = core.equipmentHeading(story);
		fitted.hidden = items.length === 0;

		const breakdowns = story.breakdowns || [];
		const shared = /** @type {HTMLElement} */ (result.querySelector(".vst-shared"));
		/** @type {HTMLElement} */ (shared.querySelector(".vst-breakdowns")).replaceChildren(...breakdowns.map(breakdownItem));
		shared.hidden = breakdowns.length === 0;

		/** @type {HTMLElement} */ (result.querySelector(".vst-provenance")).textContent = core.provenanceText(story.provenance);

		const history = /** @type {HTMLElement} */ (result.querySelector(".vst-history"));
		/** @type {HTMLElement} */ (history.querySelector(".vst-history-list")).replaceChildren(...story.history.map(historyItem));
		history.hidden = story.history.length === 0;

		result.hidden = false;
		result.focus({ preventScroll: true });
		result.scrollIntoView({ behavior: matchMedia(REDUCED_MOTION).matches ? "auto" : "smooth", block: "start" });
	}

	/**
	 * What a code on the car's own label means, asked for one at a time.
	 * @param {string} vin
	 * @param {{key: string, label: string}} field
	 * @returns {HTMLFormElement}
	 */
	function labelForm(vin, field) {
		const form = element("form", "vst-label-form");
		const label = element("label", "vst-label", field.label);
		const input = element("input", "vst-label-code");
		const button = element("button", "vst-print", __("What does it mean?"));
		const answer = element("div", "vst-label-answer");
		input.id = `vst-label-${field.key}`;
		input.maxLength = 30;
		input.autocomplete = "off";
		label.htmlFor = input.id;
		button.type = "submit";
		answer.setAttribute("role", "status");
		form.append(label, input, button, answer);
		form.addEventListener("submit", (event) => {
			event.preventDefault();
			button.disabled = true;
			askMeaning(vin, field.key, input.value)
				.then((lines) => answer.replaceChildren(...lines))
				.catch(() => answer.replaceChildren(element("p", "", MESSAGES.failed)))
				.finally(() => {
					button.disabled = false;
				});
		});
		return form;
	}

	/**
	 * @param {string} vin
	 * @param {string} field
	 * @param {string} code
	 * @returns {Promise<HTMLElement[]>}
	 */
	async function askMeaning(vin, field, code) {
		const query = new URLSearchParams({ vin, field, code });
		const response = await fetch(core.asked(`/api/method/vin_storyteller.api.meaning?${query}`), { headers: { Accept: "application/json" } });
		if (response.status === HTTP_TOO_MANY_REQUESTS) return [element("p", "", __("That's a lot of codes for one hour. Please try again later."))];
		if (!response.ok) return [element("p", "", MESSAGES.failed)];
		const { message: reply } = /** @type {{message: MeaningReply}} */ (await response.json());
		if (reply.status !== "found") return [element("p", "", reply.message || MESSAGES.failed)];
		return (reply.meanings || []).map((meaning) => {
			const parts = core.meaningParts(meaning);
			const line = element("p", "", parts.text);
			line.append(element("span", "vst-spec-source", parts.source));
			return line;
		});
	}

	/**
	 * A car that no factory record lists: what its number says, and the codes its owner can read off it.
	 * @param {StoryRoot} root
	 * @param {string} vin
	 * @param {Explanation} told
	 */
	function explain(root, vin, told) {
		const section = /** @type {HTMLElement} */ (root.querySelector(".vst-explained"));
		setText(section, "number", told.number);
		/** @type {HTMLElement} */ (section.querySelector("tbody")).replaceChildren(
			...core.explainedRows(told).map((row) => {
				const line = specRow(row.label, row.value);
				if (row.source) /** @type {HTMLElement} */ (line.querySelector("td")).append(element("span", "vst-spec-source", row.source));
				return line;
			}),
		);
		const missing = /** @type {HTMLElement} */ (section.querySelector(".vst-not-said"));
		missing.textContent = told.not_said;
		missing.hidden = !told.not_said;
		const codes = /** @type {HTMLElement} */ (section.querySelector(".vst-label-codes"));
		/** @type {HTMLElement} */ (codes.querySelector(".vst-label-forms")).replaceChildren(...told.fields.map((field) => labelForm(vin, field)));
		codes.hidden = told.fields.length === 0;
		section.hidden = false;
		section.focus({ preventScroll: true });
		section.scrollIntoView({ behavior: matchMedia(REDUCED_MOTION).matches ? "auto" : "smooth", block: "start" });
	}

	const NOTICES = ["not_found", "not_a_car"]; // answers that are no mistake of the visitor's

	/**
	 * @param {StoryRoot} root
	 * @param {string} vin
	 * @param {StoryReply} reply
	 */
	function show(root, vin, reply) {
		if (reply.story) {
			setStatus(root, "");
			render(root, reply.story);
		} else if (reply.explanation) {
			setStatus(root, "");
			explain(root, vin, reply.explanation);
		} else {
			setStatus(root, reply.message || MESSAGES.failed, NOTICES.includes(reply.status) ? "notice" : "error");
		}
	}

	/**
	 * @param {StoryRoot} root
	 * @param {string} vin
	 * @param {string} name
	 * @returns {Promise<void>}
	 */
	async function tell(root, vin, name) {
		/** @type {HTMLElement} */ (root.querySelector(".vst-result")).hidden = true;
		/** @type {HTMLElement} */ (root.querySelector(".vst-explained")).hidden = true;
		delete /** @type {HTMLElement} */ (root.querySelector(".vst-sheet")).dataset.filled;
		setStatus(root, MESSAGES.busy, "busy");
		setBusy(root, true);
		try {
			const url = `${root.dataset.endpoint}?vin=${encodeURIComponent(vin)}&name=${encodeURIComponent(name)}`;
			const response = await fetch(core.asked(url), { headers: { Accept: "application/json" } });
			if (response.status === HTTP_TOO_MANY_REQUESTS) {
				setStatus(root, MESSAGES.limited(Number(root.dataset.limit) || DEFAULT_LIMIT), "error");
				return;
			}
			if (!response.ok) {
				setStatus(root, MESSAGES.failed, "error");
				return;
			}
			const { message: reply } = /** @type {{message: StoryReply}} */ (await response.json());
			show(root, vin, reply);
		} catch {
			setStatus(root, MESSAGES.failed, "error");
		} finally {
			setBusy(root, false);
		}
	}

	/** @param {StoryRoot} root */
	function mount(root) {
		const form = /** @type {HTMLFormElement} */ (root.querySelector(".vst-form"));
		const input = /** @type {HTMLInputElement} */ (form.querySelector("input[name=vin]"));
		input.addEventListener("input", () => showCheck(root, input));
		// Prefilled from the address (the stats page's search links here); the visitor still gives a name and submits.
		const handed = core.vinFromAddress(location.search);
		if (handed) {
			input.value = handed;
			showCheck(root, input);
		}
		form.addEventListener("submit", (event) => {
			event.preventDefault();
			const vin = core.normalizeVin(input.value);
			input.value = vin;
			showCheck(root, input);
			if (!core.isCarNumber(vin)) {
				input.setAttribute("aria-invalid", "true");
				setStatus(root, MESSAGES.invalid, "error");
				input.focus();
				return;
			}
			input.removeAttribute("aria-invalid");
			const visitor = /** @type {HTMLInputElement} */ (form.querySelector("input[name=name]"));
			const name = core.normalizeName(visitor.value);
			if (!name) {
				visitor.setAttribute("aria-invalid", "true");
				setStatus(root, MESSAGES.name, "error");
				visitor.focus();
				return;
			}
			visitor.removeAttribute("aria-invalid");
			tell(root, vin, name).catch(() => setStatus(root, MESSAGES.failed, "error"));
		});
	}

	/** @type {NodeListOf<StoryRoot>} */ (document.querySelectorAll(".vst")).forEach(mount);
})();
