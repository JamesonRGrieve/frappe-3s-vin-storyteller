# SPDX-License-Identifier: AGPL-3.0-or-later
"""The 3000GT, Stealth and GTO as a platform (platform.py)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

from vin_storyteller.messages import _, _lt
from vin_storyteller.platform import NumberKind, Platform
from vin_storyteller.story import InvalidVin, normalize_vin
from vin_storyteller.tests.cars_3s.missing import MISSING_NUMBERS
from vin_storyteller.tests.cars_3s.numbers import (
	ASA_GENERAL,
	CATALOGUE_PROVENANCES,
	CHASSIS_NOT_ON_RECORD,
	EXPORT_NOT_ON_RECORD,
	FACTORY_PROVENANCES,
	MARKET_MODELS,
	is_chassis_number,
	is_frame_number,
	normalize_chassis,
	normalize_frame,
	not_found_message,
	year_code,
)
from vin_storyteller.tests.cars_3s.regions import (
	DESTINATION_DIGIT,
	DOCUMENTED_DIGITS,
	generation,
	region_note,
	region_of,
	spec_market,
	transmission,
)
from vin_storyteller.tests.cars_3s.updates import MIGRATIONS_DIR

if TYPE_CHECKING:
	from vin_storyteller.story import Gap

# Messages are marked with _lt and translated with _ where an answer uses them (messages.py).
# One literal each: Frappe's extractor reads no concatenation.
# Names every number the form takes, so a GTO or export owner who mistypes isn't told theirs needs 17.
INVALID = _lt(
	"Check the number: a VIN has 17 characters and never the letters I, O or Q; a Japanese-market GTO's chassis number starts with Z15A- or Z16A-; an export car's frame number has 14 characters."
)
NOT_FOUND = _lt(
	"According to our records, that VIN does not belong to a Mitsubishi 3000GT or Dodge Stealth. Please check your input (remember, VINs never have O's, Q's or I's because they look like 0's and 1's). If you're sure it is correct, your vehicle may be a 'lost VIN', please email storyteller@3shub.com with your VIN."
)
CODE_INVALID = _lt(
	"That isn't a paint, interior or option code: codes are two to four letters and digits, and an option code goes with its chassis model code (e.g. Z16A)."
)
CODE_NOT_FOUND = _lt("No car in Mitsubishi's factory records carries that code.")


def _chassis(raw: str | None) -> str | None:
	return normalize_chassis(raw) if is_chassis_number(raw) else None


def _chassis_not_on_record(_key: str, _gap: Gap | None) -> str:
	return _(CHASSIS_NOT_ON_RECORD)


def _frame(raw: str | None) -> str | None:
	return normalize_frame(raw) if is_frame_number(raw) else None


def _frame_not_on_record(_key: str, _gap: Gap | None) -> str:
	return _(EXPORT_NOT_ON_RECORD).format(kind=_("frame number"))


def _vin(raw: str | None) -> str | None:
	try:
		return normalize_vin(raw)
	except InvalidVin:
		return None


def _vin_not_on_record(key: str, gap: Gap | None) -> str:
	return not_found_message(key, gap) or _(NOT_FOUND)


def _names_a_market(item: str) -> bool:
	return spec_market([item]) is not None


THREE_S = Platform(
	site_name="3S Hub",
	site_address="3shub.ca/storyteller",
	numbers=(
		NumberKind(_chassis, _chassis_not_on_record),  # a Japanese GTO's: Z16A-0011452
		NumberKind(_frame, _frame_not_on_record),  # an early export 3000GT's: DMNZ16APY00001
		NumberKind(_vin, _vin_not_on_record, neighbours=True),
	),
	invalid_number=INVALID,
	invalid_code=CODE_INVALID,
	code_not_found=CODE_NOT_FOUND,
	makers=("Mitsubishi", "Dodge"),
	models=("3000GT", "Stealth", "GTO"),
	unknown_model=_lt("Model: choose 3000GT, Stealth or GTO."),
	search_file="3shub-storyteller-search.csv",
	factory_sources=FACTORY_PROVENANCES,
	catalogue_sources=CATALOGUE_PROVENANCES,
	home_market="us",
	markets=MARKET_MODELS,
	region_of=region_of,
	region_note=region_note,
	names_a_market=_names_a_market,
	generation=generation,
	model_year=year_code,
	market_items_source=ASA_GENERAL,
	missing=MISSING_NUMBERS,
	migrations=MIGRATIONS_DIR,
	swatches=Path(__file__).parent / "swatches.json",
	database="3s_production",
	builds_shared_tables=True,
	placeholders={"paint": "EXT", "interior": "INT", "option": "EQU"},
	model_code=re.compile(r"^[A-Z][0-9]{2}[A-Z]$"),  # Z11A, Z15A, Z16A
	transmission=transmission,
	destination_digit=DESTINATION_DIGIT,
	documented_digits=DOCUMENTED_DIGITS,
)
