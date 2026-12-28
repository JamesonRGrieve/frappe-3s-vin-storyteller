# SPDX-License-Identifier: AGPL-3.0-or-later
"""The story of a 3000GT / Stealth, told from its VIN and its factory production record.

Pure logic: no Frappe and no database here, so every rule is unit-testable.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, cast

from vin_storyteller.messages import _, _lt

if TYPE_CHECKING:
	from vin_storyteller.platform import Platform

# Visitor-facing text is marked with _lt and translated with _ where it is used (messages.py); one literal each,
# because Frappe's extractor reads no concatenation.
VIN_PATTERN = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")  # 17 characters, never I, O or Q
MISSING = "MISSING"  # the record's own placeholder for an undeciphered code
PERIOD_NAMES = {"1": _lt("1st"), "2": _lt("2nd"), "3": _lt("3rd")}
MONTH_NAMES = (
	_lt("January"),
	_lt("February"),
	_lt("March"),
	_lt("April"),
	_lt("May"),
	_lt("June"),
	_lt("July"),
	_lt("August"),
	_lt("September"),
	_lt("October"),
	_lt("November"),
	_lt("December"),
)


class InvalidVin(ValueError):
	"""Raised when the input cannot be a VIN."""


def normalize_vin(raw: str | None) -> str:
	"""The VIN in canonical form (upper case, no whitespace), or InvalidVin."""
	vin = "".join((raw or "").split()).upper()
	if not VIN_PATTERN.match(vin):
		raise InvalidVin(vin)
	return vin


NAME_MAX = 100  # StoriesTold.Name


class InvalidName(ValueError):
	"""No usable name: blank, or longer than StoriesTold.Name holds."""


def normalize_name(raw: str | None) -> str:
	"""The visitor's name as logged with their story (whitespace collapsed), or InvalidName."""
	name = " ".join((raw or "").split())
	if not name or len(name) > NAME_MAX:
		raise InvalidName(name)
	return name


def full_year(two_digit_year: str) -> str:
	"""'91' -> '1991'; '00' -> '2000' (the last GTOs are 2000 model years)."""
	return f"{'20' if two_digit_year < '50' else '19'}{two_digit_year}"


def describe_production_date(code: str) -> str:
	"""A 'YYMMP' production date (year, month, period 1-3) as 'the 2nd production period of March, 1992'; a
	catalogue record's 'YYMM' (the month alone) as 'June 1992'."""
	code = code.strip()
	year, month, period = code[0:2], code[2:4], code[4:5]
	month_name = (
		_(MONTH_NAMES[int(month) - 1]) if month.isdigit() and 1 <= int(month) <= 12 else _("an unknown month")
	)
	if len(code) == 4:
		return _("{month} {year}").format(month=month_name, year=full_year(year))
	return _("the {period} production period of {month}, {year}").format(
		period=_(PERIOD_NAMES[period]) if period in PERIOD_NAMES else _("Unknown"),
		month=month_name,
		year=full_year(year),
	)


# PartsSouq names some option combinations by group markers ("KXX + QXX"): they stand for items of the code, not
# items themselves (card 388 option review).
GROUP_MARKER = re.compile(r"^[A-Z]XX( \+ [A-Z]XX)*$")

# ISO 3779 check digit (the VIN's 9th character): every one of the 151,454 CAPS 1999 VINs has a correct one, so a VIN
# whose check digit fails was almost certainly mistyped.
_VIN_VALUES = {
	**{str(d): d for d in range(10)},
	**dict(zip("ABCDEFGH", range(1, 9), strict=True)),
	**dict(zip("JKLMN", range(1, 6), strict=True)),
	"P": 7,
	"R": 9,
	**dict(zip("STUVWXYZ", range(2, 10), strict=True)),
}
_VIN_WEIGHTS = (8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2)


def check_digit(vin: str) -> str:
	"""The check digit a 17-character VIN should carry in position 9."""
	remainder = sum(_VIN_VALUES[c] * w for c, w in zip(vin, _VIN_WEIGHTS, strict=True)) % 11
	return "X" if remainder == 10 else str(remainder)


