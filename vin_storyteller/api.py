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
from contextlib import closing, contextmanager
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
	page_key,
	search_answer,
	search_csv,
	share_story,
	stats_answer,
)
from vin_storyteller.client import client_address
from vin_storyteller.lost_reports import PHOTO_MAX_BYTES, InvalidReport, clean_photo, report_fields
from vin_storyteller.messages import _, _lt
from vin_storyteller.repository import ProductionRecords
from vin_storyteller.search import InvalidSearch, parse_query
from vin_storyteller.share import interior_look, notice_html, preview_html, render_card, swatch_hints
from vin_storyteller.story import (
	CODE_KINDS,
	CODE_PAGE_ROUTES,
	InvalidName,
	InvalidVin,
	Story,
	code_page_endpoints,
	is_chassis_number,
	is_frame_number,
	normalize_chassis,
	normalize_frame,
	normalize_name,
	normalize_vin,
)

LOOKUPS_PER_WINDOW = 3
CODE_PAGES_PER_WINDOW = 120
WINDOW_S = 60 * 60
CODE_CACHE_S = 60 * 60
CONNECT_TIMEOUT_S = 5
READ_TIMEOUT_S = 15
DEFAULT_DB = "3s_production"
DEFAULT_PORT = 3306


def _connect(init_command: str | None = None) -> Connection:
	conf = frappe.conf
	return pymysql.connect(
		host=conf.get("vin_storyteller_db_host", "localhost"),
		port=int(conf.get("vin_storyteller_db_port", DEFAULT_PORT)),
		user=cast("str", conf.get("vin_storyteller_db_user")),
		password=cast("str", conf.get("vin_storyteller_db_password")),
		database=conf.get("vin_storyteller_db_name", DEFAULT_DB),
		charset="utf8mb4",
		connect_timeout=CONNECT_TIMEOUT_S,
		read_timeout=READ_TIMEOUT_S,
		init_command=init_command,
	)


@contextmanager
def _records() -> Generator[ProductionRecords]:
	"""A read-only session on the production record, configured in site_config.json."""
	with closing(_connect(init_command="SET SESSION TRANSACTION READ ONLY")) as connection:
		yield ProductionRecords(connection)


def _record_story(vin: str, name: str) -> None:
	"""Log the story told; a failure is logged and never costs the visitor their story."""
	try:
		with closing(_connect()) as connection:
			ProductionRecords(connection).record_story(vin, name, frappe.utils.now_datetime())
	except pymysql.MySQLError:
		frappe.log_error(title="VIN Storyteller: could not log a story told")


def stories_told(search: str) -> tuple[tuple[str, str, str], ...] | None:
	"""For the desk report Stories Told, which checks who asks; never a web function. None when the record can't be
	read."""
	try:
		with _records() as records:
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
def tell(vin: str = "", name: str = "") -> dict[str, object]:
	try:
		normalized = (
			normalize_chassis(vin)
			if is_chassis_number(vin)
			else normalize_frame(vin)
			if is_frame_number(vin)
			else normalize_vin(vin)
		)
	except InvalidVin:
		normalized = None  # answered as invalid below, without touching the database or the client's lookups
	if normalized:
		try:
			visitor = normalize_name(name)
		except InvalidName:
			return {"status": "invalid", "message": _(NAME_REQUIRED)}
		_count_lookup()
		_record_story(normalized, visitor)
	try:
		return answer(vin, _records, (pymysql.MySQLError,))
	except RecordsUnavailable:
		frappe.log_error(title="VIN Storyteller: production record unavailable")
		return {"status": "error", "message": _(UNAVAILABLE)}


def _cached(key: str | None, build: Callable[[], dict[str, object]]) -> dict[str, object]:
	"""A code page or index answer, from the cache when it holds one; errors and invalid requests are never cached."""
	# get_value/set_value add the site prefix; the language is in the key because the answer's text is translated.
	cache_key = f"vin_storyteller:page:{frappe.local.lang or 'en'}:{key}" if key else None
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
def code(kind: str = "", code: str = "", model: str = "") -> dict[str, object]:
	"""A paint, interior or option code's page: its production stats from the factory records."""
	_count_lookup("code_pages", CODE_PAGES_PER_WINDOW, CODE_PAGES_LIMITED)
	return _cached(
		page_key(kind, code, model), lambda: code_answer(kind, code, model, _records, (pymysql.MySQLError,))
	)


