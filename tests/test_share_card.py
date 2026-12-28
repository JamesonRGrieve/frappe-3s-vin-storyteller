# SPDX-License-Identifier: AGPL-3.0-or-later
"""The share card's every drawing path (card 391), from the real migrated SQLite database (conftest.py): a partial
story with nothing recorded, codes the record doesn't name, each badge style, leather and cloth interiors, one-
and two-column option lists, and the text helpers' edges."""

import io
import sqlite3
from dataclasses import replace
from typing import cast

import pytest
from PIL import Image, ImageDraw

from vin_storyteller import share
from vin_storyteller.repository import ProductionRecords
from vin_storyteller.share import HEIGHT, WIDTH, card_text, interior_look, render_card
from vin_storyteller.story import MISSING, Coded, Position, Story, check_digit
from vin_storyteller.tests.cars_3s.platform import THREE_S
from vin_storyteller.tests.cars_3s.records import add_record

GAP_SERIAL = "JA3AM84J3NY000008"
GAP_VIN = (
	GAP_SERIAL[:8] + check_digit(GAP_SERIAL) + GAP_SERIAL[9:]
)  # 1992, between the run's serials 000007 and 000009


def drawn(png: bytes) -> tuple[int, int]:
	image = Image.open(io.BytesIO(png))
	assert image.format == "PNG"
	return image.size


@pytest.fixture
def records(connection: sqlite3.Connection) -> ProductionRecords:
	return ProductionRecords(connection, THREE_S, "qmark")


@pytest.fixture
def partial(connection: sqlite3.Connection, records: ProductionRecords) -> Story:
	"""A car the export is missing, added from a price label: no build, codes or places on record."""
	add_record(connection, GAP_VIN, "Price label", "qmark")
	return cast(Story, records.story(GAP_VIN))


def test_a_partial_story_has_no_places_or_badge_and_says_what_isnt_recorded(partial: Story) -> None:
	text = card_text(partial)
	assert (text.built, text.position, text.positions, text.rarity, text.tier) == ("", "", (), "", None)
	assert (text.paint, text.interior) == ("Not on record", "Not on record")
	assert "Paint:" not in text.description and "Interior:" not in text.description
	assert drawn(render_card(partial, THREE_S, None)) == (WIDTH, HEIGHT)


def test_a_partial_storys_options_fill_one_column_then_two_with_a_count_of_the_rest(partial: Story) -> None:
	few = replace(partial, equipment_items=(Coded("K03", "LEATHER SEAT & ROOM TRIM"), Coded("J50", MISSING)))
	assert card_text(few).options == ("LEATHER SEAT & ROOM TRIM", "Item J50")
	# One column: every item fits on a line.
	assert drawn(render_card(few, THREE_S, "#4F8EBF")) == (WIDTH, HEIGHT)
	long = "A FACTORY OPTION ITEM WHOSE CATALOGUE TEXT RUNS FAR PAST WHAT ONE COLUMN OF THE CARD CAN HOLD"
	many = replace(partial, equipment_items=tuple(Coded(f"X{i:02}", f"{long} {i}") for i in range(40)))
	assert drawn(render_card(many, THREE_S, "#4F8EBF")) == (WIDTH, HEIGHT)  # two columns, wrapped, '+N more'
	wrapped = replace(partial, equipment_items=tuple(Coded(f"X{i:02}", f"{long} {i}") for i in range(3)))
	assert drawn(render_card(wrapped, THREE_S, "#4F8EBF")) == (WIDTH, HEIGHT)  # two columns, all of it shown


def test_a_code_the_record_doesnt_name_is_described_by_its_hint_or_its_code(
	records: ProductionRecords,
) -> None:
	# an interior code (99Z) with no description on record
	story = cast(Story, records.story("1B3XC64B7NS000007"))
	assert story.interior.code == "99Z"
	assert "Interior: Red leather (99Z)." in card_text(story, "Red leather").description
	assert "Interior: code 99Z." in card_text(story).description


@pytest.mark.parametrize("total", [1, 2])
def test_the_rarest_badges_are_iridescent(records: ProductionRecords, total: int) -> None:
	story = cast(Story, records.story("JA3AM84J3NY000001"))
	rare = replace(story, among_identical=Position(1, total))
	assert card_text(rare).tier == ("one_of_one" if total == 1 else "one_of_two")
	card = render_card(rare, THREE_S, "#4F8EBF", "Red leather", ("#7E1F24", "leather"))
	assert drawn(card) == (WIDTH, HEIGHT)


@pytest.mark.parametrize(
	("description", "material"), [("Grey leather", "leather"), ("Blue velour", "cloth"), ("Grey", "unknown")]
)
def test_the_interior_material_comes_from_its_description_first(
	records: ProductionRecords, description: str, material: str
) -> None:
	story = cast(Story, records.story("JA3AM84J3NY000001"))
	named = replace(story, interior=Coded(story.interior.code, description))
	assert interior_look({"interior": {}}, named) == (None, material)


def test_a_cloth_interior_is_drawn_woven(records: ProductionRecords) -> None:
	story = cast(Story, records.story("JA3AM84J3NY000001"))
	card = render_card(story, THREE_S, "#4F8EBF", "Blue cloth", ("#33415C", "cloth"))
	assert drawn(card) == (WIDTH, HEIGHT)


def test_a_colour_that_isnt_hex_draws_as_no_colour(records: ProductionRecords) -> None:
	assert share._hex("#12345G") is None and share._hex("#123") is None and share._hex(None) is None
	assert share._hex("#4f8ebf") == (79, 142, 191)
	story = cast(Story, records.story("JA3AM84J3NY000001"))
	assert drawn(render_card(story, THREE_S, "#ZZZZZZ", "", ("#QQQQQQ", "leather"))) == (WIDTH, HEIGHT)


def test_text_too_wide_is_cut_with_an_ellipsis() -> None:
	draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
	font = share._font("Barlow-Medium.ttf", 20)
	assert share._ellipsis(draw, "short", font, 500) == "short"
	cut = share._ellipsis(draw, "a line far too long for the width it is given", font, 120)
	assert cut.endswith("…") and draw.textlength(cut, font=font) <= 120
	assert share._ellipsis(draw, "wide", font, 0) == "…"
