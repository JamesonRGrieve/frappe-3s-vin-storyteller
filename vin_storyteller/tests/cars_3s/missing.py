# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which known missing 3000GT, Stealth and GTO numbers a search covers (table MissingRange, migration 0011)."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from vin_storyteller.platform import MissingNumbers, SearchedNumber
from vin_storyteller.tests.cars_3s.numbers import YEAR_CODES

if TYPE_CHECKING:
	from vin_storyteller.search import SearchQuery

NORTH_AMERICAN_REGIONS = {"Federal (49-state)", "California", "Canada"}
AUSTRALIAN_YEARS = frozenset({"92", "93", "94", "95"})  # the 117 Australian cars' year letters N, P, R, S
FULL_VIN = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")
MISSING_MARKET_NAMES = (("us", "North America"), ("au", "Australia"), ("jp", "Japan"))
CHASSIS_NUMBER = re.compile(r"^(Z1[56]A)-?0([0-9]{6})$")  # a Japanese GTO's: Z16A-0011338


def missing_markets(query: SearchQuery) -> tuple[str, ...]:
	"""Which missing-range markets ('us', 'au', 'jp') the query's model, market and region filters can cover."""
	markets = {"us", "au", "jp"}
	if query.models:
		if "Stealth" not in query.models and "3000GT" not in query.models:
			markets &= {"jp"}
		if "3000GT" not in query.models:
			markets.discard("au")  # the Australian cars are 3000GTs
		if "GTO" not in query.models:
			markets.discard("jp")  # the Japanese cars are GTOs
	chosen = set(query.markets) | {
		"North America" if r in NORTH_AMERICAN_REGIONS or r.startswith("North America") else r
		for r in query.regions
	}
	if chosen:
		markets &= {m for m, name in MISSING_MARKET_NAMES if name in chosen}
	return tuple(sorted(markets))


def searched_number(text: str) -> SearchedNumber | None:
	"""The car a search text names: a full US or Australian VIN, a Japanese chassis number, or a 6-digit serial."""
	if FULL_VIN.match(text):
		if text.startswith(("JA3", "JB3")):
			return SearchedNumber("us", text[11:], key=text, model_year=YEAR_CODES.get(text[9], ""))
		if text.startswith("JMF"):
			return SearchedNumber("au", text[11:], key=text)
		return None
	chassis = CHASSIS_NUMBER.match(text)
	if chassis:
		# Z16A's numbers, not Z15A's.
		return SearchedNumber("jp", chassis[2], key=f"{chassis[1]}-0{chassis[2]}", pattern=f"{chassis[1]}-0")
	if re.fullmatch(r"[0-9]{6}", text):
		return SearchedNumber("", text)
	return None


MISSING_NUMBERS = MissingNumbers(
	markets=missing_markets, searched=searched_number, undated_years=AUSTRALIAN_YEARS
)
