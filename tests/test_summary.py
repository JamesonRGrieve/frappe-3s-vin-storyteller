# SPDX-License-Identifier: AGPL-3.0-or-later
"""The statistics page's counts, made after a load of data: the same as counted now, and never behind the record."""

import sqlite3
from typing import cast

from vin_storyteller.repository import ProductionRecords
from vin_storyteller.stats import StatsRow
from vin_storyteller.story import CODE_KINDS, CodePage, describe_production_date
from vin_storyteller.summary import forget_summary, make_summary
from vin_storyteller.tests.cars_3s.platform import THREE_S
from vin_storyteller.tests.production_record import CARS, add_gto


def counted(records: ProductionRecords) -> dict[StatsRow, int]:
	rows = records.stats_rows()
	assert len(set(rows)) == len(rows)
	return {row: row.count for row in rows}


def read(connection: sqlite3.Connection) -> list[str]:
	"""Every statement sent from now on."""
	sent: list[str] = []
	connection.set_trace_callback(sent.append)
	return sent


def test_the_counts_are_those_of_the_record(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	live = counted(records)
	assert make_summary(connection, "sqlite", THREE_S) == len(CARS)
	sent = read(connection)
	assert counted(records) == live
	assert not any("COUNT(*)" in statement for statement in sent)
	assert make_summary(connection, "sqlite", THREE_S) == len(CARS)  # again, not twice as many
	assert counted(records) == live


def test_a_car_added_since_is_counted(connection: sqlite3.Connection, records: ProductionRecords) -> None:
	make_summary(connection, "sqlite", THREE_S)
	add_gto(connection)
	assert sum(counted(records).values()) == len(CARS) + 1
	assert make_summary(connection, "sqlite", THREE_S) == len(CARS) + 1
	assert sum(counted(records).values()) == len(CARS) + 1


def test_a_change_to_the_data_puts_the_counts_aside(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	make_summary(connection, "sqlite", THREE_S)
	forget_summary(connection)
	connection.execute("DELETE FROM Production WHERE ID = (SELECT MIN(ID) FROM Production)")
	assert sum(counted(records).values()) == len(CARS) - 1
	forget_summary(sqlite3.connect(":memory:"))  # a new record has no counts yet


def test_an_empty_record_has_no_counts(connection: sqlite3.Connection, records: ProductionRecords) -> None:
	connection.execute("DELETE FROM Production")
	assert make_summary(connection, "sqlite", THREE_S) == 0
	assert records.stats_rows() == ()


def everything_told(records: ProductionRecords) -> list[object]:
	"""The story of every car on record, and every page of codes."""
	told: list[object] = [records.story(vin) for (vin,) in records._rows("SELECT VIN FROM Production", ())]
	for kind in CODE_KINDS:
		index = records.code_index(kind)
		told += [index, *(records.code_page(kind, entry.code, entry.model_code) for entry in index)]
	return told


def test_stories_and_code_pages_say_the_same_from_the_counts(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	add_gto(connection)
	one_by_one = everything_told(records)
	make_summary(connection, "sqlite", THREE_S)
	sent = read(connection)
	assert everything_told(records) == one_by_one
	assert any("SUM(p.Cars)" in statement for statement in sent)


def test_a_month_without_a_day_is_no_first_or_last_build(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	add_gto(connection, "JA3XE74C0NY000101", "000101", "92053", exterior="Q01")
	add_gto(connection, "JA3XE74C0NY000102", "000102", "9101", exterior="Q01")
	add_gto(connection, "JA3XE74C0NY000103", "000103", "91082", exterior="Q01")
	add_gto(connection, "JA3XE74C0NY000104", "000104", "9209", exterior="Q01")
	make_summary(connection, "sqlite", THREE_S)
	page = cast(CodePage, records.code_page("paint", "Q01"))
	assert (page.total, page.first_built, page.last_built) == (
		4,
		describe_production_date("91082"),
		describe_production_date("92053"),
	)
	connection.execute("UPDATE Production SET DateOfManufacture = '9209' WHERE Exterior = 'Q01'")
	make_summary(connection, "sqlite", THREE_S)
	page = cast(CodePage, records.code_page("paint", "Q01"))
	assert (page.first_built, page.last_built) == ("", "")
