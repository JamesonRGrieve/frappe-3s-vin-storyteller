# SPDX-License-Identifier: AGPL-3.0-or-later
"""Catalogue records (migration 0012, card 388): the European 3000GTs read per VIN from Mitsubishi's online parts
catalogue (PartsSouq), and every car's own option list from its catalogue page, against the real migrated SQLite
database (conftest.py)."""

import sqlite3
from collections.abc import Sequence
from typing import cast

import pytest

from vin_storyteller.repository import ProductionRecords
from vin_storyteller.search import SearchQuery
from vin_storyteller.story import (
	MISSING,
	CatalogueItem,
	CatalogueOption,
	Coded,
	CodePage,
	LineCount,
	Story,
	catalogue_items,
	describe_production_date,
)
from vin_storyteller.tests.cars_3s.numbers import PARTSOUQ_EU
from vin_storyteller.tests.cars_3s.platform import THREE_S

# In migration 0012: a UK car (RHD, T60, RA1 / 14D, June 1992) and one whose page gave no production month.
UK = "JMAMNZ16APY000101"
UNDATED = "JMAMNZ16APY000102"
SOURCE = "PartsSouq 2026-11"


@pytest.fixture
def records(connection: sqlite3.Connection) -> ProductionRecords:
	return ProductionRecords(connection, THREE_S, "qmark")


def own_list(connection: sqlite3.Connection, vin: str, code: str, features: Sequence[str]) -> None:
	connection.execute(
		"INSERT INTO VehicleOption (VIN, Source, OptionCode, Features) VALUES (?, ?, ?, ?)",
		(vin, SOURCE, code, " | ".join(features)),
	)


def catalogue_entry(connection: sqlite3.Connection, items: Sequence[str] = ("K03", "J50")) -> None:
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


def test_the_european_cars_are_on_record_from_the_catalogue(connection: sqlite3.Connection) -> None:
	count, months = connection.execute(
		"SELECT COUNT(*), SUM(DateOfManufacture <> '') FROM Production WHERE Provenance = ?", (PARTSOUQ_EU,)
	).fetchone()
	assert (count, months) == (2549, 2346)
	duplicates = connection.execute(
		"SELECT COUNT(*) FROM (SELECT VIN FROM Production GROUP BY VIN HAVING COUNT(*) > 1)"
	).fetchone()[0]
	assert duplicates == 0
	assert connection.execute("SELECT COUNT(*) FROM VehicleOption").fetchone()[0] == 6649


