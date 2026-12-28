-- SPDX-License-Identifier: AGPL-3.0-or-later
-- Paint names one row for each maker, as the shared tables have them (sql/schema), so any make fits. The app reads
-- PaintName from here on. Exterior stays as it was, for a version of the app from before this one.
CREATE TABLE PaintName (
	ExteriorCode VARCHAR(12) NOT NULL,
	Manufacturer VARCHAR(30) NOT NULL,
	Description VARCHAR(60) NOT NULL,
	Provenance VARCHAR(60) NOT NULL DEFAULT '',
	Basis VARCHAR(400) NOT NULL DEFAULT '',
	PRIMARY KEY (ExteriorCode, Manufacturer)
);

INSERT INTO PaintName (ExteriorCode, Manufacturer, Description, Provenance)
SELECT ExteriorCode, 'Mitsubishi', MitsubishiDescription, MitsubishiProvenance FROM Exterior
WHERE MitsubishiDescription NOT IN ('', 'MISSING');
INSERT INTO PaintName (ExteriorCode, Manufacturer, Description, Provenance)
SELECT ExteriorCode, 'Dodge', DodgeDescription, DodgeProvenance FROM Exterior
WHERE DodgeDescription NOT IN ('', 'MISSING');

-- The other shared tables this record had not. 3S keeps them empty: every car here has its own factory record.
CREATE TABLE BuildFact (
	VIN VARCHAR(24) NOT NULL,
	Fact VARCHAR(30) NOT NULL,
	Value VARCHAR(60) NOT NULL,
	PRIMARY KEY (VIN, Fact)
);

CREATE TABLE CarOption (
	VIN VARCHAR(24) NOT NULL,
	OptionCode VARCHAR(12) NOT NULL,
	PRIMARY KEY (VIN, OptionCode)
);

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

CREATE INDEX idx_car_option ON CarOption (OptionCode);
CREATE INDEX idx_build_fact ON BuildFact (Fact, Value);
CREATE INDEX idx_code_meaning ON CodeMeaning (Field, Code);
CREATE INDEX idx_number_range ON NumberRange (Prefix, FirstSerial)
