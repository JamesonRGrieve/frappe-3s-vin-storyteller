# SPDX-License-Identifier: AGPL-3.0-or-later
"""The lost-VIN report form (api.report_lost_vin, reports): a report saved with its photo private and clean, the
editors' to-dos, the human check, the honeypot, the limit, and the email address cleared after a closed report's
90 days."""

import io
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pymysql
from PIL import Image
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

import frappe
from frappe.utils.data import now_datetime
from vin_storyteller import api, hooks, reports
from vin_storyteller.lost_reports import EMAIL_KEPT_DAYS, PHOTO_MISSING
from vin_storyteller.tests.base import CLIENT, ProductionRecordTestCase

GAP_VIN = "JB3AN74K9SY008484"  # a 1995 serial in a known missing range (migration 0011)
ON_RECORD = "JA3AM84J3NY000004"  # production_record.py's main car
EDITOR = "lvr-editor@example.com"
TOKEN = "turnstile-token"
SITE_KEY = "1x00000000000000000000AA"  # Cloudflare's always-passes test key


def tag_photo() -> bytes:
	"""A JPEG as a phone saves it, with an EXIF camera make."""
	exif = Image.Exif()
	exif[0x010F] = "Phone"
	out = io.BytesIO()
	Image.new("RGB", (40, 20)).save(out, "JPEG", exif=exif)
	return out.getvalue()


class TestReportForm(ProductionRecordTestCase):
	def setUp(self) -> None:
		super().setUp()
		human = patch.object(reports, "require_human")
		self.human: MagicMock = human.start()
		self.addCleanup(human.stop)

	def post(self, photo: bytes | None, **fields: str) -> dict[str, str]:
		"""A multipart POST from CLIENT, as the page's form sends it."""
		data: dict[str, object] = {**fields}
		if photo is not None:
			data["photo"] = (io.BytesIO(photo), "tag.jpg")
		environ = EnvironBuilder(
			path="/api/method/vin_storyteller.api.report_lost_vin",
			method="POST",
			data=data,
			headers=[("CF-Connecting-IP", CLIENT)],
		).get_environ()
		frappe.local.request = Request(environ)
		return api.report_lost_vin(**fields)

	def report(self, vin: str, **extra: str) -> dict[str, str]:
		return self.post(tag_photo(), vin=vin, email="owner@example.com", name="Test Owner", **extra)

	def test_a_report_is_saved_with_its_range_and_a_private_clean_photo(self) -> None:
		body = self.report(GAP_VIN, details="Red, 5-speed")
		self.assertEqual(body["status"], "sent")
		name = body["reference"]
		self.assertTrue(name.startswith("LVR-"))
		report = frappe.get_doc(reports.DOCTYPE, name)
		self.assertEqual(report.get("vin"), GAP_VIN)
		self.assertEqual(report.get("status"), "New")
		self.assertEqual(report.get("email"), "owner@example.com")
		self.assertEqual(report.get("details"), "Red, 5-speed")
		self.assertTrue(str(report.get("missing_range")).startswith("1995 "))
		files = frappe.get_all(
			"File", filters={"attached_to_doctype": reports.DOCTYPE, "attached_to_name": name}, pluck="name"
		)
		self.assertEqual(len(files), 1)
		stored = frappe.get_doc("File", files[0])
		self.assertTrue(stored.get("is_private"))
		file_url = str(stored.get("file_url"))
		self.assertEqual(report.get("photo"), file_url)
		self.assertTrue(file_url.startswith("/private/files/"))
		path = str(frappe.get_site_path("private", "files", file_url.rsplit("/", 1)[-1]))
		with Image.open(path) as image:
			self.assertEqual(image.format, "JPEG")
			self.assertFalse(image.getexif())
		self.human.assert_called_once()

	def test_a_car_on_record_or_an_unreadable_record_leaves_the_range_empty(self) -> None:
		body = self.report(ON_RECORD)
		self.assertEqual(frappe.db.get_value(reports.DOCTYPE, body["reference"], "missing_range"), "")
		down = pymysql.err.OperationalError(2013, "Lost connection")
		with patch.object(api.ProductionRecords, "missing_ranges", side_effect=down):
			body = self.report(GAP_VIN)
		self.assertEqual(frappe.db.get_value(reports.DOCTYPE, body["reference"], "missing_range"), "")

	def test_each_enabled_editor_gets_a_to_do_or_else_the_administrator(self) -> None:
		body = self.report(GAP_VIN)
		owners = frappe.get_all("ToDo", filters={"reference_name": body["reference"]}, pluck="allocated_to")
		self.assertEqual(owners, [reports.FALLBACK_ASSIGNEE])
		for email, enabled in ((EDITOR, 1), ("lvr-off@example.com", 0)):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": "Editor",
					"enabled": enabled,
					"send_welcome_email": 0,
					"roles": [{"role": reports.EDITOR_ROLE}],
				}
			).insert(ignore_permissions=True)
		body = self.report(GAP_VIN)
		owners = frappe.get_all("ToDo", filters={"reference_name": body["reference"]}, pluck="allocated_to")
		self.assertEqual(owners, [EDITOR])

	def test_an_invalid_report_is_answered_and_never_saved(self) -> None:
		before = frappe.db.count(reports.DOCTYPE)
		self.assertEqual(
			self.post(None, vin=GAP_VIN, email="owner@example.com"),
			{"status": "invalid", "message": PHOTO_MISSING},
		)
		self.assertEqual(self.report("bad")["status"], "invalid")
		self.assertEqual(frappe.db.count(reports.DOCTYPE), before)

	def test_the_honeypot_is_answered_as_sent_and_dropped(self) -> None:
		before = frappe.db.count(reports.DOCTYPE)
		self.assertEqual(
			self.report(GAP_VIN, website="http://spam.example"), {"status": "sent", "reference": ""}
		)
		self.assertEqual(frappe.db.count(reports.DOCTYPE), before)
		self.human.assert_not_called()

	def test_a_client_gets_its_reports_per_hour(self) -> None:
		for _ in range(api.REPORTS_PER_WINDOW):
			self.post(None, vin=GAP_VIN, email="owner@example.com")
		with self.assertRaises(frappe.RateLimitExceededError):
			self.post(None, vin=GAP_VIN, email="owner@example.com")


