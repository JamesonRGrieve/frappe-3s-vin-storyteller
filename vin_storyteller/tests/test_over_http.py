# SPDX-License-Identifier: AGPL-3.0-or-later
"""The public pages' web functions as a visitor's browser calls them. Nothing here reaches the production record: a VIN
that isn't one and a filled honeypot are answered before it is opened."""

import json
from concurrent.futures import ThreadPoolExecutor
from typing import cast
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import get_test_client
from vin_storyteller import platforms
from vin_storyteller.tests.base import TEST_CARS

type Answer = dict[str, object]

FORM, JSON = "application/x-www-form-urlencoded", "application/json"


class TestOverHttp(IntegrationTestCase):
	def setUp(self) -> None:
		super().setUp()
		# No app of a platform is installed here.
		cars = patch.object(platforms, "named", return_value=[TEST_CARS])
		cars.start()
		self.addCleanup(cars.stop)

	def answer(self, address: str, body: dict[str, str] | str | None = None, kind: str = FORM) -> Answer:
		"""A visitor's GET, or POST when there is a body. In a thread, because answering a request replaces everything
		Frappe keeps for this one."""
		client = get_test_client()
		headers = {"X-Frappe-Site-Name": str(frappe.local.site), "Accept": "application/json"}
		path = f"/api/method/vin_storyteller.api.{address}"
		with ThreadPoolExecutor(1) as other:
			if body is None:
				sent = other.submit(client.get, path, headers=headers).result()
			else:
				sent = other.submit(client.post, path, data=body, content_type=kind, headers=headers).result()
			return cast("Answer", json.loads(sent.get_data(as_text=True)))

	def test_what_the_pages_send_is_taken(self) -> None:
		told = cast("Answer", self.answer("tell?vin=NOTAVIN&name=Visitor")["message"])
		self.assertEqual(told["status"], "invalid")
		report = {"vin": "", "email": "", "name": "", "details": "", "website": "https://example.com"}
		sent = self.answer("report_lost_vin", report)["message"]
		self.assertEqual(sent, {"status": "sent", "reference": ""})

	def test_a_list_where_text_is_wanted_is_refused(self) -> None:
		body = json.dumps({"vin": ["none"], "website": "https://example.com"})
		self.assertEqual(self.answer("report_lost_vin", body, JSON)["exc_type"], "FrappeTypeError")
