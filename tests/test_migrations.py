# SPDX-License-Identifier: AGPL-3.0-or-later
"""Schema migrations: parsing, ordering, recording, idempotence and the credential rule."""

import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest

from vin_storyteller.migrations import (
	ADMIN_PASSWORD_ENV,
	ADMIN_USER_ENV,
	MissingCredentials,
	admin_credentials,
	applied,
	migrate_platform,
	statements,
)
from vin_storyteller.tests.cars_3s.platform import THREE_S
from vin_storyteller.tests.cars_3s.updates import MIGRATIONS_DIR, available, migrate

SHIPPED = [
	"0001_indexes",
	"0002_provenance_and_history",
	"0003_stories_told",
	"0004_gto_models",
	"0005_factory_build_provenance",
	"0006_code_labels",
	"0007_export_models",
	"0008_option_code_index",
	"0009_factory_features",
	"0010_paint_aliases",
	"0011_new_records",
	"0012_catalogue_records",
	"0013_japan_missing_ranges",
	"0014_listed_australian_cars",
	"0015_label_provenance",
	"0016_export_paint_codes",
	"0017_paint_names",
	"0018_names_by_maker",
]

LATER_SHARED = ["shared/0002_production_summary", "shared/0003_story_indexes"]


def test_shipped_migrations_in_order() -> None:
	assert [p.stem for p in available()] == SHIPPED


def test_statements_fill_dialect_and_drop_comments() -> None:
	sql = "-- a comment\nCREATE TABLE T (ID INTEGER PRIMARY KEY {autoincrement});\n\n-- another\nSELECT 1;\n"
	assert statements(sql, "mariadb") == [
		"CREATE TABLE T (ID INTEGER PRIMARY KEY AUTO_INCREMENT)",
		"SELECT 1",
	]
	assert statements(sql, "sqlite") == ["CREATE TABLE T (ID INTEGER PRIMARY KEY )", "SELECT 1"]


def test_unknown_dialect_is_rejected() -> None:
	with pytest.raises(KeyError):
		statements("SELECT 1;", "postgres")


@pytest.mark.parametrize("path", available(), ids=lambda p: p.stem)
def test_every_shipped_migration_parses_for_mariadb(path: Path) -> None:
	parsed = statements(path.read_text(), "mariadb")
	assert parsed and all("{" not in s for s in parsed)


def test_fresh_dump_migrates_and_records(caps_connection: sqlite3.Connection) -> None:
	assert applied(caps_connection) == set()
	assert migrate(caps_connection, "sqlite") == SHIPPED
	assert applied(caps_connection) == set(SHIPPED)
	assert migrate(caps_connection, "sqlite") == []  # idempotent


def test_australian_ranges_hold_only_the_unlisted_serials(caps_connection: sqlite3.Connection) -> None:
	migrate(caps_connection, "sqlite")
	rows = caps_connection.execute(
		"SELECT FirstSerial, LastSerial FROM MissingRange WHERE Market = 'au' ORDER BY FirstSerial"
	).fetchall()
	serials = [n for first, last in rows for n in range(int(first), int(last) + 1)]
	# 0014: the 39 the 3swiki owners' registry lists are out; the 25 no listing gives stay.
	assert len(serials) == 25
	assert 2 not in serials and 110 not in serials
	assert serials[:3] == [4, 6, 8] and serials[-1] == 108


def test_every_name_says_where_it_comes_from(caps_connection: sqlite3.Connection) -> None:
	"""0015: a researched interior colour fills only a blank or MISSING name, with its evidence; a name already there
	stays as it is, and is never credited to a factory catalogue, which holds none."""
	caps_connection.executemany(
		"INSERT INTO Interior VALUES (?, ?)",
		[
			("14W", "MISSING"),
			("31H", ""),
			("01P", "MISSING"),
			("18T", "Tan Leather, Power Seats"),
			("77Q", ""),
		],
	)
	caps_connection.executemany(
		"INSERT INTO Exterior VALUES (?, ?, ?)",
		[("X94", "Lamp Black", "Jet Black"), ("W32", "MISSING", "Another White")],
	)
	caps_connection.execute("INSERT INTO Model VALUES ('VR', 'Mitsubishi', '3000GT', 'VR-4')")
	migrate(caps_connection, "sqlite")
	interiors = {
		code: (name, source, bool(basis))
		for code, name, source, basis in caps_connection.execute(
			"SELECT InteriorCode, Description, Provenance, Basis FROM Interior"
		)
	}
	assert interiors["14W"] == ("Gray", "Factory document", True)
	assert interiors["31H"][0] == "Charcoal" and interiors["31H"][2]
	assert interiors["01P"] == ("Black", "ASA Japan 2008", True)
	assert interiors["18T"] == ("Tan Leather, Power Seats", "Not recorded", False)
	assert interiors["14D"][1] == "ASA General 2008"  # carried by European cars, and new to the table
	assert interiors["77Q"] == ("", "", False)  # nothing known: still undecoded, and no source claimed
	paints = {
		code: sources
		for code, *sources in caps_connection.execute(
			"SELECT ExteriorCode, MitsubishiProvenance, DodgeProvenance FROM Exterior"
		)
	}
	assert paints["X94"] == ["Not recorded", "1994 Dodge Stealth brochure"]
	assert paints["W32"] == ["", "Not recorded"]  # the brochure prints another name for it
	models = dict(caps_connection.execute("SELECT ModelCode, Provenance FROM Model"))
	assert models["VR"] == "Michael Reid 2001 (from the VIN)" and models["G6"] == "ASA Japan 2008"
	assert "" not in models.values()


