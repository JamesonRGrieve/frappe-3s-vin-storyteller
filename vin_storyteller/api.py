# SPDX-License-Identifier: AGPL-3.0-or-later
"""The storyteller's public endpoints: GET /api/method/vin_storyteller.api.tell?vin=… (a VIN's story), and the
per-code pages' code?kind=…&code=…[&model=…] and codes?kind=… (card 330), and the stats page's stats.

Guests may call it, LOOKUPS_PER_WINDOW times an hour per client (client.client_address: Frappe's
request_ip, which the web server in front of Frappe sets to the visitor). The visitor gives their name, and every counted lookup is logged to StoriesTold (VIN, name, hour, time)
as the original storyteller did, so uses can be audited. Only a well-formed VIN with a name counts: a typo never
reaches the database or uses up a lookup. The answer itself is built by answer.answer (Frappe-free and
unit-tested); this module only wires in Frappe, the cache and PyMySQL.

The code pages are production statistics, the same for every visitor and changed only when the record is reloaded:
they are never logged to StoriesTold, their answers are cached for CODE_CACHE_S, and a client may ask for
CODE_PAGES_PER_WINDOW of them an hour (counted apart from VIN lookups).
"""

import urllib.parse
from collections.abc import Callable, Generator
from contextlib import AbstractContextManager, closing, contextmanager
from typing import Protocol, cast

import pymysql
from pymysql.connections import Connection
from werkzeug.wrappers import Response

import frappe
from vin_storyteller import reports
from vin_storyteller.answer import (
	RECORD_UNAVAILABLE,
	UNAVAILABLE,
	RecordsUnavailable,
	answer,
	code_answer,
	index_answer,
	meaning_answer,
	page_key,
	search_answer,
	search_csv,
	share_story,
	stats_answer,
)
from vin_storyteller.client import client_address
from vin_storyteller.lost_reports import PHOTO_MAX_BYTES, InvalidReport, clean_photo, report_fields
from vin_storyteller.messages import _, _lt
from vin_storyteller.platform import Platform
from vin_storyteller.platforms import base_url, database, link_key, login, of_request, of_website
from vin_storyteller.repository import ProductionRecords
from vin_storyteller.search import InvalidSearch, parse_query
from vin_storyteller.share import interior_look, notice_html, preview_html, render_card, swatch_hints
from vin_storyteller.story import (
	CODE_KINDS,
	InvalidName,
	Story,
	code_page_endpoint,
	code_page_endpoints,
	normalize_name,
)

LOOKUPS_PER_WINDOW = 3
CODE_PAGES_PER_WINDOW = 120
WINDOW_S = 60 * 60
CODE_CACHE_S = 60 * 60
CONNECT_TIMEOUT_S = 5
READ_TIMEOUT_S = 15


def _connect(platform: Platform, init_command: str | None = None) -> Connection:
	return pymysql.connect(
		**database(platform),
		**login(platform),
		charset="utf8mb4",
		connect_timeout=CONNECT_TIMEOUT_S,
		read_timeout=READ_TIMEOUT_S,
		init_command=init_command,
	)


def _records(platform: Platform) -> Callable[[], AbstractContextManager[ProductionRecords]]:
	"""Opens a read-only session on the platform's production record, configured in site_config.json."""

	@contextmanager
	def opened() -> Generator[ProductionRecords]:
		with closing(_connect(platform, init_command="SET SESSION TRANSACTION READ ONLY")) as connection:
			yield ProductionRecords(connection, platform)

	return opened


def _record_story(platform: Platform, vin: str, name: str) -> None:
	"""Log the story told; a failure is logged and never costs the visitor their story."""
	try:
		with closing(_connect(platform)) as connection:
			ProductionRecords(connection, platform).record_story(vin, name, frappe.utils.now_datetime())
	except pymysql.MySQLError:
		frappe.log_error(title="VIN Storyteller: could not log a story told")


def stories_told(platform: Platform, search: str) -> tuple[tuple[str, str, str], ...] | None:
	"""For the desk report Stories Told, which checks who asks; never a web function. None when the record can't be
	read."""
	try:
		with _records(platform)() as records:
			return records.stories_told(search)
	except pymysql.MySQLError:
		frappe.log_error(title="VIN Storyteller: production record unavailable")
		return None


# Messages are marked with _lt and translated with _ where they are answered (messages.py); {0} is the limit.
LIMITED = _lt("You've used your {0} lookups for this hour. Please try again later.")


CODE_PAGES_LIMITED = _lt("You've opened {0} code pages this hour. Please try again later.")


