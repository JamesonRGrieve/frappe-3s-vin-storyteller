<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
# VIN Storyteller

Tell the story of a car from its number, using the factory's production record. A Frappe v16 app.

This is the general part: the pages, the searches, the statistics and the record's tables. It knows no make or model.
**Each car family is an app of its own** that says how its numbers are read, what its codes mean and where its record
is. [Making an app for a car family](#making-an-app-for-a-car-family) says what such an app holds.

A visitor enters a number and reads:

- the car's model year, make, model and trim, and what its paint, interior and equipment codes mean;
- when it was built, and its number off the line: for the model year, its model, its colour, and among identical cars;
- how rare it is, from **one of one** to one of 100 or fewer, with badges and a visual effect;
- where its record came from, and its later history on file: auctions, photos, sales, registrations, service, articles.

Where no record lists the cars one by one, it explains the number instead ([Cars that nobody listed](#cars-that-nobody-listed)).
Visitors give their name, and every story told is logged to `StoriesTold`. Each visitor gets 3 lookups an hour.

## Architecture

| Part | Role |
|---|---|
| `platform.py`, `platforms.py` | What a car family's app says of its cars (`Platform`), and which family a request means. |
| `story.py`, `stats.py`, `search.py`, `explain.py` | Pure logic: dates, rarity, statistics, searches, numbers explained. No Frappe or database. |
| `repository.py` | `ProductionRecords`: every SQL query, with parameters and read-only, for MariaDB and SQLite. |
| `answer.py` | Builds each answer from a records session. No Frappe. |
| `api.py` | The guest endpoints: a read-only database session, limits per visitor, answers kept for an hour. |
| `migrations.py`, `sql/schema/` | The tables every record has. A family's own data files run after them. |
| `summary.py` | The cars' counts, made after each load of data. |
| `commands.py` | `vin-storyteller-migrate` and `vin-storyteller-example`. |
| `templates/pages/`, `public/js`, `public/css` | The four pages' layout, which a family's templates extend. Scripts write text nodes only. |
| `example/`, `templates/example/`, `public/example/` | A made-up family: a site to look at, and the pattern for a real one. |

The production record is a MariaDB database of its own, beside the site's. A family can also keep it in the site's
database (`Platform.in_site_database`).

## Making an app for a car family

Copy the pattern in `vin_storyteller/example`. The app needs `vin_storyteller` in `required_apps` and holds:

| Piece | What it says |
|---|---|
| `platform.py` | One `Platform`: numbers, makers, models, markets, regions, and the words for a car that isn't on record. Each field is explained in the base's `platform.py`. |
| `public/js/platform.js` | The same for the pages: names, addresses, sources (`globalThis.VinPlatform`). |
| `public/data/swatches.json` | The colour chart: each paint and interior code's name, colour, finish and source. |
| `templates/includes/*.html` | The wording of the four pages. Each extends the base's page and fills its blocks. |
| `sql/migrations/NNNN_name.sql` | The family's data, one numbered file per load. A file that has run is never edited. |

Name the profile in the app's `hooks.py`, and the base finds it:

```python
required_apps = ["frappe", "vin_storyteller"]
vin_storyteller_platforms = ["my_cars.platform.MY_CARS"]
```

**The tables to fill** (`sql/schema/0001_shared_tables.sql` has every column):

| Table | Rows |
|---|---|
| `Production` | One for each car, with its codes, build date and `Provenance`. |
| `Model` | The model keys that `Production.Model` uses, with maker, model and trim. |
| `PaintName`, `PaintAlias`, `Interior`, `Equipment` | What the paint, interior and option codes are called, and by whom. |
| `ClassificationLabel`, `OptionContent`, `OptionItem` | What grade codes say, and what each option code fits. |
| `NumberRange`, `CodeMeaning` | For cars that nobody listed: serial runs, and codes read off the car's label. |
| `MissingRange` | Serials known to be missing from the record, for the Lost VINs page. |
| `VehicleHistory` | What is known of a car after the factory. |

**Rules for a family's data:**

- Every row names its source. What nobody can cite is left out or marked as not recorded, never guessed.
- Only the provenances in `Platform.factory_sources` count in positions, totals and rarity. A car from any other source
  is told as a partial story.
- A data file holds no `;` or braces inside its texts, because files are split and filled in by them.
- Test each data file on a strict MariaDB. SQLite ignores column widths.

**Before a site gets it:** the example's tests show how to test a profile without a site. Look at the four pages on a
phone and on a computer, with a car on record, one that is missing and a mistyped number.

## The pages

| Address | Page |
|---|---|
| `/storyteller` | A car's story, its build sheet to print, and its share card. |
| `/storyteller/paint`, `/interior`, `/option` | Every code of a kind, as a colour chart or a list. |
| `/storyteller/paint/<code>`, `/interior/<code>`, `/option/<model>/<code>` | One code: how many cars, by model and year, and what goes with it. |
| `/storyteller/stats` | Every car on the factory record, counted and charted, and **Find cars**. |
| `/storyteller/lost` | The numbers missing from the record, and a form to send in a photo of a VIN tag. |

**A story.** *Print build sheet* prints one page of the car's factory record, with a reference and a QR code. The
reference is made from the printed fields, so a sheet can be checked against the site. *Share* gives a small page with a
picture of the car's name, date, rarity, options and colours.

**Codes.** An option code means something for one chassis model code, so its page is per model code. Where a family's
record holds the option lists of cars, a code's contents are worked out from every car's own list, and so is the market
of an export code that no catalogue entry explains. Cars from a parts catalogue are counted apart from the factory
record.

**Statistics.** Filters for model, market, region and years apply to every chart and table and stand in the address, so
a view can be shared. Every count can be seen as a table and downloaded. Charts are drawn with
[Apache ECharts](https://echarts.apache.org) and a [Natural Earth](https://www.naturalearthdata.com) map, both shipped
in `public/js/vendor`.

**Find cars** searches by any part of a number or by a code, with the page's filters. It shows full numbers, 50 a page,
reads at most 20,000 cars, and splits the result by paint, interior, option, grade, line, year and region. A search
stands in the address (`find_paint=B12&find_sort=built#find`).

**Lost VINs.** A tag sent in becomes a **Lost VIN Report** on the site:

- Every user with the role *VIN Storyteller Editor* gets a ToDo (Administrator when there is none). Their home page is
  *VIN Tags Sent In*. Only that role reads the sender's email address.
- A report goes from New to Read, then Added or Rejected. *Email the Sender* asks for a better photo.
- A photo must be a JPEG or PNG of at most 10 MB and 50 megapixels. It is drawn anew from its pixels, so no location or
  other hidden data stays in it, and is attached as a private file.
- The form needs a Cloudflare Turnstile token, checked by `public_site_router`. Without that app it refuses.
  A visitor may send 5 reports an hour.
- With Privacy Compliance installed, reports are part of the copy a sender can ask for, and an erasure takes out their
  name, email, notes and photo. The VIN is the car's and stays.

The desk report **Stories Told** searches the log of lookups by a whole VIN or at least three letters of a name. Only a
System Manager or, with Privacy Compliance, a Privacy Officer can open it.

## Rarity

A car is rated on three runs within its model year: its **exact specification** (model, trim, colour, interior and
equipment), its **colour** within its model, and its **model**. The size of a run gives its tier
(`story.RARITY_TIERS`): one, two, three, up to 5, 10, 25, 50, 100, and more than 100. The rarest run decides the page's
effect, and animation is off for visitors who prefer reduced motion.

## Swatches

A car's paint and interior are drawn as animated swatches, or as still ones without WebGL or with reduced motion. Any
page of the site can use them:

```html
<link rel="stylesheet" href="/assets/vin_storyteller/css/swatch.css">
<div data-swatch="paint" data-code="B12" data-caption></div>
<div data-swatch="interior" data-code="10C" data-description="Charcoal cloth" data-caption></div>
<script>import("/assets/vin_storyteller/js/swatch-core.js").then(() => import("/assets/vin_storyteller/js/swatch.js"));</script>
```

`VinSwatch.mountAll(root)` draws markup added later. A paint without a published colour is drawn as a neutral panel
marked as not on file, never in a guessed colour. An approximate colour says so.

## API

All are `GET /api/method/vin_storyteller.api.<name>`, open to guests, and answer JSON with a `status` (`found`,
`not_found`, `invalid` or `error`), except the downloads and the share page. On a site with several families each takes
`platform`, the family's key.

| Name | Asks | Limit an hour |
|---|---|---|
| `tell` | `vin`, `name` (the visitor's): the story. The only one that is logged. | 3 |
| `meaning` | `vin`, `field`, `code`: what a code on the car's label means, for cars that nobody listed. | with the codes |
| `code`, `codes` | `kind` (`paint`, `interior`, `option`), `code`, `model`: one code's page, or all of a kind. | 120 together |
| `stats` | The statistics page's counts. | with the codes |
| `search`, `search_export` | `q`, `model`, `market`, `region`, `from`, `to`, `paint`, `interior`, `option`, `page`, `sort` and more: cars found, or all of them as CSV. | with the codes |
| `share`, `share_image` | `vin`: the share page and its picture. | 600 |

`report_lost_vin` (POST) takes the Lost VINs form. The visitor's address is the one the web server in front of Frappe
gives; a `CF-Connecting-IP` header is never read.

## Deploying

This app tells no story by itself: install it together with at least one car family's app. Below, `my_cars` stands for
that app and `<prefix>` for the website's prefix.

1. **Install the app** on the site (`bench get-app https://github.com/JamesonRGrieve/frappe-3s-vin-storyteller`,
   then `bench --site <site> install-app vin_storyteller`), then the family's app, or both through your deployment
   pipeline's app list.
2. **Load the production record** into its own database on a MariaDB server the site can reach, and create a
   database user for the site with `SELECT` on that database and `INSERT` on its `StoriesTold` table only, which is
   all the app writes to.
3. **Migrate the schema**: `bench --site <site> vin-storyteller-migrate`. The command needs a user allowed to
   `ALTER` and `CREATE`, given only through the environment (`VIN_STORYTELLER_DB_ADMIN_USER`,
   `VIN_STORYTELLER_DB_ADMIN_PASSWORD`), never in site config or on the command line.
   It also counts the cars, for the statistics, the stories and the code pages, which read those counts instead of the
   whole record. So run it
   after every load of data too; until then they are counted anew on each visit when cars were added. Cars that were changed or deleted without
   it stay in the counts, so an app that loads its cars another way calls `summary.forget_summary` first and
   `summary.make_summary` after.

4. **Site config** (`site_config.json`):

   | Key | Default |
   |---|---|
   | `vin_storyteller_db_host` | `localhost` |
   | `vin_storyteller_db_port` | `3306` |
   | `vin_storyteller_db_name` | what the cars' app names (`Platform.database`) |
   | `vin_storyteller_db_user` | (required, the site's user from step 2) |
   | `vin_storyteller_db_password` | (required) |
   | `vin_storyteller_platforms` | only on a site with several car families, see below |

5. **The page.** Create a published Web Page that includes the template. On a host served by
   [frappe-public-site-router](https://github.com/JamesonRGrieve/frappe-public-site-router), route it under
   the site's prefix so it answers at the host's root, e.g. `<prefix>/storyteller` → `example.com/storyteller`:

   ```json
   {
     "doctype": "Web Page",
     "title": "VIN Storyteller",
     "route": "<prefix>/storyteller",
     "published": 1,
     "content_type": "HTML",
     "dynamic_template": 1,
     "main_section_html": "{% include \"my_cars/templates/includes/storyteller.html\" %}"
   }
   ```

6. **The code pages.** Published Web Pages with `{% include "my_cars/templates/includes/codes.html" %}` as
   their `main_section_html` (dynamic template, like the page above): the three indexes
   `<prefix>/storyteller/paint`, `<prefix>/storyteller/interior` and `<prefix>/storyteller/option`, and three
   dynamic-route pages (`dynamic_route` set) `<prefix>/storyteller/paint/<code>`,
   `<prefix>/storyteller/interior/<code>` and `<prefix>/storyteller/option/<model>/<code>`. frappe-public-site-router
   serves dynamic-route Web Pages and, through this app's `public_site_sitemap_routes` hook, lists every code page in
   the site's sitemap. The templates write path links (`data-code-routes="path"`); `?code=` addresses still work.

7. **The statistics page.** A published Web Page `<prefix>/storyteller/stats` with
   `{% include "my_cars/templates/includes/stats.html" %}` as its `main_section_html` (dynamic template, like
   the page above).

8. **The lost-VIN page.** A published Web Page `<prefix>/storyteller/lost` with
   `{% include "my_cars/templates/includes/lostvins.html" %}` as its `main_section_html` (dynamic template,
   like the page above).

A site built with Frappe Builder can serve these pages as Builder Pages holding a copy of the templates' markup
instead, inside the site's own header and footer. A copy doesn't follow the app: after each release that changes a
template, re-copy the changed markup. The copy must keep the app's markup out of any site style reset (both
stylesheets style it) and give it the content width, not a narrow text column.

### Several car families on one site

Install one app per family. Each profile then needs a `key` of its own (`Platform.key`, and the same `key` in its
`platform.js`); a site with one family needs none.

- **Which cars a visitor means.** The website decides: a profile's `site_address` begins with its website. Where two
  families share a website, or none names it, the page says it with its key. A page can't ask for cars that belong to
  another website.
- **Where the pages are.** `/storyteller`, unless the profile's `pages`, the `pages` of its `platform.js` and
  `{% set storyteller_pages = "/quill/storyteller" %}` at the top of its page templates say otherwise. Two families on one
  website need different places.
- **Each family's own record.** `vin_storyteller_db_name` can't name several, so give each its own. What isn't there
  (the server, the user, the password) is taken from the shared keys, and the name from the profile:

  ```json
  "vin_storyteller_platforms": {"tarn": {"db_name": "tarn_production"}, "quill": {"db_name": "quill_production"}}
  ```

- `bench --site <site> vin-storyteller-migrate` migrates every record, and `--platform quill` only that one.
- A VIN tag sent in says which family it is for (**Car Family**), and **Stories Told** searches every record and names
  the website.

### Cars that nobody listed

Some cars have no factory record that lists them one by one. A platform's profile can then say how to explain a number
(`explains`, see `explain.py`), and the storyteller's page shows that wherever the record has no such car:

- **its parts**: what each piece of the number means. A piece nobody can explain is shown as such.
- **its range**: the runs of serials it falls in, from the table `NumberRange`. Where sources disagree, each is shown.
- **codes from the car's own label**: the owner types one, and `CodeMeaning` says what each source calls it. A source for
  other model years of the same generation is shown with its years, never as confirmed. The app stores nothing typed there; the web server's log
  has it, as it has every address.

Every line names its source and says when it isn't confirmed. Nothing is counted: a range's width isn't a number of cars
built. The platform's own data files fill both tables.

### An empty site with made-up cars

`bench --site <site> vin-storyteller-example` fills a site that has no car family of its own with 2,400 made-up cars and
publishes the pages at `/storyteller`, so that everything can be looked at without a production record. The cars go into
the site's own database, so nothing else has to be set up. `--cars 3000000` makes a record of the largest size, to time
the pages with. `--remove` takes the cars and pages off again. Every maker, model and number is made up: a number that
starts with 0 belongs to no maker. `vin_storyteller/example` is also the pattern for a real family's app: a profile
(`platform.py`), its page templates, its `platform.js` and its colour chart.

### Moving over from the version for one car family

Until December 2026 this app held one family's cars itself. A site that runs that version needs the family's app too:

1. Bring both apps to the site in the same update, this one first, and install the family's app.
2. In the site's Web Pages, change the includes from `vin_storyteller/templates/includes/` to the family's app.
3. Run `bench --site <site> vin-storyteller-migrate` straight after `bench migrate`, which doesn't do it. Migrations that
   have run keep their names, and the record stays as it is.

Between the update and step 2 the pages have no template, so do it with the site in maintenance.

## Development

No bench is needed for the tests.

```sh
uv run --no-project --with pytest --with pillow python -I -m pytest   # Python: logic, queries, migrations, answers
node --test 'tests/js/*.test.mjs'                       # front-end helpers
uvx ruff format --check . && uvx ruff check .
```

The Python tests run the real queries and migrations against an in-memory SQLite database (`tests/conftest.py`), with a
copy of one family's facts as test data (`vin_storyteller/tests/cars_3s`). `tests/test_neutral_base.py` keeps such facts
out of the app itself. What needs a site is in `vin_storyteller/tests`.

## License

AGPL-3.0-or-later. See [LICENSE](LICENSE). The production data is not part of this repository.
