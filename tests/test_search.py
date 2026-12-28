# SPDX-License-Identifier: AGPL-3.0-or-later
"""Car search on the stats page, against the real migrated SQLite database (conftest.py): full VINs, every
provenance, regions named as the charts name them."""

import sqlite3
from collections.abc import Generator
from contextlib import AbstractContextManager, contextmanager
from typing import cast

import pytest

from vin_storyteller.answer import SEARCH_TOO_BROAD, RecordsUnavailable, search_answer
from vin_storyteller.repository import ProductionRecords
from vin_storyteller.search import (
	UNREADABLE,
	InvalidSearch,
	MissingEntry,
	SearchQuery,
	missing_groups,
	parse_query,
)
from vin_storyteller.story import Story
from vin_storyteller.tests.cars_3s.platform import THREE_S
from vin_storyteller.tests.cars_3s.records import add_record
from vin_storyteller.tests.shapes import SearchBody, search_of


@pytest.fixture
def records(connection: sqlite3.Connection) -> ProductionRecords:
	return ProductionRecords(connection, THREE_S, "qmark")


def run(records: ProductionRecords, **params: str) -> SearchBody:
	@contextmanager
	def session():
		yield records

	return search_of(search_answer(params, THREE_S, session, (sqlite3.Error,)))


def test_a_refused_search_speaks_in_the_pages_own_words() -> None:
	for params, said in (
		({"q": "!"}, "VIN or code: type 2 to 17 letters and digits of a VIN, a chassis number or a code."),
		({"paint": "x"}, "Paint: type a code of 2 to 4 letters and digits."),
		({"from": "92"}, "From: choose a year, such as 1992."),
		({"model": "Eclipse"}, "Model: choose 3000GT, Stealth or GTO."),
		({"built_from": "March"}, UNREADABLE),
		({"sort": "x"}, UNREADABLE),
	):
		with pytest.raises(InvalidSearch) as refused:
			parse_query(params, THREE_S)
		assert str(refused.value) == said


def test_queries_parse_and_refuse_what_isnt_a_search() -> None:
	q = parse_query(
		{"q": " ja3am84j3ny ", "model": "3000GT,GTO", "from": "1992", "paint": "t87", "page": "2"},
		THREE_S,
	)
	assert q == SearchQuery(
		text="JA3AM84J3NY", models=("3000GT", "GTO"), year_from="1992", paint="T87", page=2
	)
	assert q.model_years() == ("92", "93", "94", "95", "96", "97", "98", "99", "00")
	for bad in ({"q": "<b>"}, {"from": "19x2"}, {"model": "Diamante"}, {"paint": "TOOLONG"}, {"page": "x"}):
		with pytest.raises(InvalidSearch):
			parse_query(bad, THREE_S)
	assert not parse_query({}, THREE_S).narrowed


def test_a_vin_fragment_finds_full_vins_with_their_region(records: ProductionRecords) -> None:
	body = run(records, q="NY00000")
	assert body["status"] == "found" and body["total"] == 6  # JA3…NY000001-5 and 000009 (1992)
	car = body["cars"][0]
	assert car["vin"] == "JA3AM84J3NY000001"  # never censored
	assert (car["model_year"], car["model"], car["paint"], car["interior"]) == (
		"1992",
		"3000GT",
		"T87",
		"12A",
	)
	assert car["region"] and car["market"] == "North America"
	assert car["provenance"] == "CAPS 1999"


def test_filters_combine_and_codes_match(records: ProductionRecords) -> None:
	assert run(records, paint="R25")["total"] == 3
	assert run(records, paint="R25", model="Stealth")["total"] == 2
	assert run(records, q="R25", model="Stealth", to="1992")["total"] == 2
	assert run(records, interior="99Z")["total"] == 1
	assert run(records, model="3000GT", **{"from": "1991", "to": "1991"})["total"] == 1
	assert run(records, market="Japan")["total"] == 0


