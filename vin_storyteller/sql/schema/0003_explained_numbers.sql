-- SPDX-License-Identifier: AGPL-3.0-or-later
-- For cars that no factory record lists one by one (explain.py). NumberRange says what a run of serials was, CodeMeaning
-- what a code meant. A row says where it is from and how sure it is: confirmed, reported or unconfirmed.
CREATE TABLE IF NOT EXISTS NumberRange (
	ID INTEGER PRIMARY KEY {autoincrement},
	Prefix VARCHAR(12) NOT NULL,
	FirstSerial INTEGER NOT NULL,
	LastSerial INTEGER NOT NULL,
	Model VARCHAR(100) NOT NULL DEFAULT '',
	ModelYear VARCHAR(4) NOT NULL DEFAULT '',
	BuiltFrom VARCHAR(10) NOT NULL DEFAULT '',
	BuiltTo VARCHAR(10) NOT NULL DEFAULT '',
	Note VARCHAR(500) NOT NULL DEFAULT '',
	NoCar INTEGER NOT NULL DEFAULT 0,
	Approximate INTEGER NOT NULL DEFAULT 0,
	Source VARCHAR(200) NOT NULL,
	Status VARCHAR(12) NOT NULL
);

CREATE INDEX IF NOT EXISTS NumberRangePrefix ON NumberRange (Prefix, FirstSerial);

CREATE TABLE IF NOT EXISTS CodeMeaning (
	ID INTEGER PRIMARY KEY {autoincrement},
	Field VARCHAR(30) NOT NULL,
	Code VARCHAR(30) NOT NULL,
	Meaning VARCHAR(300) NOT NULL,
	FirstYear VARCHAR(4) NOT NULL DEFAULT '',
	LastYear VARCHAR(4) NOT NULL DEFAULT '',
	AppliesTo VARCHAR(60) NOT NULL DEFAULT '',
	Correction VARCHAR(500) NOT NULL DEFAULT '',
	Source VARCHAR(200) NOT NULL,
	Status VARCHAR(12) NOT NULL
);

CREATE INDEX IF NOT EXISTS CodeMeaningCode ON CodeMeaning (Field, Code)
