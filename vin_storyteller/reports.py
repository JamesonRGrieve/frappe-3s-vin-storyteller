# SPDX-License-Identifier: AGPL-3.0-or-later
"""The lost-VIN report form's Frappe side: the human check, saving a report with its photo, the editors' to-dos, and
the daily job that clears an old report's email address. The checks themselves are in lost_reports (Frappe-free).

The human check is Cloudflare Turnstile through frappe-public-site-router, a soft dependency: its Public Site holds
the site and secret keys and its site_forms.check_submission verifies the token. Without that app, a site, the
site's key or a token, a report is refused (403), as the router refuses a Web Form."""

import importlib
from collections.abc import Mapping
from typing import Protocol, cast

import frappe
from frappe.model.document import Document
from frappe.utils.data import now_datetime
from vin_storyteller.lost_reports import CLOSED, ReportFields, email_cutoff

DOCTYPE = "Lost VIN Report"
EDITOR_ROLE = "VIN Storyteller Editor"
ROUTER_APP = "public_site_router"
TOKEN_FIELD = "cf-turnstile-response"
HUMAN_CHECK = "Please complete the human check and send the form again."
FALLBACK_ASSIGNEE = "Administrator"  # when no enabled user has the editor role, so no report goes unseen


class _Router(Protocol):
	def get_request_site(self) -> Document | None: ...


class _SiteForms(Protocol):
	def check_submission(self, site: Document, form_dict: Mapping[str, str]) -> None: ...


def require_human(form: Mapping[str, str]) -> None:
	"""Raise frappe.PermissionError (403) unless the request carries a Turnstile token its Public Site verifies."""
	if ROUTER_APP not in frappe.get_installed_apps():
		frappe.throw(HUMAN_CHECK, frappe.PermissionError)
	router = cast(_Router, importlib.import_module(f"{ROUTER_APP}.router"))
	site = router.get_request_site()
	if site is None or not site.get("turnstile_site_key") or not form.get(TOKEN_FIELD):
		frappe.throw(HUMAN_CHECK, frappe.PermissionError)
	site_forms = cast(_SiteForms, importlib.import_module(f"{ROUTER_APP}.site_forms"))
	site_forms.check_submission(site, form)


def editors() -> list[str]:
	"""The enabled users with the editor role, or the fallback assignee when there are none."""
	held = {"role": EDITOR_ROLE, "parenttype": "User"}
	names = sorted({str(user) for user in frappe.get_all("Has Role", filters=held, pluck="parent")})
	enabled = [user for user in names if frappe.db.get_value("User", user, "enabled")]
	return enabled or [FALLBACK_ASSIGNEE]


def save_report(fields: ReportFields, photo: bytes, extension: str, missing_range: str) -> str:
	"""Save the report, attach its photo as a private file and give each editor a to-do; the report's name."""
	report = frappe.get_doc(
		{
			"doctype": DOCTYPE,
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
				"description": f"Read the VIN tag sent for {fields.vin} and add the car.",
			}
		).insert(ignore_permissions=True)
	return name


def clear_old_emails() -> None:
	"""Daily (hooks.scheduler_events): clear the email address of every report closed EMAIL_KEPT_DAYS ago or more."""
	cutoff = email_cutoff(now_datetime())
	due = {"status": ["in", list(CLOSED)], "closed_on": ["<=", cutoff], "email": ["!=", ""]}
	for name in frappe.get_all(DOCTYPE, filters=due, pluck="name"):
		frappe.db.set_value(DOCTYPE, name, "email", "", update_modified=False)
