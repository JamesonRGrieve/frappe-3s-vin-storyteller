# SPDX-License-Identifier: AGPL-3.0-or-later
# Partial stub of erpnext/maintenance/doctype/maintenance_visit_purpose/maintenance_visit_purpose.py (erpnext v16.64.0, GPL-3.0): the fields, with the source's own annotations.
from frappe.model.document import Document
from frappe.types import DF

class MaintenanceVisitPurpose(Document):
	description: DF.TextEditor | None
	item_code: DF.Link | None
	item_name: DF.Data | None
	maintenance_schedule_detail: DF.Data | None
	parent: DF.Data
	parentfield: DF.Data
	parenttype: DF.Data
	prevdoc_docname: DF.DynamicLink | None
	prevdoc_doctype: DF.Link | None
	serial_no: DF.Link | None
	service_person: DF.Link
	work_done: DF.SmallText
