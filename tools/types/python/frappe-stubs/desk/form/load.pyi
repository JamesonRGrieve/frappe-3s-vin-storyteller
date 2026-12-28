# SPDX-License-Identifier: AGPL-3.0-or-later
# Partial stub of frappe/desk/form/load.py (frappe v16.68.0, MIT): only the names the in-house apps use.
from collections.abc import Mapping

from frappe.model.document import Document

# L.25, without a return type there. It puts the document into frappe.response.docs; [] only where it is missing.
def getdoc(doctype: str, name: str | int) -> list[object] | None: ...
# L.95, without a return type there. It puts everything beside the form into frappe.response["docinfo"].
def get_docinfo(
	doc: Document | Mapping[str, object] | str | None = ...,
	doctype: str | None = ...,
	name: str | int | None = ...,
) -> None: ...
