# SPDX-License-Identifier: AGPL-3.0-or-later
"""Who gets the app's tile, and what a lost-VIN report needs next. The home page, its counts, the menu and the tile
are JSON in the module and `dock/`."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal, TypedDict

import frappe
from frappe import _
from vin_storyteller.reports import EDITOR_ROLE

if TYPE_CHECKING:
	from frappe.model.document import Document

ROLES = frozenset({EDITOR_ROLE, "System Manager"})
ORANGE, BLUE, GREEN, RED = "orange", "blue", "green", "red"


class Step(TypedDict):
	say: str
	colour: str
	# The status the main button gives the report, or "" once it is closed.
	then: Literal["", "Read", "Added"]


def may_open_app() -> bool:
	"""Whether the signed-in user gets the app's tile."""
	return bool(ROLES & set(frappe.get_roles()))


def next_step(report: Document) -> Step:
	status = report.get("status")
	if status == "Added":
		say = _("Done. The car is on the record as {0}.").format(report.get("record") or report.get("vin"))
		return {"say": say, "colour": GREEN, "then": ""}
	if status == "Rejected":
		return {"say": _("Rejected. Nothing more to do."), "colour": RED, "then": ""}
	if status == "Read":
		say = _("Ask whoever runs the server to add this car to the production record. Then mark it added.")
		return {"say": say, "colour": BLUE, "then": "Added"}
	say = _("Read the codes in the photo and check the VIN. If you can't read it, email the sender.")
	return {"say": say, "colour": ORANGE, "then": "Read"}
