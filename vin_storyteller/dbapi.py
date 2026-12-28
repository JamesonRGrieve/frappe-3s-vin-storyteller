# SPDX-License-Identifier: AGPL-3.0-or-later
"""The part of a DB-API 2 connection the production record uses, as types: PyMySQL's in production, SQLite's in the
tests. Only what the code calls is named, so either driver's connection satisfies it as it is."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any, Protocol

Row = tuple[Any, ...]


class Cursor(Protocol):
	def execute(self, sql: str, params: Sequence[object] = ..., /) -> object: ...

	def executemany(self, sql: str, params: Iterable[Sequence[object]], /) -> object: ...

	def fetchall(self) -> Sequence[Row]: ...

	def fetchone(self) -> Row | None: ...

	def close(self) -> None: ...


class Connection(Protocol):
	def cursor(self) -> Cursor: ...

	def commit(self) -> None: ...
