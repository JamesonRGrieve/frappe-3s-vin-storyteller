# SPDX-License-Identifier: AGPL-3.0-or-later
"""The swatches' code tables: paint code -> published colour and finish, interior code -> leather or cloth.

Pure logic, no Frappe. Builds `public/data/swatches.json` (served as
/assets/vin_storyteller/data/swatches.json and read by `public/js/swatch.js`) from the extracted code lists
(`paint_codes.tsv`, `interior_codes.tsv`) and the researched colour values (`paint_hex.tsv`):

    python -m vin_storyteller.swatches PAINT_CODES PAINT_HEX INTERIOR_CODES OUT_JSON [PAINT_ALIASES [INTERIOR_COLOURS
        [INTERIOR_SAMPLED [INTERIOR_MATERIALS]]]]

Rules (operator, 2026-10-27):
- Only 3000GTs, Stealths and GTOs: a code used only by the record's other Nagoya-built cars (the deleted
  Diamantes) is left out, and the `other_nagoya` column is otherwise ignored. EXT / INT are the record's
  "not recorded" placeholders, not codes.
- A paint colour is a published value with its source URL, or it is missing; never a guess. Where Mitsubishi
  and Dodge publish different values for one code, both ship (`hex`, `dodge_hex`) and a Dodge Stealth is drawn
  in Dodge's (operator: by the car's brand).
- A code with no published value or name may be `derived` from evidence that names its colour (operator: derive
  from the colour name): the same paint on another grade (BA4 = B34 on the R/T), or a colour word in the
  catalogue (W9X, the white/black patrol-car GTOs), or, where no official value exists, sampled from listing photos
  of cars whose VIN gives the code (`sampled: true`; operator 2026-10-27). It carries `approximate: true` and the
  derivation.
- Interior colour (`interior_colours.tsv`): a colour word per code, from a factory document (window sticker, equipment
  list or build record of a car with the code), named (a recorded description), from listings
  (the sellers' words for cars whose VIN gives the code), from the catalogue (the colour of the trim parts specific
  to the code), or from the US trim letter; drawn as a representative shade for the word, never a factory value.
- Interior samples (`interior_sampled.tsv`): the colour measured from listing photos of cars whose VIN gives the
  code, with the number of cars; where one exists it is drawn instead of the word's shade (operator 2026-10-27:
  sampled everywhere a sample exists). Except (operator 2026-11-23: evidence over a thin sample) where the sample
  comes from fewer than 3 cars and a document, recorded name, the catalogue or agreeing sellers give a colour whose
  shade it misses by more than Delta E 20: the sample is set aside (`sample_set_aside`) and the word's shade is drawn.
- Interior material: an explicit description wins; then, for GTOs, Mitsubishi's leather option K03 on the
  car; then, as evidence rather than a rule, the code's suffix letter when the decided codes sharing it
  agree. Each decision records how it was made.
- Paint aliases (`paint_aliases.tsv`): CAPS writes some early paints in an "A" form (RA8, WA5, TA7 ...) where
  Mitsubishi's ASA USA gives the same cars the plain paint code (R38, W75, T87 ...). An alias with no published
  value of its own takes its paint code's published value, and says so.
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import defaultdict
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import TypedDict, cast

MODELS = ("3000GT", "Stealth", "GTO")
PLACEHOLDERS = frozenset({"EXT", "INT"})
UNKNOWN_NAMES = frozenset({"", "MISSING"})
HEX = re.compile(r"^#[0-9A-F]{6}$")
SAFE_URL = re.compile(r"^https?://[^\s<>\"']+$", re.IGNORECASE)
FINISHES = frozenset({"solid", "metallic", "pearl"})
# A suffix letter is evidence for a material only when this share of the decided cars carrying it agree.
LETTER_AGREEMENT = 0.9

# One code's entry in swatches.json: a mix of text, numbers, flags and lists, keyed by field name.
Entry = dict[str, object]


class Decision(TypedDict):
	"""How an interior's material was decided."""

	material: str
	confidence: str
	basis: str


