# SPDX-License-Identifier: AGPL-3.0-or-later
# Partial stub of frappe/client.py (frappe v16.62.2, MIT): only the names the in-house apps use, with the source's own annotations where it has them.
from collections.abc import Mapping, Sequence
from typing import Literal, overload

from frappe.types import _dict
def get(doctype: str, name: str | int | None = ..., filters: str | list[object] | Mapping[str, object] | None = ..., parent: str | None = ...) -> _dict[str, object]: ...
# client.py:279 (v16.68): a saved document as the caller may read it.
def save(doc: str | Mapping[str, object]) -> _dict[str, object]: ...
# client.py:469 (v16.68), without a return type there: empty where the record is missing or left out by the filters.
def validate_link_and_fetch(
	doctype: str,
	docname: str | int,
	fields_to_fetch: list[str] | str | None = ...,
	query: str | None = ...,
	filters: Mapping[str, object] | Sequence[object] | str | None = ...,
	**search_args: object,
) -> dict[str, object]: ...
# client.py:217 and :254 (v16.68), without a return type there: the saved record as the caller may read it.
def set_value(doctype: str, name: str | int, fieldname: str | Mapping[str, object], value: object = ...) -> _dict[str, object]: ...
def insert(doc: str | Mapping[str, object] | None = ...) -> _dict[str, object]: ...
# client.py:79 (v16.68). It answers from the request's own form_dict and overwrites doctype and filters there.
def get_count(
	doctype: str,
	filters: str | Sequence[object] | Mapping[str, object] | None = ...,
	debug: int | bool = ...,
	cache: int | bool = ...,
) -> int | None: ...
# client.py:27 (v16.68). Dicts, or tuples where as_dict is off.
@overload
def get_list(
	doctype: str,
	fields: str | Sequence[str | Mapping[str, object]] | None = ...,
	filters: str | Sequence[object] | Mapping[str, object] | None = ...,
	group_by: str | list[str] | None = ...,
	order_by: str | list[str] | None = ...,
	limit_start: int | str | None = ...,
	limit_page_length: int | str = ...,
	parent: str | None = ...,
	debug: bool | int = ...,
	as_dict: Literal[True] = ...,
	or_filters: str | Sequence[object] | Mapping[str, object] | None = ...,
	expand: str | list[str] | None = ...,
) -> list[_dict[str, object]]: ...
@overload
def get_list(
	doctype: str,
	fields: str | Sequence[str | Mapping[str, object]] | None = ...,
	filters: str | Sequence[object] | Mapping[str, object] | None = ...,
	group_by: str | list[str] | None = ...,
	order_by: str | list[str] | None = ...,
	limit_start: int | str | None = ...,
	limit_page_length: int | str = ...,
	parent: str | None = ...,
	debug: bool | int = ...,
	*,
	as_dict: Literal[False],
	or_filters: str | Sequence[object] | Mapping[str, object] | None = ...,
	expand: str | list[str] | None = ...,
) -> list[tuple[object, ...]]: ...
# client.py:118 (v16.68), without a return type there. {} where nothing is found; one field's bare value where as_dict is off.
@overload
def get_value(
	doctype: str,
	fieldname: str | list[str] | Mapping[str, object],
	filters: str | Sequence[object] | Mapping[str, object] | None = ...,
	as_dict: Literal[True] = ...,
	debug: int | bool = ...,
	parent: str | None = ...,
) -> dict[str, object]: ...
@overload
def get_value(
	doctype: str,
	fieldname: str | list[str] | Mapping[str, object],
	filters: str | Sequence[object] | Mapping[str, object] | None = ...,
	*,
	as_dict: Literal[False],
	debug: int | bool = ...,
	parent: str | None = ...,
) -> object: ...
