-- SPDX-License-Identifier: AGPL-3.0-or-later
-- The statistics page's counts, made once after every load of data (summary.py), so that a visit doesn't count millions of
-- cars. SummaryStamp has one row: the newest car's ID when the counts were made, and how many cars there were.
CREATE TABLE IF NOT EXISTS ProductionSummary (
	ID INTEGER PRIMARY KEY {autoincrement},
	ModelYear CHAR(2) NOT NULL,
	Model VARCHAR(4) NOT NULL,
	ModelCode VARCHAR(7) NOT NULL,
	Classification VARCHAR(12) NOT NULL,
	Equipment VARCHAR(12) NOT NULL,
	Exterior VARCHAR(12) NOT NULL,
	Interior VARCHAR(12) NOT NULL,
	BuiltMonth VARCHAR(4) NOT NULL,
	VinRegion CHAR(1) NOT NULL,
	Cars INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS SummaryStamp (
	NewestCar INTEGER NOT NULL,
	Cars INTEGER NOT NULL,
	MadeAt TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
)