def read_tsv(path: str | Path) -> list[dict[str, str]]:
	with open(path, newline="", encoding="utf-8") as handle:
		return [dict(row) for row in csv.DictReader(handle, delimiter="\t")]


def _count(row: Mapping[str, str], column: str) -> int:
	value = (row.get(column) or "").strip()
	return int(value) if value else 0


def model_counts(row: Mapping[str, str]) -> dict[str, int]:
	return {model: _count(row, model) for model in MODELS}


def in_scope(row: Mapping[str, str]) -> bool:
	"""A real code used by at least one 3000GT, Stealth or GTO."""
	code = (row.get("code") or "").strip().upper()
	return bool(code) and code not in PLACEHOLDERS and sum(model_counts(row).values()) > 0


def known(name: str | None) -> str:
	name = (name or "").strip()
	return "" if name in UNKNOWN_NAMES else name


def finish_from_name(name: str) -> str:
	"""pearl (Mitsubishi's "Mica", anyone's "Pearl"), metallic, solid; "" when there is no name."""
	if not name:
		return ""
	if re.search(r"\b(pearl|mica)\b", name, re.IGNORECASE):
		return "pearl"
	if re.search(r"\bmetallic\b", name, re.IGNORECASE):
		return "metallic"
	return "solid"


def normalize_hex(value: str | None) -> str:
	"""'#rrggbb' / 'rrggbb' -> '#RRGGBB'; anything else -> ''."""
	text = (value or "").strip().upper()
	if text and not text.startswith("#"):
		text = f"#{text}"
	return text if HEX.match(text) else ""


def _usage(row: Mapping[str, str]) -> Entry:
	counts = model_counts(row)
	return {
		"models": [model for model in MODELS if counts[model]],
		"model_years": [y for y in (row.get("model_years") or "").split(",") if y],
	}


def paint_table(
	code_rows: Iterable[Mapping[str, str]], hex_rows: Iterable[Mapping[str, str]]
) -> dict[str, Entry]:
	"""code -> name, Dodge name, finish, hex (published or ""), flake_hex, source, status, notes, usage."""
	researched = {(row.get("code") or "").strip().upper(): row for row in hex_rows}
	table: dict[str, Entry] = {}
	for row in code_rows:
		if not in_scope(row):
			continue
		code = row["code"].strip().upper()
		found = researched.get(code, {})
		mitsubishi = known(row.get("mitsubishi_name")) or known(found.get("mitsubishi_name"))
		# A Dodge name cited from Dodge's own literature (`dodge_name_source`) wins over the record's.
		cited_dodge = known(found.get("dodge_name")) if (found.get("dodge_name_source") or "").strip() else ""
		dodge = cited_dodge or known(row.get("dodge_name")) or known(found.get("dodge_name"))
		name = mitsubishi or dodge
		finish = finish_from_name(name) or (found.get("finish") or "").strip().lower()
		base = normalize_hex(found.get("base_hex"))
		flake = normalize_hex(found.get("flake_hex"))
		source = (found.get("source_url") or "").strip()
		sourced = bool(base) and bool(SAFE_URL.match(source))
		derivation = (found.get("derivation") or "").strip()
		dodge_hex = normalize_hex(found.get("dodge_hex"))
		dodge_source = (found.get("dodge_source_url") or "").strip()
		has_dodge = sourced and bool(dodge_hex) and bool(SAFE_URL.match(dodge_source))
		table[code] = {
			"name": name,
			"mitsubishi_name": mitsubishi,
			"dodge_name": dodge,
			"finish": finish if finish in FINISHES else "",
			"hex": base if sourced else "",
			"flake_hex": flake if sourced else "",
			"source": source if sourced else "",
			"status": ("derived" if derivation else "sourced") if sourced else "missing",
			"notes": (found.get("notes") or "").strip(),
			**_usage(row),
		}
		if cited_dodge:
			table[code]["dodge_name_source"] = found["dodge_name_source"].strip()
		if has_dodge:
			table[code].update(dodge_hex=dodge_hex, dodge_source=dodge_source)
		if sourced and derivation:
			table[code].update(approximate=True, derivation=derivation)
			if (found.get("status") or "").strip() == "sampled":
				table[code]["sampled"] = True  # measured from listing photos of cars with this code
	return table