def has_valid_check_digit(vin: str) -> bool:
	return check_digit(vin) == vin[8]


TOLD_MIN_LETTERS = 3


def told_search(raw: str | None, platform: Platform) -> tuple[str, str] | None:
	"""What to look for in the log of stories told: ("VIN", a whole number) or ("Name", part of a name). None for less
	than TOLD_MIN_LETTERS of a name, so that nobody pages through every visitor."""
	if read := platform.read_number(raw):
		return "VIN", read[1]
	name = " ".join((raw or "").split())
	letters = sum(c.isalnum() for c in name)
	return ("Name", name) if letters >= TOLD_MIN_LETTERS else None


@dataclass(frozen=True)
class Neighbour:
	"""The nearest car on record on one side of a missing serial, in the same model year."""

	serial: str
	built: str  # 'YYMMP'


@dataclass(frozen=True)
class Gap:
	"""Where a missing VIN's serial falls among the model year's cars on record."""

	before: Neighbour | None
	after: Neighbour | None


# Migration 0015's provenance for an interior colour known only from its code's trim letter: always shown as likely.
TRIM_LETTER = "US trim letter (inferred)"


def label_text(description: str | None, provenance: str) -> str:
	"""A label table's name as shown: MISSING when blank, and marked likely when it is inferred, not evidenced."""
	if not description or description == MISSING:
		return MISSING
	return _("{0} (likely)").format(description) if provenance == TRIM_LETTER else description


@dataclass(frozen=True)
class Coded:
	"""A factory code and what it means."""

	code: str
	description: str
	source: str = ""  # where the name comes from (migration 0015), "" when there is none


@dataclass(frozen=True)
class ModelCount:
	model: str  # Model.Model: 3000GT, Stealth, GTO
	count: int


# What each cross-model breakdown counts: every factory record of every model and market, matching on...
BREAKDOWN_SCOPES = {
	"year": _lt("built for the same model year"),
	"colour": _lt("in the same exterior colour, every year"),
	"colour_year": _lt("in the same exterior colour for the same model year"),
	"interior": _lt("with the same interior, every year"),
	"colours": _lt("with the same exterior and interior colours, every year"),
	"period": _lt("built in the same production period, every market"),
	"month": _lt("built in the same production month, every market"),
}


@dataclass(frozen=True)
class Breakdown:
	"""How many factory-record cars of every model share something with this one, and of which models."""

	scope: str  # a BREAKDOWN_SCOPES key
	total: int
	by_model: tuple[ModelCount, ...]  # largest first

	@property
	def description(self) -> str:
		return _(BREAKDOWN_SCOPES[self.scope])


@dataclass(frozen=True)
class Position:
	"""This car's place in a run: number `position` out of `total`."""

	position: int
	total: int


HISTORY_TYPES = ("auction", "photo", "sale", "registration", "service", "article", "other")

# (largest total in the tier, tier id, name), rarest first (operator 2026-11-13). Every car has a tier: a run of more
# than 100 is "common" (grey). The one table the story, the stats page and the share card name tiers from.
RARITY_TIERS = (
	(1, "one_of_one", _lt("One of one")),  # fully iridescent, holographic
	(2, "one_of_two", _lt("One of two")),  # platinum, a hint of iridescence
	(3, "one_of_three", _lt("One of three")),  # platinum
	(5, "five", _lt("Five or fewer")),  # gold
	(10, "ten", _lt("Ten or fewer")),  # silver
	(25, "twenty_five", _lt("25 or fewer")),  # copper
	(50, "fifty", _lt("50 or fewer")),  # Fiji Blue
	(100, "hundred", _lt("100 or fewer")),  # Morocco Red
)
COMMON_TIER, COMMON_NAME = "common", _lt("More than 100")  # grey
TIER_NAMES = {**{tier: name for _ceiling, tier, name in RARITY_TIERS}, COMMON_TIER: COMMON_NAME}
TIER_ORDER = (*(tier for _ceiling, tier, _name in RARITY_TIERS), COMMON_TIER)
RARITY_SCOPES = {
	"spec": _lt("in this exact specification (year, model, colours and equipment)"),
	"colour": _lt("in this colour for this model and year"),
	"model": _lt("of this model built for the model year"),
}