class TestHumanCheck(ProductionRecordTestCase):
	def check(self, apps: list[str], site: object, form: dict[str, str]) -> MagicMock:
		"""require_human with the router app's modules stood in for; the stand-in check_submission."""
		check_submission = MagicMock()
		modules = {
			"public_site_router.router": SimpleNamespace(get_request_site=lambda: site),
			"public_site_router.site_forms": SimpleNamespace(check_submission=check_submission),
		}
		with (
			patch.object(frappe, "get_installed_apps", return_value=apps),
			patch("importlib.import_module", side_effect=modules.__getitem__),
		):
			reports.require_human(form)
		return check_submission

	def test_a_token_is_verified_through_the_router(self) -> None:
		site = {"turnstile_site_key": SITE_KEY}  # a Public Site, as far as require_human reads one
		form = {reports.TOKEN_FIELD: TOKEN}
		self.check(["frappe", reports.ROUTER_APP], site, form).assert_called_once_with(site, form)

	def test_no_router_site_key_or_token_is_refused(self) -> None:
		site = {"turnstile_site_key": SITE_KEY}
		for apps, request_site, form in (
			(["frappe"], site, {reports.TOKEN_FIELD: TOKEN}),
			(["frappe", reports.ROUTER_APP], None, {reports.TOKEN_FIELD: TOKEN}),
			(["frappe", reports.ROUTER_APP], {"turnstile_site_key": ""}, {reports.TOKEN_FIELD: TOKEN}),
			(["frappe", reports.ROUTER_APP], site, {}),
		):
			with self.assertRaises(frappe.PermissionError):
				self.check(apps, request_site, form)


class TestEmailCleanUp(ProductionRecordTestCase):
	def report(self, status: str, closed_days_ago: int | None) -> str:
		doc = frappe.get_doc(
			{"doctype": reports.DOCTYPE, "vin": GAP_VIN, "status": status, "email": "owner@example.com"}
		).insert(ignore_permissions=True)
		name = str(doc.name)
		if closed_days_ago is not None:
			closed = now_datetime() - timedelta(days=closed_days_ago)
			frappe.db.set_value(reports.DOCTYPE, name, "closed_on", closed, update_modified=False)
		return name

	def test_a_report_closed_ninety_days_ago_loses_its_email_and_no_other_does(self) -> None:
		old_added = self.report("Added", EMAIL_KEPT_DAYS + 1)
		old_rejected = self.report("Rejected", EMAIL_KEPT_DAYS)
		recent = self.report("Added", EMAIL_KEPT_DAYS - 1)
		still_open = self.report("Read", None)
		reports.clear_old_emails()
		emails = {
			name: frappe.db.get_value(reports.DOCTYPE, name, "email") for name in (old_added, old_rejected)
		}
		self.assertEqual(emails, {old_added: "", old_rejected: ""})
		for name in (recent, still_open):
			self.assertEqual(frappe.db.get_value(reports.DOCTYPE, name, "email"), "owner@example.com")

	def test_the_daily_job_is_scheduled(self) -> None:
		self.assertEqual(hooks.scheduler_events, {"daily": ["vin_storyteller.reports.clear_old_emails"]})