def _material_from_description(description: str) -> str:
	if re.search(r"\bleather\b", description, re.IGNORECASE):
		return "leather"
	if re.search(r"\b(cloth|fabric|velour|tricot)\b", description, re.IGNORECASE):
		return "cloth"
	return ""


MATERIAL_SOURCES = frozenset({"document", "listings", "options"})


def interior_materials(rows: Iterable[Mapping[str, str]]) -> dict[str, Decision]:
	"""code -> leather or cloth from a car's factory document, its sellers' agreeing words or its cars' own option lists
	(interior_materials.tsv). Lists count only where all of them name leather: leather can be standard and unlisted."""
	materials: dict[str, Decision] = {}
	for row in rows:
		code = (row.get("code") or "").strip().upper()
		material = (row.get("material") or "").strip().lower()
		source = (row.get("source") or "").strip().lower()
		if code and material in ("leather", "cloth") and source in MATERIAL_SOURCES:
			materials[code] = {
				"material": material,
				"confidence": "decided",
				"basis": (row.get("basis") or "").strip(),
			}
	return materials


def decide_material(row: Mapping[str, str], cited: Mapping[str, Decision] | None = None) -> Decision | None:
	"""The material from the code's own evidence (description, a car's factory document or its sellers' agreeing words,
	US leather-seat items, then GTO K03), or None."""
	description = known(row.get("description"))
	material = _material_from_description(description)
	if material:
		return {"material": material, "confidence": "decided", "basis": f'description "{description}"'}
	code = (row.get("code") or "").strip().upper()
	if cited and code in cited:
		return cited[code].copy()
	# US Mitsubishi 3000GTs: ASA USA's option items say when a car has leather seats (K03, K67 ...). Only "every car
	# with this code has one" is evidence: leather standard on a grade needs no option item, so its absence is not
	# evidence of cloth.
	us_leather = _count(row, "us_with_leather_seat_item")
	if us_leather and not _count(row, "us_without_leather_seat_item"):
		return {
			"material": "leather",
			"confidence": "decided",
			"basis": f"ASA USA leather-seat option item (K03 / K67) on all {us_leather:,} US 3000GTs with this code",
		}
	with_k03 = _count(row, "gto_with_leather_option_K03")
	without_k03 = _count(row, "gto_without_K03")
	if with_k03 and not without_k03:
		return {
			"material": "leather",
			"confidence": "decided",
			"basis": f"ASA option K03 (leather seat & room trim) on all {with_k03:,} GTOs with this code",
		}
	if without_k03 and not with_k03:
		return {
			"material": "cloth",
			"confidence": "decided",
			"basis": f"ASA option K03 (leather seat & room trim) on none of the {without_k03:,} GTOs with this code",
		}
	return None


def evidence_cars(row: Mapping[str, str], decision: Decision) -> int:
	"""How many cars a decision was observed on: every car for a description, the GTOs for K03."""
	if decision["basis"].startswith("description"):
		return sum(model_counts(row).values())
	if decision["basis"].startswith("ASA USA"):
		return _count(row, "us_with_leather_seat_item")
	return _count(row, "gto_with_leather_option_K03") + _count(row, "gto_without_K03")


def _suffix(code: str) -> str:
	return code[-1:] if code[-1:].isalpha() else ""


