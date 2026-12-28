# SPDX-License-Identifier: AGPL-3.0-or-later
"""The shapes of the answers the app builds as `dict[str, object]`, as far as the tests read them.

Each TypedDict names the keys a test indexes (the answer carries more); `story_of` and the like are casts of
what the app's own functions build in one place."""

from collections.abc import Sequence
from typing import TypedDict, cast


class HistoryBody(TypedDict):
	kind: str


class RarityBody(TypedDict):
	scope: str
	tier: str
	tier_name: str
	description: str


class CodedBody(TypedDict):
	code: str
	description: str


class BreakdownBody(TypedDict):
	scope: str
	description: str
	by_model: list[dict[str, str | int]]


class StoryBody(TypedDict):
	vin: str
	vehicle_name: str
	provenance: str
	history: list[HistoryBody]
	rarities: list[RarityBody]
	rarest: str | None
	breakdowns: list[BreakdownBody]
	partial: bool
	exterior: CodedBody


def story_of(body: dict[str, object]) -> StoryBody:
	"""The story in a Story.as_dict() or in a found answer's body."""
	return cast("StoryBody", body.get("story", body))


def text_of(body: dict[str, object], key: str = "message") -> str:
	"""A string member of an answer."""
	return cast("str", body[key])


class RegionBody(TypedDict):
	name: str
	country: str
	note: str


class FacetBody(TypedDict):
	values: list[dict[str, str | int]]
	rows: list[list[int]]


class StatsBody(TypedDict):
	total: int
	years: list[str]
	models: list[str]
	regions: list[RegionBody]
	facets: dict[str, FacetBody]
	name_sources: dict[str, list[str]]


def stats_of(body: dict[str, object]) -> StatsBody:
	"""The stats in a found stats answer."""
	return cast("StatsBody", body["stats"])


def dimension_of(stats: StatsBody, dimension: str) -> Sequence[str | RegionBody]:
	"""A stats dimension's labels: years, models or regions."""
	return {"years": stats["years"], "models": stats["models"], "regions": stats["regions"]}[dimension]


class CarBody(TypedDict):
	vin: str
	model_year: str
	model: str
	paint: str
	interior: str
	region: str
	market: str
	provenance: str
	built: str
	line_code: str


class MissingBody(TypedDict):
	vin: str
	model_year: str
	market: str
	note: str
	count: int


class MissingGroupBody(TypedDict):
	market: str
	model_year: str
	ranges: int
	serials: int
	notes: list[str]


class ShareBody(TypedDict):
	code: str
	name: str
	count: int
	percent: float


class SearchBody(TypedDict):
	status: str
	total: int
	cars: list[CarBody]
	missing: list[MissingBody]
	missing_total: int
	missing_groups: list[MissingGroupBody]
	missing_serials: int
	breakdown: dict[str, list[ShareBody]]


def search_of(body: dict[str, object]) -> SearchBody:
	"""A search_answer body."""
	return cast("SearchBody", body)


class CodePageBody(TypedDict):
	kind: str
	code: str
	model_code: str
	description: str
	total: int
	by_year: tuple[dict[str, str | int], ...]
	pairings: tuple[dict[str, str | int], ...]


def page_of(body: dict[str, object]) -> CodePageBody:
	"""The page in a found code answer."""
	return cast("CodePageBody", body["page"])


def codes_of(body: dict[str, object]) -> list[dict[str, object]]:
	"""The codes in a found index answer."""
	return cast("list[dict[str, object]]", body["codes"])