@frappe.whitelist(allow_guest=True, methods=["GET"])
def codes(kind: str = "") -> dict[str, object]:
	"""Every paint, interior or option code in the factory records, with its total and models."""
	_count_lookup("code_pages", CODE_PAGES_PER_WINDOW, CODE_PAGES_LIMITED)
	key = f"index:{kind}" if kind in CODE_KINDS else None
	return _cached(key, lambda: index_answer(kind, _records, (pymysql.MySQLError,)))


@frappe.whitelist(allow_guest=True, methods=["GET"])
def stats() -> dict[str, object]:
	"""The production statistics page's data: every factory-record car, counted by model year, model, region,
	paint, interior, model line, transmission, build month, colour pair and exact-spec rarity."""
	_count_lookup("code_pages", CODE_PAGES_PER_WINDOW, CODE_PAGES_LIMITED)
	return _cached("stats", lambda: stats_answer(_records, (pymysql.MySQLError,)))


@frappe.whitelist(allow_guest=True, methods=["GET"])
def search(**params: str) -> dict[str, object]:
	"""Car search for the stats page: q (VIN fragment or code), model, market, region, from, to, paint, interior,
	option, page. Full VINs (operator, 2026-11-12). Counted with the code pages; answers cached for CODE_CACHE_S."""
	_count_lookup("code_pages", CODE_PAGES_PER_WINDOW, CODE_PAGES_LIMITED)
	params = {k: v for k, v in params.items() if k != "cmd"}
	try:
		key = f"search:{parse_query(params).key()}"
	except InvalidSearch:
		key = None
	return _cached(key, lambda: search_answer(params, _records, (pymysql.MySQLError,)))


@frappe.whitelist(allow_guest=True, methods=["GET"])
def search_export(**params: str) -> Response | None:
	"""The same search as `search`, every matching car (up to the scan limit) as a CSV download. Counted with the
	code pages; not cached (a download is a one-off). A visitor's browser opens it, so a refusal is a page."""
	_count_lookup("code_pages", CODE_PAGES_PER_WINDOW, CODE_PAGES_LIMITED)
	params = {k: v for k, v in params.items() if k != "cmd"}
	try:
		result = search_csv(params, _records, (pymysql.MySQLError,))
	except RecordsUnavailable:
		frappe.log_error(title="VIN Storyteller: production record unavailable")
		return _notice(_(RECORD_UNAVAILABLE), 503, "/storyteller/stats#find", _("Back to the search"))
	if isinstance(result, dict):
		return _notice(str(result["message"]), 400, "/storyteller/stats#find", _("Back to the search"))
	filename, text = result
	frappe.response["type"] = "download"
	frappe.response["filename"] = filename
	frappe.response["filecontent"] = text.encode("utf-8")
	frappe.response["content_type"] = "text/csv; charset=utf-8"
	return None


def _notice(message: str, status: int, path: str, label: str) -> Response:
	page = notice_html(message, frappe.utils.get_url(path), label)
	return Response(page, status=status, mimetype="text/html")


SHARES_PER_WINDOW = 600  # link-preview crawlers fetch from few addresses; the card is cached per key
SHARE_CACHE_S = 60 * 60


ShareInputs = tuple[Story, tuple[str | None, str], tuple[str | None, str]]


def _share_inputs(vin: str) -> ShareInputs | None:
	"""The story a share link shows, its swatch hints and its interior's look, or None (not a key on record)."""
	import json

	story = share_story(vin, _records, (pymysql.MySQLError,))
	if story is None:
		return None
	path = frappe.get_app_path("vin_storyteller", "public", "data", "swatches.json")
	with open(path, encoding="utf-8") as handle:
		swatches = json.load(handle)
	return story, swatch_hints(swatches, story), interior_look(swatches, story)


def _share_urls(key: str) -> tuple[str, str]:
	base = frappe.utils.get_url()
	quoted = urllib.parse.quote(key)
	return (
		f"{base}/storyteller?vin={quoted}",
		f"{base}/api/method/vin_storyteller.api.share_image?vin={quoted}",
	)


@frappe.whitelist(allow_guest=True, methods=["GET"])
def share(vin: str = "") -> Response:
	"""A story's share link (card 391): link-preview tags for Facebook, Messenger and forums, then on to the story.
	Never logged and never a lookup: it shows only the story's headline."""
	_count_lookup("shares", SHARES_PER_WINDOW, CODE_PAGES_LIMITED, CODE_PAGES_PER_WINDOW)
	try:
		found = _share_inputs(vin)
	except RecordsUnavailable:
		frappe.log_error(title="VIN Storyteller: production record unavailable")
		return Response(_(UNAVAILABLE), status=503, mimetype="text/plain")
	if found is None:
		return _notice(_(NOT_ON_RECORD), 404, "/storyteller", _("Look up a car in the VIN Storyteller"))
	story, (_paint, hint), _interior = found
	page, image = _share_urls(story.vin)
	return Response(preview_html(story, page, image, hint), mimetype="text/html")


