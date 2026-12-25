# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every visitor-facing string on the public pages goes through Frappe's translation functions,
so the pages can be translated later (no translation is built)."""

import re

from vin_storyteller.assets import APP_ROOT

TEMPLATES = APP_ROOT / "vin_storyteller" / "templates" / "includes"
JS = APP_ROOT / "vin_storyteller" / "public" / "js"
# Text that is the same in every language: the model names, the brand and the VIN counter's starting value.
# "Website" labels the hidden spam trap, which no visitor sees.
UNTRANSLATED = {"3000GT &middot; Stealth &middot; GTO", "3S Hub &middot;", "0 / 17", "Website"}


def visible_text(page: str) -> list[str]:
	"""The template's text between tags, with Jinja expressions, comments and scripts taken out."""
	page = re.sub(r"<!--.*?-->|<script\b.*?</script>|\{\{.*?\}\}", "", page, flags=re.S)
	return [text for raw in re.findall(r">([^<]+)<", page) if (text := " ".join(raw.split()))]


def test_the_templates_have_no_untranslated_text() -> None:
	for name in ("storyteller.html", "stats.html", "lostvins.html", "codes.html"):
		page = (TEMPLATES / name).read_text()
		assert set(visible_text(page)) <= UNTRANSLATED, name
		assert not re.findall(r'\b(?:aria-label|placeholder|title)="[^"{]', page), name


def test_every_page_loads_the_translation_shim_first() -> None:
	for name in ("storyteller.html", "stats.html", "lostvins.html", "codes.html"):
		page = (TEMPLATES / name).read_text()
		apps = re.findall(r'src="/assets/vin_storyteller/js/([\w-]+)\.js', page)
		assert apps[0] == "translate", name
	shim = (JS / "translate.js").read_text()
	assert 'typeof globals.__ === "function"' in shim  # Frappe's own __() wins where the page has it
