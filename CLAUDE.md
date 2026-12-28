# frappe-3s-vin-storyteller — Agent Operating Guide

The repo is `frappe-3s-vin-storyteller`; the Frappe app / Python package is `vin_storyteller` (app names
must be Python identifiers, and asset and API paths use it).

AGPL-3.0-or-later Frappe v16 app. Tells a car's story from its number using the factory production record, which lives
in its own MariaDB database (not the Frappe site database). This is the base: it holds no car family's facts. Each family
is an app of its own (`vin_storyteller_3s` for the 3000GT, Stealth and GTO) that names its `Platform` in the hook
`vin_storyteller_platforms` and brings its page wording, `platform.js`, swatches, numbers and data migrations. A site
without such an app tells nothing. `vin_storyteller/tests/cars_3s` is a copy of the 3S facts for this app's tests.

## Layout

- `vin_storyteller/platform.py`: `Platform`, everything a car family's app says of its cars. `vin_storyteller/platforms.py`:
  which one a request means (the website first, then the page's `platform`), and each one's database. Every web function
  takes `platform` and every kept answer has its key; a new one does both. The page scripts send it with `core.asked(url)`
  and build addresses on `core.PAGES`, the templates on `storyteller_pages`.
- `vin_storyteller/story.py`: pure logic, no Frappe import. VIN rules (17 chars, never I/O/Q), the
  'YYMMP' production-date wording, colour naming by manufacturer, the `Story` dataclass.
- `vin_storyteller/repository.py`: `ProductionRecords(connection, paramstyle)`. All SQL lives here, always
  parameterized, limited to what both MariaDB and SQLite run.
- `vin_storyteller/answer.py`: `answer(vin, open_records, database_errors)`, the whole API answer, no
  Frappe. Database failures surface as `RecordsUnavailable`.
- Code pages (card 330): `ProductionRecords.code_page` / `code_index`, `answer.code_answer` / `index_answer`,
  endpoints `api.code` / `api.codes` (guest GET, 120/hour per client apart from VIN lookups, cached 1 h, never
  logged), `templates/pages/codes.html` + `public/js/codes.js`. Addressed by query (`?code=`, `&model=`) since the
  public site router serves only exact Web Page routes; the path form is read too, for when it serves dynamic ones.
- Production statistics: `vin_storyteller/stats.py` (pure: a car's region from its record, `build_stats` folds the
  repository's `stats_rows` / `stats_catalogue` into facets), `answer.stats_answer`, endpoint `api.stats` (cached 1 h,
  counted with the code pages), `templates/pages/stats.html`, `public/js/stats-core.js` (pure,
  `globalThis.VinStatsCore`), `public/js/stats.js` (DOM + ECharts; every tooltip value escaped), `public/css/stats.css`.
  Charts use the vendored Apache ECharts and world map in `public/js/vendor` (README there: versions, checksums,
  licences); copy upstream files unmodified. A region is only ever what the record names; never infer a country.
  Charts follow their boxes' size (`StatsPage.followSize`, a ResizeObserver), not only the window's.
- Lost VINs (`/storyteller/lost`): `templates/pages/lostvins.html` and `public/js/lostvins.js` (DOM only), built on
  the search API's `missing=1` (totals from `missing_groups` / `missing_serials`, which sum every range; a group's
  ranges fetched on open via `stats-core.groupQuery` / `rangesOf`) and `tagMailto`. Its VIN tag form posts to
  `api.report_lost_vin`: checks in `lost_reports.py` (pure, Pillow re-encode, JPEG/PNG only), saving, editor ToDos,
  and the Turnstile check (public_site_router, soft dependency) in `reports.py`, the record in the `Lost VIN Report`
  DocType. Never store an uploaded photo's original bytes. Never state a retention period or other policy on a page
  or in code unless the operator set it.
  Pages served as Builder Page copies of the markup need re-copying after a template change (README); no `?v=`
  versions in page markup.
