# SPDX-License-Identifier: AGPL-3.0-or-later
"""Asset cache-busting: the app checkout's commit, read from .git without running git."""

import subprocess
from pathlib import Path
from types import FunctionType

from vin_storyteller import __version__
from vin_storyteller.assets import APP_ROOT, git_commit, vin_storyteller_asset_version


def init(path: Path) -> str:
	subprocess.run(["git", "init", "-q", str(path)], check=True)
	(path / "f").write_text("x")
	subprocess.run(["git", "-C", str(path), "add", "f"], check=True)
	subprocess.run(
		["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "m"],
		check=True,
	)
	return subprocess.run(
		["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True, text=True
	).stdout.strip()


def test_reads_the_branch_commit(tmp_path: Path) -> None:
	assert git_commit(tmp_path) is None
	head = init(tmp_path)
	assert git_commit(tmp_path) == head


def test_reads_a_packed_ref(tmp_path: Path) -> None:
	head = init(tmp_path)
	subprocess.run(["git", "-C", str(tmp_path), "pack-refs", "--all", "--prune"], check=True)
	assert git_commit(tmp_path) == head


def test_reads_a_detached_head(tmp_path: Path) -> None:
	head = init(tmp_path)
	subprocess.run(["git", "-C", str(tmp_path), "checkout", "-q", "--detach"], check=True)
	assert git_commit(tmp_path) == head


def test_the_jinja_method_is_a_plain_function_named_for_the_template() -> None:
	"""Frappe's jinja hook registers only plain functions, under their own name."""
	assert isinstance(vin_storyteller_asset_version, FunctionType)
	version = vin_storyteller_asset_version()
	assert version == (git_commit(APP_ROOT) or __version__)[:7] or version == __version__


def test_every_template_asset_carries_the_version() -> None:
	import re

	for name in ("codes.html", "storyteller.html", "stats.html", "lostvins.html"):
		text = (APP_ROOT / "vin_storyteller" / "templates" / "includes" / name).read_text()
		urls = re.findall(r'"(/assets/vin_storyteller/[^"]+)"', text)
		assert urls and all(u.endswith("?v={{ vin_storyteller_asset_version() | e }}") for u in urls), name


def test_every_page_links_every_page_and_marks_its_own() -> None:
	import re

	pages = {
		"storyteller.html": "/storyteller",
		"stats.html": "/storyteller/stats",
		"lostvins.html": "/storyteller/lost",
	}
	for name, own in pages.items():
		text = (APP_ROOT / "vin_storyteller" / "templates" / "includes" / name).read_text()
		nav = re.search(r'<nav class="vst-code-nav".*?</nav>', text, re.S)
		assert nav, name
		links = re.findall(r'<a href="([^"]+)"', nav.group(0))
		assert links == [
			"/storyteller",
			"/storyteller/stats",
			"/storyteller/lost",
			"/storyteller/paint",
			"/storyteller/interior",
			"/storyteller/option",
		], name
		assert re.findall(r'<a href="([^"]+)" aria-current="page"', nav.group(0)) == [own], name
	codes = (APP_ROOT / "vin_storyteller" / "templates" / "includes" / "codes.html").read_text()
	assert '<a href="/storyteller/lost">{{ _("Lost VINs") }}</a>' in codes
