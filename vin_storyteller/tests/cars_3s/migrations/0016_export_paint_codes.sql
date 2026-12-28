-- SPDX-License-Identifier: AGPL-3.0-or-later
-- 45 export 3000GTs were loaded with the exterior code ZZZ. Mitsubishi's ASA General record gives every one of them the
-- paint code B34 (Danube Blue Mica) in its own paint field, and ZZZ only in the exterior field, so B34 is their paint.
UPDATE Production SET Exterior = 'B34' WHERE Exterior = 'ZZZ' AND Provenance = 'ASA General 2008'
