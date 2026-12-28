# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for tools/ci.sh: a command that fails says why, a front end built on Frappe's gets its packages,
and a client that fails doesn't hide the server's tests. The script's functions are cut out and run in bash,
with stand-ins for su, bench, yarn and the ratchet. The gate runs them in its lint step."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

GATE = Path(__file__).with_name("ci.sh").read_text(encoding="utf-8")
USED = (
	"limit",
	"as_frappe",
	"frappe_limit",
	"pure_limit",
	"show_log",
	"quiet_limit",
	"count_failed",
	"site_count",
	"company_verdicts",
	"timeout_dump",
	"frappe_packages",
	"step",
	"part_failed",
	"name_failed_parts",
	"client_failed",
	"client_build",
	"client_tests",
	"tracked",
	"script_tests",
	"known_failures_that_pass",
	"gate_end",
)


def function(name: str) -> str:
	"""One function of ci.sh, on one line or on several."""
	found = re.search(rf"^{name}\(\) \{{(?:[^\n]*\}}\n|.*?\n\}}\n)", GATE, re.M | re.S)
	assert found, name
	return found.group()


class GateCase(unittest.TestCase):
	def setUp(self) -> None:
		folder = tempfile.TemporaryDirectory()
		self.addCleanup(folder.cleanup)
		self.bench = Path(folder.name)
		self.stand_in("su", 'exec bash -c "$5"')  # su frappe -s /bin/bash -c <command>
		(self.bench / "redis.log").write_text("Address already in use\n", encoding="utf-8")

	def stand_in(self, name: str, body: str) -> None:
		program = self.bench / name
		program.write_text(f"#!/bin/bash\n{body}\n", encoding="utf-8")
		program.chmod(0o755)

	def run_gate(self, command: str) -> subprocess.CompletedProcess[str]:
		settings = (
			f"BENCH_DIR={self.bench} REDIS_LOG={self.bench}/redis.log SITE=x.test STEP=migrate STEP_LOG="
		)
		lines = ["set -euo pipefail", settings, *map(function, USED), command, "echo went on"]
		env = {**os.environ, "PATH": f"{self.bench}:{os.environ['PATH']}"}
		return subprocess.run(
			["bash", "-c", "\n".join(lines)], capture_output=True, text=True, env=env, check=False
		)


class FailuresSayWhy(GateCase):
	def test_a_command_that_passes_is_quiet(self) -> None:
		done = self.run_gate("quiet_limit 20 'migrate 1' 'echo Updating; echo a warning >&2'")
		self.assertEqual((done.returncode, done.stderr), (0, ""))
		self.assertTrue(done.stdout.endswith("migrate:migrate 1\nwent on\n"), done.stdout)
		self.assertEqual((self.bench / "migrate-1.log").read_text(encoding="utf-8"), "Updating\na warning\n")

	def test_a_command_that_fails_shows_its_log_and_keeps_its_code(self) -> None:
		done = self.run_gate("quiet_limit 20 'migrate 1' 'echo redis_cache is not running; exit 3'")
		self.assertEqual(done.returncode, 3)
		for line in (
			"STEP_FAILED migrate:migrate 1 (exit 3)",
			"migrate 1: redis_cache is not running",
			"redis: Address already in use",
			"== RESULT rc=3 ",
		):
			self.assertIn(f"\n{line}", done.stdout)
		self.assertNotIn("went on", done.stdout)

	def test_a_command_that_hangs_shows_its_log(self) -> None:
		done = self.run_gate("quiet_limit 1 'migrate 1' 'echo Updating; sleep 30'")
		self.assertEqual(done.returncode, 10)
		for line in ("STEP_TIMEOUT migrate:migrate 1 after 1s", "migrate-1: Updating", "redis: Address"):
			self.assertIn(f"\n{line}", done.stdout)

	def test_a_failed_count_keeps_what_was_said_apart(self) -> None:
		self.stand_in("bench", "echo no such table; exit 1")
		done = self.run_gate("site_count '{}'")
		self.assertEqual((done.returncode, done.stdout), (0, "COUNT_FAILED\nwent on\n"))
		self.assertEqual(done.stderr, "no such table\n")


