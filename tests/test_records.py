# SPDX-License-Identifier: AGPL-3.0-or-later
import sqlite3
from typing import cast

import pytest

from vin_storyteller.repository import ProductionRecords
from vin_storyteller.story import Gap, Story, check_digit
from vin_storyteller.tests.cars_3s.numbers import CAPS
from vin_storyteller.tests.cars_3s.platform import THREE_S
from vin_storyteller.tests.cars_3s.records import RecordRefused, add_record


def valid(vin: str) -> str:
	return vin[:8] + check_digit(vin) + vin[9:]


GAP_VIN = valid("JA3AM84J3NY000008")  # 1992, between fixture serials 000007 and 000009


def test_adds_a_partial_record_with_the_model_line_of_its_caps_twins(connection: sqlite3.Connection) -> None:
	added = add_record(connection, GAP_VIN, "Price label", "qmark")
	assert (added.model, added.model_code, added.model_year, added.pattern_year) == ("M1", "Z16A", "92", "92")
	row = connection.execute(
		"SELECT SerialNumber, Equipment, Exterior, Interior, DateOfManufacture, Provenance FROM Production WHERE VIN = ?",
		(GAP_VIN,),
	).fetchone()
	assert row == ("NY000008", "", "", "", "", "Price label")


def test_the_storyteller_tells_it_as_a_partial_story(connection: sqlite3.Connection) -> None:
	add_record(connection, GAP_VIN, "Price label", "qmark")
	story = cast(Story, ProductionRecords(connection, THREE_S, "qmark").story(GAP_VIN))
	assert story.partial and story.provenance == "Price label"
	assert story.vehicle_name == "1992 Mitsubishi 3000GT VR-4"
	assert story.built == "" and story.rarities == []


def test_caps_counts_never_include_it(connection: sqlite3.Connection) -> None:
	records = ProductionRecords(connection, THREE_S, "qmark")
	before = cast(Story, records.story("JA3AM84J3NY000009")).in_year
	add_record(connection, GAP_VIN, "Price label", "qmark")
	assert cast(Story, records.story("JA3AM84J3NY000009")).in_year == before


def test_a_year_with_no_caps_twin_borrows_the_nearest_year(connection: sqlite3.Connection) -> None:
	added = add_record(
		connection, valid("JA3AM84J3PY000001"), "Auction record", "qmark"
	)  # 1993: none in fixture
	assert (added.model, added.pattern_year) == ("M1", "92")


@pytest.mark.parametrize(
	("vin", "provenance", "reason"),
	[
		("JA3AM84J3NY000004", "Price label", "already on record"),
		(valid("JA3AM84J3NY000008")[:8] + "0" + valid("JA3AM84J3NY000008")[9:], "Price label", "check digit"),
		(valid("JA3ZZ99Z3NY000008"), "Price label", "no CAPS car shares"),
		(valid("JA3AM84J3AY000008"), "Price label", "model year"),
		(GAP_VIN, "", "provenance"),
		(GAP_VIN, CAPS, "provenance"),
	],
)
def test_refuses_what_it_cannot_ground(
	connection: sqlite3.Connection, vin: str, provenance: str, reason: str
) -> None:
	if "check digit" in reason and check_digit(vin) == vin[8]:
		pytest.skip("the substituted digit happened to be valid")
	with pytest.raises(RecordRefused, match=reason):
		add_record(connection, vin, provenance, "qmark")
	assert (
		connection.execute(
			"SELECT COUNT(*) FROM Production WHERE Provenance NOT IN ('CAPS 1999', 'PartsSouq EU')"
		).fetchone()[0]
		== 0
	)


def test_a_jdm_gto_is_recorded_by_its_chassis_number(connection: sqlite3.Connection) -> None:
	added = add_record(connection, "z16a 0011452", "Mitsubishi recall 1153", "qmark")
	assert (added.vin, added.model, added.model_code) == ("Z16A-0011452", "G6", "Z16A")
	row = connection.execute(
		"SELECT SerialNumber, ModelYear, DateOfManufacture, Provenance FROM Production WHERE VIN = 'Z16A-0011452'"
	).fetchone()
	assert row == ("0011452", "", "", "Mitsubishi recall 1153")
	with pytest.raises(RecordRefused, match="already on record"):
		add_record(connection, "Z16A-0011452", "Another source", "qmark")


