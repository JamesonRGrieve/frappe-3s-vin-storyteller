# SPDX-License-Identifier: AGPL-3.0-or-later
"""The hook by which a platform's app names its profile (platforms.py)."""

from unittest.mock import patch

import frappe
from vin_storyteller import platforms
from vin_storyteller.tests.base import OTHER_CARS, TEST_CARS, ProductionRecordTestCase
from vin_storyteller.tests.cars_3s.platform import THREE_S
from vin_storyteller.tests.other_cars import KEYED, OTHER


class TestPlatforms(ProductionRecordTestCase):
	def test_a_site_tells_the_stories_of_the_one_platform_it_has(self) -> None:
		self.assertIs(platforms.current(), THREE_S)
		self.assertIs(platforms.of_request("whatever a page says"), THREE_S)
		self.assertEqual(platforms.link_key(KEYED), "")
		for profiles, why in (
			([], "this site has none"),
			([TEST_CARS, OTHER_CARS], "a key of its own"),
			([OTHER_CARS, OTHER_CARS], "a key of its own"),
		):
			with (
				patch.object(platforms, "named", return_value=profiles),
				self.assertRaisesRegex(frappe.ValidationError, why),
			):
				platforms.current()

	def test_the_website_decides_and_then_the_page(self) -> None:
		self.two_platforms()
		for host, key, platform in (
			("3shub.ca", "", KEYED),
			("www.3shub.ca:8000", "3s", KEYED),
			("other-cars.example.com", "", OTHER),
			("localhost", "3s", KEYED),
			("localhost", "other", OTHER),
		):
			with self.subTest(host=host, key=key):
				self.bind_request(host)
				self.assertIs(platforms.of_request(key), platform)
		for host, key in (("3shub.ca", "other"), ("localhost", ""), ("localhost", "unknown")):
			with self.subTest(host=host, key=key):
				self.bind_request(host)
				with self.assertRaisesRegex(frappe.DoesNotExistError, "no VIN Storyteller for these cars"):
					platforms.of_request(key)
		frappe.local.request = None
		self.assertIs(platforms.of_request("other"), OTHER)
		self.assertIs(platforms.current("other"), OTHER)
		with self.assertRaises(frappe.DoesNotExistError):
			platforms.current()

	def test_each_platform_has_its_own_record(self) -> None:
		shared: dict[str, object] = {
			"vin_storyteller_db_name": "one",
			"vin_storyteller_db_host": "db",
			"vin_storyteller_db_port": None,
			"vin_storyteller_db_user": "reader",
			"vin_storyteller_db_password": "a",
		}
		with patch.dict(frappe.conf, shared):
			self.assertEqual(platforms.database(THREE_S), {"host": "db", "port": 3306, "database": "one"})
			self.two_platforms()
			own = {"other": {"db_host": "elsewhere", "db_port": 3307, "db_user": "own", "db_password": "b"}}
			with patch.dict(frappe.conf, {"vin_storyteller_platforms": own}):
				# The one shared name can't be both records, so each platform's own name stands.
				self.assertEqual(
					platforms.database(KEYED), {"host": "db", "port": 3306, "database": THREE_S.database}
				)
				self.assertEqual(
					platforms.database(OTHER),
					{"host": "elsewhere", "port": 3307, "database": "other_production"},
				)
				self.assertEqual(platforms.login(KEYED), {"user": "reader", "password": "a"})
				self.assertEqual(platforms.login(OTHER), {"user": "own", "password": "b"})

	def test_the_profiles_come_from_the_apps_hooks(self) -> None:
		self.stop_naming()
		with patch.object(frappe, "get_hooks", return_value=[TEST_CARS]) as asked:
			self.assertEqual(platforms.named(), [TEST_CARS])
		asked.assert_called_once_with("vin_storyteller_platforms")