def _count_lookup(
	counter: str = "lookups",
	limit: int = LOOKUPS_PER_WINDOW,
	message: str = LIMITED,
	shown: int | None = None,
) -> None:
	"""Count one request against the client; past the limit, answer 429 (RateLimitExceededError) with `message`,
	its {0} the limit (or `shown`, the limit the message names)."""
	client = client_address(frappe.local.request_ip)
	key = frappe.cache.make_key(f"vin_storyteller:{counter}:{client}")
	count = cast("int", frappe.cache.incrby(key, 1))
	# A counter that has no end, a new one included, gets its hour here: without one it would refuse the client for good.
	if cast("int", frappe.cache.ttl(key)) < 0:
		frappe.cache.expire(key, WINDOW_S)
	if count > limit:
		frappe.throw(_(message).format(limit if shown is None else shown), frappe.RateLimitExceededError)


NAME_REQUIRED = _lt("Please enter your name. Every story told is logged with the name given.")
NOT_ON_RECORD = _lt("That isn't a VIN on record.")


@frappe.whitelist(allow_guest=True, methods=["GET"])
def tell(vin: str = "", name: str = "", platform: str = "") -> dict[str, object]:
	cars = of_request(platform)
	# None is answered as invalid below, without the database or a counted lookup.
	read = cars.read_number(vin)
	if read:
		try:
			visitor = normalize_name(name)
		except InvalidName:
			return {"status": "invalid", "message": _(NAME_REQUIRED)}
		_count_lookup()
		_record_story(cars, read[1], visitor)
	try:
		return answer(vin, cars, _records(cars), (pymysql.MySQLError,))
	except RecordsUnavailable:
		frappe.log_error(title="VIN Storyteller: production record unavailable")
		return {"status": "error", "message": _(UNAVAILABLE)}


@frappe.whitelist(allow_guest=True, methods=["GET"])
def meaning(vin: str = "", field: str = "", code: str = "", platform: str = "") -> dict[str, object]:
	"""What a code on the car's own label means. The app stores nothing of it."""
	_count_lookup("code_pages", CODE_PAGES_PER_WINDOW, CODE_PAGES_LIMITED)
	cars = of_request(platform)
	try:
		return meaning_answer(vin, field, code, cars, _records(cars), (pymysql.MySQLError,))
	except RecordsUnavailable:
		frappe.log_error(title="VIN Storyteller: production record unavailable")
		return {"status": "error", "message": _(RECORD_UNAVAILABLE)}


def _cached(platform: Platform, key: str | None, build: Callable[[], dict[str, object]]) -> dict[str, object]:
	"""A code page or index answer, from the cache when it holds one; errors and invalid requests are never cached."""
	# get_value/set_value add the site prefix; the language is in the key because the answer's text is translated.
	cache_key = f"vin_storyteller:page:{platform.key}:{frappe.local.lang or 'en'}:{key}" if key else None
	if cache_key and (hit := frappe.cache.get_value(cache_key)):
		return cast("dict[str, object]", hit)
	try:
		body = build()
	except RecordsUnavailable:
		frappe.log_error(title="VIN Storyteller: production record unavailable")
		return {"status": "error", "message": _(RECORD_UNAVAILABLE)}
	if cache_key and body["status"] in ("found", "not_found"):
		frappe.cache.set_value(cache_key, body, expires_in_sec=CODE_CACHE_S)
	return body


@frappe.whitelist(allow_guest=True, methods=["GET"])
def code(kind: str = "", code: str = "", model: str = "", platform: str = "") -> dict[str, object]:
	"""A paint, interior or option code's page: its production stats from the factory records."""
	_count_lookup("code_pages", CODE_PAGES_PER_WINDOW, CODE_PAGES_LIMITED)
	cars = of_request(platform)
	return _cached(
		cars,
		page_key(kind, code, model, cars),
		lambda: code_answer(kind, code, model, cars, _records(cars), (pymysql.MySQLError,)),
	)


@frappe.whitelist(allow_guest=True, methods=["GET"])
def codes(kind: str = "", platform: str = "") -> dict[str, object]:
	"""Every paint, interior or option code in the factory records, with its total and models."""
	_count_lookup("code_pages", CODE_PAGES_PER_WINDOW, CODE_PAGES_LIMITED)
	cars = of_request(platform)
	key = f"index:{kind}" if kind in CODE_KINDS else None
	return _cached(cars, key, lambda: index_answer(kind, _records(cars), (pymysql.MySQLError,)))


