# SPDX-License-Identifier: AGPL-3.0-or-later
"""The numbers, markets, model years and sources of the 3000GT, Stealth and GTO, and what to say of a number that
isn't on record."""

from __future__ import annotations

import re

from vin_storyteller.messages import _, _lt
from vin_storyteller.story import (
	Gap,
	InvalidVin,
	describe_production_date,
	full_year,
	has_valid_check_digit,
)

# Factory production records, named by the Mitsubishi catalogue build they came from (operator 2026-10-27). Only
# these tell full stories and count in positions and totals.
CAPS = "CAPS 1999"  # the original export: Reid's NA9199, from CAPS PASEN/SHARYO dated 1999-09-16
CAPS_2004 = (
	"CAPS 2004"  # cars only the 2004 WINCAPS build holds (the 1997 Nov 1996 - Jan 1997 block, two 1999s)
)
ASA_JAPAN = "ASA Japan 2008"  # every Japanese-market GTO, from Mitsubishi's ASA Japan EPC (2008-02-22)
ASA_GENERAL = "ASA General 2008"  # export-market 3000GTs (UK and others), from Mitsubishi's ASA General EPC
ASA_USA = "ASA USA 2007"  # US 3000GTs only ASA USA (2007-12-28) holds: one car, JA3AN74K2SY018786 (operator 2026-10-27)
FACTORY_PROVENANCES = (CAPS, CAPS_2004, ASA_JAPAN, ASA_GENERAL, ASA_USA)
# Cars on record from an online Mitsubishi parts catalogue's vehicle page (migration 0012): their codes, build month
# and option list are the catalogue's, but they are no factory production record, so they never count.
PARTSOUQ_EU = "PartsSouq EU"  # the European 3000GTs no factory record we hold has, read per VIN on PartsSouq
CATALOGUE_PROVENANCES = (PARTSOUQ_EU,)
# Japanese-market GTOs carry a chassis number, not a 17-character VIN: Z15A- or Z16A- and seven digits (Mitsubishi
# service campaign SC059; card 327). Mitsubishi's ASA Japan catalogue holds every one of them.
CHASSIS_PATTERN = re.compile(r"^Z1[56]A-?[0-9]{7}$")
CHASSIS_NOT_ON_RECORD = _lt(
	"That's a Japanese-market Mitsubishi GTO chassis number, but it isn't in Mitsubishi's own record of the GTOs it built (the ASA Japan parts catalogue, 23,369 cars). Please check it against the plate in the engine bay or your car's papers; if it's right, please email storyteller@3shub.com."
)
CHASSIS_MODELS = {"Z15A": "G5", "Z16A": "G6"}  # chassis family -> Model key (migration 0004)
EXPORT_MODELS = {"EL": "LHD", "ER": "RHD"}  # export-market 3000GT Model keys by drive side (migration 0007)
AUSTRALIAN_MODEL = "AU"  # Australian-delivered 3000GTs (migration 0011)
MARKET_MODELS = {
	"jdm": tuple(CHASSIS_MODELS.values()),
	"export": tuple(EXPORT_MODELS),
	"au": (AUSTRALIAN_MODEL,),
}


def market_of(model: str) -> str:
	"""Which numbering a car's positions and totals count within: 'us', 'jdm' (GTO), 'export' or 'au'."""
	return next((market for market, models in MARKET_MODELS.items() if model in models), "us")


# Export-market 3000GTs (ASA General): 17-character VINs from JMA/JMY without an ISO check digit, or, for 1992-94
# cars, a 14-character frame number such as DMNZ16APY00001 (card 331).
EXPORT_VIN_PREFIXES = ("JMA", "JMY")
AUSTRALIAN_VIN_PREFIX = "JMF"  # Mitsubishi Australia (3SI's Aus-delivered list: JMFJF5S24...J000001-000117)
AUSTRALIAN_NOT_ON_RECORD = _lt(
	"That's an Australian-delivered Mitsubishi 3000GT VIN (JMF). Mitsubishi's catalogues we can read hold no Australian cars, so they're added from owners' listings; this one isn't listed yet. Please email storyteller@3shub.com with your VIN, colour and state."
)
FRAME_PATTERN = re.compile(r"^(?=[A-Z0-9]{14}$)[A-Z]{2,3}Z16A[A-Z0-9]+$")
EXPORT_NOT_ON_RECORD = _lt(
	"That's an export-market Mitsubishi 3000GT {kind}, but it isn't in Mitsubishi's record of the export cars (the ASA General parts catalogue, 756 cars). Please check it against your car's plate or papers; if it's right, please email storyteller@3shub.com."
)


def is_frame_number(raw: str | None) -> bool:
	"""An export 3000GT's 14-character frame number (e.g. DMNZ16APY00001), spaces and dashes ignored."""
	return bool(FRAME_PATTERN.match(normalize_frame(raw)))


