// SPDX-License-Identifier: AGPL-3.0-or-later
// VIN Storyteller: pure helpers (no DOM). Loaded as a plain script before storyteller.js, and by the
// Node unit tests; exposes globalThis.VinStorytellerCore.

/** @typedef {{code: string, description: string, source?: string}} Coded A factory code, what it means and where that name comes from */
/** @typedef {{position: number, total: number}} Position */
/** @typedef {{model: string, count: number}} ModelCount */
/** @typedef {{scope: string, total: number, by_model: ModelCount[], description: string}} Breakdown */
/** @typedef {{scope: string, total: number, tier: string, description: string, tier_name: string}} Rarity */
/** @typedef {{kind: string, title: string, url: string | null, date: string | null, source: string | null, provenance: string}} HistoryRecord */
/**
 * @typedef {{
 *   vin: string, provenance: string, history: HistoryRecord[], model_year: string, manufacturer: string,
 *   model: string, trim: string, exterior: Coded, interior: Coded, equipment: Coded, built: string,
 *   built_in_period: number, built_in_month: number, year_started: string, model_started: string,
 *   in_year: Position, in_model: Position, in_colour: Position, among_identical: Position, partial: boolean,
 *   classification: Coded, model_code: string, in_interior: Position, in_colours: Position, line_code: string,
 *   built_code: string, series: string, equipment_items: Coded[], features: string[], breakdowns: Breakdown[],
 *   equipment_source: string, name_source?: string, vehicle_name: string, rarities: Rarity[], rarest: string | null,
 * }} Story A story, as the API answers it (story.Story.as_dict)
 */
/** @typedef {{manufacturer: string, name: string, source?: string}} MakerName */
/** @typedef {{code: string, description: string, count: number}} Pairing */
/** @typedef {{classification: Coded, model_year: string, items: Coded[], cars: number, source: string}} OptionFit */
/** @typedef {{description: string, cars: number, decoded: boolean}} CatalogueItem */
/** @typedef {{name: string, model_code: string, count: number, source?: string}} LineCount */
/** @typedef {{model_year: string, count: number}} YearCount */
/** @typedef {{source: string, cars: number, listed: number, by_line: LineCount[], first_built: string, last_built: string, items: CatalogueItem[]}} CatalogueOption */
/**
 * @typedef {{
 *   kind: string, code: string, model_code: string, description: string, names: MakerName[], total: number,
 *   by_model: ModelCount[], by_year: YearCount[], by_line: LineCount[], first_built: string, last_built: string, pairings: Pairing[],
 *   fits: OptionFit[], same_paint: string[], catalogue: CatalogueOption | null, source?: string, basis?: string,
 * }} CodePage
 */
/** @typedef {{code: string, model_code: string, description: string, total: number, by_model: ModelCount[], catalogue_cars: number}} CodeIndexEntry */
/** @typedef {{kind: string, code: string, model: string, invalid?: boolean}} CodeRoute */
/** @typedef {{count: string, state: string, ready: boolean, message: string}} VinCheck */
/** @typedef {{mitsubishi_name?: string, name?: string, description?: string, dodge_name?: string, colour?: string, material?: string, finish?: string, model_years?: string[], hex?: string, sampled_hex?: string, same_paint_as?: string}} SwatchInfo A code's entry in swatches.json */
/** @typedef {{paint?: Record<string, SwatchInfo>, interior?: Record<string, SwatchInfo>}} SwatchData */
/** @typedef {{code: string, also: string[], name: string, dodge_name: string, detail: string, years: string, hex: string, total: number, by_model: ModelCount[]}} ChartEntry A chart card */
/** @typedef {{kind: string, code: string, description: string, make?: string}} SwatchRequest */
/**
 * @typedef {{
 *   CODE_KINDS: readonly string[], KIND_NAMES: Record<string, string>, KIND_PLURALS: Record<string, string>,
 *   referenceSource: (story: Story) => string, formatReference: (hex: string | null | undefined) => string,
 *   storyAddress: (origin: string | null | undefined, vin: string) => string,
 *   shareHref: (origin: string | null | undefined, vin: string) => string,
 *   sheetRows: (story: Story) => [string, string][], CHART_SORTS: Record<string, string>,
 *   yearsText: (years: string[] | null | undefined) => string, hueKey: (hex: string | null | undefined) => [number, number, number],
 *   chartEntries: (kind: "paint" | "interior", codes: CodeIndexEntry[] | null | undefined, data: SwatchData | null | undefined, sort?: string) => ChartEntry[],
 *   chartCardParts: (card: ChartEntry) => {codes: string, name: string, dodge: string, detail: string, years: string, cars: string, models: string},
 *   indexHref: (kind: string) => string,
 *   codeHref: (kind: string, rawCode: unknown, rawModel: unknown, style?: string) => string | null,
 *   exploreHref: (story: Story | null | undefined, kind: string) => string | null,
 *   parseCodeRoute: (pathname: unknown, search: string | undefined) => CodeRoute | null,
 *   codeTitle: (page: CodePage) => string, codeNamesText: (page: CodePage) => string,
 *   nameSourceText: (source: string | undefined) => string, namesSourceText: (names: Coded[]) => string, codeSourceText: (page: CodePage) => string,
 *   spanText: (page: {first_built?: string, last_built?: string}) => string,
 *   shareText: (count: number, total: number) => string, pairingText: (p: Pairing) => string,
 *   fitParts: (fit: OptionFit) => {grade: string, items: string[], cars: string},
 *   indexEntryParts: (entry: CodeIndexEntry) => {code: string, description: string, total: string, models: string},
 *   catalogueParts: (catalogue: CatalogueOption) => {total: string, label: string, span: string, lines: [string, string, string][], rule: string, items: string[], some: string[], source: string},
 *   equipmentHeading: (story: Story) => string, equipmentCodeText: (story: Story) => string,
 *   normalizeVin: (raw: unknown) => string, normalizeName: (raw: unknown) => string,
 *   isValidVin: (vin: string) => boolean, isChassisNumber: (raw: unknown) => boolean, isFrameNumber: (raw: unknown) => boolean,
 *   vinFromAddress: (search: string | undefined) => string, keyLabel: (key: string) => string,
 *   vinCheck: (raw: unknown) => VinCheck, isSafeUrl: (url: unknown) => boolean,
 *   formatNumber: (n: number | string) => string, positionText: (p: Position) => string, codedText: (c: Coded) => string,
 *   builtText: (story: Story) => string, provenanceText: (p: string) => string,
 *   modelCountText: (c: ModelCount) => string, modelNoun: (c: ModelCount) => string, listText: (items: string[]) => string,
 *   breakdownParts: (b: Breakdown) => {total: string, label: string, models: string},
 *   equipmentItemsText: (items: Coded[]) => string[], equipmentSourceText: (source: string) => string,
 *   featuresText: (features: string[] | null | undefined) => string[],
 *   badgeParts: (rarity: Rarity) => {tier: string, count: string, scope: string},
 *   dateText: (day: string | null | undefined) => string,
 *   builtLabel: (story: Story, kind: "period" | "month") => string,
 *   historyParts: (record: HistoryRecord) => {meta: string, title: string, url: string | null, source: string},
 *   timelineText: (story: Story) => string, swatchesShown: (story: Story) => boolean,
 *   swatchRequests: (story: Story) => SwatchRequest[],
 * }} StoryCoreApi The API on globalThis.VinStorytellerCore
 */
