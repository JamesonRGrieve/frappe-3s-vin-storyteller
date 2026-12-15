# SPDX-License-Identifier: AGPL-3.0-or-later
from datetime import datetime

from frappe.model.document import Document
from frappe.utils.data import now_datetime
from vin_storyteller.lost_reports import closed_on


class LostVINReport(Document):
	"""A VIN tag a visitor sent from the lost-VIN page (reports.save_report). Closing it (Added or Rejected) stamps
	Closed On, from which the daily job (reports.clear_old_emails) counts before clearing the email address."""

	def validate(self) -> None:
		# A datetime from the database, or the 'YYYY-MM-DD HH:MM:SS[.ffffff]' text a form sends.
		current = self.get("closed_on")
		if isinstance(current, str) and current:
			stamped = datetime.fromisoformat(current)
		else:
			stamped = current if isinstance(current, datetime) else None
		self.set("closed_on", closed_on(str(self.get("status") or ""), stamped, now_datetime()))
