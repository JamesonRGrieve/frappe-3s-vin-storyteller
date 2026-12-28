-- SPDX-License-Identifier: AGPL-3.0-or-later
-- A car's place in its year, its line and its colours, in a record of millions: each index holds every column that its
-- counts read, so the cars themselves aren't.
CREATE INDEX idx_production_place ON Production (ModelYear, DateOfManufacture, VIN, Model, Provenance);
CREATE INDEX idx_production_run ON Production (ModelYear, Model, ModelCode, SerialNumber, DateOfManufacture, Provenance);
CREATE INDEX idx_production_colour_run ON Production (ModelYear, Model, ModelCode, Exterior, Interior, Equipment, SerialNumber, Provenance)
