# SPDX-License-Identifier: AGPL-3.0-or-later
"""The lost-VIN report form's Frappe side: the human check, saving a report with its photo and the editors' to-dos.
The checks themselves are in lost_reports (Frappe-free). The reporter's email address stays on the report until an
editor removes it: no retention period is set.

The human check is Cloudflare Turnstile through frappe-public-site-router, a soft dependency: its Public Site holds
the site and secret keys and its site_forms.check_submission verifies the token. Without that app, a site, the
site's key or a token, a report is refused (403), as the router refuses a Web Form."""

import importlib
from collections.abc import Callable, Mapping
from typing import Protocol, cast

import frappe
from frappe.model.document import Document
from vin_storyteller.lost_reports import ReportFields
from vin_storyteller.messages import _, _lt

DOCTYPE = "Lost VIN Report"
EDITOR_ROLE = "VIN Storyteller Editor"
ROUTER_APP = "public_site_router"
TOKEN_FIELD = "cf-turnstile-response"
HUMAN_CHECK = _lt("Please complete the human check and send the form again.")
CLOSE_ASSIGNMENTS = "frappe.desk.form.assign_to.close_all_assignments"
FALLBACK_ASSIGNEE = "Administrator"  # when no enabled user has the editor role, so no report goes unseen


class _Router(Protocol):
	def get_request_site(self) -> Document | None: ...


class _SiteForms(Protocol):
	def check_submission(self, site: Document, form_dict: Mapping[str, str]) -> None: ...


def require_human(form: Mapping[str, str]) -> None:
	"""Raise frappe.PermissionError (403) unless the request carries a Turnstile token its Public Site verifies."""
	if ROUTER_APP not in frappe.get_installed_apps():
		frappe.throw(_(HUMAN_CHECK), frappe.PermissionError)
	router = cast(_Router, importlib.import_module(f"{ROUTER_APP}.router"))
	site = router.get_request_site()
	if site is None or not site.get("turnstile_site_key") or not form.get(TOKEN_FIELD):
		frappe.throw(_(HUMAN_CHECK), frappe.PermissionError)
	site_forms = cast(_SiteForms, importlib.import_module(f"{ROUTER_APP}.site_forms"))
	site_forms.check_submission(site, form)


def editors() -> list[str]:
	"""The enabled users with the editor role, or the fallback assignee when there are none."""
	held = {"role": EDITOR_ROLE, "parenttype": "User"}
	names = sorted({str(user) for user in frappe.get_all("Has Role", filters=held, pluck="parent")})
	enabled = [user for user in names if frappe.db.get_value("User", user, "enabled")]
	return enabled or [FALLBACK_ASSIGNEE]


def close_to_dos(name: str) -> None:
	"""A finished report asks nothing of anybody any more: everybody's open to-do for it closes, whoever finished it."""
	close = cast("Callable[..., object]", frappe.get_attr(CLOSE_ASSIGNMENTS))
	close(DOCTYPE, name, ignore_permissions=True)


def save_report(
	fields: ReportFields, photo: bytes, extension: str, missing_range: str, platform: str = ""
) -> str:
	"""Save the report (with the key of its platform where the site has several), attach its photo as a private file and give each editor a to-do; the report's name."""
	report = frappe.get_doc(
		{
			"doctype": DOCTYPE,
			"platform": platform,
			"vin": fields.vin,
			"status": "New",
			"missing_range": missing_range,
			"reporter_name": fields.name,
			"email": fields.email,
			"details": fields.details,
		}
	)
	report.insert(ignore_permissions=True)
	name = str(report.name)
	attached = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{name}.{extension}",
			"attached_to_doctype": DOCTYPE,
			"attached_to_name": name,
			"attached_to_field": "photo",
			"is_private": 1,
			"content": photo,
		}
	)
	attached.insert(ignore_permissions=True)
	report.db_set("photo", str(attached.get("file_url") or ""))
	for user in editors():
		frappe.get_doc(
			{
				"doctype": "ToDo",
				"allocated_to": user,
				"reference_type": DOCTYPE,
				"reference_name": name,
				"description": _("Read the VIN tag sent for {0} and add the car.").format(fields.vin),
			}
		).insert(ignore_permissions=True)
	return name
