# SPDX-License-Identifier: AGPL-3.0-or-later
"""The edge paths the other suites leave out, module by module, against the real migrated SQLite database
(conftest.py) where a module reads it: keys that are chassis or frame numbers, checkouts with nothing to read,
searches that can match nothing, catalogue lists that name only group markers, and the small helpers' edges."""

import sqlite3
from contextlib import AbstractContextManager, contextmanager
from dataclasses import replace
from pathlib import Path
from typing import cast

import pytest

from vin_storyteller.answer import RecordsUnavailable, answer, share_story
from vin_storyteller.assets import git_commit
from vin_storyteller.platform import SearchedNumber
from vin_storyteller.repository import Car, ProductionRecords
from vin_storyteller.search import (
	BREAKDOWN_TOP,
	FoundCar,
	InvalidSearch,
	breakdown,
	parse_query,
)
from vin_storyteller.stats import Region, _month
from vin_storyteller.story import CodePage, Gap, InvalidVin, Story, check_digit
from vin_storyteller.tests.cars_3s.missing import missing_markets, searched_number
from vin_storyteller.tests.cars_3s.numbers import normalize_chassis, not_found_message
from vin_storyteller.tests.cars_3s.platform import THREE_S
from vin_storyteller.tests.cars_3s.records import Listed, RecordRefused, add_listed_record
from vin_storyteller.tests.cars_3s.regions import AUSTRALIA, _title, region_note, region_of
from vin_storyteller.tests.production_record import GTO, add_gto

VIN = "JA3AM84J3NY000004"  # production_record.py's main car under test


@pytest.fixture
def records(connection: sqlite3.Connection):
	return ProductionRecords(connection, THREE_S, "qmark")


def session_of(records: ProductionRecords):
	@contextmanager
	def session():
		yield records

	return session


def broken() -> AbstractContextManager[ProductionRecords]:
	raise sqlite3.OperationalError("down")


# answer.py