def rarity_tier(total: int) -> str | None:
	"""The rarity tier for a production run of `total` cars (100 or fewer), or None when it is not rare."""
	return next((tier for ceiling, tier, _name in RARITY_TIERS if 0 < total <= ceiling), None)


@dataclass(frozen=True)
class Rarity:
	scope: str  # a RARITY_SCOPES key
	total: int
	tier: str

	@property
	def description(self) -> str:
		return _(RARITY_SCOPES[self.scope])

	@property
	def tier_name(self) -> str:
		return _(TIER_NAMES[self.tier])


SAFE_URL = re.compile(r"^https?://[^\s<>\"']+$", re.IGNORECASE)


def safe_url(url: str | None) -> str | None:
	"""The URL if it is a plain http(s) link, else None (never a javascript:/data: or malformed link)."""
	return url if url and SAFE_URL.match(url) else None


@dataclass(frozen=True)
class HistoryRecord:
	"""Something known about this car after it left the factory: an auction, a photo set, a sale…"""

	kind: str
	title: str
	url: str | None
	date: str | None  # ISO date
	source: str | None
	provenance: str


@dataclass(frozen=True)
class Story:
	vin: str
	provenance: str  # where this VIN's production record came from, e.g. CAPS 1999
	history: tuple[HistoryRecord, ...]
	model_year: str
	manufacturer: str
	model: str
	trim: str
	exterior: Coded
	interior: Coded
	equipment: Coded
	built: str
	built_in_period: int
	built_in_month: int
	year_started: str
	model_started: str
	in_year: Position
	in_model: Position
	in_colour: Position
	among_identical: Position
	partial: bool = (
		False  # on record from another source than CAPS: no build date, codes, positions or rarity
	)
	classification: Coded = Coded("", "")  # the factory grade code and Mitsubishi's description of it
	model_code: str = (
		""  # the chassis model code (Z11A, Z15A, Z16A): an option code means something per model code
	)
	in_interior: Position = Position(0, 0)  # its place among its year and model line's cars in its interior
	in_colours: Position = Position(0, 0)  # ... in its paint and interior together
	line_code: str = ""  # the Model key ('VR'): with the year and codes, what the identical-car count matches
	built_code: str = ""  # the build date as stored, 'YYMMP' ('' when not on record)
	series: str = (
		""  # the numbering series its positions and totals count within ('us', 'jdm', 'export', 'au')
	)
	equipment_items: tuple[Coded, ...] = ()  # what the equipment (option) code fits, item by item
	features: tuple[
		str, ...
	] = ()  # factory-fitted equipment the parts catalogue gives its grade and build date
	breakdowns: tuple[Breakdown, ...] = ()  # across every model: same colour, same period, ...
	# Where equipment_items came from: '' for Mitsubishi's catalogue entry for the code, else the source of the
	# car's own option list (e.g. 'PartsSouq 2026-11'), whose items carry no item codes.
	equipment_source: str = ""
	# Where the maker, model and trim names come from (Model.Provenance, migration 0015).
	name_source: str = ""

	@property
	def vehicle_name(self) -> str:
		return " ".join(part for part in (self.model_year, self.manufacturer, self.model, self.trim) if part)

	@property
	def rarities(self) -> list[Rarity]:
		"""Every scope in which this car is rare, rarest first."""
		if self.partial:
			return []
		runs = {
			"spec": self.among_identical.total,
			"colour": self.in_colour.total,
			"model": self.in_model.total,
		}
		found = [Rarity(scope, total, tier) for scope, total in runs.items() if (tier := rarity_tier(total))]
		if not found and self.among_identical.total:  # no rare run: its exact spec, as common (grey)
			found = [Rarity("spec", self.among_identical.total, COMMON_TIER)]
		return sorted(found, key=lambda r: (TIER_ORDER.index(r.tier), r.total))

	def as_dict(self) -> dict[str, object]:
		rarities = self.rarities
		return {
			**asdict(self),
			"breakdowns": [{**asdict(b), "description": b.description} for b in self.breakdowns],
			"vehicle_name": self.vehicle_name,
			"rarities": [
				{**asdict(r), "description": r.description, "tier_name": r.tier_name} for r in rarities
			],
			"rarest": rarities[0].tier if rarities else None,
		}


