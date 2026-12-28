# SPDX-License-Identifier: AGPL-3.0-or-later
"""A public page's template as Jinja puts it together: the shared layout (templates/pages) with its gaps filled in by
a platform's own page (here the test cars', tests/cars_3s). Text only, so the pure suite needs no Jinja."""

from __future__ import annotations

import re

from vin_storyteller.assets import APP_ROOT

TEMPLATES = APP_ROOT / "vin_storyteller" / "templates"
CARS = APP_ROOT / "vin_storyteller" / "tests" / "cars_3s" / "pages"
PAGES = ("storyteller.html", "stats.html", "lostvins.html", "codes.html")
PAGES_AT = "{{ storyteller_pages | default('/storyteller') | e }}"  # a platform's page may set another place
GAP = re.compile(r"\{% block (\w+) %\}\{% endblock %\}")
FILLED = re.compile(r"\{% block (\w+) %\}(.*?)\{% endblock %\}", re.S)


def layout(name: str) -> str:
	return (TEMPLATES / "pages" / name).read_text()


def wording(name: str) -> dict[str, str]:
	"""The platform's text for each of the page's gaps."""
	return dict(FILLED.findall((CARS / name).read_text()))


def page_source(name: str) -> str:
	filled = wording(name)
	return GAP.sub(lambda gap: filled[gap[1]], layout(name)).replace(PAGES_AT, "/storyteller")
