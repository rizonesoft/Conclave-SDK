"""D00 T06 §10: stall nudge for a live Gemini (agy) session."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

SCRIPTS_DIR = Path(__file__).resolve().parents[1]


def load_run_module():
    spec = importlib.util.spec_from_file_location("unattended_run_agy_stall_test", SCRIPTS_DIR / "unattended-run.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class AgyStallNudgeTests(unittest.TestCase):
    def setUp(self):
        self.run = load_run_module()
        self.lib = self.run.lib
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / ".conclave").mkdir(parents=True, exist_ok=True)
        (self.root / "build").mkdir(parents=True, exist_ok=True)
        (self.root / "docs/phase-runs").mkdir(parents=True, exist_ok=True)
        self._init_git()

    def tearDown(self):
        self.tmp.cleanup()

    def _git(self, *args):
        done = subprocess.run(
            ["git", "-C", str(self.root), *args],
            capture_output=True, text=True, encoding="utf-8",
            timeout=30, creationflags=self.lib.windowless(),
        )
        self.assertEqual(done.returncode, 0, f"git {args} failed: {done.stderr}")
        return done.stdout.strip()

    def _init_git(self):
        self._git("init", "-b", "main")
        self._git("config", "user.name", "Test")
        self._git("config", "user.email", "test@example.com")
        (self.root / ".gitignore").write_text("build/\n", encoding="utf-8")
        (self.root / "work.txt").write_text("base\n", encoding="utf-8")
        (self.root / "prompt.md").write_text("go\n", encoding="utf-8")
        (self.root / "docs/phase-runs/2026-12-03-phase-0.md").write_text(
            "# Phase 0\n\n## Critical events\n\n- started\n\n## Lessons\n", encoding="utf-8")
        self._git("add", ".gitignore", "work.txt", "prompt.md", "docs/phase-runs/2026-12-03-phase-0.md")
        self._git("commit", "-m", "initial")
        self.head = self._git("rev-parse", "HEAD")

    def write_profile(self, *, agent="agy", model="gemini-4-neon-medium", effort="medium",
                      idle_minutes=45, stall_hours=6, stall_minutes=None, commit_profile=False):
        (self.root / "prompt.md").write_text("go\n", encoding="utf-8")
        profile = {
            "schema_version": 1,
            "name": "demo",
            "agent": agent,
            "model": model,
            "effort": effort,
            "prompt_file": "prompt.md",
            "branch": "main",
            "skip_permissions": False,
            "tools": [],
            "min_disk_gb": 1,
            "min_ram_gb": 1,
            "idle_minutes": idle_minutes,
            "stall_hours": stall_hours,
            "tick_seconds": 300,
            "preflight": [],
        }
        if stall_minutes is not None:
            profile["stall_minutes"] = stall_minutes
        (self.root / self.lib.PROFILE).write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
        if commit_profile:
            self._git("add", self.lib.PROFILE)
            self._git("commit", "-m", "profile")
            self.head = self._git("rev-parse", "HEAD")
        return profile

    def write_marker(self, *, session="tag-1", agent="agy", model="gemini-4-neon-medium"):
        marker = {
            "session": session,
            "agent_session": "conv-1",
            "tmux_session": "demo-run",
            "heartbeat_session": "demo-heartbeat",
            "agent": agent,
            "model": model,
            "writer": agent,
            "writer_model": model,
            "pgid": 4321,
            "started": "2026-12-03T08:00:00Z",
            "resumed": None,
            "start_commit": self.head,
            "run_started": "2026-12-03T08:00:00Z",
            "ship_limit": None,
            "tmux_socket": self.lib.tmux_socket_path(),
        }
        (self.root / self.run.MARKER).write_text(json.dumps(marker, indent=2) + "\n", encoding="utf-8")
        return marker

    def write_guard(self, *, launch_tag="tag-1", session_id="conv-1",
                    run_file="docs/phase-runs/2026-12-03-phase-0.md"):
        guard = {
            "launch_tag": launch_tag,
            "session_id": session_id,
            "phase": 0,
            "run_id": "run-1",
            "run_file": run_file,
        }
        (self.root / self.run.GUARD).write_text(json.dumps(guard, indent=2) + "\n", encoding="utf-8")
        return guard

    @staticmethod
    def _ok(stdout=""):
        return subprocess.CompletedProcess(["tmux"], 0, stdout=stdout, stderr="")

    @staticmethod
    def _fail(stderr="err"):
        return subprocess.CompletedProcess(["tmux"], 1, stdout="", stderr=stderr)

    def test_profile_stall_minutes_validation(self):
        # Absent is accepted (defaults to 8).
        self.write_profile()
        p = self.lib.load_profile(self.root)
        self.assertNotIn("stall_minutes", p)
        self.assertEqual(p.get("stall_minutes", self.lib.DEFAULT_STALL_MINUTES), 8)
        # Positive integer override accepted.
        self.write_profile(stall_minutes=5)
        self.assertEqual(self.lib.load_profile(self.root)["stall_minutes"], 5)
        # Rejected types / bounds.
        for bad in (0, -1, True, False, 1.5, "8"):
            with self.subTest(bad=bad):
                self.write_profile(stall_minutes=bad)
                with self.assertRaises(self.lib.ProfileError) as ctx:
                    self.lib.load_profile(self.root)
                self.assertIn("stall_minutes", str(ctx.exception))

    def test_silence_dirty_tree_bookkeeping_filter_and_one_nudge_per_stall_across_reload(self):
        self.write_profile(idle_minutes=45, stall_hours=6, commit_profile=True)
        self.write_marker()
        self.write_guard()

        # Bookkeeping-only diff in run_file must NOT count as dirty uncommitted agent work.
        run_path = self.root / "docs/phase-runs/2026-12-03-phase-0.md"
        run_path.write_text(
            run_path.read_text(encoding="utf-8").replace("- started\n", "- started\n- bookkeeping: note\n"),
            encoding="utf-8",
        )
        t0 = 1764750000
        with unittest.mock.patch.object(self.run, "tmux", return_value=self._ok(f"%1 0 {t0}")):
            clean_probe = self.run.agy_stall_state(
                self.root, "demo-run", t0 + 600, run_file_rel="docs/phase-runs/2026-12-03-phase-0.md"
            )
        self.assertEqual(clean_probe["silence_minutes"], 10.0)
        self.assertEqual(clean_probe["dirty_files"], [])

        # Real uncommitted change triggers dirty detection.
        (self.root / "work.txt").write_text("edited\n", encoding="utf-8")
        sends = []
        pane_activity = [t0]
        clients_out = ["1 0\n"]  # read-only watcher must NOT suppress nudge

        def fake_tmux(*args, **kwargs):
            if args[0] == "display-message":
                fmt = args[-1]
                if "#{pane_id}" in fmt:
                    return self._ok(f"%1 0 {pane_activity[0]}")
                return self._ok(str(pane_activity[0]))
            if args[0] == "list-clients":
                return self._ok(clients_out[0])
            if args[0] == "send-keys":
                sends.append(args)
                # Simulate prompt echo advancing window_activity by 1 second!
                pane_activity[0] = current_now[0] + 1
                return self._ok("")
            return self._ok("")

        current_now = [t0 + 9 * 60]  # 9m > default 8m
        out = io.StringIO()
        with (
            unittest.mock.patch.object(self.run, "tmux", side_effect=fake_tmux),
            unittest.mock.patch.object(self.run, "run_alive", return_value=True),
            unittest.mock.patch.object(self.run, "note_resumption"),
            unittest.mock.patch.object(self.lib, "launch_lock", contextlib.nullcontext),
        ):
            # Tick 1 via heartbeat(once=True): sends 1 nudge (-l + Enter) to verified pane %1.
            rc1 = self.run.heartbeat(self.root, once=True, clock=lambda: current_now[0], out=out)
            self.assertEqual(rc1, 0)
            self.assertEqual(len(sends), 2)
            self.assertEqual(sends[0][2], "%1")
            self.assertIn(self.run.AGY_STALL_PROMPT, sends[0])

            # Tick 2 after reload (even after prompt echo bumped activity by +1s and another 10m pass): ZERO new sends!
            current_now[0] += 10 * 60
            rc2 = self.run.heartbeat(self.root, once=True, clock=lambda: current_now[0], out=out)
            self.assertEqual(rc2, 0)
            self.assertEqual(len(sends), 2)

            # Real post-echo output arrives (> ECHO_WINDOW_SECONDS after activity_after), then goes silent 9m -> 2nd nudge!
            pane_activity[0] = current_now[0] + 60
            current_now[0] = pane_activity[0] + 9 * 60
            rc3 = self.run.heartbeat(self.root, once=True, clock=lambda: current_now[0], out=out)
            self.assertEqual(rc3, 0)
            self.assertEqual(len(sends), 4)

            # Verify run file has exactly 2 distinct bookkeeping stall-nudge entries and status reports 2 nudges.
            run_text = run_path.read_text(encoding="utf-8")
            self.assertEqual(run_text.count("- bookkeeping: agy stall nudge [episode="), 2)
            status_out = io.StringIO()
            self.run.status(self.root, out=status_out)
            self.assertIn("stall nudges: 2", status_out.getvalue())

    def test_dead_session_dead_pane_replacement_and_indeterminate_probe(self):
        self.write_profile()
        self.write_marker()
        self.write_guard()
        (self.root / "work.txt").write_text("dirty\n", encoding="utf-8")
        t0 = 1764750000

        # 1. Dead tmux session: zero agent launches, zero sends, run recorded as ended.
        sends = []
        with (
            unittest.mock.patch.object(self.run, "run_alive", return_value=False),
            unittest.mock.patch.object(self.run, "end_run_processes", return_value=[]),
            unittest.mock.patch.object(self.run, "_end_guard", return_value=self._ok("ended")),
            unittest.mock.patch.object(self.run, "tmux", side_effect=lambda *a, **kw: sends.append(a) or self._ok("")),
            unittest.mock.patch.object(self.run, "start", side_effect=AssertionError("must never launch agent")),
            unittest.mock.patch.object(self.lib, "launch_lock", contextlib.nullcontext),
        ):
            out = io.StringIO()
            rc = self.run.heartbeat(self.root, once=True, clock=lambda: t0 + 600, out=out)
            self.assertEqual(rc, self.run.FINISHED)
            self.assertFalse(any(a[0] == "send-keys" for a in sends))
            st = json.loads((self.root / self.run.HEARTBEAT_STATE).read_text(encoding="utf-8"))
            self.assertEqual(st["ended"]["reason"], "its session is gone")

        # 2. Dead pane inside a live tmux session: confirmed under lock, zero sends, recorded as ended.
        self.write_marker(session="tag-2")
        self.write_guard(launch_tag="tag-2")
        sends.clear()

        def dead_pane_tmux(*args, **kwargs):
            sends.append(args)
            if args[0] == "display-message":
                return self._ok(f"%9 1 {t0}")
            return self._ok("")

        with (
            unittest.mock.patch.object(self.run, "run_alive", return_value=True),
            unittest.mock.patch.object(self.run, "end_run_processes", return_value=[]),
            unittest.mock.patch.object(self.run, "_end_guard", return_value=self._ok("ended")),
            unittest.mock.patch.object(self.run, "tmux", side_effect=dead_pane_tmux),
            unittest.mock.patch.object(self.run, "start", side_effect=AssertionError("must never launch agent")),
            unittest.mock.patch.object(self.lib, "launch_lock", contextlib.nullcontext),
        ):
            out = io.StringIO()
            rc = self.run.heartbeat(self.root, once=True, clock=lambda: t0 + 600, out=out)
            self.assertEqual(rc, self.run.FINISHED)
            self.assertFalse(any(a[0] == "send-keys" for a in sends))
            st = json.loads((self.root / self.run.HEARTBEAT_STATE).read_text(encoding="utf-8"))
            self.assertEqual(st["ended"]["reason"], "its agent pane ended")

        # 3. Indeterminate tmux probe: zero sends, run NOT ended.
        self.write_marker(session="tag-3")
        sends.clear()
        with (
            unittest.mock.patch.object(self.run, "run_alive", return_value=True),
            unittest.mock.patch.object(self.run, "tmux", side_effect=lambda *a, **kw: sends.append(a) or self._fail("err")),
            unittest.mock.patch.object(self.lib, "launch_lock", contextlib.nullcontext),
        ):
            out = io.StringIO()
            rc = self.run.heartbeat(self.root, once=True, clock=lambda: t0 + 600, out=out)
            self.assertEqual(rc, 0)
            self.assertFalse(any(a[0] == "send-keys" for a in sends))
            self.assertTrue((self.root / self.run.MARKER).exists())

        # 4. Operator replaces run A with run B before locked send: ZERO keys sent to B.
        self.write_marker(session="tag-A")
        sends.clear()
        entered_lock = [False]

        @contextlib.contextmanager
        def swap_marker_on_lock(_root):
            if not entered_lock[0]:
                entered_lock[0] = True
                self.write_marker(session="tag-B")
            yield

        def live_tmux(*args, **kwargs):
            sends.append(args)
            if args[0] == "display-message":
                return self._ok(f"%5 0 {t0}")
            if args[0] == "list-clients":
                return self._ok("")
            return self._ok("")

        with (
            unittest.mock.patch.object(self.run, "run_alive", return_value=True),
            unittest.mock.patch.object(self.run, "tmux", side_effect=live_tmux),
            unittest.mock.patch.object(self.lib, "launch_lock", side_effect=swap_marker_on_lock),
        ):
            out = io.StringIO()
            state = self.run.read_state(self.root, "tag-A")
            self.run.tick(self.root, t0 + 600, state, out)
            self.assertFalse(any(a[0] == "send-keys" for a in sends))

    def test_partial_send_failed_persist_idempotent_log_and_unsafe_run_file(self):
        self.write_profile(stall_minutes=5, idle_minutes=20)
        self.write_marker()
        self.write_guard()
        (self.root / "work.txt").write_text("dirty\n", encoding="utf-8")
        t0 = 1764750000

        # 1. Failed pre-send persistence sends ZERO keys.
        sends = []

        def ok_tmux(*args, **kwargs):
            sends.append(args)
            if args[0] == "display-message":
                return self._ok(f"%2 0 {t0}")
            if args[0] == "list-clients":
                return self._ok("")
            return self._ok("")

        with (
            unittest.mock.patch.object(self.run, "run_alive", return_value=True),
            unittest.mock.patch.object(self.run, "tmux", side_effect=ok_tmux),
            unittest.mock.patch.object(self.lib, "write_atomic", side_effect=OSError("disk full")),
            unittest.mock.patch.object(self.lib, "launch_lock", contextlib.nullcontext),
        ):
            state = self.run.read_state(self.root, "tag-1")
            self.run.tick(self.root, t0 + 400, state, io.StringIO())
            self.assertFalse(any(a[0] == "send-keys" for a in sends))
            self.assertIn("could not persist stall claim", state["last_error"])

        # 2. Partial send (-l succeeds, Enter fails): NOT counted in stall_nudges, does NOT resend, reported in status.
        sends.clear()

        def partial_tmux(*args, **kwargs):
            sends.append(args)
            if args[0] == "display-message":
                return self._ok(f"%2 0 {t0}")
            if args[0] == "list-clients":
                return self._ok("")
            if args[0] == "send-keys" and args[-1] == "Enter":
                return self._fail("enter failed")
            return self._ok("")

        with (
            unittest.mock.patch.object(self.run, "run_alive", return_value=True),
            unittest.mock.patch.object(self.run, "tmux", side_effect=partial_tmux),
            unittest.mock.patch.object(self.lib, "launch_lock", contextlib.nullcontext),
        ):
            self.run.heartbeat(self.root, once=True, clock=lambda: t0 + 400, out=io.StringIO())
            self.assertEqual(len([a for a in sends if a[0] == "send-keys"]), 2)
            # Next tick does NOT resend!
            self.run.heartbeat(self.root, once=True, clock=lambda: t0 + 800, out=io.StringIO())
            self.assertEqual(len([a for a in sends if a[0] == "send-keys"]), 2)
            status_out = io.StringIO()
            self.run.status(self.root, out=status_out)
            self.assertIn("stall nudges: 0 (latest episode ", status_out.getvalue())
            self.assertIn(": partial)", status_out.getvalue())

        # 3. Idempotent run-file retry: if run_file append landed before state save, retry logs ZERO duplicates.
        ep = {"id": "ep-abc123", "at": "2026-12-03T08:10:00Z", "silence_minutes": 9.0,
              "dirty_files": ["work.txt"], "status": "delivered", "logged": False}
        ok1, err1 = self.run._append_run_file_nudge(self.root, self.run.read_marker(self.root)[0], ep)
        self.assertTrue(ok1, err1)
        ok2, err2 = self.run._append_run_file_nudge(self.root, self.run.read_marker(self.root)[0], ep)
        self.assertTrue(ok2, err2)
        run_text = (self.root / "docs/phase-runs/2026-12-03-phase-0.md").read_text(encoding="utf-8")
        self.assertEqual(run_text.count("[episode=ep-abc123]"), 1)

        # 4. Stale guard (different launch_tag and session_id) and escaping/symlinked run_file refuse without writing.
        self.write_guard(launch_tag="other-run", session_id="conv-other")
        ok_stale, err_stale = self.run._append_run_file_nudge(
            self.root, self.run.read_marker(self.root)[0], {**ep, "id": "ep-stale"}
        )
        self.assertFalse(ok_stale)
        self.assertIsNone(err_stale)
        self.write_guard(launch_tag="tag-1", run_file="../escape.md")
        ok_esc, err_esc = self.run._append_run_file_nudge(
            self.root, self.run.read_marker(self.root)[0], {**ep, "id": "ep-esc"}
        )
        self.assertFalse(ok_esc)
        self.assertIn("refusing unsafe run_file", err_esc)

    def test_threshold_precedence_attended_client_git_failure_and_non_agy_control(self):
        # 1. stall_minutes > idle_minutes on dirty agy tree: idle_minutes must NOT preempt stall_minutes!
        self.write_profile(stall_minutes=15, idle_minutes=5)
        self.write_marker()
        (self.root / "work.txt").write_text("dirty\n", encoding="utf-8")
        t0 = 1764750000
        sends = []

        def make_tmux(clients_str=""):
            def _fn(*args, **kwargs):
                if args[0] == "display-message":
                    return self._ok(f"%3 0 {t0}" if "#{pane_id}" in args[-1] else str(t0))
                if args[0] == "list-clients":
                    return self._ok(clients_str)
                if args[0] == "send-keys":
                    sends.append(args)
                    return self._ok("")
                return self._ok("")
            return _fn

        with (
            unittest.mock.patch.object(self.run, "run_alive", return_value=True),
            unittest.mock.patch.object(self.run, "tmux", side_effect=make_tmux()),
            unittest.mock.patch.object(self.run, "note_resumption"),
            unittest.mock.patch.object(self.lib, "launch_lock", contextlib.nullcontext),
        ):
            # At 10m (> idle_minutes=5, < stall_minutes=15): ZERO sends!
            state = self.run.read_state(self.root, "tag-1")
            self.run.tick(self.root, t0 + 10 * 60, state, io.StringIO())
            self.assertEqual(sends, [])
            # At 16m (>= stall_minutes=15): sends AGY_STALL_PROMPT!
            self.run.tick(self.root, t0 + 16 * 60, state, io.StringIO())
            self.assertEqual(len(sends), 2)
            self.assertIn(self.run.AGY_STALL_PROMPT, sends[0])

        # 2. Attended writable client suppresses stall nudge.
        sends.clear()
        with (
            unittest.mock.patch.object(self.run, "run_alive", return_value=True),
            unittest.mock.patch.object(self.run, "tmux", side_effect=make_tmux(f"0 {t0 + 15 * 60}\n")),
            unittest.mock.patch.object(self.lib, "launch_lock", contextlib.nullcontext),
        ):
            state = self.run.read_state(self.root, "tag-1")
            self.run.tick(self.root, t0 + 16 * 60, state, io.StringIO())
            self.assertEqual(sends, [])

        # 3. Git status failure produces zero sends and sets last_error.
        sends.clear()
        with (
            unittest.mock.patch.object(self.run, "run_alive", return_value=True),
            unittest.mock.patch.object(self.run, "tmux", side_effect=make_tmux()),
            unittest.mock.patch.object(self.run, "_git_non_bookkeeping_dirty", return_value=([], None, "git failed")),
            unittest.mock.patch.object(self.lib, "launch_lock", contextlib.nullcontext),
        ):
            state = self.run.read_state(self.root, "tag-1")
            self.run.tick(self.root, t0 + 60 * 60, state, io.StringIO())
            self.assertEqual(sends, [])
            self.assertEqual(state["last_error"], "git failed")

        # 4. Non-agy writer (claude) uses ordinary idle_minutes NUDGE_PROMPT (unchanged).
        self.write_profile(agent="claude", model="claude-opus-4-6", effort="medium", stall_minutes=15, idle_minutes=5)
        self.write_marker(session="tag-c", agent="claude", model="claude-opus-4-6")
        sends.clear()
        with (
            unittest.mock.patch.object(self.run, "run_alive", return_value=True),
            unittest.mock.patch.object(self.run, "tmux", side_effect=make_tmux()),
            unittest.mock.patch.object(self.run, "note_resumption"),
            unittest.mock.patch.object(self.lib, "launch_lock", contextlib.nullcontext),
        ):
            state = self.run.read_state(self.root, "tag-c")
            self.run.tick(self.root, t0 + 6 * 60, state, io.StringIO())
            self.assertEqual(len(sends), 2)
            self.assertIn(self.run.NUDGE_PROMPT, sends[0])


if __name__ == "__main__":
    unittest.main()
