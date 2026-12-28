# SPDX-License-Identifier: AGPL-3.0-or-later
# Partial stub of frappe/permissions.py (frappe v16.62.2, MIT): only the names the in-house apps use, with the source's own annotations where it has them.
from frappe.types import _dict

def add_permission(doctype: str, role: str, permlevel: int = ..., ptype: str | None = ...) -> str | None: ...
def update_permission_property(doctype: str, role: str, permlevel: int, ptype: str, value: object = ..., validate: bool = ..., if_owner: int = ...) -> object: ...
def reset_perms(doctype: str) -> None: ...
# permissions.py:349 (v16.68). By allowed doctype, one row for each allowed record: doc, applicable_for, is_default and
# hide_descendants. Empty for Administrator and Guest; None is the session user.
def get_user_permissions(user: str | None) -> dict[str, list[_dict[str, str | int | None]]]: ...
# permissions.py:561 (v16.68). None is the session user.
def get_roles(user: str | None = ..., with_standard: bool = ...) -> list[str]: ...
# permissions.py:621 (v16.68), untyped there. It throws DoesNotExistError where the record is missing.
def add_user_permission(
	doctype: str,
	name: str,
	user: str,
	ignore_permissions: bool = ...,
	applicable_for: str | None = ...,
	is_default: int = ...,
	hide_descendants: int = ...,
) -> None: ...
