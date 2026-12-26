-- SPDX-License-Identifier: AGPL-3.0-or-later
-- Where each name in the label tables comes from, and the researched interior colours (operator, 2026-12-26: written
-- to the record, each with its own provenance).
--
-- The CODES on a car are Mitsubishi's (Production.Provenance names the catalogue build). The NAMES are not: neither
-- CAPS nor ASA holds a paint or trim name. A name that was in the record before sources were kept, and that no
-- document we hold confirms, is therefore 'Not recorded' and never credited to a factory catalogue.
--
-- Interior.Provenance is one of:
--   Factory document            a window sticker, equipment list or build record of a car with the code
--   ASA <build>                 the colour Mitsubishi's parts catalogue lists the code's seat parts in
--   Seller listings             agreeing auction descriptions of cars with the code
--   3sgto.org storyteller       the earlier storyteller's own interior table
--   US trim letter (inferred)   no evidence for the code itself, only for its trim letter: shown as likely
--   Not recorded                as above
-- Basis is the evidence in words. Only a blank or MISSING description is filled: no existing name is changed.
ALTER TABLE Interior ADD COLUMN Provenance VARCHAR(60) NOT NULL DEFAULT '';
ALTER TABLE Interior ADD COLUMN Basis VARCHAR(400) NOT NULL DEFAULT '';
ALTER TABLE Equipment ADD COLUMN Provenance VARCHAR(60) NOT NULL DEFAULT '';
ALTER TABLE Equipment ADD COLUMN Basis VARCHAR(400) NOT NULL DEFAULT '';
ALTER TABLE Exterior ADD COLUMN MitsubishiProvenance VARCHAR(60) NOT NULL DEFAULT '';
ALTER TABLE Exterior ADD COLUMN DodgeProvenance VARCHAR(60) NOT NULL DEFAULT '';
ALTER TABLE Model ADD COLUMN Provenance VARCHAR(60) NOT NULL DEFAULT '';

UPDATE Interior SET Provenance = 'Not recorded' WHERE Description NOT IN ('', 'MISSING');
UPDATE Equipment SET Provenance = 'Not recorded' WHERE Description NOT IN ('', 'MISSING');
UPDATE Exterior SET MitsubishiProvenance = 'Not recorded' WHERE MitsubishiDescription NOT IN ('', 'MISSING');
UPDATE Exterior SET DodgeProvenance = 'Not recorded' WHERE DodgeDescription NOT IN ('', 'MISSING');

-- The Dodge names that Dodge's own 1994 Stealth brochure (Exterior Colors chart, form 74-3838-9410) prints the same.
UPDATE Exterior SET DodgeProvenance = '1994 Dodge Stealth brochure'
WHERE (ExteriorCode = 'X94' AND DodgeDescription = 'Jet Black')
OR (ExteriorCode = 'W29' AND DodgeDescription = 'Grayish White Pearl')
OR (ExteriorCode = 'W32' AND DodgeDescription = 'Brilliant White')
OR (ExteriorCode = 'B34' AND DodgeDescription = 'Dark Blue Pearl');

-- The model lines. CAPS holds no trim line: Michael Reid's 2001 production data read it from the VIN.
UPDATE Model SET Provenance = 'Not recorded';
UPDATE Model SET Provenance = 'Michael Reid 2001 (from the VIN)'
WHERE ModelCode IN ('SB', 'ES', 'RT', 'RL', 'TT', '3B', 'SL', 'VR', 'SS', 'VS');
UPDATE Model SET Provenance = 'ASA Japan 2008' WHERE ModelCode IN ('G5', 'G6');
UPDATE Model SET Provenance = 'ASA General 2008' WHERE ModelCode IN ('EL', 'ER');
UPDATE Model SET Provenance = 'Owner listings' WHERE ModelCode = 'AU';

