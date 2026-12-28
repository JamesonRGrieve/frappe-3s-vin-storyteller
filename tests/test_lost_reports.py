# SPDX-License-Identifier: AGPL-3.0-or-later
"""Lost VIN reports' checks (lost_reports): the text fields, the photo's type, size and clean-up, and when a report
closes."""

import io
from datetime import datetime, timedelta

import pytest
from PIL import Image

from vin_storyteller import lost_reports
from vin_storyteller.lost_reports import (
	CLOSED,
	DETAILS_MAX,
	InvalidReport,
	ReportFields,
	as_words,
	clean_photo,
	closed_on,
	photo_kind,
	report_fields,
)

ORIENTATION = 0x0112
MAKE = 0x010F
NOW = datetime(2026, 12, 15, 12, 0)


def photo(kind: str, size: tuple[int, int] = (40, 20), mode: str = "RGB", rotated: bool = True) -> bytes:
	"""A small image as a phone saves it: an EXIF camera make and, when `rotated`, the orientation 'turn 90°'."""
	image = Image.new(mode, size)
	exif = Image.Exif()
	exif[MAKE] = "Phone"
	if rotated:
		exif[ORIENTATION] = 6
	out = io.BytesIO()
	image.save(out, kind, exif=exif)
	return out.getvalue()


def test_a_report_is_tidied_and_checked() -> None:
	fields = report_fields(
		" ja3am84j3-ny000001 ", "  owner@example.com ", "  Test   Owner ", "  Red, 5-speed "
	)
	assert fields == ReportFields("JA3AM84J3NY000001", "owner@example.com", "Test Owner", "Red, 5-speed")
	assert report_fields("z16a0011452", "a@b.ca", "", "").name == ""
	for vin, email, details in (
		("12345", "a@b.ca", ""),
		("JA3AM84J3NY0000012", "a@b.ca", ""),
		("JA3AM84J3NY00000!", "a@b.ca", ""),
		("JA3AM84J3NY000001", "not an address", ""),
		("JA3AM84J3NY000001", "<b@b.ca", ""),
		("JA3AM84J3NY000001", "a" * 250 + "@b.ca", ""),
		("JA3AM84J3NY000001", "a@b.ca", "x" * (DETAILS_MAX + 1)),
	):
		with pytest.raises(InvalidReport):
			report_fields(vin, email, "", details)


def test_a_reports_texts_are_kept_as_plain_words() -> None:
	assert as_words("5 < 7, a <3 and x<=y") == "5 < 7, a <3 and x<=y"
	assert as_words("<b red </i <!-- <?x") == "< b red < /i < !-- < ?x"
	fields = report_fields("JA3AM84J3NY000001", "a@b.ca", "Test <b Owner", "Red <b 5-speed")
	assert (fields.name, fields.details) == ("Test < b Owner", "Red < b 5-speed")


def test_a_photo_is_known_by_its_first_bytes_not_its_name() -> None:
	assert photo_kind(photo("JPEG")) == "jpeg"
	assert photo_kind(photo("PNG")) == "png"
	assert photo_kind(b"GIF89a....") == ""
	assert photo_kind(b"") == ""


def test_a_photo_is_turned_upright_and_keeps_no_metadata() -> None:
	for kind, extension in (("JPEG", "jpg"), ("PNG", "png")):
		data, ext = clean_photo(photo(kind))
		assert ext == extension
		with Image.open(io.BytesIO(data)) as image:
			assert image.size == (20, 40)  # orientation 6 applied, then dropped
			assert not image.getexif()
			assert not {"exif", "xmp", "icc_profile"} & set(image.info)


def test_a_photo_in_another_colour_mode_is_converted_for_its_format() -> None:
	data, ext = clean_photo(photo("PNG", mode="P", rotated=False))
	assert ext == "png"
	with Image.open(io.BytesIO(data)) as image:
		assert image.mode == "RGB" and image.size == (40, 20)
	data, ext = clean_photo(photo("JPEG", mode="L", rotated=False))
	with Image.open(io.BytesIO(data)) as image:
		assert ext == "jpg" and image.mode == "L"


def test_a_missing_huge_or_unreadable_photo_is_refused() -> None:
	with pytest.raises(InvalidReport, match="Attach"):
		clean_photo(b"")
	with pytest.raises(InvalidReport, match="too large"):
		clean_photo(b"\xff\xd8\xff" + b"\0" * lost_reports.PHOTO_MAX_BYTES)
	with pytest.raises(InvalidReport, match="JPEG or PNG"):
		clean_photo(b"GIF89a" + b"\0" * 32)
	with pytest.raises(InvalidReport, match="JPEG or PNG"):
		clean_photo(b"\xff\xd8\xff" + b"\0" * 32)  # a JPEG's first bytes, then nothing an image is made of


def test_a_photo_with_too_many_pixels_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
	monkeypatch.setattr(lost_reports, "PHOTO_MAX_PIXELS", 799)
	with pytest.raises(InvalidReport, match="too large"):
		clean_photo(photo("PNG", rotated=False))


def test_a_report_closes_once() -> None:
	earlier = NOW - timedelta(days=3)
	assert closed_on("New", earlier, NOW) is None
	assert closed_on("Read", None, NOW) is None
	for status in CLOSED:
		assert closed_on(status, None, NOW) == NOW
		assert closed_on(status, earlier, NOW) == earlier
