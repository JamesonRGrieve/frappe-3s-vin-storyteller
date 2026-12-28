# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the storyteller answers for a VIN, independent of Frappe so it can be tested on any database.

`answer` takes a factory that opens a ProductionRecords session (as a context manager) and the exception
types that mean the database could not be read; the Frappe endpoint in api.py supplies PyMySQL for both.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager
from dataclasses import asdict

from vin_storyteller.explain import explanation, meanings
from vin_storyteller.messages import _, _lt
from vin_storyteller.platform import Platform
from vin_storyteller.repository import ProductionRecords
from vin_storyteller.search import PAGE_SIZE, InvalidSearch, breakdown, csv_text, only_maker, parse_query
from vin_storyteller.stats import build_stats
from vin_storyteller.story import (
	CODE_KINDS,
	InvalidCode,
	Story,
	normalize_code,
	normalize_model_code,
)

# Messages are marked with _lt and translated with _ where an answer uses them (messages.py).
# One literal each: Frappe's extractor reads no concatenation.
UNAVAILABLE = _lt("The storyteller is unavailable right now. Please try again later.")
# The code, stats and search pages' answer: they aren't the storyteller, and naming it confused visitors there.
RECORD_UNAVAILABLE = _lt("The production record is unavailable right now. Please try again later.")


class RecordsUnavailable(Exception):
	"""The production record could not be read; the caller logs the cause."""


def share_story(
	raw_vin: str | None,
	platform: Platform,
	open_records: Callable[[], AbstractContextManager[ProductionRecords]],
	database_errors: tuple[type[BaseException], ...],
) -> Story | None:
	"""The story a share card shows (card 391): any key the storyteller takes, or None when it isn't one or isn't on
	record. Never logged and never counted as a lookup: the card shows only what the story's headline does."""
	read = platform.read_number(raw_vin)
	if read is None:
		return None
	_kind, key = read
	try:
		with open_records() as records:
			return records.story(key)
	except database_errors as error:
		raise RecordsUnavailable from error


def answer(
	raw_vin: str | None,
	platform: Platform,
	open_records: Callable[[], AbstractContextManager[ProductionRecords]],
	database_errors: tuple[type[BaseException], ...],
) -> dict[str, object]:
	"""The API response body for `raw_vin`: status invalid | not_found | not_a_car | found (with the story) | explained
	(with what the number says, where the record doesn't list the car)."""
	read = platform.read_number(raw_vin)
	if read is None:
		return {"status": "invalid", "message": _(platform.invalid_number)}
	kind, key = read
	explains = platform.explains
	said = explains.read(key) if explains else None
	if said and said.not_a_car:
		return {"status": "not_a_car", "message": said.not_a_car}
	try:
		with open_records() as records:
			story = records.story(key)
			if story is None and explains and said:
				ranges = () if said.serial is None else records.number_ranges(said.prefix, said.serial)
				return {"status": "explained", "explanation": explanation(said, ranges, explains)}
			gap = records.gap(key) if story is None and kind.neighbours else None
	except database_errors as error:
		raise RecordsUnavailable from error
	if story is None:
		return {"status": "not_found", "message": kind.not_on_record(key, gap)}
	return {"status": "found", "story": story.as_dict()}


# A code that the owner reads off the car's own label.
CODE_NOT_TYPED = _lt("Type the code as the label shows it.")
CODE_NOT_IN_SOURCES = _lt("That code isn't in our sources.")
CODE_MAX = 24  # CodeMeaning.Code


def meaning_answer(
	raw_vin: str | None,
	field: str,
	raw_code: str,
	platform: Platform,
	open_records: Callable[[], AbstractContextManager[ProductionRecords]],
	database_errors: tuple[type[BaseException], ...],
) -> dict[str, object]:
	"""The API response body for a label's code: status invalid | not_found | found (with each source's meaning)."""
	read = platform.read_number(raw_vin)
	if read is None:
		return {"status": "invalid", "message": _(platform.invalid_number)}
	explains = platform.explains
	code = " ".join(raw_code.upper().split())
	if not explains or not 0 < len(code) <= CODE_MAX or field not in {f.key for f in explains.fields}:
		return {"status": "invalid", "message": _(CODE_NOT_TYPED)}
	said = explains.read(read[1])
	try:
		with open_records() as records:
			rows = records.code_meanings(field, code, said.applies_to)
	except database_errors as error:
		raise RecordsUnavailable from error
	found = meanings(rows, said.model_year, explains)
	if not found:
		return {"status": "not_found", "message": _(CODE_NOT_IN_SOURCES)}
	return {"status": "found", "code": code, "meanings": [asdict(entry) for entry in found]}


# Per-code pages (card 330).
KINDS_INVALID = _lt("There are code pages for paint, interior and option codes only.")


def code_request(
	kind: str | None, raw_code: str | None, raw_model: str | None, platform: Platform
) -> tuple[str, str, str]:
	"""(kind, code, model code) in canonical form, or InvalidCode. Only an option code takes a model code."""
	if kind not in CODE_KINDS:
		raise InvalidCode(kind)
	code = normalize_code(kind, raw_code, platform.placeholders)
	return kind, code, normalize_model_code(raw_model, platform.model_code) if kind == "option" else ""


