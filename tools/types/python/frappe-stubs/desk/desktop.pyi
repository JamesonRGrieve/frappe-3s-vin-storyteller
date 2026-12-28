# SPDX-License-Identifier: AGPL-3.0-or-later
# Partial stub of frappe/desk/desktop.py (frappe v16.68.0, MIT): only the names the in-house apps use.

# L.372, without a return type there. page is JSON: the workspace's name, title and public. {} where it is missing;
# else charts, shortcuts, cards, onboardings, quick_lists, number_cards and custom_blocks.
def get_desktop_page(page: str) -> dict[str, object]: ...
