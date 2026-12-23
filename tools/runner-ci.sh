#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Runs tools/ci.sh, the same gate the Forgejo workflow runs, in a throwaway podman container on a build runner,
# for iterating under a Chief of Staff GO (Zephyrex SOP → Build Runner Budget). Launch it inside the granted scope:
#
#   PORT_BASE=<first granted port> systemd-run --user --scope -p MemoryMax=<cap> -p MemorySwapMax=0 nice -n 19 ionice -c3 \
#     taskset -a -c "$(/var/cache/runner/bin/lane-cores <lane>)" bash tools/runner-ci.sh <granted sha> <result dir>
#
# Never pass --unit: the start check accepts only a run-*.scope. The job tests the granted commit in place, in the
# app's main checkout over the runner's NFS Source mount, with no export or copy (Git and Commits → No snapshots,
# qq #107: "In the repo only"). It refuses to start unless the SHA is a full commit id, the checkout's HEAD is that
# commit and no tracked file differs from it, and it checks the same again at the end: nobody touches the tree until
# DONE. The checkout is mounted read-only at its own path, ci.sh reads only tracked files and writes nothing there,
# and the job works in the container's own /tmp (Bench Gotchas: a container must not run in a read-only mount).
# The podman root and runroot are per job on local /var/tmp and hold only the job's container layer: the image
# comes read-only from the runner's shared store (CI_IMAGE_STORE, default /var/tmp/ci-images), pulled into it by
# digest once, under a lock, by whichever job needs it first, so concurrent jobs don't each extract gigabytes. The
# image is the one the commit's own ci.yml names on its runner-ci-image line: the official ERPNext image that Forgejo's
# prebuilt one is made from (the r3 prod-parity image was withdrawn by the operator, 2026-12-14).
# The runners' shared read-only Playwright (never npm install into it or playwright install).
PLAYWRIGHT_NODE_PATH="${PLAYWRIGHT_NODE_PATH:-/var/cache/runner/tools/playwright-1.63/node_modules}"
# --cgroups=disabled keeps the container inside this job's scope, and the start check stops the job if the container's
# processes are anywhere else.
# Rootless podman keeps the user's namespaces alive through one pause process per user, started by whichever podman
# call finds none, as a child of that call. Started inside a job's scope, it keeps the scope active and its lane cores
# pinned after the job ends (moneris-ci-1 on 58133, 2026-12-09), and other jobs may be using it, so no job may kill it.
# Before its first podman call the job makes sure the pause process lives outside every job scope: in the user unit
# podman-pause.service, a oneshot that stays active, so the pause process it starts is never killed by its exit.
pause_process_outside_scope() {
	local scope="$1" result="$2" pid_file pid cgroup
	pid_file="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/libpod/tmp/pause.pid"
	pid="$(cat "$pid_file" 2>/dev/null)"
	if [ -z "$pid" ] || ! kill -0 "$pid" 2>/dev/null; then
		if systemctl --user cat podman-pause.service >/dev/null 2>&1; then
			systemctl --user restart podman-pause.service
		else
			systemd-run --user --quiet --unit=podman-pause -p Type=oneshot -p RemainAfterExit=yes podman unshare true
		fi
		pid="$(cat "$pid_file" 2>/dev/null)"
	fi
	cgroup="$(cut -d: -f3 "/proc/$pid/cgroup" 2>/dev/null)"
	case "$cgroup" in
	"" | "$scope" | "$scope"/*)
		echo "pause process: FAIL, ${pid:-none} in ${cgroup:-no cgroup}" | tee -a "$result/summary.txt"
		return 1
		;;
	*/run-*.scope | */run-*.scope/*)
		echo "pause process: $pid in another job's scope $cgroup; left alone" | tee -a "$result/summary.txt"
		;;
	*) echo "pause process: $pid in $cgroup" | tee -a "$result/summary.txt" ;;
	esac
}

# The image a workflow file (on stdin) names on its one "# runner-ci-image:" line. The workflow's own runs-on label picks
# Forgejo's prebuilt image, which a build runner doesn't have, so that line is a comment of its own. Anything but exactly
# one full digest is refused.
workflow_image() {
	local image
	image="$(sed -n 's/^ *# runner-ci-image: *//p')"
	[[ "$image" =~ ^[^[:space:]]+@sha256:[0-9a-f]{64}$ ]] || return 1
	echo "$image"
}