@frappe.whitelist(allow_guest=True, methods=["GET"])
def stats(platform: str = "") -> dict[str, object]:
	"""The production statistics page's data: every factory-record car, counted by model year, model, region,
	paint, interior, model line, transmission, build month, colour pair and exact-spec rarity."""
	_count_lookup("code_pages", CODE_PAGES_PER_WINDOW, CODE_PAGES_LIMITED)
	cars = of_request(platform)
	return _cached(cars, "stats", lambda: stats_answer(cars, _records(cars), (pymysql.MySQLError,)))


@frappe.whitelist(allow_guest=True, methods=["GET"])
def search(platform: str = "", **params: str) -> dict[str, object]:
	"""Car search for the stats page: q (VIN fragment or code), model, market, region, from, to, paint, interior,
	option, page. Full VINs (operator, 2026-11-12). Counted with the code pages; answers cached for CODE_CACHE_S."""
	_count_lookup("code_pages", CODE_PAGES_PER_WINDOW, CODE_PAGES_LIMITED)
	cars = of_request(platform)
	params = {k: v for k, v in params.items() if k != "cmd"}
	try:
		key = f"search:{parse_query(params, cars).key()}"
	except InvalidSearch:
		key = None
	return _cached(cars, key, lambda: search_answer(params, cars, _records(cars), (pymysql.MySQLError,)))


@frappe.whitelist(allow_guest=True, methods=["GET"])
def search_export(platform: str = "", **params: str) -> Response | None:
	"""The same search as `search`, every matching car (up to the scan limit) as a CSV download. Counted with the
	code pages; not cached (a download is a one-off). A visitor's browser opens it, so a refusal is a page."""
	_count_lookup("code_pages", CODE_PAGES_PER_WINDOW, CODE_PAGES_LIMITED)
	cars = of_request(platform)
	params = {k: v for k, v in params.items() if k != "cmd"}
	try:
		result = search_csv(params, cars, _records(cars), (pymysql.MySQLError,))
	except RecordsUnavailable:
		frappe.log_error(title="VIN Storyteller: production record unavailable")
		return _notice(cars, _(RECORD_UNAVAILABLE), 503, "/stats#find", _("Back to the search"))
	if isinstance(result, dict):
		return _notice(cars, str(result["message"]), 400, "/stats#find", _("Back to the search"))
	filename, text = result
	frappe.response["type"] = "download"
	frappe.response["filename"] = filename
	frappe.response["filecontent"] = text.encode("utf-8")
	frappe.response["content_type"] = "text/csv; charset=utf-8"
	return None


def _notice(platform: Platform, message: str, status: int, path: str, label: str) -> Response:
	page = notice_html(message, base_url(platform) + platform.pages + path, label, platform)
	return Response(page, status=status, mimetype="text/html")


SHARES_PER_WINDOW = 600  # link-preview crawlers fetch from few addresses; the card is cached per key
SHARE_CACHE_S = 60 * 60


ShareInputs = tuple[Story, tuple[str | None, str], tuple[str | None, str]]


def _share_inputs(platform: Platform, vin: str) -> ShareInputs | None:
	"""The story a share link shows, its swatch hints and its interior's look, or None (not a key on record)."""
	import json

	story = share_story(vin, platform, _records(platform), (pymysql.MySQLError,))
	if story is None:
		return None
	with open(platform.swatches, encoding="utf-8") as handle:
		swatches = json.load(handle)
	return story, swatch_hints(swatches, story), interior_look(swatches, story)


def _share_urls(platform: Platform, key: str) -> tuple[str, str]:
	base = base_url(platform)
	asked = {"vin": key}
	# The card is fetched without its page, so its address says whose cars these are where the site has several.
	of = {"platform": link_key(platform)} if link_key(platform) else {}
	return (
		f"{base}{platform.pages}?{urllib.parse.urlencode(asked, quote_via=urllib.parse.quote)}",
		f"{base}/api/method/vin_storyteller.api.share_image?"
		+ urllib.parse.urlencode({**asked, **of}, quote_via=urllib.parse.quote),
	)


@frappe.whitelist(allow_guest=True, methods=["GET"])
def share(vin: str = "", platform: str = "") -> Response:
	"""A story's share link (card 391): link-preview tags for Facebook, Messenger and forums, then on to the story.
	Never logged and never a lookup: it shows only the story's headline."""
	_count_lookup("shares", SHARES_PER_WINDOW, CODE_PAGES_LIMITED, CODE_PAGES_PER_WINDOW)
	cars = of_request(platform)
	try:
		found = _share_inputs(cars, vin)
	except RecordsUnavailable:
		frappe.log_error(title="VIN Storyteller: production record unavailable")
		return Response(_(UNAVAILABLE), status=503, mimetype="text/plain")
	if found is None:
		return _notice(cars, _(NOT_ON_RECORD), 404, "", _("Look up a car in the VIN Storyteller"))
	story, (_paint, hint), _interior = found
	page, image = _share_urls(cars, story.vin)
	return Response(preview_html(story, cars, page, image, hint), mimetype="text/html")


