# SPDX-License-Identifier: AGPL-3.0-or-later
# Partial stub of frappe/desk/search.py (frappe v16.68.0, MIT): only the names the in-house apps use, with the source's own annotations.
from collections.abc import Mapping, Sequence
from typing import NotRequired, TypedDict

# L.32.
class LinkSearchResults(TypedDict):
	value: str
	description: str
	label: NotRequired[str]
	image: NotRequired[str]

# L.42.
def search_link(
	doctype: str,
	txt: str,
	query: str | None = ...,
	filters: str | Mapping[str, object] | Sequence[object] | None = ...,
	page_length: int = ...,
	searchfield: str | None = ...,
	reference_doctype: str | None = ...,
	ignore_user_permissions: bool = ...,
	*,
	link_fieldname: str | None = ...,
	start: int = ...,
	include_image: bool = ...,
	keep_order: bool = ...,
) -> list[LinkSearchResults]: ...