class ThePureTestsLimit(GateCase):
	def limited(self, knob: str, command: str) -> subprocess.CompletedProcess[str]:
		"""timeout says which limit it got, and then holds it."""
		self.stand_in("timeout", 'echo "limit $3"; exec /usr/bin/timeout "$@"')
		return self.run_gate(f"{knob}; pure_limit '{command}'")

	def test_it_is_300_seconds_when_an_app_names_none(self) -> None:
		for knob in ("unset PURE_TESTS_SECONDS", "PURE_TESTS_SECONDS="):
			with self.subTest(knob):
				done = self.limited(knob, "echo 3 passed")
				self.assertEqual(done.returncode, 0)
				self.assertIn("\nlimit 300\n3 passed\npure tests: ", done.stdout)
				self.assertIn(" s of at most 300 s\nwent on\n", done.stdout)

	def test_an_app_names_its_own(self) -> None:
		done = self.limited("PURE_TESTS_SECONDS=450", "echo 3 passed; exit 4")
		self.assertEqual(done.returncode, 4)
		self.assertIn("\nlimit 450\n3 passed\npure tests: ", done.stdout)
		self.assertTrue(done.stdout.endswith(" s of at most 450 s\n"), done.stdout)

	def test_a_suite_that_hangs_is_stopped_and_timed(self) -> None:
		done = self.limited("PURE_TESTS_SECONDS=1", "sleep 30")
		self.assertEqual(done.returncode, 10)
		self.assertIn("\nSTEP_TIMEOUT migrate:pure tests after 1s\n", done.stdout)
		self.assertTrue(done.stdout.endswith(" s of at most 1 s\n"), done.stdout)

	def test_the_gate_runs_the_pure_suite_under_it(self) -> None:
		self.assertIn('\tpure_limit "cd sites && ../env/bin/python -m coverage run ', GATE)
		self.assertIn("\nPURE_TESTS_SECONDS=\n", GATE)


class CompanyVerdicts(GateCase):
	ASK = "APP=leads ROOT=/app RATCHET=ratchet; company_verdicts || echo it failed"

	def test_the_ratchet_judges_what_the_site_answers(self) -> None:
		self.stand_in("bench", """echo a warning; echo '{"Lead": ["own"]}'""")
		self.stand_in("ratchet", 'echo "$* reads $(cat)"')
		done = self.run_gate(self.ASK)
		self.assertEqual(done.stdout, 'verdicts /app leads reads {"Lead": ["own"]}\nwent on\n')

	def test_a_failed_question_or_verdict_fails(self) -> None:
		self.stand_in("ratchet", "exit 5")
		unread = "no such app\nCOMPANY_VERDICTS_UNREAD\n"
		for answer, said in (("echo '{}'", ""), ("echo no such app; exit 1", unread)):
			with self.subTest(answer=answer):
				self.stand_in("bench", answer)
				self.assertEqual(self.run_gate(self.ASK).stdout, f"{said}it failed\nwent on\n")


class TheUninstall(unittest.TestCase):
	def test_the_jobs_that_the_tests_left_are_gone_before_it(self) -> None:
		self.assertIn('"bench purge-jobs --site $SITE"\n', GATE.partition("uninstall-app $APP")[0])


class FrontEndsThatUseFrappes(GateCase):
	"""A front end that links to apps/frappe/ui needs apps/frappe's own packages, and never those of ui."""

	def install(self, package: str, yarn: str = "true") -> subprocess.CompletedProcess[str]:
		front = self.bench / "apps" / "crm" / "frontend"
		front.mkdir(parents=True)
		(self.bench / "apps" / "frappe" / "ui").mkdir(parents=True)
		(front / "package.json").write_text(package, encoding="utf-8")
		self.stand_in("yarn", f'echo "${{PWD##*/apps/}}: $*" >> {self.bench}/yarn.txt; {yarn}')
		return self.run_gate("APP=crm FRONTEND_DIR=frontend; frappe_packages")

	def installed(self) -> list[str]:
		calls = self.bench / "yarn.txt"
		return calls.read_text(encoding="utf-8").splitlines() if calls.exists() else []

	def test_a_link_to_frappes_ui_installs_frappes_packages_once(self) -> None:
		done = self.install('{\n\t"dependencies": {\n\t\t"@framework/ui": "link:../../frappe/ui"\n\t}\n}\n')
		self.assertEqual((done.returncode, done.stderr), (0, ""))
		self.assertTrue(done.stdout.endswith("went on\n"), done.stdout)
		self.assertEqual(self.installed(), ["frappe: install --frozen-lockfile --ignore-scripts --silent"])

	def test_without_that_link_nothing_is_installed(self) -> None:
		done = self.install('{"dependencies": {"vue": "3", "@whatsapp/ui": "link:../../whatsapp/ui"}}\n')
		self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "went on\n", ""))
		self.assertEqual(self.installed(), [])

	def test_a_failed_install_stops_the_gate_and_says_where(self) -> None:
		done = self.install('{"dependencies": {"@framework/ui": "link:../../frappe/ui"}}\n', yarn="exit 1")
		self.assertEqual(done.returncode, 2)
		self.assertTrue(done.stdout.endswith("\nFRONTEND_BUILD_FAILED yarn install in apps/frappe\n"))