def test_every_provenance_is_found_and_labelled(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	add_record(connection, "Z16A-0011452", "Mitsubishi recall 1153", "qmark")
	(car,) = run(records, q="Z16A-0011452")["cars"]
	assert car["provenance"] == "Mitsubishi recall 1153" and car["region"] == "Japan"


def test_paging(records: ProductionRecords, monkeypatch: pytest.MonkeyPatch) -> None:
	import vin_storyteller.repository as repository

	monkeypatch.setattr(repository, "PAGE_SIZE", 4)
	first = records.search_cars(SearchQuery(text="JA3", page=1))
	second = records.search_cars(SearchQuery(text="JA3", page=2))
	assert len(first[0]) == 4 and len(second[0]) == 3 and first[1] == second[1] == 7
	assert not {c.vin for c in first[0]} & {c.vin for c in second[0]}


def test_an_open_or_invalid_search_is_refused_and_errors_surface(records: ProductionRecords) -> None:
	assert run(records) == {"status": "invalid", "message": SEARCH_TOO_BROAD}
	assert run(records, q="!")["status"] == "invalid"

	def broken() -> AbstractContextManager[ProductionRecords]:
		raise sqlite3.OperationalError("down")

	with pytest.raises(RecordsUnavailable):
		search_answer({"q": "JA3"}, THREE_S, broken, (sqlite3.Error,))


def test_results_run_in_calendar_order(connection: sqlite3.Connection, records: ProductionRecords) -> None:
	connection.execute(
		"INSERT INTO Production (SerialNumber, VIN, Model, ModelCode, Classification, Equipment, Exterior, Interior, "
		"DateOfManufacture, ModelYear, Provenance) VALUES ('0600161', 'Z15A-0600161', 'G5', 'Z15A', 'MNPM', '004', "
		"'T87', '12A', '00013', '00', 'ASA Japan 2008')"
	)
	years = [c["model_year"] for c in run(records, paint="T87")["cars"]]
	assert years == sorted(years) and years[-1] == "2000"


# Known missing VIN ranges (migration 0011): shown red so owners can send their VIN tag.


def test_a_full_vin_inside_a_known_gap_comes_back_missing(records: ProductionRecords) -> None:
	body = run(
		records, q="JB3AN74K9SY008484"
	)  # a 1995 gap serial (found at a Copart auction, not yet loaded)
	assert body["cars"] == [] and body["missing_total"] == 1
	(gap,) = body["missing"]
	assert gap["vin"] == "JB3AN74K9SY008484" and gap["model_year"] == "1995" and gap["market"] == "us"
	assert "Stealth R/T Turbo" in gap["note"]
	assert run(records, q="JB3AN74K9MY008484")["missing_total"] == 0  # 1991 has that serial on record


def test_a_serial_alone_finds_its_gaps_and_filters_narrow_them(records: ProductionRecords) -> None:
	body = run(records, q="000600")
	assert {(g["model_year"], g["vin"]) for g in body["missing"]} >= {("1991", "J*3******MY000518-000704")}
	assert run(records, q="000600", model="GTO")["missing_total"] == 0
	assert run(records, q="000600", market="Japan")["missing_total"] == 0


def test_missing_only_lists_the_gaps_the_filters_cover(records: ProductionRecords) -> None:
	body = run(records, missing="1", **{"from": "1995", "to": "1995"})
	assert body["cars"] == [] and body["missing_total"] > 1000
	assert {g["model_year"] for g in body["missing"]} <= {"1995", ""}
	assert len(body["missing"]) <= 500
	australia = run(records, missing="1", market="Australia")
	assert australia["missing"] and {g["market"] for g in australia["missing"]} == {"au"}
	assert all(g["vin"].startswith("JMFJF5S24*J") for g in australia["missing"])
	assert run(records, missing="1", **{"from": "1997", "to": "1997"})["missing_total"] == 0


def searched(records: ProductionRecords, **params: str) -> SearchBody:
	"""A search's answer body, typed for the tests below."""

	@contextmanager
	def session() -> Generator[ProductionRecords]:
		yield records

	return search_of(search_answer(params, THREE_S, session, (sqlite3.Error,)))


def test_missing_only_sums_every_range_by_market_and_year_not_only_the_listed_ones(
	records: ProductionRecords,
) -> None:
	body = searched(records, missing="1")
	groups = body["missing_groups"]
	total = body["missing_total"]
	assert total > len(body["missing"])  # more ranges than one answer lists
	assert sum(int(g["ranges"]) for g in groups) == total
	assert body["missing_serials"] == sum(int(g["serials"]) for g in groups) >= total
	assert groups[0]["market"] == "us" and groups[-1]["market"] == "jp"
	assert {g["market"] for g in groups} == {"us", "au", "jp"}
	us_years = [str(g["model_year"]) for g in groups if g["market"] == "us"]
	assert us_years == sorted(us_years) and any(g["notes"] for g in groups)
	serial = searched(records, q="000600")  # a search, not "missing only": its ranges, no sums
	assert serial["missing"] and serial["missing_groups"] == [] and serial["missing_serials"] == 0


def test_missing_groups_sum_ranges_serials_and_notes_in_order() -> None:
	def entry(market: str, year: str, first: str, last: str, note: str = "") -> MissingEntry:
		return MissingEntry(market, year, f"X{first}-{last}", first, last, int(last) - int(first) + 1, note)

	groups = missing_groups(
		[
			entry("au", "", "000011", "000017"),
			entry("us", "1995", "008484", "008484", "a"),
			entry("au", "1994", "000001", "000001"),
			entry("us", "1991", "000100", "000109", "b"),
			entry("us", "1995", "009000", "009001", "a"),
			entry("us", "1995", "009100", "009100", "c"),
		]
	)
	assert [(g.market, g.model_year, g.ranges, g.serials, g.notes) for g in groups] == [
		("us", "1991", 1, 10, ("b",)),
		("us", "1995", 3, 4, ("a", "c")),
		("au", "1994", 1, 1, ()),
		("au", "", 1, 7, ()),
	]
	assert missing_groups([]) == ()


def test_an_australian_vin_in_a_gap_and_a_car_on_record_is_never_missing(records: ProductionRecords) -> None:
	assert run(records, q="JMFJF5S24NJ000004")["missing"][0]["market"] == "au"
	assert run(records, q="JA3AM84J3NY000001")["missing_total"] == 0


def test_a_japanese_chassis_number_in_a_gap_comes_back_missing_with_or_without_its_hyphen(
	records: ProductionRecords,
) -> None:
	for typed in ("Z16A-0000145", "Z16A0000145"):
		body = searched(records, q=typed)
		(gap,) = body["missing"]
		assert (gap["market"], gap["model_year"], gap["vin"], gap["count"]) == (
			"jp",
			"1991",
			"Z16A-0000145",
			1,
		)
	assert searched(records, q="Z16A-0000146")["missing_total"] == 0  # between two gaps, in no range
	assert searched(records, q="Z15A-0000145")["missing_total"] == 0  # another model's numbers


def test_a_japanese_chassis_number_on_record_is_never_missing(
	records: ProductionRecords, connection: sqlite3.Connection
) -> None:
	connection.execute(
		"INSERT INTO MissingRange (Market, ModelYear, VinPattern, FirstSerial, LastSerial, Note) "
		"VALUES ('jp', '91', 'Z16A-0', '000130', '000135', '')"
	)
	assert searched(records, q="Z16A-0000133")["missing_total"] == 1
	add_record(connection, "Z16A-0000133", "Mitsubishi recall 1153", "qmark")
	assert searched(records, q="Z16A0000133")["missing_total"] == 0  # on record now


def test_japanese_ranges_are_listed_for_japan_and_the_gto_only(records: ProductionRecords) -> None:
	japan = searched(records, missing="1", market="Japan")
	assert japan["missing"] and {g["market"] for g in japan["missing"]} == {"jp"}
	assert all(g["vin"].startswith(("Z16A-0", "Z15A-0")) for g in japan["missing"])
	assert {g["market"] for g in searched(records, missing="1", model="GTO")["missing_groups"]} == {"jp"}
	no_such_cars = searched(records, missing="1", model="GTO", market="Australia")
	assert no_such_cars["missing_total"] == 0
	assert "jp" not in {g["market"] for g in searched(records, missing="1", model="3000GT")["missing_groups"]}
	assert "jp" not in {
		g["market"] for g in searched(records, missing="1", market="Australia")["missing_groups"]
	}


# Sort, model line and build-period filters, breakdowns and CSV (card 391).


def test_sorting_and_order(records: ProductionRecords) -> None:
	cars = run(records, q="JA3", sort="vin", desc="1")["cars"]
	vins = [c["vin"] for c in cars]
	assert vins == sorted(vins, reverse=True)
	built = [c["built"] for c in run(records, q="JA3", sort="built")["cars"]]
	assert built == sorted(built, key=lambda b: ("1" if b[:2] < "50" else "0") + b)
	with pytest.raises(InvalidSearch):
		parse_query({"q": "JA3", "sort": "price"}, THREE_S)


def test_a_model_line_and_a_build_period_narrow_a_search(records: ProductionRecords) -> None:
	every = run(records, q="JA3")["cars"]
	line = every[0]["line_code"]
	assert line and all(c["line_code"] == line for c in run(records, line=line)["cars"])
	period = every[0]["built"]
	same = run(records, built=period)["cars"]
	assert same and all(c["built"] == period for c in same)
	month = run(records, built_from=period[:4], built_to=period[:4])["cars"]
	assert {c["vin"] for c in same} <= {c["vin"] for c in month}
	assert all(c["built"][:4] == period[:4] for c in month)
	for bad in ({"line": "VR4"}, {"built": "9213"}, {"built_from": "x"}):
		with pytest.raises(InvalidSearch):
			parse_query(bad, THREE_S)
	assert parse_query({"line": "vr"}, THREE_S).narrowed and parse_query({"built": "92031"}, THREE_S).narrowed


def test_a_build_range_runs_across_the_year_2000() -> None:
	from vin_storyteller.search import in_built_range

	assert in_built_range("00013", "9901", "0012")
	assert in_built_range("99121", "9901", "0012")
	assert not in_built_range("98121", "9901", "0012")
	assert in_built_range("92031", "", "")
	assert not in_built_range("", "9201", "")


def test_a_search_breaks_down_by_spec_with_shares(records: ProductionRecords) -> None:
	body = run(records, paint="R25")
	shares = body["breakdown"]
	assert set(shares) == {"paint", "interior", "option", "grade", "line", "model_year", "region"}
	for facet in shares.values():
		assert sum(s["count"] for s in facet) == body["total"]
		assert abs(sum(s["percent"] for s in facet) - 100) < 1
	(paint,) = shares["paint"]
	assert paint["code"] == "R25" and paint["count"] == 3


def test_a_breakdown_names_a_paints_other_code_after_the_paint(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	connection.execute("INSERT INTO PaintAlias (Code, PaintCode, Source) VALUES ('RA5', 'R25', 'x')")
	connection.execute("INSERT INTO PaintAlias (Code, PaintCode, Source) VALUES ('QA1', 'Q99', 'x')")
	names = records.breakdown_names()["paint"]
	assert names["RA5"] == names["R25"] != ""
	assert "QA1" not in names  # its paint code has no name either
	connection.execute(
		"INSERT INTO PaintName (ExteriorCode, Manufacturer, Description, Provenance) "
		"VALUES ('RA5', 'Mitsubishi', 'Its Own Red', 'x')"
	)
	assert records.breakdown_names()["paint"]["RA5"] == "Its Own Red"


def test_a_breakdown_gives_a_paint_the_name_of_the_only_maker_found(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	connection.execute("DELETE FROM PaintName WHERE ExteriorCode = 'R25'")
	for maker, name in (("Mitsubishi", "Monza Red"), ("Dodge", "Firestorm Red")):
		connection.execute(
			"INSERT INTO PaintName (ExteriorCode, Manufacturer, Description, Provenance) VALUES ('R25', ?, ?, 'x')",
			(maker, name),
		)

	def paint_of(**params: str) -> str:
		(paint,) = run(records, paint="R25", **params)["breakdown"]["paint"]
		return paint["name"]

	assert paint_of(model="Stealth") == "Firestorm Red"
	assert paint_of(model="3000GT") == "Monza Red"
	assert paint_of() == "Monza Red"  # cars of both makers: the platform's first maker names it, as before
	connection.execute("DELETE FROM PaintName WHERE ExteriorCode = 'R25' AND Manufacturer = 'Dodge'")
	assert paint_of(model="Stealth") == "Monza Red"  # Dodge has no name for it on record


def test_a_search_downloads_as_csv(records: ProductionRecords) -> None:
	from vin_storyteller.answer import search_csv
	from vin_storyteller.search import CSV_COLUMNS

	@contextmanager
	def session():
		yield records

	filename, text = search_csv({"paint": "R25"}, THREE_S, session, (sqlite3.Error,))
	lines = text.strip().split("\n")
	assert filename.endswith(".csv") and lines[0].split(",") == list(CSV_COLUMNS) and len(lines) == 4
	refused = cast("dict[str, object]", search_csv({}, THREE_S, session, (sqlite3.Error,)))
	assert refused["status"] == "invalid"


def test_a_storys_spec_twins_and_build_period_are_searches_that_agree_with_its_counts(
	records: ProductionRecords,
) -> None:
	"""The story links to these searches (card 391): their totals must be the story's own counts."""
	for vin in ("JA3AM84J3NY000001", "JA3AM84J3NY000004"):
		story = cast(Story, records.story(vin))
		year = story.model_year
		twins = run(
			records,
			line=story.line_code,
			paint=story.exterior.code,
			exact="1",
			interior=story.interior.code,
			option=story.equipment.code,
			**{"from": year, "to": year},
		)
		assert twins["total"] == story.among_identical.total
		assert vin in {c["vin"] for c in twins["cars"]}
		period = run(records, built=story.built_code, series=story.series)
		assert period["total"] == story.built_in_period
		assert all(c["built"] == story.built_code for c in period["cars"]) and vin in {
			c["vin"] for c in period["cars"]
		}
		month = run(records, built=story.built_code[:4], series=story.series)
		assert month["total"] == story.built_in_month


def test_an_exact_paint_search_leaves_out_the_paints_other_codes(records: ProductionRecords) -> None:
	assert parse_query({"paint": "W75", "exact": "1"}, THREE_S).exact_paint
	assert parse_query({"series": "JDM"}, THREE_S).series == "jdm"
	with pytest.raises(InvalidSearch):
		parse_query({"series": "mars"}, THREE_S)
	assert run(records, paint="R25", exact="1")["total"] <= run(records, paint="R25")["total"]


def test_no_two_searches_share_a_kept_answer() -> None:
	searches: list[dict[str, object]] = [
		{"q": "JA3"},
		{"q": "JA3", "market": ["one,two"]},
		{"q": "JA3", "market": ["one", "two"]},
		{"q": "JA3", "region": ["one", "two"]},
	]
	keys = [parse_query(search, THREE_S).key() for search in searches]
	assert len(set(keys)) == len(keys)
	assert parse_query({"q": "JA3", "market": "one,two"}, THREE_S).key() == keys[2]
