# SPDX-License-Identifier: AGPL-3.0-or-later
"""The production statistics page (/storyteller/stats): every factory-record car counted by model year, model,
region, paint, interior, model line, transmission, build month, colour pair and exact-spec rarity. Pure: no Frappe,
no database. The repository supplies grouped rows and the catalogue's own labels; this module folds the rows into
compact facets the page filters and charts in the browser.

What a region is, and which one a car belongs to, is the platform's to say (platform.py).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from vin_storyteller.messages import _, _lt
from vin_storyteller.story import (
	MISSING,
	TIER_NAMES,
	TIER_ORDER,
	full_year,
	model_name,
	rarity_tier,
)

if TYPE_CHECKING:
	from vin_storyteller.platform import Platform

NOT_RECORDED = "Not recorded"

# Destination digits the 3S grade labels don't carry. 3 = Canada: CAPS 2004's HLP_RUI labels digit-3 grades CANADA on
# Mitsubishi's other North American models (Lancer CS6A SNHEL3M, Outlander CU4W, Montero Sport K96W/K99W, Montero
# V77W), and Michael Reid's "Canada Emissions Stealth Production" (stealth316.com, from the same CAPS VIN table) is
# exactly the 3,280 digit-3 Stealths of the 1999 export, year by year and trim by trim. Only Dodges carry it: the
# 3000GT was not sold in Canada (operator-approved research, card 388, 2026-11-12).
DOCUMENTED_DIGITS = {"3": "CAN"}
UNNAMED_DIGIT = "digit "  # a destination digit the grade table names no destination for, e.g. "digit 3"
DESTINATION_DIGIT = 5  # MNHEL2M: the 6th character of a North American grade is its destination digit

TRANSMISSION = re.compile(r"(?P<speeds>[0-9])F(?P<kind>[MA])/T")
TRANSMISSION_KINDS = {"M": "manual", "A": "automatic"}

RARITY_ORDER = TIER_ORDER  # story.RARITY_TIERS, then common
RARITY_NAMES = TIER_NAMES
OPTIONS_ON_RECORD = ("on_record", "not_on_record")
OPTIONS_ON_RECORD_NAMES = {
	"on_record": _lt("Option contents on record"),
	"not_on_record": _lt("Option contents not on record"),
}
# "options" counts a car once under each option item its option code fits, so it does not partition the cars;
# "option_records" does, and is the denominator for an item's share.
FACETS = (
	"paint",
	"interior",
	"line",
	"transmission",
	"month",
	"colours",
	"rarity",
	"generation",
	"options",
	"option_records",
)


@dataclass(frozen=True)
class Region:
	"""Where a car was built for: its region's name, its market group and its country on the world map ("" when it
	has none, e.g. the Gulf states)."""

	name: str
	market: str
	country: str = ""


def transmission(label: str | None) -> str:
	"""A grade text's transmission ("ULTIMATE LINE,6FM/T" -> 6-speed manual), or NOT_RECORDED."""
	match = TRANSMISSION.search((label or "").upper())
	if not match:
		return NOT_RECORDED
	return f"{match['speeds']}-speed {TRANSMISSION_KINDS[match['kind']]}"


def destination_digits(destinations: dict[tuple[str, str], str]) -> dict[str, str]:
	"""Each destination digit's destination, where every labelled grade with that digit agrees."""
	seen: dict[str, set[str]] = {}
	for (_model, grade), destination in destinations.items():
		if len(grade) > DESTINATION_DIGIT and destination:
			seen.setdefault(grade[DESTINATION_DIGIT], set()).add(destination)
	return {digit: next(iter(found)) for digit, found in seen.items() if len(found) == 1}


def destination_code(raw: str | None) -> str:
	"""HLP_RUI's destination field as its code: 'CAL53H' -> 'CAL'."""
	return (raw or "").strip()[:3].upper()


@dataclass(frozen=True)
class StatsRow:
	"""Factory-record cars sharing every dimension the stats page counts by."""

	model_year: str  # 'YY'
	model_key: str  # Production.Model
	manufacturer: str | None
	model: str | None
	trim: str | None
	model_code: str
	classification: str
	equipment: str
	exterior: str
	interior: str
	built_month: str  # 'YYMM'
	vin_region: str  # the VIN's first character
	count: int


