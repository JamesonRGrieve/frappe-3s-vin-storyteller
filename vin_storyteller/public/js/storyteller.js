// SPDX-License-Identifier: AGPL-3.0-or-later
// VIN Storyteller front end: asks the storyteller API for a VIN's story and renders it as text nodes only.
// Pure helpers live in storyteller-core.js (globalThis.VinStorytellerCore), loaded first.
(() => {
	"use strict";

	const core = globalThis.VinStorytellerCore;
	const MESSAGES = {
		invalid: "Please enter a valid 17 character VIN. VINs never contain the letters I, O or Q.",
		name: "Please enter your name. Every story told is logged with the name given.",
		busy: "Reading the production record…",
		failed: "The storyteller is unavailable right now. Please try again later.",
		limited: (limit) => `You've used your ${limit} lookups for this hour. Please try again in an hour.`,
	};
	const BUTTON_LABEL = "Tell its story";
	const BUSY_LABEL = "Reading the record…";
	const DEFAULT_LIMIT = 3;
	const REDUCED_MOTION = "(prefers-reduced-motion: reduce)";
	const HTTP_TOO_MANY_REQUESTS = 429;

	function element(tag, className, text) {
		const node = document.createElement(tag);
		if (className) node.className = className;
		if (text !== undefined) node.textContent = text;
		return node;
	}

	// The status line: hidden when empty; `tone` (busy | error | notice) picks its colour.
	function setStatus(root, text, tone = "notice") {
		const status = root.querySelector(".vst-status");
		status.textContent = text;
		status.dataset.tone = tone;
		status.hidden = !text;
	}

	function setBusy(root, busy) {
		const button = root.querySelector(".vst-submit");
		button.disabled = busy;
		button.setAttribute("aria-busy", String(busy));
		button.querySelector(".vst-submit-label").textContent = busy ? BUSY_LABEL : BUTTON_LABEL;
	}

	// Live feedback while typing: the character count and, once something is wrong, why.
	function showCheck(root, input) {
		const check = core.vinCheck(input.value);
		const count = root.querySelector(".vst-count");
		count.textContent = check.count;
		count.dataset.state = check.state;
		root.querySelector(".vst-check").textContent = check.message;
		if (check.state === "bad") input.setAttribute("aria-invalid", "true");
		else input.removeAttribute("aria-invalid");
	}

	function setText(root, field, text) {
		root.querySelector(`[data-field="${field}"]`).textContent = text;
	}

	// A spec row; with an address, its value links to that code's page (card 330).
	function specRow(label, value, href = null) {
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
		row.append(th, td);
		return row;
	}

	// A partial story's codes are unknown, so they link nowhere; codeHref refuses placeholders and empty codes.
	const codeLink = (root, kind, code, model = "") => core.codeHref(kind, code, model, root.dataset.codeRoutes);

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

	function breakdownItem(b) {
		const parts = core.breakdownParts(b);
		const item = element("li", "vst-breakdown");
		item.append(element("span", "vst-n", parts.total), element("span", "vst-l", parts.label));
		if (parts.models) item.append(element("span", "vst-breakdown-models", parts.models));
		return item;
	}

	// The car's paint and interior, drawn by swatch.js (globalThis.VinSwatch) when it has loaded; the
	// captions come from VinSwatchCore so they say plainly when a colour isn't on file.
	function renderSwatches(result, story) {
		const section = result.querySelector(".vst-swatches");
		const swatch = globalThis.VinSwatch;
		const swatchCore = globalThis.VinSwatchCore;
		section.hidden = !(swatch && swatchCore && core.swatchesShown(story));
		if (section.hidden) return;
		const figures = section.querySelectorAll(".vst-swatch");
		core.swatchRequests(story).forEach((request, i) => {
			const figure = figures[i];
			figure.querySelector(".vst-swatch-title").textContent = request.description === "MISSING" ? "" : request.description;
			figure.querySelector(".vst-swatch-detail").textContent = "";
			swatch
				.render(figure.querySelector(".vst-swatch-chip"), request)
				.then((model) => {
					const parts = swatchCore.captionParts(model, request.code);
					figure.querySelector(".vst-swatch-title").textContent = parts.title;
					figure.querySelector(".vst-swatch-detail").textContent = parts.detail;
				})
				.catch(() => {
					figure.hidden = true;
				});
		});
	}

	// --- the printable build sheet (card 391) ---

	let qrLoading = null;
	function loadQr(src) {
		if (typeof globalThis.qrcode === "function") return Promise.resolve(globalThis.qrcode);
		qrLoading ||= new Promise((resolve, reject) => {
			const script = document.createElement("script");
			script.src = src;
			script.onload = () => resolve(globalThis.qrcode);
			script.onerror = reject;
			document.head.append(script);
		});
		return qrLoading;
	}

	async function reference(story) {
		if (!globalThis.crypto?.subtle) return "";
		const bytes = new TextEncoder().encode(core.referenceSource(story));
		const digest = await globalThis.crypto.subtle.digest("SHA-256", bytes);
		return core.formatReference([...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join(""));
	}

	async function showReference(root, story) {
		const holder = root.querySelector(".vst-reference");
		const ref = await reference(story).catch(() => "");
		holder.querySelector(".vst-reference-value").textContent = ref;
		holder.hidden = !ref;
	}

	async function fillSheet(root, story) {
		const sheet = root.querySelector(".vst-sheet");
		const address = core.storyAddress(location.origin, story.vin);
		sheet.querySelector(".vst-sheet-name").textContent = story.vehicle_name;
		sheet.querySelector(".vst-sheet-table tbody").replaceChildren(
			...core.sheetRows(story).map(([label, value]) => {
				const tr = element("tr");
				const th = element("th", "", label);
				th.scope = "row";
				tr.append(th, element("td", "", value));
				return tr;
			}),
		);
		sheet.querySelector(".vst-sheet-reference").textContent = await reference(story).catch(() => "");
		sheet.querySelector(".vst-sheet-address").textContent = address;
		sheet.querySelector(".vst-sheet-printed").textContent = `Printed ${new Date().toISOString().slice(0, 10)}.`;
		const qrHolder = sheet.querySelector(".vst-sheet-qr");
		try {
			const qrcode = await loadQr(sheet.dataset.qrSrc);
			const code = qrcode(0, "M");
			code.addData(address);
			code.make();
			// The library's own SVG markup (paths only, no script), from a URL we built.
			qrHolder.innerHTML = code.createSvgTag({ cellSize: 4, margin: 0, scalable: true });
		} catch {
			qrHolder.replaceChildren();
		}
	}

	function render(root, story) {
		const result = root.querySelector(".vst-result");
		result.querySelector(".vst-name").textContent = story.vehicle_name;
		result.querySelector(".vst-built").textContent = core.builtText(story);
		result.querySelector(".vst-stats").hidden = Boolean(story.partial);
		result.querySelector(".vst-timeline").hidden = Boolean(story.partial);
		result.querySelector(".vst-vin-value").textContent = story.vin;
		root.currentStory = story;
		showReference(root, story);
		const share = result.querySelector(".vst-share");
		const shareStatus = result.querySelector(".vst-share-status");
		shareStatus.textContent = "";
		share.onclick = async () => {
			const url = core.shareHref(location.origin, root.currentStory.vin);
			try {
				if (navigator.share) {
					await navigator.share({ title: root.currentStory.vehicle_name, url });
					return;
				}
				await navigator.clipboard.writeText(url);
				shareStatus.textContent = "Link copied: it shows this car's card wherever you paste it.";
			} catch (error) {
				if (error?.name !== "AbortError") shareStatus.textContent = url;
			}
		};
		const print = result.querySelector(".vst-print:not(.vst-share)");
		print.onclick = async () => {
			print.disabled = true;
			await fillSheet(root, root.currentStory);
			print.disabled = false;
			globalThis.print();
		};

		setText(result, "in_year", core.positionText(story.in_year));
		setText(result, "in_year_label", `built for the ${story.model_year} model year (every 3000GT, Stealth and GTO, every market)`);
		setText(result, "in_model", core.positionText(story.in_model));
		setText(result, "in_model_label", `${story.vehicle_name}s built`);
		setText(result, "in_colour", core.positionText(story.in_colour));
		setText(
			result,
			"in_colour_label",
			story.exterior.code
				? `${story.vehicle_name}s in ${story.exterior.description}`
				: `${story.vehicle_name}s with no colour on record`,
		);
		setText(result, "among_identical", core.positionText(story.among_identical));
		setText(result, "built_in_period", core.formatNumber(story.built_in_period));
		setText(result, "built_in_month", core.formatNumber(story.built_in_month));
		// Card 391: each count opens the stats page's search for exactly those cars.
		result.querySelectorAll(".vst-explore[data-explore]").forEach((link) => {
			const href = core.exploreHref(story, link.dataset.explore);
			if (href) link.href = href;
			else link.removeAttribute("href");
			link.hidden = !href;
		});

		if (story.rarest) result.dataset.rarity = story.rarest;
		else delete result.dataset.rarity;
		const badges = result.querySelector(".vst-badges");
		badges.replaceChildren(...story.rarities.map(badge));
		badges.hidden = story.rarities.length === 0;
		renderSwatches(result, story);

		result.querySelector(".vst-timeline").textContent = core.timelineText(story);
		result.querySelector(".vst-spec tbody").replaceChildren(
			specRow("Model year", story.model_year || "Not known"),
			specRow("Manufacturer", story.manufacturer),
			specRow("Model", story.model),
			specRow("Trim", story.trim || "—"),
			...(story.classification && story.classification.code
				? [specRow("Grade", core.codedText(story.classification))]
				: []),
			specRow("Exterior colour", core.codedText(story.exterior), codeLink(root, "paint", story.exterior.code)),
			specRow("Interior colour", core.codedText(story.interior), codeLink(root, "interior", story.interior.code)),
			specRow(
				"Equipment",
				core.equipmentCodeText(story),
				codeLink(root, "option", story.equipment.code, story.model_code),
			),
			specRow(core.keyLabel(story.vin), story.vin),
		);
		const items = [...core.equipmentItemsText(story.equipment_items || []), ...core.featuresText(story.features)];
		const fitted = result.querySelector(".vst-equipment");
		const source = core.equipmentSourceText(story.equipment_source);
		fitted.querySelector(".vst-equipment-list").replaceChildren(
			...items.map((text) => element("li", "", text)),
			...(source && items.length ? [element("li", "vst-equipment-source", source)] : []),
		);
		fitted.querySelector("#vst-equipment-h").textContent = core.equipmentHeading(story);
		fitted.hidden = items.length === 0;

		const breakdowns = story.breakdowns || [];
		const shared = result.querySelector(".vst-shared");
		shared.querySelector(".vst-breakdowns").replaceChildren(...breakdowns.map(breakdownItem));
		shared.hidden = breakdowns.length === 0;

		result.querySelector(".vst-provenance").textContent = core.provenanceText(story.provenance);

		const history = result.querySelector(".vst-history");
		history.querySelector(".vst-history-list").replaceChildren(...story.history.map(historyItem));
		history.hidden = story.history.length === 0;

		result.hidden = false;
		result.focus({ preventScroll: true });
		result.scrollIntoView({ behavior: matchMedia(REDUCED_MOTION).matches ? "auto" : "smooth", block: "start" });
	}

	async function tell(root, vin, name) {
		root.querySelector(".vst-result").hidden = true;
		setStatus(root, MESSAGES.busy, "busy");
		setBusy(root, true);
		try {
			const url = `${root.dataset.endpoint}?vin=${encodeURIComponent(vin)}&name=${encodeURIComponent(name)}`;
			const response = await fetch(url, { headers: { Accept: "application/json" } });
			if (response.status === HTTP_TOO_MANY_REQUESTS) {
				setStatus(root, MESSAGES.limited(Number(root.dataset.limit) || DEFAULT_LIMIT), "error");
				return;
			}
			if (!response.ok) {
				setStatus(root, MESSAGES.failed, "error");
				return;
			}
			const { message: reply } = await response.json();
			if (reply.status === "found") {
				setStatus(root, "");
				render(root, reply.story);
			} else {
				setStatus(root, reply.message || MESSAGES.failed, reply.status === "not_found" ? "notice" : "error");
			}
		} catch {
			setStatus(root, MESSAGES.failed, "error");
		} finally {
			setBusy(root, false);
		}
	}

	function mount(root) {
		const form = root.querySelector(".vst-form");
		const input = form.querySelector("input[name=vin]");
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
			if (!core.isValidVin(vin) && !core.isChassisNumber(vin) && !core.isFrameNumber(vin)) {
				input.setAttribute("aria-invalid", "true");
				setStatus(root, MESSAGES.invalid, "error");
				input.focus();
				return;
			}
			input.removeAttribute("aria-invalid");
			const visitor = form.querySelector("input[name=name]");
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

	document.querySelectorAll(".vst").forEach(mount);
})();
