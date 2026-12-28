# SPDX-License-Identifier: AGPL-3.0-or-later
"""The production-record queries, run against a real SQLite database with the 3s_production schema
(fixtures in conftest.py)."""

import sqlite3
from typing import cast

import pytest

from vin_storyteller.dbapi import Connection
from vin_storyteller.repository import PARAMSTYLES, Car, ProductionRecords
from vin_storyteller.story import MISSING, Position, Story
from vin_storyteller.tests.cars_3s.platform import THREE_S


def test_existing_records_are_caps(records: ProductionRecords) -> None:
	assert cast(Story, records.story("JA3AM84J3NY000004")).provenance == "CAPS 1999"


def test_car_row(records: ProductionRecords) -> None:
	car = cast(Car, records.car("JA3AM84J3NY000004"))
	assert (
		car.serial,
		car.model,
		car.model_code,
		car.exterior,
		car.built,
		car.model_year,
		car.provenance,
	) == (
		"00004530",
		"M1",
		"Z16A",
		"T87",
		"92032",
		"92",
		"CAPS 1999",
	)
	assert records.car("JA3AM84J3NY999999") is None


def test_history_oldest_first_undated_last_and_unsafe_links_dropped(records: ProductionRecords) -> None:
	history = records.history("JA3AM84J3NY000004")
	assert [h.kind for h in history] == ["sale", "auction", "photo"]
	assert history[0].url is None  # the javascript: link
	assert (history[1].url, history[1].date, history[1].source) == (
		"https://example.com/lot/1",
		"2021-05-01",
		"BaT",
	)
	assert cast(Story, records.story("JA3AM84J3NY000004")).history == history


def test_no_history_is_empty(records: ProductionRecords) -> None:
	assert records.history("JA3AM84J3NY000001") == ()


def test_history_rejects_unknown_record_types(connection: sqlite3.Connection) -> None:
	with pytest.raises(sqlite3.IntegrityError):
		connection.execute(
			"INSERT INTO VehicleHistory (VIN, RecordType, Title, Provenance) VALUES ('X', 'rumour', 't', 'p')"
		)


def test_colour_run_and_rarity(records: ProductionRecords) -> None:
	story = cast(Story, records.story("JA3AM84J3NY000004"))
	# MY92 3000GT VR-4 in Fiji Blue (T87): serials 4500, 4510 before it, 4540 after -> number 3 of 4
	assert (story.in_colour.position, story.in_colour.total) == (3, 4)
	# same tier: fewest first; on a tie the narrower claim (spec) leads
	assert [(r.scope, r.total, r.tier) for r in story.rarities] == [
		("spec", 4, "five"),
		("colour", 4, "five"),
		("model", 5, "five"),
	]


def test_one_of_one_red_car(records: ProductionRecords) -> None:
	story = cast(Story, records.story("JA3AM84J3NY000003"))  # the only MY92 Morocco Red 3000GT VR-4
	assert story.among_identical == story.in_colour
	assert story.as_dict()["rarest"] == "one_of_one"


def test_unknown_vin_has_no_story(records: ProductionRecords) -> None:
	assert records.story("JA3AM84J3NY999999") is None


def test_story_of_a_mitsubishi(records: ProductionRecords) -> None:
	story = cast(Story, records.story("JA3AM84J3NY000004"))
	assert story.vehicle_name == "1992 Mitsubishi 3000GT VR-4"
	assert story.exterior.description == "Fiji Blue"
	assert (story.interior.code, story.interior.description) == ("12A", "Grey")
	assert story.equipment.description == "Leather"
	assert story.built == "the 2nd production period of March, 1992"


def test_counts_for_build_period_and_month(records: ProductionRecords) -> None:
	story = cast(Story, records.story("JA3AM84J3NY000004"))
	assert story.built_in_period == 3  # 92032: cars 4, 5 and the Stealth 7
	assert story.built_in_month == 5  # 9203x: cars 3, 4, 5, 7, 9


def test_production_starts(records: ProductionRecords) -> None:
	story = cast(Story, records.story("JA3AM84J3NY000004"))
	assert story.year_started == "the 2nd production period of September, 1991"  # earliest MY92 build, 91092
	assert story.model_started == "the 2nd production period of September, 1991"  # first MY92 3000GT VR-4


