# SPDX-License-Identifier: AGPL-3.0-or-later
"""Two platforms of one site: the test cars under a key, and others that are the same cars on another website."""

from dataclasses import replace

from vin_storyteller.tests.cars_3s.platform import THREE_S

KEYED = replace(THREE_S, key="3s")
OTHER = replace(
	THREE_S,
	key="other",
	site_name="Other Cars",
	site_address="www.other-cars.example.com/history",
	database="other_production",
	pages="/history",
)
