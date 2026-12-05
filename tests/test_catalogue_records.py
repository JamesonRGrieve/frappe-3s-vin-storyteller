# SPDX-License-Identifier: AGPL-3.0-or-later
"""Catalogue records (migration 0012, card 388): the European 3000GTs read per VIN from Mitsubishi's online parts
catalogue (PartsSouq), and every car's own option list from its catalogue page, against the real migrated SQLite
database (conftest.py)."""

import pytest

from vin_storyteller.repository import ProductionRecords
from vin_storyteller.story import MISSING, PARTSOUQ_EU, Coded, describe_production_date

# In migration 0012: a UK car (RHD, T60, RA1 / 14D, June 1992) and one whose page gave no production month.
UK = "JMAMNZ16APY000101"
UNDATED = "JMAMNZ16APY000102"
SOURCE = "PartsSouq 2026-11"


@pytest.fixture
def records(connection):
	return ProductionRecords(connection, "qmark")


def own_list(connection, vin, code, features):
	connection.execute(
		"INSERT INTO VehicleOption (VIN, Source, OptionCode, Features) VALUES (?, ?, ?, ?)",
		(vin, SOURCE, code, " | ".join(features)),
	)


def catalogue_entry(connection, items=("K03", "J50")):
	"""ASA's contents for the fixture 1992 3000GTs' code XA1 on grade CLASS01."""
	connection.execute(
		"INSERT INTO OptionContent (Source, ModelCode, OptionCode, Classification, ModelYear, StartDate, EndDate, "
		"Items) VALUES ('ASA USA 2007', 'Z16A', 'XA1', 'CLASS01', '92', '1991011', '1992123', ?)",
		(",".join(items),),
	)
	connection.executemany(
		"INSERT INTO OptionItem (Source, ItemCode, Language, Description) VALUES ('ASA USA 2007', ?, 'en', ?)",
		[("K03", "LEATHER SEAT & ROOM TRIM"), ("J50", "CD AUTO CHANGER")],
	)


def test_the_european_cars_are_on_record_from_the_catalogue(connection):
	count, months = connection.execute(
		"SELECT COUNT(*), SUM(DateOfManufacture <> '') FROM Production WHERE Provenance = ?", (PARTSOUQ_EU,)
	).fetchone()
	assert (count, months) == (2549, 2346)
	duplicates = connection.execute(
		"SELECT COUNT(*) FROM (SELECT VIN FROM Production GROUP BY VIN HAVING COUNT(*) > 1)"
	).fetchone()[0]
	assert duplicates == 0
	assert connection.execute("SELECT COUNT(*) FROM VehicleOption").fetchone()[0] == 6649


def test_a_european_car_tells_its_codes_month_and_own_options_but_never_counts(connection, records):
	story = records.story(UK)
	assert story.partial and story.provenance == PARTSOUQ_EU
	assert story.vehicle_name == "1993 Mitsubishi 3000GT Twin Turbo (RHD)"
	assert (story.exterior.code, story.interior.code, story.equipment.code) == ("RA1", "14D", "T60")
	assert story.built == "June 1992" and story.built_code == "9206"
	assert story.equipment_source == SOURCE
	assert story.equipment_items[:3] == (
		Coded("", "RADIO OR CAR STEREO LESS"),
		Coded("", "LEATHER SEAT & ROOM TRIM"),
		Coded("", "SUNROOF"),
	)
	assert story.rarities == [] and story.in_model.total == 0
	assert records.story(UNDATED).built == ""


def test_a_month_only_build_date_reads_as_the_month():
	assert describe_production_date("9206") == "June 1992"
	assert describe_production_date("9206 ") == "June 1992"  # MariaDB CHAR(5) padding
	assert describe_production_date("92061") == "the 1st production period of June, 1992"


def test_a_cars_own_list_stands_in_where_the_catalogue_has_no_entry(connection, records):
	own_list(connection, "JA3AM84J3NY000004", "XA1", ["SUNROOF", "KXX + QXX"])
	story = records.story("JA3AM84J3NY000004")
	assert story.equipment_items == (Coded("", "SUNROOF"),) and story.equipment_source == SOURCE


def test_the_catalogue_entry_decides_when_the_cars_list_agrees_or_names_markers(connection, records):
	catalogue_entry(connection)
	own_list(connection, "JA3AM84J3NY000004", "XA1", ["CD AUTO CHANGER", "LEATHER SEAT & ROOM TRIM"])
	own_list(connection, "JA3AM84J3NY000005", "XA1", ["SUNROOF", "KXX + QXX"])
	for vin in ("JA3AM84J3NY000004", "JA3AM84J3NY000005"):
		story = records.story(vin)
		assert [i.code for i in story.equipment_items] == ["K03", "J50"] and story.equipment_source == ""


def test_a_cars_own_list_wins_where_it_plainly_disagrees(connection, records):
	"""Card 388's option review: about 8 cars disagree with both the factory entry and the majority of their code;
	their own catalogue page is the better word for that one car."""
	catalogue_entry(connection)
	own_list(connection, "JA3AM84J3NY000004", "XA1", ["LEATHER SEAT & ROOM TRIM", "SUNROOF"])
	story = records.story("JA3AM84J3NY000004")
	assert story.equipment_items == (Coded("", "LEATHER SEAT & ROOM TRIM"), Coded("", "SUNROOF"))
	assert story.equipment_source == SOURCE


def test_a_list_for_another_option_code_is_ignored(connection, records):
	catalogue_entry(connection)
	own_list(connection, "JA3AM84J3NY000004", "ZZZ", ["SUNROOF"])
	assert [i.code for i in records.story("JA3AM84J3NY000004").equipment_items] == ["K03", "J50"]


def test_a_partial_record_from_a_listing_still_says_nothing_is_known(connection, records):
	"""A car added from an owner listing (no codes) keeps the old partial story."""
	connection.execute(
		"INSERT INTO Production (SerialNumber, VIN, Model, ModelCode, Classification, Equipment, Exterior, "
		"Interior, DateOfManufacture, ModelYear, Provenance) VALUES ('000037', 'JMFJF5S24NJ000037', 'AU', "
		"'Z16A', '', '', '', '', '', '92', '3SI Aus-delivered list')"
	)
	story = records.story("JMFJF5S24NJ000037")
	assert story.exterior == story.interior == story.equipment == Coded("", MISSING)
	assert story.built == "" and story.equipment_items == ()
