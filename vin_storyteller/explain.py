# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a car's number says where no factory record lists the car: its parts, the run of serials it falls in, and the codes
the owner reads off the car. Nothing here counts cars: how wide a run is says nothing of how many were built."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass

from vin_storyteller.messages import _

CONFIRMED = "confirmed"


@dataclass(frozen=True)
class Part:
	"""A piece of the number and what it means; `meaning` is "" for a piece that nobody can explain, which is still shown."""

	label: str
	text: str
	meaning: str = ""
	source: str = ""


@dataclass(frozen=True)
class ReadNumber:
	"""A number taken apart. `not_a_car` answers a number that is known and isn't a car's, an engine's say."""

	display: str
	parts: tuple[Part, ...] = ()
	prefix: str = ""  # of its run in NumberRange, "" where its serial says nothing
	serial: int | None = None
	model_year: str = ""  # four digits, "" where the number doesn't say
	applies_to: str = ""  # which CodeMeaning rows are this car's, besides those for every car
	not_a_car: str = ""


@dataclass(frozen=True)
class LabelField:
	"""A field of the car's own label or plate, whose code the visitor types."""

	key: str  # CodeMeaning.Field
	label: str  # marked with _lt


@dataclass(frozen=True)
class Explains:
	"""How a platform without a factory record explains a number."""

	read: Callable[[str], ReadNumber]  # from the number as NumberKind.parse gives it
	same_generation: Callable[
		[str, str], bool
	]  # whether a code read in one model year may be shown for the other
	fields: tuple[LabelField, ...] = ()
	not_said: str = ""  # marked with _lt: what the number doesn't say, and where the owner reads it


@dataclass(frozen=True)
class NumberRange:
	model: str  # "" for numbers that no car was given
	model_year: str
	built_from: str  # as exactly as the source has it: a year, a month or a day
	built_to: str
	what_changed: str
	disagreement: str  # where sources differ, and how
	approximate: bool
	source: str
	status: str


@dataclass(frozen=True)
class CodeRow:
	code: str
	meaning: str
	first_year: str
	last_year: str
	correction: str
	source: str
	status: str


@dataclass(frozen=True)
class Meaning:
	"""A code's meaning for this car. `only_years` is set when its source covers other model years than the car's."""

	meaning: str
	correction: str
	source: str
	status: str
	only_years: str


def covers(row: CodeRow, year: str) -> bool:
	return row.first_year <= year <= (row.last_year or row.first_year)


def meanings(rows: Iterable[CodeRow], year: str, explains: Explains) -> tuple[Meaning, ...]:
	"""What a code means for a car of `year`. A row for other years of the same generation is shown with its years and never
	as confirmed; one for another generation, or without years, isn't shown."""
	shown: list[Meaning] = []
	for row in rows:
		if not row.first_year:
			continue
		own = bool(year) and covers(row, year)
		if not own and year and not explains.same_generation(row.first_year, year):
			continue
		last = row.last_year or row.first_year
		years = row.first_year if last == row.first_year else f"{row.first_year}–{last}"
		status = row.status if own or row.status != CONFIRMED else "reported"
		shown.append(Meaning(row.meaning, row.correction, row.source, status, "" if own else years))
	return tuple(shown)


def explanation(read: ReadNumber, ranges: Iterable[NumberRange], explains: Explains) -> dict[str, object]:
	"""What the page shows. Overlapping runs are all shown: they are where sources disagree."""
	return {
		"number": read.display,
		"parts": [asdict(part) for part in read.parts],
		"ranges": [asdict(entry) for entry in ranges],
		"not_said": _(explains.not_said) if explains.not_said else "",
		"fields": [{"key": field.key, "label": _(field.label)} for field in explains.fields],
	}