def test_existing_rows_are_named_for_the_1999_caps_build(caps_connection: sqlite3.Connection) -> None:
	"""The original export is NA9199, from CAPS PASEN/SHARYO dated 1999-09-16 (0002 then 0005)."""
	migrate(caps_connection, "sqlite")
	# Every row that was there before; 0012 adds the European cars under their own catalogue provenance.
	values = {row[0] for row in caps_connection.execute("SELECT Provenance FROM Production")}
	assert values == {"CAPS 1999", "PartsSouq EU"}
	assert (
		caps_connection.execute(
			"SELECT COUNT(*) FROM Production WHERE Provenance = 'PartsSouq EU' AND VIN NOT LIKE 'JM%'"
		).fetchone()[0]
		== 0
	)


def test_export_cars_take_their_paint_code_for_the_placeholder(connection: sqlite3.Connection) -> None:
	"""0016: ASA General writes ZZZ as the exterior code of 45 cars whose paint code is B34."""
	connection.executemany(
		"INSERT INTO Production (SerialNumber, VIN, Model, ModelCode, Classification, Equipment, Exterior, "
		"Interior, DateOfManufacture, ModelYear, Provenance) "
		"VALUES (?, ?, 'ER', 'Z16A', 'MJGFR6', 'T01', 'ZZZ', '87J', '97072', '98', ?)",
		[
			("Y000170", "JMAMJZ16AWY000170", "ASA General 2008"),
			("Y000999", "JMAMJZ16AWY000999", "owner"),
		],
	)
	connection.execute("DELETE FROM SchemaMigration WHERE Version = '0016_export_paint_codes'")
	assert migrate(connection, "sqlite") == ["0016_export_paint_codes"]
	query = "SELECT Exterior FROM Production WHERE VIN = ? AND Interior = '87J'"
	assert connection.execute(query, ("JMAMJZ16AWY000170",)).fetchone() == ("B34",)
	# Another source's own code stays.
	assert connection.execute(query, ("JMAMJZ16AWY000999",)).fetchone() == ("ZZZ",)


def test_new_rows_can_carry_other_provenance(caps_connection: sqlite3.Connection) -> None:
	migrate(caps_connection, "sqlite")
	caps_connection.execute(
		"INSERT INTO Production (SerialNumber, VIN, Model, ModelCode, Classification, Equipment, Exterior, "
		"Interior, DateOfManufacture, ModelYear, Provenance) "
		"VALUES ('00009999', 'JA3AM84J3NY099999', 'M1', 'Z16A', 'C', 'XA1', 'T87', '12A', '93011', '93', 'owner')"
	)
	row = caps_connection.execute(
		"SELECT Provenance FROM Production WHERE VIN = 'JA3AM84J3NY099999'"
	).fetchone()
	assert row == ("owner",)


def test_indexes_exist(caps_connection: sqlite3.Connection) -> None:
	migrate(caps_connection, "sqlite")
	names = {row[0] for row in caps_connection.execute("SELECT name FROM sqlite_master WHERE type = 'index'")}
	assert {
		"idx_production_vin",
		"idx_production_spec",
		"idx_history_vin",
		"idx_production_colours",
		"idx_production_interior",
		"idx_production_equipment",
	} <= names


def test_pending_only(tmp_path: Path, caps_connection: sqlite3.Connection) -> None:
	(tmp_path / "0001_a.sql").write_text("CREATE TABLE A (X INTEGER);")
	assert migrate(caps_connection, "sqlite", tmp_path) == ["0001_a"]
	(tmp_path / "0002_b.sql").write_text("CREATE TABLE B (X INTEGER);")
	(tmp_path / "notes.sql").write_text("this is not a migration")
	assert migrate(caps_connection, "sqlite", tmp_path) == ["0002_b"]


