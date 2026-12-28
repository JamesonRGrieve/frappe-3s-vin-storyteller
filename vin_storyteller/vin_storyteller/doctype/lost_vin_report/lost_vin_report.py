# SPDX-License-Identifier: AGPL-3.0-or-later
from datetime import datetime

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils.data import now_datetime
from vin_storyteller.home import OPEN, next_report, next_step
from vin_storyteller.lost_reports import closed_on
from vin_storyteller.reports import close_to_dos


class LostVINReport(Document):
	"""A VIN tag a visitor sent from the lost-VIN page (reports.save_report). Closing it (Added or Rejected) stamps
	Closed On and closes the editors' to-dos for it."""

	def onload(self) -> None:
		self.set_onload("next_step", next_step(self))
		self.set_onload("next_report", next_report(self))

	def validate(self) -> None:
		# Also when somebody picks the status on the form instead of pressing the button.
		if self.get("status") == "Added" and self.has_value_changed("status") and not self.get("record"):
			frappe.throw(_("Type the VIN the car was added under."))
		# A datetime from the database, or the 'YYYY-MM-DD HH:MM:SS[.ffffff]' text a form sends.
		current = self.get("closed_on")
		if isinstance(current, str) and current:
			stamped = datetime.fromisoformat(current)
		else:
			stamped = current if isinstance(current, datetime) else None
		self.set("closed_on", closed_on(str(self.get("status") or ""), stamped, now_datetime()))

	def on_update(self) -> None:
		if self.get("status") not in OPEN:
			close_to_dos(str(self.name))

	@frappe.whitelist(methods=["POST"])
	def mark(self, status: str, record: str | None = None) -> None:
		"""The form's buttons: move the report on. Added needs the VIN the car went on the record under."""
		self.check_permission("write")
		if status not in ("Read", "Added", "Rejected"):
			frappe.throw(_("A report can be marked Read, Added or Rejected."))
		if status == "Added":
			self.set("record", (record or "").strip().upper())
		self.set("status", status)
		self.save()
