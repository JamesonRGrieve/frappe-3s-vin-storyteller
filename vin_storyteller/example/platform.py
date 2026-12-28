# SPDX-License-Identifier: AGPL-3.0-or-later
"""The made-up Norvane Tarn and Castrelle Quill as a platform (platform.py), and a pattern for a real one's profile."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import TYPE_CHECKING

from vin_storyteller.assets import APP_ROOT
from vin_storyteller.messages import _, _lt
from vin_storyteller.platform import MissingNumbers, NumberKind, Platform, SearchedNumber
from vin_storyteller.stats import NOT_RECORDED, Region
from vin_storyteller.story import InvalidVin, describe_production_date, has_valid_check_digit, normalize_vin

if TYPE_CHECKING:
	from vin_storyteller.search import SearchQuery
	from vin_storyteller.story import Gap

APP = APP_ROOT / "vin_storyteller"
FACTORY = "Example record"  # the provenance of every made-up car
CATALOGUE = "Example catalogue"  # what its grade and option codes mean
PREFIXES = {"0NV": "Norvane", "0CA": "Castrelle"}
YEAR_CODES = {"1": "01", "2": "02", "3": "03", "4": "04"}
EXPORT_MODEL = "NX"
SECOND_GENERATION_FROM = 2003
DESTINATIONS = {"CAN": "Canada", "USA": "United States of America"}
HOME, EXPORT = "North America", "Export"
UNKNOWN_CODE = "UNK"  # what the made-up record writes where it has no code
MARKET_ITEM = re.compile(r"^(?P<place>[A-Z][A-Z ]*) SPEC$")
TRANSMISSION = re.compile(r"(?P<speeds>[0-9])-SPEED (?P<kind>MANUAL|AUTOMATIC)")
SERIAL = re.compile(r"^[0-9]{6}$")


def _vin(raw: str | None) -> str | None:
	try:
		return normalize_vin(raw)
	except InvalidVin:
		return None


def model_year(vin: str) -> str | None:
	"""The 'YY' model year that a number's 10th character stands for."""
	return YEAR_CODES.get(vin[9])


def not_on_record(vin: str, gap: Gap | None) -> str:
	"""Why a whole number has no story, as far as the number and the cars either side of it say."""
	if vin[:3] not in PREFIXES:
		return _("That VIN starts with {0}. The made-up cars' numbers start with 0NV or 0CA.").format(vin[:3])
	if not has_valid_check_digit(vin):
		return _(
			"That VIN doesn't add up: its 9th character doesn't match the others, so one of them is mistyped."
		)
	if gap and gap.before and gap.after:
		return _(
			"That car is missing from the record. The cars either side of it were built in {0} and {1}."
		).format(describe_production_date(gap.before.built), describe_production_date(gap.after.built))
	return _("No made-up car has that VIN.")


def named_market(item: str) -> str | None:
	"""The market an option item names: "NORWAY SPEC" -> Norway."""
	found = MARKET_ITEM.match(item.strip().upper())
	return found["place"].title() if found else None


def names_a_market(item: str) -> bool:
	return named_market(item) is not None


def region_of(
	model_key: str,
	vin_region: str,
	destination: str,
	market_items: Iterable[str] = (),
	grade_label: str | None = None,
) -> Region:
	if model_key == EXPORT_MODEL:
		named = next(filter(None, map(named_market, market_items)), "")
		return Region(named, EXPORT, named) if named else Region("Export, market not recorded", EXPORT)
	country = DESTINATIONS.get(destination, "")
	return Region(country or "North America, country not recorded", HOME, country)


def region_note(region: Region) -> str:
	if region.market == EXPORT:
		return _("Cars whose option code names the market they were built for.")
	return _("Cars whose grade code says which country they were built for.")


def generation(year: str) -> str:
	if not year.isdigit():
		return NOT_RECORDED
	return (
		_("2nd generation (2003 on)")
		if int(year) >= SECOND_GENERATION_FROM
		else _("1st generation (to 2002)")
	)


def transmission(grade: str) -> str:
	found = TRANSMISSION.search(grade.upper())
	return f"{found['speeds']}-speed {found['kind'].lower()}" if found else ""


def missing_markets(query: SearchQuery) -> tuple[str, ...]:
	"""The home market's record has a gap; the export record has none."""
	markets_fit = not query.markets or HOME in query.markets
	return ("home",) if markets_fit and (not query.models or "Tarn" in query.models) else ()


def searched_number(text: str) -> SearchedNumber | None:
	vin = _vin(text)
	if vin and vin.startswith("0NV"):
		return SearchedNumber("home", vin[11:], key=vin, model_year=model_year(vin) or "")
	return SearchedNumber("", text) if SERIAL.match(text) else None


EXAMPLE = Platform(
	site_name="Example Storyteller",
	site_address="example.com/storyteller",
	numbers=(NumberKind(_vin, not_on_record, neighbours=True),),
	invalid_number=_lt("Check the number: a VIN has 17 characters and never the letters I, O or Q."),
	invalid_code=_lt(
		"That isn't a paint, interior or option code: codes are two to four letters and digits, and an option code goes with its model code (e.g. NT20)."
	),
	code_not_found=_lt("No made-up car carries that code."),
	makers=("Norvane", "Castrelle"),
	models=("Tarn", "Quill"),
	unknown_model=_lt("Model: choose Tarn or Quill."),
	search_file="example-storyteller-search.csv",
	factory_sources=(FACTORY,),
	catalogue_sources=(),
	home_market="home",
	markets={"export": (EXPORT_MODEL,)},
	region_of=region_of,
	region_note=region_note,
	names_a_market=names_a_market,
	generation=generation,
	model_year=model_year,
	market_items_source=CATALOGUE,
	missing=MissingNumbers(markets=missing_markets, searched=searched_number, undated_years=frozenset()),
	migrations=APP / "example" / "migrations",  # none: record.py makes the cars
	swatches=APP / "public" / "example" / "swatches.json",
	database="example_production",
	in_site_database=True,
	placeholders={"paint": UNKNOWN_CODE, "interior": UNKNOWN_CODE, "option": UNKNOWN_CODE},
	model_code=re.compile(r"^[NC][TQ][0-9]{2}$"),
	transmission=transmission,
	destination_digit=3,
)
