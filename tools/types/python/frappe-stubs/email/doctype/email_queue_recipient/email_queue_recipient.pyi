# SPDX-License-Identifier: AGPL-3.0-or-later
# Partial stub of frappe/email/doctype/email_queue_recipient/email_queue_recipient.py (frappe v16.62.2, MIT): only the names the in-house apps use, with the source's own annotations.
from frappe.model.document import Document
from frappe.types import DF
class EmailQueueRecipient(Document):
	error: DF.Code | None
	parent: DF.Data
	parentfield: DF.Data
	parenttype: DF.Data
	recipient: DF.Data | None
	status: DF.Literal['', 'Not Sent', 'Sent']
	def is_mail_to_be_sent(self) -> bool: ...
	def is_mail_sent(self) -> bool: ...
