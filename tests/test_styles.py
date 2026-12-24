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
