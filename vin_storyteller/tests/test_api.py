# SPDX-License-Identifier: AGPL-3.0-or-later
"""The public endpoints on a real site, reading a real MariaDB production record (base.py): every answer, the
per-client limits, the cache, the story log, and the generic answer when the record can't be read."""

import html
import importlib
import socket
from typing import cast
from unittest.mock import patch

import pymysql

import frappe
from vin_storyteller import api, assets, hooks
from vin_storyteller.answer import RECORD_UNAVAILABLE, UNAVAILABLE
from vin_storyteller.tests.base import CLIENT, FORGED, ProductionRecordTestCase, record_config
from vin_storyteller.tests.cars_3s.numbers import CHASSIS_NOT_ON_RECORD, EXPORT_NOT_ON_RECORD
from vin_storyteller.tests.shapes import codes_of, page_of, search_of, story_of

VIN = "JA3AM84J3NY000004"  # production_record.py's main car under test
UNAVAILABLE_TITLE = "VIN Storyteller: production record unavailable"


def closed_port() -> int:
	"""A local port nothing listens on: bound, read, released."""
	with socket.socket() as probe:
		probe.bind(("127.0.0.1", 0))
		return probe.getsockname()[1]


class TestModules(ProductionRecordTestCase):
	def test_the_modules_frappe_loads_before_coverage_starts(self) -> None:
		# frappe imports hooks (and may import the endpoints and the jinja method) at start-up, before the test
		# run's coverage starts: read them again here.
		self.assertEqual(importlib.reload(hooks).app_name, "vin_storyteller")
		self.assertEqual(hooks.public_site_sitemap_routes, ["vin_storyteller.api.sitemap_routes"])
		self.assertEqual(hooks.jinja, {"methods": ["vin_storyteller.assets.vin_storyteller_asset_version"]})
		self.assertTrue(importlib.reload(assets).vin_storyteller_asset_version())
		self.assertEqual(importlib.reload(api).LOOKUPS_PER_WINDOW, 3)


class TestTell(ProductionRecordTestCase):
	def setUp(self) -> None:
		super().setUp()
		self.query("DELETE FROM StoriesTold")  # the log is committed by the app's own sessions

	def test_a_vin_tells_its_story_and_is_logged_with_the_name_given(self) -> None:
		body = api.tell(vin=f" {VIN.lower()} ", name="  Test   Owner ")
		self.assertEqual(body["status"], "found")
		self.assertEqual(story_of(body)["vin"], VIN)
		self.assertEqual(
			self.query("SELECT VIN, Name FROM StoriesTold WHERE Name = %s", ("Test Owner",)),
			[(VIN, "Test Owner")],
		)

	def test_a_chassis_number_and_a_frame_number_are_looked_up_as_themselves(self) -> None:
		self.assertEqual(
			api.tell(vin="z16a 0011452", name="Owner"),
			{"status": "not_found", "message": CHASSIS_NOT_ON_RECORD},
		)
		self.assertEqual(
			api.tell(vin="DMN-Z16APY00001", name="Owner"),
			{"status": "not_found", "message": EXPORT_NOT_ON_RECORD.format(kind="frame number")},
		)
		self.assertEqual(
			self.query("SELECT VIN FROM StoriesTold WHERE Name = %s ORDER BY ID", ("Owner",)),
			[("Z16A-0011452",), ("DMNZ16APY00001",)],
		)

	def test_a_typo_never_reaches_the_record_or_uses_a_lookup(self) -> None:
		for _ in range(api.LOOKUPS_PER_WINDOW + 1):
			self.assertEqual(api.tell(vin="not a vin", name="")["status"], "invalid")
		self.assertEqual(self.query("SELECT COUNT(*) FROM StoriesTold"), [(0,)])

	def test_a_lookup_needs_a_name(self) -> None:
		self.assertEqual(api.tell(vin=VIN, name="  "), {"status": "invalid", "message": api.NAME_REQUIRED})
		self.assertEqual(self.query("SELECT COUNT(*) FROM StoriesTold"), [(0,)])

	def test_a_client_gets_three_lookups_an_hour(self) -> None:
		for _ in range(api.LOOKUPS_PER_WINDOW):
			self.assertEqual(api.tell(vin=VIN, name="Owner")["status"], "found")
		with self.assertRaises(frappe.RateLimitExceededError):
			api.tell(vin=VIN, name="Owner")
		self.assertEqual(self.query("SELECT COUNT(*) FROM StoriesTold WHERE Name = 'Owner'"), [(3,)])

	def test_a_story_log_that_fails_never_costs_the_story(self) -> None:
		failure = pymysql.err.OperationalError(2013, "Lost connection")
		with (
			patch.object(api.ProductionRecords, "record_story", side_effect=failure),
			patch.object(frappe, "log_error") as log_error,
		):
			self.assertEqual(api.tell(vin=VIN, name="Owner")["status"], "found")
		log_error.assert_called_once_with(title="VIN Storyteller: could not log a story told")

	def test_an_unreadable_record_gets_the_generic_answer(self) -> None:
		with (
			patch.dict(frappe.conf, record_config(closed_port())),
			patch.object(frappe, "log_error") as log_error,
		):
			self.assertEqual(api.tell(vin=VIN, name="Owner"), {"status": "error", "message": UNAVAILABLE})
		self.assertEqual(
			[call.kwargs["title"] for call in log_error.call_args_list],
			["VIN Storyteller: could not log a story told", UNAVAILABLE_TITLE],
		)


