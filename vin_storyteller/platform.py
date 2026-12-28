# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a platform says about its cars, so the storyteller itself knows no make or model.

A platform's profile is plain data and functions, with no Frappe in it. It names the identifying numbers its cars
carry: how to read each one, and what to say when the record has no such car. The storyteller assumes nothing about
a number's length, letters or meaning.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, Protocol

from vin_storyteller.story import PAGES

if TYPE_CHECKING:
	from pathlib import Path

	from vin_storyteller.explain import Explains
	from vin_storyteller.search import SearchQuery
	from vin_storyteller.stats import Region
	from vin_storyteller.story import Gap

NONE: Mapping[str, str] = MappingProxyType({})
MODEL_CODE = re.compile(r"^[A-Z0-9]{2,8}$")


def _not_said(_grade: str) -> str:
	return ""


@dataclass(frozen=True)
class NumberKind:
	"""One kind of identifying number: a VIN, a chassis number, a commission number."""

	# The number as the record stores it, or None when it isn't this kind.
	parse: Callable[[str | None], str | None]
	not_on_record: Callable[[str, Gap | None], str]  # what to say when the record has no such car
	neighbours: bool = False  # whether the cars either side of a missing number help to explain it


class RegionOf(Protocol):
	"""Where a car was built for, from its Model key, its number's first character, its grade's destination, the
	option items that name a market, and its grade's text."""

	def __call__(
		self,
		model_key: str,
		vin_region: str,
		destination: str,
		market_items: Iterable[str] = ...,
		grade_label: str | None = ...,
	) -> Region: ...


@dataclass(frozen=True)
class SearchedNumber:
	"""The car a search text names, as the known missing ranges (table MissingRange) are kept."""

	market: str  # the ranges' market, or "" for a serial alone
	serial: str
	key: str = ""  # the whole number as the record stores it, "" for a serial alone
	model_year: str | None = None  # only ranges of this model year; None for any
	pattern: str | None = None  # only ranges with this VinPattern; None for any


@dataclass(frozen=True)
class MissingNumbers:
	"""How a search finds the platform's known missing ranges."""

	markets: Callable[[SearchQuery], tuple[str, ...]]  # the ranges' markets its filters can cover
	searched: Callable[[str], SearchedNumber | None]
	undated_years: frozenset[str]  # 'YY': the model years that ranges with no year of their own may be


@dataclass(frozen=True)
class Platform:
	site_name: str  # the site its pages belong to, on share cards and link previews
	site_address: str  # the storyteller's address, as a share card prints it
	numbers: tuple[NumberKind, ...]  # tried in order
	invalid_number: str  # marked with _lt: what to say to text that is none of them
	invalid_code: str  # marked with _lt: what to say to text that is no paint, interior or option code
	code_not_found: str  # marked with _lt: what to say to a code no factory record carries
	makers: tuple[str, ...]  # its makes in display order; a paint has a name from each that named it
	models: tuple[str, ...]  # the model names a search can ask for, as the Model table writes them
	unknown_model: str  # marked with _lt: what to say to any other
	search_file: str  # the file name of a search's CSV
	factory_sources: tuple[str, ...]  # the provenances that are factory records: only these count
	catalogue_sources: tuple[str, ...]  # provenances of cars on record that never count
	home_market: str  # the market of every Model key that `markets` doesn't name
	markets: Mapping[str, tuple[str, ...]]  # each other market's Model keys; positions stay within a market
	region_of: RegionOf
	region_note: Callable[[Region], str]  # what a region means, for the statistics page's explanations
	names_a_market: Callable[[str], bool]  # whether an option item's text names a market, not equipment
	generation: Callable[[str], str]  # a full model year's generation
	model_year: Callable[[str], str | None]  # the 'YY' model year a number encodes, None when it says none
	market_items_source: str  # the source whose option items name a car's market, "" for none
	missing: MissingNumbers
	migrations: Path  # the folder of its own data files
	swatches: Path  # its colour chart, swatches.json
	database: str  # its production record's database, where the site config names none
	in_site_database: bool = (
		False  # its record's tables are in the site's own database, read with the site's own login
	)
	builds_shared_tables: bool = False  # its files made the shared tables, being older than sql/schema
	pages: str = PAGES  # where its pages are on its website
	key: str = (
		""  # its short name, "gt": what tells it from the site's other platforms; "" only where it is alone
	)
	# What its record writes where it holds no code for a car, by kind of code (story.CODE_KINDS). Never a code page.
	placeholders: Mapping[str, str] = NONE
	model_code: re.Pattern[str] = MODEL_CODE  # a chassis model code: what an option code belongs to
	# What a grade's text says of the transmission, "" for nothing.
	transmission: Callable[[str], str] = _not_said
	# Where a grade code has its destination digit, counted from 0, and the digits' destinations that its grade table
	# doesn't have. None where the grades have no such digit.
	destination_digit: int | None = None
	documented_digits: Mapping[str, str] = NONE
	# How it explains a number whose car its record doesn't list, None where only the record speaks.
	explains: Explains | None = None

	def market_of(self, model: str) -> str:
		"""Which market's numbering a car's positions and totals count within, from its Model key."""
		return next((market for market, models in self.markets.items() if model in models), self.home_market)

	def read_number(self, raw: str | None) -> tuple[NumberKind, str] | None:
		"""Which kind of number the visitor typed, and the number as the record stores it; None for neither."""
		for kind in self.numbers:
			if key := kind.parse(raw):
				return kind, key
		return None