def columns(connection: sqlite3.Connection) -> dict[str, list[str]]:
	tables = [row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
	return {t: [row[1] for row in connection.execute(f"PRAGMA table_info({t})")] for t in tables}


def test_a_new_platforms_record_has_the_tables_3s_has(
	tmp_path: Path, caps_connection: sqlite3.Connection
) -> None:
	(tmp_path / "0001_cars.sql").write_text("INSERT INTO Model (ModelCode, Model) VALUES ('X', 'Example')")
	new = replace(THREE_S, migrations=tmp_path, builds_shared_tables=False)
	fresh = sqlite3.connect(":memory:")
	assert migrate_platform(fresh, "sqlite", new) == [
		"shared/0001_shared_tables",
		*LATER_SHARED,
		"0001_cars",
	]
	assert migrate_platform(fresh, "sqlite", new) == []
	assert migrate_platform(caps_connection, "sqlite", THREE_S) == [*SHIPPED, *LATER_SHARED]
	assert migrate_platform(caps_connection, "sqlite", THREE_S) == []
	assert "shared/0001_shared_tables" in applied(caps_connection)  # recorded, never run on 3S
	shared, ours = columns(fresh), columns(caps_connection)
	assert set(ours) - set(shared) == {"Exterior"}  # the two makers' names before PaintName
	assert {t: sorted(c) for t, c in shared.items()} == {t: sorted(ours[t]) for t in shared}
	fresh.close()


def test_every_name_the_two_columns_held_is_in_paint_name(caps_connection: sqlite3.Connection) -> None:
	migrate(caps_connection, "sqlite")
	found = caps_connection.execute(
		"SELECT ExteriorCode, Manufacturer, Description FROM PaintName ORDER BY ExteriorCode, Manufacturer"
	).fetchall()
	assert found == [
		("R25", "Mitsubishi", "Morocco Red"),
		("T87", "Dodge", "Bright Blue"),
		("T87", "Mitsubishi", "Fiji Blue"),
	]


def test_failing_migration_is_not_recorded(tmp_path: Path) -> None:
	connection = sqlite3.connect(":memory:")
	(tmp_path / "0001_ok.sql").write_text("CREATE TABLE A (X INTEGER);")
	(tmp_path / "0002_bad.sql").write_text("CREATE TABLE NOPE (;")
	with pytest.raises(sqlite3.OperationalError):
		migrate(connection, "sqlite", tmp_path)
	assert applied(connection) == {"0001_ok"}
	connection.close()


def test_migrations_dir_is_packaged() -> None:
	assert MIGRATIONS_DIR.is_dir()


class TestAdminCredentials:
	def test_reads_both(self) -> None:
		assert admin_credentials({ADMIN_USER_ENV: "u", ADMIN_PASSWORD_ENV: "p"}) == ("u", "p")

	@pytest.mark.parametrize(
		"environ",
		[{}, {ADMIN_USER_ENV: "u"}, {ADMIN_PASSWORD_ENV: "p"}, {ADMIN_USER_ENV: "", ADMIN_PASSWORD_ENV: "p"}],
	)
	def test_missing_is_an_error_naming_the_variables(self, environ: dict[str, str]) -> None:
		with pytest.raises(MissingCredentials, match=ADMIN_USER_ENV):
			admin_credentials(environ)


def test_existing_stories_told_is_kept(caps_connection: sqlite3.Connection) -> None:
	"""The CAPS-era database already has StoriesTold with years of history: 0003 leaves it untouched."""
	caps_connection.execute(
		"CREATE TABLE StoriesTold (ID INTEGER PRIMARY KEY, VIN VARCHAR(17) NOT NULL, Name VARCHAR(100) NOT NULL, "
		"DateHour DATETIME NOT NULL, Time DATETIME NOT NULL)"
	)
	caps_connection.execute(
		"INSERT INTO StoriesTold (VIN, Name, DateHour, Time) "
		"VALUES ('JA3AN74K8RY020181', 'Jay Kim', '2026-04-01 23:00:00', '2026-04-01 23:13:46')"
	)
	migrate(caps_connection, "sqlite")
	assert caps_connection.execute("SELECT Name FROM StoriesTold").fetchall() == [("Jay Kim",)]


def test_jdm_gtos_take_the_us_model_year_of_their_build_date(connection: sqlite3.Connection) -> None:
	"""Operator 2026-11-13: a JDM GTO has no model year of its own, so it takes the US model year whose production
	window its build date falls in (the newer one where windows overlap, June changeovers continued past 1999)."""
	starts = dict(connection.execute("SELECT ModelYear, FirstBuilt FROM ModelYearStart").fetchall())
	us = {y: s for y, s in starts.items() if y != "00"}
	assert us and starts["00"] == "99061"
	year, first = sorted(us.items(), key=lambda kv: kv[1])[
		-1
	]  # the latest US model year on record and its start
	before = f"{first[:4]}{int(first[4]) - 1}" if first[4] > "1" else None
	gtos = [
		("Z16A-0090001", first),
		("Z16A-0090002", "99061"),
		("Z16A-0090003", "00081"),
		("Z16A-0090004", "99053"),
	]
	if before:
		gtos.append(("Z16A-0090005", before))
	for chassis, built in gtos:
		connection.execute(
			"INSERT INTO Production (SerialNumber, VIN, Model, ModelCode, Classification, Equipment, Exterior, Interior, "
			"DateOfManufacture, ModelYear, Provenance) VALUES (?, ?, 'G6', 'Z16A', 'MNGF', '', '', '', ?, ?, "
			"'ASA Japan 2008')",
			(chassis[-7:], chassis, built, built[:2]),  # loaded with the calendar year, as ASA's year was
		)
	sql = (MIGRATIONS_DIR / "0011_new_records.sql").read_text()
	update = [s for s in statements(sql, "sqlite") if s.startswith("UPDATE Production SET ModelYear")]
	assert len(update) == 1
	connection.execute(update[0])
	got = dict(
		connection.execute("SELECT VIN, ModelYear FROM Production WHERE VIN LIKE 'Z16A-009%'").fetchall()
	)
	assert got["Z16A-0090001"] == year  # built on its year's first build: that year
	assert got["Z16A-0090002"] == "00" and got["Z16A-0090003"] == "00"  # June 1999 on: 2000
	latest_before = max((y for y, s in us.items() if s <= "99053"), key=lambda y: us[y])
	assert got["Z16A-0090004"] == latest_before  # May 1999: the US model year then running
	if before:
		assert got["Z16A-0090005"] == max((y for y, s in us.items() if s <= before), key=lambda y: us[y])
	# US cars keep their own model years.
	assert (
		connection.execute(
			"SELECT COUNT(*) FROM Production WHERE Provenance = 'CAPS 1999' AND ModelYear NOT IN ("
			+ ", ".join(f"'{y}'" for y in us)
			+ ")"
		).fetchone()[0]
		== 0
	)


def test_paint_names_fill_only_what_the_record_leaves_blank(connection: sqlite3.Connection) -> None:
	"""0017: a paint named on the colour chart gets that name and its source; a name already there stays."""
	connection.execute("DELETE FROM Exterior WHERE ExteriorCode IN ('H28', 'W20')")
	connection.executemany(
		"INSERT INTO Exterior (ExteriorCode, MitsubishiDescription, DodgeDescription) VALUES (?, ?, ?)",
		[("H28", "MISSING", "Dark Silver Metallic"), ("W20", "MISSING", "Ice White")],
	)
	connection.execute(
		"INSERT INTO Interior (InteriorCode, Description, Basis) VALUES "
		"('Q1Q', 'Tan', '1 factory document(s): a sticker'), ('Q2Q', 'Tan', '2 factory document(s): two')"
	)
	connection.execute("DELETE FROM SchemaMigration WHERE Version = '0017_paint_names'")
	assert migrate(connection, "sqlite") == ["0017_paint_names"]
	names = "SELECT MitsubishiDescription, MitsubishiProvenance, DodgeDescription FROM Exterior WHERE ExteriorCode = ?"
	assert connection.execute(names, ("H28",)).fetchone() == (
		"Gentile Silver Metallic",
		"PaintScratch",
		"Dark Silver Metallic",
	)
	assert connection.execute(names, ("W20",)).fetchone()[2] == "Ice White"
	found = connection.execute("SELECT Basis FROM Interior WHERE InteriorCode IN ('Q1Q', 'Q2Q') ORDER BY 1")
	assert [basis for (basis,) in found] == ["1 factory document: a sticker", "2 factory documents: two"]


def test_the_story_indexes_go_on_where_a_run_was_cut_off(connection: sqlite3.Connection) -> None:
	made = "SELECT name FROM sqlite_master WHERE type = 'index' AND name LIKE 'idx_production%' ORDER BY name"
	every = connection.execute(made).fetchall()
	connection.execute("DROP INDEX idx_production_colour_run")
	connection.execute("DELETE FROM SchemaMigration WHERE Version = 'shared/0003_story_indexes'")
	assert migrate_platform(connection, "sqlite", THREE_S) == ["shared/0003_story_indexes"]
	assert connection.execute(made).fetchall() == every
