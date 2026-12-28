# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every visitor-facing string on the public pages goes through Frappe's translation functions,
so the pages can be translated later (no translation is built)."""

import re
import sys

import pytest

from vin_storyteller.assets import APP_ROOT
from vin_storyteller.messages import _, _lt
from vin_storyteller.tests.pages import GAP, PAGES, layout, page_source, wording

JS = APP_ROOT / "vin_storyteller" / "public" / "js"
# Text that is the same in every language: the model names, the brand and the VIN counter's starting value.
# "Website" labels the hidden spam trap, which no visitor sees.
UNTRANSLATED = {"3000GT &middot; Stealth &middot; GTO", "3S Hub &middot;", "0 / 17", "Website"}


def visible_text(page: str) -> list[str]:
	"""The template's text between tags, with Jinja expressions, comments and scripts taken out."""
	page = re.sub(r"<!--.*?-->|<script\b.*?</script>|\{\{.*?\}\}", "", page, flags=re.S)
	return [text for raw in re.findall(r">([^<]+)<", page) if (text := " ".join(raw.split()))]


def test_the_templates_have_no_untranslated_text() -> None:
	for name in PAGES:
		page = page_source(name)
		assert set(visible_text(page)) <= UNTRANSLATED, name
		assert not re.findall(r'\b(?:aria-label|placeholder|title)="[^"{]', page), name


def test_the_platforms_page_fills_every_gap_in_the_shared_layout() -> None:
	for name in PAGES:
		shared = layout(name)
		assert set(GAP.findall(shared)) == set(wording(name)), name
		# A gap is page text: inside an expression Jinja would print the block's own tags.
		assert not any("{%" in expression for expression in re.findall(r"\{\{(.*?)\}\}", shared, re.S)), name
		assert not re.search(r"3000GT|Stealth|GTO|3shub|Mitsubishi|Dodge", shared), name


def test_every_page_loads_the_translation_shim_first() -> None:
	for name in PAGES:
		page = page_source(name)
		apps = re.findall(r'src="/assets/vin_storyteller/js/([\w-]+)\.js', page)
		assert apps[0] == "translate", name
	shim = (JS / "translate.js").read_text()
	assert 'typeof globals.__ === "function"' in shim  # Frappe's own __() wins where the page has it


def test_server_text_is_unchanged_outside_a_request() -> None:
	assert _("Not on record") == "Not on record"
	assert _lt("Not on record") == "Not on record"
	assert _("{0} must be a year").format("from") == "from must be a year"


def test_server_text_is_unchanged_without_frappe(monkeypatch: pytest.MonkeyPatch) -> None:
	monkeypatch.setitem(sys.modules, "frappe", None)  # `import frappe` now raises ImportError
	assert _("Not on record") == "Not on record"


def test_server_messages_are_single_literals_for_the_extractor() -> None:
	# Frappe's extractor reads _("literal") and _lt("literal"): never an f-string, and _lt only ever marks a literal.
	for path in sorted((APP_ROOT / "vin_storyteller").glob("*.py")):
		source = path.read_text()
		if "from vin_storyteller.messages import" not in source:
			continue
		assert not re.search(r"\b_l?t?\(\s*f[\"']", source), path.name
		assert not re.search(r"\b_lt\(\s*[^\s\"')]", source), path.name
		# Nothing in a translating module rebinds _ (a throwaway loop or unpacking name).
		assert not re.search(r"\b(?:for|as)\s+_\b|\(_,|, _\)|, _ =|\b_\s*=[^=]", source), path.name
