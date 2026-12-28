-- SPDX-License-Identifier: AGPL-3.0-or-later
-- The Australian missing ranges are the serials no owners' listing has given (see 0011). The 3swiki owners'
-- registry "Mitsubishi 3000GTs of Australia" lists 39 of the 64; those cars are now on record
-- with their own provenance, so the ranges are rewritten to the 25 serials still unlisted.
DELETE FROM MissingRange WHERE Market = 'au';
INSERT INTO MissingRange (Market, ModelYear, VinPattern, FirstSerial, LastSerial, Note) VALUES
('au', '', 'JMFJF5S24*J', '000004', '000004', 'Australian-delivered 3000GT (117 cars), year letter N, P, R or S'),
('au', '', 'JMFJF5S24*J', '000006', '000006', 'Australian-delivered 3000GT (117 cars), year letter N, P, R or S'),
('au', '', 'JMFJF5S24*J', '000008', '000008', 'Australian-delivered 3000GT (117 cars), year letter N, P, R or S'),
('au', '', 'JMFJF5S24*J', '000011', '000011', 'Australian-delivered 3000GT (117 cars), year letter N, P, R or S'),
('au', '', 'JMFJF5S24*J', '000013', '000015', 'Australian-delivered 3000GT (117 cars), year letter N, P, R or S'),
('au', '', 'JMFJF5S24*J', '000026', '000026', 'Australian-delivered 3000GT (117 cars), year letter N, P, R or S'),
('au', '', 'JMFJF5S24*J', '000029', '000029', 'Australian-delivered 3000GT (117 cars), year letter N, P, R or S'),
('au', '', 'JMFJF5S24*J', '000032', '000033', 'Australian-delivered 3000GT (117 cars), year letter N, P, R or S'),
('au', '', 'JMFJF5S24*J', '000043', '000043', 'Australian-delivered 3000GT (117 cars), year letter N, P, R or S'),
('au', '', 'JMFJF5S24*J', '000047', '000047', 'Australian-delivered 3000GT (117 cars), year letter N, P, R or S'),
('au', '', 'JMFJF5S24*J', '000056', '000056', 'Australian-delivered 3000GT (117 cars), year letter N, P, R or S'),
('au', '', 'JMFJF5S24*J', '000061', '000062', 'Australian-delivered 3000GT (117 cars), year letter N, P, R or S'),
('au', '', 'JMFJF5S24*J', '000068', '000068', 'Australian-delivered 3000GT (117 cars), year letter N, P, R or S'),
('au', '', 'JMFJF5S24*J', '000070', '000070', 'Australian-delivered 3000GT (117 cars), year letter N, P, R or S'),
('au', '', 'JMFJF5S24*J', '000074', '000074', 'Australian-delivered 3000GT (117 cars), year letter N, P, R or S'),
('au', '', 'JMFJF5S24*J', '000077', '000077', 'Australian-delivered 3000GT (117 cars), year letter N, P, R or S'),
('au', '', 'JMFJF5S24*J', '000080', '000081', 'Australian-delivered 3000GT (117 cars), year letter N, P, R or S'),
('au', '', 'JMFJF5S24*J', '000098', '000098', 'Australian-delivered 3000GT (117 cars), year letter N, P, R or S'),
('au', '', 'JMFJF5S24*J', '000104', '000104', 'Australian-delivered 3000GT (117 cars), year letter N, P, R or S'),
('au', '', 'JMFJF5S24*J', '000108', '000108', 'Australian-delivered 3000GT (117 cars), year letter N, P, R or S');
