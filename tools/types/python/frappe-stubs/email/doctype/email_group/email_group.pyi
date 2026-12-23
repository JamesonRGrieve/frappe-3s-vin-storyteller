# SPDX-License-Identifier: AGPL-3.0-or-later
# Partial stub of frappe/email/doctype/email_group/email_group.py (frappe v16.62.2, MIT): only the names the in-house apps use, with the source's own annotations.
from frappe.model.document import Document
from frappe.types import DF
class EmailGroup(Document):
	add_query_parameters: DF.Check
	confirmation_email_template: DF.Link | None
	title: DF.Data
	total_subscribers: DF.Int
	welcome_email_template: DF.Link | None
	welcome_url: DF.Data | None
	def update_total_subscribers(self) -> int: ...
	def get_total_subscribers(self) -> int: ...
	def get_welcome_url(self, email: str | None = ...) -> str | None: ...
def add_subscribers(name: str | int, email_list: str | list[str] | tuple[str, ...]) -> int: ...
