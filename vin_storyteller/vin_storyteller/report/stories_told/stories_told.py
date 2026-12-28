# SPDX-License-Identifier: AGPL-3.0-or-later
"""The log of stories told, searched by a whole VIN or part of a name, for answering a privacy request. It names visitors,
so it is for a System Manager and, where Privacy Compliance is installed, a Privacy Officer; and it shows nothing without
something to search for. Nothing here changes the log."""

from collections.abc import Mapping

import frappe
from vin_storyteller import api
from vin_storyteller.messages import _
from vin_storyteller.platforms import installed
from vin_storyteller.repository import TOLD_MAX
from vin_storyteller.story import TOLD_MIN_LETTERS, told_search

type Rows = list[dict[str, object]]

KEEPER, OFFICER = "System Manager", "Privacy Officer"
PRIVACY_APP = "privacy_compliance"


def may_read() -> bool:
	"""Asked here as well as in the report's own roles, which somebody can change on a site."""
	mine = frappe.get_roles()
	return KEEPER in mine or (OFFICER in mine and PRIVACY_APP in frappe.get_installed_apps())


def execute(filters: Mapping[str, object] | None = None) -> tuple[Rows, Rows, str | None]:
	if not may_read():
		frappe.throw(_("Only a System Manager or Privacy Officer can open this."), frappe.PermissionError)
	search = str((filters or {}).get("search") or "")
	platforms = [platform for platform in installed() if told_search(search, platform)]
	if not platforms:
		ask = _("Enter a whole VIN or chassis number, or {0} letters of a name.").format(TOLD_MIN_LETTERS)
		return columns(), [], ask
	rows: Rows = []
	more = None
	for platform in platforms:
		told = api.stories_told(platform, search)
		if told is None:
			# Half an answer would look like a whole one.
			return columns(), [], _("The production record can't be read right now. Please try again later.")
		for at, vin, name in told:
			rows.append({"time": at, "vin": vin, "visitor": name, "of": platform.site_name})
		if len(told) == TOLD_MAX:
			more = _("Only the newest {0} are shown. Enter more of the name.").format(TOLD_MAX)
	return columns(), sorted(rows, key=lambda row: str(row["time"]), reverse=True), more


def columns() -> Rows:
	of: Rows = [{"fieldname": "of", "label": _("Website"), "fieldtype": "Data", "width": 160}]
	shown: Rows = [
		{"fieldname": "time", "label": _("Looked Up"), "fieldtype": "Datetime", "width": 180},
		{"fieldname": "vin", "label": _("VIN or Chassis Number"), "fieldtype": "Data", "width": 220},
		{"fieldname": "visitor", "label": _("Name the Visitor Typed"), "fieldtype": "Data", "width": 320},
	]
	return [*shown, *of] if len(installed()) > 1 else shown