# Per-code pages (card 330): a page for each exterior paint, interior and (per model code) option code, with its
# production stats from the factory records.
CODE_KINDS = ("paint", "interior", "option")
# What CAPS writes instead of a code when it holds none for a car; never a code page of its own.
PLACEHOLDER_CODES = {"paint": "EXT", "interior": "INT", "option": "EQU"}
CODE_PATTERN = re.compile(r"^[A-Z0-9]{2,4}$")
MODEL_CODE_PATTERN = re.compile(r"^[A-Z][0-9]{2}[A-Z]$")  # Z11A, Z15A, Z16A
UNKNOWN_MODEL = "Other"  # a Model key with no Model name (none on the live record since 2026-10-27)


class InvalidCode(ValueError):
	"""Not a code page: an unknown kind, or a code or model code that cannot be one."""


def normalize_code(kind: str, raw: str | None) -> str:
	"""A paint / interior / option code in canonical form (upper case, no whitespace), or InvalidCode."""
	code = "".join((raw or "").split()).upper()
	if kind not in CODE_KINDS or not CODE_PATTERN.match(code) or code == PLACEHOLDER_CODES[kind]:
		raise InvalidCode(code)
	return code


def normalize_model_code(raw: str | None) -> str:
	"""A chassis model code (an option code's scope) in canonical form, or InvalidCode."""
	code = "".join((raw or "").split()).upper()
	if not MODEL_CODE_PATTERN.match(code):
		raise InvalidCode(code)
	return code


def build_order(built: str) -> str:
	"""A 'YYMMP' date as a sortable 'YYYYMMP' (2000's GTOs, built '00', sort after 1999)."""
	return full_year(built[0:2]) + built[2:]


BUILT_PATTERN = re.compile(r"^[0-9]{4}[1-3]$")


def build_span(dates: Iterable[str | None]) -> tuple[str, str] | None:
	"""The first and last of some 'YYMMP' build dates, in calendar order; None when none is a date."""
	valid = sorted((d for d in dates if d and BUILT_PATTERN.match(d)), key=build_order)
	return (valid[0], valid[-1]) if valid else None


def model_name(model: str | None) -> str:
	"""Model.Model as a breakdown name (3000GT, Stealth, GTO)."""
	return model if model and model != MISSING else UNKNOWN_MODEL


@dataclass(frozen=True)
class YearCount:
	model_year: str  # '1992'
	count: int


@dataclass(frozen=True)
class LineCount:
	"""A model line (Model key and chassis model code) and its cars."""

	manufacturer: str
	model: str
	trim: str
	model_code: str
	count: int
	source: str = ""  # where the maker, model and trim names come from

	@property
	def name(self) -> str:
		return (
			" ".join(p for p in (self.manufacturer, self.model, self.trim) if p and p != MISSING)
			or UNKNOWN_MODEL
		)


@dataclass(frozen=True)
class LineRow:
	"""One row of a code's production: cars of one model line built for one model year."""

	model_year: str  # 'YY'
	manufacturer: str | None
	model: str | None
	trim: str | None
	model_code: str
	count: int
	source: str | None = None  # of its names


@dataclass(frozen=True)
class Tally:
	total: int
	by_model: tuple[ModelCount, ...]  # largest first
	by_year: tuple[YearCount, ...]  # in model-year order
	by_line: tuple[LineCount, ...]  # largest first


