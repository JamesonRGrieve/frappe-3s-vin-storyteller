# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a platform says about its cars, so the storyteller itself knows no make or model.

A platform's profile is plain data and functions, with no Frappe in it. It names the identifying numbers its cars
carry: how to read each one, and what to say when the record has no such car. The storyteller assumes nothing about
a number's length, letters or meaning.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
	from vin_storyteller.story import Gap


@dataclass(frozen=True)
class NumberKind:
	"""One kind of identifying number: a VIN, a chassis number, a commission number."""

	parse: Callable[[str | None], str | None]  # the number as the record stores it, or None when it isn't this kind
	not_on_record: Callable[[str, Gap | None], str]  # what to say when the record has no such car
	neighbours: bool = False  # whether the cars either side of a missing number help to explain it


@dataclass(frozen=True)
class Platform:
	numbers: tuple[NumberKind, ...]  # tried in order
	invalid_number: str  # marked with _lt: what to say to text that is none of them
	models: tuple[str, ...]  # the model names a search can ask for, as the Model table writes them
	unknown_model: str  # marked with _lt: what to say to any other
	search_file: str  # the file name of a search's CSV

	def read_number(self, raw: str | None) -> tuple[NumberKind, str] | None:
		"""Which kind of number the visitor typed, and the number as the record stores it; None for neither."""
		for kind in self.numbers:
			if key := kind.parse(raw):
				return kind, key
		return None
