# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every factory build as a full story (CAPS 1999, CAPS 2004, ASA Japan 2008), the cross-model breakdowns and
Mitsubishi's own code labels, against the real migrated SQLite database (conftest.py)."""

import sqlite3
from typing import cast

import pytest

from vin_storyteller.records import RecordRefused, add_record
from vin_storyteller.repository import ProductionRecords
from vin_storyteller.story import (
	ASA_JAPAN,
	ASA_USA,
	MISSING,
	Coded,
	CodePage,
	Gap,
	ModelCount,
	Neighbour,
	Story,
	full_year,
)
from vin_storyteller.tests.production_record import GTO, add_gto, labels
from vin_storyteller.tests.shapes import story_of


@pytest.fixture
def records(connection: sqlite3.Connection) -> ProductionRecords:
	return ProductionRecords(connection, "qmark")


def test_an_asa_gto_tells_a_full_story(connection: sqlite3.Connection, records: ProductionRecords) -> None:
	add_gto(connection)
	story = cast(Story, records.story(GTO))
	assert not story.partial and story.provenance == ASA_JAPAN
	assert story.vehicle_name == "1992 Mitsubishi GTO"
	assert story.built == "the 2nd production period of March, 1992"


def test_the_year_counts_the_whole_plant_and_the_other_positions_their_market(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	"""Operator 2026-11-13: the year's "#X of Y" is the plant's whole output (every model, every market). The
	other positions stay within the car's market and numbering: a GTO never shifts a US car's period or colour."""
	before = cast(Story, records.story("JA3AM84J3NY000004"))
	add_gto(connection)
	add_gto(connection, "Z16A-0014161", "0014161")
	after = cast(Story, records.story("JA3AM84J3NY000004"))
	assert after.in_year.total == before.in_year.total + 2  # the two MY92 GTOs are plant output too
	assert (after.built_in_period, after.in_colour) == (before.built_in_period, before.in_colour)
	gto = cast(Story, records.story("Z16A-0014161"))
	assert gto.in_year.total == after.in_year.total and gto.built_in_period == 2


def test_breakdowns_span_every_model(connection: sqlite3.Connection, records: ProductionRecords) -> None:
	add_gto(connection)
	story = cast(Story, records.story("JA3AM84J3NY000004"))
	by_scope = {b.scope: b for b in story.breakdowns}
	# 1992 fixture cars: 3000GTs 000001-000005 (four in T87), Stealths 000006/000007 (R25); the GTO in T87.
	assert by_scope["colour_year"].by_model == (ModelCount("3000GT", 4), ModelCount("GTO", 1))
	assert by_scope["colour_year"].total == 5
	assert by_scope["period"].by_model == (
		ModelCount("3000GT", 2),
		ModelCount("GTO", 1),
		ModelCount("Stealth", 1),
	)
	# Every 12A car of a named model: six 3000GTs (1992's five and 1991's), one Stealth and the GTO. The fixture's
	# unknown model code (ZZ) names no model, so it isn't counted.
	assert by_scope["interior"].by_model == (
		ModelCount("3000GT", 6),
		ModelCount("GTO", 1),
		ModelCount("Stealth", 1),
	)


def test_a_model_without_a_name_is_left_out_of_breakdowns(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	"""Only 3000GT, Stealth and GTO are counted; a model the Model table names MISSING never appears."""
	connection.execute(
		"INSERT INTO Model (ModelCode, Manufacturer, Model, Trim) "
		"VALUES ('XX', 'MISSING', 'MISSING', 'MISSING')"
	)
	connection.execute(
		"INSERT INTO Production (SerialNumber, VIN, Model, ModelCode, Classification, Equipment, Exterior, Interior, "
		"DateOfManufacture, ModelYear, Provenance) VALUES ('NY900001', 'JA3AP47H0NY900001', 'XX', 'F16A', 'TRHEL2M', "
		"'A00', 'T87', '12A', '92032', '92', 'CAPS 1999')"
	)
	by_scope = {b.scope: b for b in cast(Story, records.story("JA3AM84J3NY000004")).breakdowns}
	assert all(c.model not in ("MISSING", "Other") for b in by_scope.values() for c in b.by_model)
	assert sum(c.count for c in by_scope["period"].by_model) == by_scope["period"].total


def test_breakdowns_skip_colours_not_on_record(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	connection.execute(
		"INSERT INTO Production (SerialNumber, VIN, Model, ModelCode, Classification, Equipment, Exterior, Interior, "
		"DateOfManufacture, ModelYear, Provenance) VALUES ('MY003000', 'JA3XE74C9MY003000', 'M1', 'Z16A', 'MNGFL7M', "
		"'A07', 'EXT', 'INT', '90081', '91', 'CAPS 1999')"
	)
	scopes = {b.scope for b in cast(Story, records.story("JA3XE74C9MY003000")).breakdowns}
	assert scopes == {"year", "period", "month"}


def test_other_sources_never_count_in_a_breakdown(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	add_record(connection, "Z16A-0011452", "Mitsubishi recall 1153", "qmark")
	by_scope = {b.scope: b for b in cast(Story, records.story("JA3AM84J3NY000004")).breakdowns}
	assert all(c.model != "GTO" for c in by_scope["year"].by_model)


def test_as_dict_carries_breakdowns_with_descriptions(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	add_gto(connection)
	data = story_of(cast(Story, records.story(GTO)).as_dict())
	colour = next(b for b in data["breakdowns"] if b["scope"] == "colour")
	assert colour["description"] == "in the same exterior colour, every year"
	assert {"model": "GTO", "count": 1} in colour["by_model"]


def test_classification_and_equipment_items_come_from_the_catalogue(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	labels(connection)
	add_gto(connection)
	story = cast(Story, records.story(GTO))
	assert story.classification == Coded("MNGF", "GTO TWIN-TURBO,5FM/T", "ASA Japan 2008")
	assert story.equipment_items == (
		Coded("K03", "LEATHER SEAT & ROOM TRIM", "ASA Japan 2008"),
		Coded("J50", "CD AUTO CHANGER", "ASA Japan 2008"),
		Coded("ZZ1", MISSING),
	)


def test_a_story_cites_where_its_model_and_trim_names_come_from(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	add_gto(connection)
	assert cast(Story, records.story(GTO)).name_source == "ASA Japan 2008"
	assert cast(Story, records.story("JA3AM84J3NY000004")).name_source == "Not recorded"
	add_record(connection, "Z16A-0011452", "Mitsubishi recall 1153", "qmark")  # a partial story cites it too
	assert cast(Story, records.story("Z16A-0011452")).name_source == "ASA Japan 2008"


def test_a_gtos_option_contents_follow_the_catalogue_window_not_its_us_model_year(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	"""Z16A-0014174 (built 1992-06, a 1993 by US years) is a 1992 in ASA Japan, whose year changes over in October:
	PartsSouq decodes its 301 as the 1992 contents (radio + cassette/CD), not 1993's CD auto changer (card 388)."""
	labels(connection)
	connection.execute(
		"INSERT INTO OptionContent (Source, ModelCode, OptionCode, Classification, ModelYear, StartDate, EndDate, "
		"Items) VALUES ('ASA Japan 2008', 'Z16A', '302', 'MNGF', '93', '1992101', '1993093', 'J50')"
	)
	add_gto(connection, chassis="Z16A-0014174", serial="0014174", built="92061", year="93")
	add_gto(connection, chassis="Z16A-0016286", serial="0016286", built="92121", year="93")
	story = cast(Story, records.story("Z16A-0014174"))
	assert [i.code for i in story.equipment_items] == ["K03", "J50", "ZZ1"]
	assert [i.code for i in cast(Story, records.story("Z16A-0016286")).equipment_items] == ["J50"]


def test_a_destination_variant_falls_back_to_its_grade(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	"""CAPS splits a grade by destination (MJGFL2M federal, MJGFL7M California): the first four characters name it."""
	labels(connection)
	connection.execute(
		"INSERT INTO Production (SerialNumber, VIN, Model, ModelCode, Classification, Equipment, Exterior, Interior, "
		"DateOfManufacture, ModelYear, Provenance) VALUES ('NY004600', 'JA3AN74K3NY004600', 'M1', 'Z16A', "
		"'MJGFL2M', 'XA1', 'T87', '12A', '92033', '92', 'CAPS 1999')"
	)
	story = cast(Story, records.story("JA3AN74K3NY004600"))
	assert story.classification == Coded("MJGFL2M", "ULTIMATE LINE,6FM/T", "CAPS 2004")
	assert story.equipment_items == ()


def test_an_unlabelled_grade_reads_as_not_decoded(records: ProductionRecords) -> None:
	assert cast(Story, records.story("JA3AM84J3NY000004")).classification == Coded("CLASS01", MISSING)


def test_the_last_gtos_are_2000_model_years() -> None:
	assert full_year("00") == "2000" and full_year("99") == "1999"


@pytest.mark.parametrize(
	"provenance", ["ASA Japan 2008", "asa japan 2008", "CAPS 2004", "CAPS 1999", "CAPS", "ASA USA 2007"]
)
def test_factory_build_names_are_reserved(connection: sqlite3.Connection, provenance: str) -> None:
	with pytest.raises(RecordRefused, match="factory"):
		add_record(connection, "Z16A-0011452", provenance, "qmark")


def test_a_gto_on_record_is_not_a_gap_neighbour(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	add_gto(connection, "Z16A-0000010", "0000010", built="92011")
	gap = cast(Gap, records.gap("JA3AM84J3NY000010"))
	assert cast(Neighbour, gap.before).serial == "000009"


def test_production_start_is_calendar_order_across_the_century(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	"""A 2000 model year started in 1999: '99071' is earlier than '00011', though it sorts later as text."""
	add_gto(connection, "Z15A-0600101", "0600101", built="99071", year="00")
	add_gto(connection, "Z15A-0600102", "0600102", built="00011", year="00")
	story = cast(Story, records.story("Z15A-0600102"))
	assert story.year_started == "the 1st production period of July, 1999"
	assert story.model_started == "the 1st production period of July, 1999"


def test_a_paints_a_form_counts_with_it_in_breakdowns_and_pages(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	"""CAPS writes some early paints as an "A" form (TA7) that ASA records as the paint code (T87): one paint."""
	connection.execute(
		"INSERT INTO PaintAlias (Code, PaintCode, Source) VALUES ('TA7', 'T87', 'ASA USA 2007')"
	)
	add_gto(connection, exterior="TA7")
	story = cast(Story, records.story("JA3AM84J3NY000004"))  # a T87 car
	colour = {b.scope: b for b in story.breakdowns}["colour"]
	assert ModelCount("GTO", 1) in colour.by_model  # the TA7 GTO is the same paint
	page = cast(CodePage, records.code_page("paint", "T87"))
	assert page.same_paint == ("TA7",) and any(c.model == "GTO" for c in page.by_model)
	assert cast(CodePage, records.code_page("paint", "TA7")).total == page.total
	index = {e.code: e for e in records.code_index("paint")}
	assert "TA7" not in index and index["T87"].total == page.total
	# positions stay exact
	assert story.in_colour == cast(Story, records.story("JA3AM84J3NY000004")).in_colour


def test_an_asa_usa_car_is_a_factory_record_counted_with_the_us_cars(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	"""JA3AN74K2SY018786 is in ASA USA 2007 but neither CAPS build: a full story, counted in its US year."""
	before = cast(Story, records.story("JA3AM84J3NY000004")).in_year.total
	connection.execute(
		"INSERT INTO Production (SerialNumber, VIN, Model, ModelCode, Classification, Equipment, Exterior, Interior, "
		"DateOfManufacture, ModelYear, Provenance) VALUES ('NY004601', 'JA3AN74K9NY004601', 'M1', 'Z16A', "
		"'MJGFL2M', 'XA1', 'T87', '12A', '92033', '92', ?)",
		(ASA_USA,),
	)
	story = cast(Story, records.story("JA3AN74K9NY004601"))
	assert not story.partial and story.provenance == ASA_USA
	assert cast(Story, records.story("JA3AM84J3NY000004")).in_year.total == before + 1


def test_a_car_or_page_with_a_paints_a_form_is_named_by_its_plain_code(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	"""RA5 is R25 (Morocco Red Mica): a car recorded with the "A" form, and the A form's own page, carry the paint's
	names instead of showing it as undecoded (found 2026-11-13 on JA3BN74K1PY015096)."""
	connection.execute(
		"INSERT INTO PaintAlias (Code, PaintCode, Source) VALUES ('TA7', 'T87', 'ASA USA 2007')"
	)
	# As in the record: the A form has its own row, holding only the placeholder.
	connection.execute("DELETE FROM Exterior WHERE ExteriorCode = 'TA7'")
	connection.execute(
		"INSERT INTO Exterior (ExteriorCode, MitsubishiDescription, DodgeDescription) "
		"VALUES ('TA7', 'MISSING', 'MISSING')"
	)
	add_gto(connection, exterior="TA7")
	plain = cast(Story, records.story("JA3AM84J3NY000004")).exterior  # a T87 car
	story = cast(Story, records.story(GTO))
	assert story.exterior.code == "TA7" and story.exterior.description == plain.description != "MISSING"
	alias = cast(CodePage, records.code_page("paint", "TA7"))
	assert alias.description == cast(CodePage, records.code_page("paint", "T87")).description
	assert records.paint_row("ZZ9") is None  # an unknown code with no alias stays undecoded