def tally(rows: Iterable[LineRow]) -> Tally:
	"""A code's production by model, by model year and by model line, from its LineRows."""
	models: dict[str, int] = {}
	years: dict[str, int] = {}
	lines: dict[tuple[str, str, str, str], int] = {}
	sources: dict[tuple[str, str, str, str], str] = {}
	for row in rows:
		models[model_name(row.model)] = models.get(model_name(row.model), 0) + row.count
		year = full_year(row.model_year) if row.model_year else ""
		years[year] = years.get(year, 0) + row.count
		line = (row.manufacturer or "", row.model or "", row.trim or "", row.model_code)
		lines[line] = lines.get(line, 0) + row.count
		sources.setdefault(line, row.source or "")
	return Tally(
		total=sum(models.values()),
		by_model=tuple(
			sorted((ModelCount(m, n) for m, n in models.items()), key=lambda c: (-c.count, c.model))
		),
		by_year=tuple(YearCount(y, n) for y, n in sorted(years.items())),
		by_line=tuple(
			sorted(
				(LineCount(*line, n, sources[line]) for line, n in lines.items()),
				key=lambda c: (-c.count, c.name, c.model_code),
			)
		),
	)


@dataclass(frozen=True)
class Pairing:
	"""The other colour code a paint or interior was built with, and how many cars."""

	code: str  # "" when the record holds none (EXT / INT)
	description: str
	count: int


@dataclass(frozen=True)
class OptionFit:
	"""What an option code fits for one grade and model year, per Mitsubishi's catalogue (ASA: GTOs only)."""

	classification: Coded
	model_year: str  # '1992'
	items: tuple[Coded, ...]
	cars: int  # factory-record cars of this grade and model year with the code
	source: str


# An item decodes an option code from the cars' own catalogue lists only when at least this many cars with the code
# list it (operator 2026-12-07, card 388: "the 3-cars-per-code rule"), and it is part of the code's contents only when
# at least half of them do; fewer cars than this decode nothing.
CATALOGUE_MIN_CARS = 3
MONTH_PATTERN = re.compile(r"^[0-9]{4}$")


@dataclass(frozen=True)
class CatalogueItem:
	"""An item the cars' own catalogue lists give an option code, with how many of them list it."""

	description: str
	cars: int
	decoded: bool  # listed by at least half the cars with a list: part of the code's contents


@dataclass(frozen=True)
class CatalogueOption:
	"""An option code as an online parts catalogue's vehicle pages give it (card 388): cars on record from the
	catalogue, never the factory records, so none of them counts in a code page's production totals."""

	source: str  # the lists' source, e.g. 'PartsSouq 2026-11'
	cars: int  # catalogue-record cars with the code
	listed: int  # of them, cars whose own option list is for this code
	by_year: tuple[YearCount, ...]
	by_line: tuple[LineCount, ...]
	first_built: str  # 'June 1992'; '' when no page gave a month
	last_built: str
	items: tuple[CatalogueItem, ...]  # listed by at least CATALOGUE_MIN_CARS cars, most-listed first


def catalogue_items(lists: Iterable[Iterable[str]]) -> tuple[CatalogueItem, ...]:
	"""An option code's items from its cars' own lists (each an iterable of item texts), by the 3-cars rule. Group
	markers ("KXX + QXX") stand for items, not items themselves, so they never count."""
	lists = [{item for item in found if item and not GROUP_MARKER.match(item)} for found in lists]
	counts: dict[str, int] = {}
	for found in lists:
		for item in found:
			counts[item] = counts.get(item, 0) + 1
	return tuple(
		CatalogueItem(item, n, 2 * n >= len(lists))
		for item, n in sorted(counts.items(), key=lambda c: (-c[1], c[0]))
		if n >= CATALOGUE_MIN_CARS
	)