def test_gap_neighbours_come_from_caps_only(connection: sqlite3.Connection) -> None:
	"""A car added from another source (no build date) is never named as a missing VIN's neighbour."""
	from vin_storyteller.story import Neighbour

	add_record(
		connection, GAP_VIN, "Auction record", "qmark"
	)  # serial 000008, between CAPS 000007 and 000009
	gap = cast(Gap, ProductionRecords(connection, THREE_S, "qmark").gap(valid("JA3AM84J3NY000010")))
	assert gap.before == Neighbour("000009", "92033")
	gap = ProductionRecords(connection, THREE_S, "qmark").gap(
		valid("JA3AM84J3NY000006")
	)  # 000006 is a CAPS Dodge (1B3)
	assert gap is not None


def test_a_1995_spyder_fills_its_serial_in_the_main_run(connection: sqlite3.Connection) -> None:
	"""1995-96 8xxxxx-VIN cars sit in the main run by SerialNumber, so they close what looks like a gap."""
	from vin_storyteller.story import Neighbour

	rows = [
		("SY000010", valid("JA3AM84J3SY000010"), "94101"),
		("SY000014", valid("JA3AM84J3SY000014"), "94103"),
		("SY000012", valid("JA3AM65J3SY800002"), "94102"),  # a Spyder: VIN serial 800002, SerialNumber 000012
	]
	connection.executemany(
		"INSERT INTO Production (SerialNumber, VIN, Model, ModelCode, Classification, Equipment, Exterior, Interior, "
		"DateOfManufacture, ModelYear, Provenance) VALUES (?, ?, 'M1', 'Z16A', 'CLASS01', 'XA1', 'T87', '12A', ?, '95', "
		"'CAPS 1999')",
		rows,
	)
	gap = cast(Gap, ProductionRecords(connection, THREE_S, "qmark").gap(valid("JA3AM84J3SY000011")))
	assert gap.before == Neighbour("000010", "94101")
	assert gap.after == Neighbour("000012", "94102")  # the Spyder, not 000014


def test_placeholder_colour_codes_read_as_not_recorded(connection: sqlite3.Connection) -> None:
	connection.execute(
		"INSERT INTO Production (SerialNumber, VIN, Model, ModelCode, Classification, Equipment, Exterior, Interior, "
		"DateOfManufacture, ModelYear, Provenance) VALUES ('MY003000', 'JA3XE74C9MY003000', 'M1', 'Z16A', 'MNGFL7M', "
		"'A07', 'EXT', 'INT', '90081', '91', 'CAPS 1999')"
	)
	story = cast(Story, ProductionRecords(connection, THREE_S, "qmark").story("JA3XE74C9MY003000"))
	assert story.exterior.code == "" and story.interior.code == ""
	assert story.equipment.code == "A07"


def test_a_caps_2004_car_tells_a_full_story_and_counts(connection: sqlite3.Connection) -> None:
	"""Cars only the 2004 CAPS build holds are factory records: a full story, and they count in totals."""
	records = ProductionRecords(connection, THREE_S, "qmark")
	before = cast(Story, records.story("JA3AM84J3NY000009")).in_year.total
	connection.execute(
		"INSERT INTO Production (SerialNumber, VIN, Model, ModelCode, Classification, Equipment, Exterior, Interior, "
		"DateOfManufacture, ModelYear, Provenance) VALUES ('NY000010', ?, 'M1', 'Z16A', 'CLASS01', 'XA1', 'T87', "
		"'12A', '92033', '92', 'CAPS 2004')",
		(valid("JA3AM84J3NY000010"),),
	)
	story = cast(Story, records.story(valid("JA3AM84J3NY000010")))
	assert not story.partial and story.built and story.provenance == "CAPS 2004"
	assert cast(Story, records.story("JA3AM84J3NY000009")).in_year.total == before + 1


def test_add_record_refuses_a_factory_provenance(connection: sqlite3.Connection) -> None:
	with pytest.raises(RecordRefused, match="factory export"):
		add_record(connection, GAP_VIN, "CAPS 2004", "qmark")
