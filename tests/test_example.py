# SPDX-License-Identifier: AGPL-3.0-or-later
"""The made-up cars as a platform: their record is the same every time, and every page's answer comes out of it."""

import json
import sqlite3
from collections.abc import Generator
from contextlib import AbstractContextManager, contextmanager

import pytest

from vin_storyteller.answer import answer, code_answer, index_answer, stats_answer
from vin_storyteller.example import record
from vin_storyteller.example.platform import (
	EXAMPLE,
	EXPORT_MODEL,
	FACTORY,
	PREFIXES,
	generation,
	missing_markets,
	names_a_market,
	not_on_record,
	region_note,
	region_of,
	searched_number,
	transmission,
)
from vin_storyteller.migrations import migrate_platform
from vin_storyteller.repository import ProductionRecords
from vin_storyteller.search import parse_query
from vin_storyteller.stats import NOT_RECORDED, Region
from vin_storyteller.story import MISSING, Gap, Neighbour, check_digit, has_valid_check_digit
from vin_storyteller.tests.shapes import codes_of, dimension_of, page_of, stats_of, story_of

DB_ERRORS = (sqlite3.Error,)
FIRST = "0NVN2TA141Z000001"  # the number the example's pages tell a visitor to try


@pytest.fixture(scope="module")
def connection() -> Generator[sqlite3.Connection]:
	made = sqlite3.connect(":memory:")
	migrate_platform(made, "sqlite", EXAMPLE)
	record.load(made, "sqlite")
	yield made
	made.close()


@pytest.fixture
def records(connection: sqlite3.Connection) -> ProductionRecords:
	return ProductionRecords(connection, EXAMPLE, "qmark")


def opening(records: ProductionRecords):
	@contextmanager
	def opened() -> Generator[ProductionRecords]:
		yield records

	def open_records() -> AbstractContextManager[ProductionRecords]:
		return opened()

	return open_records


def test_the_same_cars_come_out_every_time() -> None:
	made = list(record.cars())
	assert made == list(record.cars())
	assert len(made) == record.CARS - len(record.SKIPPED)
	numbers = [str(car[1]) for car in made]
	assert numbers[0] == FIRST
	assert len(set(numbers)) == len(numbers)
	# A first character of 0 belongs to no region of the world, so no number here can be a real car's.
	assert all(number[:3] in PREFIXES and number.startswith("0") for number in numbers)
	assert all(len(number) == 17 and has_valid_check_digit(number) for number in numbers)
	assert {car[2] for car in made} == set(record.MODELS)
	assert all(car[-1] == FACTORY for car in made)


def test_built_dates_run_from_august_to_july() -> None:
	built = [str(car[8]) for car in record.cars() if car[9] == "02"]
	assert (built[0], built[-1]) == ("01081", "02073")
	assert built == sorted(built)
	assert [str(car[8]) for car in record.cars(4)] == ["00081", "01081", "02081", "03081"]


def test_a_made_up_car_has_a_story(records: ProductionRecords) -> None:
	story = story_of(answer(FIRST, EXAMPLE, opening(records), DB_ERRORS))
	assert story["vin"] == FIRST
	missing = answer(record.vin_of("N1", "02", "000205"), EXAMPLE, opening(records), DB_ERRORS)
	assert missing["status"] == "not_found"
	assert "either side" in str(missing["message"])


def test_the_pages_have_something_to_show(records: ProductionRecords) -> None:
	stats = stats_of(stats_answer(EXAMPLE, opening(records), DB_ERRORS))
	regions = {region["name"] for region in dimension_of(stats, "regions") if isinstance(region, dict)}
	assert regions == {"Canada", "United States of America", "Norway", "Japan"}
	for kind in ("paint", "interior", "option"):
		codes = codes_of(index_answer(kind, opening(records), DB_ERRORS))
		assert len(codes) >= 5, kind
		assert "UNK" not in {code["code"] for code in codes}
	assert page_of(code_answer("option", "A30", "NT20", EXAMPLE, opening(records), DB_ERRORS))
	entries, count = records.missing_ranges(parse_query({"missing": "1"}, EXAMPLE))
	assert (count, entries[0].count) == (1, len(record.SKIPPED))


def test_the_colour_chart_knows_every_paint_and_interior() -> None:
	chart = json.loads(EXAMPLE.swatches.read_text())
	assert set(chart["paint"]) == set(record.PAINTS)
	assert set(chart["interior"]) == {
		code for code, (name, _share) in record.INTERIORS.items() if name != MISSING
	}
	assert chart["makers"] == {"Norvane": ["Tarn"], "Castrelle": ["Quill"]}
	for code, (norvane, castrelle, _share) in record.PAINTS.items():
		entry = chart["paint"][code]
		assert entry["norvane_name"] == ("" if norvane == MISSING else norvane)
		assert entry["castrelle_name"] == castrelle


def test_a_number_without_a_car_says_why() -> None:
	assert "start with 0NV or 0CA" in not_on_record("1M8GDM9AXKP042788", None)
	assert "doesn't add up" in not_on_record("0NVN2TA151Z000001", None)
	assert "No made-up car" in not_on_record(FIRST, None)
	assert "No made-up car" in not_on_record(FIRST, Gap(Neighbour("000001", "00081"), None))
	assert EXAMPLE.read_number("not a number") is None
	assert check_digit(FIRST) == "4"


def test_regions_markets_and_grades() -> None:
	assert region_of("N1", "0", "CAN") == Region("Canada", "North America", "Canada")
	assert region_of("N1", "0", "").name == "North America, country not recorded"
	assert region_of(EXPORT_MODEL, "0", "", ["SUNROOF", "NORWAY SPEC"]) == Region(
		"Norway", "Export", "Norway"
	)
	assert region_of(EXPORT_MODEL, "0", "", ["SUNROOF"]) == Region("Export, market not recorded", "Export")
	assert "option code" in region_note(region_of(EXPORT_MODEL, "0", ""))
	assert "grade code" in region_note(region_of("N1", "0", "CAN"))
	assert (names_a_market("JAPAN SPEC"), names_a_market("SUNROOF")) == (True, False)
	assert (transmission("2.0, 5-SPEED MANUAL"), transmission("2.0")) == ("5-speed manual", "")
	assert [generation(year)[:3] for year in ("2002", "2003")] == ["1st", "2nd"]
	assert generation("") == NOT_RECORDED


def test_which_missing_numbers_a_search_covers() -> None:
	for asked, markets in (
		({}, ("home",)),
		({"model": "Tarn"}, ("home",)),
		({"model": "Quill"}, ()),
		({"market": "Export"}, ()),
		({"market": "North America"}, ("home",)),
	):
		assert missing_markets(parse_query(asked, EXAMPLE)) == markets, asked
	number = searched_number(FIRST)
	assert number and (number.market, number.serial, number.model_year) == ("home", "000001", "01")
	odd = searched_number("0NVN2TA14ZZ000001")
	assert odd and odd.model_year == ""
	serial = searched_number("000205")
	assert serial and (serial.market, serial.serial) == ("", "000205")
	assert searched_number("0CAC1TA171Z000001") is None
	assert searched_number("B12") is None
