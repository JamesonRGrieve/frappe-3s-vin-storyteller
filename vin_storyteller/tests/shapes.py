# SPDX-License-Identifier: AGPL-3.0-or-later
"""The shapes of the answers the app builds as `dict[str, object]`, as far as the tests read them.

Each TypedDict names the keys a test indexes (the answer carries more); `story_of` and the like are casts of
what the app's own functions build in one place."""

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


class StoryBody(TypedDict):
	vin: str
	vehicle_name: str
	provenance: str
	history: list[HistoryBody]
	rarities: list[RarityBody]
	rarest: str | None
	partial: bool
	exterior: CodedBody


def story_of(body: dict[str, object]) -> StoryBody:
	"""The story in a Story.as_dict() or in a found answer's body."""
	return cast("StoryBody", body.get("story", body))


def text_of(body: dict[str, object], key: str = "message") -> str:
	"""A string member of an answer."""
	return cast("str", body[key])
