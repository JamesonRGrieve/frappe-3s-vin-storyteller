# SPDX-License-Identifier: AGPL-3.0-or-later
"""Export-market 3000GTs from ASA General (card 331): 17-character JMA/JMY VINs and 14-character frame numbers, told
as full stories and counted within their own market."""

import sqlite3
from collections.abc import Callable, Generator
from contextlib import AbstractContextManager
from typing import cast

import pytest

from vin_storyteller.answer import answer
from vin_storyteller.repository import ProductionRecords
from vin_storyteller.story import Story
from vin_storyteller.tests.cars_3s.numbers import (
	ASA_GENERAL,
	is_frame_number,
	market_of,
	normalize_frame,
	not_found_message,
)
from vin_storyteller.tests.cars_3s.platform import THREE_S
from vin_storyteller.tests.shapes import story_of, text_of

EXPORT_VIN = "JMAMJZ16AVY000101"
FRAME = "DMNZ16APY00001"


def add_export(
	connection: sqlite3.Connection,
	key: str,
	serial: str,
	model: str = "ER",
	built: str = "96123",
	year: str = "97",
	interior: str = "51H",
) -> None:
	connection.execute(
		"INSERT INTO Production (SerialNumber, VIN, Model, ModelCode, Classification, Equipment, Exterior, Interior, "
		"DateOfManufacture, ModelYear, Provenance) VALUES (?, ?, ?, 'Z16A', 'MJGFR6', 'T01', 'T87', ?, ?, ?, ?)",
		(serial, key, model, interior, built, year, ASA_GENERAL),
	)


@pytest.fixture
def records(connection: sqlite3.Connection) -> ProductionRecords:
	return ProductionRecords(connection, THREE_S, "qmark")


def test_an_export_car_tells_a_full_story(connection: sqlite3.Connection, records: ProductionRecords) -> None:
	add_export(connection, EXPORT_VIN, "VY000101")
	story = cast(Story, records.story(EXPORT_VIN))
	assert not story.partial and story.provenance == ASA_GENERAL
	assert story.vehicle_name == "1997 Mitsubishi 3000GT Twin Turbo (RHD)"


def test_export_cars_count_within_their_own_market(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	before = cast(Story, records.story("JA3AM84J3NY000004"))
	add_export(connection, EXPORT_VIN, "VY000101", built="92032", year="92")
	add_export(connection, FRAME, "PY00001", model="EL", built="92032", year="92")
	after = cast(Story, records.story("JA3AM84J3NY000004"))
	assert after.in_year.total == before.in_year.total + 2  # the plant's year counts export cars too
	assert after.built_in_period == before.built_in_period  # a period stays within the market
	export = cast(Story, records.story(FRAME))
	assert (export.in_year.total, export.built_in_period) == (after.in_year.total, 2)
	period = {b.scope: b for b in after.breakdowns}["period"]
	assert period.total == before.built_in_period + 2  # the cross-model breakdown spans every market


def test_a_car_with_no_interior_on_record_has_no_interior_breakdowns(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	add_export(connection, FRAME, "PY00001", model="EL", interior="")
	story = cast(Story, records.story(FRAME))
	assert story.interior.code == ""
	assert {b.scope for b in story.breakdowns}.isdisjoint({"interior", "colours"})


@pytest.mark.parametrize("raw", ["DMNZ16APY00001", "dmnz16a-py00001", "MNZ16AVY000101", " CMNZ16A PY00101 "])
def test_frame_numbers_are_recognised(raw: str) -> None:
	assert is_frame_number(raw)


@pytest.mark.parametrize("raw", ["DMNZ16APY0000", "Z16A-0011452", "JA3AM84J3NY000004", ""])
def test_other_keys_are_not_frame_numbers(raw: str) -> None:
	assert not is_frame_number(raw)


def test_markets() -> None:
	assert (market_of("ER"), market_of("EL"), market_of("G6"), market_of("VR")) == (
		"export",
		"export",
		"jdm",
		"us",
	)


def opener(
	connection: sqlite3.Connection,
) -> Callable[[], AbstractContextManager[ProductionRecords]]:
	from contextlib import contextmanager

	@contextmanager
	def open_records() -> Generator[ProductionRecords]:
		yield ProductionRecords(connection, THREE_S, "qmark")

	return open_records


def test_answer_finds_a_frame_number(connection: sqlite3.Connection) -> None:
	add_export(connection, FRAME, "PY00001", model="EL")
	body = answer(" dmnz16a-py00001 ", THREE_S, opener(connection), (sqlite3.Error,))
	assert body["status"] == "found" and story_of(body)["vin"] == normalize_frame(FRAME)


def test_answer_explains_an_export_key_not_on_record(connection: sqlite3.Connection) -> None:
	body = answer("DMNZ16APY09999", THREE_S, opener(connection), (sqlite3.Error,))
	assert (
		body["status"] == "not_found" and "export-market" in text_of(body) and "frame number" in text_of(body)
	)
	assert "export-market" in cast("str", not_found_message("JMAMJZ16AVY009999", None))


def feature(
	connection: sqlite3.Connection,
	start: str = "1996061",
	end: str = "1997053",
	item: str = "",
	name: str = "Headlamp washers",
	classification: str = "MJGFR6",
) -> None:
	connection.execute(
		"INSERT INTO FactoryFeature (Source, ModelCode, Classification, StartDate, EndDate, OptionItem, Feature) "
		"VALUES ('ASA General 2008', 'Z16A', ?, ?, ?, ?, ?)",
		(classification, start, end, item, name),
	)


def test_a_factory_feature_applies_by_grade_and_build_date(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	feature(connection)
	add_export(connection, EXPORT_VIN, "VY000101", built="96123")  # inside the window
	add_export(connection, "JMAMJZ16AWY000101", "WY000101", built="97061", year="98")  # after it
	assert cast(Story, records.story(EXPORT_VIN)).features == ("Headlamp washers",)
	assert cast(Story, records.story("JMAMJZ16AWY000101")).features == ()


def test_a_feature_tied_to_an_option_item_needs_that_item(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	feature(connection, item="K03", name="Leather trim")
	connection.execute(
		"INSERT INTO OptionContent (Source, ModelCode, OptionCode, Classification, ModelYear, StartDate, EndDate, Items) "
		"VALUES ('ASA General 2008', 'Z16A', 'T01', 'MJGFR6', '97', '1996061', '1997053', 'K03,XA3')"
	)
	add_export(connection, EXPORT_VIN, "VY000101")
	assert cast(Story, records.story(EXPORT_VIN)).features == ("Leather trim",)
	connection.execute("UPDATE OptionContent SET Items = 'XA3'")
	assert cast(Story, records.story(EXPORT_VIN)).features == ()
