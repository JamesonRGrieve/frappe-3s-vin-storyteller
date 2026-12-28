# SPDX-License-Identifier: AGPL-3.0-or-later
"""Where a 3000GT, Stealth or GTO was built for: its region, read from the factory record, and what the region means.

A car's region comes from the factory record itself, never a guess:
- a Japanese-market GTO (ASA Japan) is Japan;
- an export 3000GT (ASA General) takes the market its option code names ("ENGLAND SPEC", "GERMANY SPEC",
  "BRITISH ARMY SPEC IN WEST GERMANY"), else the market its grade text names ("... GCC"), else its drive side;
- a CAPS car with an Australian VIN (world manufacturer region 6) is Australia;
- any other CAPS car takes its grade's emissions destination from CAPS's grade table (HLP_RUI: FED, CAL or CANADA). A
  grade missing from the table takes the destination its destination digit carries in the table's other grades (2 =
  FED, 7 = CAL in every 1999 and 2004 build), else the documented digit 3 = Canada (DOCUMENTED_DIGITS).
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from vin_storyteller.messages import _, _lt
from vin_storyteller.stats import NOT_RECORDED, UNNAMED_DIGIT, Region
from vin_storyteller.tests.cars_3s.numbers import market_of

# Destination digits the grade labels don't carry: 3 = Canada (the platform's app says where that comes from).
DOCUMENTED_DIGITS = {"3": "CAN"}
DESTINATION_DIGIT = 5  # MNHEL2M: the 6th character of a North American grade is its destination digit
TRANSMISSION = re.compile(r"(?P<speeds>[0-9])F(?P<kind>[MA])/T")
TRANSMISSION_KINDS = {"M": "manual", "A": "automatic"}
JAPAN = "Japan"
NORTH_AMERICA = "North America"
EXPORT = "Export"
AUSTRALIA = "Australia"
DESTINATIONS = {"FED": "Federal (49-state)", "CAL": "California", "CAN": "Canada"}
AUSTRALIAN_VIN_REGION = "6"  # ISO 3780: a VIN starting 6 was built for Australia (Mitsubishi Australia: 6MM)
WORLD_USA = "United States of America"  # the world map's name for the USA (world-atlas, Natural Earth)
# "ENGLAND SPEC", "BRITISH ARMY SPEC IN WEST GERMANY": an export option item that names the car's market.
SPEC_ITEM = re.compile(r"^(?P<place>[A-Z][A-Z .'&-]*?) SPEC(?: IN (?P<within>[A-Z][A-Z .'&-]*))?$")
# "...,5FM/T GCC": an export grade text that names its market after the transmission.
GRADE_MARKET = re.compile(r"[0-9]F[MA]/T\s+(?P<market>[A-Z]{2,})\s*$")
# SPEC items that name equipment, not a market (Japanese GTOs).
NOT_MARKET_SPECS = {"COLD ZONE", "PATROL CAR"}
SMALL_WORDS = {"in", "of", "and", "the"}
ACRONYMS = {"EC", "EU", "UK", "GCC", "USA", "US"}
GRADE_MARKETS = {"GCC": "Gulf states (GCC)"}
# What ASA General's grade texts put after the transmission besides a market: the drive side ("…,6FM/T RHD").
NOT_MARKETS = {"LHD", "RHD"}
# A market's country on the world map (world-atlas names); a market that is itself a map name needs no entry.
MAP_COUNTRIES = {
	"England": "United Kingdom",
	"Scotland": "United Kingdom",
	"Wales": "United Kingdom",
	"Great Britain": "United Kingdom",
	"British Army in West Germany": "Germany",
	"West Germany": "Germany",
	"Holland": "Netherlands",
	"Swiss": "Switzerland",
	"Netherland": "Netherlands",
	"Federal (49-state)": WORLD_USA,
	"California": WORLD_USA,
	"Canada": "Canada",
	JAPAN: JAPAN,
	AUSTRALIA: AUSTRALIA,
}
DRIVE_SIDES = {"EL": "left-hand drive", "ER": "right-hand drive"}
# Market items that name no one country, or one the world map is too coarse to draw.
NOT_COUNTRIES = {"Non-EC", "Gibraltar"}
# The 1994 model year facelift (fixed headlamps, new bumpers) splits the cars into two generations.
SECOND_GENERATION_FROM = 1994
# Display text is marked with _lt and translated with _ where it is used (messages.py). Region and market names
# are not: they key the filters, the map and the page's addresses.
GENERATIONS = (_lt("1st generation (to 1993)"), _lt("2nd generation (1994 on)"))
REGION_NOTES = {
	"Federal (49-state)": _lt(
		"Mitsubishi's FED grade destination: built to US federal emissions rules. The factory records give a North American car's emissions destination, not the country it was sold in."
	),
	"California": _lt("Mitsubishi's CAL grade destination: built to California's emissions rules."),
	"Canada": _lt(
		"Grades with destination digit 3, which Mitsubishi's grade table marks CANADA on its other North American models; every one is a Dodge Stealth (the 3000GT wasn't sold in Canada), and they match Michael Reid's count of Stealths built to Canadian standards car for car."
	),
	"Gulf states (GCC)": _lt("Export grades whose catalogue text names the Gulf Cooperation Council market."),
	"Japan": _lt("Japanese-market GTOs, from Mitsubishi's ASA Japan catalogue."),
	"Australia": _lt(
		"Cars with an Australian VIN (world manufacturer region 6) in Mitsubishi's North American catalogue. The Australian-delivered 3000GTs (VIN JMF) are known only from owners' listings, not factory records, so the factory counts here leave them out."
	),
}


def _word(word: str, first: bool) -> str:
	if word.upper() in ACRONYMS:
		return word.upper()
	if not first and word in SMALL_WORDS:
		return word
	return "-".join(
		_word(part, True) if part.upper() in ACRONYMS else part.capitalize() for part in word.split("-")
	)


def _title(text: str) -> str:
	"""Catalogue capitals as a name: 'BRITISH ARMY SPEC IN WEST GERMANY' words -> 'British Army in West Germany',
	'NON-EC' -> 'Non-EC'."""
	return " ".join(_word(w, i == 0) for i, w in enumerate(text.strip().lower().split()))


def generation(model_year: str) -> str:
	"""A full model year's generation: up to 1993, or from the 1994 facelift on."""
	if not model_year.isdigit():
		return NOT_RECORDED
	return _(GENERATIONS[int(model_year) >= SECOND_GENERATION_FROM])


