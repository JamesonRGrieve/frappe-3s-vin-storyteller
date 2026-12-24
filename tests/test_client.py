# SPDX-License-Identifier: AGPL-3.0-or-later
import pytest

from vin_storyteller.client import UNKNOWN, client_address

CLOUDFLARE = "172.64.0.1"


class TestClientAddress:
	@pytest.mark.parametrize("server", [CLOUDFLARE, "2606:4700::1"])
	def test_takes_the_client_that_cloudflare_names(self, server: str) -> None:
		assert client_address("203.0.113.7", server) == "203.0.113.7"

	def test_strips_whitespace(self) -> None:
		assert client_address(" 203.0.113.7 ", CLOUDFLARE) == "203.0.113.7"

	def test_canonicalizes_ipv6(self) -> None:
		assert client_address("2001:DB8:0:0::1", CLOUDFLARE) == "2001:db8::1"

	@pytest.mark.parametrize("named", [None, "203.0.113.7", "203.0.113.8"])
	def test_counts_the_request_ip_when_it_is_not_cloudflares(self, named: str | None) -> None:
		assert client_address(named, "192.0.2.10") == "192.0.2.10"

	@pytest.mark.parametrize("forged", ["", "evil", "203.0.113.7, 198.51.100.2", "203.0.113.7:443", "1.2.3"])
	def test_ignores_a_header_that_is_not_exactly_one_address(self, forged: str) -> None:
		assert client_address(forged, CLOUDFLARE) == CLOUDFLARE

	def test_unknown_without_an_address(self) -> None:
		assert client_address(None, None) == UNKNOWN