@frappe.whitelist(allow_guest=True, methods=["GET"])
def share_image(vin: str = "", platform: str = "") -> Response:
	"""A story's share card, 1200x630 PNG, cached per key for SHARE_CACHE_S."""
	_count_lookup("shares", SHARES_PER_WINDOW, CODE_PAGES_LIMITED, CODE_PAGES_PER_WINDOW)
	cars = of_request(platform)
	# Per language too: the card's text is translated.
	number = "".join((vin or "").split()).upper()[:20]
	key = f"vin_storyteller:share:{cars.key}:{frappe.local.lang or 'en'}:{number}"
	png: bytes = cast("bytes", frappe.cache.get_value(key))
	if not png:
		try:
			found = _share_inputs(cars, vin)
		except RecordsUnavailable:
			frappe.log_error(title="VIN Storyteller: production record unavailable")
			return Response(_(UNAVAILABLE), status=503, mimetype="text/plain")
		if found is None:
			return Response(_(NOT_ON_RECORD), status=404, mimetype="text/plain")
		story, (paint, hint), interior = found
		png = render_card(story, cars, paint, hint, interior)
		frappe.cache.set_value(key, png, expires_in_sec=SHARE_CACHE_S)
	response = Response(png, mimetype="image/png")
	response.headers["Cache-Control"] = f"public, max-age={SHARE_CACHE_S}"
	return response


REPORTS_PER_WINDOW = 5
REPORTS_LIMITED = _lt("You've sent {0} reports this hour. Please try again later.")


def _missing_range(platform: Platform, vin: str) -> str:
	"""The known missing range a reported VIN falls in, as 'year first-last', or "" (none, or the record is down)."""
	try:
		with _records(platform)() as records:
			missing, _total = records.missing_ranges(parse_query({"q": vin}, platform))
	except pymysql.MySQLError:
		return ""
	if not missing:
		return ""
	gap = missing[0]
	return f"{gap.model_year} {gap.first}-{gap.last}".strip()


@frappe.whitelist(allow_guest=True, methods=["POST"])
def report_lost_vin(
	vin: str = "",
	email: str = "",
	name: str = "",
	details: str = "",
	website: str = "",
	platform: str = "",
	**_form: str,
) -> dict[str, str]:
	"""The lost-VIN page's form (multipart, the tag photo in `photo`): a VIN tag saved as a Lost VIN Report, for the
	editors to read and add (operator, 2026-12-15: into the ERP, not CRM, not email). `website` is a honeypot a
	person never fills: a report with it is answered as sent and dropped. A Turnstile token is required (403 without),
	then REPORTS_PER_WINDOW reports an hour per client."""
	if website:
		return {"status": "sent", "reference": ""}
	cars = of_request(platform)
	reports.require_human(frappe.form_dict)
	_count_lookup("reports", REPORTS_PER_WINDOW, REPORTS_LIMITED)
	upload = frappe.request.files.get("photo")
	data = upload.stream.read(PHOTO_MAX_BYTES + 1) if upload else b""
	try:
		fields = report_fields(vin, email, name, details)
		photo, extension = clean_photo(data)
	except InvalidReport as error:
		return {"status": "invalid", "message": str(error)}
	reference = reports.save_report(
		fields, photo, extension, _missing_range(cars, fields.vin), link_key(cars)
	)
	return {"status": "sent", "reference": reference}


class PublicSite(Protocol):
	"""What the sitemap hook reads of frappe-public-site-router's site: the route its pages live under."""

	route_prefix: str


def sitemap_routes(site: PublicSite) -> list[tuple[str, None]]:
	"""public_site_sitemap_routes hook (frappe-public-site-router): every code page on a site that publishes the
	dynamic code-page Web Pages. A database failure leaves the code pages out of the sitemap rather than breaking it."""
	return [
		(endpoint, None) for platform in of_website() for endpoint in _code_pages(site.route_prefix, platform)
	]


def _code_pages(prefix: str, platform: Platform) -> list[str]:
	route = code_page_endpoint(prefix, "paint", "<code>", pages=platform.pages)
	if not frappe.db.exists("Web Page", {"route": route, "published": 1, "dynamic_route": 1}):
		return []
	try:
		with _records(platform)() as records:
			index = {kind: records.code_index(kind) for kind in CODE_KINDS}
	except pymysql.MySQLError:
		frappe.log_error(title="VIN Storyteller: code pages left out of the sitemap")
		return []
	return code_page_endpoints(prefix, index, platform.pages)