- Desk screens: `home.py` (who gets the tile, a report's next step), the Lost VIN Report's `mark` method behind its
  buttons, and the Workspace, Number Cards, Sidebar and Dock as JSON in the module. `tests/test_screens.py` opens every
  link as the editor.
- Car search (stats page "Find cars"): `vin_storyteller/search.py` (pure: SearchQuery, FoundCar),
  `ProductionRecords.search_cars` (regions via stats.region_of), `answer.search_answer`, endpoint `api.search`. Full VINs
  by operator decision; links prefill the storyteller (`storyteller-core.vinFromAddress`), never run a counted lookup.
- `vin_storyteller/api.py`: `tell(vin)` and the code endpoints, kept thin: guest, GET, rate-limited per IP;
  opens a read-only PyMySQL session from site-config keys `vin_storyteller_db_*` and calls `answer`; logs
  database failures, returns a generic message.
- `vin_storyteller/templates/pages/storyteller.html`, `public/js/storyteller-core.js` (pure helpers on
  `globalThis.VinStorytellerCore`, loaded first), `public/js/storyteller.js` (DOM only, text nodes, never
  innerHTML), `public/css/storyteller.css`: the page. The footer links the AGPL source on GitHub.
- `public/js/swatch-core.js` (pure, `globalThis.VinSwatchCore`), `public/js/swatch.js` (`globalThis.VinSwatch`,
  WebGL + DOM), `public/css/swatch.css`, `public/data/swatches.json` (built by `vin_storyteller/swatches.py`): the
  animated paint/interior swatches (README: Swatches). Paint colours are published values with a source URL
  (Dodge's for a Dodge car where it differs), approximate values derived from named evidence and captioned so, or
  missing; never a bare guess (operator, 2026-10-27).
- `vin_storyteller/migrations.py` + `sql/migrations/NNNN_*.sql`: versioned schema migrations, applied in
  order and recorded in `SchemaMigration`; `{autoincrement}` is the only dialect token. Run by
  `commands.py` (`bench --site <site> vin-storyteller-migrate`) with write credentials from the environment
  only. Never edit an applied migration; add the next number.
- Schema: `Production` (one row per car; `Provenance` names the source: `CAPS 1999`, `CAPS 2004`,
  `ASA Japan 2008`, `ASA General 2008` and `ASA USA 2007` are the factory records, `story.FACTORY_PROVENANCES`) and `VehicleHistory` (post-factory records per VIN: type, title, URL, date, source,
  provenance). History URLs are shown only when they are plain http(s) links (`story.safe_url`, re-checked
  in the JS).
- Rarity: `story.rarity_tier` maps a run's total to `one_of_one` (1) or `sub10`/`sub25`/`sub50`/`sub100`; a
  story is rated on its exact spec, its colour in its model line and year, and its model line. The rarest
  tier drives the page effect (`data-rarity` on the result); motion is off under prefers-reduced-motion.

## Rules

- The production record itself is read-only to the app. The one write is the log of stories told
  (`StoriesTold`: VIN, the visitor's name, hour, time), which the original storyteller kept for auditing; never
  drop it (operator, 2026-10-26).
- The story must match the original storyteller's counts: positions use `SerialNumber <` within the same
  model year / model line / identical spec, plus one.
- The disclaimer text is the original's, verbatim.
- Serving: the page is a Web Page created by the deployment (see README). On public_site_router hosts it
  is routed `<prefix>/storyteller`; `www/` pages are not served on those hosts.

## Testing

No bench needed. Every change adds or extends tests; logic belongs in the tested modules, never in
`api.py` / `commands.py`.

- `uv run --no-project --with pytest --with pillow python -I -m pytest`: `story` (pure), `repository` and `answer`
  against a real in-memory SQLite database shaped like the CAPS dump (`tests/conftest.py`), and the real
  migrations (`caps_connection` = dump as loaded; `connection` = migrated + history rows). No mocks.
- `node --test 'tests/js/*.test.mjs'`: the front-end helpers, loaded into a `vm` context.
- `uvx ruff format --check . && uvx ruff check .`
