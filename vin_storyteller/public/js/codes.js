// SPDX-License-Identifier: AGPL-3.0-or-later
// VIN Storyteller per-code pages (card 330): reads the kind and code from the address, asks the API for the code's
// page or the kind's index, and renders it as text nodes only. Pure helpers live in storyteller-core.js.

/** @typedef {import("./storyteller-core.js").StoryCoreApi} StoryCoreApi */
/** @typedef {import("./storyteller-core.js").CodePage} CodePage */
/** @typedef {import("./storyteller-core.js").PlatformProfile} PlatformProfile */
/** @typedef {import("./storyteller-core.js").CodeIndexEntry} CodeIndexEntry */
/** @typedef {import("./storyteller-core.js").CatalogueOption} CatalogueOption */
/** @typedef {import("./storyteller-core.js").CodeRoute} CodeRoute */
/** @typedef {import("./storyteller-core.js").ModelCount} ModelCount */
/** @typedef {import("./swatch.js").SwatchApi} SwatchApi */
/** @typedef {typeof globalThis & {VinStorytellerCore: StoryCoreApi, VinPlatform: PlatformProfile, VinSwatch?: SwatchApi}} CodesGlobals */
/** @typedef {{status: string, message?: string, page?: CodePage, codes?: CodeIndexEntry[]}} CodeReply The API's answer to a code or index request */
(() => {
	"use strict";

	const globals = /** @type {CodesGlobals} */ (globalThis);
	const core = globals.VinStorytellerCore;
	const platform = globals.VinPlatform;
	// Every visitor-facing string goes through __() (translate.js), so the page can be translated later.
	const MESSAGES = {
		busy: __("Reading the production record…"),
		failed: __("The production record is unavailable right now. Please try again later."),
		limited: __("You've opened a lot of code pages this hour. Please try again later."),
		invalid: __("That address isn't a code page. Here is every code instead."),
	};
	const HTTP_TOO_MANY_REQUESTS = 429;
	/** @type {Record<string, {kind: string, caption: string, column: string}>} */
	const PAIRED = {
		paint: { kind: "interior", caption: __("Interiors built in this paint"), column: __("Interior") },
		interior: { kind: "paint", caption: __("Paints built with this interior"), column: __("Paint") },
	};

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

	// A name with its source under it, or the name alone when no source is known.
	/**
	 * @param {string} name
	 * @param {string | undefined} source
	 * @returns {string | Node}
	 */
	function sourced(name, source) {
		const cited = core.nameSourceText(source);
		if (!cited) return name;
		const cell = element("span", "", name);
		cell.append(element("span", "vst-spec-source", cited));
		return cell;
	}

	// A link when there is an address, else plain text.
	/**
	 * @param {string | null} href
	 * @param {string} text
	 * @returns {Node}
	 */
	function linkOrText(href, text) {
		if (!href) return document.createTextNode(text);
		const link = element("a", "", text);
		link.href = href;
		return link;
	}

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
	 * @param {(string | Node)[]} cells
	 * @returns {HTMLTableRowElement}
	 */
	function row(cells) {
		const tr = element("tr");
		cells.forEach((cell, i) => {
			const td = element(i === 0 ? "th" : "td");
			if (i === 0) td.scope = "row";
			td.append(cell instanceof Node ? cell : document.createTextNode(cell));
			tr.append(td);
		});
		return tr;
	}

	/**
	 * @param {string} kind
	 * @param {string} code
	 * @returns {HTMLSpanElement}
	 */
	function swatch(kind, code) {
		const span = element("span", "vst-swatch");
		span.dataset.swatchKind = kind;
		span.dataset.swatchCode = code;
		span.setAttribute("aria-hidden", "true");
		span.hidden = true; // card 329's swatch script fills it and shows it
		return span;
	}

	/**
	 * @param {ModelCount} count
	 * @param {number} total
	 * @returns {HTMLLIElement}
	 */
	function modelItem(count, total) {
		const item = element("li", "vst-breakdown");
		item.append(
			element("span", "vst-n", core.formatNumber(count.count)),
			element("span", "vst-l", core.modelNoun(count)),
			element("span", "vst-breakdown-models", core.shareText(count.count, total)),
		);
		return item;
	}

	// Card 329: draw each paint or interior swatch hook with swatch.js (globalThis.VinSwatch) once it has loaded;
	// without it the hooks stay hidden.
	/** @param {HTMLElement} root */
	function fillSwatches(root) {
		const swatch = globals.VinSwatch;
		if (!swatch) return;
		/** @type {NodeListOf<HTMLElement>} */ (root.querySelectorAll(".vst-swatch[data-swatch-kind]")).forEach((hook) => {
			const { swatchKind: kind, swatchCode: code } = hook.dataset;
			if (!kind || !code) {
				hook.hidden = true;
				return;
			}
			// A colour not on file would draw an empty circle in a table row, beside a code that already names it; only
			// the page's own large swatch shows it, with its "Colour not on file" badge.
			const inRow = hook.closest("td, th") !== null;
			swatch.render(hook, { kind, code }).then((drawn) => {
				hook.hidden = inRow && drawn.status === "missing";
			});
		});
	}

	/**
	 * @param {HTMLElement} root
	 * @param {CodePage} page
	 */
	function renderPage(root, page) {
		const style = root.dataset.codeRoutes;
		const section = /** @type {HTMLElement} */ (root.querySelector(".vst-code-page"));
		/** @type {HTMLElement} */ (section.querySelector(".vst-code-kind")).textContent = /** @type {string} */ (core.KIND_NAMES[page.kind]);
		const title = core.codeTitle(page);
		/** @type {HTMLElement} */ (section.querySelector(".vst-code-title")).textContent = title;
		document.title = `${title} | ${document.title}`;
		const mark = /** @type {HTMLElement} */ (section.querySelector(".vst-code-heading .vst-swatch"));
		if (page.kind === "option") {
			mark.dataset.swatchKind = "";
			mark.dataset.swatchCode = "";
		} else {
			mark.dataset.swatchKind = page.kind;
			mark.dataset.swatchCode = page.code;
		}
		const names = /** @type {HTMLElement} */ (section.querySelector(".vst-code-names"));
		names.textContent = core.codeNamesText(page);
		linkAddress(names);
		/** @type {HTMLElement} */ (section.querySelector(".vst-code-source")).textContent = core.codeSourceText(page);
		/** @type {HTMLElement} */ (section.querySelector('[data-field="total"]')).textContent = core.formatNumber(page.total);
		/** @type {HTMLElement} */ (section.querySelector('[data-field="total_label"]')).textContent =
			page.total === 1 ? __("car built with this code in the factory records") : __("cars built with this code in the factory records");
		/** @type {HTMLElement} */ (section.querySelector(".vst-code-span")).textContent = core.spanText(page);

		/** @type {HTMLElement} */ (section.querySelector(".vst-code-models .vst-breakdowns")).replaceChildren(
			...page.by_model.map((c) => modelItem(c, page.total)),
		);
		/** @type {HTMLElement} */ (section.querySelector(".vst-code-years tbody")).replaceChildren(
			...page.by_year.map((y) => row([y.model_year, core.formatNumber(y.count), core.shareText(y.count, page.total)])),
		);
		/** @type {HTMLElement} */ (section.querySelector(".vst-code-lines tbody")).replaceChildren(
			...page.by_line.map((l) =>
				row([sourced(`${l.name} (${l.model_code})`, l.source), core.formatNumber(l.count), core.shareText(l.count, page.total)]),
			),
		);

		const pairings = /** @type {HTMLElement} */ (section.querySelector(".vst-code-pairings"));
		const paired = PAIRED[page.kind];
		if (paired) {
			/** @type {HTMLElement} */ (pairings.querySelector("caption")).textContent = paired.caption;
			/** @type {HTMLElement} */ (pairings.querySelector(".vst-code-pairings-kind")).textContent = paired.column;
			/** @type {HTMLElement} */ (pairings.querySelector("tbody")).replaceChildren(
				...page.pairings.map((p) => {
					const cell = element("span", "vst-code-cell");
					if (p.code) cell.append(swatch(paired.kind, p.code));
					cell.append(linkOrText(core.codeHref(paired.kind, p.code, "", style), core.pairingText(p)));
					return row([cell, core.formatNumber(p.count), core.shareText(p.count, page.total)]);
				}),
			);
		}
		pairings.hidden = !paired || page.pairings.length === 0;

		const fits = /** @type {HTMLElement} */ (section.querySelector(".vst-code-fits"));
		/** @type {HTMLElement} */ (fits.querySelector(".vst-code-fits-list")).replaceChildren(
			...page.fits.map((fit) => {
				const parts = core.fitParts(fit);
				const item = element("li", "vst-history-item");
				item.append(element("span", "vst-history-meta", parts.cars), element("span", "vst-history-title", parts.grade));
				const items = element("ul", "vst-equipment-list");
				items.append(...parts.items.map((text) => element("li", "", text)));
				item.append(items);
				const cited = [core.nameSourceText(fit.classification.source), core.equipmentSourceText(fit.source)].filter(Boolean);
				item.append(...cited.map((text) => element("span", "vst-spec-source", text)));
				return item;
			}),
		);
		fits.hidden = page.fits.length === 0;

		// A code only cars on record from a parts catalogue carry has no factory production to show (card 388).
		const factory = page.total > 0;
		for (const selector of [".vst-stats", ".vst-code-models", ".vst-code-years", ".vst-code-lines", ".vst-provenance"])
			/** @type {HTMLElement} */ (section.querySelector(selector)).hidden = !factory;
		if (!factory) /** @type {HTMLElement} */ (section.querySelector(".vst-code-span")).textContent = __("No car in the factory records carries this code.");
		renderCatalogue(/** @type {HTMLElement} */ (section.querySelector(".vst-code-catalogue")), page.catalogue);

		section.hidden = false;
	}

	// An option code's cars on record from a parts catalogue, counted apart from the factory records (card 388).
	/**
	 * @param {HTMLElement} block
	 * @param {CatalogueOption | null} catalogue
	 */
	function renderCatalogue(block, catalogue) {
		block.hidden = !catalogue;
		if (!catalogue) return;
		const parts = core.catalogueParts(catalogue);
		// Without cars on record from the catalogue only what the lists say is left: no count, months or grades.
		for (const selector of [".vst-stats", ".vst-code-catalogue-span", ".vst-code-catalogue-lines"])
			/** @type {HTMLElement} */ (block.querySelector(selector)).hidden = !parts.counted;
		/** @type {HTMLElement} */ (block.querySelector("h4")).textContent = parts.heading;
		/** @type {HTMLElement} */ (block.querySelector(".vst-code-catalogue-total")).textContent = parts.total;
		/** @type {HTMLElement} */ (block.querySelector(".vst-code-catalogue-label")).textContent = parts.label;
		/** @type {HTMLElement} */ (block.querySelector(".vst-code-catalogue-span")).textContent = parts.span;
		/** @type {HTMLElement} */ (block.querySelector(".vst-code-catalogue-lines tbody")).replaceChildren(
			...parts.lines.map(([name, count, source]) => row([sourced(name, source), count])),
		);
		/** @type {HTMLElement} */ (block.querySelector(".vst-code-catalogue-rule")).textContent = parts.rule;
		/** @type {HTMLElement} */ (block.querySelector(".vst-code-catalogue-items")).replaceChildren(...parts.items.map((text) => element("li", "", text)));
		/** @type {HTMLElement} */ (block.querySelector(".vst-code-catalogue-some")).replaceChildren(...parts.some.map((text) => element("li", "", text)));
		/** @type {HTMLElement} */ (block.querySelector(".vst-code-catalogue-some-h")).hidden = parts.some.length === 0;
		/** @type {HTMLElement} */ (block.querySelector(".vst-code-catalogue-source")).textContent = parts.source;
	}

	// The colour chart (card 391): a swatch card per paint or interior, drawn as each scrolls into view.
	/**
	 * @param {HTMLElement} root
	 * @param {"paint" | "interior" | "option"} kind
	 * @param {CodeIndexEntry[]} codes
	 * @returns {Promise<void>}
	 */
	async function renderChart(root, kind, codes) {
		const section = /** @type {HTMLElement} */ (root.querySelector(".vst-code-index"));
		const tools = /** @type {HTMLElement} */ (section.querySelector(".vst-chart-tools"));
		const chart = /** @type {HTMLElement} */ (section.querySelector(".vst-colour-chart"));
		const table = /** @type {HTMLElement} */ (section.querySelector(".vst-code-table"));
		const swatch = globals.VinSwatch;
		if (kind === "option" || !swatch) {
			tools.hidden = chart.hidden = true;
			table.hidden = false;
			return;
		}
		const data = await swatch.load().catch(() => null);
		const style = root.dataset.codeRoutes;
		const sortSelect = /** @type {HTMLSelectElement} */ (tools.querySelector('select[name="chart-sort"]'));
		const draw = () => {
			const watcher =
				"IntersectionObserver" in globalThis
					? new IntersectionObserver(
							(entries, observer) => {
								for (const entry of entries) {
									if (!entry.isIntersecting) continue;
									observer.unobserve(entry.target);
									const { chartKind, chartCode } = /** @type {HTMLElement} */ (entry.target).dataset;
									swatch.render(/** @type {HTMLElement} */ (entry.target), { kind: chartKind, code: chartCode }).catch(() => {});
								}
							},
							{ rootMargin: "300px" },
						)
					: null;
			chart.replaceChildren(
				...core.chartEntries(kind, codes, data, sortSelect.value).map((card) => {
					const parts = core.chartCardParts(card);
					const item = element("li", "vst-chart-card");
					const chip = element("div", "vst-chart-chip");
					chip.dataset.chartKind = kind;
					chip.dataset.chartCode = card.code;
					chip.setAttribute("aria-hidden", "true");
					if (watcher) watcher.observe(chip);
					else swatch.render(chip, { kind, code: card.code }).catch(() => {});
					const title = element("p", "vst-chart-title");
					title.append(linkOrText(core.codeHref(kind, card.code, "", style), parts.codes));
					item.append(chip, title, element("p", "vst-chart-name", parts.name));
					for (const [cls, text] of [["vst-chart-others", parts.others], ["vst-chart-detail", parts.detail], ["vst-chart-years", parts.years]])
						if (text) item.append(element("p", cls, text));
					item.append(element("p", "vst-chart-cars", `${parts.cars}: ${parts.models}`));
					return item;
				}),
			);
		};
		/** @param {string | undefined} view */
		const show = (view) => {
			chart.hidden = view !== "chart";
			table.hidden = view === "chart";
			/** @type {HTMLLabelElement} */ (/** @type {HTMLSelectElement} */ (tools.querySelector('select[name="chart-sort"]')).closest("label")).hidden = view !== "chart";
			/** @type {NodeListOf<HTMLButtonElement>} */ (tools.querySelectorAll(".vst-chart-view")).forEach((b) => {
				b.setAttribute("aria-pressed", String(b.dataset.view === view));
			});
		};
		/** @type {NodeListOf<HTMLButtonElement>} */ (tools.querySelectorAll(".vst-chart-view")).forEach((button) => {
			button.onclick = () => show(button.dataset.view);
		});
		sortSelect.onchange = draw;
		draw();
		tools.hidden = false;
		show("chart");
	}

	/**
	 * @param {HTMLElement} root
	 * @param {"paint" | "interior" | "option"} kind
	 * @param {CodeIndexEntry[]} codes
	 */
	function renderIndex(root, kind, codes) {
		const style = root.dataset.codeRoutes;
		const section = /** @type {HTMLElement} */ (root.querySelector(".vst-code-index"));
		/** @type {HTMLElement} */ (section.querySelector(".vst-name")).textContent = /** @type {string} */ (core.KIND_PLURALS[kind]);
		/** @type {HTMLElement} */ (section.querySelector("tbody")).replaceChildren(
			...codes.map((entry) => {
				const parts = core.indexEntryParts(entry);
				const cell = element("span", "vst-code-cell");
				if (kind !== "option") cell.append(swatch(kind, entry.code));
				cell.append(linkOrText(core.codeHref(kind, entry.code, entry.model_code, style), parts.code));
				return row([cell, parts.description, parts.total, parts.models]);
			}),
		);
		section.hidden = false;
	}

	/**
	 * @param {string} url
	 * @returns {Promise<CodeReply>}
	 */
	async function fetchJson(url) {
		const response = await fetch(url, { headers: { Accept: "application/json" } });
		if (response.status === HTTP_TOO_MANY_REQUESTS) return { status: "limited" };
		if (!response.ok) return { status: "error" };
		return /** @type {{message: CodeReply}} */ (await response.json()).message;
	}

	// Says why a request failed.
	/**
	 * @param {HTMLElement} root
	 * @param {string} status
	 */
	function showFailure(root, status) {
		setStatus(root, status === "limited" ? MESSAGES.limited : MESSAGES.failed, "error");
	}

	// Shows the code's own page; false when the code isn't on record, so that its kind's index shows instead.
	/**
	 * @param {HTMLElement} root
	 * @param {CodeRoute} route
	 * @returns {Promise<boolean>}
	 */
	async function showCode(root, route) {
		const query = new URLSearchParams({ kind: route.kind, code: route.code, model: route.model });
		const reply = await fetchJson(core.asked(`${root.dataset.codeEndpoint}?${query}`));
		if (reply.status === "not_found") {
			setStatus(root, /** @type {string} */ (reply.message), "notice");
			return false;
		}
		if (reply.status === "found") {
			setStatus(root, "");
			renderPage(root, /** @type {CodePage} */ (reply.page));
			fillSwatches(root);
		} else showFailure(root, reply.status);
		return true;
	}

	// The storyteller's e-mail address inside a text becomes a link, as it is on a story.
	/** @param {HTMLElement} text */
	function linkAddress(text) {
		const address = platform.storytellerAddress;
		const [before, after] = (text.textContent || "").split(address);
		if (after === undefined) return;
		const link = document.createElement("a");
		link.href = `mailto:${address}`;
		link.textContent = address;
		text.replaceChildren(before || "", link, after);
	}

	// On a phone the page links scroll sideways: bring the current page's link into view, the page itself staying put.
	/** @param {HTMLElement} root */
	function showCurrentLink(root) {
		const nav = /** @type {HTMLElement | null} */ (root.querySelector(".vst-code-nav"));
		const link = /** @type {HTMLElement | null | undefined} */ (nav?.querySelector('[aria-current="page"]'));
		if (nav && link) nav.scrollLeft += link.getBoundingClientRect().left - nav.getBoundingClientRect().left;
	}

	/**
	 * @param {HTMLElement} root
	 * @param {CodeRoute} route
	 * @returns {Promise<void>}
	 */
	async function show(root, route) {
		setStatus(root, MESSAGES.busy, "busy");
		/** @type {NodeListOf<HTMLAnchorElement>} */ (root.querySelectorAll(".vst-code-nav a")).forEach((link) => {
			if (link.dataset.kind === route.kind) link.setAttribute("aria-current", "page");
		});
		showCurrentLink(root);
		try {
			if (route.code && (await showCode(root, route))) return;
			const reply = await fetchJson(core.asked(`${root.dataset.indexEndpoint}?${new URLSearchParams({ kind: route.kind })}`));
			if (reply.status !== "found") {
				showFailure(root, reply.status);
				return;
			}
			if (!route.code) setStatus(root, route.invalid ? MESSAGES.invalid : "", "notice");
			renderIndex(root, /** @type {"paint" | "interior" | "option"} */ (route.kind), /** @type {CodeIndexEntry[]} */ (reply.codes));
			fillSwatches(root);
			renderChart(root, /** @type {"paint" | "interior" | "option"} */ (route.kind), /** @type {CodeIndexEntry[]} */ (reply.codes));
		} catch {
			setStatus(root, MESSAGES.failed, "error");
		}
	}

	/** @type {NodeListOf<HTMLElement>} */ (document.querySelectorAll(".vst-codes")).forEach((root) => {
		const route = core.parseCodeRoute(location.pathname, location.search);
		if (route) show(root, route);
		else setStatus(root, MESSAGES.invalid, "notice");
	});
})();
