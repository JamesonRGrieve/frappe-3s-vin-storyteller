# SPDX-License-Identifier: AGPL-3.0-or-later
# Partial stub of frappe/email/doctype/email_queue/email_queue.py (frappe v16.62.2, MIT): only the names the in-house apps use, with the source's own annotations.
from collections.abc import Iterable
from frappe.email.doctype.email_queue_recipient.email_queue_recipient import EmailQueueRecipient
from frappe.model.document import Document
from frappe.types import DF
class EmailQueue(Document):
	add_unsubscribe_link: DF.Check
	attachments: DF.Code | None
	communication: DF.Link | None
	email_account: DF.Link | None
	email_read_tracker_url: DF.SmallText | None
	error: DF.Code | None
	expose_recipients: DF.Data | None
	message: DF.Code | None
	message_id: DF.SmallText | None
	priority: DF.Int
	raw_html: DF.Check
	recipients: DF.Table[EmailQueueRecipient]
	redact_message_after_send: DF.Check
	reference_doctype: DF.Link | None
	reference_name: DF.Data | None
	retry: DF.Int
	send_after: DF.Datetime | None
	sender: DF.Data | None
	show_as_cc: DF.SmallText | None
	status: DF.Literal['Not Sent', 'Sending', 'Sent', 'Partially Sent', 'Error']
	unsubscribe_method: DF.Data | None
	unsubscribe_params: DF.Code | None
	def set_recipients(self, recipients: Iterable[str]) -> None: ...
	def is_to_be_sent(self) -> bool: ...
	def can_send_now(self) -> bool: ...
	def send(self, *, force_send: bool = ...) -> None: ...
def send_now(name: str | int, force_send: bool = ...) -> None: ...
