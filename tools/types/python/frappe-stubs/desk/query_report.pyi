# SPDX-License-Identifier: AGPL-3.0-or-later
# Partial stub of frappe/desk/query_report.py (frappe v16.68.0, MIT): only the names the in-house apps use, with the source's own annotations.
from collections.abc import Mapping, Sequence

# L.275. "result" holds the rows, "columns" the columns.
def run(
	report_name: str,
	filters: str | Mapping[str, object] | None = ...,
	user: str | None = ...,
	ignore_prepared_report: bool = ...,
	custom_columns: str | Sequence[object] | None = ...,
	is_tree: bool = ...,
	parent_field: str | None = ...,
	are_default_filters: bool = ...,
	js_filters: str | Sequence[object] | None = ...,
) -> dict[str, object]: ...
