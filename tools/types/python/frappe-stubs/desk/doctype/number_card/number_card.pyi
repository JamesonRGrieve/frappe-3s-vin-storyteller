# SPDX-License-Identifier: AGPL-3.0-or-later
# Partial stub of frappe/desk/doctype/number_card/number_card.py (frappe v16.68.0, MIT): only the names the in-house apps use.
from collections.abc import Mapping, Sequence
from datetime import date, datetime

from frappe.model.document import Document

# L.125, without a return type there: flt() of the count, sum or other function the card names.
def get_result(
	doc: str | Mapping[str, object] | Document,
	filters: str | Sequence[object] | Mapping[str, object],
	to_date: str | datetime | date | None = ...,
) -> float: ...