class ScriptsAndKnownFailures(GateCase):
	"""Tests of scripts run with plain node, and a listed failure that passes again is said."""

	SETTINGS = (
		"FAILED_PARTS=() client_rc=0",
		"APP=crm FRONTEND_DIR= UPSTREAM_BASE= RATCHET=ratchet QUALITY=quality",
	)

	def setUp(self) -> None:
		super().setUp()
		(self.bench / "apps" / "crm").mkdir(parents=True)
		self.calls = self.bench / "node.txt"

	def scripts(self, *files: str, node: int = 0, settings: str = "") -> subprocess.CompletedProcess[str]:
		self.stand_in("node", f'echo "$*" >> {self.calls}; exit {node}')
		self.stand_in("git", f"printf '%s\\0' {' '.join(files)}" if files else "true")
		self.stand_in("ratchet", f"printf '%s\\n' {' '.join(files)}" if files else "true")
		asked = ("ROOT=/x", settings, "script_tests", 'echo "rc=$client_rc ${FAILED_PARTS[*]}"')
		return self.run_gate("\n".join((*self.SETTINGS, *asked)))

	def test_script_tests_run_with_node(self) -> None:
		done = self.scripts("tests/a.test.mjs", "tests/b.test.mjs")
		self.assertIn("\nscript tests: passed, 2 files\nrc=0 \n", done.stdout)
		self.assertEqual(self.calls.read_text(encoding="utf-8"), "--test tests/a.test.mjs tests/b.test.mjs\n")

	def test_a_failed_script_test_lets_the_gate_go_on(self) -> None:
		done = self.scripts("tests/a.test.mjs", node=1)
		self.assertIn("\nSCRIPT_TESTS_FAILED\nrc=2 script_tests\nwent on\n", done.stdout)

	def test_only_scripts_outside_the_front_end_run(self) -> None:
		for files in ((), ("frontend/a.test.mjs",)):
			with self.subTest(files=files):
				done = self.scripts(*files, settings="FRONTEND_DIR=frontend")
				self.assertEqual((done.returncode, self.calls.exists()), (0, False))

	def test_a_fork_asks_for_its_own_scripts(self) -> None:
		self.scripts("tests/a.test.mjs", settings="UPSTREAM_BASE=abc")
		self.assertEqual(self.calls.read_text(encoding="utf-8"), "--test tests/a.test.mjs\n")

	def test_a_known_failure_that_passes_is_said(self) -> None:
		report = self.bench / "junit.xml"
		report.write_text("<testsuite/>", encoding="utf-8")
		self.stand_in("ratchet", "echo m.A.test_good")
		known = 'KNOWN_UPSTREAM_FAILURES=("m.A.test_good run 1" "m.A.test_bad run 1")'
		done = self.run_gate(f"JUNIT={report} RATCHET=ratchet\n{known}\nknown_failures_that_pass")
		self.assertEqual(
			done.stdout, "KNOWN_FAILURE_PASSES m.A.test_good: take it off KNOWN_UPSTREAM_FAILURES\nwent on\n"
		)
		done = self.run_gate(
			f"JUNIT={report} RATCHET=ratchet\nKNOWN_UPSTREAM_FAILURES=()\nknown_failures_that_pass"
		)
		self.assertEqual((done.returncode, done.stdout), (0, "went on\n"))