-- The researched interior colours.
-- Export codes that cars on record carry but the table never listed.
INSERT INTO Interior (InteriorCode, Description)
SELECT DISTINCT p.Interior, 'MISSING' FROM Production p LEFT JOIN Interior i ON i.InteriorCode = p.Interior
WHERE i.InteriorCode IS NULL AND p.Interior IN ('04T', '14D', '20J', '40A', '50A', '87J', '88X', '98P', '98X');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 88 of the 88 seat parts for 01P are listed BLACK'
WHERE InteriorCode = '01P' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 94 of the 94 seat parts for 01X are listed BLACK'
WHERE InteriorCode = '01X' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 44 of the 44 seat parts for 02P are listed BLACK'
WHERE InteriorCode = '02P' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 44 of the 44 seat parts for 02X are listed BLACK'
WHERE InteriorCode = '02X' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Red', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 74 of the 246 seat parts for 03A are listed RED/D-GRY, the others D-GRAY (172)'
WHERE InteriorCode = '03A' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA Japan 2008, ASA USA 2007', Basis = 'ASA parts catalogues (A018K450A, BUM8K009A+B528K409A): 453 of the 453 seat parts for 03H are listed D-GRAY'
WHERE InteriorCode = '03H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Red', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 161 of the 535 seat parts for 04A are listed RED/D-GRY, the others D-GRAY (374)'
WHERE InteriorCode = '04A' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Gray', Provenance = 'Seller listings', Basis = '2 of 2 Bring a Trailer / Cars & Bids listings for cars with this code describe it so (e.g. Gray Cloth Upholstery)'
WHERE InteriorCode = '04H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA General 2008', Basis = 'ASA parts catalogues (B808K409A+BNB8K408A): 138 of the 138 seat parts for 04T are listed D-GRAY'
WHERE InteriorCode = '04T' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Red', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 26 of the 86 seat parts for 04U are listed RED/D-GRY, the others D-GRAY (60)'
WHERE InteriorCode = '04U' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Ivory', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter D: every named, catalogued or listed US D interior is ivory'
WHERE InteriorCode = '05D' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter H: every named, catalogued or listed US H interior is charcoal'
WHERE InteriorCode = '05H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Ivory', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter D: every named, catalogued or listed US D interior is ivory'
WHERE InteriorCode = '06D' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black & Tan', Provenance = 'Factory document', Basis = '1 factory document(s): Dodge window sticker: "Interior Color: Black & Tan, Seats - Leather & Vinyl Front Buckets" (1996 Stealth R/T Turbo)'
WHERE InteriorCode = '06E' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter H: every named, catalogued or listed US H interior is charcoal'
WHERE InteriorCode = '06H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 44 of the 44 seat parts for 06J are listed BLACK'
WHERE InteriorCode = '06J' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 132 of the 132 seat parts for 06P are listed BLACK'
WHERE InteriorCode = '06P' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Ivory', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter D: every named, catalogued or listed US D interior is ivory'
WHERE InteriorCode = '07D' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter H: every named, catalogued or listed US H interior is charcoal'
WHERE InteriorCode = '07H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 138 of the 138 seat parts for 07J are listed BLACK'
WHERE InteriorCode = '07J' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 264 of the 264 seat parts for 07P are listed BLACK'
WHERE InteriorCode = '07P' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Ivory', Provenance = '3sgto.org storyteller', Basis = 'legacy 3sgto.org storyteller Interior table: (Dodge) Ivory Cloth, Power Seats'
WHERE InteriorCode = '08D' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Red', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 91 of the 306 seat parts for 09A are listed RED/D-GRY, the others D-GRAY (215)'
WHERE InteriorCode = '09A' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 263 of the 263 seat parts for 09H are listed D-GRAY'
WHERE InteriorCode = '09H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Red', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 26 of the 88 seat parts for 09U are listed RED/D-GRY, the others D-GRAY (62)'
WHERE InteriorCode = '09U' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Red', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 91 of the 306 seat parts for 10A are listed RED/D-GRY, the others D-GRAY (215)'
WHERE InteriorCode = '10A' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Gray', Provenance = 'Seller listings', Basis = '2 of 2 Bring a Trailer / Cars & Bids listings for cars with this code describe it so (e.g. Gray Cloth Upholstery)'
WHERE InteriorCode = '10H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 80 of the 88 seat parts for 11S are listed BEIGE, the others BLACK (8)'
WHERE InteriorCode = '11S' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 88 of the 88 seat parts for 11X are listed BLACK'
WHERE InteriorCode = '11X' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 80 of the 88 seat parts for 12S are listed BEIGE, the others BLACK (8)'
WHERE InteriorCode = '12S' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 88 of the 88 seat parts for 12X are listed BLACK'
WHERE InteriorCode = '12X' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'Factory document', Basis = '1 factory document(s): Mitsubishi window sticker: "TAN LEATHER INTERIOR" (1996 3000GT VR-4)'
WHERE InteriorCode = '13E' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 44 of the 44 seat parts for 13H are listed D-GRAY'
WHERE InteriorCode = '13H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 172 of the 172 seat parts for 13J are listed BLACK'
WHERE InteriorCode = '13J' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 76 of the 240 seat parts for 13T are listed L-BEIGE, the others D-GRAY (158), BEIGE (6)'
WHERE InteriorCode = '13T' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Red', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 13 of the 43 seat parts for 13U are listed M-RED/D-GRY, the others D-GRAY (30)'
WHERE InteriorCode = '13U' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA Japan 2008, ASA USA 2007', Basis = 'ASA parts catalogues (A018K450A, BUM8K009A+B528K409A): 496 of the 496 seat parts for 13W are listed D-GRAY'
WHERE InteriorCode = '13W' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 129 of the 129 seat parts for 13X are listed BLACK'
WHERE InteriorCode = '13X' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA General 2008', Basis = 'ASA parts catalogues (B808K409A+BNB8K408A): 142 of the 142 seat parts for 14D are listed D-GRAY'
WHERE InteriorCode = '14D' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 78 of the 86 seat parts for 14E are listed BEIGE, the others BLACK (8)'
WHERE InteriorCode = '14E' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 44 of the 44 seat parts for 14H are listed D-GRAY'
WHERE InteriorCode = '14H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 86 of the 86 seat parts for 14J are listed BLACK'
WHERE InteriorCode = '14J' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Ivory', Provenance = 'Seller listings', Basis = '12 of 18 Bring a Trailer / Cars & Bids listings for cars with this code describe it so (e.g. Beige Leather Upholstery)'
WHERE InteriorCode = '14T' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Red', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 26 of the 86 seat parts for 14U are listed M-RED/D-GRY, the others D-GRAY (60)'
WHERE InteriorCode = '14U' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Gray', Provenance = 'Factory document', Basis = '3 factory document(s): Mitsubishi window sticker: "R38 / 14W ... TRIM : GRAY LEATHER" (1992 3000GT VR-4), Mitsubishi window sticker: "TRIM : GRAY" (1993 3000GT VR-4), Mitsubishi window sticker: "R71 / 14W ... TRIM : GRAY" (1993 3000GT VR-4)'
WHERE InteriorCode = '14W' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 86 of the 86 seat parts for 14X are listed BLACK'
WHERE InteriorCode = '14X' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Beige', Provenance = 'Factory document', Basis = '1 factory document(s): Dodge window sticker: "Interior Trim & Color: BEIGE, SEATS-CLOTH/VINYL RECLINING BUCKET" (1994 Stealth)'
WHERE InteriorCode = '15A' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Ivory', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter D: every named, catalogued or listed US D interior is ivory'
WHERE InteriorCode = '15D' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter H: every named, catalogued or listed US H interior is charcoal'
WHERE InteriorCode = '15H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter T: every named, catalogued or listed US T interior is tan'
WHERE InteriorCode = '15T' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Red', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter U: every named, catalogued or listed US U interior is red'
WHERE InteriorCode = '15U' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Ivory', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter D: every named, catalogued or listed US D interior is ivory'
WHERE InteriorCode = '16D' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter H: every named, catalogued or listed US H interior is charcoal'
WHERE InteriorCode = '16H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter T: every named, catalogued or listed US T interior is tan'
WHERE InteriorCode = '16T' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Red', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter U: every named, catalogued or listed US U interior is red'
WHERE InteriorCode = '16U' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter H: every named, catalogued or listed US H interior is charcoal'
WHERE InteriorCode = '17H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter T: every named, catalogued or listed US T interior is tan'
WHERE InteriorCode = '17T' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Red', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter U: every named, catalogued or listed US U interior is red'
WHERE InteriorCode = '17U' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter W: every named, catalogued or listed US W interior is charcoal'
WHERE InteriorCode = '17W' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Ivory', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter D: every named, catalogued or listed US D interior is ivory'
WHERE InteriorCode = '18D' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter H: every named, catalogued or listed US H interior is charcoal'
WHERE InteriorCode = '18H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Gray', Provenance = 'Factory document', Basis = '1 factory document(s): Chrysler build record: "-AA Gray", "Seats - Leather Low-Back Bucket" (1993 Stealth R/T Turbo)'
WHERE InteriorCode = '18W' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Gray', Provenance = 'Seller listings', Basis = '2 of 2 Bring a Trailer / Cars & Bids listings for cars with this code describe it so (e.g. Gray Cloth Upholstery)'
WHERE InteriorCode = '19H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 24 of the 84 seat parts for 19T are listed L-BEIGE, the others D-GRAY (60)'
WHERE InteriorCode = '19T' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Red', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 13 of the 44 seat parts for 19U are listed M-RED/D-GRY, the others D-GRAY (31)'
WHERE InteriorCode = '19U' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 84 of the 84 seat parts for 19W are listed D-GRAY'
WHERE InteriorCode = '19W' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 44 of the 44 seat parts for 20H are listed D-GRAY'
WHERE InteriorCode = '20H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA General 2008', Basis = 'ASA parts catalogues (B808K409A+BNB8K408A): 67 of the 67 seat parts for 20J are listed BLACK'
WHERE InteriorCode = '20J' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 24 of the 84 seat parts for 20T are listed L-BEIGE, the others D-GRAY (60)'
WHERE InteriorCode = '20T' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 84 of the 84 seat parts for 20W are listed D-GRAY'
WHERE InteriorCode = '20W' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Gray', Provenance = 'Seller listings', Basis = '3 of 3 Bring a Trailer / Cars & Bids listings for cars with this code describe it so (e.g. Gray Leather Upholstery)'
WHERE InteriorCode = '21A' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Ivory', Provenance = '3sgto.org storyteller', Basis = 'legacy 3sgto.org storyteller Interior table: (Mitsubishi) Ivory Leather'
WHERE InteriorCode = '21D' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 32 of the 43 seat parts for 21E are listed BEIGE, the others BLACK (11)'
WHERE InteriorCode = '21E' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 43 of the 43 seat parts for 21H are listed D-GRAY'
WHERE InteriorCode = '21H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA Japan 2008, ASA USA 2007', Basis = 'ASA parts catalogues (A018K450A, BUM8K009A+B528K409A): 87 of the 87 seat parts for 22A are listed D-GRAY'
WHERE InteriorCode = '22A' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Ivory', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter D: every named, catalogued or listed US D interior is ivory'
WHERE InteriorCode = '22D' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'Factory document', Basis = '1 factory document(s): Mitsubishi window sticker: "TAN LEATHER INTERIOR" (1996 3000GT Spyder VR-4)'
WHERE InteriorCode = '22E' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 43 of the 43 seat parts for 22H are listed D-GRAY'
WHERE InteriorCode = '22H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Ivory', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter D: every named, catalogued or listed US D interior is ivory'
WHERE InteriorCode = '23D' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Red', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 88 of the 252 seat parts for 23U are listed M-RED, the others D-GRAY (158), D-RED (6)'
WHERE InteriorCode = '23U' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Ivory', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter D: every named, catalogued or listed US D interior is ivory'
WHERE InteriorCode = '24D' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Red', Provenance = 'Factory document', Basis = '1 factory document(s): Mitsubishi window sticker: "W75 / 24U ... TRIM : RED" (1991 3000GT VR-4)'
WHERE InteriorCode = '24U' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Ivory', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter D: every named, catalogued or listed US D interior is ivory'
WHERE InteriorCode = '25D' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Ivory', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter D: every named, catalogued or listed US D interior is ivory'
WHERE InteriorCode = '26D' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Dark Gray', Provenance = 'Factory document', Basis = '1 factory document(s): Dodge window sticker: "Interior Trim & Color: DARK GRAY, SEATS-LEATHER BUCKETS" (1994 Stealth R/T)'
WHERE InteriorCode = '27A' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 43 of the 43 seat parts for 29H are listed D-GRAY'
WHERE InteriorCode = '29H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Red', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 28 of the 88 seat parts for 29U are listed M-RED, the others D-GRAY (60)'
WHERE InteriorCode = '29U' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Red', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 28 of the 88 seat parts for 30U are listed M-RED, the others D-GRAY (60)'
WHERE InteriorCode = '30U' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 59 of the 59 seat parts for 31H are listed D-GRAY'
WHERE InteriorCode = '31H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 44 of the 44 seat parts for 32H are listed D-GRAY'
WHERE InteriorCode = '32H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 44 of the 44 seat parts for 33W are listed D-GRAY'
WHERE InteriorCode = '33W' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 44 of the 44 seat parts for 34W are listed D-GRAY'
WHERE InteriorCode = '34W' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Gray', Provenance = 'Factory document', Basis = '2 factory document(s): Mitsubishi window sticker: "GRAY LEATHER INTERIOR" (1995 3000GT Spyder VR-4), Mitsubishi window sticker: "GRAY LEATHER INTERIOR" (1995 3000GT Spyder VR-4)'
WHERE InteriorCode = '36A' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Ivory', Provenance = 'Seller listings', Basis = '7 of 7 Bring a Trailer / Cars & Bids listings for cars with this code describe it so (e.g. Ivory Leather Upholstery)'
WHERE InteriorCode = '36D' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Gray', Provenance = 'Factory document', Basis = '1 factory document(s): Mitsubishi window sticker: "GRAY LEATHER INTERIOR" (1995 3000GT Spyder SL)'
WHERE InteriorCode = '37A' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Ivory', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter D: every named, catalogued or listed US D interior is ivory'
WHERE InteriorCode = '37D' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 35 of the 35 seat parts for 37H are listed D-GRAY'
WHERE InteriorCode = '37H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 35 of the 35 seat parts for 38H are listed D-GRAY'
WHERE InteriorCode = '38H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Gray', Provenance = 'Seller listings', Basis = '2 of 2 Bring a Trailer / Cars & Bids listings for cars with this code describe it so (e.g. Gray Cloth Upholstery)'
WHERE InteriorCode = '39H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA General 2008', Basis = 'ASA parts catalogues (B808K409A+BNB8K408A): 60 of the 60 seat parts for 40A are listed D-GRAY'
WHERE InteriorCode = '40A' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Gray', Provenance = 'Factory document', Basis = '2 factory document(s): Mitsubishi window sticker: "TRIM: GRAY LEATHER" (1995 3000GT VR-4), Mitsubishi window sticker: "GRAY LEATHER INTERIOR" (1995 3000GT VR-4)'
WHERE InteriorCode = '41A' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Ivory', Provenance = 'Seller listings', Basis = '4 of 6 Bring a Trailer / Cars & Bids listings for cars with this code describe it so (e.g. Ivory Leather Upholstery)'
WHERE InteriorCode = '41D' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 86 of the 86 seat parts for 42A are listed D-GRAY'
WHERE InteriorCode = '42A' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Ivory', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter D: every named, catalogued or listed US D interior is ivory'
WHERE InteriorCode = '42D' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 155 of the 171 seat parts for 47E are listed BEIGE, the others BLACK (16)'
WHERE InteriorCode = '47E' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 171 of the 171 seat parts for 47J are listed BLACK'
WHERE InteriorCode = '47J' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 40 of the 44 seat parts for 47S are listed BEIGE, the others BLACK (4)'
WHERE InteriorCode = '47S' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 44 of the 44 seat parts for 47X are listed BLACK'
WHERE InteriorCode = '47X' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA General 2008', Basis = 'ASA parts catalogues (B808K409A+BNB8K408A): 83 of the 83 seat parts for 50A are listed D-GRAY'
WHERE InteriorCode = '50A' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 88 of the 88 seat parts for 50H are listed D-GRAY'
WHERE InteriorCode = '50H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 44 of the 44 seat parts for 51A are listed D-GRAY'
WHERE InteriorCode = '51A' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 88 of the 88 seat parts for 51H are listed D-GRAY'
WHERE InteriorCode = '51H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 44 of the 44 seat parts for 52A are listed D-GRAY'
WHERE InteriorCode = '52A' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 88 of the 88 seat parts for 52H are listed D-GRAY'
WHERE InteriorCode = '52H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter H: every named, catalogued or listed US H interior is charcoal'
WHERE InteriorCode = '55H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 155 of the 171 seat parts for 57E are listed BEIGE, the others BLACK (16)'
WHERE InteriorCode = '57E' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 171 of the 171 seat parts for 57J are listed BLACK'
WHERE InteriorCode = '57J' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 40 of the 44 seat parts for 57S are listed BEIGE, the others BLACK (4)'
WHERE InteriorCode = '57S' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 44 of the 44 seat parts for 57X are listed BLACK'
WHERE InteriorCode = '57X' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Charcoal', Provenance = 'US trim letter (inferred)', Basis = 'US trim letter H: every named, catalogued or listed US H interior is charcoal'
WHERE InteriorCode = '58H' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'Seller listings', Basis = '3 of 4 Bring a Trailer / Cars & Bids listings for cars with this code describe it so (e.g. Black Leather Upholstery)'
WHERE InteriorCode = '60A' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 88 of the 88 seat parts for 63J are listed BLACK'
WHERE InteriorCode = '63J' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 94 of the 94 seat parts for 63X are listed BLACK'
WHERE InteriorCode = '63X' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 44 of the 44 seat parts for 64J are listed BLACK'
WHERE InteriorCode = '64J' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 44 of the 44 seat parts for 64X are listed BLACK'
WHERE InteriorCode = '64X' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'Seller listings', Basis = '10 of 13 Bring a Trailer / Cars & Bids listings for cars with this code describe it so (e.g. Beige Leather Upholstery)'
WHERE InteriorCode = '67E' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'Seller listings', Basis = '3 of 3 Bring a Trailer / Cars & Bids listings for cars with this code describe it so (e.g. Tan Leather Upholstery)'
WHERE InteriorCode = '67F' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 258 of the 258 seat parts for 67J are listed BLACK'
WHERE InteriorCode = '67J' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'Factory document', Basis = '1 factory document(s): Mitsubishi window sticker: "BLACK LEATHER INTERIOR" (1998 3000GT SL)'
WHERE InteriorCode = '67P' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'Seller listings', Basis = '2 of 3 Bring a Trailer / Cars & Bids listings for cars with this code describe it so (e.g. Beige Leather Upholstery)'
WHERE InteriorCode = '77F' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 151 of the 151 seat parts for 77P are listed BLACK'
WHERE InteriorCode = '77P' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 94 of the 94 seat parts for 80X are listed BLACK'
WHERE InteriorCode = '80X' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 44 of the 44 seat parts for 82X are listed BLACK'
WHERE InteriorCode = '82X' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 80 of the 88 seat parts for 85S are listed BEIGE, the others BLACK (8)'
WHERE InteriorCode = '85S' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 88 of the 88 seat parts for 85X are listed BLACK'
WHERE InteriorCode = '85X' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 40 of the 44 seat parts for 86S are listed BEIGE, the others BLACK (4)'
WHERE InteriorCode = '86S' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 44 of the 44 seat parts for 86X are listed BLACK'
WHERE InteriorCode = '86X' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA General 2008', Basis = 'ASA parts catalogues (B808K409A+BNB8K408A): 185 of the 185 seat parts for 87J are listed BLACK'
WHERE InteriorCode = '87J' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA General 2008', Basis = 'ASA parts catalogues (B808K409A+BNB8K408A): 67 of the 67 seat parts for 88X are listed BLACK'
WHERE InteriorCode = '88X' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 88 of the 88 seat parts for 90P are listed BLACK'
WHERE InteriorCode = '90P' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 94 of the 94 seat parts for 90X are listed BLACK'
WHERE InteriorCode = '90X' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 44 of the 44 seat parts for 91P are listed BLACK'
WHERE InteriorCode = '91P' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA Japan 2008', Basis = 'ASA parts catalogues (A018K450A): 44 of the 44 seat parts for 91X are listed BLACK'
WHERE InteriorCode = '91X' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'Factory document', Basis = '1 factory document(s): Mitsubishi Original Equipment List: "Color CARACAS RED TAN" (1999 3000GT base)'
WHERE InteriorCode = '92E' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'Seller listings', Basis = '2 of 2 Bring a Trailer / Cars & Bids listings for cars with this code describe it so (e.g. Tan Leather Upholstery)'
WHERE InteriorCode = '92F' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 43 of the 43 seat parts for 92J are listed BLACK'
WHERE InteriorCode = '92J' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 44 of the 44 seat parts for 92P are listed BLACK'
WHERE InteriorCode = '92P' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 40 of the 44 seat parts for 92S are listed BEIGE, the others BLACK (4)'
WHERE InteriorCode = '92S' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 44 of the 44 seat parts for 92X are listed BLACK'
WHERE InteriorCode = '92X' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 40 of the 44 seat parts for 93E are listed BEIGE, the others BLACK (4)'
WHERE InteriorCode = '93E' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 44 of the 44 seat parts for 93P are listed BLACK'
WHERE InteriorCode = '93P' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 40 of the 44 seat parts for 93S are listed BEIGE, the others BLACK (4)'
WHERE InteriorCode = '93S' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 44 of the 44 seat parts for 93X are listed BLACK'
WHERE InteriorCode = '93X' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 39 of the 43 seat parts for 94F are listed BEIGE, the others BLACK (4)'
WHERE InteriorCode = '94F' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA USA 2007', Basis = 'ASA parts catalogues (BUM8K009A+B528K409A): 43 of the 43 seat parts for 94P are listed BLACK'
WHERE InteriorCode = '94P' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Tan', Provenance = 'Factory document', Basis = '2 factory document(s): Mitsubishi Original Equipment List: "Color GLACIER WHITE PEARL TAN" (1999 3000GT VR-4), Mitsubishi Original Equipment List: "Color CARACAS RED TAN" (1999 3000GT VR-4)'
WHERE InteriorCode = '95F' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'Factory document', Basis = '1 factory document(s): Mitsubishi window sticker: "BLACK LEATHER INTERIOR" (1999 3000GT VR-4)'
WHERE InteriorCode = '95J' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA General 2008', Basis = 'ASA parts catalogues (B808K409A+BNB8K408A): 60 of the 60 seat parts for 98P are listed BLACK'
WHERE InteriorCode = '98P' AND Description IN ('', 'MISSING');
UPDATE Interior SET Description = 'Black', Provenance = 'ASA General 2008', Basis = 'ASA parts catalogues (B808K409A+BNB8K408A): 67 of the 67 seat parts for 98X are listed BLACK'
WHERE InteriorCode = '98X' AND Description IN ('', 'MISSING')
