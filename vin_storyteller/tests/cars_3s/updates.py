# SPDX-License-Identifier: AGPL-3.0-or-later
"""The 3S record's own data files, and the base's migrations with them as the folder to run."""

from pathlib import Path

from vin_storyteller import migrations
from vin_storyteller.dbapi import Connection

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def available(directory: Path = MIGRATIONS_DIR) -> list[Path]:
	return migrations.available(directory)


def migrate(connection: Connection, dialect: str, directory: Path = MIGRATIONS_DIR) -> list[str]:
	return migrations.migrate(connection, dialect, directory)
