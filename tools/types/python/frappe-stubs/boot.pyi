# SPDX-License-Identifier: AGPL-3.0-or-later
# Partial stub of frappe/boot.py (frappe v16.68.0, MIT): only the names the in-house apps use. Both are untyped there.
from frappe.types import _dict

# L.40.
def get_bootinfo() -> _dict[str, object]: ...
# L.673. By shell: a Sidebar's exact name, or the module's name where the sidebar was computed.
def get_module_sidebars() -> dict[str, dict[str, object]]: ...
