// SPDX-License-Identifier: AGPL-3.0-or-later
// VIN Storyteller production statistics (/storyteller/stats): the pure part. Filters the API's facet rows
// ([year, model, region, value, cars]) and folds them into the series each chart draws. No DOM; exposes
// globalThis.VinStatsCore for stats.js and the Node unit tests.

/** @typedef {import("./storyteller-core.js").PlatformProfile} PlatformProfile */
/** @typedef {[number, number, number, number, number]} FacetRow [year, model, region, value, cars], indexes into Stats */
/** @typedef {{name: string, market: string, country: string, note?: string}} StatsRegion */
/** @typedef {StatsRegion & {count: number}} RegionTotal */
/** @typedef {{name: string}} NamedValue */
/** @typedef {{code: string, name: string}} CodedValue */
/** @typedef {{code: string, name: string, order: number}} RarityValue */
/** @typedef {{paint: string, interior: string}} ColourValue */
/** @typedef {{code?: string, name?: string, order?: number, paint?: string, interior?: string}} AnyValue Any facet value */
/**
 * @template V
 * @typedef {{values: V[], rows: FacetRow[]}} Facet
 */
/**
 * @typedef {{
 *   line: Facet<NamedValue>, transmission: Facet<NamedValue>, generation: Facet<NamedValue>,
 *   month: Facet<CodedValue>, paint: Facet<CodedValue>, interior: Facet<CodedValue>, options: Facet<CodedValue>,
 *   option_records: Facet<CodedValue>, rarity: Facet<RarityValue>, colours: Facet<ColourValue>,
 * }} StatsFacets
 */
/** @typedef {{total: number, years: string[], models: string[], regions: StatsRegion[], facets: StatsFacets, name_sources?: Record<string, string[]>}} Stats The stats API's answer */
/** @typedef {{model: string[], market: string[], region: string[], from: string, to: string}} Filter */
/**
 * @template V
 * @typedef {{index: number, value: V, count: number, other?: boolean}} FacetEntry
 */
/**
 * @template G
 * @typedef {{years: string[], series: {key: G, data: number[]}[]}} YearSeries
 */
/** @typedef {{name: string, value: number, model?: string, children?: TreeNode[]}} TreeNode */
/** @typedef {{total: number, models: number, regions: number, paints: number, interiors: number, firstYear: string, lastYear: string}} Summary */
/**
 * @typedef {{
 *   commonestPaint: FacetEntry<CodedValue> | null, scarcestPaints: FacetEntry<CodedValue>[],
 *   mostRegion: RegionTotal | null, fewestRegion: RegionTotal | null, generations: FacetEntry<NamedValue>[],
 * }} Highlights
 */
/**
 * @typedef {{
 *   items: FacetEntry<CodedValue>[], regions: {index: number, name: string, of: number}[],
 *   cells: [number, number, number, number][],
 * }} OptionsByRegion
 */
/** @typedef {{header: string[], rows: (string | number)[][]}} Table */
/** @typedef {{code?: string, name?: string}} Share A breakdown value of the search answer */
/** @typedef {{q?: string, missing?: boolean, desc?: boolean, exact?: boolean, paint?: string, interior?: string, option?: string, line?: string, built_from?: string, built_to?: string, series?: string, sort?: string}} SearchFields */
/** @typedef {{q: string, missing: boolean, desc: boolean, exact: boolean, paint: string, interior: string, option: string, line: string, built_from: string, built_to: string, series: string, sort: string}} SearchForm */
/** @typedef {{vin: string, model_year: string, line_code: string, line: string, region: string, paint: string, interior: string, option: string, built: string, provenance: string}} FoundCar A car of the search answer (search.FoundCar) */
/** @typedef {{vin: string, model_year: string, count: number, market: string, note: string}} MissingEntry A missing VIN range of the search answer */
/** @typedef {"q" | "paint" | "interior" | "option" | "line" | "built_from" | "built_to" | "series" | "sort"} SearchFieldName */
/** @typedef {{market: string, model_year: string}} MarketYear */
/**
 * @typedef {{
 *   nameSourcesText: (stats: Stats) => string, MODEL_ORDER: readonly string[], OTHER: string, formatNumber: (n: number | string) => string,
 *   percent: (count: number, total: number) => string, modelSlot: (model: string) => number,
 *   orderedModels: (models: Iterable<string>) => string[], emptyFilter: () => Filter,
 *   rowTest: (stats: Stats, filter: Filter) => (row: FacetRow) => boolean | undefined,
 *   summary: (stats: Stats, filter: Filter) => Summary, regionTotals: (stats: Stats, filter: Filter) => RegionTotal[],
 *   countryTotals: (regions: RegionTotal[]) => {countries: Map<string, number>, unmapped: RegionTotal[]},
 *   facetTotals: <K extends keyof StatsFacets>(stats: Stats, facet: K, filter: Filter) => FacetEntry<StatsFacets[K]["values"][number]>[],
 *   label: (value: AnyValue) => string,
 *   topWithOther: <E extends FacetEntry<AnyValue>>(entries: E[], n: number) => (E | FacetEntry<AnyValue>)[],
 *   modelsByYear: (stats: Stats, filter: Filter) => YearSeries<string>,
 *   regionsByYear: (stats: Stats, filter: Filter, top: number) => YearSeries<string> & {slots: Map<string, number>},
 *   facetShareByYear: (stats: Stats, facet: keyof StatsFacets, filter: Filter, top: number) => {years: string[], series: {key: number, value: AnyValue, data: number[], share: number[]}[]},
 *   monthsByModel: (stats: Stats, filter: Filter) => {months: string[], series: {key: string, data: number[]}[]},
 *   colourMatrix: (stats: Stats, filter: Filter, topPaints: number, topInteriors: number) => {paints: string[], interiors: string[], cells: [number, number, number][], max: number},
 *   marketTree: (stats: Stats, filter: Filter) => TreeNode[],
 *   rarityTotals: (stats: Stats, filter: Filter) => FacetEntry<RarityValue>[],
 *   highlights: (stats: Stats, filter: Filter) => Highlights,
 *   optionsByRegion: (stats: Stats, filter: Filter, top: number) => OptionsByRegion,
 *   itemByRegion: (stats: Stats, filter: Filter, itemIndex: number) => {name: string, of: number, count: number}[],
 *   searchRows: <R extends (string | number)[]>(rows: R[], query: string | undefined) => R[],
 *   sortRows: <R extends (string | number)[]>(rows: R[], column: number, descending: boolean) => R[],
 *   SEARCH_COLUMNS: readonly string[], searchParams: (filter: Filter, fields: SearchFields, page: number) => string,
 *   builtLabel: (built: string | null | undefined) => string, carCells: (car: FoundCar) => (string | number)[],
 *   missingCells: (entry: MissingEntry) => (string | number)[], tagFormUrl: (entry: {vin: string, count: number}) => string,
 *   reportVin: (search: string | undefined) => string, REPORT_ANCHOR: string,
 *   groupQuery: (group: MarketYear) => string,
 *   rangesOf: <T extends MarketYear>(entries: T[], group: MarketYear) => T[],
 *   MARKET_NAMES: Record<string, string>, TAG_ADDRESS: string, SEARCH_FIELDS: readonly SearchFieldName[],
 *   SORT_TITLES: Record<string, string>, SERIES_NAMES: Record<string, string>, BREAKDOWN_TITLES: Record<string, string>,
 *   parseSearch: (search: string | undefined) => SearchForm, hasSearch: (fields: SearchFields) => boolean,
 *   addressQuery: (state: Filter, fields: SearchFields | null | undefined) => string,
 *   shareLabel: (share: Share) => string,
 *   narrowBy: (facet: string, share: Share, fields: SearchFields) => SearchFields | null,
 *   PAGES: string, asked: (url: string) => string,
 *   exportHref: (endpoint: string, filter: Filter, fields: SearchFields) => string,
 *   parseState: (search: string | undefined) => Filter, stateQuery: (state: Filter) => string,
 *   csvCell: (value: unknown) => string, toCsv: (header: readonly string[], rows: unknown[][]) => string,
 *   facetTable: (stats: Stats, facet: keyof StatsFacets, filter: Filter) => Table,
 *   rawTable: (stats: Stats, facet: keyof StatsFacets, filter: Filter) => Table,
 * }} StatsCoreApi The API on globalThis.VinStatsCore
 */
