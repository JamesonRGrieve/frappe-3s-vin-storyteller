# SPDX-License-Identifier: AGPL-3.0-or-later
"""The hook by which a platform's app names its profile (platforms.py)."""

from unittest.mock import patch

import frappe
from vin_storyteller import platforms
from vin_storyteller.tests.base import TEST_CARS, ProductionRecordTestCase
from vin_storyteller.tests.cars_3s.platform import THREE_S


class TestPlatforms(ProductionRecordTestCase):
	def test_a_site_tells_the_stories_of_the_one_platform_it_has(self) -> None:
		self.assertIs(platforms.current(), THREE_S)
		for profiles in ([], [TEST_CARS, TEST_CARS]):
			with (
				patch.object(platforms, "named", return_value=profiles),
				self.assertRaisesRegex(frappe.ValidationError, f"this site has {len(profiles)}"),
			):
				platforms.current()

	def test_the_profiles_come_from_the_apps_hooks(self) -> None:
		self.stop_naming()
		with patch.object(frappe, "get_hooks", return_value=[TEST_CARS]) as asked:
			self.assertEqual(platforms.named(), [TEST_CARS])
		asked.assert_called_once_with("vin_storyteller_platforms")