class TestCodePages(ProductionRecordTestCase):
	def test_a_code_page_is_answered_once_and_then_from_the_cache(self) -> None:
		body = api.code(kind="paint", code="t87")
		self.assertEqual(body["status"], "found")
		self.assertEqual(page_of(body)["code"], "T87")
		with patch.dict(frappe.conf, record_config(closed_port())):
			self.assertEqual(api.code(kind="paint", code="T87"), body)  # the record is never read again

	def test_a_code_not_on_record_is_cached_and_an_invalid_one_never_is(self) -> None:
		self.assertEqual(api.code(kind="paint", code="ZZZ")["status"], "not_found")
		self.assertEqual(api.code(kind="bogus", code="T87")["status"], "invalid")
		with patch.dict(frappe.conf, record_config(closed_port())):
			self.assertEqual(api.code(kind="paint", code="ZZZ")["status"], "not_found")
			self.assertEqual(api.code(kind="bogus", code="T87")["status"], "invalid")

	def test_an_option_code_goes_with_its_model_code(self) -> None:
		body = api.code(kind="option", code="XA1", model="z16a")
		self.assertEqual(body["status"], "found")
		self.assertEqual(page_of(body)["model_code"], "Z16A")

	def test_each_kind_has_an_index(self) -> None:
		body = api.codes(kind="paint")
		self.assertEqual(body["status"], "found")
		self.assertLessEqual({"T87", "R25"}, {entry["code"] for entry in codes_of(body)})
		self.assertEqual(api.codes(kind="bogus")["status"], "invalid")

	def test_the_stats_page_counts_the_factory_records(self) -> None:
		body = api.stats()
		self.assertEqual(body["status"], "found")
		self.assertIn("stats", body)

	def test_a_client_gets_its_code_pages_per_hour(self) -> None:
		key = frappe.cache.make_key(f"vin_storyteller:code_pages:{CLIENT}")
		frappe.cache.setex(key, api.WINDOW_S, api.CODE_PAGES_PER_WINDOW)
		with self.assertRaises(frappe.RateLimitExceededError):
			api.codes(kind="paint")

	def test_a_count_always_ends(self) -> None:
		key = frappe.cache.make_key(f"vin_storyteller:code_pages:{CLIENT}")
		api.codes(kind="paint")
		self.assertTrue(0 < cast("int", frappe.cache.ttl(key)) <= api.WINDOW_S)
		frappe.cache.set(key, api.CODE_PAGES_PER_WINDOW)  # one that lost its end
		with self.assertRaises(frappe.RateLimitExceededError):
			api.codes(kind="paint")
		self.assertTrue(0 < cast("int", frappe.cache.ttl(key)) <= api.WINDOW_S)

	def test_a_forged_cloudflare_header_never_takes_another_clients_count(self) -> None:
		key = frappe.cache.make_key(f"vin_storyteller:code_pages:{FORGED}")
		frappe.cache.setex(key, api.WINDOW_S, api.CODE_PAGES_PER_WINDOW)
		self.assertEqual(api.codes(kind="paint")["status"], "found")

	def test_an_unreadable_record_is_logged_and_never_cached(self) -> None:
		with (
			patch.dict(frappe.conf, record_config(closed_port())),
			patch.object(frappe, "log_error") as log_error,
		):
			unavailable = {"status": "error", "message": RECORD_UNAVAILABLE}
			self.assertEqual(api.code(kind="paint", code="T87"), unavailable)
			self.assertEqual(api.codes(kind="paint")["status"], "error")
			self.assertEqual(api.stats(), unavailable)
		self.assertEqual(log_error.call_count, 3)
		self.assertEqual(api.code(kind="paint", code="T87")["status"], "found")


