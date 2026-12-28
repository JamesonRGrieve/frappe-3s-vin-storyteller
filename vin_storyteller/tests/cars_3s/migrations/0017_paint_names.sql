-- SPDX-License-Identifier: AGPL-3.0-or-later
-- Four paints the record knew only by code, or by one maker's name, while the colour chart already named them: each name
-- goes in with its source, only where the record has none. W9X is ASA Japan's own text for the grade of all 27 cars.
UPDATE Exterior SET MitsubishiDescription = 'Gentile Silver Metallic', MitsubishiProvenance = 'PaintScratch'
WHERE ExteriorCode = 'H28' AND MitsubishiDescription IN ('', 'MISSING');
UPDATE Exterior SET DodgeDescription = 'White', DodgeProvenance = 'PaintScratch'
WHERE ExteriorCode = 'W20' AND DodgeDescription IN ('', 'MISSING');
UPDATE Exterior SET MitsubishiDescription = 'Seattle Silver Metallic', MitsubishiProvenance = 'AutomotiveTouchup'
WHERE ExteriorCode = 'A71' AND MitsubishiDescription IN ('', 'MISSING');
UPDATE Exterior SET MitsubishiDescription = 'White/Black Patrol Car', MitsubishiProvenance = 'ASA Japan 2008'
WHERE ExteriorCode = 'W9X' AND MitsubishiDescription IN ('', 'MISSING');
-- The evidence for an interior colour in words: "1 factory document", "2 factory documents".
UPDATE Interior SET Basis = REPLACE(REPLACE(Basis, '1 factory document(s)', '1 factory document'), 'document(s)', 'documents')
WHERE INSTR(Basis, 'factory document(s)') > 0
