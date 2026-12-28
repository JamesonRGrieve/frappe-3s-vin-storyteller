# SPDX-License-Identifier: AGPL-3.0-or-later
"""The made-up cars' production record: the same cars every time, as many as asked for, written in batches so that a
record of millions can be made to time the pages with. No Frappe, so the pure suite loads it into SQLite."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from itertools import batched
from random import Random

from vin_storyteller.dbapi import Connection
from vin_storyteller.example.platform import CATALOGUE, EXPORT_MODEL, FACTORY, PREFIXES, UNKNOWN_CODE
from vin_storyteller.migrations import PARAMS
from vin_storyteller.story import MISSING, check_digit

CARS = 2400
BATCH = 5000
SEED = 1901
MODEL_YEARS = ("01", "02", "03", "04")
SKIPPED = range(200, 212)  # the serials of model year 2002 that the record lost
SKIPPED_YEAR = "02"

# Model key: (maker, model, trim, chassis model code, share of the cars)
MODELS = {
	"N1": ("Norvane", "Tarn", "Touring", "NT10", 34),
	"N2": ("Norvane", "Tarn", "Sport", "NT20", 21),
	"N3": ("Norvane", "Tarn", "Sport Quattrel", "NT24", 7),
	"C1": ("Castrelle", "Quill", "Touring", "CQ10", 22),
	"C2": ("Castrelle", "Quill", "Grand Touring", "CQ20", 10),
	EXPORT_MODEL: ("Norvane", "Tarn", "Sport Export", "NT28", 6),
}
# Grade codes: engine, body, gearbox and, as the 4th character, the country (1 Canada, 2 USA).
GEARBOXES = {"M": "5-SPEED MANUAL", "A": "4-SPEED AUTOMATIC"}
ENGINES = {"NT10": "2.0", "NT20": "2.6", "NT24": "2.6 AWD", "CQ10": "2.0", "CQ20": "2.6", "NT28": "2.6"}
COUNTRIES = {"1": "CAN", "2": "USA"}
# Paint code: (Norvane's name, Castrelle's name, share)
PAINTS = {
	"B12": ("Fjord Blue Mica", "Harbour Blue Pearl", 18),
	"R07": ("Rowan Red", "Rowan Red", 15),
	"W30": ("Birch White Pearl", "Linen White Pearl", 16),
	"K01": ("Coal Black", "Coal Black", 20),
	"S44": ("Slate Silver Metallic", "Pewter Metallic", 22),
	"G19": ("Moss Green Metallic", "Moss Green Metallic", 6),
	"Y02": ("Gorse Yellow", "", 1),
	"X90": (MISSING, "", 1),
}
INTERIORS = {
	"10C": ("Charcoal cloth", 46),
	"10L": ("Black leather", 30),
	"20L": ("Tan leather", 14),
	"30C": ("Grey cloth", 9),
	"99X": (MISSING, 1),
}
ITEMS = {
	"P01": "POWER WINDOWS AND LOCKS",
	"P02": "SUNROOF",
	"P03": "HEATED SEATS",
	"P04": "TOWING PACKAGE",
	"P05": "CD CHANGER",
	"M01": "NORWAY SPEC",
	"M02": "JAPAN SPEC",
}
OPTIONS = {"A10": ("P01",), "A20": ("P01", "P02"), "A30": ("P01", "P02", "P03", "P05"), "A40": ("P01", "P04")}
EXPORT_OPTIONS = {"E10": ("P01", "M01"), "E20": ("P01", "P05", "M02")}

Values = tuple[object, ...]


def serial_of(number: int) -> str:
	return f"{number:06d}"


def vin_of(model: str, year: str, serial: str) -> str:
	"""A made-up car's 17 characters, its check digit included."""
	prefix = next(code for code, maker in PREFIXES.items() if maker == MODELS[model][0])
	unchecked = f"{prefix}{model}TA10{year[1]}Z{serial}"
	return f"{unchecked[:8]}{check_digit(unchecked)}{unchecked[9:]}"


def _pick(random: Random, shares: Sequence[tuple[str, int]]) -> str:
	codes, weights = zip(*shares, strict=True)
	return random.choices(codes, weights)[0]


def _built(year: str, place: float) -> str:
	"""The 'YYMMP' build period of a car this far (0 to 1) into its model year, which runs from August to July."""
	period = min(int(place * 36), 35)
	month = 7 + period // 3
	calendar = 2000 + int(year) - 1 + month // 12
	return f"{calendar % 100:02d}{month % 12 + 1:02d}{period % 3 + 1}"