(() => {
	"use strict";

	const platform = /** @type {typeof globalThis & {VinPlatform: PlatformProfile}} */ (globalThis).VinPlatform;
	const YEAR = 0;
	const MODEL = 1;
	const REGION = 2;
	const VALUE = 3;
	const CARS = 4;
	// Fixed model order: a model keeps its colour slot whatever the filter (colour follows the entity).
	const OTHER = "Other";
	const MODEL_ORDER = Object.freeze([...platform.models, OTHER]);
	const LOCALE = "en-CA";
	const FORMULA_START = /^[=+\-@\t\r]/; // a CSV cell a spreadsheet would run as a formula
	const YEAR_PATTERN = /^(19|20)[0-9]{2}$/;
	const STATE_KEYS = Object.freeze(/** @type {const} */ (["model", "market", "region", "from", "to"]));

	/**
	 * @param {number | string} n
	 * @returns {string}
	 */
	function formatNumber(n) {
		return Number(n).toLocaleString(LOCALE);
	}

	/**
	 * @param {number} count
	 * @param {number} total
	 * @returns {string}
	 */
	function percent(count, total) {
		if (!total) return "0%";
		const share = (100 * count) / total;
		return `${share < 1 && share > 0 ? share.toFixed(1) : Math.round(share)}%`;
	}

	/**
	 * @param {string} model
	 * @returns {number}
	 */
	function modelSlot(model) {
		const slot = MODEL_ORDER.indexOf(model);
		return slot === -1 ? MODEL_ORDER.length - 1 : slot;
	}

	/**
	 * @param {Iterable<string, unknown, undefined>} models
	 * @returns {string[]}
	 */
	function orderedModels(models) {
		return [...models].sort((a, b) => modelSlot(a) - modelSlot(b) || a.localeCompare(b));
	}

	// A filter: models, markets and regions are arrays of names (empty = every one); from/to bound the model year.
	/** @returns {Filter} */
	function emptyFilter() {
		return { model: [], market: [], region: [], from: "", to: "" };
	}

	// Which rows a filter keeps, as a predicate over a facet row.
	/**
	 * @param {Stats} stats
	 * @param {Filter} filter
	 * @returns {(row: FacetRow) => boolean | undefined}
	 */
	function rowTest(stats, filter) {
		const models = new Set(filter.model);
		const markets = new Set(filter.market);
		const regions = new Set(filter.region);
		const from = Number(filter.from) || -Infinity;
		const to = Number(filter.to) || Infinity;
		const keepYear = stats.years.map((year) => {
			const n = Number(year);
			return Number.isNaN(n) ? !filter.from && !filter.to : n >= from && n <= to;
		});
		const keepModel = stats.models.map((model) => !models.size || models.has(model));
		const keepRegion = stats.regions.map(
			(region) =>
				(!markets.size || markets.has(region.market)) && (!regions.size || regions.has(region.name)),
		);
		return (row) => keepYear[row[YEAR]] && keepModel[row[MODEL]] && keepRegion[row[REGION]];
	}

	/**
	 * @param {Stats} stats
	 * @param {keyof StatsFacets} facet
	 * @param {Filter} filter
	 * @returns {FacetRow[]}
	 */
	function filtered(stats, facet, filter) {
		const keep = rowTest(stats, filter);
		return stats.facets[facet].rows.filter(keep);
	}

	/**
	 * @param {FacetRow[]} rows
	 * @param {number} position
	 * @returns {Map<number, number>}
	 */
	function sumBy(rows, position) {
		const totals = /** @type {Map<number, number>} */ (new Map());
		for (const row of rows) {
			const key = /** @type {number} */ (row[position]);
			totals.set(key, (totals.get(key) || 0) + row[CARS]);
		}
		return totals;
	}

	// The "line" facet counts every car exactly once, so it carries the totals by year, model and region.
	/**
	 * @param {Stats} stats
	 * @param {Filter} filter
	 * @returns {FacetRow[]}
	 */
	function totalRows(stats, filter) {
		return filtered(stats, "line", filter);
	}

	/**
	 * @param {Stats} stats
	 * @param {Filter} filter
	 * @returns {Summary}
	 */
	function summary(stats, filter) {
		const rows = totalRows(stats, filter);
		const total = rows.reduce((n, row) => n + row[CARS], 0);
		/** @param {"paint" | "interior"} facet */
		const distinct = (facet) => {
			const values = stats.facets[facet].values;
			return new Set(
				filtered(stats, facet, filter)
					.filter((row) => /** @type {CodedValue} */ (values[row[VALUE]]).code !== "")
					.map((row) => row[VALUE]),
			).size;
		};
		const years = [...sumBy(rows, YEAR).keys()].map((i) => /** @type {string} */ (stats.years[i])).filter((y) => YEAR_PATTERN.test(y));
		years.sort();
		return {
			total,
			models: sumBy(rows, MODEL).size,
			regions: sumBy(rows, REGION).size,
			paints: distinct("paint"),
			interiors: distinct("interior"),
			firstYear: years[0] || "",
			lastYear: years[years.length - 1] || "",
		};
	}

	// Regions with their cars, most first: [{name, market, country, count}].
	/**
	 * @param {Stats} stats
	 * @param {Filter} filter
	 * @returns {RegionTotal[]}
	 */
	function regionTotals(stats, filter) {
		const totals = sumBy(totalRows(stats, filter), REGION);
		return [...totals]
			.map(([i, count]) => ({ .../** @type {StatsRegion} */ (stats.regions[i]), count }))
			.sort((a, b) => b.count - a.count || a.name.localeCompare(b.name));
	}

	// Cars per world-map country, and the regions with no country on the map.
	/**
	 * @param {RegionTotal[]} regions
	 * @returns {{countries: Map<string, number>, unmapped: RegionTotal[]}}
	 */
	function countryTotals(regions) {
		const countries = /** @type {Map<string, number>} */ (new Map());
		const unmapped = /** @type {RegionTotal[]} */ ([]);
		for (const region of regions) {
			if (region.country) countries.set(region.country, (countries.get(region.country) || 0) + region.count);
			else unmapped.push(region);
		}
		return { countries, unmapped };
	}

	// A facet's values with their cars, most first: [{index, value, count}].
	/**
	 * @template {keyof StatsFacets} K
	 * @param {Stats} stats
	 * @param {K} facet
	 * @param {Filter} filter
	 * @returns {FacetEntry<StatsFacets[K]["values"][number]>[]}
	 */
	function facetTotals(stats, facet, filter) {
		const totals = sumBy(filtered(stats, facet, filter), VALUE);
		const values = stats.facets[facet].values;
		return [...totals]
			.map(([index, count]) => ({ index, value: /** @type {StatsFacets[K]["values"][number]} */ (values[index]), count }))
			.sort((a, b) => b.count - a.count || label(a.value).localeCompare(label(b.value)));
	}

	/**
	 * @param {AnyValue} value
	 * @returns {string}
	 */
	function label(value) {
		if (value.paint !== undefined) return `${value.paint || "—"} / ${value.interior || "—"}`;
		if (value.code && value.name && value.code !== value.name) return `${value.code} ${value.name}`;
		return value.name || value.code || "";
	}

	// The first n entries, the rest folded into one "Other" entry (never a 9th colour).
	/**
	 * @template {FacetEntry<AnyValue>} E
	 * @param {E[]} entries
	 * @param {number} n
	 * @returns {(E | FacetEntry<AnyValue>)[]}
	 */
	function topWithOther(entries, n) {
		if (entries.length <= n) return entries;
		const rest = entries.slice(n).reduce((sum, e) => sum + e.count, 0);
		return [...entries.slice(0, n), { index: -1, value: { name: OTHER, code: "" }, count: rest, other: true }];
	}

	// Model years present after filtering, in order.
	/**
	 * @param {Stats} stats
	 * @param {FacetRow[]} rows
	 * @returns {{year: string, index: number}[]}
	 */
	function yearAxis(stats, rows) {
		const present = new Set(rows.map((row) => row[YEAR]));
		return stats.years
			.map((year, index) => ({ year, index }))
			.filter((y) => present.has(y.index))
			.sort((a, b) => a.year.localeCompare(b.year));
	}

	/**
	 * Adds a row's cars to a series; a row whose group or column isn't charted adds nothing.
	 * @param {number[] | undefined} data
	 * @param {number | undefined} index
	 * @param {number} cars
	 */
	function addCars(data, index, cars) {
		if (data && index !== undefined) data[index] = (data[index] ?? 0) + cars;
	}

	// Cars per model year for each group a row belongs to: {years: ['1991', ...], series: [{key, data: [...]}]}.
	/**
	 * @template G
	 * @param {Stats} stats
	 * @param {FacetRow[]} rows
	 * @param {(row: FacetRow) => G} groupOf
	 * @param {G[]} groups
	 * @returns {YearSeries<G>}
	 */
	function seriesByYear(stats, rows, groupOf, groups) {
		const axis = yearAxis(stats, rows);
		const column = new Map(axis.map((y, i) => [y.index, i]));
		const series = new Map(groups.map((g) => [g, /** @type {number[]} */ (new Array(axis.length).fill(0))]));
		for (const row of rows) {
			addCars(series.get(groupOf(row)), column.get(row[YEAR]), row[CARS]);
		}
		return { years: axis.map((y) => y.year), series: groups.map((key) => ({ key, data: /** @type {number[]} */ (series.get(key)) })) };
	}

	/**
	 * @param {Stats} stats
	 * @param {Filter} filter
	 * @returns {YearSeries<string>}
	 */
	function modelsByYear(stats, filter) {
		const rows = totalRows(stats, filter);
		const present = orderedModels(new Set(rows.map((row) => /** @type {string} */ (stats.models[row[MODEL]]))));
		return seriesByYear(stats, rows, (row) => /** @type {string} */ (stats.models[row[MODEL]]), present);
	}

	// The top regions per model year (the rest as Other). The top is taken over every car, not the filtered ones, so
	// a region keeps its place, and its colour, whatever the filter: {years, series, slots: name -> colour slot}.
	/**
	 * @param {Stats} stats
	 * @param {Filter} filter
	 * @param {number} top
	 * @returns {YearSeries<string> & {slots: Map<string, number>}}
	 */
	function regionsByYear(stats, filter, top) {
		const rows = totalRows(stats, filter);
		const overall = regionTotals(stats, emptyFilter())
			.map((r) => r.name)
			.slice(0, top);
		const slots = new Map(overall.map((name, i) => [name, i]));
		const present = new Set(rows.map((row) => /** @type {StatsRegion} */ (stats.regions[row[REGION]]).name));
		const kept = new Set(overall.filter((name) => present.has(name)));
		const hasOther = [...present].some((name) => !kept.has(name));
		const groups = [...kept, ...(hasOther ? [OTHER] : [])];
		const result = seriesByYear(
			stats,
			rows,
			(row) => (kept.has(/** @type {StatsRegion} */ (stats.regions[row[REGION]]).name) ? /** @type {StatsRegion} */ (stats.regions[row[REGION]]).name : OTHER),
			groups,
		);
		return { ...result, slots };
	}

	// Each facet value's share of every model year's cars, for the top n values (the rest as Other).
	/**
	 * @param {Stats} stats
	 * @param {keyof StatsFacets} facet
	 * @param {Filter} filter
	 * @param {number} top
	 * @returns {{years: string[], series: {key: number, value: AnyValue, data: number[], share: number[]}[]}}
	 */
	function facetShareByYear(stats, facet, filter, top) {
		const rows = filtered(stats, facet, filter);
		const ranked = facetTotals(stats, facet, filter).map((e) => e.index);
		const kept = new Set(ranked.slice(0, top));
		const groups = ranked.length > top ? [...ranked.slice(0, top), -1] : ranked;
		const result = seriesByYear(stats, rows, (row) => (kept.has(row[VALUE]) ? row[VALUE] : -1), groups);
		const totals = result.years.map((_, i) => result.series.reduce((n, s) => n + /** @type {number} */ (s.data[i]), 0));
		return {
			years: result.years,
			series: result.series.map((s) => ({
				key: s.key,
				value: s.key === -1 ? { name: OTHER, code: "" } : /** @type {AnyValue} */ (stats.facets[facet].values[s.key]),
				data: s.data,
				share: s.data.map((n, i) => (totals[i] ? (100 * n) / /** @type {number} */ (totals[i]) : 0)),
			})),
		};
	}

	// Cars per calendar build month for each model: {months: ['1990-05', ...], series: [{key, data}]}.
	/**
	 * @param {Stats} stats
	 * @param {Filter} filter
	 * @returns {{months: string[], series: {key: string, data: number[]}[]}}
	 */
	function monthsByModel(stats, filter) {
		const rows = filtered(stats, "month", filter);
		const values = stats.facets.month.values;
		const months = [...new Set(rows.map((row) => /** @type {CodedValue} */ (values[row[VALUE]]).code).filter(Boolean))].sort();
		const column = new Map(months.map((m, i) => [m, i]));
		const models = orderedModels(new Set(rows.map((row) => /** @type {string} */ (stats.models[row[MODEL]]))));
		const series = new Map(models.map((m) => [m, /** @type {number[]} */ (new Array(months.length).fill(0))]));
		for (const row of rows) {
			const month = /** @type {CodedValue} */ (values[row[VALUE]]).code;
			if (month) addCars(series.get(/** @type {string} */ (stats.models[row[MODEL]])), column.get(month), row[CARS]);
		}
		return { months, series: models.map((key) => ({ key, data: /** @type {number[]} */ (series.get(key)) })) };
	}

	// Paint x interior: the top paints and interiors and the cars built in each pair.
	/**
	 * @param {Stats} stats
	 * @param {Filter} filter
	 * @param {number} topPaints
	 * @param {number} topInteriors
	 * @returns {{paints: string[], interiors: string[], cells: [number, number, number][], max: number}}
	 */
	function colourMatrix(stats, filter, topPaints, topInteriors) {
		const rows = filtered(stats, "colours", filter);
		const values = stats.facets.colours.values;
		/** @type {Map<string, number>} */
		const paintTotals = new Map();
		/** @type {Map<string, number>} */
		const interiorTotals = new Map();
		/** @type {Map<string, number>} */
		const pairs = new Map();
		for (const row of rows) {
			const { paint, interior } = /** @type {ColourValue} */ (values[row[VALUE]]);
			if (!paint || !interior) continue;
			paintTotals.set(paint, (paintTotals.get(paint) || 0) + row[CARS]);
			interiorTotals.set(interior, (interiorTotals.get(interior) || 0) + row[CARS]);
			const key = `${paint}|${interior}`;
			pairs.set(key, (pairs.get(key) || 0) + row[CARS]);
		}
		/**
		 * @param {Map<string, number>} totals
		 * @param {number} n
		 */
		const top = (totals, n) =>
			[...totals]
				.sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
				.slice(0, n)
				.map(([code]) => code);
		const paints = top(paintTotals, topPaints);
		const interiors = top(interiorTotals, topInteriors);
		/** @type {[number, number, number][]} */
		const cells = [];
		let max = 0;
		paints.forEach((paint, x) => {
			interiors.forEach((interior, y) => {
				const n = pairs.get(`${paint}|${interior}`) || 0;
				if (n) cells.push([x, y, n]);
				max = Math.max(max, n);
			});
		});
		return { paints, interiors, cells, max };
	}

	// Market -> region -> model, for a sunburst.
	/**
	 * @param {Stats} stats
	 * @param {Filter} filter
	 * @returns {TreeNode[]}
	 */
	function marketTree(stats, filter) {
		/** @type {Map<string, Map<string, Map<string, number>>>} */
		const markets = new Map();
		for (const row of totalRows(stats, filter)) {
			const region = /** @type {StatsRegion} */ (stats.regions[row[REGION]]);
			const model = /** @type {string} */ (stats.models[row[MODEL]]);
			const market = markets.get(region.market) || /** @type {Map<string, Map<string, number>>} */ (new Map());
			markets.set(region.market, market);
			const models = market.get(region.name) || /** @type {Map<string, number>} */ (new Map());
			market.set(region.name, models);
			models.set(model, (models.get(model) || 0) + row[CARS]);
		}
		/**
		 * @param {TreeNode} a
		 * @param {TreeNode} b
		 */
		const byValue = (a, b) => b.value - a.value || a.name.localeCompare(b.name);
		return [...markets]
			.map(([name, regions]) => {
				const children = [...regions]
					.map(([regionName, models]) => {
						const leaves = orderedModels(models.keys()).map((m) => ({ name: m, value: /** @type {number} */ (models.get(m)), model: m }));
						return { name: regionName, value: leaves.reduce((n, l) => n + l.value, 0), children: leaves };
					})
					.sort(byValue);
				return { name, value: children.reduce((n, c) => n + c.value, 0), children };
			})
			.sort(byValue);
	}

	// Rarity tiers in their order, rarest first.
	/**
	 * @param {Stats} stats
	 * @param {Filter} filter
	 * @returns {FacetEntry<RarityValue>[]}
	 */
	function rarityTotals(stats, filter) {
		return facetTotals(stats, "rarity", filter).sort((a, b) => a.value.order - b.value.order);
	}

	// The facts a reader asks first: the commonest and scarcest paint, the regions with the most and fewest cars, and
	// the cars per generation. Unrecorded paints never count as a paint.
	/**
	 * @param {Stats} stats
	 * @param {Filter} filter
	 * @returns {Highlights}
	 */
	function highlights(stats, filter) {
		const paints = facetTotals(stats, "paint", filter).filter((e) => e.value.code);
		const regions = regionTotals(stats, filter);
		const generations = facetTotals(stats, "generation", filter).sort((a, b) =>
			a.value.name.localeCompare(b.value.name),
		);
		const scarcest = paints.length ? /** @type {FacetEntry<CodedValue>} */ (paints[paints.length - 1]).count : 0;
		return {
			commonestPaint: paints[0] || null,
			scarcestPaints: paints.filter((e) => e.count === scarcest),
			mostRegion: regions.length > 1 ? /** @type {RegionTotal} */ (regions[0]) : null, // one region is no contest
			fewestRegion: regions.length > 1 ? /** @type {RegionTotal} */ (regions[regions.length - 1]) : null,
			generations,
		};
	}

	// Option items by region: each item's share of the region's cars whose option contents are on record.
	// {items: [{index, value, count}], regions: [{name, of}], cells: [[item, region, share, cars]]}
	/**
	 * @param {Stats} stats
	 * @param {Filter} filter
	 * @param {number} top
	 * @returns {OptionsByRegion}
	 */
	function optionsByRegion(stats, filter, top) {
		const known = stats.facets.option_records.values.findIndex((v) => v.code === "on_record");
		/** @type {Map<number, number>} */
		const denominators = new Map();
		for (const row of filtered(stats, "option_records", filter)) {
			if (row[VALUE] === known)
				denominators.set(row[REGION], (denominators.get(row[REGION]) || 0) + row[CARS]);
		}
		const regions = [...denominators]
			.sort((a, b) => b[1] - a[1])
			.map(([index, of]) => ({ index, name: /** @type {StatsRegion} */ (stats.regions[index]).name, of }));
		const items = facetTotals(stats, "options", filter).slice(0, top);
		const itemColumn = new Map(items.map((e, i) => [e.index, i]));
		const regionRow = new Map(regions.map((r, i) => [r.index, i]));
		/** @type {Map<string, number>} */
		const cars = new Map();
		for (const row of filtered(stats, "options", filter)) {
			if (!itemColumn.has(row[VALUE]) || !regionRow.has(row[REGION])) continue;
			const key = `${itemColumn.get(row[VALUE])}|${regionRow.get(row[REGION])}`;
			cars.set(key, (cars.get(key) || 0) + row[CARS]);
		}
		// Every item in every region, a zero included: a cell left out reads as a broken row, not as "no car has it".
		/** @type {[number, number, number, number][]} */
		const cells = [];
		items.forEach((_, x) => {
			regions.forEach((region, y) => {
				const n = cars.get(`${x}|${y}`) || 0;
				cells.push([x, y, Math.round((1000 * n) / region.of) / 10, n]);
			});
		});
		return { items, regions, cells };
	}

	// One option item's cars in each region, against the region's cars with option contents on record.
	/**
	 * @param {Stats} stats
	 * @param {Filter} filter
	 * @param {number} itemIndex
	 * @returns {{name: string, of: number, count: number}[]}
	 */
	function itemByRegion(stats, filter, itemIndex) {
		const { regions } = optionsByRegion(stats, filter, 0);
		/** @type {Map<number, number>} */
		const cars = new Map();
		for (const row of filtered(stats, "options", filter)) {
			if (row[VALUE] === itemIndex) cars.set(row[REGION], (cars.get(row[REGION]) || 0) + row[CARS]);
		}
		return regions
			.map((r) => ({ name: r.name, of: r.of, count: cars.get(r.index) || 0 }))
			.filter((r) => r.count)
			.sort((a, b) => b.count / b.of - a.count / a.of || b.count - a.count);
	}

	// Rows whose text matches every word of a search, case-insensitively.
	/**
	 * @template {(string | number)[]} R
	 * @param {R[]} rows
	 * @param {string | undefined} query
	 * @returns {R[]}
	 */
	function searchRows(rows, query) {
		const words = String(query || "")
			.toLowerCase()
			.split(/\s+/)
			.filter(Boolean);
		if (!words.length) return rows;
		return rows.filter((row) => {
			const text = row.join(" ").toLowerCase();
			return words.every((w) => text.includes(w));
		});
	}

	// Sort table rows by one column; numbers numerically, text alphabetically.
	/**
	 * @template {(string | number)[]} R
	 * @param {R[]} rows
	 * @param {number} column
	 * @param {boolean} descending
	 * @returns {R[]}
	 */
	function sortRows(rows, column, descending) {
		const sign = descending ? -1 : 1;
		return [...rows].sort((a, b) => {
			const x = a[column];
			const y = b[column];
			const order = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y));
			return sign * order;
		});
	}

	// --- car search -----------------------------------------------------------------------------------------------

	/** @type {Record<string, string>} */
	// Visitor-facing text goes through __() (translate.js, loaded first), so the pages can be translated later.
	const PERIODS = { 0: "", 1: __("1st period"), 2: __("2nd period"), 3: __("3rd period") };
	const SEARCH_COLUMNS = Object.freeze([
		__("VIN"),
		__("Year"),
		__("Model line"),
		__("Region"),
		__("Paint"),
		__("Interior"),
		__("Option"),
		__("Built"),
		__("Source"),
	]);

	// The search request: the page's filters plus the search form's text and codes, as API parameters.
	/**
	 * @param {Filter} filter
	 * @param {SearchFields} fields
	 * @param {number} page
	 * @returns {string}
	 */
	function searchParams(filter, fields, page) {
		const params = new URLSearchParams();
		/**
		 * @param {string} key
		 * @param {unknown} value
		 */
		const add = (key, value) => {
			const text = String(value || "").trim();
			if (text) params.set(key, text);
		};
		add("q", fields.q);
		if (fields.missing) params.set("missing", "1");
		add("paint", fields.paint);
		add("interior", fields.interior);
		add("option", fields.option);
		add("model", filter.model.join(","));
		add("market", filter.market.join(","));
		add("region", filter.region.join(","));
		add("from", filter.from);
		add("to", filter.to);
		add("line", fields.line);
		add("built_from", fields.built_from);
		add("built_to", fields.built_to);
		add("series", fields.series);
		add("sort", fields.sort);
		if (fields.desc) params.set("desc", "1");
		if (fields.exact && fields.paint) params.set("exact", "1");
		if (page > 1) params.set("page", String(page));
		return params.toString();
	}

	// The search form's fields kept in the address (prefixed, so they never clash with the page filters), so a
	// search is shareable and the story can link straight to one (spec twins, build-date neighbours).
	const SEARCH_FIELDS = Object.freeze(
		/** @type {const} */ (["q", "paint", "interior", "option", "line", "built_from", "built_to", "series", "sort"]),
	);
	// A numbering series (the scope a story's counts run in), as the narrowed-by chip names it.
	const SERIES_NAMES = platform.seriesNames;
	const FIELD_PATTERN = /^[A-Za-z0-9-]{1,17}$/;
	const SORT_TITLES = Object.freeze({
		"": __("Model year"),
		vin: __("VIN"),
		built: __("Build date"),
		paint: __("Paint"),
		interior: __("Interior"),
		option: __("Option"),
		grade: __("Grade"),
	});

	/**
	 * @param {string | undefined} search
	 * @returns {SearchForm}
	 */
	function parseSearch(search) {
		const params = new URLSearchParams(search || "");
		const fields = /** @type {SearchForm} */ ({
			missing: params.get("find_missing") === "1",
			desc: params.get("find_desc") === "1",
			exact: params.get("find_exact") === "1",
		});
		for (const name of SEARCH_FIELDS) {
			const value = (params.get(`find_${name}`) || "").trim();
			fields[name] = FIELD_PATTERN.test(value) ? value : "";
		}
		if (!(fields.sort in SORT_TITLES)) fields.sort = "";
		if (!(fields.series in SERIES_NAMES)) fields.series = "";
		return fields;
	}

	/**
	 * @param {SearchFields} fields
	 * @returns {boolean}
	 */
	function hasSearch(fields) {
		return Boolean(fields.missing || SEARCH_FIELDS.some((name) => name !== "sort" && fields[name]));
	}

	/**
	 * @param {URLSearchParams} params
	 * @param {SearchFields} fields
	 * @returns {void}
	 */
	function setSearch(params, fields) {
		for (const name of SEARCH_FIELDS) if (fields[name]) params.set(`find_${name}`, fields[name]);
		if (fields.missing) params.set("find_missing", "1");
		if (fields.desc) params.set("find_desc", "1");
		if (fields.exact && fields.paint) params.set("find_exact", "1");
	}

	// The page address: the filters (stateQuery) plus the search fields, as find_<name>.
	/**
	 * @param {Filter} state
	 * @param {SearchFields | null | undefined} fields
	 * @returns {string}
	 */
	function addressQuery(state, fields) {
		const params = new URLSearchParams(stateQuery(state).slice(1));
		if (fields && hasSearch(fields)) setSearch(params, fields);
		const query = params.toString();
		return query ? `?${query}` : "";
	}

	// The search's breakdown panels, in display order, with their titles.
	const BREAKDOWN_TITLES = Object.freeze({
		paint: __("Paint"),
		interior: __("Interior"),
		line: __("Model line"),
		grade: __("Grade"),
		option: __("Option code"),
		model_year: __("Model year"),
		region: __("Region"),
	});

	// A breakdown value's label: its code and, where the catalogue names it, the name.
	/**
	 * @param {Share} share
	 * @returns {string}
	 */
	function shareLabel(share) {
		if (share.code === "other") return __("Other");
		if (!share.code) return __("Not recorded");
		return share.name && share.name !== "MISSING" ? `${share.code} ${share.name}` : share.code;
	}

	// The form fields a click on a breakdown value narrows the search to (null when it can't narrow by it).
	/**
	 * @param {string} facet
	 * @param {Share} share
	 * @param {SearchFields} fields
	 * @returns {SearchFields | null}
	 */
	function narrowBy(facet, share, fields) {
		if (!share.code || share.code === "other") return null;
		const code = share.code.split(" ")[1];
		if (facet === "paint" || facet === "interior") return { ...fields, [facet]: share.code };
		if (facet === "option" && code) return { ...fields, option: code };
		return null;
	}

	// The download of every matching car (the server's CSV, not just the page shown).
	/**
	 * @param {string} endpoint
	 * @param {Filter} filter
	 * @param {SearchFields} fields
	 * @returns {string}
	 */
	function exportHref(endpoint, filter, fields) {
		return asked(`${endpoint}?${searchParams(filter, fields, 1)}`);
	}

	// A stored 'YYMMP' build date as text: '92032' -> '1992-03, 2nd period'; month-only (P = 0) -> '1994-07'.
	/**
	 * @param {string | null | undefined} built
	 * @returns {string}
	 */
	function builtLabel(built) {
		const match = /^([0-9]{2})([0-9]{2})([0-3])$/.exec(String(built || ""));
		if (!match) return "";
		const year = Number(match[1]) < 50 ? `20${match[1]}` : `19${match[1]}`;
		const period = PERIODS[/** @type {string} */ (match[3])];
		return period ? `${year}-${match[2]}, ${period}` : `${year}-${match[2]}`;
	}

	// A found car's table cells, in SEARCH_COLUMNS order.
	/**
	 * @param {FoundCar} car
	 * @returns {(string | number)[]}
	 */
	function carCells(car) {
		return [
			car.vin,
			car.model_year,
			car.line,
			car.region,
			car.paint,
			car.interior,
			car.option,
			builtLabel(car.built),
			car.provenance,
		];
	}

	const TAG_ADDRESS = platform.lostVinAddress; // lost-VIN reports
	const MARKET_NAMES = platform.missingMarkets;

	// A missing range's table cells, in SEARCH_COLUMNS order: the VIN or range, its year, what is missing.
	/**
	 * @param {MissingEntry} entry
	 * @returns {(string | number)[]}
	 */
	function missingCells(entry) {
		const what = entry.count > 1 ? __("{0} serials missing", [entry.count]) : __("Missing from the factory records");
		return [entry.vin, entry.model_year, what, MARKET_NAMES[entry.market] || entry.market, "", "", "", "", entry.note];
	}

	const PAGES = platform.pages || "/storyteller";

	// A request's address with the platform this page is for, where the site has several.
	/**
	 * @param {string} url
	 * @returns {string}
	 */
	function asked(url) {
		return platform.key ? `${url}${url.includes("?") ? "&" : "?"}platform=${encodeURIComponent(platform.key)}` : url;
	}

	const REPORT_ANCHOR = "vst-lost-report-h"; // the lost-VIN page's "Send a VIN tag" heading

	// A link to the lost-VIN page's VIN tag form, not a mailto: a device without a mail program opens nothing. One car's
	// VIN is filled in; a range's owner types their own.
	/**
	 * @param {{vin: string, count: number}} entry
	 * @returns {string}
	 */
	function tagFormUrl(entry) {
		const query = entry.count > 1 ? "" : `?vin=${encodeURIComponent(entry.vin)}`;
		return `${PAGES}/lost${query}#${REPORT_ANCHOR}`;
	}

	// The VIN a tag-form link carries in its address (tagFormUrl), cleaned as the form takes it; "" when there is none.
	/**
	 * @param {string | undefined} search
	 * @returns {string}
	 */
	function reportVin(search) {
		const vin = (new URLSearchParams(search || "").get("vin") || "").replace(/[\s-]/g, "").toUpperCase();
		return /^[A-Z0-9]{6,19}$/.test(vin) ? vin : "";
	}

	// The lost-VIN page's groups and totals come from the API (missing_groups), which sums every range.
	// The search parameters that list one lost-VIN group's ranges (the API's missing_groups entry): its market, and its
	// model year when known. An Australian answer also carries the cars whose year isn't known: rangesOf picks the group's.
	/**
	 * @param {MarketYear} group
	 * @returns {string}
	 */
	function groupQuery(group) {
		const params = new URLSearchParams({ missing: "1", market: MARKET_NAMES[group.market] || group.market });
		if (group.model_year) {
			params.set("from", group.model_year);
			params.set("to", group.model_year);
		}
		return params.toString();
	}

	/**
	 * @template {MarketYear} T
	 * @param {T[]} entries
	 * @param {MarketYear} group
	 * @returns {T[]}
	 */
	function rangesOf(entries, group) {
		return entries.filter((e) => e.market === group.market && e.model_year === group.model_year);
	}

	// --- the address: a filtered view is shareable -----------------------------------------------------------

	/**
	 * @param {string | undefined} search
	 * @returns {Filter}
	 */
	function parseState(search) {
		const params = new URLSearchParams(search || "");
		const state = emptyFilter();
		for (const key of /** @type {const} */ (["model", "market", "region"])) {
			state[key] = params
				.getAll(key)
				.flatMap((v) => v.split(","))
				.map((v) => v.trim())
				.filter(Boolean);
		}
		for (const key of /** @type {const} */ (["from", "to"])) {
			const year = (params.get(key) || "").trim();
			state[key] = YEAR_PATTERN.test(year) ? year : "";
		}
		return state;
	}

	/**
	 * @param {Filter} state
	 * @returns {string}
	 */
	function stateQuery(state) {
		const params = new URLSearchParams();
		for (const key of STATE_KEYS) {
			const value = state[key];
			if (Array.isArray(value))
				value.forEach((v) => {
					params.append(key, v);
				});
			else if (value) params.set(key, value);
		}
		const query = params.toString();
		return query ? `?${query}` : "";
	}

	// --- tables and CSV -----------------------------------------------------------------------------------------

	/**
	 * @param {unknown} value
	 * @returns {string}
	 */
	function csvCell(value) {
		let text = value === null || value === undefined ? "" : String(value);
		if (FORMULA_START.test(text)) text = `'${text}`;
		return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
	}

	/**
	 * @param {readonly string[]} header
	 * @param {unknown[][]} rows
	 * @returns {string}
	 */
	function toCsv(header, rows) {
		return [header, ...rows].map((r) => r.map(csvCell).join(",")).join("\r\n");
	}

	// A facet's table: one row per value, with its cars and share of the filtered total.
	/**
	 * @param {Stats} stats
	 * @param {keyof StatsFacets} facet
	 * @param {Filter} filter
	 * @returns {Table}
	 */
	function facetTable(stats, facet, filter) {
		const entries = facetTotals(stats, facet, filter);
		const total = entries.reduce((n, e) => n + e.count, 0);
		const columns = facetColumns(facet);
		return {
			header: [...columns.map((c) => c.title), __("Cars"), __("Share")],
			rows: entries.map((e) => [...columns.map((c) => /** @type {AnyValue} */ (e.value)[c.key] ?? ""), e.count, percent(e.count, total)]),
		};
	}

	/**
	 * @param {string} facet
	 * @returns {{key: "paint" | "interior" | "code" | "name", title: string}[]}
	 */
	function facetColumns(facet) {
		if (facet === "colours")
			return [
				{ key: "paint", title: __("Paint") },
				{ key: "interior", title: __("Interior") },
			];
		if (facet === "paint" || facet === "interior" || facet === "options")
			return [
				{ key: "code", title: __("Code") },
				{ key: "name", title: __("Name") },
			];
		/** @type {Record<string, string>} */
		const titles = {
			line: __("Model line"),
			transmission: __("Transmission"),
			month: __("Build month"),
			rarity: __("Exact-spec run"),
			generation: __("Generation"),
			option_records: __("Option contents"),
		};
		return [{ key: "name", title: titles[facet] || __("Value") }];
	}

	// Every filtered car group as flat rows: year, model, region, market, value, cars.
	/**
	 * @param {Stats} stats
	 * @param {keyof StatsFacets} facet
	 * @param {Filter} filter
	 * @returns {Table}
	 */
	function rawTable(stats, facet, filter) {
		const columns = facetColumns(facet);
		const values = stats.facets[facet].values;
		return {
			header: [__("Model year"), __("Model"), __("Region"), __("Market"), ...columns.map((c) => c.title), __("Cars")],
			rows: filtered(stats, facet, filter).map((row) => {
				const region = /** @type {StatsRegion} */ (stats.regions[row[REGION]]);
				const value = /** @type {AnyValue} */ (values[row[VALUE]]);
				return [
					/** @type {string} */ (stats.years[row[YEAR]]),
					/** @type {string} */ (stats.models[row[MODEL]]),
					region.name,
					region.market,
					...columns.map((c) => value[c.key] ?? ""),
					row[CARS],
				];
			}),
		};
	}

	// Where the names on the page come from, by what is named.
	/** @type {Record<string, string>} */
	const NAMED = {
		models: __("models and trims"),
		grades: __("grades"),
		paint: __("paints"),
		interior: __("interiors"),
		options: __("options"),
	};
	/**
	 * @param {Stats} stats
	 * @returns {string}
	 */
	function nameSourcesText(stats) {
		const cited = Object.entries(stats.name_sources || {})
			.filter(([kind, sources]) => NAMED[kind] && sources.length)
			.map(([kind, sources]) => `${NAMED[kind]}: ${sources.join(", ")}`);
		return cited.length ? __("Name sources: {0}.", [cited.join("; ")]) : "";
	}

	/** @type {typeof globalThis & {VinStatsCore: StatsCoreApi}} */ (globalThis).VinStatsCore = Object.freeze({
		nameSourcesText,
		MODEL_ORDER,
		OTHER,
		formatNumber,
		percent,
		modelSlot,
		orderedModels,
		emptyFilter,
		rowTest,
		summary,
		regionTotals,
		countryTotals,
		facetTotals,
		label,
		topWithOther,
		modelsByYear,
		regionsByYear,
		facetShareByYear,
		monthsByModel,
		colourMatrix,
		marketTree,
		rarityTotals,
		highlights,
		optionsByRegion,
		itemByRegion,
		searchRows,
		sortRows,
		SEARCH_COLUMNS,
		searchParams,
		builtLabel,
		carCells,
		missingCells,
		tagFormUrl,
		reportVin,
		REPORT_ANCHOR,
		groupQuery,
		rangesOf,
		MARKET_NAMES,
		TAG_ADDRESS,
		SEARCH_FIELDS,
		SORT_TITLES,
		SERIES_NAMES,
		BREAKDOWN_TITLES,
		parseSearch,
		hasSearch,
		addressQuery,
		shareLabel,
		narrowBy,
		exportHref,
		PAGES,
		asked,
		parseState,
		stateQuery,
		csvCell,
		toCsv,
		facetTable,
		rawTable,
	});
})();
