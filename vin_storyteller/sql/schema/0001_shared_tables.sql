-- SPDX-License-Identifier: AGPL-3.0-or-later
-- The tables every platform's production record has. A new platform's database starts from this file; the platform's
-- own files then bring its data. A platform with no record of its own vehicles leaves Production empty.
--
-- Codes are as the maker writes them, hyphens included. A name says where it comes from: Provenance names the source
-- and Basis gives the evidence in words. 'MISSING' stands for a code nobody has deciphered yet.
CREATE TABLE Model (
	ModelCode VARCHAR(4) PRIMARY KEY,
	Manufacturer VARCHAR(30),
	Model VARCHAR(40),
	Trim VARCHAR(40),
	Provenance VARCHAR(60) NOT NULL DEFAULT ''
);

-- One row for each vehicle. VIN is the number as the platform's profile stores it, whatever its kind; DateOfManufacture
-- is YYMMP (P = the third of the month), YYMM where only the month is known, or empty.
CREATE TABLE Production (
	ID INTEGER PRIMARY KEY {autoincrement},
	SerialNumber VARCHAR(12) NOT NULL,
	VIN VARCHAR(24) NOT NULL,
	Model VARCHAR(4) NOT NULL,
	ModelCode VARCHAR(7) NOT NULL,
	Classification VARCHAR(12) NOT NULL,
	Equipment VARCHAR(12) NOT NULL,
	Exterior VARCHAR(12) NOT NULL,
	Interior VARCHAR(12) NOT NULL,
	DateOfManufacture VARCHAR(5) NOT NULL,
	ModelYear CHAR(2) NOT NULL,
	Provenance VARCHAR(30) NOT NULL
);

-- What the record says of a vehicle beyond the columns above, by the names its platform's profile gives (a truck's cab,
-- box, wheelbase, axle ratio).
CREATE TABLE BuildFact (
	VIN VARCHAR(24) NOT NULL,
	Fact VARCHAR(30) NOT NULL,
	Value VARCHAR(60) NOT NULL,
	PRIMARY KEY (VIN, Fact)
);

-- The option codes a vehicle carries, where it has a list of them. A platform whose vehicles have one code that stands
-- for a set keeps it in Production.Equipment, and what the set holds in OptionContent.
CREATE TABLE CarOption (
	VIN VARCHAR(24) NOT NULL,
	OptionCode VARCHAR(12) NOT NULL,
	PRIMARY KEY (VIN, OptionCode)
);

-- A paint's name, one row for each maker that named it.
CREATE TABLE PaintName (
	ExteriorCode VARCHAR(12) NOT NULL,
	Manufacturer VARCHAR(30) NOT NULL,
	Description VARCHAR(60) NOT NULL,
	Provenance VARCHAR(60) NOT NULL DEFAULT '',
	Basis VARCHAR(400) NOT NULL DEFAULT '',
	PRIMARY KEY (ExteriorCode, Manufacturer)
);

-- Codes that name the same paint: Code is counted under PaintCode.
CREATE TABLE PaintAlias (
	Code VARCHAR(12) PRIMARY KEY,
	PaintCode VARCHAR(12) NOT NULL,
	Source VARCHAR(30) NOT NULL
);

CREATE TABLE Interior (
	InteriorCode VARCHAR(12) PRIMARY KEY,
	Description VARCHAR(60) NOT NULL,
	Provenance VARCHAR(60) NOT NULL DEFAULT '',
	Basis VARCHAR(400) NOT NULL DEFAULT ''
);

CREATE TABLE Equipment (
	EquipmentCode VARCHAR(12) PRIMARY KEY,
	Description VARCHAR(100) NOT NULL,
	Provenance VARCHAR(60) NOT NULL DEFAULT '',
	Basis VARCHAR(400) NOT NULL DEFAULT ''
);

-- What the maker's catalogues say its grade and option codes mean, for each source and language.
CREATE TABLE ClassificationLabel (
	Source VARCHAR(30) NOT NULL,
	ModelCode VARCHAR(7) NOT NULL,
	Classification VARCHAR(12) NOT NULL,
	Language CHAR(2) NOT NULL,
	Description VARCHAR(200) NOT NULL,
	Destination VARCHAR(12) NOT NULL DEFAULT '',
	PRIMARY KEY (Source, ModelCode, Classification, Language)
);

CREATE TABLE OptionContent (
	Source VARCHAR(30) NOT NULL,
	ModelCode VARCHAR(7) NOT NULL,
	OptionCode VARCHAR(12) NOT NULL,
	Classification VARCHAR(12) NOT NULL,
	ModelYear CHAR(2) NOT NULL,
	StartDate CHAR(7) NOT NULL,
	EndDate CHAR(7) NOT NULL,
	Items VARCHAR(255) NOT NULL,
	PRIMARY KEY (Source, ModelCode, OptionCode, Classification, ModelYear, StartDate)
);

CREATE TABLE OptionItem (
	Source VARCHAR(30) NOT NULL,
	ItemCode VARCHAR(12) NOT NULL,
	Language CHAR(2) NOT NULL,
	Description VARCHAR(200) NOT NULL,
	PRIMARY KEY (Source, ItemCode, Language)
);

-- Factory-fitted equipment that is no option, by grade and build date.
CREATE TABLE FactoryFeature (
	Source VARCHAR(30) NOT NULL,
	ModelCode VARCHAR(7) NOT NULL,
	Classification VARCHAR(12) NOT NULL,
	StartDate CHAR(7) NOT NULL,
	EndDate CHAR(7) NOT NULL,
	OptionItem VARCHAR(12) NOT NULL DEFAULT '',
	Feature VARCHAR(100) NOT NULL,
	PRIMARY KEY (Source, ModelCode, Classification, StartDate, OptionItem, Feature)
);