@dataclass(frozen=True)
class Catalogue:
	"""What the stats need from Mitsubishi's labels: grade texts, grade destinations, export market items, a paint's
	plain code for its "A" forms, and paint and interior names."""

	grades: dict[tuple[str, str], str]  # (model code, grade) -> grade text
	destinations: dict[tuple[str, str], str]  # (model code, grade) -> FED / CAL
	market_items: dict[
		tuple[str, str, str], tuple[str, ...]
	]  # export (model code, option, grade) -> item texts
	paint_aliases: dict[str, str]
	paint_names: dict[str, str]
	interior_names: dict[str, str]
	option_items: dict[tuple[str, str, str, str], tuple[str, ...]] | None = (
		None  # (model code, option, grade, year)
	)
	item_names: dict[str, str] | None = None
	name_sources: dict[str, tuple[str, ...]] | None = None  # what is named -> where its names come from

	def items(
		self,
		model_code: str,
		option: str,
		classification: str,
		model_year: str,
		fallback: dict[tuple[str, str, str], tuple[str, ...]],
	) -> tuple[str, ...] | None:
		"""The option items a car's option code fits for its grade and model year (else any year's), or None
		when the catalogue holds none."""
		key = (model_code, option.strip(), classification.strip())
		exact = (self.option_items or {}).get((*key, model_year))
		return exact if exact is not None else fallback.get(key)

	def grade(self, model_code: str, classification: str) -> str | None:
		"""A grade's text: exact, else by its first four characters (as the story labels it)."""
		grade = classification.strip()
		exact = self.grades.get((model_code, grade))
		if exact:
			return exact
		return next(
			(
				text
				for (code, g), text in sorted(self.grades.items())
				if code == model_code and g[:4] == grade[:4]
			),
			None,
		)

	def destination(self, model_code: str, classification: str, digits: dict[str, str]) -> str:
		grade = classification.strip()
		exact = self.destinations.get((model_code, grade))
		if exact:
			return exact
		if len(grade) <= DESTINATION_DIGIT:
			return ""
		digit = grade[DESTINATION_DIGIT]
		return (
			digits.get(digit)
			or DOCUMENTED_DIGITS.get(digit)
			or (f"{UNNAMED_DIGIT}{digit}" if digit.isdigit() else "")
		)


def _line_name(row: StatsRow) -> str:
	parts = (row.manufacturer, row.model, row.trim)
	return " ".join(p for p in parts if p and p != MISSING) or model_name(row.model)


def _month(built_month: str) -> str:
	"""'YYMM' -> 'YYYY-MM' (calendar), or '' when it isn't a month."""
	if len(built_month) != 4 or not built_month.isdigit() or not 1 <= int(built_month[2:]) <= 12:
		return ""
	return f"{full_year(built_month[:2])}-{built_month[2:]}"


def _code(raw: str, placeholder: str) -> str:
	code = (raw or "").strip()
	return "" if code in ("", placeholder) else code


class _Index[T]:
	"""Values in first-seen order, each with its index."""

	def __init__(self) -> None:
		self.values: dict[T, int] = {}

	def __call__(self, value: T) -> int:
		return self.values.setdefault(value, len(self.values))