class AClientThatFails(GateCase):
	"""The gate goes on after a red client, names what failed, and never ends green or with a new baseline."""

	SETTINGS = (
		"trap name_failed_parts EXIT",
		"FAILED_PARTS=() AT_THE_END=0 client_rc=0 rc=0 DEFINED_TESTS=(one)",
		"APP=crm FRONTEND_DIR=frontend UPSTREAM_BASE= RATCHET=ratchet QUALITY=quality BASELINE=baseline",
	)

	def setUp(self) -> None:
		super().setUp()
		self.front = self.bench / "apps" / "crm" / "frontend"
		self.front.mkdir(parents=True)
		self.config = self.front / "vitest.config.js"
		self.config.touch()
		self.calls = self.bench / "yarn.txt"
		self.changed = "crm/api.py"  # what a fork changed, for the ratchet's `files`

	def gate(
		self, *, build: int = 0, tests: int = 0, server: str = "rc=0", stale: bool = False
	) -> subprocess.CompletedProcess[str]:
		"""The client's block, then what the server's steps do, then the end of the gate."""
		results = f'case "$1" in build) exit {build} ;; vitest) exit {tests} ;; esac'
		self.stand_in("yarn", f'echo "$*" >> {self.calls}; {results}')
		changed = f'[ "$1" != files ] || {{ echo {self.changed}; exit; }}'
		final = f'echo "ratchet: $*"; [ "${{*: -1}}" = failed ] || exit {int(stale)}'
		self.stand_in("ratchet", f"{changed}; {final}")
		return self.run_gate("\n".join((*self.SETTINGS, "client_build", "client_tests", server, "gate_end")))

	def test_the_gate_sets_the_trap(self) -> None:
		self.assertIn("\ntrap name_failed_parts EXIT\n", GATE)

	def test_a_green_client_changes_nothing(self) -> None:
		done = self.gate()
		self.assertEqual((done.returncode, done.stderr), (0, ""))
		judged = "ratchet: final quality/verdicts.jsonl baseline"
		for line in ("frontend: built", "frontend tests: passed", judged):
			self.assertIn(f"\n{line}\n", done.stdout)
		self.assertRegex(done.stdout, r"\n== RESULT rc=0 tests_defined=1 [0-9:]+\n$")

	def test_a_failed_build_still_runs_every_test(self) -> None:
		done = self.gate(build=1)
		self.assertEqual(done.returncode, 2)
		for line in ("FRONTEND_BUILD_FAILED yarn build", "frontend tests: passed"):
			self.assertIn(f"\n{line}\n", done.stdout)
		self.assertNotIn("frontend: built", done.stdout)
		self.assertIn("\nratchet: final quality/verdicts.jsonl baseline failed\n", done.stdout)
		self.assertRegex(done.stdout, r"\n== RESULT rc=2 .*\nFAILED_PARTS client_build\n$")

	def test_failed_client_tests_fail_the_gate_at_its_end(self) -> None:
		done = self.gate(tests=1)
		self.assertEqual(done.returncode, 2)
		self.assertIn("\nfrontend: built\n", done.stdout)
		self.assertNotIn("frontend tests: passed", done.stdout)
		self.assertRegex(
			done.stdout, r"\nFRONTEND_TESTS_FAILED\n(?:.*\n)*== RESULT rc=2 .*\nFAILED_PARTS client_tests\n$"
		)

	def test_a_server_failure_keeps_its_number_and_both_are_named(self) -> None:
		for number in (1, 4, 6):
			with self.subTest(rc=number):
				done = self.gate(build=1, tests=1, server=f"rc={number}; part_failed site_tests")
				self.assertEqual(done.returncode, number)
				self.assertTrue(done.stdout.endswith("\nFAILED_PARTS client_build client_tests site_tests\n"))

	def test_a_stale_baseline_is_only_judged_when_all_is_green(self) -> None:
		done = self.gate(stale=True)
		self.assertEqual(done.returncode, 9)
		self.assertTrue(done.stdout.endswith("\nFAILED_PARTS baseline\n"))
		done = self.gate(tests=1, stale=True)
		self.assertEqual(done.returncode, 2)
		self.assertTrue(done.stdout.endswith("\nFAILED_PARTS client_tests\n"))

	def test_a_gate_that_stops_early_names_the_step_too(self) -> None:
		done = self.gate(build=1, server="step ratchets; exit 2")
		self.assertEqual(done.returncode, 2)
		self.assertTrue(done.stdout.endswith("\nFAILED_PARTS client_build ratchets\n"))
		done = self.gate(tests=1, server="step tests; limit 1 run-tests sleep 30")
		self.assertEqual(done.returncode, 10)
		self.assertTrue(done.stdout.endswith("\nFAILED_PARTS client_tests tests\n"))

	def test_a_client_without_tests_runs_none(self) -> None:
		self.config.unlink()
		self.stand_in("node", "exit 1")
		done = self.gate(tests=1)
		self.assertEqual((done.returncode, done.stderr), (0, ""))
		self.assertEqual(self.calls.read_text(encoding="utf-8"), "build\n")

	def test_a_fork_runs_its_own_client_tests_only(self) -> None:
		fork = "UPSTREAM_BASE=abc; client_tests"
		done = self.gate(server=fork)
		self.assertEqual(done.returncode, 0)
		self.assertIn("\nfrontend tests: the fork adds or changes none\n", done.stdout)
		self.calls.unlink()
		self.changed = "frontend/src/deal.test.ts"
		self.assertEqual(self.gate(server=fork).returncode, 0)
		called = self.calls.read_text(encoding="utf-8").splitlines()
		self.assertEqual(called[-1], "vitest --run src/deal.test.ts")
