# SPDX-License-Identifier: AGPL-3.0-or-later
# Partial stub of frappe/core/doctype/document_share_key/document_share_key.py (frappe v16.68.0, MIT): the fields, with the source's own annotations.
from frappe.model.document import Document
from frappe.types import DF

class DocumentShareKey(Document):
	expires_on: DF.Date | None
	key: DF.Data | None
	reference_docname: DF.DynamicLink | None
	reference_doctype: DF.Link | None