def cars(count: int = CARS) -> Iterator[Values]:
	"""The rows of Production, in the order they left the line. The same count gives the same cars."""
	random = Random(SEED)
	paints = [(code, share) for code, (_first, _second, share) in PAINTS.items()] + [(UNKNOWN_CODE, 1)]
	interiors = [(code, share) for code, (_name, share) in INTERIORS.items()]
	models = [(key, model[4]) for key, model in MODELS.items()]
	per_year = max(count // len(MODEL_YEARS), 1)
	for year in MODEL_YEARS:
		for number in range(1, per_year + 1):
			model = _pick(random, models)
			code = MODELS[model][3]
			export = model == EXPORT_MODEL
			gearbox = random.choice("MMA")
			country = "0" if export else random.choice("1222")
			option = random.choice(list(EXPORT_OPTIONS if export else OPTIONS))
			paint, interior = _pick(random, paints), _pick(random, interiors)
			if year == SKIPPED_YEAR and number in SKIPPED:
				continue
			serial = serial_of(number)
			yield (
				serial,
				vin_of(model, year, serial),
				model,
				code,
				f"TS{gearbox}{country}",
				option,
				paint,
				interior,
				_built(year, (number - 1) / per_year),
				year,
				FACTORY,
			)


def _labels() -> dict[str, list[Values]]:
	"""What the codes mean, by the statement's table and columns."""
	grades: list[Values] = []
	contents: list[Values] = []
	for model, (_maker, _name, _trim, code, _share) in MODELS.items():
		export = model == EXPORT_MODEL
		for gearbox, text in GEARBOXES.items():
			for digit in "0" if export else "12":
				grade = f"TS{gearbox}{digit}"
				grades.append(
					(CATALOGUE, code, grade, "en", f"{ENGINES[code]}, {text}", COUNTRIES.get(digit, ""))
				)
				for option, items in (EXPORT_OPTIONS if export else OPTIONS).items():
					for year in MODEL_YEARS:
						start, end = f"20{int(year) - 1:02d}081", f"20{year}073"
						contents.append((CATALOGUE, code, option, grade, year, start, end, ",".join(items)))
	paints = [
		(code, maker, name, CATALOGUE)
		for code, (first, second, _share) in PAINTS.items()
		for maker, name in (("Norvane", first), ("Castrelle", second))
		if name and name != MISSING
	]
	first = vin_of("N1", MODEL_YEARS[0], serial_of(1))[:3]
	return {
		"Model (ModelCode, Manufacturer, Model, Trim, Provenance)": [
			(key, maker, name, trim, CATALOGUE) for key, (maker, name, trim, _code, _share) in MODELS.items()
		],
		"PaintName (ExteriorCode, Manufacturer, Description, Provenance)": list(paints),
		"Interior (InteriorCode, Description, Provenance)": [
			(code, name, CATALOGUE) for code, (name, _share) in INTERIORS.items()
		],
		"Equipment (EquipmentCode, Description, Provenance)": [
			(code, "", CATALOGUE) for code in (*OPTIONS, *EXPORT_OPTIONS)
		],
		"ClassificationLabel (Source, ModelCode, Classification, Language, Description, Destination)": grades,
		"OptionContent (Source, ModelCode, OptionCode, Classification, ModelYear, StartDate, EndDate, Items)": contents,
		"OptionItem (Source, ItemCode, Language, Description)": [
			(CATALOGUE, code, "en", text) for code, text in ITEMS.items()
		],
		"MissingRange (Market, ModelYear, VinPattern, FirstSerial, LastSerial, Note)": [
			(
				"home",
				SKIPPED_YEAR,
				f"{first}******{SKIPPED_YEAR[1]}Z",
				serial_of(SKIPPED[0]),
				serial_of(SKIPPED[-1]),
				"A page of the made-up record is lost.",
			)
		],
	}


def _insert(connection: Connection, dialect: str, into: str, rows: Iterable[Values]) -> None:
	marks = ", ".join([PARAMS[dialect]] * (into.count(",") + 1))
	cursor = connection.cursor()
	try:
		for batch in batched(rows, BATCH, strict=False):
			cursor.executemany(f"INSERT INTO {into} VALUES ({marks})", batch)
	finally:
		cursor.close()


def load(connection: Connection, dialect: str, count: int = CARS) -> None:
	"""Fill a record whose shared tables are there and empty."""
	for into, rows in _labels().items():
		_insert(connection, dialect, into, rows)
	columns = (
		"Production (SerialNumber, VIN, Model, ModelCode, Classification, Equipment, Exterior, Interior, "
		"DateOfManufacture, ModelYear, Provenance)"
	)
	_insert(connection, dialect, columns, cars(count))
	history = "VehicleHistory (VIN, RecordType, Title, URL, RecordDate, Source, Provenance)"
	first = next(cars(count))
	_insert(
		connection,
		dialect,
		history,
		[
			(
				first[1],
				"photo",
				"Photos from the first owner",
				"https://example.com/photos",
				"2005-05-01",
				"owner",
				"owner",
			)
		],
	)
	connection.commit()
