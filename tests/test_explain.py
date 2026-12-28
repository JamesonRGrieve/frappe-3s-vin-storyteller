# SPDX-License-Identifier: AGPL-3.0-or-later
"""A platform whose cars nobody listed: its numbers are explained, never counted."""

import sqlite3
from collections.abc import Callable, Generator
from contextlib import AbstractContextManager, nullcontext
from dataclasses import replace
from typing import cast

import pytest

from vin_storyteller.answer import RecordsUnavailable, answer, meaning_answer
from vin_storyteller.explain import ReadNumber
from vin_storyteller.migrations import SCHEMA_DIR, migrate
from vin_storyteller.repository import ProductionRecords
from vin_storyteller.tests.explained_cars import FILL, LOOP, read

DB_ERRORS = (sqlite3.Error,)
Opened = Callable[[], AbstractContextManager[ProductionRecords]]


@pytest.fixture
def open_records() -> Generator[Opened]:
	connection = sqlite3.connect(":memory:")
	migrate(connection, "sqlite", SCHEMA_DIR)
	for into, rows in FILL:
		marks = ", ".join("?" * len(rows[0]))
		connection.executemany(f"INSERT INTO {into} VALUES ({marks})", rows)
	yield lambda: nullcontext(ProductionRecords(connection, LOOP, "qmark"))
	connection.close()


def told(number: str, open_records: Opened) -> dict[str, object]:
	reply = answer(number, LOOP, open_records, DB_ERRORS)
	assert reply["status"] == "explained"
	return cast("dict[str, object]", reply["explanation"])


def meant(
	code: str, open_records: Opened, number: str = "FL 1234", field: str = "paint"
) -> dict[str, object]:
	return meaning_answer(number, field, code, LOOP, open_records, DB_ERRORS)


def test_a_number_is_explained_part_by_part(open_records: Opened) -> None:
	explained = told("fl-1234 ox", open_records)
	assert explained["number"] == "FL 1234 OX"
	assert explained["parts"] == [
		{"label": "Series", "text": "FL", "meaning": "Loop", "source": "Parts book"},
		{"label": "Fitted", "text": "O", "meaning": "Overdrive", "source": ""},
		{"label": "Fitted", "text": "X", "meaning": "", "source": ""},  # nobody knows it, and it is shown
	]
	assert explained["not_said"] == "The number doesn't say the trim: look at the plate."
	assert explained["fields"] == [{"key": "paint", "label": "Paint code"}]


def test_every_source_of_its_range_is_shown_the_narrowest_first(open_records: Opened) -> None:
	ranges = cast("list[dict[str, object]]", told("FL1234", open_records)["ranges"])
	assert [(r["source"], r["status"], r["approximate"]) for r in ranges] == [
		("Club register", "reported", True),
		("Works ledger", "confirmed", False),
	]
	(unused,) = cast("list[dict[str, object]]", told("FL5500", open_records)["ranges"])
	assert (unused["model"], unused["what_changed"]) == ("", "The plant moved")
	assert told("FL9000", open_records)["ranges"] == []


def test_a_number_without_a_serial_has_no_range(open_records: Opened) -> None:
	def unnumbered(number: str) -> ReadNumber:
		return replace(read(number), serial=None)

	assert LOOP.explains
	platform = replace(LOOP, explains=replace(LOOP.explains, read=unnumbered, not_said=""))
	reply = answer("FL1234", platform, open_records, DB_ERRORS)
	explained = cast("dict[str, object]", reply["explanation"])
	assert (explained["ranges"], explained["not_said"]) == ([], "")


def test_an_engines_number_is_said_to_be_one(open_records: Opened) -> None:
	reply = answer("FL1234E", LOOP, open_records, DB_ERRORS)
	assert reply["status"] == "not_a_car"
	assert "engine" in str(reply["message"])


def test_a_code_means_what_its_generations_sources_say(open_records: Opened) -> None:
	reply = meant(" 19 ", open_records)
	assert (reply["status"], reply["code"]) == ("found", "19")
	# The red of the other generation and the row without a year aren't shown; another year's is never confirmed.
	assert reply["meanings"] == [
		{
			"meaning": "Old white",
			"correction": "",
			"source": "Paint card",
			"status": "confirmed",
			"only_years": "",
		},
		{
			"meaning": "Cream",
			"correction": "Old white",
			"source": "Dealer list",
			"status": "reported",
			"only_years": "1962",
		},
	]
	(red,) = cast("list[dict[str, object]]", meant("19", open_records, "FL6000")["meanings"])
	assert (red["meaning"], red["only_years"]) == ("Signal red", "")


def test_years_are_shown_where_the_number_says_none(open_records: Opened) -> None:
	def undated(number: str) -> ReadNumber:
		return replace(read(number), model_year="")

	assert LOOP.explains
	platform = replace(LOOP, explains=replace(LOOP.explains, read=undated))
	reply = meaning_answer("FL1234", "paint", "19", platform, open_records, DB_ERRORS)
	found = cast("list[dict[str, object]]", reply["meanings"])
	assert [m["only_years"] for m in found] == ["1961", "1962", "1964–1965"]
	assert {m["status"] for m in found} == {"reported"}


def test_a_code_nobody_explains_is_not_called_wrong(open_records: Opened) -> None:
	assert meant("20", open_records)["status"] == "not_found"  # the other series' code
	assert meant("20", open_records, "FX1")["status"] == "found"
	assert meant("77", open_records)["message"] == "That code isn't in our sources."


@pytest.mark.parametrize(
	("number", "field", "code"),
	[("nonsense", "paint", "19"), ("FL1", "axle", "19"), ("FL1", "paint", " "), ("FL1", "paint", "1" * 25)],
)
def test_what_is_no_code_is_refused(open_records: Opened, number: str, field: str, code: str) -> None:
	assert meant(code, open_records, number, field)["status"] == "invalid"


def test_a_platform_that_explains_nothing_takes_no_codes(open_records: Opened) -> None:
	reply = meaning_answer("FL1", "paint", "19", replace(LOOP, explains=None), open_records, DB_ERRORS)
	assert reply["status"] == "invalid"


def test_a_record_out_of_reach_is_said() -> None:
	def broken() -> AbstractContextManager[ProductionRecords]:
		raise sqlite3.OperationalError("gone")

	with pytest.raises(RecordsUnavailable):
		meaning_answer("FL1", "paint", "19", LOOP, broken, DB_ERRORS)
