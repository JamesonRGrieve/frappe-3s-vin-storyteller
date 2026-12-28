# SPDX-License-Identifier: AGPL-3.0-or-later
"""Lost VIN reports, sent from the lost-VIN page's form: the checks a report must pass, its photo's clean-up and when
a report was closed. No Frappe import: the endpoint is api.report_lost_vin, the saving is in
reports, and the record is the Lost VIN Report DocType.

A photo is checked by its first bytes (JPEG or PNG, never by its name), at most PHOTO_MAX_BYTES and PHOTO_MAX_PIXELS,
and re-encoded from its pixels alone, turned upright first: no EXIF (a phone's GPS can place someone's home), XMP,
ICC or text chunk survives."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from datetime import datetime

from PIL import Image, ImageOps, UnidentifiedImageError

from vin_storyteller.messages import _, _lt

PHOTO_MAX_BYTES = 10 * 1024 * 1024
PHOTO_MAX_PIXELS = 50_000_000
JPEG_QUALITY = 90
NAME_MAX = 140
DETAILS_MAX = 2000
EMAIL_MAX = 254
STATUSES = ("New", "Read", "Added", "Rejected")
CLOSED = ("Added", "Rejected")

VIN_TEXT = re.compile(r"^[A-Z0-9]{6,17}$")
EMAIL = re.compile(r"^[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+$")
TAG_START = re.compile(r"<(?=[A-Za-z/!?])")

# Marked with _lt and translated with _ where a report is refused (messages.py).
VIN_MESSAGE = _lt("Type the VIN or chassis number: 6 to 17 letters and digits.")
EMAIL_MESSAGE = _lt("Type an email address we can reach you at.")
DETAILS_MESSAGE = _lt("Please keep what you know to {0} characters.")  # {0}: DETAILS_MAX
PHOTO_MISSING = _lt("Attach a photo of the VIN tag.")
PHOTO_TOO_BIG = _lt("That photo is too large. Please send one under 10 MB.")
PHOTO_TYPE = _lt("Send the photo as a JPEG or PNG image.")


class InvalidReport(ValueError):
	"""The report can't be accepted: the message says why, in words for the visitor."""


@dataclass(frozen=True)
class ReportFields:
	vin: str
	email: str
	name: str
	details: str


def as_words(text: str) -> str:
	"""A visitor's text as plain words, none lost: '<b' becomes '< b', and '5 < 7' stays."""
	return TAG_START.sub("< ", text)


def report_fields(vin: str, email: str, name: str, details: str) -> ReportFields:
	"""A report's text fields, checked and tidied: the VIN without spaces or hyphens, in capitals."""
	text = re.sub(r"[\s-]", "", vin or "").upper()
	if not VIN_TEXT.match(text):
		raise InvalidReport(_(VIN_MESSAGE))
	address = (email or "").strip()
	if len(address) > EMAIL_MAX or not EMAIL.match(address):
		raise InvalidReport(_(EMAIL_MESSAGE))
	about = (details or "").strip()
	if len(about) > DETAILS_MAX:
		raise InvalidReport(_(DETAILS_MESSAGE).format(DETAILS_MAX))
	called = as_words(" ".join((name or "").split()))[:NAME_MAX]
	return ReportFields(text, address, called, as_words(about))


def photo_kind(data: bytes) -> str:
	"""'jpeg' or 'png' by the file's first bytes, '' for anything else."""
	if data.startswith(b"\xff\xd8\xff"):
		return "jpeg"
	if data.startswith(b"\x89PNG\r\n\x1a\n"):
		return "png"
	return ""


def clean_photo(data: bytes) -> tuple[bytes, str]:
	"""The photo re-encoded from its pixels alone, upright, and its file extension ('jpg' or 'png')."""
	if not data:
		raise InvalidReport(_(PHOTO_MISSING))
	if len(data) > PHOTO_MAX_BYTES:
		raise InvalidReport(_(PHOTO_TOO_BIG))
	kind = photo_kind(data)
	if not kind:
		raise InvalidReport(_(PHOTO_TYPE))
	try:
		with Image.open(io.BytesIO(data)) as image:
			if image.width * image.height > PHOTO_MAX_PIXELS:
				raise InvalidReport(_(PHOTO_TOO_BIG))
			upright = ImageOps.exif_transpose(image)
			modes = ("RGB", "L") if kind == "jpeg" else ("RGB", "RGBA", "L", "LA")
			pixels = upright if upright.mode in modes else upright.convert(modes[0])
			clean = Image.frombytes(pixels.mode, pixels.size, pixels.tobytes())
	except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
		raise InvalidReport(_(PHOTO_TYPE)) from error
	out = io.BytesIO()
	if kind == "jpeg":
		clean.save(out, "JPEG", quality=JPEG_QUALITY)
		return out.getvalue(), "jpg"
	clean.save(out, "PNG", optimize=True)
	return out.getvalue(), "png"


def closed_on(status: str, current: datetime | None, now: datetime) -> datetime | None:
	"""When a report was closed: kept once set while it stays closed, now when it closes, None while it is open."""
	if status not in CLOSED:
		return None
	return current or now
