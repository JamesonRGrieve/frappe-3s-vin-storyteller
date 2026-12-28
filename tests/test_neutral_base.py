# SPDX-License-Identifier: AGPL-3.0-or-later
"""The base app tells any maker's cars: what is known of one car family belongs in that platform's own app."""

import re

from vin_storyteller.assets import APP_ROOT

APP = APP_ROOT / "vin_storyteller"
KINDS = {".py", ".js", ".css", ".html", ".json", ".txt", ".sql"}
# The first platform's makers, models, chassis codes, VIN prefixes, factory data sources and address.
FIRST_PLATFORM = re.compile(
	r"3000GT|stealth\b|\bGTOs?\b|mitsubishi|dodge|\b3S(?:H|hub)?\b|3s-|\bCAPS\b|\bASA\b|partssouq|\bZ1[156]A|HLP_RUI"
	r"|\bJA3|VR-4",
	re.IGNORECASE,
)
REPOSITORY = "github.com/JamesonRGrieve/frappe-3s-vin-storyteller"  # where the source is, whatever its name says


def test_the_base_names_nothing_of_the_first_platform() -> None:
	found = [
		f"{path.relative_to(APP)}:{number}: {line.strip()[:120]}"
		for path in sorted(APP.rglob("*"))
		if path.suffix in KINDS and not {"tests", "vendor", "node_modules"} & set(path.relative_to(APP).parts)
		for number, line in enumerate(path.read_text().splitlines(), 1)
		if FIRST_PLATFORM.search(line.replace(REPOSITORY, ""))
	]
	assert found == []
