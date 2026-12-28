# SPDX-License-Identifier: AGPL-3.0-or-later
# Partial stub of frappe/share.py (frappe v16.68.0, MIT): only the names the in-house apps use.
from collections.abc import Mapping

from frappe.model.document import Document

# L.60, untyped there: the DocShare. None as user is the session user; read is always set.
def add_docshare(
	doctype: str,
	name: str | int,
	user: str | None = ...,
	read: int = ...,
	write: int = ...,
	submit: int = ...,
	share: int = ...,
	everyone: int = ...,
	flags: Mapping[str, object] | None = ...,
	notify: int = ...,
	**kwargs: object,
) -> Document: ...
# L.22, without a return type there: add_docshare for a caller in the browser, who has to be allowed to see the user.
def add(
	doctype: str,
	name: str | int,
	user: str | None = ...,
	read: str | bool | int = ...,
	write: str | bool | int = ...,
	submit: str | bool | int = ...,
	share: str | bool | int = ...,
	everyone: str | bool | int = ...,
	notify: str | bool | int = ...,
	**kwargs: object,
) -> Document: ...
# L.104 and L.217, untyped there.
def remove(doctype: str, name: str, user: str, flags: dict[str, object] | None = ...) -> None: ...
def get_shared_doctypes(user: str | None = ...) -> list[str]: ...