(() => {
	"use strict";

	const VIN_PATTERN = /^[A-HJ-NPR-Z0-9]{17}$/;
	const SAFE_URL = /^https?:\/\/[^\s<>"']+$/i;

	/** @type {Record<string, string>} */
	// Visitor-facing text goes through __() (translate.js, loaded first), so the pages can be translated later.
	const HISTORY_KINDS = {
		auction: __("Auction"),
		photo: __("Photos"),
		sale: __("Sale"),
		registration: __("Registration"),
		service: __("Service"),
		article: __("Article"),
		other: __("Record"),
	};
	/** @type {Record<string, string>} */
	const PROVENANCE_NAMES = {
		"CAPS 1999": __("Mitsubishi's factory production record (the 1999 CAPS export)"),
		"CAPS 2004": __("Mitsubishi's factory production record (the 2004 CAPS build, which holds cars the 1999 export lost)"),
		"ASA Japan 2008": __("Mitsubishi's factory record of every Japanese-market GTO (the 2008 ASA Japan parts catalogue)"),
		"PartsSouq EU": __("Mitsubishi's European parts catalogue, read per VIN on PartsSouq in November 2026"),
	};
	// Where a car's own option list was read (VehicleOption.Source), when it stands in for the catalogue's contents.
	/** @type {Record<string, string>} */
	const OPTION_SOURCES = {
		"PartsSouq 2026-11": __("this car's own page in Mitsubishi's online parts catalogue (PartsSouq, November 2026)"),
	};
	// Model.Model as a count: "1 GTO", "2 Stealths".
	/** @type {Record<string, string>} */
	const MODEL_PLURALS = { "3000GT": __("3000GTs"), Stealth: __("Stealths"), GTO: __("GTOs") };
	const LOCALE = "en-CA";
	const VIN_LENGTH = 17;
	const LOOK_ALIKES = /[IOQ]/;
	const NOT_VIN_CHARACTER = /[^A-Z0-9]/;
	// Japanese-market GTO chassis number (Z15A-/Z16A- and seven digits): not a VIN, and not in the record yet.
	const CHASSIS = /^Z1[56]A-?[0-9]{7}$/;
	const CHASSIS_SO_FAR = /^Z(1([56](A(-?[0-9]{0,7})?)?)?)?$/;
	// Export-market 3000GT frame number (1992-94 cars, e.g. DMNZ16APY00001): 14 characters, dashes ignored.
	const FRAME = /^(?=[A-Z0-9]{14}$)[A-Z]{2,3}Z16A[A-Z0-9]+$/;
	/**
	 * @param {unknown} raw
	 * @returns {boolean}
	 */
	const isFrameNumber = (raw) => FRAME.test(normalizeVin(raw).replace(/-/g, ""));

	/**
	 * @param {unknown} raw
	 * @returns {string}
	 */
	const normalizeVin = (raw) => String(raw ?? "").replace(/\s+/g, "").toUpperCase();
	const NAME_MAX = 100; // StoriesTold.Name
	// The visitor's name as logged with their story: whitespace collapsed; "" when blank or too long.
	/**
	 * @param {unknown} raw
	 * @returns {string}
	 */
	const normalizeName = (raw) => {
		const name = String(raw ?? "").trim().replace(/\s+/g, " ");
		return name.length <= NAME_MAX ? name : "";
	};
	/**
	 * @param {string} vin
	 * @returns {boolean}
	 */
	const isValidVin = (vin) => VIN_PATTERN.test(vin);
	/**
	 * @param {unknown} raw
	 * @returns {boolean}
	 */
	const isChassisNumber = (raw) => CHASSIS.test(normalizeVin(raw));
	// A VIN, chassis or frame number handed in the address (?vin=…, e.g. from the stats page's search), or "".
	/**
	 * @param {string | undefined} search
	 * @returns {string}
	 */
	const vinFromAddress = (search) => {
		const vin = normalizeVin(new URLSearchParams(search || "").get("vin"));
		return isValidVin(vin) || isChassisNumber(vin) || isFrameNumber(vin) ? vin : "";
	};
	/**
	 * @param {unknown} url
	 * @returns {boolean}
	 */
	const isSafeUrl = (url) => typeof url === "string" && SAFE_URL.test(url);
	/**
	 * @param {number | string} n
	 * @returns {string}
	 */
	const formatNumber = (n) => Number(n).toLocaleString(LOCALE);
	/**
	 * @param {Position} p
	 * @returns {string}
	 */
	const positionText = (p) => __("#{0} of {1}", [formatNumber(p.position), formatNumber(p.total)]);
	const UNDECODED = "MISSING"; // the record's placeholder for a code nobody has deciphered yet
	/**
	 * @param {Coded} c
	 * @returns {string}
	 */
	const codedText = (c) => {
		// No code: a car on record from another source than the factory export, or an item of a car's own option
		// list, which the catalogue page names without item codes.
		if (!c.code) return c.description && c.description !== UNDECODED ? c.description : __("Not known");
		// The record leaves some descriptions blank instead of writing its placeholder: a blank is undecoded too.
		return !c.description || c.description === UNDECODED
			? __("Not yet decoded · {0}", [c.code])
			: `${c.description} · ${c.code}`;
	};
	// The "Built in …" line, or for a car that isn't in the factory export, where its record came from.
	// A car from a parts catalogue's vehicle page has its codes (and usually its build month), but still no place
	// in the factory counts.
	/**
	 * @param {Story} story
	 * @returns {string}
	 */
	const builtText = (story) => {
		if (!story.partial) return __("Built in {0}.", [story.built]);
		const source = PROVENANCE_NAMES[story.provenance] || story.provenance;
		if (story.built || story.exterior?.code) {
			const uncounted = __("Not in Mitsubishi's factory export: this car is on record from {0}, so it isn't counted in the production totals.", [source]);
			return story.built ? `${__("Built in {0}.", [story.built])} ${uncounted}` : uncounted;
		}
		return __("Not in Mitsubishi's factory export: this car is on record from {0}, so its build date, colours and equipment aren't known yet.", [source]);
	};
	/**
	 * @param {string} p
	 * @returns {string}
	 */
	const provenanceText = (p) => __("Production record source: {0}.", [PROVENANCE_NAMES[p] || p]);
	// A model count's noun alone: "3000GT", "Stealths".
	/**
	 * @param {ModelCount} c
	 * @returns {string}
	 */
	const modelNoun = (c) => (c.count === 1 ? c.model : MODEL_PLURALS[c.model] || c.model);
	/**
	 * @param {ModelCount} c
	 * @returns {string}
	 */
	const modelCountText = (c) =>
		`${formatNumber(c.count)} ${modelNoun(c)}`;
	// "and"-joined list: "a", "a and b", "a, b and c".
	/**
	 * @param {string[]} items
	 * @returns {string}
	 */
	const listText = (items) =>
		items.length < 2 ? items.join("") : __("{0} and {1}", [items.slice(0, -1).join(", "), items[items.length - 1]]);
	// One cross-model line: the total sharing it and, when more than one model does, of which models.
	/**
	 * @param {Breakdown} b
	 * @returns {{total: string, label: string, models: string}}
	 */
	function breakdownParts(b) {
		let models = "";
		if (b.by_model.length > 1) models = __("of which {0}", [listText(b.by_model.map(modelCountText))]);
		else if (b.by_model.length === 1 && b.total > 1) {
			const only = /** @type {ModelCount} */ (b.by_model[0]).model;
			models = __("all {0}", [MODEL_PLURALS[only] || only]);
		}
		const label = b.total === 1 ? __("car {0}", [b.description]) : __("cars {0}", [b.description]);
		return { total: formatNumber(b.total), label, models };
	}
	// What the record key is called: a VIN, a JDM chassis number or an export frame number.
	/**
	 * @param {string} key
	 * @returns {string}
	 */
	const keyLabel = (key) => (key.length === 17 ? __("VIN") : /^Z1[56]A-/.test(key) ? __("Chassis number") : __("Frame number"));
	// What the equipment code fits, item by item, for the spec table.
	/**
	 * @param {Coded[]} items
	 * @returns {string[]}
	 */
	const equipmentItemsText = (items) => items.map(codedText);
	// Where the option contents came from, when it isn't Mitsubishi's per-grade catalogue entry ('' when it is).
	/**
	 * @param {string} source
	 * @returns {string}
	 */
	const equipmentSourceText = (source) =>
		source ? __("Option contents from {0}.", [OPTION_SOURCES[source] || source]) : "";
	// Factory-fitted equipment the parts catalogue gives the car's grade and build date (e.g. headlamp washers).
	/**
	 * @param {string[] | null | undefined} features
	 * @returns {string[]}
	 */
	const featuresText = (features) => (features || []).map((f) => __("{0} · fitted at the factory (parts catalogue)", [f]));

	// What is wrong with a VIN as typed so far, or "" when nothing is.
	/**
	 * @param {string} vin
	 * @returns {string}
	 */
	function vinProblem(vin) {
		if (NOT_VIN_CHARACTER.test(vin)) return __("Use letters and numbers only.");
		if (LOOK_ALIKES.test(vin)) return __("VINs never contain I, O or Q. Did you mean 1 or 0?");
		return vin.length > VIN_LENGTH ? __("That's more than {0} characters.", [VIN_LENGTH]) : "";
	}

	// Live feedback while typing: the count so far and, once something is wrong, why. `ready` means the VIN
	// can be looked up; nothing here blocks submitting (the submit handler validates again).
	/**
	 * @param {unknown} raw
	 * @returns {VinCheck}
	 */
	function vinCheck(raw) {
		const vin = normalizeVin(raw);
		if (CHASSIS.test(vin)) return { count: __("JDM chassis"), state: "ready", ready: true, message: "" };
		if (isFrameNumber(vin)) return { count: __("frame no."), state: "ready", ready: true, message: "" };
		if (vin.length > 1 && CHASSIS_SO_FAR.test(vin)) {
			return { count: __("chassis?"), state: "typing", ready: false, message: "" };
		}
		const count = `${vin.length} / ${VIN_LENGTH}`;
		const message = vinProblem(vin);
		if (message) return { count, state: "bad", ready: false, message };
		if (vin.length === VIN_LENGTH) return { count, state: "ready", ready: true, message: "" };
		return { count, state: vin.length ? "typing" : "empty", ready: false, message: "" };
	}

	/**
	 * @param {Rarity} rarity
	 * @returns {{tier: string, count: string, scope: string}}
	 */
	function badgeParts(rarity) {
		return {
			tier: rarity.tier_name || rarity.tier, // the tier's name comes with the story (story.RARITY_TIERS)
			count: __("1 of {0}", [formatNumber(rarity.total)]),
			scope: rarity.description,
		};
	}

	// A stored day (2021-05-01) as a reader writes it (May 1, 2021), in the page's language; anything else stays as it is.
	/**
	 * @param {string | null | undefined} day
	 * @returns {string}
	 */
	function dateText(day) {
		const text = String(day || "");
		const at = /^\d{4}-\d{2}-\d{2}$/.test(text) ? new Date(`${text}T00:00:00Z`) : null;
		if (!at || Number.isNaN(at.getTime())) return text;
		return at.toLocaleDateString(LOCALE, { dateStyle: "long", timeZone: "UTC" });
	}

	/**
	 * @param {HistoryRecord} record
	 * @returns {{meta: string, title: string, url: string | null, source: string}}
	 */
	function historyParts(record) {
		return {
			meta: [dateText(record.date), HISTORY_KINDS[record.kind] || HISTORY_KINDS.other].filter(Boolean).join(" · "),
			title: record.title,
			url: isSafeUrl(record.url) ? record.url : null,
			source: [record.source && __("Source: {0}", [record.source]), record.provenance && __("Added by: {0}", [record.provenance])]
				.filter(Boolean)
				.join(" · "),
		};
	}

	/**
	 * @param {Story} story
	 * @returns {string}
	 */
	function timelineText(story) {
		return __("Production for the {0} model year started in {1}, and the first {2} came off the line in {3}. A production period is about one third of a month, or approximately 10 days.", [
			story.model_year,
			story.year_started,
			story.vehicle_name,
			story.model_started,
		]);
	}

	// Per-code pages (card 330): /storyteller/paint, /storyteller/interior and /storyteller/option, each an index
	// and, given a code, that code's page. A code is addressed by query (?code=T87, and &model=Z16A for an option),
	// which the public site router serves today, or by path (/storyteller/paint/T87, /storyteller/option/Z16A/302)
	// once it serves dynamic routes; both are read, and links are written in the page's data-code-routes style.
	const CODES_PATH = "/storyteller";
	const CODE_KINDS = Object.freeze(["paint", "interior", "option"]);
	/** @type {Record<string, string>} */
	const KIND_NAMES = Object.freeze({ paint: __("Paint"), interior: __("Interior"), option: __("Option") });
	/** @type {Record<string, string>} */
	const KIND_PLURALS = Object.freeze({ paint: __("Paint codes"), interior: __("Interior codes"), option: __("Option codes") });
	// What CAPS writes when it holds no code for a car; never a code page.
	/** @type {Record<string, string>} */
	const PLACEHOLDERS = { paint: "EXT", interior: "INT", option: "EQU" };
	const CODE = /^[A-Z0-9]{2,4}$/;
	const MODEL_CODE = /^[A-Z][0-9]{2}[A-Z]$/;
	const ROUTE = /^\/storyteller\/(paint|interior|option)(?:\/([^?#]*))?$/;
	/**
	 * @param {unknown} raw
	 * @returns {string}
	 */
	const canonical = (raw) => String(raw ?? "").trim().toUpperCase();
	/**
	 * @param {string} segment
	 * @returns {string}
	 */
	const decoded = (segment) => {
		try {
			return decodeURIComponent(segment);
		} catch {
			return ""; // a malformed escape is no code
		}
	};
	/**
	 * @param {string} kind
	 * @param {string} code
	 * @returns {boolean}
	 */
	const isCode = (kind, code) => CODE_KINDS.includes(kind) && CODE.test(code) && code !== PLACEHOLDERS[kind];

	// The address of a kind's index.
	/**
	 * @param {string} kind
	 * @returns {string}
	 */
	const indexHref = (kind) => `${CODES_PATH}/${kind}`;

	// The address of a code's page, or null when it has none (no code, a not-recorded placeholder, an option with no
	// model code).
	// Links from a story to the stats page's search (card 391): the cars built exactly like it (its identical-car
	// count: same model year, model line, paint code, interior and option), and the cars built in the same production
	// period or month. null when the story lacks what the search needs (a partial record).
	const STATS_PATH = "/storyteller/stats";
	const STORY_CODE = /^[A-Z0-9-]{1,8}$/;
	const BUILT = /^[0-9]{4}[0-3]$/;

	// The search for the cars built exactly like this one.
	/**
	 * @param {Story} story
	 * @returns {Record<string, string> | null}
	 */
	function twinsSearch(story) {
		const codes = [story.exterior?.code, story.interior?.code, story.equipment?.code].map((code) => code || "");
		if (!codes.every((code) => STORY_CODE.test(code)) || !/^[0-9]{4}$/.test(story.model_year || "")) return null;
		const [paint = "", interior = "", option = ""] = codes;
		return {
			from: story.model_year,
			to: story.model_year,
			find_line: story.line_code,
			find_paint: paint,
			find_interior: interior,
			find_option: option,
			find_exact: "1",
			find_sort: "vin",
		};
	}

	// The market a story's own counts stay within; the breakdowns below them cover every market.
	/** @type {Record<string, string>} */
	const SERIES_MARKETS = { us: __("for North America"), jdm: __("for Japan"), export: __("for the export markets"), au: __("for Australia") };
	/**
	 * @param {Story} story
	 * @param {"period" | "month"} kind
	 * @returns {string}
	 */
	function builtLabel(story, kind) {
		const label = kind === "period" ? __("built in the same production period") : __("built in the same production month");
		return [label, SERIES_MARKETS[story.series || ""]].filter(Boolean).join(" ");
	}

	// The search for the cars built in the same production period, or the same month.
	/**
	 * @param {Story} story
	 * @param {string} kind
	 * @returns {Record<string, string> | null}
	 */
	function builtSearch(story, kind) {
		if (!BUILT.test(story.built_code || "")) return null;
		const built = kind === "period" ? story.built_code : story.built_code.slice(0, 4);
		const series = /^[a-z]{2,6}$/.test(story.series || "") ? { find_series: story.series } : {};
		return { find_built_from: built, find_built_to: built, ...series, find_sort: "built" };
	}

	/**
	 * @param {Story | null | undefined} story
	 * @param {string} kind
	 * @returns {string | null}
	 */
	function exploreHref(story, kind) {
		if (!story || story.partial || !STORY_CODE.test(story.line_code || "")) return null;
		let search = /** @type {Record<string, string> | null} */ (null);
		if (kind === "twins") search = twinsSearch(story);
		else if (kind === "period" || kind === "month") search = builtSearch(story, kind);
		return search && `${STATS_PATH}?${new URLSearchParams(search).toString()}#find`;
	}

	/**
	 * @param {string} kind
	 * @param {unknown} rawCode
	 * @param {unknown} rawModel
	 * @param {string} [style]
	 * @returns {string | null}
	 */
	function codeHref(kind, rawCode, rawModel, style = "query") {
		const code = canonical(rawCode);
		const model = canonical(rawModel);
		if (!isCode(kind, code)) return null;
		if (kind === "option" && !MODEL_CODE.test(model)) return null;
		if (style === "path") {
			return kind === "option" ? `${indexHref(kind)}/${model}/${code}` : `${indexHref(kind)}/${code}`;
		}
		const query = kind === "option" ? `model=${model}&code=${code}` : `code=${code}`;
		return `${indexHref(kind)}?${query}`;
	}

	// The code and option model an address names: in its path (/option/<model>/<code>, /paint/<code>), else its query.
	/**
	 * @param {string} kind
	 * @param {string[]} segments
	 * @param {URLSearchParams} params
	 * @returns {{code: string, model: string}}
	 */
	function routeCodes(kind, segments, params) {
		const [first = "", second = ""] = segments;
		if (kind !== "option") return { code: segments.length ? first : canonical(params.get("code")), model: "" };
		if (segments.length) return { code: second, model: first };
		return { code: canonical(params.get("code")), model: canonical(params.get("model")) };
	}

	// What a code page's address asks for: { kind, code, model } (code "" for the kind's index, and `invalid` when the
	// address names something that can't be a code), or null when it isn't a code page's address.
	/**
	 * @param {unknown} pathname
	 * @param {string | undefined} search
	 * @returns {CodeRoute | null}
	 */
	function parseCodeRoute(pathname, search) {
		const match = ROUTE.exec(String(pathname ?? "").replace(/\/+$/, ""));
		if (!match) return null;
		const kind = /** @type {string} */ (match[1]);
		const segments = (match[2] || "").split("/").filter(Boolean).map((s) => canonical(decoded(s)));
		const { code, model } = routeCodes(kind, segments, new URLSearchParams(search || ""));
		if (!segments.length && !code && !model) return { kind, code: "", model: "" };
		const valid = isCode(kind, code) && (kind !== "option" || MODEL_CODE.test(model));
		return valid ? { kind, code, model } : { kind, code: "", model: "", invalid: true };
	}

	// A code page's heading: "Paint T87 · Fiji Blue", "Option 302 · Z16A".
	/**
	 * @param {CodePage} page
	 * @returns {string}
	 */
	function codeTitle(page) {
		const label = `${KIND_NAMES[page.kind] || page.kind} ${page.code}`;
		if (page.kind === "option") return `${label} · ${page.model_code}`;
		return page.description && page.description !== UNDECODED ? `${label} · ${page.description}` : label;
	}

	// What the code is called: a paint by each manufacturer, else its description, else not decoded yet.
	/**
	 * @param {CodePage} page
	 * @returns {string}
	 */
	function codeNamesText(page) {
		const also = page.same_paint?.length ? ` · ${__("Also recorded as {0}", [page.same_paint.join(", ")])}` : "";
		if (page.names?.length) return page.names.map((n) => `${n.manufacturer}: ${n.name}`).join(" · ") + also;
		if (page.description && page.description !== UNDECODED) return page.description + also;
		if (page.catalogue?.items?.some((item) => item.decoded)) return __("Decoded from the parts catalogue, below.") + also;
		return __("Not yet decoded. If you know what this code means, please email storyteller@3shub.com.") + also;
	}

	// Where a paint's or interior's name comes from: the codes are Mitsubishi's, the names often aren't.
	/**
	 * @param {string | undefined} source
	 * @returns {string}
	 */
	const nameSourceText = (source) => (source ? __("Name source: {0}", [source]) : "");
	// The sources of several names listed together, each once.
	/**
	 * @param {Coded[]} names
	 * @returns {string}
	 */
	const sourcesOf = (names) => [...new Set(names.map((n) => n.source).filter(Boolean))].join(", ");
	/**
	 * @param {Coded[]} names
	 * @returns {string}
	 */
	const namesSourceText = (names) => nameSourceText(sourcesOf(names));

	// A code page's source line: one source, or each manufacturer's where they differ, and the evidence in words.
	/**
	 * @param {CodePage} page
	 * @returns {string}
	 */
	function codeSourceText(page) {
		const named = (page.names || []).filter((n) => n.source);
		const same = new Set(named.map((n) => n.source)).size === 1;
		const source = same ? named[0]?.source : named.map((n) => `${n.manufacturer}: ${n.source}`).join(" · ");
		return [nameSourceText(source || page.source), page.basis].filter(Boolean).join(". ");
	}

	/**
	 * @param {{first_built?: string, last_built?: string}} page
	 * @returns {string}
	 */
	function spanText(page) {
		if (!page.first_built) return "";
		if (page.first_built === page.last_built) return __("Every one was built in {0}.", [page.first_built]);
		return __("The first was built in {0}, and the last in {1}.", [page.first_built, page.last_built]);
	}

	// A share of the code's total: "48%", or "0.4%" under ten percent.
	/**
	 * @param {number} count
	 * @param {number} total
	 * @returns {string}
	 */
	function shareText(count, total) {
		if (!total) return "";
		const share = (count * 100) / total;
		return `${share.toFixed(share < 10 ? 1 : 0)}%`;
	}

	// A paint's interior or an interior's paint on a code page.
	/**
	 * @param {Pairing} p
	 * @returns {string}
	 */
	const pairingText = (p) => {
		if (!p.code) return __("Not on record");
		return p.description === UNDECODED ? p.code : `${p.description} · ${p.code}`;
	};

	// What an option code fits for one grade and model year.
	/**
	 * @param {OptionFit} fit
	 * @returns {{grade: string, items: string[], cars: string}}
	 */
	function fitParts(fit) {
		return {
			grade: `${fit.model_year} · ${codedText(fit.classification)}`,
			items: fit.items.map(codedText),
			cars: fit.cars === 1 ? __("1 car built so") : __("{0} cars built so", [formatNumber(fit.cars)]),
		};
	}

	// One row of a kind's index. Cars on record from a parts catalogue are counted apart from the factory total.
	/**
	 * @param {CodeIndexEntry} entry
	 * @returns {{code: string, description: string, total: string, models: string}}
	 */
	function indexEntryParts(entry) {
		const count = formatNumber(entry.catalogue_cars);
		let catalogue = "";
		if (entry.catalogue_cars) {
			catalogue = entry.total
				? __("{0} more on record from the parts catalogue", [count])
				: __("{0} on record from the parts catalogue", [count]);
		}
		return {
			code: entry.model_code ? `${entry.code} · ${entry.model_code}` : entry.code,
			description: entry.description === UNDECODED ? __("Not yet decoded") : entry.description,
			total: formatNumber(entry.total),
			models: [listText(entry.by_model.map(modelCountText)), catalogue].filter(Boolean).join("; "),
		};
	}

	// An option code's cars on record from a parts catalogue (card 388), decoded from their own option lists by
	// the 3-cars rule: an item counts when at least CATALOGUE_MIN_CARS of the cars, and at least half, list it.
	const CATALOGUE_MIN_CARS = 3;
	/** @type {Record<string, string>} */
	const CATALOGUE_SOURCES = {
		"PartsSouq 2026-11": __("each car's own page in Mitsubishi's online parts catalogue (PartsSouq, November 2026)"),
	};
	/**
	 * @param {CatalogueOption} catalogue
	 * @returns {{total: string, label: string, span: string, lines: [string, string, string][], rule: string, items: string[], some: string[], source: string}}
	 */
	function catalogueParts(catalogue) {
		const listed = catalogue.listed;
		/** @param {CatalogueItem} item */
		const itemText = (item) =>
			item.cars === listed
				? item.description
				: __("{0} · {1} of {2} cars", [item.description, formatNumber(item.cars), formatNumber(listed)]);
		const decoded = catalogue.items.filter((item) => item.decoded);
		/** @type {string} */
		let rule;
		if (listed < CATALOGUE_MIN_CARS) {
			rule = __("Too few of these cars have their own option list to decode the code: it takes at least {0}.", [CATALOGUE_MIN_CARS]);
		} else if (!decoded.length) {
			rule = __("The {0} cars' own option lists agree on no item, so the code is not decoded yet.", [formatNumber(listed)]);
		} else {
			rule = __("What it fits, from the {0} cars' own option lists: each item at least {1} of them, and at least half, list.", [
				formatNumber(listed),
				CATALOGUE_MIN_CARS,
			]);
		}
		// One car's span reads "It was built in …"; spanText's own "Every one" fits two or more.
		const span =
			catalogue.cars === 1 && catalogue.first_built && catalogue.first_built === catalogue.last_built
				? __("It was built in {0}.", [catalogue.first_built])
				: spanText(catalogue);
		return {
			total: formatNumber(catalogue.cars),
			label:
				catalogue.cars === 1
					? __("car with this code on record from Mitsubishi's online parts catalogue, counted apart from the factory records")
					: __("cars with this code on record from Mitsubishi's online parts catalogue, counted apart from the factory records"),
			span,
			lines: catalogue.by_line.map((line) => [`${line.name} (${line.model_code})`, formatNumber(line.count), line.source || ""]),
			rule,
			items: decoded.map(itemText),
			some: catalogue.items.filter((item) => !item.decoded).map(itemText),
			source: catalogue.source
				? __("Source: {0}. These cars are not in Mitsubishi's factory production records.", [
						CATALOGUE_SOURCES[catalogue.source] || catalogue.source,
					])
				: "",
		};
	}

	// The story's equipment heading: a car on record from a parts catalogue has no factory record to speak for it.
	/**
	 * @param {Story} story
	 * @returns {string}
	 */
	const equipmentHeading = (story) =>
		story.partial && story.equipment_source ? __("Equipment in the parts catalogue") : __("Equipment from the factory");
	// The option code in the spec table: an undecoded code whose contents are listed reads as the code alone.
	/**
	 * @param {Story} story
	 * @returns {string}
	 */
	const equipmentCodeText = (story) => {
		const equipment = story.equipment;
		if (equipment.code && equipment.description === UNDECODED && (story.equipment_items || []).length) {
			return __("{0} · contents listed below", [equipment.code]);
		}
		return codedText(equipment);
	};
	// --- the printable build sheet (card 391) -------------------------------------------------------------------

	// What a build sheet's reference is computed from: the car's key and every factory-record field it prints. The
	// page shows the same reference, so a printed sheet can be checked against the record (a changed record gives a
	// different reference).
	/**
	 * @param {Story} story
	 * @returns {string}
	 */
	function referenceSource(story) {
		return [
			"3shub-build-sheet-v1",
			story.vin,
			story.model_year,
			story.line_code,
			story.classification?.code,
			story.exterior?.code,
			story.interior?.code,
			story.equipment?.code,
			story.built_code,
			story.provenance,
		]
			.map((v) => String(v || ""))
			.join("|");
	}

	// '3SH-' and the first 8 hex digits of the source's SHA-256, in two groups: '3SH-1A2B-3C4D'.
	/**
	 * @param {string | null | undefined} hex
	 * @returns {string}
	 */
	function formatReference(hex) {
		const h = String(hex || "").toUpperCase();
		return /^[0-9A-F]{8}/.test(h) ? `3SH-${h.slice(0, 4)}-${h.slice(4, 8)}` : "";
	}

	// The address a sheet's QR code and link open: the story page with the VIN filled in.
	/**
	 * @param {string | null | undefined} origin
	 * @param {string} vin
	 * @returns {string}
	 */
	function storyAddress(origin, vin) {
		return `${String(origin || "").replace(/\/$/, "")}/storyteller?vin=${encodeURIComponent(vin)}`;
	}

	// A story's share link (card 391): its link-preview page, which sends people on to the story.
	/**
	 * @param {string | null | undefined} origin
	 * @param {string} vin
	 * @returns {string}
	 */
	function shareHref(origin, vin) {
		return `${String(origin || "").replace(/\/$/, "")}/api/method/vin_storyteller.api.share?vin=${encodeURIComponent(vin)}`;
	}

	// The sheet's row on where its names come from; none when no name has a source.
	/**
	 * @param {Story} story
	 * @returns {[string, string][]}
	 */
	function sheetSources(story) {
		const sources = [
			[__("model and trim"), story.name_source],
			[__("grade"), story.classification?.source],
			[__("exterior colour"), story.exterior?.source],
			[__("interior"), story.interior?.source],
			[__("option contents"), sourcesOf(story.equipment_items || [])],
		]
			.filter(([, source]) => source)
			.map(([named, source]) => `${named}: ${source}`);
		return sources.length ? [[__("Name sources"), sources.join("; ")]] : [];
	}

	// The sheet's rows: [label, value], from the factory record only.
	/**
	 * @param {Story} story
	 * @returns {[string, string][]}
	 */
	function sheetRows(story) {
		/** @type {[string, string][]} */
		const rows = [
			[keyLabel(story.vin), story.vin],
			[__("Model year"), story.model_year || __("Not known")],
			[__("Model"), [story.manufacturer, story.model, story.trim].filter((p) => p && p !== UNDECODED).join(" ")],
		];
		if (story.classification?.code) rows.push([__("Grade"), codedText(story.classification)]);
		rows.push(
			[__("Exterior colour"), codedText(story.exterior)],
			[__("Interior"), codedText(story.interior)],
			[__("Option code"), equipmentCodeText(story)],
		);
		const items = equipmentItemsText(story.equipment_items || []);
		if (items.length) rows.push([__("Option contents"), items.join("; ")]);
		if (items.length && story.equipment_source) {
			rows.push([__("Option contents from"), OPTION_SOURCES[story.equipment_source] || story.equipment_source]);
		}
		if (story.built) rows.push([__("Built"), story.built]);
		if (!story.partial) {
			rows.push(
				[__("In the model year"), positionText(story.in_year)],
				[__("Of its model"), positionText(story.in_model)],
				[__("In its colour"), positionText(story.in_colour)],
				[__("Among identical cars"), positionText(story.among_identical)],
			);
		}
		rows.push(...sheetSources(story), [__("Record"), PROVENANCE_NAMES[story.provenance] || story.provenance]);
		return rows;
	}

	// --- the colour chart (card 391): every paint or interior as a swatch card, from the kind's index and swatches.json

	// Model years as calendar ranges: ['00', '91', '92', '95', '96'] -> '1991–1992, 1995–1996, 2000'.
	/**
	 * @param {string[] | null | undefined} years
	 * @returns {string}
	 */
	function yearsText(years) {
		const full = [...new Set((years || []).filter((y) => /^[0-9]{2}$/.test(y)))]
			.map((y) => Number(y) + (Number(y) < 50 ? 2000 : 1900))
			.sort((a, b) => a - b);
		/** @type {[number, number][]} */
		const runs = [];
		for (const year of full) {
			const last = runs.at(-1);
			if (last && year === last[1] + 1) last[1] = year;
			else runs.push([year, year]);
		}
		return runs.map(([a, b]) => (a === b ? String(a) : `${a}\u2013${b}`)).join(", ");
	}

	// A colour's hue (0-360) and lightness from '#rrggbb', for ordering the chart like a paint chip book: greys
	// (low saturation) first, light to dark, then by hue.
	/**
	 * @param {string | null | undefined} hex
	 * @returns {[number, number, number]}
	 */
	function hueKey(hex) {
		const m = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex || "");
		if (!m) return [2, 0, 0];
		const [r, g, b] = /** @type {[number, number, number]} */ (m.slice(1).map((h) => parseInt(h, 16) / 255));
		const max = Math.max(r, g, b);
		const min = Math.min(r, g, b);
		const light = (max + min) / 2;
		const delta = max - min;
		const sat = delta === 0 ? 0 : delta / (1 - Math.abs(2 * light - 1));
		if (sat < 0.12) return [0, 1 - light, 0];
		let hue = max === r ? ((g - b) / delta) % 6 : max === g ? (b - r) / delta + 2 : (r - g) / delta + 4;
		hue = (hue * 60 + 360) % 360;
		return [1, Math.round(hue / 15), 1 - light];
	}

	const CHART_SORTS = Object.freeze({ cars: __("Most built"), colour: __("Colour"), code: __("Code") });

	/** @typedef {Omit<ChartEntry, "by_model"> & {by_model: Map<string, number>}} ChartDraft A card while its codes are added up */

	/**
	 * @param {SwatchInfo} info
	 * @param {CodeIndexEntry} entry
	 * @returns {string}
	 */
	function chartName(info, entry) {
		const described = entry.description !== UNDECODED ? entry.description : "";
		return info.mitsubishi_name || info.name || info.description || described;
	}

	// An interior's colour and material, or a paint's finish.
	/**
	 * @param {"paint" | "interior"} kind
	 * @param {SwatchInfo} info
	 * @returns {string}
	 */
	function chartDetail(kind, info) {
		if (kind !== "interior") return info.finish || "";
		return [info.colour, info.material !== "unknown" ? info.material : ""].filter(Boolean).join(" ");
	}

	/**
	 * @param {"paint" | "interior"} kind
	 * @param {string} code
	 * @param {SwatchInfo} info
	 * @param {CodeIndexEntry} entry
	 * @returns {ChartDraft}
	 */
	function chartDraft(kind, code, info, entry) {
		return {
			code,
			also: [],
			name: chartName(info, entry),
			dodge_name: info.dodge_name && info.dodge_name !== info.mitsubishi_name ? info.dodge_name : "",
			detail: chartDetail(kind, info),
			years: yearsText(info.model_years),
			hex: info.hex || info.sampled_hex || "",
			total: 0,
			by_model: new Map(),
		};
	}

	// The code a card is filed under: a paint recorded under two codes goes on its plain code's card.
	/**
	 * @param {"paint" | "interior"} kind
	 * @param {string} code
	 * @param {Record<string, SwatchInfo>} table
	 * @returns {string}
	 */
	function chartHome(kind, code, table) {
		const same = kind === "paint" ? table[code]?.same_paint_as : "";
		return same && table[same] ? same : code;
	}

	/**
	 * @param {ChartDraft} card
	 * @param {CodeIndexEntry} entry
	 * @returns {void}
	 */
	function addToCard(card, entry) {
		if (card.code !== entry.code) card.also.push(entry.code);
		card.total += entry.total;
		for (const m of entry.by_model || []) card.by_model.set(m.model, (card.by_model.get(m.model) || 0) + m.count);
	}

	/**
	 * @param {ChartEntry} a
	 * @param {ChartEntry} b
	 */
	const byCode = (a, b) => a.code.localeCompare(b.code);
	/**
	 * @param {ChartEntry} a
	 * @param {ChartEntry} b
	 */
	const byColour = (a, b) => {
		const [x, y] = [hueKey(a.hex), hueKey(b.hex)];
		for (let i = 0; i < x.length; i++) if (x[i] !== y[i]) return /** @type {number} */ (x[i]) - /** @type {number} */ (y[i]);
		return byCode(a, b);
	};
	/**
	 * @param {ChartEntry} a
	 * @param {ChartEntry} b
	 */
	const byCars = (a, b) => b.total - a.total || byCode(a, b);

	// The chart's cards: one per paint (a code's "A" form, e.g. WA5, folds into its plain code W75 with its cars
	// added) or per interior, with its names, years and cars by model, in the chosen order.
	/**
	 * @param {"paint" | "interior"} kind
	 * @param {CodeIndexEntry[] | null | undefined} codes
	 * @param {SwatchData | null | undefined} data
	 * @param {string} [sort]
	 * @returns {ChartEntry[]}
	 */
	function chartEntries(kind, codes, data, sort = "cars") {
		const table = data?.[kind] || {};
		/** @type {Map<string, ChartDraft>} */
		const cards = new Map();
		for (const entry of codes || []) {
			const home = chartHome(kind, entry.code, table);
			const card = cards.get(home) ?? chartDraft(kind, home, table[home] || {}, entry);
			cards.set(home, card);
			addToCard(card, entry);
		}
		const list = [...cards.values()].map((c) => ({ ...c, also: c.also.sort(), by_model: [...c.by_model].map(([model, count]) => ({ model, count })) }));
		if (sort === "code") return list.sort(byCode);
		return list.sort(sort === "colour" ? byColour : byCars);
	}

	// A chart card's lines of text.
	/**
	 * @param {ChartEntry} card
	 * @returns {{codes: string, name: string, dodge: string, detail: string, years: string, cars: string, models: string}}
	 */
	function chartCardParts(card) {
		const codes = [card.code, ...card.also].join(" / ");
		const detail = card.detail ? card.detail.charAt(0).toUpperCase() + card.detail.slice(1) : "";
		// An interior nobody has named yet is titled by its colour and material where those are known.
		const named = card.name && card.name !== UNDECODED;
		return {
			codes,
			name: named ? card.name : detail || __("Not yet decoded"),
			dodge: card.dodge_name ? __("Dodge: {0}", [card.dodge_name]) : "",
			detail: named ? detail : "",
			years: card.years,
			cars: card.total === 1 ? __("1 car") : __("{0} cars", [formatNumber(card.total)]),
			models: listText(card.by_model.map(modelCountText)),
		};
	}

	// The paint and interior swatches show when the record has either code; a car known only from another
	// source has neither, and gets no swatches rather than two empty panels.
	/**
	 * @param {Story} story
	 * @returns {boolean}
	 */
	const swatchesShown = (story) => Boolean(story.exterior?.code || story.interior?.code);
	// What each swatch draws: its kind, the car's code and the record's description for it.
	/**
	 * @param {Story} story
	 * @returns {SwatchRequest[]}
	 */
	const swatchRequests = (story) => [
		{ kind: "paint", code: story.exterior?.code || "", description: story.exterior?.description || "", make: story.manufacturer || "" },
		{ kind: "interior", code: story.interior?.code || "", description: story.interior?.description || "" },
	];

	/** @type {typeof globalThis & {VinStorytellerCore: StoryCoreApi}} */ (globalThis).VinStorytellerCore = Object.freeze({
		CODE_KINDS,
		KIND_NAMES,
		KIND_PLURALS,
		referenceSource,
		formatReference,
		storyAddress,
		shareHref,
		sheetRows,
		CHART_SORTS,
		yearsText,
		hueKey,
		chartEntries,
		chartCardParts,
		indexHref,
		codeHref,
		exploreHref,
		parseCodeRoute,
		codeTitle,
		codeNamesText,
		spanText,
		shareText,
		pairingText,
		fitParts,
		indexEntryParts,
		catalogueParts,
		equipmentHeading,
		equipmentCodeText,
		normalizeVin,
		normalizeName,
		isValidVin,
		isChassisNumber,
		isFrameNumber,
		vinFromAddress,
		keyLabel,
		vinCheck,
		isSafeUrl,
		formatNumber,
		positionText,
		codedText,
		nameSourceText,
		namesSourceText,
		codeSourceText,
		builtText,
		provenanceText,
		modelCountText,
		modelNoun,
		listText,
		breakdownParts,
		equipmentItemsText,
		equipmentSourceText,
		featuresText,
		badgeParts,
		dateText,
		builtLabel,
		historyParts,
		timelineText,
		swatchesShown,
		swatchRequests,
	});
})();
