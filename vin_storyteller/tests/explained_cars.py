# SPDX-License-Identifier: AGPL-3.0-or-later
"""The made-up Ferrant Loop: no list of its cars exists, so its commission number is explained. FL1234O is prefix, serial
and what was fitted, FL1234E is an engine's number."""

import re
from dataclasses import replace

from vin_storyteller.explain import Explains, LabelField, Part, ReadNumber
from vin_storyteller.platform import NumberKind
from vin_storyteller.tests.cars_3s.platform import THREE_S

NUMBER = re.compile(r"^(?P<prefix>FL|FX)(?P<serial>[0-9]{1,5})(?P<suffix>[A-Z]{0,2})$")
SUFFIXES = {"L": "Left-hand drive", "O": "Overdrive"}
LAST_OF_THE_FIRST_YEAR = 4999


def parse(raw: str | None) -> str | None:
	text = re.sub(r"[\s-]", "", raw or "").upper()
	return text if NUMBER.match(text) else None


def read(number: str) -> ReadNumber:
	found = NUMBER.match(number)
	assert found
	prefix, serial, suffix = found["prefix"], int(found["serial"]), found["suffix"]
	if suffix == "E":
		return ReadNumber(
			number, not_a_car="That is an engine's number. The car's own is on the bulkhead plate."
		)
	return ReadNumber(
		display=f"{prefix} {serial} {suffix}".strip(),
		parts=(
			Part("Series", prefix, "Loop" if prefix == "FL" else "", "Parts book"),
			*(Part("Fitted", letter, SUFFIXES.get(letter, "")) for letter in suffix),
		),
		prefix=prefix,
		serial=serial,
		model_year="1961" if serial <= LAST_OF_THE_FIRST_YEAR else "1964",
		applies_to=prefix,
	)


def same_generation(source_year: str, year: str) -> bool:
	return (source_year < "1963") == (year < "1963")


LOOP = replace(
	THREE_S,
	numbers=(NumberKind(parse, lambda _number, _gap: "Not on record."),),
	factory_sources=(),
	explains=Explains(
		read,
		same_generation,
		fields=(LabelField("paint", "Paint code"),),
		not_said="The number doesn't say the trim: look at the plate.",
	),
)
RANGES = (
	("FL", 1, 4999, "Loop", "1961", "1960-10", "1961-09", "", "", 0, "Works ledger", "confirmed"),
	(
		"FL",
		1000,
		1999,
		"Loop",
		"1961",
		"1961",
		"",
		"First with the wide wheels",
		"The ledger has more",
		1,
		"Club register",
		"reported",
	),
	("FL", 5000, 5999, "", "", "", "", "The plant moved", "", 0, "Works ledger", "confirmed"),
)
MEANINGS = (
	("paint", "19", "Old white", "1961", "", "", "", "Paint card", "confirmed"),
	("paint", "19", "Cream", "1962", "1962", "", "Old white", "Dealer list", "confirmed"),
	("paint", "19", "Signal red", "1964", "1965", "", "", "Paint card", "confirmed"),
	("paint", "19", "Seen on one car", "", "", "", "", "Letter", "unconfirmed"),
	("paint", "20", "Slate", "1961", "", "FX", "", "Paint card", "confirmed"),
)
FILL = (
	(
		"NumberRange (Prefix, FirstSerial, LastSerial, Model, ModelYear, BuiltFrom, BuiltTo, WhatChanged, "
		"Disagreement, Approximate, Source, Status)",
		RANGES,
	),
	(
		"CodeMeaning (Field, Code, Meaning, FirstYear, LastYear, AppliesTo, Correction, Source, Status)",
		MEANINGS,
	),
)
