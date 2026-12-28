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
OPEN = ("New", "Read")
ORANGE, BLUE, GREEN, GREY = "orange", "blue", "green", "gray"


class Step(TypedDict):
	say: str
	colour: str
	# The status the main button gives the report, or "" once it is closed.
	then: Literal["", "Read", "Added"]


def may_open_app() -> bool:
	"""Whether the signed-in user gets the app's tile."""
	return bool(ROLES & set(frappe.get_roles()))


def administrators() -> str:
	"""Who to ask for a change on the server, by name when there is anyone to name. Only the desk shows this."""
	held = {"role": "System Manager", "parenttype": "User", "parent": ["!=", "Administrator"]}
	holders = frappe.get_all("Has Role", filters=held, pluck="parent")
	people = {"name": ["in", holders], "enabled": 1}
	names = frappe.get_all("User", filters=people, pluck="full_name", order_by="full_name asc")
	if not names:
		return _("your system administrator")
	return _("your system administrator ({0})").format(", ".join(str(name) for name in names))


def next_report(report: Document) -> str | None:
	"""Once this report is closed: the oldest other one still open that the signed-in user may read."""
	if report.get("status") in OPEN:
		return None
	waiting = {"status": ["in", OPEN]}
	names = frappe.get_list(report.doctype, filters=waiting, pluck="name", order_by="creation asc", limit=1)
	return str(names[0]) if names else None


def next_step(report: Document) -> Step:
	status = report.get("status")
	if status == "Added":
		say = _("Done. The car is on the record as {0}.").format(report.get("record") or report.get("vin"))
		return {"say": say, "colour": GREEN, "then": ""}
	if status == "Rejected":
		return {"say": _("Rejected. Nothing more to do."), "colour": GREY, "then": ""}
	if status == "Read":
		say = _("Ask {0} to add this car to the production record. Then mark it added.")
		return {"say": say.format(administrators()), "colour": BLUE, "then": "Added"}
	say = _("Read the codes in the photo and check the VIN. If you can't read it, email the sender.")
	return {"say": say, "colour": ORANGE, "then": "Read"}