def test_positions(records: ProductionRecords) -> None:
	story = cast(Story, records.story("JA3AM84J3NY000004"))
	# The model year counts the whole plant (every model and market), in build order, then VIN within a period.
	rows = records._rows(
		"SELECT VIN, DateOfManufacture FROM Production WHERE ModelYear = '92' AND Provenance IN ('CAPS 1999', "
		"'CAPS 2004', 'ASA Japan 2008', 'ASA USA 2007', 'ASA General 2008')",
		(),
	)
	order = sorted(rows, key=lambda r: (r[1] < "50", r[1], r[0]))
	assert story.in_year == Position([r[0] for r in order].index("JA3AM84J3NY000004") + 1, len(order))
	assert (story.in_year.position, story.in_year.total) == (6, 8)
	# MY92 3000GT VR-4 (M1/Z16A): 4500, 4510, 4520 before it -> number 4 of 5
	assert (story.in_model.position, story.in_model.total) == (4, 5)
	# identical spec (Fiji Blue, Grey, Leather): 4500, 4510 before -> number 3 of 4
	assert (story.among_identical.position, story.among_identical.total) == (3, 4)


def test_dodge_uses_its_own_colour_name_or_missing(records: ProductionRecords) -> None:
	# R25 has no Dodge name
	assert cast(Story, records.story("1B3XC64B7NS000006")).exterior.description == MISSING
	assert cast(Story, records.story("1B3XC64B7NS000006")).vehicle_name == "1992 Dodge Stealth R/T Turbo"


def test_unknown_interior_is_missing(records: ProductionRecords) -> None:
	story = cast(Story, records.story("1B3XC64B7NS000007"))
	assert (story.interior.code, story.interior.description) == ("99Z", MISSING)


def test_unknown_model_exterior_and_equipment(records: ProductionRecords) -> None:
	story = cast(Story, records.story("JA3AM84J3NY000009"))
	assert (story.manufacturer, story.model, story.trim) == (MISSING, MISSING, "")
	assert story.exterior.description == MISSING
	assert story.equipment.description == MISSING
	assert story.vehicle_name == "1992 MISSING MISSING"


def test_first_car_is_number_one(records: ProductionRecords) -> None:
	story = cast(Story, records.story("JA3AM84J3NY000001"))
	assert story.in_year.position == 1
	assert story.among_identical.position == 1


def test_queries_are_parameterized(records: ProductionRecords) -> None:
	"""An injection attempt is just a VIN that isn't on record."""
	assert records.story("' OR '1'='1") is None


def test_paramstyles() -> None:
	assert PARAMSTYLES == {"format": "%s", "qmark": "?"}
	with pytest.raises(KeyError):
		no_connection: Connection = cast("Connection", None)
		ProductionRecords(no_connection, THREE_S, paramstyle="named")


def test_stories_told_are_found_by_a_whole_vin_or_part_of_a_name(connection: sqlite3.Connection) -> None:
	from datetime import datetime

	from vin_storyteller.repository import ProductionRecords

	records = ProductionRecords(connection, THREE_S, "qmark")
	for vin, name, day in (
		("JA3AM84J3NY000004", "Trevor Macken", 1),
		("JA3AM84J3NY000004", "Ana 100% Real", 2),
		("Z16A-0011452", "trevor m", 3),
	):
		records.record_story(vin, name, datetime(2026, 10, day, 15, 42, 7))

	def names(word: str) -> list[str]:
		return [name for _at, _vin, name in records.stories_told(word)]

	assert names("ja3am84j3ny000004") == ["Ana 100% Real", "Trevor Macken"]  # newest first
	assert names("z16a 0011452") == ["trevor m"]
	assert names("DMNZ16APY00001") == []
	assert names(" Trevor ") == ["trevor m", "Trevor Macken"]
	assert names("100%") == ["Ana 100% Real"] and names("a%Real") == []  # a % is a %, not a wildcard
	for too_little in ("", "  ", "tr", "%%%", "___", "a%_"):
		assert names(too_little) == []
	assert records.stories_told("macken")[0][:2] == ("2026-10-01 15:42:07", "JA3AM84J3NY000004")


def test_record_story_logs_vin_name_hour_and_time(connection: sqlite3.Connection) -> None:
	from datetime import datetime

	from vin_storyteller.repository import ProductionRecords

	ProductionRecords(connection, THREE_S, "qmark").record_story(
		"JA3AM84J3NY000004", "Trevor Macken", datetime(2026, 10, 26, 15, 42, 7, 123456)
	)
	rows = connection.execute("SELECT VIN, Name, DateHour, Time FROM StoriesTold").fetchall()
	assert rows == [("JA3AM84J3NY000004", "Trevor Macken", "2026-10-26 15:00:00", "2026-10-26 15:42:07")]