def letter_evidence(decided: Mapping[str, tuple[Decision, int]]) -> dict[str, Entry]:
	"""Per suffix letter: evidence cars by material among the decided codes, and the codes behind them."""
	evidence: dict[str, Entry] = defaultdict(
		lambda: {"leather": 0, "cloth": 0, "codes": {"leather": [], "cloth": []}}
	)
	for code, (decision, cars) in sorted(decided.items()):
		letter = _suffix(code)
		if letter:
			counts = cast("dict[str, int]", evidence[letter])
			counts[decision["material"]] += cars
			codes = cast("dict[str, list[str]]", evidence[letter]["codes"])
			codes[decision["material"]].append(code)
	return dict(evidence)


def infer_from_letter(code: str, evidence: Mapping[str, Entry]) -> Decision:
	letter = _suffix(code)
	seen = evidence.get(letter)
	if not seen:
		return {
			"material": "unknown",
			"confidence": "",
			"basis": f"no decided code ends in {letter or 'this'}",
		}
	counts = cast("dict[str, int]", seen)
	codes = cast("dict[str, list[str]]", seen["codes"])
	total = counts["leather"] + counts["cloth"]
	for material, other in (("leather", "cloth"), ("cloth", "leather")):
		if total and counts[material] / total >= LETTER_AGREEMENT:
			against = f"; against: {', '.join(codes[other])}" if codes[other] else ""
			return {
				"material": material,
				"confidence": "inferred",
				"basis": (
					f"suffix letter {letter}: {counts[material]:,} of {total:,} decided cars ending {letter} are "
					f"{material} ({', '.join(codes[material])}){against}"
				),
			}
	return {
		"material": "unknown",
		"confidence": "",
		"basis": (
			f"suffix letter {letter} is mixed: leather {counts['leather']:,} cars "
			f"({', '.join(codes['leather'])}), cloth {counts['cloth']:,} ({', '.join(codes['cloth'])})"
		),
	}


COLOUR_CONFIDENCES = frozenset({"document", "named", "listings", "catalogue", "letter"})


def interior_colours(rows: Iterable[Mapping[str, str]]) -> dict[str, dict[str, str]]:
	"""code -> colour word, how it was found (named | catalogue | letter) and the evidence."""
	colours: dict[str, dict[str, str]] = {}
	for row in rows:
		code = (row.get("code") or "").strip().upper()
		word = (row.get("colour") or "").strip()
		confidence = (row.get("confidence") or "").strip().lower()
		if code and word and confidence in COLOUR_CONFIDENCES:
			colours[code] = {
				"colour": word,
				"colour_confidence": confidence,
				"colour_basis": (row.get("basis") or "").strip(),
			}
	return colours


def interior_samples(rows: Iterable[Mapping[str, str]]) -> dict[str, dict[str, str | int]]:
	"""code -> the colour measured from listing photos of cars with this code, and how many cars it came from."""
	samples: dict[str, dict[str, str | int]] = {}
	for row in rows:
		code = (row.get("code") or "").strip().upper()
		value = normalize_hex(row.get("hex"))
		cars = int((row.get("cars") or "0").strip() or 0)
		if code and value and cars > 0:
			samples[code] = {"sampled_hex": value, "sampled_cars": cars}
	return samples


THIN_SAMPLE_CARS = (
	3  # a sample from fewer cars is unreliable (3S Hub SOP, Paint and Interior Colours from Listing Photos)
)
SAMPLE_MISS_DELTA_E = 20
EVIDENCED_COLOURS = frozenset({"document", "named", "catalogue", "listings"})  # not the trim-letter inference


def word_tone(word: str) -> str:
	"""The representative shade the page draws for a colour word: the first tone whose word it contains (as
	swatch-core.js interiorTone does)."""
	text = (word or "").lower()
	for tone, value in INTERIOR_TONES:
		if re.search(rf"\b{tone}\b", text):
			return value
	return ""


