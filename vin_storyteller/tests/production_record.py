# SPDX-License-Identifier: AGPL-3.0-or-later
"""A small production run shaped like the CAPS dump of 3s_production, loadable into SQLite (the pure suite's
conftest.py) or MariaDB (the site tests, as production runs it).

`load_caps` creates the dump's tables and rows as loaded, before any migration; `add_history` adds a few
VehicleHistory rows, which exist only once migration 0002 has run.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from typing import TYPE_CHECKING

from vin_storyteller.migrations import PARAMS, statements
from vin_storyteller.story import MISSING
from vin_storyteller.tests.cars_3s.numbers import ASA_JAPAN

if TYPE_CHECKING:
	from pymysql.connections import Connection as MySQLConnection

# `{autoincrement}` as in the migrations: MariaDB needs AUTO_INCREMENT, SQLite's INTEGER PRIMARY KEY already is.
SCHEMA = """
CREATE TABLE Production (
	ID INTEGER PRIMARY KEY {autoincrement}, SerialNumber CHAR(8) NOT NULL, VIN CHAR(17) NOT NULL,
	Model CHAR(2) NOT NULL, ModelCode CHAR(4) NOT NULL, Classification CHAR(7) NOT NULL, Equipment CHAR(3) NOT NULL,
	Exterior CHAR(3) NOT NULL, Interior CHAR(3) NOT NULL, DateOfManufacture CHAR(5) NOT NULL,
	ModelYear CHAR(2) NOT NULL
);
CREATE TABLE Model (ModelCode CHAR(2) PRIMARY KEY, Manufacturer VARCHAR(10), Model VARCHAR(7), Trim VARCHAR(20));
CREATE TABLE Exterior (ExteriorCode CHAR(3) PRIMARY KEY, MitsubishiDescription VARCHAR(30) NOT NULL,
	DodgeDescription VARCHAR(30) NOT NULL);
CREATE TABLE Interior (InteriorCode CHAR(3) PRIMARY KEY, Description VARCHAR(30) NOT NULL);
CREATE TABLE Equipment (EquipmentCode CHAR(3) PRIMARY KEY, Description VARCHAR(100) NOT NULL);
"""

MODELS = [("M1", "Mitsubishi", "3000GT", "VR-4"), ("D1", "Dodge", "Stealth", "R/T Turbo")]
EXTERIORS = [("T87", "Fiji Blue", "Bright Blue"), ("R25", "Morocco Red", MISSING)]
INTERIORS = [("12A", "Grey")]
EQUIPMENT = [("XA1", "Leather")]

# (serial, vin, model, model code, equipment, exterior, interior, built YYMMP, model year)
CARS = [
	("00004500", "JA3AM84J3NY000001", "M1", "Z16A", "XA1", "T87", "12A", "91092", "92"),  # first of MY92
	("00004510", "JA3AM84J3NY000002", "M1", "Z16A", "XA1", "T87", "12A", "91093", "92"),
	("00004520", "JA3AM84J3NY000003", "M1", "Z16A", "XA1", "R25", "12A", "92031", "92"),  # one of one
	(
		"00004530",
		"JA3AM84J3NY000004",
		"M1",
		"Z16A",
		"XA1",
		"T87",
		"12A",
		"92032",
		"92",
	),  # main car under test
	("00004540", "JA3AM84J3NY000005", "M1", "Z16A", "XA1", "T87", "12A", "92032", "92"),
	("00004505", "1B3XC64B7NS000006", "D1", "Z16D", "XA1", "R25", "12A", "91101", "92"),
	("00004535", "1B3XC64B7NS000007", "D1", "Z16D", "XA1", "R25", "99Z", "92032", "92"),  # unknown interior
	("00001000", "JA3AM84J3MY000008", "M1", "Z16A", "XA1", "T87", "12A", "90101", "91"),  # other model year
	("00004550", "JA3AM84J3NY000009", "ZZ", "Z16X", "QQQ", "XXX", "12A", "92033", "92"),  # unknown codes
]

# (vin, type, title, url, date, source, provenance)
HISTORY = [
	("JA3AM84J3NY000004", "photo", "Owner photos", "https://example.com/photos", None, "owner", "owner"),
	(
		"JA3AM84J3NY000004",
		"auction",
		"Sold at auction",
		"https://example.com/lot/1",
		"2021-05-01",
		"BaT",
		"op",
	),
	("JA3AM84J3NY000004", "sale", "Private sale", "javascript:alert(1)", "2015-02-03", None, "op"),
]


def _insert(
	connection: sqlite3.Connection | MySQLConnection,
	dialect: str,
	sql: str,
	rows: Sequence[tuple[object, ...]],
) -> None:
	cursor = connection.cursor()
	try:
		cursor.executemany(sql.replace("?", PARAMS[dialect]), rows)
	finally:
		cursor.close()


def load_caps(connection: sqlite3.Connection | MySQLConnection, dialect: str) -> None:
	"""The CAPS dump's tables and rows, as loaded and before any migration."""
	cursor = connection.cursor()
	try:
		for statement in statements(SCHEMA, dialect):
			cursor.execute(statement)
	finally:
		cursor.close()
	_insert(connection, dialect, "INSERT INTO Model VALUES (?, ?, ?, ?)", MODELS)
	_insert(connection, dialect, "INSERT INTO Exterior VALUES (?, ?, ?)", EXTERIORS)
	_insert(connection, dialect, "INSERT INTO Interior VALUES (?, ?)", INTERIORS)
	_insert(connection, dialect, "INSERT INTO Equipment VALUES (?, ?)", EQUIPMENT)
	_insert(
		connection,
		dialect,
		"INSERT INTO Production (SerialNumber, VIN, Model, ModelCode, Classification, Equipment, Exterior, "
		"Interior, DateOfManufacture, ModelYear) VALUES (?, ?, ?, ?, 'CLASS01', ?, ?, ?, ?, ?)",
		CARS,
	)
	connection.commit()


