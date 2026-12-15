# SPDX-License-Identifier: AGPL-3.0-or-later
from . import __version__ as _version

app_name = "vin_storyteller"
app_title = "VIN Storyteller"
app_publisher = "Zephyrex Technologies Limited"
app_description = (
	"The story of a Mitsubishi 3000GT or Dodge Stealth, told from its VIN and the factory production record"
)
app_email = "jameson@zephyrex.ca"
app_license = "AGPL-3.0-or-later"
app_version = _version

required_apps = ["frappe"]

# frappe-public-site-router: list every code page (behind the dynamic code-page Web Pages) in the site's sitemap.
public_site_sitemap_routes = ["vin_storyteller.api.sitemap_routes"]

# Lost VIN reports: a closed report's email address is cleared 90 days on (lost_reports.EMAIL_KEPT_DAYS).
scheduler_events = {"daily": ["vin_storyteller.reports.clear_old_emails"]}

# Templates stamp the app's commit on its asset URLs (?v=), so a CDN never serves stale code after a deploy.
jinja = {"methods": ["vin_storyteller.assets.vin_storyteller_asset_version"]}