-- A vehicle's own option list as an online parts catalogue gave it.
CREATE TABLE VehicleOption (
	VIN VARCHAR(24) NOT NULL,
	Source VARCHAR(30) NOT NULL,
	OptionCode VARCHAR(12) NOT NULL DEFAULT '',
	Features VARCHAR(1000) NOT NULL,
	URL VARCHAR(255) NOT NULL DEFAULT '',
	ReadOn CHAR(10) NOT NULL DEFAULT '',
	PRIMARY KEY (VIN, Source)
);

-- The first build of each model year, for a market that has no model years of its own.
CREATE TABLE ModelYearStart (
	ModelYear CHAR(2) PRIMARY KEY,
	FirstBuilt CHAR(5) NOT NULL,
	Basis VARCHAR(80) NOT NULL
);

-- What an identifying number's position, a label's field or an option code means, a row for each source and span of
-- model years. Correction puts right a source's own text, which Meaning keeps. 'decoded' is a code a VIN decoder explains
-- without showing that such a vehicle was built.
CREATE TABLE CodeMeaning (
	ID INTEGER PRIMARY KEY {autoincrement},
	Field VARCHAR(40) NOT NULL,
	Code VARCHAR(24) NOT NULL,
	Meaning VARCHAR(255) NOT NULL,
	FirstYear CHAR(4) NOT NULL DEFAULT '',
	LastYear CHAR(4) NOT NULL DEFAULT '',
	AppliesTo VARCHAR(120) NOT NULL DEFAULT '',
	Correction VARCHAR(255) NOT NULL DEFAULT '',
	Source VARCHAR(255) NOT NULL,
	Status VARCHAR(12) NOT NULL,
	CHECK (Status IN ('confirmed', 'decoded', 'reported', 'unconfirmed'))
);

-- What a span of serial numbers under one prefix was, for a platform whose vehicles have no record of their own. An
-- empty Model is a span no vehicle was given. Dates are YYYY, YYYY-MM or YYYY-MM-DD, as precise as the source.
CREATE TABLE NumberRange (
	ID INTEGER PRIMARY KEY {autoincrement},
	Prefix VARCHAR(17) NOT NULL,
	FirstSerial INTEGER NOT NULL,
	LastSerial INTEGER NOT NULL,
	Model VARCHAR(40) NOT NULL DEFAULT '',
	BuiltFrom VARCHAR(10) NOT NULL DEFAULT '',
	BuiltTo VARCHAR(10) NOT NULL DEFAULT '',
	ModelYear CHAR(4) NOT NULL DEFAULT '',
	WhatChanged VARCHAR(400) NOT NULL DEFAULT '',
	Approximate INTEGER NOT NULL DEFAULT 0,
	Source VARCHAR(255) NOT NULL,
	Disagreement VARCHAR(400) NOT NULL DEFAULT '',
	Status VARCHAR(12) NOT NULL,
	CHECK (Status IN ('confirmed', 'reported', 'unconfirmed'))
);

-- Serial numbers known to be missing from the factory record.
CREATE TABLE MissingRange (
	ID INTEGER PRIMARY KEY {autoincrement},
	Market VARCHAR(10) NOT NULL,
	ModelYear CHAR(2) NOT NULL,
	VinPattern VARCHAR(24) NOT NULL,
	FirstSerial VARCHAR(12) NOT NULL,
	LastSerial VARCHAR(12) NOT NULL,
	Note VARCHAR(200) NOT NULL DEFAULT ''
);

-- What is known about a vehicle after it left the factory.
CREATE TABLE VehicleHistory (
	ID INTEGER PRIMARY KEY {autoincrement},
	VIN VARCHAR(24) NOT NULL,
	RecordType VARCHAR(20) NOT NULL,
	Title VARCHAR(200) NOT NULL,
	URL VARCHAR(2048),
	RecordDate DATE,
	Source VARCHAR(100),
	Notes TEXT,
	Provenance VARCHAR(100) NOT NULL,
	CreatedAt TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
	CHECK (RecordType IN ('auction', 'photo', 'sale', 'registration', 'service', 'article', 'other'))
);

CREATE TABLE StoriesTold (
	ID INTEGER PRIMARY KEY {autoincrement},
	VIN VARCHAR(24) NOT NULL,
	Name VARCHAR(100) NOT NULL,
	DateHour DATETIME NOT NULL,
	Time DATETIME NOT NULL
);

CREATE INDEX idx_production_vin ON Production (VIN);
CREATE INDEX idx_production_year_serial ON Production (ModelYear, SerialNumber);
CREATE INDEX idx_production_line ON Production (ModelYear, Model, ModelCode, SerialNumber);
CREATE INDEX idx_production_spec ON Production (ModelYear, Model, ModelCode, Interior, Exterior, Equipment, SerialNumber);
CREATE INDEX idx_production_built ON Production (DateOfManufacture);
CREATE INDEX idx_production_colours ON Production (Exterior, Interior, ModelYear);
CREATE INDEX idx_production_interior ON Production (Interior);
CREATE INDEX idx_production_equipment ON Production (Equipment, ModelCode);
CREATE INDEX idx_car_option ON CarOption (OptionCode);
CREATE INDEX idx_build_fact ON BuildFact (Fact, Value);
CREATE INDEX idx_code_meaning ON CodeMeaning (Field, Code);
CREATE INDEX idx_number_range ON NumberRange (Prefix, FirstSerial);
CREATE INDEX idx_missing_range ON MissingRange (Market, ModelYear, FirstSerial);
CREATE INDEX idx_history_vin ON VehicleHistory (VIN, RecordDate)
