# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for tools/imported.py: names that are really there, and names only the type checker knows. The gate runs them
in its lint step, before it runs the check."""

from __future__ import annotations

import ast
import importlib.machinery
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import imported

HIDDEN = "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n\tfrom shop.stall import Stall\n"


class OnlyForTypes(unittest.TestCase):
	def used(self, text: str) -> list[tuple[int, str]]:
		return list(imported.misused(ast.parse(text).body))

	def test_code_that_runs_may_not_use_them(self) -> None:
		for text in (
			"kept = list[Stall]()",
			"class Big(Stall): ...",
			"class Big(metaclass=Stall): ...",
			"@Stall\ndef open(): ...",
			"@Stall\nclass Big: ...",
			"def open(one=Stall): ...",
			"def open(*, one=Stall, two): ...",
			"one: object = Stall",
			"def open():\n\treturn isinstance(1, Stall)",
			"async def open():\n\treturn Stall",
			"def open():\n\tdef inner():\n\t\treturn Stall",
			"class Big:\n\tdef open(self):\n\t\treturn Stall",
			"with Stall() as one: ...",
			"try: ...\nexcept Stall: ...",
			"match 1:\n\tcase Stall(): ...",
			"match 1:\n\tcase one if Stall: ...",
			"for one in Stall: ...",
			"many = [Stall for one in ()]",
			"if one:\n\ttwo = Stall",
		):
			with self.subTest(text=text):
				self.assertEqual([name for _line, name in self.used(HIDDEN + text)], ["Stall"])
		self.assertEqual(self.used(HIDDEN + "\n\nkept = Stall"), [(6, "Stall")])

	def test_types_and_names_of_the_code_s_own_are_right(self) -> None:
		for text in (
			"def open(one: Stall, *more: Stall) -> Stall: ...",
			"one: Stall",
			"one: list[Stall] = []",
			"type Stalls = list[Stall]",
			"one = cast('Stall', 1)",
			"if not TYPE_CHECKING:\n\tStall = 1\none = Stall",
			"def open(Stall):\n\treturn Stall",
			"def open[Stall]():\n\treturn Stall",
			"class Big[Stall]:\n\tone = Stall",
			"def open():\n\tfrom shop.stall import Stall\n\treturn Stall",
			"def open():\n\tglobal Stall\n\treturn Stall",
			"def open():\n\tfor Stall in ():\n\t\treturn Stall",
			"def open():\n\twith one() as Stall:\n\t\treturn Stall",
			"def open():\n\ttry: ...\n\texcept OSError as Stall:\n\t\treturn Stall",
			"def open():\n\treturn [Stall for Stall in ()]",
			"def open():\n\treturn lambda Stall: Stall",
			"def open():\n\tmatch 1:\n\t\tcase Stall:\n\t\t\treturn Stall",
			"def open():\n\tmatch 1:\n\t\tcase [*Stall]:\n\t\t\treturn Stall",
			"def open():\n\tmatch 1:\n\t\tcase {**Stall}:\n\t\t\treturn Stall",
			"def open():\n\ttype Stall = int\n\treturn Stall",
			"def open():\n\tclass Stall: ...\n\treturn Stall",
			"def open():\n\tdef Stall(): ...\n\treturn Stall",
		):
			with self.subTest(text=text):
				self.assertEqual(self.used(HIDDEN + text), [])

	def test_the_other_side_of_the_question_counts(self) -> None:
		text = HIDDEN + "else:\n\tStall = object\none = Stall"
		self.assertEqual(self.used(text), [])

	def test_a_name_hidden_in_a_class_may_be_there_outside_it(self) -> None:
		text = "class Big:\n\tif TYPE_CHECKING:\n\t\tfrom shop import Stall\n\tdef open(self):\n\t\treturn Stall\n"
		self.assertEqual(self.used(text), [(5, "Stall")])
		self.assertEqual(self.used("from shop import Stall\n" + text), [])


class FromAnotherModule(unittest.TestCase):
	def setUp(self) -> None:
		folder = tempfile.TemporaryDirectory()
		self.addCleanup(folder.cleanup)
		above = Path(folder.name)
		self.root: Path = above / "mine"
		for path, text in {
			"mine/shop/__init__.py": "",
			"mine/shop/hooks.py": "app_name = 'shop'\n",
			"mine/shop/stall.py": "from .more import *\nclass Stall: ...\n",
			"mine/shop/more.py": "Extra = 1\n",
			"mine/shop/public.py": "address = 1\n",
			"mine/shop/public/js/shop.js": "",
			"mine/shop/deep/__init__.py": "from ..stall import Stall as Deep\n",
			"bench/base/__init__.py": "import os.path\ndef start():\n\tglobal running\n\trunning = 1\n",
			"bench/base/hooks.py": "",
			"bench/base/data.py": HIDDEN
			+ "later: int\nready: int = 1\ntry:\n\tone = 1\nexcept OSError:\n\ttwo = 2\n",
			"bench/base/lazy.py": "def __getattr__(name): ...\n",
			"bench/base/made.py": "globals().update(one=1)\n",
			"bench/base/round.py": "from base.trip import *\nhere = 1\n",
			"bench/base/trip.py": "from base.round import *\nthere = 1\n",
			"bench/base/outside.py": "from requests import *\n",
			"bench/base/lost.py": "from base.gone import *\n",
			"bench/library/__init__.py": "",
		}.items():
			file = above / path
			file.parent.mkdir(parents=True, exist_ok=True)
			file.write_text(text, encoding="utf-8")

		def find(name: str) -> importlib.machinery.ModuleSpec | None:
			place = above / "bench" / name
			if not place.is_dir():
				return None
			spec = importlib.machinery.ModuleSpec(name, None, is_package=True)
			spec.submodule_search_locations = [str(place)]
			return spec

		self.enterContext(mock.patch.object(imported.importlib.util, "find_spec", find))

	def lost(self, text: str, path: str = "shop/api.py") -> list[str]:
		return [found.source for found in imported.findings(self.root, {path: text})]

	def test_a_name_that_is_not_there(self) -> None:
		for text, name in (
			("from base.data import Stall", "base.data.Stall"),
			("from base.data import later", "base.data.later"),
			("from base.data import Row as Line", "base.data.Row"),
			("from base.gone import one", "base.gone.one"),
			("from base.gone import *", "base.gone"),
			("import base.gone", "base.gone"),
			("import base.data, base.gone as one", "base.gone"),
			("from base import gone", "base.gone"),
			("from shop.stall import Row", "shop.stall.Row"),
			("from .stall import Row", "shop.stall.Row"),
			("from . import gone", "shop.gone"),
			("def open():\n\tfrom base.data import Row", "base.data.Row"),
			("if TYPE_CHECKING: ...\nelse:\n\tfrom base.data import Row", "base.data.Row"),
			("try:\n\tfrom base.data import Row\nexcept OSError: ...", "base.data.Row"),
			("with open('one'):\n\tfrom base.data import Row", "base.data.Row"),
		):
			with self.subTest(text=text):
				self.assertEqual(self.lost(text), [name])

	def test_a_name_that_is_there_or_may_be(self) -> None:
		for text in (
			"from base import data, os, running, start, __file__",
			"from base.data import ready, one, two, TYPE_CHECKING",
			"import base.data as data",
			"from base.lazy import anything",
			"from base.made import one",
			"from base.outside import get",
			"from base.lost import anything",
			"from base.round import here, there",
			"from shop.stall import Stall, Extra",
			"from shop.public import address",
			"from shop import public",
			"from shop.deep import Deep",
			"from .deep import Deep",
			"import shop.public.js",
			"from library import anything",
			"from requests import get",
			"import requests.sessions",
			"if TYPE_CHECKING:\n\tfrom base.data import Row",
			"try:\n\tfrom base.data import Row\nexcept ImportError:\n\tRow = None",
			"try:\n\tfrom base.data import Row\nexcept: ...",
			"try:\n\tfrom base.data import Row\nexcept (OSError, ModuleNotFoundError): ...",
			"with suppress(ImportError):\n\tfrom base.data import Row",
		):
			with self.subTest(text=text):
				self.assertEqual(self.lost(text), [])

	def test_a_module_deeper_down_names_its_neighbours(self) -> None:
		self.assertEqual(self.lost("from ..stall import Row", "shop/deep/__init__.py"), ["shop.stall.Row"])
		self.assertEqual(self.lost("from . import one", "shop/deep/__init__.py"), ["shop.deep.one"])

	def test_each_finding_has_its_line_and_words(self) -> None:
		text = HIDDEN + "from base.data import Row\none = Stall\n"
		found = imported.findings(self.root, {"shop/api.py": text})
		self.assertEqual(
			[(each.line, each.message, each.source) for each in found],
			[(4, imported.NOT_THERE, "base.data.Row"), (5, imported.ONLY_TYPES, "Stall")],
		)


if __name__ == "__main__":
	unittest.main()
