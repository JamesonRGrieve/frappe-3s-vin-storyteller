# SPDX-License-Identifier: AGPL-3.0-or-later
"""Queries against the factory production record (the `3s_production` database): read-only lookups, plus the
log of stories told (`record_story`).

Every value is a bound parameter. The SQL sticks to what both MariaDB and SQLite run (SUBSTR, MIN,
COUNT), so the same queries are tested against a real SQLite database and served from MariaDB.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import cast

from vin_storyteller.dbapi import Connection, Row
from vin_storyteller.explain import CodeRow, NumberRange
from vin_storyteller.platform import Platform
from vin_storyteller.search import (
	MAX_SCAN,
	MISSING_MAX,
	PAGE_SIZE,
	FoundCar,
	MissingEntry,
	MissingGroup,
	SearchQuery,
	found_car,
	in_built_range,
	missing_entry,
	missing_groups,
	sorted_cars,
)
from vin_storyteller.stats import Catalogue, StatsRow, destination_code, destination_digits
from vin_storyteller.story import (
	CODE_KINDS,
	GROUP_MARKER,
	MISSING,
	MONTH_PATTERN,
	Breakdown,
	CatalogueOption,
	Coded,
	CodeIndexEntry,
	CodePage,
	Gap,
	HistoryRecord,
	LineRow,
	MakerName,
	ModelCount,
	Neighbour,
	OptionFit,
	Pairing,
	Position,
	Story,
	Tally,
	build_order,
	build_span,
	catalogue_items,
	describe_production_date,
	full_year,
	label_text,
	model_name,
	month_span,
	name_by,
	paint_names,
	safe_url,
	tally,
	told_search,
)

SECOND_SERIES = (
	"800000"  # 1995-96 also have an 8xxxxx VIN series (its own SerialNumber run); gaps stay within a series
)

PARAMSTYLES = {"format": "%s", "qmark": "?"}  # PyMySQL uses %s, sqlite3 uses ?


def _from(sources: tuple[str, ...]) -> str:
	"""An SQL condition that a record comes from one of `sources`, a placeholder for each; none matches nothing."""
	return f"Provenance IN ({', '.join(['%s'] * len(sources)) or 'NULL'})"


def market_conditions(platform: Platform) -> dict[str, str]:
	"""Each market's SQL condition on Production.Model. Positions and totals stay within a car's own market and
	numbering, so the original storyteller's counts are unchanged. The cross-model breakdowns span every market."""

	def keys(models: Iterable[str]) -> str:
		return "(" + (", ".join(f"'{m}'" for m in models) or "''") + ")"

	elsewhere = keys(m for models in platform.markets.values() for m in models)
	return {
		platform.home_market: f"Model NOT IN {elsewhere}",
		**{market: f"Model IN {keys(models)}" for market, models in platform.markets.items()},
	}


LANGUAGE = "en"
CODE_COLUMNS = {"paint": "p.Exterior", "interior": "p.Interior"}
INDEX_COLUMNS = {"paint": "p.Exterior", "interior": "p.Interior", "option": "p.Equipment"}
LABEL_TABLES = {"interior": ("Interior", "InteriorCode"), "option": ("Equipment", "EquipmentCode")}
TOLD_MAX = 500  # logged lookups one search shows
# Where the names on the stats page come from, by what is named.
NAME_SOURCES = {
	"models": "SELECT DISTINCT Provenance FROM Model",
	"grades": "SELECT DISTINCT Source FROM ClassificationLabel",
	"paint": "SELECT DISTINCT Provenance FROM PaintName",
	"interior": "SELECT DISTINCT Provenance FROM Interior",
	"options": "SELECT DISTINCT Source FROM OptionItem",
}


@dataclass(frozen=True)
class Car:
	"""A car's row in Production."""

	serial: str
	model: str  # key into the Model table
	model_code: str
	equipment: str
	exterior: str
	interior: str
	built: str  # 'YYMMP'
	model_year: str  # 'YY'
	provenance: str
	classification: str = ""


def _full_date(built: str) -> str:
	"""'YYMMP' -> 'YYYYMMP', the catalogue's date form."""
	return full_year(built[0:2]) + built[2:] if len(built) == 5 else ""


@dataclass(frozen=True)
class CountedCars:
	"""Where cars are counted: in ProductionSummary, or one by one in Production, whose columns it has but the build date."""

	table: str
	number: str
	condition: str
	sources: tuple[str, ...]
	month: str  # the build month, 'YYMM'


