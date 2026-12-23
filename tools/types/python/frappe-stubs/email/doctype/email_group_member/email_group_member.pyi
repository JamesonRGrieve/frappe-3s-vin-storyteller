# SPDX-License-Identifier: AGPL-3.0-or-later
# Partial stub of frappe/email/doctype/email_group_member/email_group_member.py (frappe v16.62.2, MIT): only the names the in-house apps use, with the source's own annotations.
from frappe.model.document import Document
from frappe.types import DF
class EmailGroupMember(Document):
	email: DF.Data
	email_group: DF.Link
	unsubscribed: DF.Check