# Removes the job's container and its folder in /var/tmp when the script ends. By then main has written the whole result
# into summary.txt, so nothing here can hide or change it; every step that calls podman has a time limit, and each one
# that went wrong adds a "cleanup:" line there.
# Podman gets the same store options the job used: without the additional image store it can't open a container whose
# image lives there. The job can't rely on podman alone: when the runner's podman pause process is replaced during the
# job, which happens every few minutes on a busy runner, podman can no longer manage the job's container ("Refreshing
# container …: acquiring lock …: file exists"). So if the container's init, recorded at the start check, is still alive in
# this scope after the removal, it is killed, which ends every process in the container's PID namespace, MariaDB and
# Redis included. No `podman system reset`: the image lives in the shared store, and the job folder goes with rm.
clean_up() {
	local job="$1" store="$2" name="$3" scope="$4" init_pid="$5" summary="$6"
	local folder="/var/tmp/$job" rc=0
	local -a stores
	stores=(--root "$folder/root" --runroot "$folder/run" --storage-opt "overlay.additionalimagestore=$store/root")
	note() { echo "cleanup: $1" | tee -a "$summary" >&2; }
	# On a busy runner the removal can take minutes and still end well (seven at load 73: 2746ca3's run, 2026-12-22), so
	# the limit is far above that. Past it, only this podman process gets a TERM (--foreground), a KILL a minute later if
	# it is still there, and the rest goes on.
	timeout --foreground -k 60 900 podman "${stores[@]}" rm -f -t 5 "$name" >/dev/null 2>&1 || rc=$?
	case "$rc" in 124 | 137) note "podman rm did not finish in 15 minutes and was ended" ;; esac
	if [ "$init_pid" -gt 0 ] && grep -qF "$scope" "/proc/$init_pid/cgroup" 2>/dev/null; then
		note "podman left $name running; killing its init $init_pid"
		kill -9 "$init_pid"
	fi
	# The job folder is unmounted and removed inside the user namespace. A bare `podman unshare` hung with no children
	# after rc 0 on three runs (auction runs 7 and 8, importer 995e5d7d, 2026-12-10), holding the scope open until it was
	# killed by hand; on a timeout the folder is left and named. After the unshare has emptied the folder, the same
	# podman call leaves its empty store folders there again (d65e335's run, 2026-12-22), so they are removed once more
	# outside podman, and the folder is looked for afterwards.
	if timeout -k 5 120 podman "${stores[@]}" unshare sh -c "umount -l '$folder/root/overlay' 2>/dev/null; rm -rf '$folder'"; then
		rm -rf "$folder"
		[ ! -e "$folder" ] || note "$folder is still there"
	else
		note "podman unshare did not finish; $folder left for the runner sweep"
	fi
}

