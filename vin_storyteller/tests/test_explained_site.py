# SPDX-License-Identifier: AGPL-3.0-or-later
"""The public endpoints for a platform whose cars nobody listed (explained_cars.py), on a real MariaDB record."""

import socket
from contextlib import closing
from unittest.mock import patch

import frappe
from vin_storyteller import api, platforms
from vin_storyteller.answer import RECORD_UNAVAILABLE
from vin_storyteller.tests.base import ProductionRecordTestCase, admin_connection, record_config
from vin_storyteller.tests.explained_cars import FILL

LOOP = "vin_storyteller.tests.explained_cars.LOOP"


class TestExplainedSite(ProductionRecordTestCase):
	@classmethod
	def setUpClass(cls) -> None:
		super().setUpClass()
		with closing(admin_connection()) as connection, connection.cursor() as cursor:
			for into, rows in FILL:
				cursor.executemany(f"INSERT INTO {into} VALUES ({', '.join(['%s'] * len(rows[0]))})", rows)
			connection.commit()

	def setUp(self) -> None:
		super().setUp()
		self.stop_naming()
		cars = patch.object(platforms, "named", return_value=[LOOP])
		cars.start()
		self.addCleanup(cars.stop)

	def test_a_number_and_a_code_are_explained(self) -> None:
		self.assertEqual(api.tell(vin="FL 1234 O", name="Owner")["status"], "explained")
		self.assertEqual(api.tell(vin="FL1234E", name="Owner")["status"], "not_a_car")
		self.assertEqual(api.meaning(vin="FL1234", field="paint", code="19")["status"], "found")
		self.assertEqual(api.meaning(vin="FL1234", field="paint", code="77")["status"], "not_found")

	def test_a_record_out_of_reach_is_said(self) -> None:
		with socket.socket() as probe:
			probe.bind(("127.0.0.1", 0))
			port = probe.getsockname()[1]
		with patch.dict(frappe.conf, record_config(port)), patch.object(frappe, "log_error") as log_error:
			self.assertEqual(
				api.meaning(vin="FL1234", field="paint", code="19"),
				{"status": "error", "message": RECORD_UNAVAILABLE},
			)
		log_error.assert_called_once_with(title="VIN Storyteller: production record unavailable")
