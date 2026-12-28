# SPDX-License-Identifier: AGPL-3.0-or-later
# Partial stub of frappe/handler.py (frappe v16.68.0, MIT): only the names the in-house apps use.
from collections.abc import Callable

from frappe import is_whitelisted as is_whitelisted

# L.70, untyped there: what the named function returns, with the arguments taken from frappe.form_dict.
def execute_cmd(cmd: str, from_async: bool = ...) -> object: ...
# L.104 and L.137, untyped there. upload_file gives the File, or what the request's own method returns.
def is_valid_http_method(method: Callable[..., object]) -> None: ...
def upload_file() -> object: ...
