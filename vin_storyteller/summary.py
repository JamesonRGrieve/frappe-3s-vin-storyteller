# SPDX-License-Identifier: AGPL-3.0-or-later
"""The cars' counts, kept in ProductionSummary (sql/schema/0002). Counting millions of cars takes longer than a visitor waits,
so the statistics, the stories and the code pages read counts that are made after a load of data: by
vin-storyteller-migrate, and by a platform's app that loads its cars another way."""

from __future__ import annotations

from vin_storyteller.dbapi import Connection
from vin_storyteller.migrations import PARAMS, SHARED, applied
from vin_storyteller.platform import Platform

# Every dimension the page counts by, as Production has it: ProductionSummary's columns, in their order.
DIMENSIONS = (
	"ModelYear, Model, ModelCode, Classification, Equipment, Exterior, Interior, "
	"SUBSTR(DateOfManufacture, 1, 4), SUBSTR(VIN, 1, 1)"
)
COLUMNS = (
	"ModelYear, Model, ModelCode, Classification, Equipment, Exterior, Interior, BuiltMonth, VinRegion, Cars"
)


def forget_summary(connection: Connection) -> None:
	"""Before a record's data changes: until they are made anew, the page counts on each visit."""
	if f"{SHARED}0002_production_summary" not in applied(connection):
		return
	cursor = connection.cursor()
	try:
		cursor.execute("DELETE FROM SummaryStamp")
	finally:
		cursor.close()
	connection.commit()


def make_summary(connection: Connection, dialect: str, platform: Platform) -> int:
	"""Count the factory record anew; how many cars were counted."""
	marks = ", ".join([PARAMS[dialect]] * len(platform.factory_sources))
	cursor = connection.cursor()
	try:
		cursor.execute("DELETE FROM SummaryStamp")
		cursor.execute("DELETE FROM ProductionSummary")
		cursor.execute(
			f"INSERT INTO ProductionSummary ({COLUMNS}) SELECT {DIMENSIONS}, COUNT(*) FROM Production "
			f"WHERE Provenance IN ({marks}) GROUP BY {DIMENSIONS}",
			platform.factory_sources,
		)
		cursor.execute("SELECT COALESCE(SUM(Cars), 0) FROM ProductionSummary")
		cars = int(cursor.fetchall()[0][0])
		cursor.execute(
			f"INSERT INTO SummaryStamp (NewestCar, Cars) SELECT COALESCE(MAX(ID), 0), {PARAMS[dialect]} FROM Production",
			(cars,),
		)
	finally:
		cursor.close()
	connection.commit()
	return cars
