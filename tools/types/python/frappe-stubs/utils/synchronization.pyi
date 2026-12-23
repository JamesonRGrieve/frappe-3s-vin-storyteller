# SPDX-License-Identifier: AGPL-3.0-or-later
# Partial stub of frappe/utils/synchronization.py (frappe v16.62.2, MIT): only the names the in-house apps use, with types read from the source, which has none.
from contextlib import AbstractContextManager
# Raises frappe.utils.file_lock.LockTimeoutError when the lock isn't free within `timeout` seconds.
def filelock(lock_name: str, *, timeout: float = ..., is_global: bool = ...) -> AbstractContextManager[None]: ...