def test_a_share_takes_a_chassis_or_a_frame_number(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	add_gto(connection)
	shared = cast(Story, share_story(GTO.replace("-", " "), THREE_S, session_of(records), (sqlite3.Error,)))
	assert shared.vin == GTO
	# Not on record.
	assert share_story("DMN-Z16APY00001", THREE_S, session_of(records), (sqlite3.Error,)) is None


def test_a_chassis_number_on_an_unreadable_record_is_unavailable() -> None:
	with pytest.raises(RecordsUnavailable):
		answer(GTO, THREE_S, broken, (sqlite3.Error,))


# assets.py


def test_a_worktree_checkout_reads_its_commit_through_the_common_directory(tmp_path: Path) -> None:
	main = tmp_path / "main" / ".git"
	(main / "refs" / "heads").mkdir(parents=True)
	(main / "refs" / "heads" / "feature").write_text("abc123\n")
	worktree = main / "worktrees" / "wt"
	worktree.mkdir(parents=True)
	(worktree / "HEAD").write_text("ref: refs/heads/feature\n")
	(worktree / "commondir").write_text("../..\n")
	checkout = tmp_path / "wt"
	checkout.mkdir()
	(checkout / ".git").write_text(f"gitdir: {worktree}\n")
	assert git_commit(checkout) == "abc123"


def test_a_git_file_that_names_no_gitdir_has_no_commit(tmp_path: Path) -> None:
	(tmp_path / ".git").write_text("not a gitdir line\n")
	assert git_commit(tmp_path) is None


def test_a_branch_found_neither_loose_nor_packed_has_no_commit(tmp_path: Path) -> None:
	git = tmp_path / ".git"
	git.mkdir()
	(git / "HEAD").write_text("ref: refs/heads/main\n")
	assert git_commit(tmp_path) is None  # no loose ref and no packed-refs
	(git / "packed-refs").write_text("# pack-refs with: peeled\nabc123 refs/heads/other\n")
	assert git_commit(tmp_path) is None  # packed, but not this branch


# records.py


def test_a_listed_vin_needs_a_model_year_in_position_10(connection: sqlite3.Connection) -> None:
	listed = Listed("JMFJF5S24AJ000001", "Red", "WA", "https://example.com/listing")
	with pytest.raises(RecordRefused, match="position 10"):
		add_listed_record(connection, listed, "3SI listing", "3SI", "qmark")


# story.py


def test_a_chassis_number_that_isnt_one_is_refused() -> None:
	with pytest.raises(InvalidVin):
		normalize_chassis("Z17A-0011452")


def test_a_gap_with_no_neighbours_says_nothing() -> None:
	vin = VIN[:8] + check_digit(VIN) + VIN[9:]
	assert not_found_message(vin, Gap(None, None)) is None


# stats.py


def test_small_words_stay_small_inside_a_name() -> None:
	assert _title("BRITISH FORCES IN GERMANY") == "British Forces in Germany"
	assert _title("IN THE UK") == "In the UK"


def test_a_region_no_note_covers_has_none() -> None:
	assert region_note(Region("Elsewhere", "elsewhere")) == ""


def test_an_australian_car_is_built_for_australia() -> None:
	assert region_of("AU", "J", "") == Region(AUSTRALIA, AUSTRALIA, AUSTRALIA)


def test_a_build_month_that_isnt_one_has_no_calendar_month() -> None:
	assert _month("9203") == "1992-03"
	assert _month("9213") == "" and _month("92") == "" and _month("92AB") == ""


# search.py


def test_a_filter_takes_at_most_twenty_values() -> None:
	with pytest.raises(InvalidSearch, match="Region: choose at most 20 at once"):
		parse_query({"region": ",".join(f"Region {i}" for i in range(21))}, THREE_S)


def test_the_stealth_alone_has_no_australian_missing_ranges() -> None:
	assert missing_markets(parse_query({"model": "Stealth"}, THREE_S)) == ("us",)
	assert missing_markets(parse_query({"model": "3000GT,Stealth"}, THREE_S)) == ("au", "us")
	assert missing_markets(parse_query({"model": "GTO,Stealth"}, THREE_S)) == ("jp", "us")
	assert missing_markets(parse_query({}, THREE_S)) == ("au", "jp", "us")


def test_an_export_vin_names_no_missing_range() -> None:
	assert searched_number("JMAXXXXXXXXXXXXXX") is None


def test_a_japanese_chassis_number_names_its_model_and_serial() -> None:
	found = SearchedNumber("jp", "011338", key="Z16A-0011338", pattern="Z16A-0")
	assert searched_number("Z16A-0011338") == searched_number("Z16A0011338") == found
	found = SearchedNumber("jp", "300002", key="Z15A-0300002", pattern="Z15A-0")
	assert searched_number("Z15A0300002") == found
	assert searched_number("Z16A-1011338") is None  # the ranges hold numbers below a million
	vin = "JA3AM84J3NY000001"
	assert searched_number(vin) == SearchedNumber("us", "000001", key=vin, model_year="92")


def test_a_breakdown_names_its_top_values_and_sums_the_rest() -> None:
	cars = [
		FoundCar(
			f"JA3AM84J3NY{i:06}",
			"1992",
			"3000GT",
			"Mitsubishi 3000GT VR-4",
			"Z16A",
			"CLASS01",
			"XA1",
			f"P{i:02}",
			"12A",
			"92032",
			"M1",
			"California",
			"North America",
			"CAPS 1999",
		)
		for i in range(BREAKDOWN_TOP + 2)
	]
	paints = breakdown(cars, {})["paint"]
	assert len(paints) == BREAKDOWN_TOP + 1
	assert paints[-1] == {
		"code": "other",
		"name": "Other",
		"count": 2,
		"percent": round(100 * 2 / len(cars), 1),
	}


# repository.py


def test_a_list_of_group_markers_only_leaves_the_catalogue_entry(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	connection.execute(
		"INSERT INTO VehicleOption (VIN, Source, OptionCode, Features) VALUES (?, 'PartsSouq EU', 'XA1', ?)",
		(VIN, "KXX + QXX"),
	)
	car = cast(Car, records.car(VIN))
	assert records.option_contents(car, VIN) == (records.equipment_items(car), "")


def test_no_factory_features_without_a_build_date_or_grade(records: ProductionRecords) -> None:
	car = cast(Car, records.car(VIN))
	assert records.features(replace(car, built=""), ()) == ()
	assert records.features(replace(car, classification=""), ()) == ()


def test_an_option_whose_catalogue_entry_lists_no_items_still_fits(
	connection: sqlite3.Connection, records: ProductionRecords
) -> None:
	connection.execute(
		"INSERT INTO OptionContent (Source, ModelCode, OptionCode, Classification, ModelYear, StartDate, EndDate, "
		"Items) VALUES ('ASA USA 2007', 'Z16A', 'XA1', 'CLASS01', '92', '1991011', '1992123', '')"
	)
	page = cast(CodePage, records.code_page("option", "XA1", "Z16A"))
	assert page.fits and all(not fit.items for fit in page.fits)


def test_a_backwards_year_range_matches_nothing(records: ProductionRecords) -> None:
	query = parse_query({"q": "JA3AM84J3", "from": "1995", "to": "1993"}, THREE_S)
	assert records.matching_cars(query) == ([], False)
	query = parse_query({"missing": "1", "from": "1995", "to": "1993"}, THREE_S)
	assert records.missing_ranges(query) == ((), 0)


def test_a_build_range_within_one_century_is_narrowed_and_applied_exactly(records: ProductionRecords) -> None:
	query = parse_query({"q": "JA3AM84J3", "built_from": "9202", "built_to": "9203"}, THREE_S)
	cars, _ = records.matching_cars(query)
	vins = {car.vin for car in cars}
	assert {"JA3AM84J3NY000003", VIN, "JA3AM84J3NY000005"} <= vins  # built in March 1992
	assert "JA3AM84J3NY000001" not in vins and "JA3AM84J3MY000008" not in vins  # 1991 and 1990 builds
	query = parse_query({"q": "JA3AM84J3", "built_from": "9110", "built_to": "9202"}, THREE_S)
	cars, _ = records.matching_cars(query)
	assert cars == []


def test_a_build_range_across_2000_leaves_out_every_earlier_car(records: ProductionRecords) -> None:
	query = parse_query({"q": "JA3AM84J3", "built_from": "9912", "built_to": "0001"}, THREE_S)
	cars, _ = records.matching_cars(query)
	assert cars == []


def test_a_region_filter_leaves_out_cars_built_for_other_regions(records: ProductionRecords) -> None:
	assert records.matching_cars(parse_query({"q": "JA3AM84J3NY", "region": "Japan"}, THREE_S)) == ([], False)