class TestSearch(ProductionRecordTestCase):
	def test_a_search_finds_cars_and_ignores_frappes_cmd(self) -> None:
		body = api.search(cmd="vin_storyteller.api.search", q="JA3AM84J3NY")
		self.assertEqual(body["status"], "found")
		self.assertIn(VIN, {car["vin"] for car in search_of(body)["cars"]})
		with patch.dict(frappe.conf, record_config(closed_port())):
			self.assertEqual(api.search(q="JA3AM84J3NY"), body)  # cached

	def test_an_invalid_search_is_answered_and_never_cached(self) -> None:
		self.assertEqual(api.search(page="x")["status"], "invalid")
		self.assertEqual(frappe.cache.get_keys("vin_storyteller:page:"), [])

	def test_an_export_downloads_every_matching_car_as_csv(self) -> None:
		self.assertIsNone(api.search_export(cmd="vin_storyteller.api.search_export", q="JA3AM84J3NY"))
		self.assertEqual(frappe.response["type"], "download")
		self.assertEqual(frappe.response["filename"], "3shub-storyteller-search.csv")
		self.assertEqual(frappe.response["content_type"], "text/csv; charset=utf-8")
		self.assertIn(VIN.encode(), frappe.response["filecontent"])

	def test_a_refused_export_is_a_page_that_says_why_and_leads_back(self) -> None:
		for asked, why in (({"paint": "!"}, "Paint: type a code"), ({}, "Narrow the search")):
			refused = api.search_export(**asked)
			assert refused is not None
			self.assertEqual((refused.status_code, refused.mimetype), (400, "text/html"))
			page = refused.get_data(as_text=True)
			self.assertIn(why, page)
			self.assertIn("/storyteller/stats#find", page)

	def test_an_unreadable_record_gets_the_generic_answer(self) -> None:
		with (
			patch.dict(frappe.conf, record_config(closed_port())),
			patch.object(frappe, "log_error") as log_error,
		):
			self.assertEqual(api.search(q="JA3AM84J3NY")["status"], "error")
			unavailable = api.search_export(q="JA3AM84J3NY")
			assert unavailable is not None
			self.assertEqual(unavailable.status_code, 503)
			self.assertIn(html.escape(RECORD_UNAVAILABLE), unavailable.get_data(as_text=True))
		self.assertEqual(log_error.call_count, 2)


class TestShare(ProductionRecordTestCase):
	def test_a_share_link_previews_the_story_and_leads_to_it(self) -> None:
		response = api.share(vin=VIN)
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.mimetype, "text/html")
		page = response.get_data(as_text=True)
		self.assertIn(f"/storyteller?vin={VIN}", page)
		self.assertIn(f"/api/method/vin_storyteller.api.share_image?vin={VIN}", page)

	def test_a_share_card_is_a_png_rendered_once_per_key(self) -> None:
		response = api.share_image(vin=VIN.lower())
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.mimetype, "image/png")
		self.assertEqual(response.headers["Cache-Control"], f"public, max-age={api.SHARE_CACHE_S}")
		png = response.get_data()
		self.assertTrue(png.startswith(b"\x89PNG"))
		with patch.dict(frappe.conf, record_config(closed_port())):
			self.assertEqual(api.share_image(vin=VIN).get_data(), png)  # from the cache

	def test_a_key_not_on_record_is_not_found(self) -> None:
		for endpoint in (api.share, api.share_image):
			self.assertEqual(endpoint(vin="JA3AM84J3NY999999").status_code, 404)
			self.assertEqual(endpoint(vin="not a vin").status_code, 404)
		page = api.share(vin="JA3AM84J3NY999999")  # opened by a person, so it leads on
		self.assertEqual(page.mimetype, "text/html")
		self.assertIn('/storyteller">', page.get_data(as_text=True))

	def test_an_unreadable_record_answers_503(self) -> None:
		with (
			patch.dict(frappe.conf, record_config(closed_port())),
			patch.object(frappe, "log_error") as log_error,
		):
			for endpoint in (api.share, api.share_image):
				response = endpoint(vin=VIN)
				self.assertEqual((response.status_code, response.get_data(as_text=True)), (503, UNAVAILABLE))
		self.assertEqual(log_error.call_count, 2)


class Site:
	route_prefix: str = "3shub-ca"