def region_note(region: Region) -> str:
	"""What a region means, for the page's (?) explanations."""
	if region.name in REGION_NOTES:
		return _(REGION_NOTES[region.name])
	if region.market == EXPORT and region.name.startswith("Export, market not recorded"):
		return _("Export cars whose option code and grade name no market; only their drive side is recorded.")
	if region.market == EXPORT:
		return _(
			"Export cars whose option code carries Mitsubishi's {0} SPEC item: the specification they were built to, not the country they were sold in."
		).format(region.name.upper())
	if region.market == NORTH_AMERICA and "destination digit" in region.name:
		return _(
			"North American cars whose grade's destination digit (its 6th character) is one Mitsubishi's grade table names no destination for, so the records don't say where they were sold."
		)
	if region.market == NORTH_AMERICA:
		return _("North American cars whose grade has no emissions destination in Mitsubishi's grade table.")
	return ""


def spec_market(descriptions: Iterable[str]) -> str | None:
	"""The market an export car's option items name ("ENGLAND SPEC" -> England), or None when none does."""
	markets: set[str] = set()
	for description in descriptions:
		match = SPEC_ITEM.match((description or "").strip().upper())
		if match and match["place"] not in NOT_MARKET_SPECS:
			place = _title(match["place"])
			markets.add(f"{place} in {_title(match['within'])}" if match["within"] else place)
	return sorted(markets)[0] if markets else None


def grade_market(label: str | None) -> str | None:
	"""The market an export grade's text names after its transmission ("...,5FM/T GCC" -> Gulf states (GCC),
	"...,6FM/T BRAZIL" -> Brazil); a drive side there ("RHD") is no market."""
	match = GRADE_MARKET.search((label or "").strip().upper())
	if not match or match["market"] in NOT_MARKETS:
		return None
	return GRADE_MARKETS.get(match["market"]) or _title(match["market"])


def region_of(
	model_key: str,
	vin_region: str,
	destination: str,
	market_items: Iterable[str] = (),
	grade_label: str | None = None,
) -> Region:
	"""A factory-record car's region, from its Model key (market), the first character of its VIN, its grade's
	destination code (FED/CAL; North America only), its option items (export only) and its grade text."""
	market = market_of(model_key)
	if market == "au":
		return Region(AUSTRALIA, AUSTRALIA, AUSTRALIA)
	if market == "jdm":
		return Region(JAPAN, JAPAN, JAPAN)
	if market == "export":
		named = spec_market(market_items) or grade_market(grade_label)
		if named:
			# The Gulf states are several countries; "Non-EC" (outside the European Community) is none.
			on_map = named not in GRADE_MARKETS.values() and named not in NOT_COUNTRIES
			return Region(named, EXPORT, MAP_COUNTRIES.get(named, named) if on_map else "")
		side = DRIVE_SIDES.get(model_key, "")
		return Region(f"Export, market not recorded{f' ({side})' if side else ''}", EXPORT)
	if vin_region == AUSTRALIAN_VIN_REGION:
		return Region(AUSTRALIA, AUSTRALIA, AUSTRALIA)
	if destination in DESTINATIONS:
		name = DESTINATIONS[destination]
		return Region(name, NORTH_AMERICA, MAP_COUNTRIES[name])
	if destination.startswith(UNNAMED_DIGIT):
		return Region(f"North America, destination digit {destination[len(UNNAMED_DIGIT) :]}", NORTH_AMERICA)
	if destination:
		return Region(f"North America ({destination})", NORTH_AMERICA)
	return Region("North America, destination not recorded", NORTH_AMERICA)


def transmission(grade: str) -> str:
	"""A grade text's transmission ("ULTIMATE LINE,6FM/T" -> 6-speed manual), "" when it names none."""
	match = TRANSMISSION.search(grade.upper())
	return f"{match['speeds']}-speed {TRANSMISSION_KINDS[match['kind']]}" if match else ""
