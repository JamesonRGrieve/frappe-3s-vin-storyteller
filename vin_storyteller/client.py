# SPDX-License-Identifier: AGPL-3.0-or-later
"""Who is asking: the client address the lookup limit is counted against. No Frappe import.

Frappe's own `request_ip` is the nearest address in X-Forwarded-For that isn't a proxy on this host or a private
network. Behind Cloudflare that can be Cloudflare's own server, which many visitors share. `CF-Connecting-IP` is set
by Cloudflare itself to the address that connected to it, replacing any value the visitor sent, so it counts when the
request came from one of Cloudflare's servers, and only then.
"""

from __future__ import annotations

import ipaddress

UNKNOWN = "unknown"
# https://www.cloudflare.com/ips-v4 and https://www.cloudflare.com/ips-v6, read 2026-12-24.
CLOUDFLARE = tuple(
	ipaddress.ip_network(network)
	for network in (
		"173.245.48.0/20",
		"103.21.244.0/22",
		"103.22.200.0/22",
		"103.31.4.0/22",
		"141.101.64.0/18",
		"108.162.192.0/18",
		"190.93.240.0/20",
		"188.114.96.0/20",
		"197.234.240.0/22",
		"198.41.128.0/17",
		"162.158.0.0/15",
		"104.16.0.0/13",
		"104.24.0.0/14",
		"172.64.0.0/13",
		"131.0.72.0/22",
		"2400:cb00::/32",
		"2606:4700::/32",
		"2803:f800::/32",
		"2405:b500::/32",
		"2405:8100::/32",
		"2a06:98c0::/29",
		"2c0f:f248::/32",
	)
)


def _address(value: str | None) -> str | None:
	"""`value` as a canonical IP address, or None when it isn't exactly one address."""
	try:
		return str(ipaddress.ip_address((value or "").strip()))
	except ValueError:
		return None


def client_address(cf_connecting_ip: str | None, request_ip: str | None) -> str:
	"""The address to count a lookup against: Frappe's request IP, or when that is one of Cloudflare's servers, the
	client that Cloudflare names."""
	came_from = _address(request_ip)
	if came_from is None:
		return UNKNOWN
	server = ipaddress.ip_address(came_from)
	if any(server in network for network in CLOUDFLARE):
		return _address(cf_connecting_ip) or came_from
	return came_from
