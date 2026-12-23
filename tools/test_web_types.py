# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for tools/web_types.py: a bad and a good example of everything it judges. The gate runs them in its lint step,
before it runs the check."""

from __future__ import annotations

import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import escaping
import ratchet
import web_types

FUTURE = "from __future__ import annotations\n"
HIDDEN = "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n\tfrom shop.stall import Stall\n"
WEB = "@frappe.whitelist()\n"
IN_A_CLASS = """class Shop:
	if TYPE_CHECKING:
		from frappe.types import DF

	@frappe.whitelist()
	def add(self, day: DF.Date): ...
"""


class Modules(unittest.TestCase):
	def messages(self, text: str) -> list[str]:
		return [finding.message for finding in web_types.module_findings("app/api.py", text)]

	def test_types_frappe_cannot_read_are_found(self) -> None:
		for text, message in (
			(FUTURE + WEB + "def add(count: int) -> None: ...\n", web_types.FUTURE),
			(FUTURE + "@frappe.whitelist\nasync def add(count: int): ...\n", web_types.FUTURE),
			(FUTURE + "class Stall:\n\t@whitelist()\n\tdef add(self, count: int): ...\n", web_types.FUTURE),
			(WEB + "def add(count: 'int'): ...\n", web_types.QUOTED),
			(WEB + "def add(*, count: list['int']): ...\n", web_types.QUOTED),
			(HIDDEN + WEB + "def add(stall: Stall): ...\n", web_types.UNKNOWN),
			(HIDDEN + WEB + "def add(stall: list[Stall] | None): ...\n", web_types.UNKNOWN),
			(HIDDEN + WEB + "def add(count: int) -> Stall: ...\n", web_types.UNKNOWN),
			(HIDDEN + WEB + "def add(*stalls: Stall, **more: int): ...\n", web_types.UNKNOWN),
			(HIDDEN + WEB + "def add(stall: Annotated[Stall, 'note']): ...\n", web_types.UNKNOWN),
			(IN_A_CLASS, web_types.UNKNOWN),
			(
				"if typing.TYPE_CHECKING:\n\timport stall.kinds\n" + WEB + "def add(one: stall.Stall): ...\n",
				web_types.UNKNOWN,
			),
		):
			with self.subTest(text=text):
				self.assertEqual(self.messages(text), [message])

	def test_types_frappe_can_read_pass(self) -> None:
		for text in (
			WEB + "def add(count: int, note: str | None = None) -> dict[str, int]: ...\n",
			WEB + "def add(count, /, *rest): ...\n",
			WEB + "def add(kind: Literal['Letter', 'Email']): ...\n",
			WEB + "def add(count: Annotated[int, 'how many']): ...\n",
			FUTURE + "def add(count: int): ...\n",
			"from __future__ import generator_stop\n" + WEB + "def add(count: int): ...\n",
			HIDDEN + "def add(stall: Stall): ...\n",
			HIDDEN + WEB + "def add(name: str):\n\tstall = cast('Stall', name)\n",
			HIDDEN + "else:\n\tStall = object\n" + WEB + "def add(stall: Stall): ...\n",
			HIDDEN + "try:\n\tpass\nexcept OSError:\n\tStall = int\n" + WEB + "def add(stall: Stall): ...\n",
			HIDDEN + "type Stall = dict[str, int]\n" + WEB + "def add(stall: Stall): ...\n",
			HIDDEN + "Stall: type = int\na.b = 1\n" + WEB + "def add(stall: Stall): ...\n",
			HIDDEN + "class Stall: ...\n" + WEB + "def add(stall: Stall): ...\n",
		):
			with self.subTest(text=text):
				self.assertEqual(self.messages(text), [])


class Runs(unittest.TestCase):
	FILES = {
		"app/api.py": FUTURE + WEB + "def add(count: int): ...\n" + WEB + "def take(count: int): ...\n",
		"app/fine.py": WEB + "def add(count: int): ...\n",
		"app/tests/test_api.py": FUTURE + WEB + "def add(count: int): ...\n",
		"app/notes.txt": "words",
	}

	def run_on(self, *arguments: str, details: str = "") -> tuple[int, list[str]]:
		shown = patch.dict(os.environ, {"SECURITY_DETAILS": details})
		with shown, redirect_stdout(io.StringIO()) as output:
			status = web_types.main([*arguments])
		return status, output.getvalue().splitlines()

	def repository(self, folder: str, files: dict[str, str]) -> None:
		for name, text in files.items():
			(Path(folder) / name).parent.mkdir(parents=True, exist_ok=True)
			(Path(folder) / name).write_text(text, encoding="utf-8")
		subprocess.run(["git", "-C", folder, "init", "-q"], check=True)
		subprocess.run(["git", "-C", folder, "add", "."], check=True)

	def test_a_run_counts_and_a_private_one_names_the_functions(self) -> None:
		with tempfile.TemporaryDirectory() as folder:
			self.repository(folder, self.FILES)
			counted = self.run_on(folder)
			_status, listed = self.run_on(folder, details="1")
		lines = ["app/api.py: 2 found", ratchet.HOW_TO_SEE, "web types: 2 found"]
		self.assertEqual(counted, (escaping.EXIT_FOUND, lines))
		self.assertEqual(listed[0], f"app/api.py:3: {web_types.FUTURE}: add")

	def test_a_clean_app_passes(self) -> None:
		with tempfile.TemporaryDirectory() as folder:
			self.repository(folder, {"app/fine.py": self.FILES["app/fine.py"]})
			self.assertEqual(self.run_on(folder), (0, ["web types: 0 found"]))

	def test_a_fork_answers_for_its_own_functions(self) -> None:
		with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as other:
			self.repository(folder, self.FILES)
			fork = Path(other) / "fork.json"
			fork.write_text(json.dumps({"root": folder, "lines": {"app/api.py": [5]}}), encoding="utf-8")
			status, lines = self.run_on(folder, str(fork))
		self.assertEqual((status, lines[0]), (escaping.EXIT_FOUND, "app/api.py: 1 found"))

	def test_no_folder_says_how_to_use_it(self) -> None:
		self.assertEqual(self.run_on()[0], ratchet.EXIT_USAGE)


if __name__ == "__main__":
	unittest.main()