def test_a_european_car_tells_its_codes_month_and_own_options_but_never_counts(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	story = cast(Story, records.story(UK))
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
	assert cast(Story, records.story(UNDATED)).built == ""


def test_a_month_only_build_date_reads_as_the_month() -> None:
	assert describe_production_date("9206") == "June 1992"
	assert describe_production_date("9206 ") == "June 1992"  # MariaDB CHAR(5) padding
	assert describe_production_date("92061") == "the 1st production period of June, 1992"


def test_a_cars_own_list_stands_in_where_the_catalogue_has_no_entry(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	own_list(connection, "JA3AM84J3NY000004", "XA1", ["SUNROOF", "KXX + QXX"])
	story = cast(Story, records.story("JA3AM84J3NY000004"))
	assert story.equipment_items == (Coded("", "SUNROOF"),) and story.equipment_source == SOURCE


def test_the_catalogue_entry_decides_when_the_cars_list_agrees_or_names_markers(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	catalogue_entry(connection)
	own_list(connection, "JA3AM84J3NY000004", "XA1", ["CD AUTO CHANGER", "LEATHER SEAT & ROOM TRIM"])
	own_list(connection, "JA3AM84J3NY000005", "XA1", ["SUNROOF", "KXX + QXX"])
	for vin in ("JA3AM84J3NY000004", "JA3AM84J3NY000005"):
		story = cast(Story, records.story(vin))
		assert [i.code for i in story.equipment_items] == ["K03", "J50"] and story.equipment_source == ""


def test_a_cars_own_list_wins_where_it_plainly_disagrees(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	"""Card 388's option review: about 8 cars disagree with both the factory entry and the majority of their code;
	their own catalogue page is the better word for that one car."""
	catalogue_entry(connection)
	own_list(connection, "JA3AM84J3NY000004", "XA1", ["LEATHER SEAT & ROOM TRIM", "SUNROOF"])
	story = cast(Story, records.story("JA3AM84J3NY000004"))
	assert story.equipment_items == (Coded("", "LEATHER SEAT & ROOM TRIM"), Coded("", "SUNROOF"))
	assert story.equipment_source == SOURCE


def test_a_list_for_another_option_code_is_ignored(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	catalogue_entry(connection)
	own_list(connection, "JA3AM84J3NY000004", "ZZZ", ["SUNROOF"])
	assert [i.code for i in cast(Story, records.story("JA3AM84J3NY000004")).equipment_items] == ["K03", "J50"]


def test_a_partial_record_from_a_listing_still_says_nothing_is_known(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	"""A car added from an owner listing (no codes) keeps the old partial story."""
	connection.execute(
		"INSERT INTO Production (SerialNumber, VIN, Model, ModelCode, Classification, Equipment, Exterior, "
		"Interior, DateOfManufacture, ModelYear, Provenance) VALUES ('000037', 'JMFJF5S24NJ000037', 'AU', "
		"'Z16A', '', '', '', '', '', '92', '3SI Aus-delivered list')"
	)
	story = cast(Story, records.story("JMFJF5S24NJ000037"))
	assert story.exterior == story.interior == story.equipment == Coded("", MISSING)
	assert story.built == "" and story.equipment_items == ()


# The European option-code pages (operator 2026-12-07, card 388: "add the EU option-code pages", decoded by the
# 3-cars-per-code rule, labelled as from the parts catalogue, their cars counted apart from the production totals).


def test_an_item_decodes_a_code_when_three_cars_and_half_of_them_list_it() -> None:
	lists = [["SUNROOF", "SEAT HEATER", "KXX + QXX"]] * 3 + [["SUNROOF", "TOW HOOK"]] * 3 + [["SUNROOF"]]
	assert catalogue_items(lists) == (
		CatalogueItem("SUNROOF", 7, True),
		CatalogueItem("SEAT HEATER", 3, False),  # 3 of 7: on some cars, not the code's contents
		CatalogueItem("TOW HOOK", 3, False),
	)
	assert catalogue_items([["SUNROOF"], ["SUNROOF"]]) == ()  # two cars decode nothing
	assert catalogue_items([["SUNROOF", "SUNROOF"]] * 3) == (CatalogueItem("SUNROOF", 3, True),)


def test_a_european_option_page_counts_its_catalogue_cars_apart(records: ProductionRecords) -> None:
	page = cast(CodePage, records.code_page("option", "T60", "Z16A"))
	assert page.total == 0 and page.by_model == () and page.by_line == () and page.fits == ()
	catalogue = cast(CatalogueOption, page.catalogue)
	assert (catalogue.source, catalogue.cars, catalogue.listed) == (SOURCE, 293, 293)
	assert catalogue.by_line == (
		LineCount("Mitsubishi", "3000GT", "Twin Turbo (RHD)", "Z16A", 293, "ASA General 2008"),
	)
	assert [y.model_year for y in catalogue.by_year] == ["1993", "1994", "1995"]
	assert sum(y.count for y in catalogue.by_year) == 293
	assert (catalogue.first_built, catalogue.last_built) == ("June 1992", "December 1994")
	assert CatalogueItem("ENGLAND SPEC", 293, True) in catalogue.items
	assert all(item.decoded for item in catalogue.items) and len(catalogue.items) == 7
	as_dict = cast("dict[str, list[dict[str, str]]]", page.as_dict()["catalogue"])
	assert as_dict["by_line"][0]["name"] == "Mitsubishi 3000GT Twin Turbo (RHD)"


def test_items_on_only_some_of_a_codes_cars_are_not_its_contents(records: ProductionRecords) -> None:
	page = cast(CodePage, records.code_page("option", "U02", "Z16A"))
	items = {item.description: item for item in cast(CatalogueOption, page.catalogue).items}
	assert items["GERMANY SPEC"] == CatalogueItem("GERMANY SPEC", 658, True)
	assert items["SEAT HEATER"] == CatalogueItem("SEAT HEATER", 65, False)


def test_a_code_on_too_few_catalogue_cars_has_a_page_but_decodes_nothing(records: ProductionRecords) -> None:
	catalogue = cast(CatalogueOption, cast(CodePage, records.code_page("option", "T61", "Z16A")).catalogue)
	assert (catalogue.cars, catalogue.items) == (2, ())


def test_a_code_is_decoded_from_the_own_lists_of_factory_record_cars_too(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	"""The European cars get factory records one day: their codes stay decoded, and none is counted apart."""
	before = cast(CatalogueOption, cast(CodePage, records.code_page("option", "T60", "Z16A")).catalogue)
	(factory,) = THREE_S.factory_sources[:1]
	moved = "UPDATE Production SET Provenance = ? WHERE ModelCode = 'Z16A' AND Equipment = ?"
	connection.execute(moved, (factory, "T60"))
	connection.execute(moved, (factory, "T61"))
	page = cast(CodePage, records.code_page("option", "T60", "Z16A"))
	catalogue = cast(CatalogueOption, page.catalogue)
	assert (page.total, catalogue.cars, catalogue.listed) == (293, 0, 293)
	assert (catalogue.items, catalogue.source) == (before.items, before.source)
	assert (catalogue.by_year, catalogue.by_line, catalogue.first_built, catalogue.last_built) == (
		(),
		(),
		"",
		"",
	)
	# Two cars' lists decode nothing, so there is nothing to say beside their count.
	few = cast(CodePage, records.code_page("option", "T61", "Z16A"))
	assert (few.total, few.catalogue) == (2, None)


def test_a_factory_option_page_has_no_catalogue_section_without_catalogue_cars(
	records: ProductionRecords,
) -> None:
	assert cast(CodePage, records.code_page("option", "XA1", "Z16A")).catalogue is None
	assert cast(CodePage, records.code_page("paint", "T87")).catalogue is None


def test_the_option_index_lists_european_codes_with_their_catalogue_cars_apart(
	records: ProductionRecords,
) -> None:
	index = {(e.model_code, e.code): e for e in records.code_index("option")}
	assert (index[("Z16A", "T60")].total, index[("Z16A", "T60")].catalogue_cars) == (0, 293)
	assert (index[("Z16A", "XA1")].total, index[("Z16A", "XA1")].catalogue_cars) == (6, 0)
	assert sum(e.catalogue_cars for e in index.values()) == 2549
	assert sum(1 for e in index.values() if e.catalogue_cars) == 32


def markets(records: ProductionRecords, option: str) -> tuple[set[str], int]:
	"""The regions on the first page of a search for an option code's cars, and how many cars it finds."""
	cars, total, _truncated = records.search_cars(SearchQuery(option=option))
	return {car.region for car in cars}, total


def test_a_market_that_only_the_cars_own_lists_name_is_theirs(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	assert markets(records, "T60") == ({"England"}, 293)
	# Two cars are too few to say it for their code.
	assert markets(records, "T61") == ({"Export, market not recorded (right-hand drive)"}, 2)
	# A catalogue entry for the code decides, though it names no market.
	connection.execute(
		"INSERT INTO OptionContent (Source, ModelCode, OptionCode, Classification, ModelYear, StartDate, EndDate, "
		"Items) VALUES ('ASA General', 'Z16A', 'T60', '', '93', '', '', 'K03')"
	)
	assert markets(records, "T60") == ({"Export, market not recorded (right-hand drive)"}, 293)


def test_a_market_on_fewer_than_half_of_a_codes_lists_is_not_its_market(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	connection.execute(
		"UPDATE VehicleOption SET Features = 'SUNROOF' WHERE OptionCode = 'T60' AND VIN IN "
		"(SELECT VIN FROM VehicleOption WHERE OptionCode = 'T60' ORDER BY VIN LIMIT 147)"
	)
	assert markets(records, "T60") == ({"Export, market not recorded (right-hand drive)"}, 293)
