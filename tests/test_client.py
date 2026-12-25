# SPDX-License-Identifier: AGPL-3.0-or-later
import pytest

from vin_storyteller.client import UNKNOWN, client_address


class TestClientAddress:
	def test_counts_the_request_ip(self) -> None:
		assert client_address("203.0.113.7") == "203.0.113.7"

	def test_strips_whitespace(self) -> None:
		assert client_address(" 203.0.113.7 ") == "203.0.113.7"

	def test_canonicalizes_ipv6(self) -> None:
		assert client_address("2001:DB8:0:0::1") == "2001:db8::1"

	BAD = [None, "", "evil", "203.0.113.7, 198.51.100.2", "203.0.113.7:443", "1.2.3"]

	@pytest.mark.parametrize("bad", BAD)
	def test_unknown_when_it_is_not_exactly_one_address(self, bad: str | None) -> None:
		assert client_address(bad) == UNKNOWN