def add_history(connection: sqlite3.Connection | MySQLConnection, dialect: str) -> None:
	"""A few post-factory records for the main car under test (VehicleHistory comes with migration 0002)."""
	_insert(
		connection,
		dialect,
		"INSERT INTO VehicleHistory (VIN, RecordType, Title, URL, RecordDate, Source, Provenance) "
		"VALUES (?, ?, ?, ?, ?, ?, ?)",
		HISTORY,
	)
	connection.commit()


# The pure suite's SQLite helpers for the factory-record tests (test_factory_records, test_code_pages).
# A JDM GTO from the ASA Japan catalogue, sharing the 1992 fixture cars' colour (T87) and interior (12A).
GTO = "Z16A-0014160"


def add_gto(
	connection: sqlite3.Connection,
	chassis: str = GTO,
	serial: str = "0014160",
	built: str = "92032",
	year: str = "92",
	exterior: str = "T87",
	option: str = "302",
) -> None:
	connection.execute(
		"INSERT INTO Production (SerialNumber, VIN, Model, ModelCode, Classification, Equipment, Exterior, Interior, "
		"DateOfManufacture, ModelYear, Provenance) VALUES (?, ?, 'G6', 'Z16A', 'MNGF', ?, ?, '12A', ?, ?, ?)",
		(serial, chassis, option, exterior, built, year, ASA_JAPAN),
	)


def labels(connection: sqlite3.Connection) -> None:
	connection.executemany(
		"INSERT INTO ClassificationLabel (Source, ModelCode, Classification, Language, Description, Destination) "
		"VALUES (?, ?, ?, 'en', ?, ?)",
		[
			("ASA Japan 2008", "Z16A", "MNGF", "GTO TWIN-TURBO,5FM/T", ""),
			("CAPS 2004", "Z16A", "MJGFL7M", "ULTIMATE LINE,6FM/T", "CAL53H"),
		],
	)
	connection.execute(
		"INSERT INTO OptionContent (Source, ModelCode, OptionCode, Classification, ModelYear, StartDate, EndDate, "
		"Items) VALUES ('ASA Japan 2008', 'Z16A', '302', 'MNGF', '92', '1992011', '1992093', 'K03,J50,ZZ1')"
	)
	connection.executemany(
		"INSERT INTO OptionItem (Source, ItemCode, Language, Description) VALUES ('ASA Japan 2008', ?, 'en', ?)",
		[("K03", "LEATHER SEAT & ROOM TRIM"), ("J50", "CD AUTO CHANGER")],
	)