def delta_e(first: str, second: str) -> float:
	"""CIE76 colour difference between two #RRGGBB values (D65)."""

	def lab(value: str) -> tuple[float, float, float]:
		def linear(c: float) -> float:
			return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

		r, g, b = (linear(int(value[i : i + 2], 16) / 255) for i in (1, 3, 5))
		x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
		y = 0.2126 * r + 0.7152 * g + 0.0722 * b
		z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883

		def f(t: float) -> float:
			return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116

		fx, fy, fz = f(x), f(y), f(z)
		return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)

	(l1, a1, b1), (l2, a2, b2) = lab(first), lab(second)
	return ((l1 - l2) ** 2 + (a1 - a2) ** 2 + (b1 - b2) ** 2) ** 0.5


def weigh_sample(colour: Mapping[str, str], sample: Mapping[str, str | int]) -> Entry:
	"""The sample as shipped: set aside when it is thin and misses an evidenced colour's shade (operator 2026-11-23)."""
	if not sample:
		return {}
	tone = word_tone(colour.get("colour", ""))
	sampled_hex = cast("str", sample["sampled_hex"])
	sampled_cars = cast("int", sample["sampled_cars"])
	thin = sampled_cars < THIN_SAMPLE_CARS
	if thin and tone and colour.get("colour_confidence") in EVIDENCED_COLOURS:
		miss = delta_e(sampled_hex, tone)
		if miss > SAMPLE_MISS_DELTA_E:
			return {
				"sample_set_aside": {
					"hex": sampled_hex,
					"cars": sampled_cars,
					"reason": f"sampled from {sampled_cars} car(s); misses the {colour['colour_confidence']} "
					f"colour {colour['colour']!r} by Delta E {miss:.0f}",
				}
			}
	return dict(sample)


def interior_table(
	rows: Iterable[Mapping[str, str]],
	colour_rows: Iterable[Mapping[str, str]] = (),
	sample_rows: Iterable[Mapping[str, str]] = (),
	material_rows: Iterable[Mapping[str, str]] = (),
) -> dict[str, Entry]:
	"""code -> description, material (leather | cloth | unknown), confidence, basis, colour word, usage."""
	rows = [row for row in rows if in_scope(row)]
	cited = interior_materials(material_rows)
	colours = interior_colours(colour_rows)
	samples = interior_samples(sample_rows)
	decided: dict[str, tuple[Decision, int]] = {}
	for row in rows:
		decision = decide_material(row, cited)
		if decision:
			decided[row["code"].strip().upper()] = (decision, evidence_cars(row, decision))
	# The suffix-letter rule learns only from descriptions and the GTO K03 evidence: US leather-seat items decide their
	# own codes, but leather is option-driven there, so letting them vote would flip unrelated codes (a Stealth
	# base/ES "D" interior, which ASA USA doesn't cover, would turn leather).
	# The same goes for single cars' documents and sellers' words: per-car, option-driven evidence.
	evidence = letter_evidence(
		{c: d for c, d in decided.items() if not d[0]["basis"].startswith("ASA USA") and d[0] != cited.get(c)}
	)
	table: dict[str, Entry] = {}
	for row in rows:
		code = row["code"].strip().upper()
		decision = decided[code][0] if code in decided else infer_from_letter(code, evidence)
		table[code] = {
			"description": known(row.get("description")),
			**decision,
			**colours.get(code, {}),
			**weigh_sample(colours.get(code, {}), samples.get(code, {})),
			**_usage(row),
		}
	return table


# The 1993 Stealth R/T-grade codes of B34 and H28: in CAPS 1999 every BA4/HA8 car is an R/T or R/T Turbo and every
# B34/H28 car a base or ES, built in the same months. Same paint and name; each keeps its own colour value.
GRADE_VARIANTS = ({"caps_code": "BA4", "paint_code": "B34"}, {"caps_code": "HA8", "paint_code": "H28"})
NAME_FIELDS = ("name", "mitsubishi_name", "dodge_name")