@frappe.whitelist(allow_guest=True, methods=["GET"])
def share_image(vin: str = "") -> Response:
	"""A story's share card, 1200x630 PNG, cached per key for SHARE_CACHE_S."""
	_count_lookup("shares", SHARES_PER_WINDOW, CODE_PAGES_LIMITED, CODE_PAGES_PER_WINDOW)
	# Per language too: the card's text is translated.
	key = f"vin_storyteller:share:{frappe.local.lang or 'en'}:{''.join((vin or '').split()).upper()[:20]}"
	png: bytes = cast("bytes", frappe.cache.get_value(key))
	if not png:
		try:
			found = _share_inputs(vin)
		except RecordsUnavailable:
			frappe.log_error(title="VIN Storyteller: production record unavailable")
			return Response(_(UNAVAILABLE), status=503, mimetype="text/plain")
		if found is None:
			return Response(_(NOT_ON_RECORD), status=404, mimetype="text/plain")
		story, (paint, hint), interior = found
		png = render_card(story, paint, hint, interior)
		frappe.cache.set_value(key, png, expires_in_sec=SHARE_CACHE_S)
	response = Response(png, mimetype="image/png")
	response.headers["Cache-Control"] = f"public, max-age={SHARE_CACHE_S}"
	return response


REPORTS_PER_WINDOW = 5
REPORTS_LIMITED = _lt("You've sent {0} reports this hour. Please try again later.")


def _missing_range(vin: str) -> str:
	"""The known missing range a reported VIN falls in, as 'year first-last', or "" (none, or the record is down)."""
	try:
		with _records() as records:
			missing, _total = records.missing_ranges(parse_query({"q": vin}))
	except pymysql.MySQLError:
		return ""
	if not missing:
		return ""
	gap = missing[0]
	return f"{gap.model_year} {gap.first}-{gap.last}".strip()


@frappe.whitelist(allow_guest=True, methods=["POST"])
def report_lost_vin(
	vin: str = "", email: str = "", name: str = "", details: str = "", website: str = "", **_form: str
) -> dict[str, str]:
	"""The lost-VIN page's form (multipart, the tag photo in `photo`): a VIN tag saved as a Lost VIN Report, for the
	editors to read and add (operator, 2026-12-15: into the ERP, not CRM, not email). `website` is a honeypot a
	person never fills: a report with it is answered as sent and dropped. A Turnstile token is required (403 without),
	then REPORTS_PER_WINDOW reports an hour per client."""
	if website:
		return {"status": "sent", "reference": ""}
	reports.require_human(frappe.form_dict)
	_count_lookup("reports", REPORTS_PER_WINDOW, REPORTS_LIMITED)
	upload = frappe.request.files.get("photo")
	data = upload.stream.read(PHOTO_MAX_BYTES + 1) if upload else b""
	try:
		fields = report_fields(vin, email, name, details)
		photo, extension = clean_photo(data)
	except InvalidReport as error:
		return {"status": "invalid", "message": str(error)}
	reference = reports.save_report(fields, photo, extension, _missing_range(fields.vin))
	return {"status": "sent", "reference": reference}


class PublicSite(Protocol):
	"""What the sitemap hook reads of frappe-public-site-router's site: the route its pages live under."""

	route_prefix: str


def sitemap_routes(site: PublicSite) -> list[tuple[str, None]]:
	"""public_site_sitemap_routes hook (frappe-public-site-router): every code page on a site that publishes the
	dynamic code-page Web Pages. A database failure leaves the code pages out of the sitemap rather than breaking it."""
	routes = {kind: f"{site.route_prefix}/{route}" for kind, route in CODE_PAGE_ROUTES.items()}
	if not frappe.db.exists("Web Page", {"route": routes["paint"], "published": 1, "dynamic_route": 1}):
		return []
	try:
		with _records() as records:
			index = {kind: records.code_index(kind) for kind in CODE_KINDS}
	except pymysql.MySQLError:
		frappe.log_error(title="VIN Storyteller: code pages left out of the sitemap")
		return []
	return [(endpoint, None) for endpoint in code_page_endpoints(site.route_prefix, index)]
