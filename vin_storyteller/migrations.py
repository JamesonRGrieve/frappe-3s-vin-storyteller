# SPDX-License-Identifier: AGPL-3.0-or-later
"""Versioned schema migrations for the production-record database.

Each `NNNN_name.sql` file runs once, in order, and is recorded in `SchemaMigration`. The shared tables come from
`sql/schema`, recorded as `shared/NNNN_name`; a platform's own files bring its data. They are plain SQL, and
`{autoincrement}` is the one dialect token (MariaDB needs AUTO_INCREMENT, SQLite's INTEGER PRIMARY KEY already is).
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING

from vin_storyteller.dbapi import Connection, Row

if TYPE_CHECKING:
	from vin_storyteller.platform import Platform

MIGRATIONS_DIR = Path(__file__).parent / "sql" / "migrations"
SCHEMA_DIR = Path(__file__).parent / "sql" / "schema"  # the tables every platform's record has
SHARED = "shared/"
ADMIN_USER_ENV = "VIN_STORYTELLER_DB_ADMIN_USER"
ADMIN_PASSWORD_ENV = "VIN_STORYTELLER_DB_ADMIN_PASSWORD"
DIALECT_TOKENS = {"mariadb": {"autoincrement": "AUTO_INCREMENT"}, "sqlite": {"autoincrement": ""}}
PARAMS = {"mariadb": "%s", "sqlite": "?"}
TRACKING_TABLE = (
	"CREATE TABLE IF NOT EXISTS SchemaMigration ("
	"Version VARCHAR(100) PRIMARY KEY, AppliedAt TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP)"
)


class MissingCredentials(Exception):
	"""The migration user's credentials are not in the environment."""


def admin_credentials(environ: Mapping[str, str]) -> tuple[str, str]:
	"""The (user, password) allowed to change the schema, read from the environment only (never argv)."""
	user, password = environ.get(ADMIN_USER_ENV), environ.get(ADMIN_PASSWORD_ENV)
	if not user or not password:
		raise MissingCredentials(f"Set {ADMIN_USER_ENV} and {ADMIN_PASSWORD_ENV} in the environment.")
	return user, password


def available(directory: Path = MIGRATIONS_DIR) -> list[Path]:
	return sorted(directory.glob("[0-9][0-9][0-9][0-9]_*.sql"))


def statements(sql: str, dialect: str) -> list[str]:
	"""The file's statements, dialect tokens filled, comments and blank statements dropped.

	Statements are split on every ';' and the file goes through str.format, so data in a migration must hold no
	';' or braces (0012 joins its option items with '|'). Tests run on SQLite, which ignores column widths: prove a
	data migration on strict MariaDB, as production runs it (0012 nearly shipped 4-character paint codes into the
	CHAR(3) Exterior column)."""
	body = "\n".join(
		line for line in sql.format(**DIALECT_TOKENS[dialect]).splitlines() if not line.startswith("--")
	)
	return [s.strip() for s in body.split(";") if s.strip()]


def _execute(connection: Connection, sql: str, params: tuple[object, ...] = ()) -> list[Row]:
	cursor = connection.cursor()
	try:
		cursor.execute(sql, params)
		return list(cursor.fetchall())
	finally:
		cursor.close()


def applied(connection: Connection) -> set[str]:
	_execute(connection, TRACKING_TABLE)
	return {row[0] for row in _execute(connection, "SELECT Version FROM SchemaMigration")}


def _record(connection: Connection, dialect: str, version: str) -> None:
	_execute(connection, f"INSERT INTO SchemaMigration (Version) VALUES ({PARAMS[dialect]})", (version,))
	connection.commit()


def migrate(
	connection: Connection, dialect: str, directory: Path = MIGRATIONS_DIR, prefix: str = ""
) -> list[str]:
	"""Apply every pending migration in order; returns the versions applied this run."""
	done = applied(connection)
	ran: list[str] = []
	for path in available(directory):
		version = f"{prefix}{path.stem}"
		if version in done:
			continue
		for statement in statements(path.read_text(), dialect):
			_execute(connection, statement)
		_record(connection, dialect, version)
		ran.append(version)
	return ran


def migrate_platform(connection: Connection, dialect: str, platform: Platform) -> list[str]:
	"""Bring a platform's record up to date: the shared tables, then the platform's own data.

	A platform older than the shared tables built them itself: its files run first, and the first shared file is
	recorded as done, not run."""
	if not platform.builds_shared_tables:
		shared = migrate(connection, dialect, SCHEMA_DIR, SHARED)
		return [*shared, *migrate(connection, dialect, platform.migrations)]
	ran = migrate(connection, dialect, platform.migrations)
	first = f"{SHARED}{available(SCHEMA_DIR)[0].stem}"
	if first not in applied(connection):
		_record(connection, dialect, first)
	return [*ran, *migrate(connection, dialect, SCHEMA_DIR, SHARED)]
