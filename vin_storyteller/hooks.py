# SPDX-License-Identifier: AGPL-3.0-or-later
from . import __version__ as _version

app_name = "vin_storyteller"
app_title = "VIN Storyteller"
app_publisher = "Zephyrex Technologies Limited"
app_description = (
	"The story of a Mitsubishi 3000GT or Dodge Stealth, told from its VIN and the factory production record"
)
app_email = "info@zephyrex.ca"
app_license = "AGPL-3.0-or-later"
app_version: str = _version

# The type is declared apart from the list: bench reads the list as text and can't past an annotation.
required_apps: list[str]
required_apps = ["frappe"]

add_to_apps_screen: list[dict[str, str]] = [
	{
		"name": "vin_storyteller",
		"logo": "/assets/vin_storyteller/images/vin_storyteller.svg",
		"title": "VIN Tags",
		"route": "/desk/vin-tags-sent-in",
		"has_permission": "vin_storyteller.home.may_open_app",
	}
]

# The cars this site tells the stories of (platforms.py).
vin_storyteller_platforms: list[str] = ["vin_storyteller.platform_3s.THREE_S"]

# frappe-public-site-router: list every code page (behind the dynamic code-page Web Pages) in the site's sitemap.
public_site_sitemap_routes: list[str] = ["vin_storyteller.api.sitemap_routes"]

# Templates stamp the app's commit on its asset URLs (?v=), so a CDN never serves stale code after a deploy.
jinja: dict[str, list[str]] = {"methods": ["vin_storyteller.assets.vin_storyteller_asset_version"]}

# A reporter's email stays out of the history everybody with the report can read.
doc_events: dict[str, dict[str, str]] = {
	"Version": {"before_insert": "vin_storyteller.private_history.leave_out_of_history"}
}

# Whose each record is on a site with several companies.
zc_company_verdicts: dict[str, str] = {
	"Lost VIN Report": "site: a visitor sends in the VIN tag of a car; it concerns no company",
}

# What Privacy Compliance, where it is installed, finds here about a person: whoever sent in a VIN tag. The VIN is the
# car's and stays.
pvc_personal_data: list[dict[str, object]] = [
	{
		"doctype": "Lost VIN Report",
		"person": ["email"],
		"fields": ["reporter_name", "email", "details", "photo"],
	},
	# The log of stories told knows a visitor only by the name they typed, so a person decides whose a lookup is.
	{
		"look_through": "Open the report Stories Told and search for the person's name. It lists the cars looked up in the"
		" VIN Storyteller, each with the name the visitor typed, so decide whether it is the same person. For a copy,"
		" give them what is theirs. For an erasure, choose Kept: the site's owner ordered that this log is kept."
	},
]
