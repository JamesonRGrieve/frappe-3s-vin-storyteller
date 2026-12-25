# SPDX-License-Identifier: AGPL-3.0-or-later
"""Who is asking: the client address the lookup limit is counted against. No Frappe import.

Frappe's own `request_ip` is the nearest address in X-Forwarded-For that isn't a proxy on this host or a private
network. The web server in front of Frappe takes the visitor from Cloudflare's header, only when the request came
from the site's own edge, and hands Frappe that one address, so `request_ip` is the visitor. A header the visitor
sends is never read here: anyone could write one.
"""

from __future__ import annotations

import ipaddress

UNKNOWN = "unknown"


def client_address(request_ip: str | None) -> str:
	"""The address to count a lookup against: Frappe's request IP, canonical, or UNKNOWN."""
	try:
		return str(ipaddress.ip_address((request_ip or "").strip()))
	except ValueError:
		return UNKNOWN
