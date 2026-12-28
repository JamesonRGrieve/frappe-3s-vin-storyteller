# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which platform this site tells the stories of. A platform's app names its profile in its hooks:

    vin_storyteller_platforms = ["vin_storyteller_3s.platform.THREE_S"]

The storyteller has none of its own, so a site needs exactly one such app."""

from typing import cast

import frappe
from vin_storyteller.messages import _
from vin_storyteller.platform import Platform

HOOK = "vin_storyteller_platforms"


def named() -> list[str]:
	return cast("list[str]", frappe.get_hooks(HOOK))


def current() -> Platform:
	profiles = named()
	if len(profiles) != 1:
		message = _("VIN Storyteller needs one app that describes the cars; this site has {0}.")
		frappe.throw(message.format(len(profiles)))
	return cast("Platform", frappe.get_attr(profiles[0]))
