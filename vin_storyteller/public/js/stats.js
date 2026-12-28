// SPDX-License-Identifier: AGPL-3.0-or-later
// VIN Storyteller production statistics (/storyteller/stats): the DOM part. Fetches the stats once, keeps the filter
// in the address, and redraws every chart (Apache ECharts, vendored) and the table when it changes. Pure helpers are
// in stats-core.js; page text is set with text nodes, and every value an ECharts tooltip shows (HTML) is escaped.

/** @typedef {import("./stats-core.js").StatsCoreApi} StatsCoreApi */
/** @typedef {import("./storyteller-core.js").PlatformProfile} PlatformProfile */
/** @typedef {import("./stats-core.js").Stats} Stats */
/** @typedef {import("./stats-core.js").Filter} Filter */
/** @typedef {import("./stats-core.js").Summary} Summary */
/** @typedef {import("./stats-core.js").AnyValue} AnyValue */
/** @typedef {import("./stats-core.js").StatsFacets} StatsFacets */
/** @typedef {import("./stats-core.js").SearchFields} SearchFields */
/** @typedef {import("./stats-core.js").SearchForm} SearchForm */
/** @typedef {import("./stats-core.js").SearchFieldName} SearchFieldName */
/** @typedef {import("./stats-core.js").FoundCar} FoundCar */
/** @typedef {import("./stats-core.js").MissingEntry} MissingEntry */
/** @typedef {import("./stats-core.js").Share} Share */
/** @typedef {import("./stats-core.js").Table} Table */
/** @typedef {import("./storyteller-core.js").SwatchData} SwatchData */
/** @typedef {import("./storyteller-core.js").SwatchInfo} SwatchInfo */
/** @typedef {{series: string[], other: string, seqLow: string, seqHigh: string, text: string, soft: string, grid: string, surface: string}} Palette The page's chart colours */
/** @typedef {{dataIndex: number, name: string, value: number, data: unknown, treePathInfo: {name: string}[]}} ChartParams What ECharts hands a formatter or click handler */
/** @typedef {{formatter?: (p: ChartParams) => string, valueFormatter?: (v: number | string) => string, [key: string]: unknown}} TooltipOption */
/** @typedef {{label?: {formatter?: (p: ChartParams) => string, [key: string]: unknown}, [key: string]: unknown}} SeriesOption */
/** @typedef {{tooltip?: TooltipOption, series?: SeriesOption[], toolbox: {feature: Record<string, unknown>, [key: string]: unknown}, grid?: Record<string, unknown>, onClick?: (p: ChartParams) => void, [key: string]: unknown}} ChartOption An ECharts option, plus the page's own onClick */
/** @typedef {{setOption(option: Record<string, unknown>, opts?: {notMerge: boolean}): void, resize(): void, dispose(): void, on(event: string, handler: (p: ChartParams) => void): void}} Chart */
/** @typedef {{init(el: HTMLElement, theme: null, opts: {renderer: string}): Chart, registerMap(name: string, geo: unknown): void}} Echarts */
/** @typedef {{objects: {countries: unknown}}} World */
/** @typedef {{feature(world: World, object: unknown): {features: {properties?: {name?: string}}[]}}} Topojson */
/** @typedef {typeof globalThis & {VinStatsCore: StatsCoreApi, echarts?: Echarts, topojson?: Topojson}} StatsGlobals */
/** @typedef {{status?: string, message?: string, stats: Stats}} StatsReply The stats API's answer */
/** @typedef {Share & {percent: number, count: number}} ShareRow A breakdown value of the search answer */
/** @typedef {{status?: string, message?: string, cars: FoundCar[], total: number, page: number, pages: number, truncated: boolean, missing?: MissingEntry[], missing_total?: number, breakdown?: Record<string, ShareRow[]>}} StatsSearchReply */
/** @typedef {{active: boolean, page: number, cars: FoundCar[], section: HTMLElement, fields: SearchFields, exact?: boolean}} SearchState The car search's state */
/** @typedef {{facet: keyof StatsFacets, search: string, sort: number | null, descending: boolean}} TableState */
/** @typedef {HTMLFormElement & {elements: {market: HTMLSelectElement, region: HTMLSelectElement, from: HTMLSelectElement, to: HTMLSelectElement}}} FiltersForm */
/** @typedef {HTMLFormElement & {elements: Record<SearchFieldName, HTMLInputElement> & {missing: HTMLInputElement, desc: HTMLInputElement}}} SearchFormElement */
/** @typedef {import("./stats-core.js").RegionTotal} RegionTotal */
/** @typedef {import("./stats-core.js").TreeNode} TreeNode */
/** @typedef {import("./stats-core.js").FacetEntry<import("./stats-core.js").CodedValue>} CodedEntry */
/** @typedef {import("./stats-core.js").FacetEntry<import("./stats-core.js").RarityValue>} RarityEntry */
/** @typedef {import("./stats-core.js").FacetEntry<import("./stats-core.js").NamedValue>} NamedEntry */
/** @typedef {import("./swatch-core.js").PaintEntry} PaintEntry */
(() => {
	"use strict";

	const globals = /** @type {StatsGlobals} */ (globalThis);
	const core = globals.VinStatsCore;
	// Every visitor-facing string goes through __() (translate.js), so the page can be translated later.
	const MESSAGES = {
		busy: __("Counting the production record…"),
		failed: __("The production record is unavailable right now. Please try again later."),
		limited: __("You've opened a lot of storyteller pages this hour. Please try again later."),
		empty: __("No cars match these filters."),
		noCharts: __("The charts couldn't load in this browser; the numbers are below."),
	};
	const HTTP_TOO_MANY_REQUESTS = 429;
	const TOP_REGIONS = 7; // + Other: never more than 8 colours
	const TOP_PAINT_SHARE = 7;
	const TOP_BARS = 25;
	const TOP_LINES = 25;
	const TOP_PAIR_PAINTS = 20;
	const TOP_PAIR_INTERIORS = 15;
	const TOP_OPTIONS = 30;
	const RESIZE_DELAY_MS = 120;
	const CODE = /^[A-Z0-9]{2,4}$/;
	const MISSING = "MISSING";
	const MAP_NAME = "vst-world";
	const platform = /** @type {typeof globalThis & {VinPlatform: PlatformProfile}} */ (globalThis).VinPlatform;
	const MARKET_ORDER = platform.marketOrder;
	const NOT_RECORDED_NOTES = {
		paint: platform.text.noPaintCode,
		interior: platform.text.noInteriorCode,
	};
	const NO_NAME_NOTE = __("No name is on file for this code yet.");
	const NO_NAME = __("name not on file");
	const PAINT_EDGE = "rgba(255, 255, 255, 0.35)"; // a hairline so black paints show on the navy surface
	const MAP_BANDS = [
		{ min: 100000, label: __("100,000 or more") },
		{ min: 10000, max: 99999, label: "10,000–99,999" },
		{ min: 1000, max: 9999, label: "1,000–9,999" },
		{ min: 100, max: 999, label: "100–999" },
		{ min: 1, max: 99, label: "1–99" },
	];
	const RARITY_NOTE = __(
		"Cars sharing a car's exact specification: model year, model line, paint, interior and option code, within its own market. A one-of-one is the only car built so.",
	);
	const OPTIONS_NOTE = platform.text.optionShares;
	// Table headers that are compared as well as shown.
	const CARS = __("Cars");
	const SHARE = __("Share");

	const reduceMotion = globalThis.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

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

	/**
	 * @param {unknown} value
	 * @returns {string}
	 */
	function escapeHtml(value) {
		return String(value ?? "").replace(
			/[&<>"']/g,
			(c) => /** @type {string} */ (/** @type {Record<string, string>} */ ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]),
		);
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

	// A (?) toggletip: the button reveals its note on click or keyboard, and the note is read out.
	/**
	 * @param {string} note
	 * @returns {HTMLSpanElement}
	 */
	function help(note) {
		const wrap = element("span", "vst-help");
		const button = element("button", "vst-help-button", "?");
		button.type = "button";
		button.setAttribute("aria-label", __("What does this mean?"));
		button.setAttribute("aria-expanded", "false");
		button.title = note;
		const bubble = element("span", "vst-help-note");
		bubble.setAttribute("role", "status");
		button.addEventListener("click", () => {
			const open = button.getAttribute("aria-expanded") !== "true";
			button.setAttribute("aria-expanded", String(open));
			bubble.textContent = open ? note : "";
		});
		button.addEventListener("keydown", (event) => {
			if (event.key === "Escape") {
				button.setAttribute("aria-expanded", "false");
				bubble.textContent = "";
			}
		});
		wrap.append(button, bubble);
		return wrap;
	}

	/**
	 * @param {Element} root
	 * @param {string} name
	 * @returns {string}
	 */
	function css(root, name) {
		return getComputedStyle(root).getPropertyValue(name).trim();
	}

	/**
	 * @param {Element} root
	 * @returns {Palette}
	 */
	function palette(root) {
		return {
			series: [1, 2, 3, 4, 5, 6, 7, 8].map((i) => css(root, `--vst-series-${i}`)),
			other: css(root, "--vst-other"),
			seqLow: css(root, "--vst-seq-low"),
			seqHigh: css(root, "--vst-seq-high"),
			text: css(root, "--vst-text"),
			soft: css(root, "--vst-soft"),
			grid: css(root, "--vst-grid"),
			surface: css(root, "--vst-surface"),
		};
	}

	/**
	 * @param {string} kind
	 * @param {unknown} code
	 * @returns {string | null}
	 */
	function codeHref(kind, code) {
		return CODE.test(/** @type {string} */ (code || "")) ? `${core.PAGES}/${kind}?code=${encodeURIComponent(/** @type {string} */ (code))}` : null;
	}

	// --- table rows and result text ---

	// A row's cell: its first is the row's heading.
	/**
	 * @param {number} index
	 * @param {string} [className]
	 * @returns {HTMLTableCellElement}
	 */
	function rowCell(index, className) {
		const td = element(index === 0 ? "th" : "td", className);
		if (index === 0) td.scope = "row";
		return td;
	}

	/**
	 * @param {HTMLTableCellElement} td
	 * @param {string} text
	 * @param {string | null} [href]
	 * @returns {void}
	 */
	function fillCell(td, text, href) {
		if (!href) {
			td.textContent = text;
			return;
		}
		const link = element("a", "", text);
		link.href = href;
		td.append(link);
	}

	/**
	 * @param {string | number} cell
	 * @returns {string}
	 */
	function cellText(cell) {
		if (typeof cell === "number") return core.formatNumber(cell);
		return cell === MISSING ? NO_NAME : cell;
	}

	// What a found car's cell links to: its story, its paint's page or its interior's page.
	/**
	 * @param {FoundCar} car
	 * @param {number} index
	 * @param {string | number} cell
	 * @returns {string | null}
	 */
	function carHref(car, index, cell) {
		if (index === 0) return `${core.PAGES}?vin=${encodeURIComponent(car.vin)}`;
		if (index === 4) return codeHref("paint", cell);
		return index === 5 ? codeHref("interior", cell) : null;
	}

	/**
	 * @param {FoundCar} car
	 * @returns {HTMLTableRowElement}
	 */
	function carRow(car) {
		const tr = element("tr");
		core.carCells(car).forEach((cell, i) => {
			const td = rowCell(i);
			fillCell(td, /** @type {string} */ (cell), carHref(car, i, cell));
			tr.append(td);
		});
		return tr;
	}

	// A missing range's row: from its fifth column, one link spans the four columns a range has nothing for.
	/**
	 * @param {MissingEntry} entry
	 * @returns {HTMLTableRowElement}
	 */
	function missingRow(entry) {
		const tr = element("tr", "vst-missing");
		core.missingCells(entry).forEach((cell, i) => {
			if (i > 4 && i < 8) return;
			const td = rowCell(i);
			if (i === 4) {
				td.colSpan = 4;
				fillCell(td, __("Send your VIN tag"), core.tagFormUrl(entry));
			} else td.textContent = /** @type {string} */ (cell);
			tr.append(td);
		});
		return tr;
	}

	/**
	 * @param {number} count
	 * @param {string} one
	 * @param {string} many
	 * @returns {string}
	 */
	// `one` ("1 car") or `many` ("{0} cars", the number put in); both already through __().
	const counted = (count, one, many) => (count === 1 ? one : many.replace("{0}", core.formatNumber(count)));

	// "12 cars; 3 missing ranges in red.", or "No cars on record match."
	/**
	 * @param {number} total
	 * @param {boolean} truncated
	 * @param {number} missingShown
	 * @param {number} missingTotal
	 * @returns {string}
	 */
	function resultsText(total, truncated, missingShown, missingTotal) {
		if (!total && !missingTotal) return __("No cars on record match.");
		const cut = truncated ? ` ${__("(search cut short: narrow it to see every match)")}` : "";
		const cars = total && `${counted(total, __("1 car"), __("{0} cars"))}${cut}`;
		const rest =
			missingShown < missingTotal ? ` ${__("(first {0} shown; narrow the filters for the rest)", [missingShown])}` : "";
		const ranges = missingTotal && counted(missingTotal, __("1 missing range"), __("{0} missing ranges"));
		const missing = missingTotal && `${__("{0} in red", [ranges])}${rest}`;
		return `${[cars, missing].filter(Boolean).join("; ")}.`;
	}

	// "Built 1992-03", or "Built 1992-03 to …" when one end is open.
	/**
	 * @param {string} first
	 * @param {string} last
	 * @returns {string}
	 */
	function builtText(first, last) {
		const from = core.builtLabel(first.padEnd(5, "0"));
		const to = core.builtLabel(last.padEnd(5, "0"));
		return first === last ? __("Built {0}", [from]) : __("Built {0} to {1}", [from || "…", to || "…"]);
	}

	// --- ECharts scaffolding ----------------------------------------------------------------------------------------

	/**
	 * @param {Palette} colours
	 * @param {Partial<ChartOption>} [extra]
	 * @returns {ChartOption}
	 */
	function baseOption(colours, extra) {
		return {
			backgroundColor: "transparent",
			animation: !reduceMotion,
			aria: { enabled: true, decal: { show: false } },
			textStyle: { color: colours.soft, fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, Arial, sans-serif" },
			grid: { left: 8, right: 24, top: 44, bottom: 8, containLabel: true },
			tooltip: {
				confine: true,
				backgroundColor: "#0a1132",
				borderColor: colours.grid,
				textStyle: { color: colours.text, fontSize: 13 },
				extraCssText: "max-width: 320px; white-space: normal; border-radius: 10px;",
			},
			toolbox: {
				right: 0,
				top: 0,
				iconStyle: { borderColor: colours.soft },
				emphasis: { iconStyle: { borderColor: colours.text } },
				feature: {
					dataView: { readOnly: true, title: __("Data"), lang: [__("Data"), __("Close"), __("Refresh")] },
					restore: { title: __("Reset") },
					saveAsImage: { title: __("Save image"), backgroundColor: colours.surface, pixelRatio: 2 },
				},
			},
			...extra,
		};
	}

	/** @param {Palette} colours */
	function axisStyle(colours) {
		return {
			axisLine: { lineStyle: { color: colours.grid } },
			axisTick: { show: false },
			axisLabel: { color: colours.soft },
			splitLine: { lineStyle: { color: colours.grid } },
		};
	}

	/**
	 * @param {Palette} colours
	 * @param {Record<string, unknown>} [extra]
	 */
	function legend(colours, extra = {}) {
		return { top: 30, left: 0, right: 0, type: "scroll", textStyle: { color: colours.soft }, pageTextStyle: { color: colours.soft }, ...extra };
	}

	// The map's bands, brightest for the most cars (sequential blue: near zero recedes toward the surface).
	/**
	 * @param {Palette} colours
	 * @param {number} index
	 * @returns {string}
	 */
	function mapBand(colours, index) {
		const steps = [colours.seqHigh, "#86b6ef", "#3987e5", "#256abf", colours.seqLow];
		return /** @type {string} */ (steps[index]);
	}

	/**
	 * @param {string} title
	 * @param {string[][]} rows
	 * @param {string} [note]
	 * @returns {string}
	 */
	function tooltipRows(title, rows, note) {
		const lines = rows.map(([label, value]) => `${escapeHtml(label)}: <b>${escapeHtml(value)}</b>`);
		return `<b>${escapeHtml(title)}</b><br>${lines.join("<br>")}${note ? `<br><span style="opacity:.8">${escapeHtml(note)}</span>` : ""}`;
	}

	// --- the page ---------------------------------------------------------------------------------------------------

	class StatsPage {
		/**
		 * @param {HTMLElement} root
		 * @param {Stats} stats
		 * @param {SwatchData | null} swatches
		 * @param {World | null} world
		 */
		constructor(root, stats, swatches, world) {
			/** @type {HTMLElement} */
			this.root = root;
			/** @type {Stats} */
			this.stats = stats;
			/** @type {SwatchData | null} */
			this.swatches = swatches;
			/** @type {ReturnType<typeof palette>} */
			this.colours = palette(root);
			/** @type {Map<string, Chart>} */
			this.charts = new Map();
			// the latest click handler per chart (options are rebuilt on every filter)
			/** @type {Map<string, ((p: ChartParams) => void) | undefined>} */
			this.clicks = new Map();
			/** @type {string} */
			this.notice = "";
			/** @type {Filter} */
			this.filter = core.parseState(location.search);
			/** @type {TableState} */
			this.table = { facet: "paint", search: "", sort: null, descending: true };
			/** @type {boolean} */
			this.hasMap = Boolean(world && globals.topojson && globals.echarts);
			if (this.hasMap) {
				const countries = /** @type {Topojson} */ (globals.topojson).feature(/** @type {World} */ (world), /** @type {World} */ (world).objects.countries);
				// No car was built for Antarctica; leaving it out gives the inhabited world the room.
				countries.features = countries.features.filter((f) => f.properties?.name !== "Antarctica");
				/** @type {Echarts} */ (globals.echarts).registerMap(MAP_NAME, countries);
			}
		}

		start() {
			this.buildFilters();
			this.buildTable();
			this.buildOptionPicker();
			this.buildSearch();
			/** @type {FiltersForm} */ (this.root.querySelector(".vst-stats-filters")).hidden = false;
			/** @type {HTMLElement} */ (this.root.querySelector(".vst-stats-body")).hidden = false;
			/** @type {HTMLElement} */ (this.root.querySelector(".vst-stats-names")).textContent = core.nameSourcesText(this.stats);
			this.render();
			this.followSize();
			globalThis.addEventListener("popstate", () => {
				this.filter = core.parseState(location.search);
				this.syncFilters();
				this.render();
			});
		}

		// Keep every chart the size of its box. A chart's canvas takes its box's size when it is first drawn, and the box
		// can change after that without the window resizing: the host page's layout or fonts settle, a phone turns, a
		// section opens. Watching the boxes themselves (not only the window) stops a chart drawing at a stale width,
		// which ran its bars backwards over their labels and cut off their counts. A width change also redraws, since
		// label widths follow the page's width.
		followSize() {
			let timer = 0;
			let width = this.root.clientWidth;
			const settle = () => {
				clearTimeout(timer);
				timer = setTimeout(() => {
					this.charts.forEach((chart) => {
						chart.resize();
					});
					if (this.root.clientWidth !== width) {
						width = this.root.clientWidth;
						this.render();
					}
				}, RESIZE_DELAY_MS);
			};
			if (!globalThis.ResizeObserver) {
				globalThis.addEventListener("resize", settle);
				return;
			}
			const observer = new globalThis.ResizeObserver(settle);
			observer.observe(this.root);
			for (const plot of /** @type {NodeListOf<HTMLElement>} */ (this.root.querySelectorAll(".vst-chart-plot"))) observer.observe(plot);
		}

		/**
		 * @param {string} model
		 * @returns {string}
		 */
		modelColour(model) {
			return this.colours.series[core.modelSlot(model)] || this.colours.other;
		}

		/**
		 * @param {string} code
		 * @returns {string}
		 */
		paintColour(code) {
			const hex = this.swatches?.paint?.[code]?.hex;
			return /^#[0-9a-f]{6}$/i.test(hex || "") ? /** @type {string} */ (hex) : this.colours.other;
		}

		// What the makers after the first call a paint, where they call it something else: [maker, name].
		/**
		 * @param {SwatchInfo | null | undefined} swatch
		 * @returns {[string, string][]}
		 */
		otherNames(swatch) {
			const said = /** @type {Record<string, unknown>} */ (swatch || {});
			const names = Object.keys(this.swatches?.makers || {})
				.map((maker) => /** @type {[string, string]} */ ([maker, String(said[`${maker.toLowerCase()}_name`] || "")]))
				.filter(([, called]) => called);
			return names.slice(1).filter(([, called]) => called !== names[0]?.[1]);
		}

		// A breakdown dot's colour: the paint's or interior's swatch colour, or none when it has no known colour.
		/**
		 * @param {"paint" | "interior"} kind
		 * @param {string} code
		 * @returns {string | null}
		 */
		swatchColour(kind, code) {
			const hex = this.swatches?.[kind]?.[code]?.hex;
			return /^#[0-9a-f]{6}$/i.test(hex || "") ? /** @type {string} */ (hex) : null;
		}

		// --- filters ---

		buildFilters() {
			const form = /** @type {FiltersForm} */ (this.root.querySelector(".vst-stats-filters"));
			const models = /** @type {HTMLElement} */ (form.querySelector(".vst-stats-models"));
			for (const model of core.orderedModels(this.stats.models)) {
				const chip = element("label", "vst-stats-chip");
				const input = element("input");
				input.type = "checkbox";
				input.name = "model";
				input.value = model;
				const text = element("span", "", model);
				text.style.setProperty("--chip-colour", this.modelColour(model));
				chip.append(input, text);
				models.append(chip);
			}
			const markets = [...new Set(this.stats.regions.map((r) => r.market))].sort(
				(a, b) => MARKET_ORDER.indexOf(a) - MARKET_ORDER.indexOf(b),
			);
			const marketSelect = form.elements.market;
			for (const market of markets) marketSelect.append(new Option(market, market));
			const years = this.stats.years.filter((y) => /^[0-9]{4}$/.test(y)).sort();
			for (const name of /** @type {const} */ (["from", "to"])) {
				for (const year of years) form.elements[name].append(new Option(year, year));
			}
			this.fillRegions();
			this.syncFilters();
			form.addEventListener("change", (event) => {
				if (/** @type {HTMLSelectElement} */ (event.target).name === "market") this.fillRegions();
				this.readFilters();
			});
			form.addEventListener("reset", (event) => {
				event.preventDefault();
				this.setFilter(core.emptyFilter());
			});
			form.addEventListener("submit", (event) => event.preventDefault());
			if (typeof ResizeObserver === "function") new ResizeObserver(() => this.leaveRoomForFilters()).observe(form);
		}

		/** The filters stay at the top, over whatever a link leads to: as much room as they take now, one row or two. */
		leaveRoomForFilters() {
			const form = /** @type {FiltersForm} */ (this.root.querySelector(".vst-stats-filters"));
			this.root.style.setProperty("--vst-filter-room", `${form.offsetHeight + 24}px`);
		}

		fillRegions() {
			const form = /** @type {FiltersForm} */ (this.root.querySelector(".vst-stats-filters"));
			const select = form.elements.region;
			const market = form.elements.market.value;
			const current = select.value;
			select.replaceChildren(new Option(__("Every region"), ""));
			const names = this.stats.regions
				.filter((r) => !market || r.market === market)
				.map((r) => r.name)
				.sort((a, b) => a.localeCompare(b));
			for (const name of names) select.append(new Option(name, name));
			select.value = names.includes(current) ? current : "";
		}

		readFilters() {
			const form = /** @type {FiltersForm} */ (this.root.querySelector(".vst-stats-filters"));
			/** @param {"market" | "region" | "from" | "to"} name */
			const value = (name) => form.elements[name].value;
			this.setFilter({
				model: [.../** @type {NodeListOf<HTMLInputElement>} */ (form.querySelectorAll('input[name="model"]:checked'))].map((i) => i.value),
				market: value("market") ? [value("market")] : [],
				region: value("region") ? [value("region")] : [],
				from: value("from"),
				to: value("to"),
			});
		}

		/** @param {Filter} filter */
		setFilter(filter) {
			this.filter = filter;
			history.replaceState(null, "", `${location.pathname}${core.addressQuery(filter, this.search?.fields)}${location.hash}`);
			this.syncFilters();
			this.render();
			if (this.search?.active) this.runSearch(1);
		}

		syncFilters() {
			const form = /** @type {FiltersForm} */ (this.root.querySelector(".vst-stats-filters"));
			/** @type {NodeListOf<HTMLInputElement>} */ (form.querySelectorAll('input[name="model"]')).forEach((input) => {
				input.checked = this.filter.model.includes(input.value);
			});
			form.elements.market.value = this.filter.market[0] || "";
			this.fillRegions();
			form.elements.region.value = this.filter.region[0] || "";
			form.elements.from.value = this.filter.from;
			form.elements.to.value = this.filter.to;
			const extra = [...this.filter.market.slice(1), ...this.filter.region.slice(1)];
			/** @type {HTMLElement} */ (form.querySelector(".vst-stats-filter-note")).textContent = extra.length
				? __("Also filtered to: {0} (from the address).", [extra.join(", ")])
				: "";
		}

		/** @param {string} name */
		toggleRegion(name) {
			const region = this.filter.region.includes(name) ? [] : [name];
			this.setFilter({ ...this.filter, region });
		}

		// --- drawing ---

		render() {
			const summary = core.summary(this.stats, this.filter);
			this.renderTiles(summary);
			const empty = summary.total === 0;
			setStatus(this.root, empty ? MESSAGES.empty : this.notice, "notice");
			const draw = {
				regions: () => this.regionsChart(),
				map: () => this.mapChart(),
				markets: () => this.marketsChart(),
				regionYears: () => this.regionYearsChart(),
				years: () => this.yearsChart(),
				rarity: () => this.rarityChart(),
				months: () => this.monthsChart(),
				paints: () => this.codeBars("paint"),
				interiors: () => this.codeBars("interior"),
				paintYears: () => this.paintYearsChart(),
				transmissionYears: () => this.facetYearsChart("transmission"),
				colours: () => this.coloursChart(),
				lines: () => this.linesChart(),
				options: () => this.optionsChart(),
				option: () => this.optionChart(),
			};
			for (const [name, build] of Object.entries(draw)) {
				const figure = /** @type {HTMLElement | null} */ (this.root.querySelector(`[data-chart="${name}"]`));
				if (!figure) continue;
				const option = empty ? null : build();
				this.draw(figure, name, option);
			}
			this.renderTable();
		}

		/**
		 * @param {HTMLElement} figure
		 * @param {string} name
		 * @param {ChartOption | null} option
		 */
		draw(figure, name, option) {
			const plot = /** @type {HTMLElement} */ (figure.querySelector(".vst-chart-plot"));
			let chart = this.charts.get(name);
			if (!option) {
				chart?.dispose();
				this.charts.delete(name);
				plot.replaceChildren(element("p", "vst-chart-empty", MESSAGES.empty));
				return;
			}
			if (!chart) {
				plot.replaceChildren();
				chart = /** @type {Echarts} */ (globals.echarts).init(plot, null, { renderer: "canvas" });
				this.charts.set(name, chart);
				chart.on("click", (params) => this.clicks.get(name)?.(params));
			}
			const { onClick, ...rest } = option;
			this.clicks.set(name, onClick);
			chart.setOption(rest, { notMerge: true });
		}

		/** @param {Summary} summary */
		renderTiles(summary) {
			const list = /** @type {HTMLElement} */ (this.root.querySelector(".vst-stats-tiles"));
			list.replaceChildren();
			/**
			 * @param {string} value
			 * @param {string} label
			 * @param {string} [note]
			 */
			const tile = (value, label, note) => {
				const item = element("li");
				item.append(element("span", "vst-n", value));
				const caption = element("span", "vst-l", label);
				if (note) caption.append(" ", help(note));
				item.append(caption);
				list.append(item);
			};
			tile(core.formatNumber(summary.total), __("cars on record"));
			if (summary.firstYear)
				tile(
					summary.firstYear === summary.lastYear ? summary.firstYear : `${summary.firstYear}–${summary.lastYear}`,
					__("model years"),
				);
			tile(core.formatNumber(summary.regions), summary.regions === 1 ? __("region") : __("regions"), __("Markets and destinations the factory records name."));
			tile(core.formatNumber(summary.paints), __("paint codes"), __("A paint's earlier \"A\"-form codes count as the same paint."));
			tile(core.formatNumber(summary.interiors), __("interior codes"));
			if (summary.total) this.renderHighlights(tile);
		}

		/** @param {(value: string, label: string, note?: string) => void} tile */
		renderHighlights(tile) {
			const h = core.highlights(this.stats, this.filter);
			for (const g of h.generations) {
				tile(core.formatNumber(g.count), g.value.name, __("Split at the 1994 model year facelift (fixed headlamps)."));
			}
			if (h.commonestPaint) {
				const p = h.commonestPaint;
				tile(p.value.code, __("top paint: {0}, {1} cars", [this.paintName(p.value), core.formatNumber(p.count)]));
			}
			this.renderScarcest(h.scarcestPaints, tile);
			if (h.mostRegion) {
				tile(core.formatNumber(h.mostRegion.count), __("cars for {0}, the most of any region", [h.mostRegion.name]), h.mostRegion.note);
			}
			if (h.fewestRegion) {
				tile(core.formatNumber(h.fewestRegion.count), __("cars for {0}, the fewest", [h.fewestRegion.name]), h.fewestRegion.note);
			}
		}

		/**
		 * @param {CodedEntry[]} p
		 * @param {(value: string, label: string, note?: string) => void} tile
		 */
		renderScarcest(p, tile) {
			const [first] = p;
			if (!first) return;
			const names = p.slice(0, 3).map((e) => `${e.value.code} ${this.paintName(e.value)}`);
			const list = p.length > 3 ? __("{0} and {1} more", [names.join("; "), p.length - 3]) : names.join("; ");
			// [one car, several cars], each a whole sentence for the translators.
			const labels =
				p.length > 1
					? [__("car in the scarcest paints: {0}", [list]), __("cars in the scarcest paints: {0}", [list])]
					: [__("car in the scarcest paint: {0}", [list]), __("cars in the scarcest paint: {0}", [list])];
			tile(core.formatNumber(first.count), labels[first.count === 1 ? 0 : 1] ?? "");
		}

		// A category axis label's width: its full width on a wide screen, a third of the page on a phone.
		/**
		 * @param {number} widest
		 * @returns {number}
		 */
		labelWidth(widest) {
			return Math.min(widest, Math.round(this.root.clientWidth / 3));
		}

		/**
		 * @param {AnyValue} value
		 * @returns {string}
		 */
		paintName(value) {
			return value.name && value.name !== MISSING ? value.name : NO_NAME;
		}

		/** @returns {ChartOption} */
		regionsChart() {
			const regions = core.regionTotals(this.stats, this.filter);
			const total = regions.reduce((n, r) => n + r.count, 0);
			const c = this.colours;
			const selected = new Set(this.filter.region);
			return baseOption(c, {
				grid: { left: 24, right: 56, top: 36, bottom: 8, containLabel: true },
				tooltip: {
					...baseOption(c).tooltip,
					trigger: "item",
					formatter: (p) => {
						const r = /** @type {RegionTotal} */ (regions[regions.length - 1 - p.dataIndex]);
						return tooltipRows(r.name, [[CARS, core.formatNumber(r.count)], [SHARE, core.percent(r.count, total)], [__("Market"), r.market]], `${r.note} ${selected.has(r.name) ? __("Click to clear the filter.") : __("Click to filter to this region.")}`);
					},
				},
				xAxis: { type: "value", ...axisStyle(c), axisLabel: { show: false }, splitLine: { show: false } },
				yAxis: { type: "category", data: [...regions].reverse().map((r) => r.name), ...axisStyle(c), axisLabel: { color: c.text, width: this.labelWidth(190), overflow: "truncate" } },
				series: [
					{
						type: "bar",
						barMaxWidth: 16,
						showBackground: true,
						backgroundStyle: { color: c.grid, borderRadius: 4 },
						itemStyle: { borderRadius: [0, 4, 4, 0] },
						label: { show: true, position: "right", color: c.text, formatter: (p) => core.formatNumber(p.value) },
						data: [...regions].reverse().map((r) => ({
							value: r.count,
							itemStyle: { color: selected.size && !selected.has(r.name) ? c.other : c.series[0] },
						})),
					},
				],
				onClick: (p) => this.toggleRegion(/** @type {RegionTotal} */ ([...regions].reverse()[p.dataIndex]).name),
			});
		}

		/** @returns {ChartOption | null} */
		mapChart() {
			const figure = /** @type {HTMLElement} */ (this.root.querySelector('[data-chart="map"]'));
			const note = /** @type {HTMLElement} */ (figure.querySelector(".vst-chart-unmapped"));
			if (!this.hasMap) {
				note.hidden = false;
				note.textContent = __("The map couldn't load; the regions chart has the same numbers.");
				return null;
			}
			const regions = core.regionTotals(this.stats, this.filter);
			const { countries, unmapped } = core.countryTotals(regions);
			note.hidden = !unmapped.length;
			note.textContent = unmapped.length
				? __("Not on the map: {0}.", [unmapped.map((r) => `${r.name} (${core.formatNumber(r.count)})`).join(", ")])
				: "";
			/** @type {Map<string, RegionTotal[]>} */
			const byCountry = new Map();
			for (const r of regions) if (r.country) byCountry.set(r.country, [...(byCountry.get(r.country) || []), r]);
			const c = this.colours;
			return baseOption(c, {
				tooltip: {
					...baseOption(c).tooltip,
					trigger: "item",
					formatter: (p) => {
						const parts = byCountry.get(p.name);
						if (!parts) return tooltipRows(p.name, [[CARS, __("none on record")]]);
						return tooltipRows(p.name, parts.map((r) => [r.name, core.formatNumber(r.count)]));
					},
				},
				visualMap: {
					type: "piecewise",
					pieces: MAP_BANDS.map((band, i) => ({ ...band, color: mapBand(c, i) })),
					left: 0,
					bottom: 0,
					itemWidth: 14,
					itemHeight: 10,
					textStyle: { color: c.soft },
				},
				series: [
					{
						type: "map",
						map: MAP_NAME,
						roam: true,
						layoutCenter: ["50%", "50%"],
						layoutSize: "112%",
						scaleLimit: { min: 0.8, max: 12 },
						itemStyle: { areaColor: "#1a2350", borderColor: c.surface, borderWidth: 0.5 },
						emphasis: { label: { show: false }, itemStyle: { areaColor: c.series[1] } },
						select: { disabled: true },
						data: [...countries].map(([name, value]) => ({ name, value })),
					},
				],
			});
		}

		/** @returns {ChartOption} */
		marketsChart() {
			const tree = core.marketTree(this.stats, this.filter);
			const c = this.colours;
			const ring = ["#2b3a7a", "#34478f"];
			/**
			 * @param {TreeNode[]} nodes
			 * @param {number} depth
			 * @returns {Record<string, unknown>[]}
			 */
			const paint = (nodes, depth) =>
				nodes.map((n) => ({
					...n,
					itemStyle: { color: n.model ? this.modelColour(n.model) : ring[depth % ring.length], borderColor: c.surface, borderWidth: 2 },
					children: n.children ? paint(n.children, depth + 1) : undefined,
				}));
			return baseOption(c, {
				tooltip: {
					...baseOption(c).tooltip,
					trigger: "item",
					formatter: (p) => tooltipRows(p.treePathInfo.slice(1).map((t) => t.name).join(" › "), [[CARS, core.formatNumber(p.value)]]),
				},
				series: [
					{
						type: "sunburst",
						radius: ["12%", "92%"],
						center: ["50%", "54%"],
						sort: null,
						nodeClick: "rootToNode",
						label: { color: c.text, minAngle: 12, overflow: "truncate", width: 90 },
						levels: [{}, { label: { rotate: 0 } }, { label: { rotate: "tangential" } }, { label: { show: false } }],
						data: paint(tree, 0),
					},
				],
			});
		}

		/**
		 * @param {string[]} years
		 * @param {{key: string, data: number[]}[]} series
		 * @param {(key: string) => string} colourOf
		 * @param {Partial<ChartOption>} [extra]
		 * @returns {ChartOption}
		 */
		lineChart(years, series, colourOf, extra = {}) {
			const c = this.colours;
			return baseOption(c, {
				legend: legend(c),
				grid: { left: 8, right: 24, top: 72, bottom: 8, containLabel: true },
				tooltip: { ...baseOption(c).tooltip, trigger: "axis", valueFormatter: (v) => core.formatNumber(v) },
				xAxis: { type: "category", data: years, boundaryGap: false, ...axisStyle(c), splitLine: { show: false } },
				yAxis: { type: "value", ...axisStyle(c) },
				series: series.map((s) => ({
					name: s.key,
					type: "line",
					data: s.data,
					symbolSize: 8,
					lineStyle: { width: 2 },
					itemStyle: { color: colourOf(s.key), borderColor: c.surface, borderWidth: 2 },
					emphasis: { focus: "series" },
				})),
				...extra,
			});
		}

		/** @returns {ChartOption} */
		yearsChart() {
			const { years, series } = core.modelsByYear(this.stats, this.filter);
			const option = this.lineChart(years, series, (m) => this.modelColour(m));
			option.toolbox.feature.magicType = { type: ["line", "bar", "stack"], title: { line: __("Lines"), bar: __("Bars"), stack: __("Stack") } };
			return option;
		}

		/** @returns {ChartOption} */
		regionYearsChart() {
			const { years, series, slots } = core.regionsByYear(this.stats, this.filter, TOP_REGIONS);
			return this.lineChart(years, series, (key) => (slots.has(key) ? /** @type {string} */ (this.colours.series[/** @type {number} */ (slots.get(key))]) : this.colours.other));
		}

		/** @returns {ChartOption | null} */
		monthsChart() {
			const { months, series } = core.monthsByModel(this.stats, this.filter);
			if (!months.length) return null;
			const option = this.lineChart(months, series, (m) => this.modelColour(m), {
				dataZoom: [
					{ type: "inside", start: 0, end: 100 },
					{ type: "slider", height: 22, bottom: 4, borderColor: this.colours.grid, textStyle: { color: this.colours.soft } },
				],
			});
			option.grid = { ...option.grid, bottom: 40 };
			option.series = /** @type {SeriesOption[]} */ (option.series).map((s) => ({ ...s, symbol: "none", stack: "cars", areaStyle: { opacity: 0.35 } }));
			option.toolbox.feature.dataZoom = { title: { zoom: __("Zoom"), back: __("Undo zoom") } };
			return option;
		}

		/** @returns {ChartOption} */
		rarityChart() {
			const tiers = core.rarityTotals(this.stats, this.filter);
			const total = tiers.reduce((n, t) => n + t.count, 0);
			const c = this.colours;
			const ramp = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95"]; // ordinal: rarest brightest
			// Horizontal bars, rarest on top: nine tier names never fit side by side under a phone-width axis.
			const rows = [...tiers].reverse();
			return baseOption(c, {
				grid: { left: 24, right: 64, top: 36, bottom: 8, containLabel: true },
				tooltip: {
					...baseOption(c).tooltip,
					trigger: "item",
					formatter: (p) => tooltipRows(/** @type {RarityEntry} */ (rows[p.dataIndex]).value.name, [[CARS, core.formatNumber(p.value)], [SHARE, core.percent(p.value, total)]], RARITY_NOTE),
				},
				xAxis: { type: "value", ...axisStyle(c), axisLabel: { show: false }, splitLine: { show: false } },
				yAxis: { type: "category", data: rows.map((t) => t.value.name), ...axisStyle(c), axisLabel: { color: c.text, interval: 0, width: this.labelWidth(140), overflow: "truncate" } },
				series: [
					{
						type: "bar",
						barMaxWidth: 16,
						itemStyle: { borderRadius: [0, 4, 4, 0] },
						label: { show: true, position: "right", color: c.text, formatter: (p) => core.formatNumber(p.value) },
						data: rows.map((t) => ({ value: t.count, itemStyle: { color: ramp[t.value.order] || c.other } })),
					},
				],
			});
		}

		/**
		 * @param {"paint" | "interior"} facet
		 * @returns {ChartOption}
		 */
		codeBars(facet) {
			const entries = core.facetTotals(this.stats, facet, this.filter).slice(0, TOP_BARS).reverse();
			const total = core.facetTotals(this.stats, facet, this.filter).reduce((n, e) => n + e.count, 0);
			const c = this.colours;
			/** @param {{code?: string, name?: string}} v */
			const name = (v) => (v.code ? `${v.code} ${v.name === MISSING ? "" : v.name}`.trim() : v.name);
			/** @param {{code?: string, name?: string}} v */
			const noteOf = (v) => (!v.code ? NOT_RECORDED_NOTES[facet] : v.name === MISSING ? NO_NAME_NOTE : "") + (codeHref(facet, v.code) ? ` ${__("Click for this code's page.")}` : "");
			return baseOption(c, {
				grid: { left: 24, right: 56, top: 36, bottom: 8, containLabel: true },
				tooltip: {
					...baseOption(c).tooltip,
					trigger: "item",
					formatter: (p) => {
						const e = /** @type {CodedEntry} */ (entries[p.dataIndex]);
						const swatch = facet === "paint" ? this.swatches?.paint?.[e.value.code] : null;
						const rows = [[CARS, core.formatNumber(e.count)], [SHARE, core.percent(e.count, total)]];
						if (swatch?.finish) rows.push([__("Finish"), swatch.finish]);
						for (const [maker, called] of this.otherNames(swatch)) rows.push([__("{0}'s name", [maker]), called]);
						return tooltipRows(/** @type {string} */ (name(e.value)), rows, /** @type {string} */ (noteOf(e.value)).trim());
					},
				},
				xAxis: { type: "value", ...axisStyle(c), axisLabel: { show: false }, splitLine: { show: false } },
				yAxis: { type: "category", data: entries.map((e) => name(e.value)), ...axisStyle(c), axisLabel: { color: c.text, width: this.labelWidth(200), overflow: "truncate", interval: 0 } },
				series: [
					{
						type: "bar",
						barMaxWidth: 14,
						showBackground: true,
						backgroundStyle: { color: c.grid, borderRadius: 4 },
						itemStyle: { borderRadius: [0, 4, 4, 0] },
						label: { show: true, position: "right", color: c.text, formatter: (p) => core.formatNumber(p.value) },
						data: entries.map((e) => ({
							value: e.count,
							itemStyle:
								facet === "paint" && e.value.code
									? { color: this.paintColour(e.value.code), borderColor: PAINT_EDGE, borderWidth: 1 }
									: { color: e.value.code ? c.series[0] : c.other },
						})),
					},
				],
				onClick: (p) => {
					const href = codeHref(facet, entries[p.dataIndex]?.value.code);
					if (href) location.assign(href);
				},
			});
		}

		/**
		 * @param {{years: string[], series: {key: number, value: AnyValue, data: number[], share: number[]}[]}} result
		 * @param {(s: {key: number, value: AnyValue}) => string} colourOf
		 * @param {(s: {key: number, value: AnyValue}) => string | undefined} nameOf
		 * @param {boolean} percent
		 * @returns {ChartOption}
		 */
		stackedYears(result, colourOf, nameOf, percent) {
			const c = this.colours;
			return baseOption(c, {
				legend: legend(c),
				grid: { left: 8, right: 24, top: 72, bottom: 8, containLabel: true },
				tooltip: {
					...baseOption(c).tooltip,
					trigger: "axis",
					axisPointer: { type: "shadow" },
					valueFormatter: (v) => (percent ? `${Number(v).toFixed(1)}%` : core.formatNumber(v)),
				},
				xAxis: { type: "category", data: result.years, ...axisStyle(c), splitLine: { show: false } },
				yAxis: { type: "value", max: percent ? 100 : undefined, ...axisStyle(c), axisLabel: { color: c.soft, formatter: percent ? "{value}%" : undefined } },
				series: result.series.map((s) => ({
					name: nameOf(s),
					type: "bar",
					stack: "share",
					barMaxWidth: 36,
					data: percent ? s.share.map((v) => Math.round(v * 10) / 10) : s.data,
					itemStyle: { color: colourOf(s), borderColor: percent ? PAINT_EDGE : c.surface, borderWidth: 1 },
					emphasis: { focus: "series" },
				})),
			});
		}

		/** @returns {ChartOption} */
		paintYearsChart() {
			const result = core.facetShareByYear(this.stats, "paint", this.filter, TOP_PAINT_SHARE);
			return this.stackedYears(
				result,
				(s) => (s.key === -1 || !s.value.code ? this.colours.other : this.paintColour(s.value.code)),
				(s) => (s.value.code ? `${s.value.code} ${s.value.name === MISSING ? "" : s.value.name}`.trim() : s.value.name),
				true,
			);
		}

		/**
		 * @param {"transmission"} facet
		 * @returns {ChartOption}
		 */
		facetYearsChart(facet) {
			const result = core.facetShareByYear(this.stats, facet, this.filter, TOP_REGIONS);
			const names = this.stats.facets[facet].values.map((v) => v.name).sort();
			return this.stackedYears(
				result,
				(s) => (s.key === -1 || s.value.name === "Not recorded" ? this.colours.other : /** @type {string} */ (this.colours.series[names.indexOf(/** @type {string} */ (s.value.name)) % 8])),
				(s) => s.value.name,
				false,
			);
		}

		/** @returns {ChartOption | null} */
		coloursChart() {
			const m = core.colourMatrix(this.stats, this.filter, TOP_PAIR_PAINTS, TOP_PAIR_INTERIORS);
			if (!m.cells.length) return null;
			const c = this.colours;
			const names = this.stats.facets.paint.values;
			/** @param {string} code */
			const paintName = (code) => names.find((v) => v.code === code)?.name;
			/** @param {string} code */
			const interiorName = (code) => this.stats.facets.interior.values.find((v) => v.code === code)?.name;
			/**
			 * @param {string} code
			 * @param {string | undefined} name
			 */
			const label = (code, name) => (name && name !== MISSING ? `${code} ${name}` : code);
			return baseOption(c, {
				grid: { left: 8, right: 16, top: 44, bottom: 64, containLabel: true },
				tooltip: {
					...baseOption(c).tooltip,
					trigger: "item",
					formatter: (p) => {
						const [x, y, n] = /** @type {[number, number, number]} */ (p.data);
						const paint = label(/** @type {string} */ (m.paints[x]), paintName(/** @type {string} */ (m.paints[x])));
						const interior = label(/** @type {string} */ (m.interiors[y]), interiorName(/** @type {string} */ (m.interiors[y])));
						return tooltipRows(__("{0} with {1}", [paint, interior]), [[CARS, core.formatNumber(n)]]);
					},
				},
				xAxis: { type: "category", data: m.paints, ...axisStyle(c), axisLabel: { color: c.text, interval: 0, rotate: 45 }, splitArea: { show: false } },
				yAxis: { type: "category", data: m.interiors, ...axisStyle(c), axisLabel: { color: c.text } },
				visualMap: { min: 0, max: m.max, orient: "horizontal", left: "center", bottom: 0, calculable: true, textStyle: { color: c.soft }, inRange: { color: [c.seqLow, c.seqHigh] } },
				series: [{ type: "heatmap", data: m.cells, itemStyle: { borderColor: c.surface, borderWidth: 2, borderRadius: 3 }, emphasis: { itemStyle: { borderColor: c.text } } }],
			});
		}

		/** @returns {ChartOption} */
		linesChart() {
			const entries = core.facetTotals(this.stats, "line", this.filter).slice(0, TOP_LINES).reverse();
			const c = this.colours;
			/** @param {string} name */
			const modelOf = (name) => core.MODEL_ORDER.find((m) => name.includes(m)) || core.OTHER;
			return baseOption(c, {
				grid: { left: 24, right: 56, top: 36, bottom: 8, containLabel: true },
				tooltip: { ...baseOption(c).tooltip, trigger: "item", formatter: (p) => tooltipRows(/** @type {NamedEntry} */ (entries[p.dataIndex]).value.name, [[CARS, core.formatNumber(p.value)]]) },
				xAxis: { type: "value", ...axisStyle(c), axisLabel: { show: false }, splitLine: { show: false } },
				yAxis: { type: "category", data: entries.map((e) => e.value.name), ...axisStyle(c), axisLabel: { color: c.text, width: this.labelWidth(260), overflow: "truncate", interval: 0 } },
				series: [
					{
						type: "bar",
						barMaxWidth: 14,
						itemStyle: { borderRadius: [0, 4, 4, 0] },
						label: { show: true, position: "right", color: c.text, formatter: (p) => core.formatNumber(p.value) },
						data: entries.map((e) => ({ value: e.count, itemStyle: { color: this.modelColour(modelOf(e.value.name)) } })),
					},
				],
			});
		}

		/** @returns {ChartOption | null} */
		optionsChart() {
			const m = core.optionsByRegion(this.stats, this.filter, TOP_OPTIONS);
			if (!m.cells.length) return null;
			const c = this.colours;
			/** @param {CodedEntry} e */
			const itemLabel = (e) => `${e.value.code} ${e.value.name === MISSING ? "" : e.value.name}`.trim();
			return baseOption(c, {
				grid: { left: 8, right: 16, top: 44, bottom: 64, containLabel: true },
				tooltip: {
					...baseOption(c).tooltip,
					trigger: "item",
					formatter: (p) => {
						const [x, y, share, n] = /** @type {[number, number, number, number]} */ (p.data);
						const region = /** @type {{index: number, name: string, of: number}} */ (m.regions[y]);
						return tooltipRows(`${itemLabel(/** @type {CodedEntry} */ (m.items[x]))} · ${region.name}`, [[SHARE, `${share}%`], [CARS, __("{0} of {1}", [core.formatNumber(n), core.formatNumber(region.of)])]]);
					},
				},
				xAxis: { type: "category", data: m.items.map((e) => e.value.code), ...axisStyle(c), axisLabel: { color: c.text, interval: 0, rotate: 60 } },
				yAxis: { type: "category", data: m.regions.map((r) => r.name), ...axisStyle(c), axisLabel: { color: c.text, width: this.labelWidth(180), overflow: "truncate" } },
				visualMap: { seriesIndex: 0, min: 0, max: 100, orient: "horizontal", left: "center", bottom: 0, calculable: true, text: ["100%", "0%"], textStyle: { color: c.soft }, inRange: { color: [c.seqLow, c.seqHigh] } },
				// Cars with the item on the blue scale; no car with it, a recessive empty cell (still hoverable: "0 of N").
				series: [
					{ type: "heatmap", data: m.cells.filter((cell) => cell[3]), itemStyle: { borderColor: c.surface, borderWidth: 2, borderRadius: 3 }, emphasis: { itemStyle: { borderColor: c.text } } },
					{ type: "heatmap", data: m.cells.filter((cell) => !cell[3]), itemStyle: { color: c.grid, borderColor: c.surface, borderWidth: 2, borderRadius: 3 }, emphasis: { itemStyle: { borderColor: c.text } } },
				],
				onClick: (p) => this.pickOption(/** @type {CodedEntry} */ (m.items[/** @type {[number]} */ (p.data)[0]]).index),
			});
		}

		buildOptionPicker() {
			const select = /** @type {HTMLSelectElement | null} */ (this.root.querySelector('select[name="option"]'));
			if (!select) return;
			const items = core.facetTotals(this.stats, "options", core.emptyFilter());
			/** @param {{code: string, name: string}} v */
			const label = (v) => `${v.code} ${v.name === MISSING ? __("(no text on file)") : v.name}`;
			items
				.slice()
				.sort((a, b) => label(a.value).localeCompare(label(b.value)))
				.forEach((e) => {
					select.append(new Option(label(e.value), String(e.index)));
				});
			const seats = items.find((e) => /SEAT HEATER|HEATED SEAT/i.test(e.value.name));
			select.value = String((seats || items[0])?.index ?? "");
			select.addEventListener("change", () => this.draw(/** @type {HTMLElement} */ (this.root.querySelector('[data-chart="option"]')), "option", this.optionChart()));
			const note = /** @type {HTMLElement | null} */ (this.root.querySelector(".vst-stats-options-note"));
			if (note) note.append(" ", help(OPTIONS_NOTE));
		}

		/** @param {number} index */
		pickOption(index) {
			const select = /** @type {HTMLSelectElement | null} */ (this.root.querySelector('select[name="option"]'));
			if (!select) return;
			select.value = String(index);
			select.dispatchEvent(new Event("change"));
			select.focus();
		}

		/** @returns {ChartOption | null} */
		optionChart() {
			const select = /** @type {HTMLSelectElement | null} */ (this.root.querySelector('select[name="option"]'));
			if (!select?.value) return null;
			const rows = core.itemByRegion(this.stats, this.filter, Number(select.value));
			if (!rows.length) return null;
			const c = this.colours;
			const reversed = [...rows].reverse();
			return baseOption(c, {
				grid: { left: 24, right: 64, top: 36, bottom: 8, containLabel: true },
				tooltip: {
					...baseOption(c).tooltip,
					trigger: "item",
					formatter: (p) => {
						const r = /** @type {{name: string, of: number, count: number}} */ (reversed[p.dataIndex]);
						return tooltipRows(r.name, [[SHARE, `${p.value}%`], [CARS, __("{0} of {1}", [core.formatNumber(r.count), core.formatNumber(r.of)])]]);
					},
				},
				xAxis: { type: "value", max: 100, ...axisStyle(c), axisLabel: { color: c.soft, formatter: "{value}%" } },
				yAxis: { type: "category", data: reversed.map((r) => r.name), ...axisStyle(c), axisLabel: { color: c.text, width: this.labelWidth(190), overflow: "truncate" } },
				series: [
					{
						type: "bar",
						barMaxWidth: 16,
						showBackground: true,
						backgroundStyle: { color: c.grid, borderRadius: 4 },
						itemStyle: { color: c.series[0], borderRadius: [0, 4, 4, 0] },
						label: { show: true, position: "right", color: c.text, formatter: (p) => `${p.value}%` },
						data: reversed.map((r) => Math.round((1000 * r.count) / r.of) / 10),
					},
				],
			});
		}

		// --- car search ---

		buildSearch() {
			const section = /** @type {HTMLElement | null} */ (this.root.querySelector(".vst-stats-search"));
			if (!section) return;
			this.search = /** @type {SearchState} */ ({ active: false, page: 1, cars: [], section, fields: core.parseSearch(location.search) });
			const form = /** @type {SearchFormElement} */ (section.querySelector(".vst-stats-search-form"));
			this.fillSearchForm(/** @type {SearchState} */ (this.search).fields);
			form.addEventListener("submit", (event) => {
				event.preventDefault();
				this.runSearch(1);
			});
			for (const name of /** @type {const} */ (["sort", "desc"]))
				form.elements[name].addEventListener("change", () => {
					if (/** @type {SearchState} */ (this.search).active) this.runSearch(1);
				});
			// A linked search (the story's spec twins and build-date neighbours, a shared address) runs on arrival.
			if (core.hasSearch(/** @type {SearchState} */ (this.search).fields)) {
				this.runSearch(1);
				if (location.hash === "#find") {
					this.leaveRoomForFilters();
					section.scrollIntoView();
				}
			}
			/** @type {HTMLElement} */ (section.querySelector('[data-page="prev"]')).addEventListener("click", () => this.runSearch(/** @type {SearchState} */ (this.search).page - 1));
			/** @type {HTMLElement} */ (section.querySelector('[data-page="next"]')).addEventListener("click", () => this.runSearch(/** @type {SearchState} */ (this.search).page + 1));
			/** @type {HTMLButtonElement} */ (section.querySelector(".vst-stats-search-csv")).addEventListener("click", () => {
				const rows = /** @type {SearchState} */ (this.search).cars.map((car) => core.carCells(car));
				const blob = new Blob([`\ufeff${core.toCsv([...core.SEARCH_COLUMNS], rows)}`], { type: "text/csv;charset=utf-8" });
				const link = element("a");
				link.href = URL.createObjectURL(blob);
				link.download = `${platform.key || "storyteller"}-cars-search-page-${/** @type {SearchState} */ (this.search).page}.csv`;
				document.body.append(link);
				link.click();
				link.remove();
				setTimeout(() => URL.revokeObjectURL(link.href), 0);
			});
		}

		/** @param {SearchFields} fields */
		fillSearchForm(fields) {
			const form = /** @type {SearchFormElement} */ (/** @type {SearchState} */ (this.search).section.querySelector(".vst-stats-search-form"));
			for (const name of core.SEARCH_FIELDS) form.elements[name].value = fields[name] || "";
			form.elements.missing.checked = Boolean(fields.missing);
			form.elements.desc.checked = Boolean(fields.desc);
			/** @type {SearchState} */ (this.search).exact = Boolean(fields.exact);
			this.showNarrowed(fields);
		}

		/** @returns {SearchForm} */
		searchFields() {
			const form = /** @type {SearchFormElement} */ (/** @type {SearchState} */ (this.search).section.querySelector(".vst-stats-search-form"));
			const fields = /** @type {SearchForm} */ (/** @type {unknown} */ (Object.fromEntries(core.SEARCH_FIELDS.map((n) => [n, form.elements[n].value.trim()]))));
			fields.missing = form.elements.missing.checked;
			fields.desc = form.elements.desc.checked;
			fields.exact = Boolean(/** @type {SearchState} */ (this.search).exact && fields.paint);
			return fields;
		}

		// The filters a link set that have no box in the form (model line, build period), each removable.
		/** @param {SearchFields} fields */
		showNarrowed(fields) {
			const holder = /** @type {HTMLElement} */ (/** @type {SearchState} */ (this.search).section.querySelector(".vst-stats-search-narrowed"));
			/** @type {HTMLButtonElement[]} */
			const chips = [];
			/**
			 * @param {string} text
			 * @param {SearchFieldName[]} clear
			 * @param {() => void} [also]
			 */
			const chip = (text, clear, also = () => {}) => {
				const button = element("button", "vst-stats-chip vst-stats-narrowed-chip", `${text}\u00a0✕`);
				button.type = "button";
				button.setAttribute("aria-label", __("Remove: {0}", [text]));
				button.addEventListener("click", () => {
					const form = /** @type {SearchFormElement} */ (/** @type {SearchState} */ (this.search).section.querySelector(".vst-stats-search-form"));
					clear.forEach((name) => {
						form.elements[name].value = "";
					});
					also();
					this.runSearch(1);
				});
				chips.push(button);
			};
			if (fields.line) chip(__("Model line {0}", [this.lineName(fields.line)]), ["line"]);
			if (fields.series) chip(core.SERIES_NAMES[fields.series] || fields.series, ["series"]);
			if (fields.exact && fields.paint) chip(__("Paint code {0} only, not its other codes", [fields.paint]), [], () => {
				/** @type {SearchState} */ (this.search).exact = false;
			});
			if (fields.built_from || fields.built_to) chip(builtText(fields.built_from || "", fields.built_to || ""), ["built_from", "built_to"]);
			holder.replaceChildren(...chips);
			holder.hidden = !chips.length;
		}

		// A model line's name, from the results (each car carries its line's code and name), else its code.
		/**
		 * @param {string} code
		 * @returns {string}
		 */
		lineName(code) {
			const car = (/** @type {SearchState} */ (this.search).cars || []).find((c) => c.line_code === code);
			return car?.line ? `${car.line} (${code})` : code;
		}

		/**
		 * @param {number} page
		 * @returns {Promise<void>}
		 */
		async runSearch(page) {
			const { section } = /** @type {SearchState} */ (this.search);
			const fields = this.searchFields();
			/** @type {SearchState} */ (this.search).fields = fields;
			this.showNarrowed(fields);
			history.replaceState(null, "", `${location.pathname}${core.addressQuery(this.filter, fields)}${location.hash}`);
			const status = /** @type {HTMLElement} */ (section.querySelector(".vst-stats-search-status"));
			const query = core.searchParams(this.filter, fields, page);
			/** @type {SearchState} */ (this.search).active = true;
			status.textContent = MESSAGES.busy;
			/** @type {StatsSearchReply | undefined} */
			let body;
			try {
				body = /** @type {{message?: StatsSearchReply}} */ (await fetchJson(core.asked(`${this.root.dataset.searchEndpoint}?${query}`))).message;
			} catch (error) {
				this.showNoResults(/** @type {{status?: number}} */ (error).status === HTTP_TOO_MANY_REQUESTS ? MESSAGES.limited : MESSAGES.failed);
				return;
			}
			if (body?.status !== "found") {
				this.showNoResults(body?.message || MESSAGES.failed);
				return;
			}
			this.showResults(body.cars, body.total, body.page, body.pages, body.truncated, body.missing || [], body.missing_total || 0);
			this.showBreakdown(body.breakdown || {}, body.total);
			this.showNarrowed(fields); // now the results can name the model line
			const exportLink = /** @type {HTMLAnchorElement} */ (section.querySelector(".vst-stats-search-export"));
			exportLink.href = core.exportHref(/** @type {string} */ (this.root.dataset.exportEndpoint), this.filter, fields);
			exportLink.hidden = !body.total;
		}

		// A search that failed or was refused: why, and nothing left of the search before it.
		/** @param {string} why */
		showNoResults(why) {
			const { section } = /** @type {SearchState} */ (this.search);
			this.showResults([], 0, 1, 1, false, [], 0);
			this.showBreakdown({}, 0);
			/** @type {HTMLElement} */ (section.querySelector(".vst-stats-search-export")).hidden = true;
			/** @type {HTMLElement} */ (section.querySelector(".vst-stats-search-status")).textContent = why;
		}

		// How the matching cars split: a short bar list per facet; a click narrows the search to that value.
		/**
		 * @param {Record<string, ShareRow[]>} breakdown
		 * @param {number} total
		 */
		showBreakdown(breakdown, total) {
			const holder = /** @type {HTMLElement} */ (/** @type {SearchState} */ (this.search).section.querySelector(".vst-stats-breakdown"));
			/** @type {HTMLElement[]} */
			const panels = [];
			for (const [facet, title] of Object.entries(core.BREAKDOWN_TITLES)) {
				const shares = breakdown[facet] || [];
				if (shares.length < 2) continue; // one value says nothing the search didn't
				const panel = element("section", "vst-stats-breakdown-panel");
				panel.append(element("h4", "vst-stats-breakdown-h", title));
				const list = element("ol", "vst-stats-breakdown-list");
				list.append(...shares.map((share) => this.breakdownItem(facet, share)));
				panel.append(list);
				panels.push(panel);
			}
			holder.replaceChildren(...panels);
			holder.hidden = !panels.length || !total;
		}

		/**
		 * @param {string} facet
		 * @param {ShareRow} share
		 * @returns {HTMLLIElement}
		 */
		breakdownItem(facet, share) {
			const item = element("li", "vst-stats-breakdown-item");
			const bar = element("span", "vst-stats-breakdown-bar");
			bar.style.setProperty("--share", `${share.percent}%`);
			bar.setAttribute("aria-hidden", "true");
			const count = element("span", "vst-stats-breakdown-count", `${core.formatNumber(share.count)} · ${share.percent}%`);
			item.append(this.breakdownLabel(facet, share), bar, count);
			return item;
		}

		// A breakdown value's name, with its colour; a button when the search can narrow to it.
		/**
		 * @param {string} facet
		 * @param {ShareRow} share
		 * @returns {HTMLElement}
		 */
		breakdownLabel(facet, share) {
			const narrowed = core.narrowBy(facet, share, /** @type {SearchState} */ (this.search).fields);
			const label = element(narrowed ? "button" : "span", "vst-stats-breakdown-label");
			const colour = facet === "paint" || facet === "interior" ? this.swatchColour(facet, /** @type {string} */ (share.code)) : null;
			if (colour) {
				const dot = element("span", "vst-stats-breakdown-dot");
				dot.style.background = colour;
				dot.setAttribute("aria-hidden", "true");
				label.append(dot);
			}
			label.append(document.createTextNode(core.shareLabel(share)));
			label.title = core.shareLabel(share);
			if (narrowed) {
				/** @type {HTMLButtonElement} */ (label).type = "button";
				label.title = __("{0}: narrow the search to these cars", [core.shareLabel(share)]);
				label.addEventListener("click", () => {
					this.fillSearchForm(narrowed);
					this.runSearch(1);
				});
			}
			return label;
		}

		/**
		 * @param {FoundCar[]} cars
		 * @param {number} total
		 * @param {number} page
		 * @param {number} pages
		 * @param {boolean} truncated
		 * @param {MissingEntry[]} [missing]
		 * @param {number} [missingTotal]
		 */
		showResults(cars, total, page, pages, truncated, missing = [], missingTotal = 0) {
			const { section } = /** @type {SearchState} */ (this.search);
			/** @type {SearchState} */ (this.search).cars = cars;
			/** @type {SearchState} */ (this.search).page = page;
			const status = /** @type {HTMLElement} */ (section.querySelector(".vst-stats-search-status"));
			status.textContent = resultsText(total, truncated, missing.length, missingTotal);
			const table = /** @type {HTMLElement} */ (section.querySelector(".vst-stats-results"));
			const head = element("tr");
			for (const title of core.SEARCH_COLUMNS) {
				const th = element("th", "", title);
				th.scope = "col";
				head.append(th);
			}
			/** @type {HTMLElement} */ (table.querySelector("thead")).replaceChildren(head);
			/** @type {HTMLElement} */ (table.querySelector("tbody")).replaceChildren(
				...cars.map(carRow),
				...missing.map(missingRow),
			);
			/** @type {HTMLElement} */ (section.querySelector(".vst-stats-table-wrap")).hidden = !cars.length && !missing.length;
			/** @type {HTMLButtonElement} */ (section.querySelector(".vst-stats-search-csv")).hidden = !cars.length;
			const pager = /** @type {HTMLElement} */ (section.querySelector(".vst-stats-pager"));
			pager.hidden = pages <= 1;
			/** @type {HTMLElement} */ (pager.querySelector(".vst-stats-page-label")).textContent = __("Page {0} of {1}", [page, pages]);
			/** @type {HTMLButtonElement} */ (pager.querySelector('[data-page="prev"]')).disabled = page <= 1;
			/** @type {HTMLButtonElement} */ (pager.querySelector('[data-page="next"]')).disabled = page >= pages;
		}

		// --- the numbers ---

		buildTable() {
			const section = /** @type {HTMLElement} */ (this.root.querySelector(".vst-stats-data"));
			/** @type {HTMLSelectElement} */ (section.querySelector('select[name="facet"]')).addEventListener("change", (event) => {
				this.table = { ...this.table, facet: /** @type {keyof StatsFacets} */ (/** @type {HTMLSelectElement} */ (event.target).value), sort: null, descending: true };
				this.renderTable();
			});
			/** @type {HTMLInputElement} */ (section.querySelector('input[name="search"]')).addEventListener("input", (event) => {
				this.table.search = /** @type {HTMLInputElement} */ (event.target).value;
				this.renderTable();
			});
			/** @type {NodeListOf<HTMLElement>} */ (section.querySelectorAll(".vst-stats-csv")).forEach((button) => {
				button.addEventListener("click", () => this.download(button.dataset.table));
			});
		}

		/** @returns {{header: string[], rows: (string | number)[][]}} */
		tableData() {
			const { header, rows } = core.facetTable(this.stats, this.table.facet, this.filter);
			let shown = core.searchRows(rows, this.table.search);
			if (this.table.sort !== null) shown = core.sortRows(shown, this.table.sort, this.table.descending);
			return { header, rows: shown };
		}

		renderTable() {
			const table = /** @type {HTMLElement} */ (this.root.querySelector(".vst-stats-data .vst-stats-table"));
			const { header, rows } = this.tableData();
			const head = element("tr");
			header.forEach((title, i) => {
				const th = element("th");
				th.scope = "col";
				const numeric = title === CARS || title === SHARE;
				if (numeric) th.className = "vst-num";
				if (this.table.sort === i) th.setAttribute("aria-sort", this.table.descending ? "descending" : "ascending");
				const button = element("button", "", title);
				button.type = "button";
				button.addEventListener("click", () => {
					const sortColumn = title === SHARE ? header.indexOf(CARS) : i;
					this.table.descending = this.table.sort === sortColumn ? !this.table.descending : numeric;
					this.table.sort = sortColumn;
					this.renderTable();
				});
				th.append(button);
				head.append(th);
			});
			/** @type {HTMLElement} */ (table.querySelector("thead")).replaceChildren(head);
			const body = /** @type {HTMLElement} */ (table.querySelector("tbody"));
			const kind = this.table.facet === "paint" || this.table.facet === "interior" ? this.table.facet : null;
			body.replaceChildren(
				...rows.map((row) => {
					const tr = element("tr");
					tr.append(
						...row.map((cell, i) => {
							const td = rowCell(i, typeof cell === "number" || header[i] === SHARE ? "vst-num" : "");
							fillCell(td, cellText(cell), kind && i === 0 ? codeHref(kind, cell) : null);
							return td;
						}),
					);
					return tr;
				}),
			);
			if (!rows.length) {
				const tr = element("tr");
				const td = element("td", "", MESSAGES.empty);
				td.colSpan = header.length;
				tr.append(td);
				body.append(tr);
			}
		}

		/** @param {string | undefined} which */
		download(which) {
			const { header, rows } = which === "raw" ? core.rawTable(this.stats, this.table.facet, this.filter) : this.tableData();
			const blob = new Blob([`﻿${core.toCsv(header, rows)}`], { type: "text/csv;charset=utf-8" });
			const link = element("a");
			link.href = URL.createObjectURL(blob);
			link.download = `${platform.key || "storyteller"}-production-${this.table.facet}${which === "raw" ? "-groups" : ""}.csv`;
			document.body.append(link);
			link.click();
			link.remove();
			setTimeout(() => URL.revokeObjectURL(link.href), 0);
		}
	}

	/**
	 * @param {string} url
	 * @returns {Promise<unknown>}
	 */
	async function fetchJson(url) {
		const response = await fetch(url, { headers: { Accept: "application/json" }, credentials: "same-origin" });
		if (!response.ok) {
			/** @type {Error & {status?: number}} */
			const error = new Error(String(response.status));
			error.status = response.status;
			throw error;
		}
		return response.json();
	}

	/**
	 * @param {string | undefined} url
	 * @returns {Promise<unknown>}
	 */
	async function optional(url) {
		try {
			return url ? await fetchJson(url) : null;
		} catch {
			return null; // swatch colours and the map are extras; the page works without them
		}
	}

	/**
	 * @param {HTMLElement} root
	 * @returns {Promise<void>}
	 */
	async function start(root) {
		setStatus(root, MESSAGES.busy, "busy");
		/** @type {StatsReply | undefined} */
		let body;
		try {
			body = /** @type {{message?: StatsReply}} */ (await fetchJson(core.asked(/** @type {string} */ (root.dataset.statsEndpoint)))).message;
		} catch (error) {
			setStatus(root, /** @type {{status?: number}} */ (error).status === HTTP_TOO_MANY_REQUESTS ? MESSAGES.limited : MESSAGES.failed, "error");
			return;
		}
		if (body?.status !== "found") {
			setStatus(root, body?.message || MESSAGES.failed, "error");
			return;
		}
		const [swatches, world] = /** @type {[SwatchData | null, World | null]} */ (await Promise.all([optional(root.dataset.swatches), optional(root.dataset.world)]));
		setStatus(root, "");
		const page = new StatsPage(root, body.stats, swatches, world);
		if (!globals.echarts) {
			// Without the chart library the totals, highlights and table still work.
			page.notice = MESSAGES.noCharts;
			page.draw = () => {};
			/** @type {NodeListOf<HTMLElement>} */ (root.querySelectorAll(".vst-chart")).forEach((figure) => {
				figure.hidden = true;
			});
		}
		page.start();
	}

	// A table wider than its box says so: data-more="right" (a shaded right edge, stats.css) while columns are still
	// hidden to the right, cleared once the visitor has scrolled to the end or the table fits.
	/** @param {HTMLElement} root */
	function markOverflow(root) {
		/** @type {NodeListOf<HTMLElement>} */ (root.querySelectorAll(".vst-stats-table-wrap")).forEach((wrap) => {
			const update = () => {
				wrap.dataset.more = wrap.scrollLeft + wrap.clientWidth < wrap.scrollWidth - 1 ? "right" : "";
			};
			wrap.addEventListener("scroll", update, { passive: true });
			if (typeof ResizeObserver === "function") {
				const observer = new ResizeObserver(update);
				observer.observe(wrap);
				const table = wrap.querySelector("table");
				if (table) observer.observe(table);
			}
			update();
		});
	}

	function boot() {
		/** @type {NodeListOf<HTMLElement>} */ (document.querySelectorAll(".vst-production[data-stats-endpoint]")).forEach((root) => {
			start(root);
			markOverflow(root);
		});
	}

	if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
	else boot();
})();