class TestSitemap(ProductionRecordTestCase):
	SITE = Site()

	def publish_code_pages(self) -> None:
		page = frappe.get_doc(
			{
				"doctype": "Web Page",
				"title": "Paint code",
				"route": "3shub-ca/storyteller/paint/<code>",
				"published": 1,
				"dynamic_route": 1,
			}
		).insert(ignore_permissions=True)
		self.addCleanup(page.delete, ignore_permissions=True)

	def test_no_code_pages_without_the_published_dynamic_page(self) -> None:
		self.assertEqual(api.sitemap_routes(self.SITE), [])

	def test_every_code_page_is_listed(self) -> None:
		self.publish_code_pages()
		routes = [route for route, _ in api.sitemap_routes(self.SITE)]
		self.assertIn("3shub-ca/storyteller/paint/T87", routes)
		self.assertIn("3shub-ca/storyteller/interior/12A", routes)
		self.assertIn("3shub-ca/storyteller/option/Z16A/XA1", routes)

	def test_an_unreadable_record_leaves_the_code_pages_out(self) -> None:
		self.publish_code_pages()
		with (
			patch.dict(frappe.conf, record_config(closed_port())),
			patch.object(frappe, "log_error") as log_error,
		):
			self.assertEqual(api.sitemap_routes(self.SITE), [])
		log_error.assert_called_once_with(title="VIN Storyteller: code pages left out of the sitemap")


class TestTwoPlatforms(ProductionRecordTestCase):
	def setUp(self) -> None:
		super().setUp()
		self.two_platforms()

	def test_every_page_says_which_cars_it_is_for(self) -> None:
		asked = {"kind": "paint", "platform": "other"}
		self.assertEqual(api.tell(vin=VIN, name="Test", platform="3s")["status"], "found")
		self.assertEqual(api.codes(**asked)["status"], "found")
		self.assertEqual(api.code(code="T87", **asked)["status"], "found")
		self.assertEqual(api.stats(platform="3s")["status"], "found")
		self.assertEqual(api.search(q="JA3AM84J3NY", platform="3s")["status"], "found")
		self.assertIsNone(api.search_export(q="JA3AM84J3NY", platform="3s"))
		for ask in (
			lambda: api.tell(vin=VIN),
			lambda: api.codes(kind="paint"),
			lambda: api.code(kind="paint", code="T87"),
			lambda: api.stats(),
			lambda: api.search(q=VIN),
			lambda: api.search_export(q=VIN),
			lambda: api.share(vin=VIN),
			lambda: api.share_image(vin=VIN),
			lambda: api.report_lost_vin(vin=VIN),
		):
			with self.assertRaises(frappe.DoesNotExistError):
				ask()

	def test_no_platform_answers_with_anothers_kept_answer(self) -> None:
		self.assertEqual(api.codes(kind="paint", platform="3s")["status"], "found")
		with (
			patch.dict(frappe.conf, {"vin_storyteller_platforms": {}, **record_config(closed_port())}),
			patch.object(frappe, "log_error"),
		):
			self.assertEqual(api.codes(kind="paint", platform="3s")["status"], "found")
			self.assertEqual(api.codes(kind="paint", platform="other")["status"], "error")

	def test_a_shared_story_leads_to_its_own_pages(self) -> None:
		page = api.share(vin=VIN, platform="other").get_data(as_text=True)
		self.assertIn(f"/history?vin={VIN}", page)
		self.assertIn(f"share_image?vin={VIN}&amp;platform=other", page)
		refused = api.search_export(platform="other")
		assert refused is not None
		self.assertIn("/history/stats#find", refused.get_data(as_text=True))

	def test_a_link_made_on_a_platforms_website_stays_there(self) -> None:
		here = "https://www.other-cars.example.com"
		with patch.dict(frappe.conf, {"host_name": "https://3shub.ca"}):
			for host, base in (("other-cars.example.com", here), ("localhost", frappe.utils.get_url())):
				with self.subTest(host=host):
					self.bind_request(host)
					page = api.share(vin=VIN, platform="other").get_data(as_text=True)
					self.assertIn(f"{base}/history?vin={VIN}", page)
					self.assertIn(f"{base}/api/method/vin_storyteller.api.share_image?vin={VIN}", page)
					refused = api.search_export(platform="other")
					assert refused is not None
					self.assertIn(f"{base}/history/stats#find", refused.get_data(as_text=True))

	def test_a_websites_sitemap_has_its_own_code_pages(self) -> None:
		page = frappe.get_doc(
			{
				"doctype": "Web Page",
				"title": "Paint code",
				"route": "3shub-ca/history/paint/<code>",
				"published": 1,
				"dynamic_route": 1,
			}
		).insert(ignore_permissions=True)
		self.addCleanup(page.delete, ignore_permissions=True)
		for host, listed in (("3shub.ca", False), ("other-cars.example.com", True)):
			with self.subTest(host=host):
				self.bind_request(host)
				routes = [route for route, _ in api.sitemap_routes(Site())]
				self.assertEqual("3shub-ca/history/paint/T87" in routes, listed)
				self.assertEqual(bool(routes), listed)