def apply_aliases(paint: dict[str, Entry], alias_rows: Iterable[Mapping[str, str]]) -> dict[str, Entry]:
	"""One paint, two codes: CAPS's "A" form (TA7, the R/T, R/T Turbo and VR-4 grades' code for T87) takes its paint
	code's names, and its published value when it has none; the paint code lists its other codes (`also_codes`) so a
	page can show each paint once."""
	for row in [*alias_rows, *GRADE_VARIANTS]:
		code = (row.get("caps_code") or "").strip().upper()
		target = (row.get("paint_code") or "").strip().upper()
		entry, source = paint.get(code), paint.get(target)
		if not entry or not source:
			continue
		entry["same_paint_as"] = target
		also_codes = cast("list[str]", source.setdefault("also_codes", []))
		if code not in also_codes:
			source["also_codes"] = sorted([*also_codes, code])
		# Same paint, same names: the paint code's (cited) names replace whatever the record held for the alias.
		for field in NAME_FIELDS:
			entry[field] = source.get(field) or entry.get(field, "")
		if source.get("dodge_name_source"):
			entry["dodge_name_source"] = source["dodge_name_source"]
		if entry["status"] == "missing" and source["hex"]:  # a published, derived or sampled colour alike
			entry.update(
				hex=source["hex"],
				flake_hex=source["flake_hex"],
				source=source["source"],
				status=source["status"],
			)
			for flag in ("approximate", "derivation", "sampled"):
				if flag in source:
					entry[flag] = source[flag]
			if "dodge_hex" in source:
				entry.update(dodge_hex=source["dodge_hex"], dodge_source=source["dodge_source"])
			entry["finish"] = entry["finish"] or source["finish"]
			entry["notes"] = (
				f"Same paint as {target}: Mitsubishi's ASA USA gives the same cars both codes; colour from {target}'s "
				f"published value. {entry['notes']}"
			).strip()
	return paint


# Representative tones for the colour word in an interior description: generic shades for the word, not factory trim
# values (no published trim colours exist in the record), so captions say "representative shade". The one table both
# the animated swatches (swatch-core.js, from swatches.json) and the share card (share.py) draw an interior from.
INTERIOR_TONES = (
	("charcoal", "#3A3B3E"),
	("black", "#1E1F21"),
	("gray", "#6E7074"),
	("grey", "#6E7074"),
	("tan", "#B08A62"),
	("beige", "#C8B596"),
	("ivory", "#E2D9C3"),
	("white", "#DAD7CF"),
	("red", "#7E1F24"),
	("blue", "#2E3F63"),
	("brown", "#5B4130"),
)


def build(
	paint_codes: str | Path,
	paint_hex: str | Path,
	interior_codes: str | Path,
	paint_aliases: str | Path | None = None,
	interior_colour_rows: str | Path | None = None,
	interior_sample_rows: str | Path | None = None,
	interior_material_rows: str | Path | None = None,
) -> dict[str, object]:
	paint = paint_table(read_tsv(paint_codes), read_tsv(paint_hex))
	if paint_aliases:
		apply_aliases(paint, read_tsv(paint_aliases))
	return {
		"version": 1,
		"about": (
			"Paint: published colour values with their source URL (Mitsubishi's, and Dodge's where it differs), "
			"approximate values derived from named evidence, or missing (shown as 'colour not on file'). "
			"Interior: leather or cloth, and a colour word, each with its basis. 3000GT, Stealth and GTO codes only."
		),
		"paint": paint,
		"interior_tones": [list(tone) for tone in INTERIOR_TONES],
		"interior": interior_table(
			read_tsv(interior_codes),
			read_tsv(interior_colour_rows) if interior_colour_rows else (),
			read_tsv(interior_sample_rows) if interior_sample_rows else (),
			read_tsv(interior_material_rows) if interior_material_rows else (),
		),
	}


def main(argv: list[str]) -> int:
	if len(argv) not in (4, 5, 6, 7, 8):
		print(__doc__, file=sys.stderr)
		return 2
	data = build(*argv[:3], *argv[4:8])
	Path(argv[3]).write_text(
		json.dumps(data, indent="\t", sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
	)
	return 0


if __name__ == "__main__":
	raise SystemExit(main(sys.argv[1:]))
