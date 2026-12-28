# SPDX-License-Identifier: AGPL-3.0-or-later
"""Page styles that another stylesheet on the same page must not undo."""

import re

from vin_storyteller.assets import APP_ROOT

CSS = APP_ROOT / "vin_storyteller" / "public" / "css"


def selectors(name: str) -> list[str]:
	"""Every selector in a stylesheet, comments removed, one per comma-separated part."""
	text = re.sub(r"/\*.*?\*/", "", (CSS / name).read_text(), flags=re.S)
	found: list[str] = []
	for head in re.findall(r"([^{}]+)\{", text):
		parts = [part.strip() for part in head.split(",")]
		found += [part for part in parts if part and not part.startswith("@")]
	return found


def rules(name: str) -> list[tuple[str, str]]:
	"""(selector, declarations) for every innermost rule in a stylesheet, comments removed."""
	text = re.sub(r"/\*.*?\*/", "", (CSS / name).read_text(), flags=re.S)
	return [(head.strip(), body) for head, body in re.findall(r"([^{}]+)\{([^{}]*)\}", text)]


def coarse_block(name: str) -> str:
	"""The text of a stylesheet's (pointer: coarse) block: the touch-screen sizes."""
	text = (CSS / name).read_text()
	start = text.index("@media (pointer: coarse)")
	return text[start : text.index("\n}\n", start)]


# Icons, not text: the (?) glyph in its circle and the sort arrows beside a column name.
GLYPHS = {".vst-help-button", "::after"}


def test_no_text_is_smaller_than_13px() -> None:
	"""Screen Standard rule 20: small capitals at 11-12 px were hard to read on a phone."""
	small: list[str] = []
	for name in ("storyteller.css", "stats.css"):
		for selector, body in rules(name):
			for size in re.findall(r"font-size:\s*([\d.]+)px", body):
				if float(size) < 13 and not any(glyph in selector for glyph in GLYPHS):
					small.append(f"{name} {selector}: {size}px")
	assert small == []


def test_touch_screens_get_44px_tap_targets() -> None:
	"""Screen Standard rule 21: on a touch screen every link and control is at least 44 px tall."""
	story = coarse_block("storyteller.css")
	stats = coarse_block("stats.css")
	for target in (".vst-code-nav a", ".vst-code-link", ".vst-print", ".vst-chart-view", ".vst-actions a"):
		assert target in story
	for target in (".vst-stats-chip span", ".vst-lost-send", ".vst-stats-reset", ".vst-help-button::after"):
		assert target in stats
	assert "min-height: 44px" in story and "min-height: 44px" in stats


def test_no_colour_name_is_set_twice_on_the_card() -> None:
	"""The tiers' dark grey took the name of the text's light one, so the later rule dimmed the text everywhere."""
	named = [
		name
		for selector, body in rules("storyteller.css")
		if selector == ".vst"
		for name in re.findall(r"(--[\w-]+)\s*:", body)
	]
	assert {"--vst-grey", "--vst-tier-grey"} <= set(named)
	assert sorted(named) == sorted(set(named))


def test_only_a_told_story_prints_as_the_build_sheet() -> None:
	"""The print rules left everything but the sheet out on every page, so stats, code and Lost VINs pages printed blank."""
	text = (CSS / "storyteller.css").read_text()
	printed = text[text.index("@media print {") :]
	blocks = re.findall(r"\n\t([^{}\n]+)\{([^{}]*)\}", printed)
	hiding = [head for head, body in blocks if "display: none" in body]
	assert len(hiding) == 1 and hiding[0].startswith("body:has(.vst-sheet[data-filled]) ")
	assert "print-color-adjust: exact" in printed
	script = (APP_ROOT / "vin_storyteller" / "public" / "js" / "storyteller.js").read_text()
	assert script.count("dataset.filled") == 2  # set when a story fills the sheet, taken away with the story


def test_a_phone_sees_the_form_without_scrolling_past_the_header() -> None:
	"""The form sat 1.5 screens down on a phone: the lede's second sentence drops and the page links take one row."""
	text = (CSS / "storyteller.css").read_text()
	phone = text[text.index("@media (max-width: 560px) {\n\t.vst {") :]
	phone = phone[: phone.index("\n}\n")]
	assert ".vst-lede-more { display: none; }" in phone
	nav = re.search(r"\.vst-code-nav \{([^}]*)\}", phone)
	assert nav and "flex-wrap: nowrap" in nav.group(1) and "overflow-x: auto" in nav.group(1)
	page = (APP_ROOT / "vin_storyteller" / "templates" / "includes" / "storyteller.html").read_text()
	assert '<span class="vst-lede-more">' in page


def test_a_phones_page_links_never_lie_on_each_other() -> None:
	"""The links' 44 px minimum width let them shrink in the phone's one-row menu, so their names overlapped."""
	text = (CSS / "storyteller.css").read_text()
	phone = text[text.index("@media (max-width: 560px) {\n\t.vst {") :]
	assert ".vst-code-nav a { flex: none; }" in phone[: phone.index("\n}\n")]


def test_a_phones_found_cars_keep_their_columns_apart() -> None:
	"""Phone tables have fixed columns, but this one never wraps its cells, so the VIN ran into the year and on."""
	text = (CSS / "storyteller.css").read_text()
	phone = text[text.index("@media (max-width: 480px) {") :]
	phone = phone[: phone.index("\n}\n")]
	assert "table-layout: fixed" in phone
	assert ".vst-spec.vst-stats-results { table-layout: auto; }" in phone


