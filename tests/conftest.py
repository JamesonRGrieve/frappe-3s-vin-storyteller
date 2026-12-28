# SPDX-License-Identifier: AGPL-3.0-or-later
"""A real SQLite database shaped like the CAPS dump of 3s_production, seeded with a small production run
(vin_storyteller.tests.production_record, which the site tests load into MariaDB).

`caps_connection` is the dump as loaded (no migrations yet); `connection` is that plus every migration and a
few history records, as the live database is once deployed.
"""

import sqlite3
from collections.abc import Generator

import pytest

from vin_storyteller.migrations import migrate_platform
from vin_storyteller.repository import ProductionRecords
from vin_storyteller.tests.cars_3s.platform import THREE_S
from vin_storyteller.tests.production_record import add_history, load_caps


@pytest.fixture
def caps_connection() -> Generator[sqlite3.Connection]:
	connection = sqlite3.connect(":memory:")
	load_caps(connection, "sqlite")
	yield connection
	connection.close()


@pytest.fixture
def connection(caps_connection: sqlite3.Connection) -> sqlite3.Connection:
	migrate_platform(
		caps_connection, "sqlite", THREE_S
	)  # after the CAPS rows, exactly as on the live database
	add_history(caps_connection, "sqlite")
	return caps_connection


@pytest.fixture
def records(connection: sqlite3.Connection) -> ProductionRecords:
	return ProductionRecords(connection, THREE_S, paramstyle="qmark")
