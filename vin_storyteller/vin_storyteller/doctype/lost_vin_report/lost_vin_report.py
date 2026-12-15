# SPDX-License-Identifier: AGPL-3.0-or-later
from datetime import datetime

from frappe.model.document import Document
from frappe.utils.data import get_datetime, now_datetime
from vin_storyteller.lost_reports import closed_on


class LostVINReport(Document):
	"""A VIN tag a visitor sent from the lost-VIN page (reports.save_report). Closing it (Added or Rejected) stamps
	Closed On, from which the daily job (reports.clear_old_emails) counts before clearing the email address."""

	def validate(self) -> None:
		current = self.get("closed_on")
		stamped = get_datetime(current) if isinstance(current, (str, datetime)) else None
		self.set("closed_on", closed_on(str(self.get("status") or ""), stamped, now_datetime()))