main() {
	set -uo pipefail
	# `runner-ci.sh image < ci.yml` only prints that image, or fails: frappe-devtools' gate asks it of the reference
	# ci.yml, so the two files can't drift apart unseen.
	if [ "${1:-}" = image ]; then
		workflow_image
		return
	fi
	local checkout sha result job podman_root run_root name image status
	checkout="${APP_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
	sha="${1:?usage: PORT_BASE=<first granted port> $0 <granted sha> <result dir>}"
	result="${2:?usage: PORT_BASE=<first granted port> $0 <granted sha> <result dir>}"
	local port_base="${PORT_BASE:?PORT_BASE is the first port of the granted block}"
	# The job is named for the app, from ci.sh's APP knob, so concurrent jobs on a runner read apart.
	job="$(sed -n 's/^APP=//p' "$checkout/tools/ci.sh" | head -n1 | tr _ -)-ci-$$"
	podman_root="/var/tmp/$job/root"
	run_root="/var/tmp/$job/run"
	name="$job-bench"
	mkdir -p "$result" "$podman_root" "$run_root"
	local store="${CI_IMAGE_STORE:-/var/tmp/ci-images}"
	mkdir -p "$store/root" "$store/run"
	p() { podman --root "$podman_root" --runroot "$run_root" --storage-opt "overlay.additionalimagestore=$store/root" "$@"; }
	store_podman() { podman --root "$store/root" --runroot "$store/run" "$@"; }
	# The trap runs after main returns, when its locals are gone (under set -u it would stop at the first one and
	# leave the container running), so set_cleanup writes the values into its call of clean_up.
	set_cleanup() {
		local init_pid="$1" quoted
		printf -v quoted 'clean_up %q %q %q %q %q %q' "$job" "$store" "$name" "$scope" "$init_pid" "$result/summary.txt"
		trap "$quoted" EXIT
	}
	local scope
	scope="$(cut -d: -f3 /proc/self/cgroup)"
	set_cleanup 0

	# The checkout is at the granted commit and no tracked file differs from it. Untracked files don't matter: ci.sh
	# reads tracked files only.
	at_granted_commit() {
		[[ "$sha" =~ ^[0-9a-f]{40}$ ]] && [ "$(git -C "$checkout" rev-parse --verify --quiet HEAD)" = "$sha" ] &&
			[ -z "$(git --no-optional-locks -C "$checkout" status --porcelain --untracked-files=no)" ]
	}
	if ! at_granted_commit; then
		echo "checkout: FAIL, $checkout is not clean at $sha (HEAD $(git -C "$checkout" rev-parse --short HEAD))" |
			tee "$result/summary.txt"
		return 1
	fi
	echo "checkout: $checkout at $sha" | tee "$result/summary.txt"
	# The image the commit's ci.yml names, so a runner tests on the release Forgejo tests on.
	local image
	image="$(git -C "$checkout" show "$sha:.forgejo/workflows/ci.yml" | workflow_image)" ||
		{ echo "image: FAIL, ci.yml names no image by digest" | tee -a "$result/summary.txt"; return 1; }

	# The desk check, for an app that has one: ci.sh serves the desk on the block's third port and this job's browser
	# opens the app's forms there (tools/desk-check/check.cjs). A skip is said out loud and proves nothing.
	local desk_port="" desk_status=0 desk_reason=""
	if [ ! -f "$checkout/tools/desk-check/check.cjs" ]; then
		echo "DESK_CHECK: none" | tee -a "$result/summary.txt"
	elif [ ! -d "$PLAYWRIGHT_NODE_PATH/playwright" ]; then
		echo "DESK_CHECK_SKIPPED: no playwright at $PLAYWRIGHT_NODE_PATH" | tee -a "$result/summary.txt"
	else
		desk_port=$((port_base + 2))
	fi

	local port
	for port in "$port_base" "$((port_base + 1))" $desk_port; do
		if ss -ltnH "sport = :$port" | grep -q .; then
			echo "port $port is already in use" | tee -a "$result/summary.txt"
			return 1
		fi
	done

	case "$scope" in
	*/run-*.scope) ;;
	*)
		echo "job is not in a run-*.scope: $scope" | tee -a "$result/summary.txt"
		return 1
		;;
	esac

	echo "image: $image" | tee -a "$result/summary.txt"
	pause_process_outside_scope "$scope" "$result" || return 1
	# Pull into the shared store only when the digest isn't there yet; the lock stops two jobs pulling it at once.
	(
		flock 9
		store_podman image exists "$image" || store_podman pull --quiet "$image" >/dev/null
	) 9>"$store/pull.lock" || { echo "pull: FAIL" | tee -a "$result/summary.txt"; return 1; }
	p image exists "$image" || { echo "image store: $image not visible to the job" | tee -a "$result/summary.txt"; return 1; }
	echo "image store: $store" | tee -a "$result/summary.txt"
	p run -d --cgroups=disabled --name "$name" --network=host --user 0 -w /tmp \
		-v "$checkout:$checkout:ro" --entrypoint sleep "$image" infinity >/dev/null || return 1

	# Start check (Build Runner Budget → Rootless Podman): the container's processes are in this job's scope.
	local pid container_cgroup
	pid="$(p inspect -f '{{.State.Pid}}' "$name")"
	set_cleanup "$pid"
	container_cgroup="$(cut -d: -f3 "/proc/$pid/cgroup")"
	case "$container_cgroup" in
	"$scope" | "$scope"/*) echo "start check: container in $container_cgroup" | tee -a "$result/summary.txt" ;;
	*)
		echo "start check: FAIL, container in $container_cgroup, not $scope" | tee -a "$result/summary.txt"
		return 1
		;;
	esac

	# ci.sh finds the checkout from its own path and installs the app's tracked files into the container's bench.
	p exec -e DB_PORT="$port_base" -e REDIS_PORT="$((port_base + 1))" -e DESK_PORT="$desk_port" "$name" \
		bash "$checkout/tools/ci.sh" >"$result/ci.log" 2>&1 &
	local ci=$!
	if [ -n "$desk_port" ]; then
		# ci.sh prints DESK_READY once the desk answers; its exit or a DESK_FAILED line ends the wait instead.
		while kill -0 "$ci" 2>/dev/null && ! grep -qE "^DESK_(READY|FAILED)" "$result/ci.log"; do sleep 2; done
		if grep -q "^DESK_READY" "$result/ci.log"; then
			mkdir -p "$result/shots"
			# No session bus for the browser: with one, Chromium has systemd move it to a scope of its own, outside
			# this job's memory cap (Runner Lessons). check.cjs stops before any page if a browser process is outside.
			DBUS_SESSION_BUS_ADDRESS=disabled: NODE_PATH="$PLAYWRIGHT_NODE_PATH" \
				PLAYWRIGHT_BROWSERS_PATH="$HOME/.cache/ms-playwright" ADMIN_PASSWORD=ci-admin \
				timeout 600 "${NODE:-$HOME/.local/bin/node}" "$checkout/tools/desk-check/check.cjs" \
				"http://127.0.0.1:$desk_port" "$result/shots" >"$result/desk.log" 2>&1 || desk_status=$?
			[ "$desk_status" = 0 ] || desk_reason="check.cjs rc=$desk_status, see desk.log"
			p exec "$name" cat /tmp/desk-serve.log >"$result/serve.log" 2>&1
			p exec "$name" touch /tmp/desk-done
		elif grep -q "^DESK_FAILED" "$result/ci.log"; then
			desk_status=1
			desk_reason="the desk never came up"
		fi
	fi
	wait "$ci"
	status=$?
	if [ -n "$desk_port" ]; then
		if [ "$status" != 0 ]; then
			# The desk runs only after a green suite; ci.sh's own failure is the result.
			echo "DESK_CHECK: not run, ci.sh failed" >>"$result/ci.log"
		elif [ "$desk_status" = 0 ] && grep -q "^DESK_READY" "$result/ci.log"; then
			echo "DESK_CHECK: passed" >>"$result/ci.log"
		else
			# Diagnostic only: the gate image's desk bundle is built for its own frappe release, not the pinned one the
			# job swaps in, so its lists can refuse every call (Testing Standard). It never fails the gate.
			echo "DESK_CHECK_DIAGNOSTIC: ${desk_reason:-see ci.log}" >>"$result/ci.log"
		fi
	fi
	if ! at_granted_commit; then
		echo "TREE_MOVED: $checkout changed during the run; this result proves nothing" | tee -a "$result/ci.log"
		status=9
	fi
	grep -E "^(== |Ran |OK|FAILED|TOTAL|[0-9]+ (passed|failed)|[A-Z_]+_[A-Z_]+|[a-z_]+ state \(|[a-z_]+ fields: |fixtures: |   [0-9]{2}:|after uninstall|TEST_NOT_RUN|TREE_MOVED)" "$result/ci.log" \
		>>"$result/summary.txt"
	echo "ci.sh rc=$status" | tee -a "$result/summary.txt"
	echo "memory peak: $(cat "/sys/fs/cgroup$scope/memory.peak")" | tee -a "$result/summary.txt"
	# The transient scope is gone once the job ends, so its cap and events go into the result directory now: every
	# DONE reports the OOM counts from memory.txt.
	{
		echo "memory peak: $(cat "/sys/fs/cgroup$scope/memory.peak")"
		echo "memory max: $(cat "/sys/fs/cgroup$scope/memory.max")"
		echo "memory swap max: $(cat "/sys/fs/cgroup$scope/memory.swap.max")"
		echo "memory events: $(paste -sd' ' "/sys/fs/cgroup$scope/memory.events")"
	} | tee "$result/memory.txt" | tail -3 >>"$result/summary.txt"
	return "$status"
}
# One line, so bash has read all of it before main runs and never reads this file again: the checkout is on an NFS
# mount on the runners, and a file replaced during the run makes that read fail with "Stale file handle", which ends
# the job before its EXIT trap runs.
main "$@"; exit "$?"
