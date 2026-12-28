# SPDX-License-Identifier: AGPL-3.0-or-later
"""The statistics page's counts, made after a load of data: the same as counted now, and never behind the record."""

import sqlite3

from vin_storyteller.repository import ProductionRecords
from vin_storyteller.stats import StatsRow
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