def test_the_lost_page_actions_are_filled_buttons() -> None:
	"""Check and Send were outlined like Reset, so neither read as the page's action."""
	page = (APP_ROOT / "vin_storyteller" / "templates" / "includes" / "lostvins.html").read_text()
	buttons = re.findall(r'<button type="submit" class="([^"]+)">\{\{ _\("(\w+)"\) \}\}</button>', page)
	assert buttons == [("vst-lost-primary", "Check"), ("vst-lost-primary", "Send")]
	primary = dict(rules("stats.css"))[".vst-lost-primary"]
	assert "background: var(--vst-red)" in primary and "min-height: 44px" in primary


def test_code_page_counts_are_right_aligned() -> None:
	"""Counts and shares in the code pages' tables were left-aligned, so their digits didn't line up."""
	aligned = [selector for selector, body in rules("storyteller.css") if "text-align: right" in body]
	joined = " ".join(aligned)
	for table in (".vst-code-years", ".vst-code-lines", ".vst-code-pairings", ".vst-code-catalogue-lines"):
		assert table in joined
	assert ".vst-code-index .vst-code-table :is(td, th):nth-child(3)" in joined


def test_find_cars_shows_it_scrolls_and_never_cuts_a_name() -> None:
	"""On a tablet the results table ran past its box unmarked, and breakdown names ended in an ellipsis."""
	styles = dict(rules("stats.css"))
	assert "box-shadow" in styles['.vst-stats-table-wrap[data-more="right"]']
	label = styles[".vst-production .vst-stats-breakdown-label"]
	assert "ellipsis" not in label and "nowrap" not in label
	assert "columns:" in styles[".vst-production .vst-stats-breakdown"]
	script = (APP_ROOT / "vin_storyteller" / "public" / "js" / "stats.js").read_text()
	assert "wrap.scrollLeft + wrap.clientWidth < wrap.scrollWidth - 1" in script


def test_card_grids_leave_no_lone_card() -> None:
	"""The story's counts split 4+2, its breakdowns 3+3+1 and the stats tiles 5+5+1."""
	story = dict(rules("storyteller.css"))
	counts = " ".join(body for selector, body in rules("storyteller.css") if selector == ".vst-stats")
	assert "repeat(3, minmax(0, 1fr))" in counts and "repeat(2, minmax(0, 1fr))" in counts
	assert "flex-wrap: wrap" in story[".vst-breakdowns"] and "flex: 1 1" in story[".vst-breakdowns > li"]
	stats = dict(rules("stats.css"))
	assert "flex-wrap: wrap" in stats[".vst-stats-tiles"] and "flex: 1 1" in stats[".vst-stats-tiles > li"]


def test_a_wide_screen_puts_the_car_beside_its_specification() -> None:
	"""At 1440 px the story was one 780 px column with 40% of the screen empty beside it."""
	text = (CSS / "storyteller.css").read_text()
	wide = text[text.index("@media (min-width: 1280px) {") :]
	wide = wide[: wide.index("\n}\n")]
	assert ".vst:has(> .vst-result) { max-width: 1240px; }" in wide
	assert "grid-template-columns: minmax(0, 1fr) minmax(0, 1fr)" in wide
	page = (APP_ROOT / "vin_storyteller" / "templates" / "includes" / "storyteller.html").read_text()
	car = page.index('<div class="vst-result-car">')
	spec = page.index('<div class="vst-result-spec">')
	assert page.index('<div class="vst-result-cols">') < car < spec < page.index('<table class="vst-spec">')
	# The counts run full width under both columns (the car's column was twice the spec's height, half of it empty).
	assert (
		page.index('<table class="vst-spec">')
		< page.index('class="vst-stats"')
		< page.index('class="vst-shared"')
	)


def test_a_narrow_screen_still_reads_car_counts_specification() -> None:
	"""One column keeps the counts right under the car: flex order, since the counts follow the columns in the markup."""
	story = rules("storyteller.css")
	assert (".vst-result", " display: flex; flex-direction: column; ") in story
	assert (".vst-result-cols", " display: contents; ") in story
	assert (".vst-result-car", " order: 1; ") in story and (".vst-result-spec", " order: 3; ") in story
	assert (".vst-result > .vst-stats, .vst-result > .vst-timeline", " order: 2; ") in story


def test_headings_take_the_card_ink_over_the_host_theme() -> None:
	"""On a plain Frappe Web Page the theme's dark heading colour hid every title on the navy card."""
	assert any(
		selector.startswith(".vst.vst :is(h1") and "color: inherit" in body
		for selector, body in rules("storyteller.css")
	)
	assert (".vst.vst caption", " caption-side: top; color: inherit; ") in rules("storyteller.css")


def test_the_storyteller_styles_never_style_a_stats_chart_box() -> None:
	"""The stats page loads storyteller.css too: a .vst-chart rule there made every chart box a two-column grid."""
	chart_box = re.compile(r"\.vst-chart(?![-\w])")
	assert [s for s in selectors("storyteller.css") if chart_box.search(s)] == []
	assert any(chart_box.search(s) for s in selectors("stats.css"))


def test_the_stats_page_width_outranks_the_storyteller_width() -> None:
	"""A Builder page's copy of storyteller.css comes after stats.css, so the stats width needs the stronger selector."""
	text = re.sub(r"/\*.*?\*/", "", (CSS / "stats.css").read_text(), flags=re.S)
	rule = re.search(r"(?m)^\.vst\.vst-production\s*\{([^}]*)\}", text)
	assert rule and "max-width: 1240px" in rule.group(1)
	assert not re.search(r"(?m)^\.vst-production\s*\{[^}]*max-width", text)