def normalize_frame(raw: str | None) -> str:
	return "".join(c for c in (raw or "").upper() if c.isalnum())


def is_chassis_number(raw: str | None) -> bool:
	"""A JDM GTO chassis number (Z15A-/Z16A- and seven digits, the dash optional)."""
	return bool(CHASSIS_PATTERN.match("".join((raw or "").split()).upper()))


def normalize_chassis(raw: str | None) -> str:
	"""A GTO chassis number in canonical form ('Z16A-0011452'), or InvalidVin."""
	compact = "".join((raw or "").split()).upper()
	if not CHASSIS_PATTERN.match(compact):
		raise InvalidVin(compact)
	family, digits = compact[:4], compact[-7:]
	return f"{family}-{digits}"


# What a VIN that isn't on record can still tell us (positions 1-3, 10 and 12-17).
MANUFACTURER_CODES = {
	"JA3": "Mitsubishi",
	"JB3": "Dodge",
}  # every car in the CAPS export starts with one of these
YEAR_CODES = {
	"M": "91",
	"N": "92",
	"P": "93",
	"R": "94",
	"S": "95",
	"T": "96",
	"V": "97",
	"W": "98",
	"X": "99",
}
SPECIAL_SERIALS = 100  # 000001-000100: usually crash-test or promotional cars
REPORT = _lt("please email storyteller@3shub.com with your VIN so we can add it")


def year_code(vin: str) -> str | None:
	"""The two-digit model year a VIN's 10th character encodes, if it is a 1991-1999 code."""
	return YEAR_CODES.get(vin[9])


def not_found_message(vin: str, gap: Gap | None) -> str | None:
	"""Why a well-formed VIN has no production record, when the VIN or the record around it says; None otherwise."""
	if vin[:3] in EXPORT_VIN_PREFIXES:
		return _(EXPORT_NOT_ON_RECORD).format(kind=_("VIN"))
	if vin.startswith(AUSTRALIAN_VIN_PREFIX):
		return _(AUSTRALIAN_NOT_ON_RECORD)
	maker = MANUFACTURER_CODES.get(vin[:3])
	if maker is None:
		return _(
			"That VIN starts with {prefix}, so it wasn't issued for a North American Mitsubishi 3000GT or Dodge Stealth: theirs start with JA3 (Mitsubishi) or JB3 (Dodge). A Japanese-market GTO carries a chassis number instead of a VIN, and those aren't in the production record yet."
		).format(prefix=vin[:3])
	year = year_code(vin)
	if year is None:
		return _(
			"The 10th character of that VIN, {character}, isn't a 1991–1999 model year code, so it isn't a 3000GT or Stealth VIN. Please check it against the plate at the base of your windshield."
		).format(character=vin[9])
	if not has_valid_check_digit(vin):
		return _(
			"That VIN doesn't add up: its 9th character is a check digit calculated from the other 16, and it doesn't match them, so one of the characters is almost certainly mistyped. Please check it against the plate at the base of your windshield."
		)
	if gap is None:
		return None
	return _gap_message(vin[11:], full_year(year), gap)


def _gap_message(serial: str, model_year: str, gap: Gap) -> str | None:
	"""Where a missing serial falls among its model year's cars on record, and what to do about it."""
	report = _(REPORT)
	if gap.before and gap.after:
		return _(
			"Serial {serial} isn't in the factory record for the {model_year} model year, but the cars either side of it are: serial {before} was built in {before_built} and serial {after} in {after_built}. That stretch is missing from the export Mitsubishi made, so your car is almost certainly genuine; {report}."
		).format(
			serial=serial,
			model_year=model_year,
			before=gap.before.serial,
			before_built=describe_production_date(gap.before.built),
			after=gap.after.serial,
			after_built=describe_production_date(gap.after.built),
			report=report,
		)
	if gap.after:
		special = (
			" " + _("Serial numbers 000001 to 000100 were usually crash-test or promotional cars.")
			if int(serial) <= SPECIAL_SERIALS
			else ""
		)
		return _(
			"Serial {serial} comes before the first {model_year} car in the factory record (serial {after}, built in {after_built}), and the export is missing cars from the start of some model years.{special} If your VIN is right, {report}."
		).format(
			serial=serial,
			model_year=model_year,
			after=gap.after.serial,
			after_built=describe_production_date(gap.after.built),
			special=special,
			report=report,
		)
	if gap.before:
		return _(
			"Serial {serial} comes after the last {model_year} car in the factory record (serial {before}, built in {before_built}). Please check the VIN; if it's right, {report}."
		).format(
			serial=serial,
			model_year=model_year,
			before=gap.before.serial,
			before_built=describe_production_date(gap.before.built),
			report=report,
		)
	return None
