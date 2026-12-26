# SPDX-License-Identifier: AGPL-3.0-or-later
"""Changes nothing. It used to take the reporter's email out of histories stored before the app left it out. An update
doesn't delete stored data without the site owner's yes, so those histories stay as they are; the name stays in
patches.txt for sites that have run it."""


def execute() -> None:
	return
