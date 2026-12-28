# SPDX-License-Identifier: AGPL-3.0-or-later
# Partial stub of frappe/desk/notifications.py (frappe v16.68.0, MIT): only the names the in-house apps use.

# L.243, without a return type there. "count" holds external_links_found and internal_links_found, or [] on a timeout.
def get_open_count(doctype: str, name: str | int, items: str | list[str] | None = ...) -> dict[str, object]: ...