def build_stats(rows: Iterable[StatsRow], catalogue: Catalogue, platform: Platform) -> dict[str, object]:
	"""The stats page's data: dimensions (years, models, regions), and per facet its values and rows of
	[year, model, region, value, cars] (indexes into the dimension and value lists)."""
	rows = list(rows)
	digits = destination_digits(catalogue.destinations)
	years: _Index[str] = _Index()
	models: _Index[str] = _Index()
	regions: _Index[Region] = _Index()
	values: dict[str, _Index[str | tuple[str, str]]] = {facet: _Index() for facet in FACETS}
	counts: dict[str, dict[tuple[int, ...], int]] = {facet: {} for facet in FACETS}

	spec_totals: dict[tuple[str, ...], int] = {}
	for row in rows:  # the original storyteller's "identical cars": same year, line, colours and option code
		spec = _spec(row)
		spec_totals[spec] = spec_totals.get(spec, 0) + row.count

	grades: dict[tuple[str, str], str | None] = {}
	# An item that names the market ("ENGLAND SPEC") is the car's region, not equipment: the options facet leaves it out.
	item_names = catalogue.item_names or {}
	market_codes = {code for code, name in item_names.items() if platform.names_a_market(name)}
	any_year: dict[tuple[str, str, str], tuple[str, ...]] = {}
	for (model_code, option, grade, _source), found in sorted((catalogue.option_items or {}).items()):
		any_year.setdefault((model_code, option, grade), found)
	for row in sorted(rows, key=lambda r: (full_year(r.model_year), model_name(r.model))):
		grade_key = (row.model_code, row.classification)
		if grade_key not in grades:
			grades[grade_key] = catalogue.grade(*grade_key)
		grade = grades[grade_key]
		region = platform.region_of(
			row.model_key,
			row.vin_region,
			catalogue.destination(row.model_code, row.classification, digits),
			catalogue.market_items.get(
				(row.model_code, row.equipment.strip(), row.classification.strip()), ()
			),
			grade,
		)
		key = (
			years(full_year(row.model_year) if row.model_year else NOT_RECORDED),
			models(model_name(row.model)),
			regions(region),
		)
		paint = _code(row.exterior, "EXT")
		paint = catalogue.paint_aliases.get(paint, paint)
		interior = _code(row.interior, "INT")
		tier = rarity_tier(spec_totals[_spec(row)]) or "common"
		items = catalogue.items(row.model_code, row.equipment, row.classification, row.model_year, any_year)
		year = full_year(row.model_year) if row.model_year else ""
		facet_values: dict[str, str | tuple[str, str]] = {
			"paint": paint,
			"interior": interior,
			"line": _line_name(row),
			"transmission": transmission(grade),
			"month": _month(row.built_month),
			"colours": (paint, interior),
			"rarity": tier,
			"generation": platform.generation(year),
			"option_records": OPTIONS_ON_RECORD[items is None],
		}
		for facet, value in facet_values.items():
			cell = (*key, values[facet](value))
			counts[facet][cell] = counts[facet].get(cell, 0) + row.count
		for item in dict.fromkeys(i for i in items or () if i not in market_codes):
			cell = (*key, values["options"](item))
			counts["options"][cell] = counts["options"].get(cell, 0) + row.count

	return {
		"total": sum(r.count for r in rows),
		"years": list(years.values),
		"models": list(models.values),
		"regions": [
			{"name": r.name, "market": r.market, "country": r.country, "note": platform.region_note(r)}
			for r in regions.values
		],
		"facets": {
			facet: {
				"values": [_describe(facet, value, catalogue) for value in values[facet].values],
				"rows": [[*cell, n] for cell, n in sorted(counts[facet].items())],
			}
			for facet in FACETS
		},
		"name_sources": {kind: list(found) for kind, found in (catalogue.name_sources or {}).items()},
	}


def _spec(row: StatsRow) -> tuple[str, ...]:
	return (
		row.model_year,
		row.model_key,
		row.model_code,
		row.interior.strip(),
		row.exterior.strip(),
		row.equipment.strip(),
	)


def _describe(facet: str, value: str | tuple[str, str], catalogue: Catalogue) -> dict[str, object]:
	"""A facet value as the page shows it."""
	text = cast("str", value)
	pair = cast("tuple[str, str]", value)
	if facet == "paint":
		return {"code": text, "name": catalogue.paint_names.get(text, MISSING) if text else NOT_RECORDED}
	if facet == "interior":
		return {
			"code": text,
			"name": catalogue.interior_names.get(text, MISSING) if text else NOT_RECORDED,
		}
	if facet == "colours":
		return {"paint": pair[0], "interior": pair[1]}
	if facet == "rarity":
		return {"code": text, "name": _(RARITY_NAMES[text]), "order": RARITY_ORDER.index(text)}
	if facet == "options":
		return {"code": text, "name": (catalogue.item_names or {}).get(text, MISSING)}
	if facet == "option_records":
		return {"code": text, "name": _(OPTIONS_ON_RECORD_NAMES[text])}
	if facet == "month":
		return {"code": text, "name": text or NOT_RECORDED}
	return {"name": value}