def month_span(dates: Iterable[str | None]) -> tuple[str, str] | None:
	"""The first and last of some 'YYMM' build months, in calendar order; None when none is a month."""
	valid = sorted({d.strip() for d in dates if d and MONTH_PATTERN.match(d.strip())}, key=build_order)
	return (valid[0], valid[-1]) if valid else None


@dataclass(frozen=True)
class MakerName:
	manufacturer: str
	name: str
	source: str = ""  # where the name comes from (migration 0015)


def paint_names(rows: Iterable[tuple[str, str, str]], makers: tuple[str, ...]) -> tuple[MakerName, ...]:
	"""A paint's names, from (maker, name, source) rows, in the platform's order of makers."""
	named = [MakerName(*row) for row in rows if row[1] and row[1] != MISSING]
	order = {maker: place for place, maker in enumerate(makers)}
	return tuple(sorted(named, key=lambda name: order.get(name.manufacturer, len(makers))))


def name_by(names: Iterable[MakerName], manufacturer: str) -> MakerName | None:
	"""The name a car's own maker gave its paint, or None: another maker's name for it is never borrowed."""
	return next((name for name in names if name.manufacturer == manufacturer), None)


@dataclass(frozen=True)
class CodePage:
	"""A paint, interior or option code and its production in the factory records."""

	kind: str  # a CODE_KINDS value
	code: str
	model_code: str  # an option code's chassis model code; "" for paint and interior
	description: str  # MISSING while undeciphered
	names: tuple[MakerName, ...]  # a paint's name per manufacturer, where known
	total: int
	by_model: tuple[ModelCount, ...]
	by_year: tuple[YearCount, ...]
	by_line: tuple[LineCount, ...]
	first_built: str  # 'the 1st production period of ...'
	last_built: str
	pairings: tuple[Pairing, ...] = ()  # paint: its interiors; interior: its paints
	fits: tuple[OptionFit, ...] = ()  # option: what it fits, per grade and model year
	same_paint: tuple[str, ...] = ()  # paint: its other codes (an "A" form like TA7 for T87), counted with it
	# option: its cars on record from a parts catalogue, counted apart from the factory total (card 388)
	catalogue: CatalogueOption | None = None
	source: str = ""  # interior, option: the description's source (a paint's names carry theirs)
	basis: str = ""  # the evidence for it, in words

	def as_dict(self) -> dict[str, object]:
		data: dict[str, object] = {
			**asdict(self),
			"by_line": [{**asdict(line), "name": line.name} for line in self.by_line],
		}
		if self.catalogue:
			catalogue = cast("dict[str, object]", data["catalogue"])
			catalogue["by_line"] = [{**asdict(line), "name": line.name} for line in self.catalogue.by_line]
		return data


@dataclass(frozen=True)
class CodeIndexEntry:
	"""A code on a kind's index page: its total and models."""

	code: str
	model_code: str
	description: str
	total: int
	by_model: tuple[ModelCount, ...]
	catalogue_cars: int = 0  # option: its cars on record from a parts catalogue, never in total (card 388)


# Where the storyteller's pages are on a website, unless its platform says otherwise.
PAGES = "/storyteller"


def code_page_endpoint(prefix: str, kind: str, code: str, model_code: str = "", pages: str = PAGES) -> str:
	"""A code page's endpoint under the site prefix: ``3shub-ca/storyteller/option/Z16A/302``. With "<code>" for the code
	(and "<model>" for the model code) it is the route of the dynamic Web Page behind them (card 330)."""
	tail = f"{model_code}/{code}" if kind == "option" else code
	return f"{prefix}{pages}/{kind}/{tail}"


def code_page_endpoints(
	prefix: str, index: Mapping[str, tuple[CodeIndexEntry, ...]], pages: str = PAGES
) -> list[str]:
	"""Every code page under ``prefix`` for the sitemap, from each kind's code index entries."""
	return [
		code_page_endpoint(prefix, kind, entry.code, entry.model_code, pages)
		for kind in CODE_KINDS
		for entry in index.get(kind, ())
		if kind != "option" or entry.model_code
	]