def page_key(kind: str | None, raw_code: str | None, raw_model: str | None, platform: Platform) -> str | None:
	"""The cache key of a code page's answer, or None for a request that is no code page."""
	try:
		return ":".join(code_request(kind, raw_code, raw_model, platform))
	except InvalidCode:
		return None


def code_answer(
	kind: str | None,
	raw_code: str | None,
	raw_model: str | None,
	platform: Platform,
	open_records: Callable[[], AbstractContextManager[ProductionRecords]],
	database_errors: tuple[type[BaseException], ...],
) -> dict[str, object]:
	"""The API response body for a code page: status invalid | not_found | found (with the page)."""
	try:
		kind, code, model_code = code_request(kind, raw_code, raw_model, platform)
	except InvalidCode:
		return {"status": "invalid", "message": _(platform.invalid_code)}
	try:
		with open_records() as records:
			page = records.code_page(kind, code, model_code)
	except database_errors as error:
		raise RecordsUnavailable from error
	if page is None:
		return {"status": "not_found", "message": _(platform.code_not_found)}
	return {"status": "found", "page": page.as_dict()}


def index_answer(
	kind: str | None,
	open_records: Callable[[], AbstractContextManager[ProductionRecords]],
	database_errors: tuple[type[BaseException], ...],
) -> dict[str, object]:
	"""The API response body for a kind's index: every code with its total and models."""
	if kind not in CODE_KINDS:
		return {"status": "invalid", "message": _(KINDS_INVALID)}
	try:
		with open_records() as records:
			entries = records.code_index(kind)
	except database_errors as error:
		raise RecordsUnavailable from error
	return {"status": "found", "kind": kind, "codes": [asdict(e) for e in entries]}


# The production statistics page.
STATS_EMPTY = _lt("There are no factory records to count yet.")


def stats_answer(
	platform: Platform,
	open_records: Callable[[], AbstractContextManager[ProductionRecords]],
	database_errors: tuple[type[BaseException], ...],
) -> dict[str, object]:
	"""The API response body for the stats page: status found (with the stats) | not_found."""
	try:
		with open_records() as records:
			rows = records.stats_rows()
			catalogue = records.stats_catalogue()
	except database_errors as error:
		raise RecordsUnavailable from error
	if not rows:
		return {"status": "not_found", "message": _(STATS_EMPTY)}
	return {"status": "found", "stats": build_stats(rows, catalogue, platform)}


# Car search on the stats page.
SEARCH_TOO_BROAD = _lt("Narrow the search: give part of a VIN, a code, a model, a year or a region.")


def search_answer(
	params: Mapping[str, object],
	platform: Platform,
	open_records: Callable[[], AbstractContextManager[ProductionRecords]],
	database_errors: tuple[type[BaseException], ...],
) -> dict[str, object]:
	"""The API response body for a car search: status found (cars, total, page, pages, truncated; missing ranges,
	and for "missing only" their sums by market and model year) | invalid."""
	try:
		query = parse_query(params, platform)
	except InvalidSearch as error:
		return {"status": "invalid", "message": str(error)}
	if not query.narrowed:
		return {"status": "invalid", "message": _(SEARCH_TOO_BROAD)}
	try:
		with open_records() as records:
			if query.missing_only:
				matching, truncated, names = [], False, {}
				groups = records.missing_summary(query)
			else:
				matching, truncated = records.matching_cars(query)
				names = records.breakdown_names(only_maker(matching, platform.makers)) if matching else {}
				groups = ()
			missing, missing_total = records.missing_ranges(query)
	except database_errors as error:
		raise RecordsUnavailable from error
	total = len(matching)
	start = (query.page - 1) * PAGE_SIZE
	return {
		"status": "found",
		"total": total,
		"page": query.page,
		"pages": max(1, -(-total // PAGE_SIZE)),
		"truncated": truncated,
		"cars": [asdict(car) for car in matching[start : start + PAGE_SIZE]],
		"breakdown": breakdown(matching, names) if matching else {},
		"missing": [asdict(entry) for entry in missing],
		"missing_total": missing_total,
		# "Missing only": every range summed by market and model year, not only the listed ones.
		"missing_groups": [asdict(group) for group in groups],
		"missing_serials": sum(group.serials for group in groups),
	}


def search_csv(
	params: Mapping[str, object],
	platform: Platform,
	open_records: Callable[[], AbstractContextManager[ProductionRecords]],
	database_errors: tuple[type[BaseException], ...],
) -> tuple[str, str] | dict[str, object]:
	"""Every car a search matches as CSV: (filename, text), or an invalid answer body."""
	try:
		query = parse_query(params, platform)
	except InvalidSearch as error:
		return {"status": "invalid", "message": str(error)}
	if not query.narrowed or query.missing_only:
		return {"status": "invalid", "message": _(SEARCH_TOO_BROAD)}
	try:
		with open_records() as records:
			matching, _truncated = records.matching_cars(query)
	except database_errors as error:
		raise RecordsUnavailable from error
	return platform.search_file, csv_text(matching)