class ProductionRecords:
	def __init__(self, connection: Connection, platform: Platform, paramstyle: str = "format") -> None:
		self.connection = connection
		self.platform = platform
		self.factory: str = _from(platform.factory_sources)
		self.catalogue: str = _from(platform.catalogue_sources)
		self.markets: dict[str, str] = market_conditions(platform)
		self.placeholder: str = PARAMSTYLES[paramstyle]

	def _rows(self, sql: str, params: tuple[object, ...]) -> list[Row]:
		cursor = self.connection.cursor()
		try:
			cursor.execute(sql.replace("%s", self.placeholder), params)
			return list(cursor.fetchall())
		finally:
			cursor.close()

	def _one(self, sql: str, params: tuple[object, ...]) -> Row | None:
		rows = self._rows(sql, params)
		return rows[0] if rows else None

	def _one_by_one(self, condition: str, sources: tuple[str, ...]) -> CountedCars:
		return CountedCars(
			"Production", "COUNT(*)", f"p.{condition}", sources, "SUBSTR(p.DateOfManufacture, 1, 4)"
		)

	def _counted(self) -> CountedCars:
		"""The factory record's cars: as counted after the last load (summary.py), or one by one where cars were added
		since."""
		if self._summary_is_new():
			return CountedCars("ProductionSummary", "SUM(p.Cars)", "1 = 1", (), "p.BuiltMonth")
		return self._one_by_one(self.factory, self.platform.factory_sources)

	def _total(self, cars: CountedCars, where: str, params: tuple[object, ...], market: str = "") -> int:
		"""How many cars match `where`, in one market or in the whole plant's output."""
		within = f" AND {self.markets[market]}" if market else ""
		row = self._one(
			f"SELECT {cars.number} FROM {cars.table} p WHERE ({where}) AND {cars.condition}{within}",
			(*params, *cars.sources),
		)
		return int(row[0] or 0) if row else 0

	def _plant_year_position(self, cars: CountedCars, car: Car, vin: str) -> Position:
		"""Its place in the whole plant's output for its model year (every model, every market).
		VINs and chassis numbers are numbered apart, so the order is the build date (2000 after 1999),
		then the VIN or chassis number within a production period."""
		century = "(CASE WHEN DateOfManufacture < '50' THEN 1 ELSE 0 END)"
		car_century = 1 if car.built < "50" else 0
		earlier = (
			f"ModelYear = %s AND ({century} < %s OR ({century} = %s AND DateOfManufacture < %s) "
			f"OR ({century} = %s AND DateOfManufacture = %s AND VIN < %s))"
		)
		params = (car.model_year, car_century, car_century, car.built, car_century, car.built, vin)
		one_by_one = self._one_by_one(self.factory, self.platform.factory_sources)
		return Position(
			self._total(one_by_one, earlier, params) + 1,
			self._total(cars, "ModelYear = %s", (car.model_year,)),
		)

	def _count(self, where: str, params: tuple[object, ...], market: str) -> int:
		"""Factory-record cars in the same market matching `where`: records from other sources never shift a count."""
		one_by_one = self._one_by_one(self.factory, self.platform.factory_sources)
		return self._total(one_by_one, where, params, market)

	def _earliest(self, where: str, params: tuple[object, ...]) -> str | None:
		"""The earliest 'YYMMP' build date matching `where`, in calendar order: a 1999 build ('99...') comes before a
		2000 one ('00...'), which a plain MIN would put first."""
		row = self._one(
			"SELECT MIN(CASE WHEN DateOfManufacture >= '5' THEN DateOfManufacture END), "
			"MIN(CASE WHEN DateOfManufacture < '5' THEN DateOfManufacture END) "
			f"FROM Production WHERE {where}",
			params,
		)
		return (row[0] or row[1]) if row else None

	def _breakdown(self, cars: CountedCars, scope: str, where: str, params: tuple[object, ...]) -> Breakdown:
		"""Factory-record cars of every model and market matching `where`, by model."""
		rows = self._rows(
			f"SELECT m.Model, {cars.number} FROM {cars.table} p JOIN Model m ON m.ModelCode = p.Model "
			f"WHERE ({where}) AND {cars.condition} AND m.Model <> %s GROUP BY m.Model",
			(*params, *cars.sources, MISSING),
		)
		counts = tuple(
			sorted((ModelCount(model, int(n)) for model, n in rows), key=lambda c: (-c.count, c.model))
		)
		return Breakdown(scope, sum(c.count for c in counts), counts)

	def breakdowns(self, car: Car) -> tuple[Breakdown, ...]:
		"""What this car shares with the rest of the factory record, across every model."""
		cars = self._counted()
		paint = self.paint_family(car.exterior)  # the same paint under every code it was recorded with
		marks = ", ".join(["%s"] * len(paint))
		scopes: list[tuple[str, str, tuple[str, ...]]] = [("year", "p.ModelYear = %s", (car.model_year,))]
		exterior_known = bool(car.exterior.strip()) and not self._is_placeholder(car.exterior)
		interior_known = bool(car.interior.strip()) and not self._is_placeholder(car.interior)
		if exterior_known:
			scopes += [
				("colour", f"p.Exterior IN ({marks})", paint),
				("colour_year", f"p.Exterior IN ({marks}) AND p.ModelYear = %s", (*paint, car.model_year)),
			]
		if interior_known:
			scopes.append(("interior", "p.Interior = %s", (car.interior,)))
		if exterior_known and interior_known:
			scopes.append(("colours", f"p.Exterior IN ({marks}) AND p.Interior = %s", (*paint, car.interior)))
		scopes.append(("month", f"{cars.month} = %s", (car.built[0:4],)))
		found = [self._breakdown(cars, scope, where, params) for scope, where, params in scopes]
		one_by_one = self._one_by_one(self.factory, self.platform.factory_sources)
		period = self._breakdown(one_by_one, "period", "p.DateOfManufacture = %s", (car.built,))
		return (*found[:-1], period, found[-1])

	def classification(self, car: Car) -> Coded:
		"""The grade code and the maker's description of it: the exact code, else the same first four characters
		(a record may split a grade by destination: one code for federal cars, another for California's)."""
		if not car.classification:
			return Coded("", "")
		return self._grade(car.model_code, car.classification)

	def _grade(self, model_code: str, classification: str) -> Coded:
		"""A grade code and its catalogue description, exact or by its first four characters."""
		grade = classification.strip()
		row = self._one(
			"SELECT Description, Source FROM ClassificationLabel WHERE ModelCode = %s AND Classification = %s "
			"AND Language = %s ORDER BY Source DESC LIMIT 1",
			(model_code, grade, LANGUAGE),
		) or self._one(
			"SELECT Description, Source FROM ClassificationLabel WHERE ModelCode = %s "
			"AND SUBSTR(Classification, 1, 4) = %s AND Language = %s ORDER BY Source DESC, Classification LIMIT 1",
			(model_code, grade[0:4], LANGUAGE),
		)
		return Coded(grade, row[0], row[1]) if row else Coded(grade, MISSING)

	def equipment_items(self, car: Car) -> tuple[Coded, ...]:
		"""What the car's option code fits, from the catalogue entry whose production window holds the car's build
		date, else the entry for its model year. The window decides, not the year: a catalogue may
		be keyed by a year of its own that changes over in another month than the model year."""
		built = _full_date(car.built)
		row = built and self._one(
			"SELECT Items FROM OptionContent WHERE ModelCode = %s AND OptionCode = %s AND Classification = %s "
			"AND StartDate <> '' AND StartDate <= %s AND EndDate >= %s "
			"ORDER BY ModelYear = %s DESC, Source DESC, StartDate DESC LIMIT 1",
			(car.model_code, car.equipment, car.classification.strip(), built, built, car.model_year),
		)
		row = row or self._one(
			"SELECT Items FROM OptionContent WHERE ModelCode = %s AND OptionCode = %s AND Classification = %s "
			"AND ModelYear = %s ORDER BY Source DESC LIMIT 1",
			(car.model_code, car.equipment, car.classification.strip(), car.model_year),
		)
		if not row or not row[0]:
			return ()
		items: list[Coded] = []
		for code in row[0].split(","):
			label = self._one(
				"SELECT Description, Source FROM OptionItem WHERE ItemCode = %s AND Language = %s "
				"ORDER BY Source DESC LIMIT 1",
				(code, LANGUAGE),
			)
			items.append(Coded(code, label[0], label[1]) if label else Coded(code, MISSING))
		return tuple(items)

	def own_options(self, vin: str) -> tuple[str, str, tuple[str, ...]] | None:
		"""The car's own option list as an online parts catalogue's vehicle page gave it (migration 0012):
		(source, option code, items in the page's order), or None."""
		row = self._one(
			"SELECT Source, OptionCode, Features FROM VehicleOption WHERE VIN = %s ORDER BY Source DESC LIMIT 1",
			(vin,),
		)
		if not row:
			return None
		return row[0], row[1], tuple(f.strip() for f in row[2].split("|") if f.strip())

	def option_contents(self, car: Car, vin: str) -> tuple[tuple[Coded, ...], str]:
		"""What the car's option code fits, and where that came from ('' for the maker's catalogue entry).

		The catalogue entry for its grade and build date decides. The car's own list from its vehicle page (for the
		same option code) stands in where the catalogue has no entry, and wins where it plainly disagrees: the
		catalogue's contents are per grade, the page's per car (card 388's option review, 2026-12-03). A list that
		names group markers ("KXX + QXX") never wins, since its markers stand for items the catalogue spells out."""
		catalogue = self.equipment_items(car)
		own = self.own_options(vin)
		if not own or own[1] != car.equipment.strip():
			return catalogue, ""
		source, _code, listed = own
		plain = tuple(f for f in listed if not GROUP_MARKER.match(f))
		if not plain:
			return catalogue, ""
		if catalogue and (len(plain) < len(listed) or set(plain) == {i.description for i in catalogue}):
			return catalogue, ""
		return tuple(Coded("", f) for f in plain), source

	def features(self, car: Car, items: tuple[Coded, ...]) -> tuple[str, ...]:
		"""Factory-fitted equipment the parts catalogues give the car's grade at its build date (and, for a feature
		tied to an option item, only when its option code includes that item)."""
		built = _full_date(car.built)
		if not built or not car.classification:
			return ()
		rows = self._rows(
			"SELECT DISTINCT Feature, OptionItem FROM FactoryFeature WHERE ModelCode = %s AND Classification = %s "
			"AND StartDate <= %s AND EndDate >= %s ORDER BY Feature",
			(car.model_code, car.classification.strip(), built, built),
		)
		codes = {item.code for item in items}
		return tuple(dict.fromkeys(feature for feature, item in rows if not item or item in codes))

	def car(self, vin: str) -> Car | None:
		row = self._one(
			"SELECT SerialNumber, Model, ModelCode, Equipment, Exterior, Interior, DateOfManufacture, ModelYear, "
			f"Provenance, Classification FROM Production WHERE VIN = %s ORDER BY {self.factory} DESC LIMIT 1",
			(vin, *self.platform.factory_sources),
		)
		return Car(*row) if row else None

	def history(self, vin: str) -> tuple[HistoryRecord, ...]:
		"""What is known about the car after the factory, oldest first (undated last)."""
		rows = self._rows(
			"SELECT RecordType, Title, URL, RecordDate, Source, Provenance FROM VehicleHistory "
			"WHERE VIN = %s ORDER BY RecordDate IS NULL, RecordDate, ID",
			(vin,),
		)
		return tuple(
			HistoryRecord(kind, title, safe_url(url), str(date) if date else None, source, provenance)
			for kind, title, url, date, source, provenance in rows
		)

	def _label(self, table: str, key: str, code: str) -> tuple[str, str, str]:
		"""A code's name, where the name comes from, and the evidence for it (migration 0015)."""
		row = self._one(f"SELECT Description, Provenance, Basis FROM {table} WHERE {key} = %s", (code,))
		text = label_text(row[0], row[1]) if row else MISSING
		return (text, row[1], row[2]) if row and text != MISSING else (MISSING, "", "")

	def _coded(self, kind: str, code: str) -> Coded:
		text, source, _basis = self._label(*LABEL_TABLES[kind], code)
		return Coded(code, text, source)

	def number_ranges(self, prefix: str, serial: int) -> tuple[NumberRange, ...]:
		"""Every run of serials that holds this one, the narrowest first."""
		rows = self._rows(
			"SELECT Model, ModelYear, BuiltFrom, BuiltTo, WhatChanged, Disagreement, Approximate, Source, Status FROM NumberRange "
			"WHERE Prefix = %s AND FirstSerial <= %s AND LastSerial >= %s ORDER BY LastSerial - FirstSerial, ID",
			(prefix, serial, serial),
		)
		return tuple(
			NumberRange(model, year, first, last, changed, disagreement, bool(about), source, status)
			for model, year, first, last, changed, disagreement, about, source, status in rows
		)

	def code_meanings(self, field: str, code: str, applies_to: str) -> tuple[CodeRow, ...]:
		"""What each source says of a code, for every car or for these ones."""
		rows = self._rows(
			"SELECT Code, Meaning, FirstYear, LastYear, Correction, Source, Status FROM CodeMeaning "
			"WHERE Field = %s AND Code = %s AND AppliesTo IN ('', %s) ORDER BY FirstYear, ID",
			(field, code, applies_to),
		)
		return tuple(CodeRow(*row) for row in rows)

	def story(self, vin: str) -> Story | None:
		car = self.car(vin)
		if car is None:
			return None
		model = self._one(
			"SELECT Manufacturer, Model, Trim, Provenance FROM Model WHERE ModelCode = %s", (car.model,)
		)
		manufacturer, model_name, trim, name_source = model if model else (MISSING, MISSING, "", "")
		paint = self.names_of_paint(car.exterior)

		same_line = "ModelYear = %s AND Model = %s AND ModelCode = %s"
		line = (car.model_year, car.model, car.model_code)
		identical = f"{same_line} AND Interior = %s AND Exterior = %s AND Equipment = %s"
		spec = (*line, car.interior, car.exterior, car.equipment)
		same_colour = f"{same_line} AND Exterior = %s"
		colour = (*line, car.exterior)
		same_trim = f"{same_line} AND Interior = %s"
		trim_run = (*line, car.interior)
		same_colours = f"{same_line} AND Exterior = %s AND Interior = %s"
		colours_run = (*line, car.exterior, car.interior)
		earlier = " AND SerialNumber < %s"

		chassis = self.platform.market_of(car.model)  # the car's market: positions and totals count within it
		market = self.markets[chassis]
		year_start = (
			self._earliest(
				f"ModelYear = %s AND {self.factory} AND {market}",
				(car.model_year, *self.platform.factory_sources),
			),
		)
		sources = self.platform.factory_sources
		model_start = (self._earliest(f"{same_line} AND {self.factory}", (*line, *sources)),)
		if car.provenance not in sources:
			return Story(
				vin=vin,
				provenance=car.provenance,
				history=self.history(vin),
				model_year=full_year(car.model_year) if car.model_year else "",
				manufacturer=manufacturer or MISSING,
				model=model_name or MISSING,
				trim=trim or "",
				exterior=self._coded_exterior(car, manufacturer, paint)
				if car.exterior
				else Coded("", MISSING),
				interior=self._coded_interior(car) if car.interior else Coded("", MISSING),
				equipment=self._coded("option", car.equipment) if car.equipment else Coded("", MISSING),
				built=describe_production_date(car.built) if car.built.strip() else "",
				built_in_period=0,
				built_in_month=0,
				year_started=describe_production_date(year_start[0]) if year_start and year_start[0] else "",
				model_started=describe_production_date(model_start[0])
				if model_start and model_start[0]
				else "",
				in_year=Position(0, 0),
				in_model=Position(0, 0),
				in_colour=Position(0, 0),
				among_identical=Position(0, 0),
				partial=True,
				classification=self.classification(car),
				model_code=car.model_code,
				line_code=car.model,
				built_code=car.built.strip(),
				series=chassis,
				equipment_items=(own := self.option_contents(car, vin))[0],
				equipment_source=own[1],
				name_source=name_source,
			)

		cars = self._counted()
		return Story(
			vin=vin,
			provenance=car.provenance,
			history=self.history(vin),
			model_year=full_year(car.model_year),
			manufacturer=manufacturer or MISSING,
			model=model_name or MISSING,
			trim=trim or "",
			exterior=self._coded_exterior(car, manufacturer, paint),
			interior=self._coded_interior(car),
			equipment=self._coded("option", car.equipment),
			built=describe_production_date(car.built),
			built_in_period=self._count("DateOfManufacture = %s", (car.built,), chassis),
			built_in_month=self._total(cars, f"{cars.month} = %s", (car.built[0:4],), chassis),
			year_started=describe_production_date(cast("str", year_start[0])),
			model_started=describe_production_date(cast("str", model_start[0])),
			in_year=self._plant_year_position(cars, car, vin),
			in_model=Position(
				self._count(same_line + earlier, (*line, car.serial), chassis) + 1,
				self._total(cars, same_line, line, chassis),
			),
			in_colour=Position(
				self._count(same_colour + earlier, (*colour, car.serial), chassis) + 1,
				self._total(cars, same_colour, colour, chassis),
			),
			among_identical=Position(
				self._count(identical + earlier, (*spec, car.serial), chassis) + 1,
				self._total(cars, identical, spec, chassis),
			),
			in_interior=Position(
				self._count(same_trim + earlier, (*trim_run, car.serial), chassis) + 1,
				self._total(cars, same_trim, trim_run, chassis),
			),
			in_colours=Position(
				self._count(same_colours + earlier, (*colours_run, car.serial), chassis) + 1,
				self._total(cars, same_colours, colours_run, chassis),
			),
			classification=self.classification(car),
			model_code=car.model_code,
			line_code=car.model,
			built_code=car.built,
			series=chassis,
			equipment_items=(contents := self.option_contents(car, vin))[0],
			equipment_source=contents[1],
			name_source=name_source,
			features=self.features(car, contents[0]),
			breakdowns=self.breakdowns(car),
		)

	def _is_placeholder(self, code: str) -> bool:
		"""Whether the record writes this instead of a code it doesn't hold."""
		return code.strip() in self.platform.placeholders.values()

	def _unrecorded(self, code: str) -> Coded | None:
		"""A placeholder code as 'not recorded' (no code), else None."""
		return Coded("", MISSING) if self._is_placeholder(code) else None

	def _coded_exterior(self, car: Car, manufacturer: str, paint: tuple[MakerName, ...]) -> Coded:
		if unrecorded := self._unrecorded(car.exterior):
			return unrecorded
		own = name_by(paint, manufacturer)
		return Coded(car.exterior, own.name, own.source) if own else Coded(car.exterior, MISSING)

	def _coded_interior(self, car: Car) -> Coded:
		return self._unrecorded(car.interior) or self._coded("interior", car.interior)

	def gap(self, vin: str) -> Gap | None:
		"""The nearest cars on record either side of an unrecorded VIN's serial, in its model year and series."""
		year = self.platform.model_year(vin)
		if year is None:
			return None
		serial = vin[11:]
		# Neighbours come from the factory export only: a car added from another source has no build date.
		sources = self.platform.factory_sources
		home = self.markets[self.platform.home_market]
		if serial >= SECOND_SERIES:
			occupied = (
				"SELECT SUBSTR(VIN, 12, 6) AS s, DateOfManufacture AS d FROM Production "
				f"WHERE ModelYear = %s AND {self.factory} AND {home} AND SUBSTR(VIN, 12, 6) >= %s"
			)
			params = (year, *sources, SECOND_SERIES)
		else:
			# 1995-96's 8xxxxx-VIN cars take their place in the main run by their SerialNumber's digits.
			occupied = (
				"SELECT SUBSTR(VIN, 12, 6) AS s, DateOfManufacture AS d FROM Production "
				f"WHERE ModelYear = %s AND {self.factory} AND {home} AND SUBSTR(VIN, 12, 6) < %s "
				"UNION ALL SELECT SUBSTR(SerialNumber, 3, 6) AS s, DateOfManufacture AS d FROM Production "
				f"WHERE ModelYear = %s AND {self.factory} AND {home} AND SUBSTR(VIN, 12, 6) >= %s"
			)
			params = (year, *sources, SECOND_SERIES, year, *sources, SECOND_SERIES)
		before = self._one(
			f"SELECT s, d FROM ({occupied}) AS run WHERE s < %s ORDER BY s DESC LIMIT 1", (*params, serial)
		)
		after = self._one(
			f"SELECT s, d FROM ({occupied}) AS run WHERE s > %s ORDER BY s LIMIT 1", (*params, serial)
		)
		if before is None and after is None:
			return None
		return Gap(before=Neighbour(*before) if before else None, after=Neighbour(*after) if after else None)

	# Per-code pages (card 330): factory-record cars only, every model and market.

	def _paint_aliases(self) -> dict[str, str]:
		return {
			code.strip(): paint.strip()
			for code, paint in self._rows("SELECT Code, PaintCode FROM PaintAlias", ())
		}

	def names_of_paint(self, code: str) -> tuple[MakerName, ...]:
		"""A paint's names: its own, else its plain code's where the code is an alias (one paint recorded
		under two codes), so an alias is never shown as undecoded when its paint is named."""
		return self._names(code) or self._names(self.paint_family(code)[0])

	def _names(self, code: str) -> tuple[MakerName, ...]:
		rows = self._rows(
			"SELECT Manufacturer, Description, Provenance FROM PaintName WHERE ExteriorCode = %s", (code,)
		)
		return paint_names(((maker, name, source) for maker, name, source in rows), self.platform.makers)

	def _first_names(self, maker: str = "") -> dict[str, str]:
		"""Every named paint's first name by code: `maker`'s own, else by the platform's order of makers."""
		makers = self.platform.makers
		if maker:
			makers = (maker, *(other for other in makers if other != maker))
		named: dict[str, list[tuple[str, str, str]]] = {}
		for code, maker, name, source in self._rows(
			"SELECT ExteriorCode, Manufacturer, Description, Provenance FROM PaintName", ()
		):
			named.setdefault(code.strip(), []).append((maker, name, source))
		ordered = {code: paint_names(rows, makers) for code, rows in named.items()}
		return {code: names[0].name for code, names in ordered.items() if names}

	def paint_family(self, code: str) -> tuple[str, ...]:
		"""Every code that names the same paint as ``code`` (its plain paint code first, then its "A" forms)."""
		code = code.strip()
		row = self._one("SELECT PaintCode FROM PaintAlias WHERE Code = %s", (code,))
		paint = row[0].strip() if row else code
		aliases = sorted(
			r[0].strip() for r in self._rows("SELECT Code FROM PaintAlias WHERE PaintCode = %s", (paint,))
		)
		return (paint, *(a for a in aliases if a != paint))

	def _code_scope(self, kind: str, code: str, model_code: str) -> tuple[str, tuple[str, ...]]:
		if kind not in CODE_KINDS:
			raise ValueError(kind)
		if kind == "option":  # an option code means something per chassis model code
			return "p.ModelCode = %s AND p.Equipment = %s", (model_code, code)
		if kind == "paint":  # a paint counts under all its codes
			family = self.paint_family(code)
			return f"p.Exterior IN ({', '.join(['%s'] * len(family))})", family
		return f"{CODE_COLUMNS[kind]} = %s", (code,)

	def _line_tally(self, cars: CountedCars, where: str, params: tuple[object, ...]) -> Tally:
		return tally(
			LineRow(year, manufacturer, model, trim, line_code, int(n), source)
			for year, manufacturer, model, trim, line_code, source, n in self._rows(
				f"SELECT p.ModelYear, m.Manufacturer, m.Model, m.Trim, p.ModelCode, m.Provenance, {cars.number} "
				f"FROM {cars.table} p "
				f"LEFT JOIN Model m ON m.ModelCode = p.Model WHERE ({where}) AND {cars.condition} "
				"GROUP BY p.ModelYear, p.Model, p.ModelCode, m.Manufacturer, m.Model, m.Trim, m.Provenance",
				(*params, *cars.sources),
			)
		)

	def code_page(self, kind: str, code: str, model_code: str = "") -> CodePage | None:
		"""A code's production stats, or None when no car carries it: no factory-record car, nor (for an option
		code) a car on record from a parts catalogue, whose cars are counted apart (card 388)."""
		where, params = self._code_scope(kind, code, model_code)
		cars = self._counted()
		counts = self._line_tally(cars, where, params)
		catalogue = self._catalogue_option(code, model_code) if kind == "option" else None
		if not counts.total and not (catalogue and catalogue.cars):
			return None
		fits = self._fits(cars, code, model_code, where, params) if kind == "option" else ()
		if catalogue and not catalogue.cars and (fits or not any(item.decoded for item in catalogue.items)):
			catalogue = None  # the maker's own contents say it, or the lists say nothing
		span = self._built_span(cars, where, params)
		names: tuple[MakerName, ...] = ()
		same_paint: tuple[str, ...] = ()
		source = basis = ""
		if kind == "paint":
			same_paint = tuple(c for c in params if c != code)
			names = self.names_of_paint(code)
			description = names[0].name if names else MISSING
		else:
			description, source, basis = self._label(*LABEL_TABLES[kind], code)
		return CodePage(
			kind=kind,
			code=code,
			model_code=model_code if kind == "option" else "",
			description=description,
			names=names,
			total=counts.total,
			by_model=counts.by_model,
			by_year=counts.by_year,
			by_line=counts.by_line,
			first_built=describe_production_date(span[0]) if span else "",
			last_built=describe_production_date(span[1]) if span else "",
			pairings=self._pairings(cars, kind, where, params),
			fits=fits,
			same_paint=same_paint,
			catalogue=catalogue,
			source=source,
			basis=basis,
		)

	def _built_span(
		self, cars: CountedCars, where: str, params: tuple[object, ...]
	) -> tuple[str, str] | None:
		"""The first and last build date. The months are few, so only the cars of the first and the last are read."""
		found = self._rows(
			f"SELECT DISTINCT {cars.month} FROM {cars.table} p WHERE ({where}) AND {cars.condition}",
			(*params, *cars.sources),
		)
		months = sorted((month for (month,) in found if MONTH_PATTERN.match(month or "")), key=build_order)

		def dated(month: str) -> tuple[str, str] | None:
			rows = self._rows(
				"SELECT DISTINCT p.DateOfManufacture FROM Production p "
				f"WHERE p.DateOfManufacture LIKE %s AND ({where}) AND p.{self.factory}",
				(f"{month}%", *params, *self.platform.factory_sources),
			)
			return build_span(date for (date,) in rows)

		# A month may hold no whole date, where the record knows no more than the month.
		first = next(filter(None, map(dated, months)), None)
		last = next(filter(None, map(dated, reversed(months))), None)
		return (first[0], last[1]) if first and last else None

	def _catalogue_option(self, code: str, model_code: str) -> CatalogueOption | None:
		"""What the own lists of an option code's cars say it fits, whatever their record came from; and its cars on
		record from a parts catalogue, counted apart."""
		carried = "p.ModelCode = %s AND p.Equipment = %s"
		where = f"{carried} AND p.{self.catalogue}"
		scoped = (model_code, code, *self.platform.catalogue_sources)
		one_by_one = self._one_by_one(self.catalogue, self.platform.catalogue_sources)
		counts = self._line_tally(one_by_one, carried, (model_code, code))
		span = month_span(
			row[0]
			for row in self._rows(
				f"SELECT DISTINCT p.DateOfManufacture FROM Production p WHERE {where}", scoped
			)
		)
		lists: dict[str, tuple[str, str]] = {}
		for vin, source, features in self._rows(
			"SELECT v.VIN, v.Source, v.Features FROM VehicleOption v JOIN Production p ON p.VIN = v.VIN "
			f"WHERE {carried} AND v.OptionCode = p.Equipment ORDER BY v.VIN, v.Source DESC",
			(model_code, code),
		):
			lists.setdefault(vin, (source, features))  # a car's newest list
		if not counts.total and not lists:
			return None
		sources = [source for source, _ in lists.values()]
		return CatalogueOption(
			source=max(set(sources), key=lambda s: (sources.count(s), s)) if sources else "",
			cars=counts.total,
			listed=len(lists),
			by_year=counts.by_year,
			by_line=counts.by_line,
			first_built=describe_production_date(span[0]) if span else "",
			last_built=describe_production_date(span[1]) if span else "",
			items=catalogue_items((f.strip() for f in features.split("|")) for _, features in lists.values()),
		)

	def _pairings(
		self, cars: CountedCars, kind: str, where: str, params: tuple[object, ...]
	) -> tuple[Pairing, ...]:
		"""A paint's interiors, or an interior's paints, most-built first."""
		scoped = (*params, *cars.sources)
		if kind == "paint":
			rows = self._rows(
				f"SELECT p.Interior, i.Description, i.Provenance, {cars.number} FROM {cars.table} p "
				f"LEFT JOIN Interior i ON i.InteriorCode = p.Interior WHERE ({where}) AND {cars.condition} "
				"GROUP BY p.Interior, i.Description, i.Provenance",
				scoped,
			)
			found = [(c, label_text(d, source), int(n)) for c, d, source, n in rows]
		elif kind == "interior":
			rows = self._rows(
				f"SELECT p.Exterior, {cars.number} FROM {cars.table} p WHERE ({where}) AND {cars.condition} "
				"GROUP BY p.Exterior ORDER BY p.Exterior",
				scoped,
			)
			first = self._first_names()
			aliases = self._paint_aliases()
			merged: dict[str, list[str | int]] = {}
			for c, n in rows:  # a paint's "A" form counts under its paint code
				stripped: str = c.strip()
				code = aliases.get(stripped, stripped)
				entry = merged.setdefault(code, [code, first.get(stripped, MISSING), 0])
				if entry[1] == MISSING:
					entry[1] = first.get(stripped, MISSING)
				entry[2] = cast("int", entry[2]) + int(n)
			for entry in merged.values():  # every car under the "A" form, whose own row has no name
				if entry[1] == MISSING:
					entry[1] = first.get(str(entry[0]), MISSING)
			found = [cast("tuple[str, str, int]", tuple(e)) for e in merged.values()]
		else:
			return ()
		pairings = [
			Pairing("", MISSING, n) if self._is_placeholder(c) else Pairing(c, d, n) for c, d, n in found
		]
		return tuple(sorted(pairings, key=lambda p: (-p.count, p.code)))

	def _fits(
		self, counted: CountedCars, code: str, model_code: str, where: str, params: tuple[object, ...]
	) -> tuple[OptionFit, ...]:
		"""What the catalogue says an option code fits, per grade and model year, with the cars built so."""
		entries: dict[tuple[str, str, str], str] = {}
		for source, grade, year, items in self._rows(
			"SELECT Source, Classification, ModelYear, Items FROM OptionContent WHERE ModelCode = %s "
			"AND OptionCode = %s ORDER BY Classification, ModelYear, Source DESC, StartDate",
			(model_code, code),
		):
			entries.setdefault((grade.strip(), year, items), source)
		if not entries:
			return ()
		cars = {
			(grade.strip(), year): int(n)
			for grade, year, n in self._rows(
				f"SELECT p.Classification, p.ModelYear, {counted.number} FROM {counted.table} p "
				f"WHERE ({where}) AND {counted.condition} GROUP BY p.Classification, p.ModelYear",
				(*params, *counted.sources),
			)
		}
		labels = self._item_labels({i for _, _, items in entries for i in items.split(",") if i})
		grades = {grade: self._grade(model_code, grade) for grade, _, _ in entries}
		return tuple(
			OptionFit(
				classification=grades[grade],
				model_year=full_year(year),
				items=tuple(Coded(i, labels.get(i, MISSING)) for i in items.split(",") if i),
				cars=cars.get((grade, year), 0),
				source=source,
			)
			for (grade, year, items), source in entries.items()
		)

	def _item_labels(self, codes: set[str]) -> dict[str, str]:
		"""Option item texts by item code (the newest source's)."""
		if not codes:
			return {}
		ordered = sorted(codes)
		labels: dict[str, str] = {}
		for item, description in self._rows(
			"SELECT ItemCode, Description FROM OptionItem WHERE Language = %s AND ItemCode IN ("
			+ ", ".join(["%s"] * len(ordered))
			+ ") ORDER BY Source DESC",
			(LANGUAGE, *ordered),
		):
			labels.setdefault(item, description)
		return labels

	def code_index(self, kind: str) -> tuple[CodeIndexEntry, ...]:
		"""Every code of a kind carried by a factory-record car (options per chassis model code, and every option
		code a car on record from a parts catalogue carries, its cars counted apart), in code order."""
		if kind not in CODE_KINDS:
			raise ValueError(kind)
		column = INDEX_COLUMNS[kind]
		scope = "p.ModelCode" if kind == "option" else "''"
		cars = self._counted()
		rows = self._rows(
			f"SELECT {scope}, {column}, m.Model, {cars.number} FROM {cars.table} p "
			f"LEFT JOIN Model m ON m.ModelCode = p.Model WHERE {cars.condition} AND {column} <> %s "
			f"GROUP BY {scope}, {column}, m.Model",
			(*cars.sources, self.platform.placeholders.get(kind, "")),
		)
		aliases: dict[str, str] = self._paint_aliases() if kind == "paint" else {}
		models: dict[tuple[str, str], dict[str, int]] = {}
		for model_code, code, model, n in rows:
			stripped: str = code.strip()
			code = aliases.get(stripped, stripped)  # a paint's "A" form counts under its paint code
			per = models.setdefault((model_code, code), {})
			per[model_name(model)] = per.get(model_name(model), 0) + int(n)
		catalogue: dict[tuple[str, str], int] = {}
		# Options are counted apart, and listed even where no factory-record car has the code (card 388).
		if kind == "option":
			for model_code, code, n in self._rows(
				f"SELECT p.ModelCode, p.Equipment, COUNT(*) FROM Production p WHERE p.{self.catalogue} AND p.Equipment <> %s "
				"GROUP BY p.ModelCode, p.Equipment",
				(*self.platform.catalogue_sources, self.platform.placeholders.get(kind, "")),
			):
				catalogue[(model_code, code.strip())] = int(n)
				models.setdefault((model_code, code.strip()), {})
		descriptions = self._descriptions(kind)
		return tuple(
			CodeIndexEntry(
				code=code,
				model_code=model_code,
				description=descriptions.get(code, MISSING),
				total=sum(per.values()),
				by_model=tuple(
					sorted((ModelCount(m, n) for m, n in per.items()), key=lambda c: (-c.count, c.model))
				),
				catalogue_cars=catalogue.get((model_code, code), 0),
			)
			for (model_code, code), per in sorted(models.items())
			if code
		)

	def _descriptions(self, kind: str) -> dict[str, str]:
		if kind == "paint":
			return self._first_names()
		table, key = LABEL_TABLES[kind]
		rows = self._rows(f"SELECT {key}, Description, Provenance FROM {table}", ())
		return {code: label_text(d, source) for code, d, source in rows}

	# The production statistics page (stats.py): factory-record cars only, every model and market.

	def stats_rows(self) -> tuple[StatsRow, ...]:
		"""Factory-record cars grouped by every dimension the stats page counts by: as counted after the last load
		(summary.py), or counted now where cars were added since."""
		columns = (
			"p.ModelYear, p.Model, m.Manufacturer, m.Model, m.Trim, p.ModelCode, p.Classification, p.Equipment, "
			"p.Exterior, p.Interior"
		)
		if self._summary_is_new():
			rows = self._rows(
				f"SELECT {columns}, p.BuiltMonth, p.VinRegion, p.Cars FROM ProductionSummary p "
				"LEFT JOIN Model m ON m.ModelCode = p.Model",
				(),
			)
		else:
			columns += ", SUBSTR(p.DateOfManufacture, 1, 4), SUBSTR(p.VIN, 1, 1)"
			rows = self._rows(
				f"SELECT {columns}, COUNT(*) FROM Production p LEFT JOIN Model m ON m.ModelCode = p.Model "
				f"WHERE p.{self.factory} GROUP BY {columns}",
				self.platform.factory_sources,
			)
		return tuple(
			StatsRow(
				year or "",
				key or "",
				manufacturer,
				model,
				trim,
				model_code or "",
				grade or "",
				equipment or "",
				exterior or "",
				interior or "",
				built_month or "",
				vin_region or "",
				int(n),
			)
			for (
				year,
				key,
				manufacturer,
				model,
				trim,
				model_code,
				grade,
				equipment,
				exterior,
				interior,
				built_month,
				vin_region,
				n,
			) in rows
		)

	def _summary_is_new(self) -> bool:
		"""Whether the counts were made after the newest car was loaded. A record that was emptied has none."""
		return bool(
			self._rows("SELECT 1 FROM SummaryStamp WHERE NewestCar = (SELECT MAX(ID) FROM Production)", ())
		)

	def stats_catalogue(self) -> Catalogue:
		"""The maker's labels the stats page needs: grade texts and destinations, the market items of the export
		option codes, paint aliases, and paint and interior names."""
		grades: dict[tuple[str, str], str] = {}
		destinations: dict[tuple[str, str], str] = {}
		for model_code, grade, description, destination in self._rows(
			"SELECT ModelCode, Classification, Description, Destination FROM ClassificationLabel "
			"WHERE Language = %s ORDER BY Source DESC",
			(LANGUAGE,),
		):
			key = (model_code.strip(), grade.strip())
			grades.setdefault(key, description)
			if destination_code(destination):
				destinations.setdefault(key, destination_code(destination))
		spec_items = {
			code: description
			for code, description in self._rows(
				"SELECT ItemCode, Description FROM OptionItem WHERE Language = %s AND Description LIKE %s "
				"ORDER BY Source DESC",
				(LANGUAGE, "% SPEC%"),
			)
		}
		market_items: dict[tuple[str, str, str], set[str]] = {}
		for model_code, option, grade, items in self._rows(
			"SELECT ModelCode, OptionCode, Classification, Items FROM OptionContent WHERE Source = %s",
			(self.platform.market_items_source,),
		):
			named = {spec_items[i] for i in (items or "").split(",") if i in spec_items}
			market_items.setdefault((model_code.strip(), option.strip(), grade.strip()), set()).update(named)
		option_items: dict[tuple[str, str, str, str], tuple[str, ...]] = {}
		for model_code, option, grade, year, items in self._rows(
			"SELECT ModelCode, OptionCode, Classification, ModelYear, Items FROM OptionContent "
			"ORDER BY Source DESC, StartDate",
			(),
		):
			option_items.setdefault(
				(model_code.strip(), option.strip(), grade.strip(), year.strip()),
				tuple(i for i in (items or "").split(",") if i),
			)
		item_names: dict[str, str] = {}
		for code, description in self._rows(
			"SELECT ItemCode, Description FROM OptionItem WHERE Language = %s ORDER BY Source DESC",
			(LANGUAGE,),
		):
			item_names.setdefault(code.strip(), description)
		return Catalogue(
			option_items=option_items,
			item_names=item_names,
			grades=grades,
			destinations=destinations,
			market_items={key: tuple(sorted(found)) for key, found in market_items.items()},
			paint_aliases=self._paint_aliases(),
			paint_names={c.strip(): d for c, d in self._descriptions("paint").items()},
			interior_names={c.strip(): d for c, d in self._descriptions("interior").items()},
			name_sources={kind: self._sources(query) for kind, query in NAME_SOURCES.items()},
			own_markets=self._own_markets(
				{(model_code, option) for model_code, option, _, _ in option_items}
			),
		)

	def _own_markets(self, known: set[tuple[str, str]]) -> dict[tuple[str, str], tuple[str, ...]]:
		"""The market items in the own lists of an option code's cars, by the rule that decodes its contents, for the
		codes that no catalogue entry explains."""
		lists: dict[tuple[str, str], dict[str, str]] = {}
		for vin, model_code, option, features in self._rows(
			"SELECT v.VIN, p.ModelCode, v.OptionCode, v.Features FROM VehicleOption v "
			"JOIN Production p ON p.VIN = v.VIN WHERE v.OptionCode = p.Equipment ORDER BY v.VIN, v.Source DESC",
			(),
		):
			code = ((model_code or "").strip(), option.strip())
			if code not in known:
				lists.setdefault(code, {}).setdefault(vin, features)  # a car's newest list
		found = {
			code: tuple(
				item.description
				for item in catalogue_items((f.strip() for f in own.split("|")) for own in cars.values())
				if item.decoded and self.platform.names_a_market(item.description)
			)
			for code, cars in lists.items()
		}
		return {code: named for code, named in found.items() if named}

	def _sources(self, query: str) -> tuple[str, ...]:
		"""Each source once; a name found in two catalogues names both ("Catalogue 2008, Catalogue 2007")."""
		named = (part for (source,) in self._rows(query, ()) for part in (source or "").split(", "))
		return tuple(sorted({source for source in named if source}))

	# Car search on the stats page (search.py): every provenance, full VINs, region named as the charts name it.

	def search_cars(self, query: SearchQuery) -> tuple[tuple[FoundCar, ...], int, bool]:
		"""One page of the cars matching `query`, the number matching, and whether the scan was cut short."""
		cars, truncated = self.matching_cars(query)
		start = (query.page - 1) * PAGE_SIZE
		return tuple(cars[start : start + PAGE_SIZE]), len(cars), truncated

	def breakdown_names(self, maker: str = "") -> dict[str, dict[str, str]]:
		"""Display names for a search breakdown: paint and interior names, grade texts by 'model code grade'. Where all
		cars found are of one `maker`, a paint has that maker's name for it."""
		catalogue = self.stats_catalogue()
		names = self._first_names(maker) if maker else catalogue.paint_names
		plain = {code: names[paint] for code, paint in catalogue.paint_aliases.items() if paint in names}
		return {
			"paint": {**plain, **names},  # an "A" form without a name of its own has its paint code's
			"interior": dict(catalogue.interior_names),
			"grade": {f"{m} {g}": text for (m, g), text in catalogue.grades.items()},
		}

	def matching_cars(self, query: SearchQuery) -> tuple[list[FoundCar], bool]:
		"""Every car matching `query` (at most MAX_SCAN read), in the query's order, and whether the scan was cut
		short."""
		where: list[str] = ["1 = 1"]
		params: list[object] = []
		if query.text:
			where.append("(p.VIN LIKE %s OR p.Exterior = %s OR p.Interior = %s OR p.Equipment = %s)")
			params += [f"%{query.text}%", query.text, query.text, query.text]
		if query.models:
			where.append("m.Model IN (" + ", ".join(["%s"] * len(query.models)) + ")")
			params += list(query.models)
		if query.year_from or query.year_to:
			years = query.model_years()
			if not years:
				return [], False
			where.append("p.ModelYear IN (" + ", ".join(["%s"] * len(years)) + ")")
			params += list(years)
		if query.paint:
			family = (query.paint,) if query.exact_paint else self.paint_family(query.paint)
			where.append("p.Exterior IN (" + ", ".join(["%s"] * len(family)) + ")")
			params += list(family)
		if query.interior:
			where.append("p.Interior = %s")
			params.append(query.interior)
		if query.option:
			where.append("p.Equipment = %s")
			params.append(query.option)
		if query.series:
			where.append(f"p.{self.markets[query.series]}")  # the conditions start with the Model column
		if query.lines:
			where.append("p.Model IN (" + ", ".join(["%s"] * len(query.lines)) + ")")
			params += list(query.lines)
		if query.built_from and query.built_from == query.built_to:
			# One production period or month: an indexed equality or prefix.
			where.append(
				"p.DateOfManufacture = %s" if len(query.built_from) == 5 else "p.DateOfManufacture LIKE %s"
			)
			params.append(query.built_from if len(query.built_from) == 5 else f"{query.built_from}%")
		elif query.built_from and query.built_to and (query.built_from < "50") == (query.built_to < "50"):
			# A range within one century: narrowed in SQL so the scan limit isn't spent on other years (the exact
			# bounds are applied below, as for a range running across 2000).
			where.append("p.DateOfManufacture BETWEEN %s AND %s")
			params += [query.built_from, f"{query.built_to}9"]
		rows = self._rows(
			"SELECT p.VIN, p.ModelYear, p.Model, m.Manufacturer, m.Model, m.Trim, p.ModelCode, p.Classification, "
			"p.Equipment, p.Exterior, p.Interior, p.DateOfManufacture, p.Provenance FROM Production p "
			f"LEFT JOIN Model m ON m.ModelCode = p.Model WHERE {' AND '.join(where)} "
			# Calendar order: a 2000 car ('00') after the 1990s.
			f"ORDER BY CASE WHEN p.ModelYear < '50' THEN 1 ELSE 0 END, p.ModelYear, p.VIN LIMIT {MAX_SCAN + 1}",
			tuple(params),
		)
		truncated = len(rows) > MAX_SCAN
		rows = rows[:MAX_SCAN]
		catalogue = self.stats_catalogue()
		digits = destination_digits(catalogue.destinations, self.platform)
		cars: list[FoundCar] = []
		for row in rows:
			key, model_code, grade, option = (
				row[2],
				(row[6] or "").strip(),
				(row[7] or "").strip(),
				(row[8] or "").strip(),
			)
			region = self.platform.region_of(
				key,
				row[0][:1],
				catalogue.destination(model_code, grade, digits, self.platform.destination_digit),
				catalogue.markets(model_code, option, grade),
				catalogue.grade(model_code, grade),
			)
			if query.regions and region.name not in query.regions:
				continue
			if query.markets and region.market not in query.markets:
				continue
			if (query.built_from or query.built_to) and not in_built_range(
				(row[11] or "").strip(), query.built_from, query.built_to
			):
				continue
			cars.append(found_car(row, region))
		return sorted_cars(cars, query), truncated

	def missing_ranges(self, query: SearchQuery) -> tuple[tuple[MissingEntry, ...], int]:
		"""The known missing VIN ranges a search covers (for a full VIN not on record, a serial, or "missing only"),
		at most MISSING_MAX, and how many there are."""
		entries = self._missing(query)
		return entries[:MISSING_MAX], len(entries)

	def missing_summary(self, query: SearchQuery) -> tuple[MissingGroup, ...]:
		"""Every known missing range a search covers, summed by market and model year."""
		return missing_groups(list(self._missing(query)))

	def _missing(self, query: SearchQuery) -> tuple[MissingEntry, ...]:
		rules = self.platform.missing
		named = rules.searched(query.text) if query.text else None
		if not named and not query.missing_only:
			return ()
		markets = rules.markets(query)
		if named and named.market:
			markets = tuple(m for m in markets if m == named.market)
		if not markets:
			return ()
		whole = named.key if named else ""
		if whole and self._one("SELECT 1 FROM Production WHERE VIN = %s", (whole,)):
			return ()  # on record: not missing
		where: list[str] = ["Market IN (" + ", ".join(["%s"] * len(markets)) + ")"]
		params: list[object] = list(markets)
		if query.year_from or query.year_to:
			years = list(query.model_years())
			if not years:
				return ()
			undated = not rules.undated_years.isdisjoint(years)
			where.append("(ModelYear IN (" + ", ".join(["%s"] * len(years)) + ") OR ModelYear = %s)")
			params += [*years, "" if undated else "-"]
		if named:
			where.append("FirstSerial <= %s AND LastSerial >= %s")
			params += [named.serial, named.serial]
			if named.model_year is not None:
				where.append("ModelYear = %s")
				params.append(named.model_year)
			if named.pattern is not None:
				where.append("VinPattern = %s")
				params.append(named.pattern)
		rows = self._rows(
			"SELECT Market, ModelYear, VinPattern, FirstSerial, LastSerial, Note FROM MissingRange "
			f"WHERE {' AND '.join(where)} ORDER BY Market DESC, ModelYear, FirstSerial",
			tuple(params),
		)
		return tuple(missing_entry(row, whole if named else "") for row in rows)

	def stories_told(self, raw: str) -> tuple[tuple[str, str, str], ...]:
		"""The logged lookups (time, VIN, name) of a whole VIN or of a part of a name, newest first; none without
		enough to search for (told_search)."""
		wanted = told_search(raw, self.platform)
		if not wanted:
			return ()
		kind, word = wanted
		where = "VIN = %s"
		if kind == "Name":
			where = "Name LIKE %s ESCAPE '!'"
			for special in "!%_":
				word = word.replace(special, f"!{special}")
			word = f"%{word}%"
		rows = self._rows(
			f"SELECT Time, VIN, Name FROM StoriesTold WHERE {where} ORDER BY Time DESC, ID DESC LIMIT %s",
			(word, TOLD_MAX),
		)
		return tuple((str(at), vin.strip(), name) for at, vin, name in rows)

	def record_story(self, vin: str, name: str, at: datetime) -> None:
		"""Log a story told, as the original storyteller did: the VIN, the visitor's name, the hour and the time."""
		cursor = self.connection.cursor()
		try:
			cursor.execute(
				"INSERT INTO StoriesTold (VIN, Name, DateHour, Time) VALUES (%s, %s, %s, %s)".replace(
					"%s", self.placeholder
				),
				(vin, name, at.replace(minute=0, second=0, microsecond=0), at.replace(microsecond=0)),
			)
		finally:
			cursor.close()
		self.connection.commit()
