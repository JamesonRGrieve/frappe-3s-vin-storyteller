# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which platforms this site tells the stories of, and which one a request means. A platform's app names its profile in its
hooks:

    vin_storyteller_platforms = ["vin_storyteller_3s.platform.THREE_S"]

The storyteller has none of its own, so a site needs at least one such app. With several, each profile has a `key` of its
own. The website that is asked decides: a platform's `site_address` begins with its website. Where that names none, or more
than one, the page says which platform it is for (VinPlatform.key in its app's platform.js)."""

from __future__ import annotations

from typing import TypedDict, cast

import frappe
from frappe.utils import get_url
from vin_storyteller.example.platform import EXAMPLE
from vin_storyteller.messages import _, _lt
from vin_storyteller.platform import Platform

HOOK = "vin_storyteller_platforms"
CONFIG = "vin_storyteller_platforms"
EXAMPLE_CONFIG = "vin_storyteller_example"  # set on a site that shows the made-up cars (example/site.py)
DEFAULT_PORT = 3306
UNKNOWN = _lt("This website has no VIN Storyteller for these cars.")


class Database(TypedDict):
	"""Where a platform's production record is, as pymysql.connect's keywords; the login is apart."""

	host: str
	port: int
	database: str


class Login(TypedDict):
	user: str
	password: str


def named() -> list[str]:
	return cast("list[str]", frappe.get_hooks(HOOK))


def installed() -> tuple[Platform, ...]:
	"""Every platform of this site, in the order of its apps."""
	profiles = tuple(cast("Platform", frappe.get_attr(name)) for name in named())
	if not profiles and frappe.conf.get(EXAMPLE_CONFIG):
		profiles = (EXAMPLE,)
	if not profiles:
		frappe.throw(_("VIN Storyteller needs an app that describes the cars; this site has none."))
	keys = {profile.key for profile in profiles}
	if len(profiles) > 1 and (len(keys) < len(profiles) or "" in keys):
		frappe.throw(
			_(
				"Each platform of the VIN Storyteller needs a key of its own; two of this site's apps don't have one."
			)
		)
	return profiles


def current(key: str = "") -> Platform:
	"""The platform with this key, or the only one when nobody says which."""
	profiles = installed()
	if not key and len(profiles) == 1:
		return profiles[0]
	return _with_key(profiles, key)


def of_request(key: str = "") -> Platform:
	"""The platform that a web page or a link asks about; `key` is what the page says."""
	here = of_website()
	if len(here) == 1 and (not key or len(installed()) == 1):
		return here[0]
	return _with_key(here, key)


def of_website() -> tuple[Platform, ...]:
	"""The platforms of the website that is asked; all of the site's where none names that website."""
	profiles = installed()
	return tuple(profile for profile in profiles if website(profile) == _asked_website()) or profiles


def website(platform: Platform) -> str:
	return _without_www(platform.site_address.partition("/")[0])


def base_url(platform: Platform) -> str:
	"""Where a link to the platform's pages begins. A site with several may have a website for each, but Frappe knows one name
	for the whole site, so a link made on a platform's own website stays there."""
	if len(installed()) > 1 and website(platform) == _asked_website():
		return "https://" + platform.site_address.partition("/")[0]
	return get_url()


def link_key(platform: Platform) -> str:
	"""What a link opened without its page has to say, "" where the site has one platform."""
	return platform.key if len(installed()) > 1 else ""


def database(platform: Platform) -> Database:
	"""The site config's vin_storyteller_db_host, _port and _name. A site with several platforms names each one's own under
	vin_storyteller_platforms: {"<key>": {"db_name": ...}}; what isn't there is the shared one, but never the database."""
	conf = frappe.conf
	if platform.in_site_database:
		return {
			"host": str(conf.get("db_host") or "localhost"),
			"port": int(str(conf.get("db_port") or DEFAULT_PORT)),
			"database": str(conf.get("db_name")),
		}
	own = _own_config(platform)
	shared_name = conf.get("vin_storyteller_db_name") if len(installed()) == 1 else None
	return {
		"host": str(own.get("db_host") or conf.get("vin_storyteller_db_host") or "localhost"),
		"port": int(str(own.get("db_port") or conf.get("vin_storyteller_db_port") or DEFAULT_PORT)),
		"database": str(own.get("db_name") or shared_name or platform.database),
	}


def login(platform: Platform) -> Login:
	if platform.in_site_database:
		conf = frappe.conf
		return {
			"user": str(conf.get("db_user") or conf.get("db_name")),
			"password": str(conf.get("db_password")),
		}
	own = _own_config(platform)
	return {
		"user": str(own.get("db_user") or frappe.conf.get("vin_storyteller_db_user") or ""),
		"password": str(own.get("db_password") or frappe.conf.get("vin_storyteller_db_password") or ""),
	}


def _own_config(platform: Platform) -> dict[str, object]:
	every = cast("dict[str, dict[str, object]]", frappe.conf.get(CONFIG) or {})
	return every.get(platform.key) or {}


def _with_key(profiles: tuple[Platform, ...], key: str) -> Platform:
	for profile in profiles:
		if key and profile.key == key:
			return profile
	frappe.throw(_(UNKNOWN), frappe.DoesNotExistError)


def _asked_website() -> str:
	request = getattr(frappe.local, "request", None)
	return _without_www(str(request.host).partition(":")[0]) if request else ""


def _without_www(host: str) -> str:
	return host.lower().removeprefix("www.")
