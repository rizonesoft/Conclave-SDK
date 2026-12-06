"""Tests for plugins/agy/powertools/hooks/design_watch.py: a fake judge and a fake dispatcher, no reviewer runs."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

SDK_ROOT = Path(__file__).resolve().parents[1]
OVERLAY_ROOT = SDK_ROOT / ".private"
HOOKS = OVERLAY_ROOT / "plugins" / "agy" / "powertools" / "hooks"


def _assert_contained(target: Path) -> None:
    real_root = os.path.realpath(str(SDK_ROOT))
    real_target = os.path.realpath(str(target))
    if os.path.commonpath([real_root, real_target]) != real_root:
        raise AssertionError(f"{target} escapes repository root {SDK_ROOT}")


def _load(name, path):
    _assert_contained(path)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


watch = None


def setUpModule() -> None:
    global watch
    if not OVERLAY_ROOT.exists() and not OVERLAY_ROOT.is_symlink():
        raise unittest.SkipTest("private overlay not present")
    _assert_contained(OVERLAY_ROOT)
    _assert_contained(HOOKS)
    script = HOOKS / "design_watch.py"
    if not script.is_file():
        raise AssertionError(f"incomplete private overlay: missing {script}")
    watch = _load("design_watch_under_test", script)

DESIGN = "# Plan: replace run-all.sh with run_all.py for section 74\n\nA bounded job pool, a thin wrapper, tests."
FIX_PLAN = "Fix all 4 Codex Round 27 findings in run-all.sh, verify, commit."
TODO = "todo/00-infrastructure/TODO-08-automation-hardening.md"
FAKE_JUDGE = textwrap.dedent("""
    import json, os, sys
    request = json.loads(sys.stdin.read())
    with open(os.environ["FAKE_JUDGE_LOG"], "a", encoding="utf-8") as log:
        log.write(json.dumps(request) + "\\n")
    answer = os.environ.get("FAKE_JUDGE_ANSWER")
    if not answer or os.environ.get("FAKE_JUDGE_EXIT"):
        print(answer or "")
        sys.stderr.write("judge: refused\\n")
        sys.exit(int(os.environ.get("FAKE_JUDGE_EXIT") or 1))
    print(answer)
""")


def git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


class DesignWatchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.repo = root / "OS"
        (self.repo / "todo" / "00-infrastructure").mkdir(parents=True)
        (self.repo / TODO).write_text("# TODO-08\n\n## 73. Something else\n\n## 74. Four-lane workflow and parallel "
                                      "test runner\n\nBody.\n", encoding="utf-8")
        (self.repo / "scripts").mkdir()
        (self.repo / "scripts" / "codex-dispatch.sh").write_text("#!/bin/sh\n", encoding="utf-8")
        (self.repo / ".conclave").mkdir()
        (self.repo / ".conclave" / "reviewers.toml").write_text("schema_version = 1\n", encoding="utf-8")
        git(self.repo, "init", "-q")
        self.base = root / "hookdata"
        self.brain = root / "brain" / "conv-1"
        self.brain.mkdir(parents=True)
        fake = root / "fake_judge.py"
        fake.write_text(FAKE_JUDGE, encoding="utf-8")
        self.judge = str(fake)
        self.judge_log = root / "judge.log"
        os.environ["FAKE_JUDGE_LOG"] = str(self.judge_log)
        self.addCleanup(os.environ.pop, "FAKE_JUDGE_LOG", None)
        self.addCleanup(os.environ.pop, "FAKE_JUDGE_ANSWER", None)
        self.ledger = root / "design-dispatches.jsonl"
        self.launched = []
        self.state = {}
        self.dispatch_rc = 0

    def event(self, tool="edit_file", args=None, name="PostToolUse", **extra):
        data = {"hookEventName": name, "conversationId": "conv-1", "artifactDirectoryPath": str(self.brain),
                "toolCall": {"name": tool, "args": args or {}}}
        data.update(extra)
        return watch.observe(data, self.state, str(self.repo), self.base, self.judge, launch=self.launched.append,
                             roots=[Path(self.tmp.name)])

    def answer(self, is_design=True, todo=TODO, section=74):
        os.environ["FAKE_JUDGE_ANSWER"] = json.dumps({"is_design": is_design, "todo": todo, "section": section,
                                                      "reason": "test"})

    def fake_run(self, transcript_text="[codex] Turn completed.\n# Codex Adversarial Review\n- [high] P2: x\n"
                                       "- HIGHEST: P2\nTurn completed (rc=0)\n"):
        calls = []
        real = watch.run_bounded

        def run(argv, cwd, env, stdin_text, timeout):
            if argv[:2] == [sys.executable, self.judge]:
                return real(argv, cwd, env, stdin_text, 60)
            calls.append({"argv": argv, "env_sha": env.get("CONCLAVE_DESIGN_SHA256"), "cwd": cwd})
            if argv[:2] == ["git", "rev-parse"]:
                return 0, "a" * 40 + "\n", ""
            if "scripts/review-prompt.py" in argv:
                if "--governing" in argv:
                    Path(argv[argv.index("--out") + 1]).write_text("# plan prompt\n", encoding="utf-8")
                    return 0, "", ""
                return 2, "", "review-prompt.py: give --governing"
            if "scripts/review-dispatch.py" in argv:
                record = Path(cwd, argv[argv.index("--record") + 1])
                record.parent.mkdir(parents=True, exist_ok=True)
                with open(record, "a", encoding="utf-8") as handle:
                    handle.write("\n## Plan review: astra\n\n- [high] P2: new finding\n")
                return self.dispatch_rc, "", ""
            log = Path(cwd) / ".claude" / "overnight" / "reviews" / "x-plan-direct.out"
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text(transcript_text, encoding="utf-8")
            return 0, "", "[codex-dispatch] transcript: .claude/overnight/reviews/x-plan-direct.out\n"
        return run, calls

    def run_jobs(self, run):
        records = []
        for path in self.launched:
            job = json.loads(Path(path).read_text(encoding="utf-8"))
            records.append(watch.run_job(job, run=run, ledger=self.ledger, roots=[Path(self.tmp.name)]))
        return records

    # ---- the script part ----

    def test_a_submitted_plan_starts_one_job_and_an_unchanged_plan_none(self):
        jobs = self.event(tool="exit_plan_mode", args={"plan": DESIGN})
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["sha256"], watch.sha256(DESIGN))
        self.assertEqual(jobs[0]["route"], "codex-dispatch")
        self.assertEqual(self.event(tool="exit_plan_mode", args={"plan": DESIGN}), [])
        for tool in ("edit_file", "write_file", "run_command"):
            self.assertEqual(self.event(tool=tool, args={"Path": str(self.repo / "x.py")}), [])
        self.assertEqual(self.event(name="PreInvocation"), [])
        self.assertEqual(len(self.launched), 1)

    def test_the_plan_artifact_fires_when_new_or_changed_only(self):
        self.assertEqual(self.event(), [])
        (self.brain / "implementation_plan.md").write_text(DESIGN, encoding="utf-8")
        self.assertEqual(len(self.event(name="Stop")), 1)
        for name in ("PostToolUse", "PreInvocation", "Stop"):
            self.assertEqual(self.event(name=name), [])
        (self.brain / "implementation_plan.md").write_text(DESIGN + "\nRevised: a child subreaper.", encoding="utf-8")
        self.assertEqual(len(self.event()), 1)
        self.assertEqual(len(self.launched), 2)

    def test_a_failed_plan_tool_call_is_not_a_design(self):
        self.assertEqual(self.event(tool="exit_plan_mode", args={"plan": DESIGN}, error="rejected"), [])

    def test_a_repository_without_a_reviewer_pin_is_left_alone(self):
        (self.repo / ".conclave" / "reviewers.toml").unlink()
        self.assertEqual(self.event(tool="exit_plan_mode", args={"plan": DESIGN}), [])
        self.assertEqual(self.launched, [])
        self.assertFalse(self.judge_log.exists())
        self.assertEqual(self.event(tool="exit_plan_mode", args={"plan": DESIGN}), [])

    def test_outside_a_repository_nothing_starts(self):
        data = {"hookEventName": "PostToolUse", "conversationId": "c", "artifactDirectoryPath": str(self.brain),
                "toolCall": {"name": "exit_plan_mode", "args": {"plan": DESIGN}}}
        outside = Path(self.tmp.name) / "plain"
        outside.mkdir()
        self.assertEqual(watch.observe(data, {}, str(outside), self.base, self.judge, self.launched.append,
                                       roots=[Path(self.tmp.name)]), [])

    # ---- the judge part and the action ----

    def test_a_design_is_dispatched_as_a_plan_pass_with_its_hash_and_findings_reach_the_inbox(self):
        self.answer()
        self.event(tool="exit_plan_mode", args={"plan": DESIGN})
        run, calls = self.fake_run()
        record = self.run_jobs(run)[0]
        sha = watch.sha256(DESIGN)
        self.assertEqual(len(calls), 1)
        argv = calls[0]["argv"]
        self.assertEqual(argv[:2], ["bash", "scripts/codex-dispatch.sh"])
        self.assertTrue(argv[2].startswith("[review-kind: plan] %s section 74 " % TODO))
        self.assertIn("Design sha256: %s" % sha, argv[2])
        self.assertNotIn(DESIGN, argv[2])  # the design travels in a file, never in argv
        design_path = self.base / "designs" / ("%s.md" % sha)
        self.assertIn(design_path.as_posix(), argv[2])
        self.assertEqual(design_path.read_text(encoding="utf-8"), DESIGN)
        if os.name != "nt":
            self.assertEqual(design_path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(calls[0]["env_sha"], sha)
        self.assertEqual(record["design_sha256"], sha)
        ledger = [json.loads(line) for line in self.ledger.read_text(encoding="utf-8").splitlines()]
        self.assertEqual((ledger[0]["design_sha256"], ledger[0]["section"], ledger[0]["rc"]), (sha, 74, 0))
        # The row names the clone by its git common directory, which outlives the worktree that wrote it.
        self.assertEqual(ledger[0]["repo_common_dir"], str((self.repo / ".git").resolve()))
        messages = watch.drain_inbox(self.base, "conv-1")
        self.assertEqual(len(messages), 1)
        self.assertIn("plan pass for %s section 74" % TODO, messages[0])
        self.assertIn("[high] P2: x", messages[0])
        self.assertEqual(watch.drain_inbox(self.base, "conv-1"), [])
        request = json.loads(self.judge_log.read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(request["use"], "design-detect")
        self.assertIn("%s section 74: Four-lane" % TODO, request["evidence"][1]["text"])
        self.assertTrue(all(len(e["text"]) <= 8000 for e in request["evidence"]))

    def test_no_dispatch_when_the_judge_fails_refuses_or_says_no(self):
        cases = {"failed": None, "failed with an answer": "exit",
                 "not a design": dict(is_design=False, todo=None, section=None),
                 "unlisted section": dict(section=99), "unlisted todo": dict(todo="todo/other.md")}
        for label, answer in cases.items():
            with self.subTest(label):
                self.setUp()
                os.environ.pop("FAKE_JUDGE_EXIT", None)
                os.environ.pop("FAKE_JUDGE_ANSWER", None)
                if answer == "exit":
                    self.answer()
                    os.environ["FAKE_JUDGE_EXIT"] = "1"
                    self.addCleanup(os.environ.pop, "FAKE_JUDGE_EXIT", None)
                elif answer is not None:
                    self.answer(**answer)
                self.event(tool="exit_plan_mode", args={"plan": DESIGN})
                run, calls = self.fake_run()
                self.assertEqual(self.run_jobs(run), [None])
                self.assertEqual(calls, [])
                self.assertFalse(self.ledger.exists())
                self.assertEqual(watch.drain_inbox(self.base, "conv-1"), [])

    def test_nothing_the_judge_wrote_reaches_the_worker_log(self):
        import contextlib
        import io
        for answer in (dict(todo="SYNTHETIC_MARKER", section=1), dict(is_design=False, todo=None, section=None)):
            with self.subTest(answer=answer):
                self.setUp()
                os.environ["FAKE_JUDGE_ANSWER"] = json.dumps({"is_design": answer.get("is_design", True),
                                                              "todo": answer["todo"], "section": answer["section"],
                                                              "reason": "SYNTHETIC_REASON"})
                self.event(tool="exit_plan_mode", args={"plan": DESIGN})
                run, _ = self.fake_run()
                log = io.StringIO()
                with contextlib.redirect_stdout(log):
                    self.run_jobs(run)
                self.assertNotIn("SYNTHETIC_MARKER", log.getvalue())
                self.assertNotIn("SYNTHETIC_REASON", log.getvalue())

    def test_the_judges_switch_notice_reaches_the_session(self):
        self.answer()
        os.environ["FAKE_JUDGE_EXIT"] = "3"
        self.addCleanup(os.environ.pop, "FAKE_JUDGE_EXIT", None)
        self.event(tool="exit_plan_mode", args={"plan": DESIGN})
        run, calls = self.fake_run()
        self.run_jobs(run)
        messages = watch.drain_inbox(self.base, "conv-1")
        self.assertTrue(any("subscription fallback" in m for m in messages))
        self.assertTrue(calls)

    def test_a_stale_pending_claim_is_taken_over_and_a_launched_one_is_not(self):
        claim = self.base / "design-claims" / "c-x"
        claim.parent.mkdir(parents=True)
        claim.write_text("pending then", encoding="utf-8")
        old = __import__("time").time() - 3600
        os.utime(claim, (old, old))
        self.assertEqual(watch._claim(claim), "claimed")
        claim.write_text("launched now", encoding="utf-8")
        os.utime(claim, (old, old))
        self.assertEqual(watch._claim(claim), "launched")
        fresh = self.base / "design-claims" / "c-y"
        fresh.write_text("pending now", encoding="utf-8")
        self.assertEqual(watch._claim(fresh), "busy")

    def test_a_long_plan_is_sent_as_an_excerpt(self):
        self.answer(is_design=False, todo=None, section=None)
        self.event(tool="exit_plan_mode", args={"plan": DESIGN + "x" * 20000})
        run, _ = self.fake_run()
        self.run_jobs(run)
        request = json.loads(self.judge_log.read_text(encoding="utf-8").splitlines()[0])
        self.assertLessEqual(len(request["evidence"][0]["text"]), 8000)

    def test_the_conclave_route_runs_review_prompt_then_review_dispatch(self):
        (self.repo / "scripts" / "codex-dispatch.sh").unlink()
        for name in ("review-dispatch.py", "review-prompt.py"):
            (self.repo / "scripts" / name).write_text("", encoding="utf-8")
        todo = "todo/06-global/TODO-03-sync.md"
        (self.repo / "todo" / "06-global").mkdir()
        (self.repo / todo).write_text("## 1. Mechanics judge\n", encoding="utf-8")
        self.answer(todo=todo, section=1)
        jobs = self.event(tool="exit_plan_mode", args={"plan": DESIGN})
        self.assertEqual(jobs[0]["route"], "review-dispatch")
        run, calls = self.fake_run()
        record = self.run_jobs(run)[0]
        prompt_call = next(c["argv"] for c in calls if "scripts/review-prompt.py" in c["argv"])
        dispatch_call = next(c["argv"] for c in calls if "scripts/review-dispatch.py" in c["argv"])
        self.assertEqual(prompt_call[prompt_call.index("--ref") + 1], "D06 T03 §1")
        self.assertEqual(dispatch_call[dispatch_call.index("--writer") + 1], "agy")
        self.assertEqual(dispatch_call[dispatch_call.index("--kind") + 1], "plan")
        self.assertEqual(dispatch_call[dispatch_call.index("--record") + 1], "docs/reviews/06-global/D06-T03-s1.md")
        self.assertEqual(record["transcript"], "docs/reviews/06-global/D06-T03-s1.md")
        self.assertEqual(prompt_call[prompt_call.index("--governing") + 1],
                         (self.base / "designs" / ("%s.md" % watch.sha256(DESIGN))).as_posix())
        self.assertIn("new finding", watch.drain_inbox(self.base, "conv-1")[0])

    def test_a_failed_conclave_dispatch_never_delivers_an_earlier_review(self):
        (self.repo / "scripts" / "codex-dispatch.sh").unlink()
        for name in ("review-dispatch.py", "review-prompt.py"):
            (self.repo / "scripts" / name).write_text("", encoding="utf-8")
        todo = "todo/06-global/TODO-03-sync.md"
        (self.repo / "todo" / "06-global").mkdir()
        (self.repo / todo).write_text("## 1. Mechanics judge\n", encoding="utf-8")
        old = self.repo / "docs" / "reviews" / "06-global" / "D06-T03-s1.md"
        old.parent.mkdir(parents=True)
        old.write_text("## Round 1: astra\n\n- [high] P1: an old finding\n", encoding="utf-8")
        self.answer(todo=todo, section=1)
        self.event(tool="exit_plan_mode", args={"plan": DESIGN})
        self.dispatch_rc = 2
        run, _ = self.fake_run()
        self.run_jobs(run)
        message = watch.drain_inbox(self.base, "conv-1")[0]
        self.assertIn("did not complete (exit 2;", message)
        self.assertNotIn("old finding", message)
        self.assertNotIn("new finding", message)

    def test_a_revised_design_after_a_conclave_plan_review_is_not_sent_again(self):
        (self.repo / "scripts" / "codex-dispatch.sh").unlink()
        for name in ("review-dispatch.py", "review-prompt.py"):
            (self.repo / "scripts" / name).write_text("", encoding="utf-8")
        todo = "todo/06-global/TODO-03-sync.md"
        (self.repo / "todo" / "06-global").mkdir()
        (self.repo / todo).write_text("## 1. Mechanics judge\n", encoding="utf-8")
        done = self.repo / "docs" / "reviews" / "06-global" / "D06-T03-s1.md"
        done.parent.mkdir(parents=True)
        done.write_text("## Plan review: astra\n\n- none\n", encoding="utf-8")
        self.answer(todo=todo, section=1)
        self.event(tool="exit_plan_mode", args={"plan": DESIGN})
        run, calls = self.fake_run()
        self.run_jobs(run)
        self.assertFalse([c for c in calls if "scripts/review-dispatch.py" in c["argv"]])
        self.assertIn("already has its plan review", watch.drain_inbox(self.base, "conv-1")[0])

    def test_a_plan_review_that_returned_none_is_retried(self):
        (self.repo / "scripts" / "codex-dispatch.sh").unlink()
        for name in ("review-dispatch.py", "review-prompt.py"):
            (self.repo / "scripts" / name).write_text("", encoding="utf-8")
        todo = "todo/06-global/TODO-03-sync.md"
        (self.repo / "todo" / "06-global").mkdir()
        (self.repo / todo).write_text("## 1. Mechanics judge\n", encoding="utf-8")
        none = self.repo / "docs" / "reviews" / "06-global" / "D06-T03-s1.md"
        none.parent.mkdir(parents=True)
        none.write_text("## Plan review: none\n\n- Skipped: timed out\n", encoding="utf-8")
        self.answer(todo=todo, section=1)
        self.event(tool="exit_plan_mode", args={"plan": DESIGN})
        run, calls = self.fake_run()
        self.run_jobs(run)
        self.assertTrue([c for c in calls if "scripts/review-dispatch.py" in c["argv"]])

    def test_a_failed_launch_of_an_artifact_design_is_retried(self):
        (self.brain / "implementation_plan.md").write_text(DESIGN, encoding="utf-8")

        def broken(path):
            raise OSError("no process")
        data = {"hookEventName": "PreInvocation", "conversationId": "conv-1", "artifactDirectoryPath": str(self.brain)}
        state = {}
        self.assertEqual(watch.observe(data, state, str(self.repo), self.base, self.judge, broken,
                                       roots=[Path(self.tmp.name)]), [])
        self.assertEqual(len(watch.observe(data, state, str(self.repo), self.base, self.judge,
                                           self.launched.append, roots=[Path(self.tmp.name)])), 1)

    def test_a_failed_first_launch_never_loses_the_second_design(self):
        (self.brain / "implementation_plan.md").write_text(DESIGN + " revision two", encoding="utf-8")
        calls = []

        def first_fails(path):
            calls.append(path)
            if len(calls) == 1:
                raise OSError("no process")
            self.launched.append(path)
        data = {"hookEventName": "PostToolUse", "conversationId": "conv-1", "artifactDirectoryPath": str(self.brain),
                "toolCall": {"name": "exit_plan_mode", "args": {"plan": DESIGN}}}
        state = {}
        self.assertEqual(len(watch.observe(data, state, str(self.repo), self.base, self.judge, first_fails,
                                           roots=[Path(self.tmp.name)])), 1)
        retry = watch.observe(data, state, str(self.repo), self.base, self.judge, self.launched.append,
                              roots=[Path(self.tmp.name)])
        self.assertEqual([j["sha256"] for j in retry], [watch.sha256(DESIGN)])

    def test_a_busy_claim_is_retried_through_observe_once_it_goes_stale(self):
        data = {"hookEventName": "PostToolUse", "conversationId": "conv-1", "artifactDirectoryPath": str(self.brain),
                "toolCall": {"name": "exit_plan_mode", "args": {"plan": DESIGN}}}
        claim = self.base / "design-claims" / ("conv-1-%s" % watch.sha256(DESIGN))
        claim.parent.mkdir(parents=True)
        claim.write_text("pending crashed", encoding="utf-8")
        state = {}
        self.assertEqual(watch.observe(data, state, str(self.repo), self.base, self.judge, self.launched.append,
                                       roots=[Path(self.tmp.name)]), [])
        self.assertNotIn(watch.sha256(DESIGN), state["design_seen"])
        old = __import__("time").time() - 3600
        os.utime(claim, (old, old))
        self.assertEqual(len(watch.observe(data, state, str(self.repo), self.base, self.judge,
                                           self.launched.append, roots=[Path(self.tmp.name)])), 1)

    # WORKAROUND: os.symlink needs SeCreateSymbolicLinkPrivilege, which Windows CI hosts lack; WSL and Linux CI run it.
    @unittest.skipIf(os.name == "nt", "creating a link needs a privilege Windows test hosts lack")
    def test_a_linked_plan_artifact_is_never_read(self):
        secret = Path(self.tmp.name) / "private.txt"
        secret.write_text("MARKER-PRIVATE", encoding="utf-8")
        os.symlink(secret, self.brain / "implementation_plan.md")
        self.assertEqual(self.event(name="PreInvocation"), [])
        self.assertEqual(self.launched, [])

    def test_a_section_sent_as_1_point_0_is_the_integer_section(self):
        os.environ["FAKE_JUDGE_ANSWER"] = json.dumps({"is_design": True, "todo": TODO, "section": 74.0,
                                                      "reason": ""})
        self.event(tool="exit_plan_mode", args={"plan": DESIGN})
        run, calls = self.fake_run()
        record = self.run_jobs(run)[0]
        self.assertEqual(record["section"], 74)
        self.assertTrue(calls[0]["argv"][2].startswith("[review-kind: plan] %s section 74 " % TODO))

    def test_a_transcript_path_with_spaces_still_yields_findings(self):
        self.answer()
        self.event(tool="exit_plan_mode", args={"plan": DESIGN})

        def spaced(argv, cwd, env, stdin_text, timeout):
            if argv[:2] == [sys.executable, self.judge]:
                return watch.run_bounded(argv, cwd, env, stdin_text, 60)
            log = Path(cwd) / "review dir" / "plan pass.out"
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text("[codex] Turn completed.\n# Codex Review\n- [high] P2: spaced finding\n"
                           "Turn completed (rc=0)\n", encoding="utf-8")
            return 0, "", "[codex-dispatch] transcript: review dir/plan pass.out\n"
        self.run_jobs(spaced)
        self.assertIn("spaced finding", watch.drain_inbox(self.base, "conv-1")[0])

    def test_two_takers_of_a_stale_claim_never_both_win(self):
        import threading
        claim = self.base / "design-claims" / "c-z"
        claim.parent.mkdir(parents=True)
        claim.write_text("pending crashed", encoding="utf-8")
        old = __import__("time").time() - 3600
        os.utime(claim, (old, old))
        results = []

        def take():
            try:
                results.append(watch._claim(claim))
            except Exception as exc:  # a crashed taker must fail the test, not vanish in its thread
                results.append(exc)
        threads = [threading.Thread(target=take) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        self.assertFalse(any(thread.is_alive() for thread in threads))
        self.assertEqual(len(results), 4)
        self.assertTrue(all(r in ("claimed", "busy", "launched") for r in results), results)
        self.assertEqual(results.count("claimed"), 1, results)

    def test_a_wrongly_typed_judge_answer_never_dispatches(self):
        os.environ["FAKE_JUDGE_ANSWER"] = json.dumps({"is_design": "false", "todo": TODO, "section": True,
                                                      "reason": ""})
        self.event(tool="exit_plan_mode", args={"plan": DESIGN})
        run, calls = self.fake_run()
        self.assertEqual(self.run_jobs(run), [None])
        self.assertEqual(calls, [])

    def test_a_failed_dispatch_puts_no_dispatcher_text_in_the_inbox(self):
        self.answer()
        self.event(tool="exit_plan_mode", args={"plan": DESIGN})
        run, _ = self.fake_run()

        def failing(argv, cwd, env, stdin_text, timeout):
            if argv[:2] == ["bash", "scripts/codex-dispatch.sh"]:
                return 2, "MARKER-OUT", "MARKER-ERR"
            return run(argv, cwd, env, stdin_text, timeout)
        self.run_jobs(failing)
        message = watch.drain_inbox(self.base, "conv-1")[0]
        self.assertNotIn("MARKER", message)

    def test_a_plan_that_came_only_with_exit_plan_mode_is_retried_on_the_next_real_event(self):
        def broken(path):
            raise OSError("no process")
        submit = {"hookEventName": "PostToolUse", "conversationId": "conv-1",
                  "artifactDirectoryPath": str(self.brain),
                  "toolCall": {"name": "exit_plan_mode", "args": {"plan": DESIGN}}}
        state = {}
        self.assertEqual(watch.observe(submit, state, str(self.repo), self.base, self.judge, broken,
                                       roots=[Path(self.tmp.name)]), [])
        nxt = {"hookEventName": "PreInvocation", "conversationId": "conv-1", "artifactDirectoryPath": str(self.brain)}
        retried = watch.observe(nxt, state, str(self.repo), self.base, self.judge, self.launched.append,
                                roots=[Path(self.tmp.name)])
        self.assertEqual([j["sha256"] for j in retried], [watch.sha256(DESIGN)])
        self.assertEqual(watch.observe(nxt, state, str(self.repo), self.base, self.judge, self.launched.append,
                                       roots=[Path(self.tmp.name)]), [])

    def test_a_queued_worker_never_judges_after_trust_is_withdrawn(self):
        self.answer()
        self.event(tool="exit_plan_mode", args={"plan": DESIGN})
        job = json.loads(Path(self.launched[0]).read_text(encoding="utf-8"))
        run, _ = self.fake_run()
        self.assertIsNone(watch.run_job(job, run=run, ledger=self.ledger, roots=[]))
        self.assertFalse(self.judge_log.exists())

    def test_template_placeholders_are_never_candidates(self):
        (self.repo / "todo" / "templates").mkdir()
        (self.repo / "todo" / "templates" / "TODO-template.md").write_text(
            "## 1. CHANGEME Single-Responsibility Section Title\n", encoding="utf-8")
        (self.repo / TODO).write_text((self.repo / TODO).read_text(encoding="utf-8")
                                      + "\n## 75. CHANGEME section\n", encoding="utf-8")
        names = [c[0] for c in watch.candidates(self.repo, "Design the section template")]
        self.assertNotIn("todo/templates/TODO-template.md", names)
        self.assertNotIn(75, [c[1] for c in watch.candidates(self.repo, "section 75")])

    def test_a_failed_launch_gives_the_claim_back(self):
        def broken(path):
            raise OSError("no process")
        data = {"hookEventName": "PostToolUse", "conversationId": "conv-1", "artifactDirectoryPath": str(self.brain),
                "toolCall": {"name": "exit_plan_mode", "args": {"plan": DESIGN}}}
        state = {}
        self.assertEqual(watch.observe(data, state, str(self.repo), self.base, self.judge, broken,
                                       roots=[Path(self.tmp.name)]), [])
        self.assertEqual(len(watch.observe(data, state, str(self.repo), self.base, self.judge,
                                           self.launched.append, roots=[Path(self.tmp.name)])), 1)

    def test_a_checkout_outside_the_trusted_roots_is_left_alone(self):
        data = {"hookEventName": "PostToolUse", "conversationId": "c", "artifactDirectoryPath": str(self.brain),
                "toolCall": {"name": "exit_plan_mode", "args": {"plan": DESIGN}}}
        elsewhere = Path(self.tmp.name) / "trusted-only-here"
        elsewhere.mkdir()
        self.assertEqual(watch.observe(data, {}, str(self.repo), self.base, self.judge, self.launched.append,
                                       roots=[elsewhere]), [])
        self.assertEqual(watch.observe(data, {}, str(self.repo), self.base, self.judge, self.launched.append,
                                       roots=[]), [])
        self.assertEqual(self.launched, [])

    def test_the_trust_file_parser_trusts_only_a_list_of_absolute_folders(self):
        home = Path(self.tmp.name) / "home"
        (home / ".conclave").mkdir(parents=True)
        saved = {k: os.environ.get(k) for k in ("HOME", "USERPROFILE")}
        os.environ["HOME"] = os.environ["USERPROFILE"] = str(home)

        def restore():
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        self.addCleanup(restore)
        trust = home / ".conclave" / "design-watch.json"
        drive_via_dotdot = (Path(self.tmp.name).anchor + "x" + "/..").replace(chr(92), "/")
        for bad in ('{"roots": "%s"}' % self.repo.as_posix(), '{"roots": ["relative/dir"]}', '{"roots": ["/"]}',
                    json.dumps({"roots": [drive_via_dotdot]}),
                    '{"roots": [3]}', "[]", "not json"):
            with self.subTest(bad=bad):
                trust.write_text(bad, encoding="utf-8")
                self.assertEqual(watch.trusted_roots(), [])
        trust.write_text(json.dumps({"roots": [self.tmp.name]}), encoding="utf-8")
        self.assertTrue(watch.is_trusted(self.repo, watch.trusted_roots()))
        self.assertFalse(watch.is_trusted(Path(self.tmp.name).parent, watch.trusted_roots()))

    def test_an_unresolved_root_still_trusts_its_checkouts(self):
        root = Path(self.tmp.name) / "OS" / ".."
        self.assertTrue(watch.is_trusted(self.repo, [root]))

    def test_two_overlapping_events_launch_a_design_once(self):
        other_state = {}
        data = {"hookEventName": "PostToolUse", "conversationId": "conv-1", "artifactDirectoryPath": str(self.brain),
                "toolCall": {"name": "exit_plan_mode", "args": {"plan": DESIGN}}}
        first = watch.observe(data, {}, str(self.repo), self.base, self.judge, self.launched.append,
                              roots=[Path(self.tmp.name)])
        second = watch.observe(data, other_state, str(self.repo), self.base, self.judge, self.launched.append,
                               roots=[Path(self.tmp.name)])
        self.assertEqual((len(first), len(second), len(self.launched)), (1, 0, 1))

    def test_a_long_design_reaches_the_reviewer_whole(self):
        long_plan = DESIGN + "x" * 70000 + " final verification step"
        self.answer()
        self.event(tool="exit_plan_mode", args={"plan": long_plan})
        run, _ = self.fake_run()
        self.run_jobs(run)
        written = (self.base / "designs" / ("%s.md" % watch.sha256(long_plan))).read_text(encoding="utf-8")
        self.assertEqual(watch.sha256(written), watch.sha256(long_plan))

    def test_an_unchanged_plan_file_is_not_reread(self):
        plan = self.brain / "implementation_plan.md"
        plan.write_text(DESIGN, encoding="utf-8")
        self.assertEqual(len(self.event(name="Stop")), 1)
        reads = []
        real = Path.read_text

        def counting(path_self, *args, **kwargs):
            if path_self == plan:
                reads.append(1)
            return real(path_self, *args, **kwargs)
        Path.read_text = counting
        self.addCleanup(setattr, Path, "read_text", real)
        for _ in range(5):
            self.event(name="PreInvocation")
        self.assertEqual(reads, [])
        self.assertIn("plan_stat", self.state)

    def test_one_event_carrying_the_same_plan_twice_starts_one_job(self):
        (self.brain / "implementation_plan.md").write_text(DESIGN, encoding="utf-8")
        self.assertEqual(len(self.event(tool="exit_plan_mode", args={"plan": DESIGN})), 1)
        self.assertEqual(len(self.launched), 1)

    def test_a_design_with_no_section_tells_the_writer(self):
        self.answer(todo=None, section=None)
        self.event(tool="exit_plan_mode", args={"plan": DESIGN})
        run, calls = self.fake_run()
        self.assertEqual(self.run_jobs(run), [None])
        self.assertEqual(calls, [])
        self.assertIn("names no roadmap section", watch.drain_inbox(self.base, "conv-1")[0])

    def test_candidates_put_a_section_the_plan_names_first(self):
        cands = watch.candidates(self.repo, "Work for section 74 only")
        self.assertEqual(cands[0][:2], (TODO, 74))

    def test_a_canonical_reference_survives_many_sections_with_its_number(self):
        for n in range(30):
            folder = self.repo / "todo" / ("%02d-area%d" % (n + 10, n))
            folder.mkdir()
            (folder / "TODO-01-x.md").write_text("## 1. Unrelated %d\n" % n, encoding="utf-8")
        target = "todo/07-launchers/TODO-02-login.md"
        (self.repo / "todo" / "07-launchers").mkdir()
        (self.repo / target).write_text("## 1. Dashboard login\n", encoding="utf-8")
        cands = watch.candidates(self.repo, "Implement D07 T02 §1")
        self.assertEqual(cands[0][:2], (target, 1))

    def test_a_worker_never_dispatches_after_trust_or_the_pin_is_withdrawn(self):
        self.answer()
        self.event(tool="exit_plan_mode", args={"plan": DESIGN})
        (self.repo / ".conclave" / "reviewers.toml").unlink()
        run, calls = self.fake_run()
        job = json.loads(Path(self.launched[0]).read_text(encoding="utf-8"))
        self.assertIsNone(watch.run_job(job, run=run, ledger=self.ledger, roots=[Path(self.tmp.name)]))
        self.assertEqual(calls, [])
        (self.repo / ".conclave" / "reviewers.toml").write_text("schema_version = 1\n", encoding="utf-8")
        self.assertIsNone(watch.run_job(job, run=run, ledger=self.ledger, roots=[]))
        self.assertEqual(calls, [])

    # ---- the hook wiring ----

    def test_powertools_hook_delivers_the_inbox_at_pre_invocation(self):
        os.environ["PLUGIN_DATA"] = str(self.base)
        self.addCleanup(os.environ.pop, "PLUGIN_DATA", None)
        hook = _load("powertools_hook_design_test", HOOKS / "powertools_hook.py")
        watch_in_hook = hook.design_watch
        watch_in_hook._append_line(watch_in_hook.inbox_path(hook._hook_base(), "conv-9"), {"message": "findings"})
        out = hook.dispatch({"hookEventName": "PreInvocation", "conversationId": "conv-9",
                             "artifactDirectoryPath": str(self.brain), "cwd": str(self.tmp.name)})
        texts = [s["systemMessage"]["systemMessage"] for s in out.get("injectSteps", [])]
        self.assertTrue(any("findings" in t for t in texts))
        self.assertTrue(hook._judge_path().endswith(os.path.join("global", "mechanics", "judge.py")))
        if (Path(__file__).resolve().parents[1] / ".private").is_dir():
            self.assertTrue(os.path.isfile(hook._judge_path()))
        # Prove .private/global/mechanics/judge.py resolution works even on public clones without .private/
        fake_sdk = Path(self.tmp.name) / "fake_sdk"
        fake_judge = fake_sdk / ".private" / "global" / "mechanics" / "judge.py"
        fake_judge.parent.mkdir(parents=True, exist_ok=True)
        fake_judge.write_text("# stub judge\n", encoding="utf-8")
        os.environ["CONCLAVE_AGY_SOURCE"] = str(fake_sdk / "plugins" / "agy")
        try:
            self.assertEqual(os.path.normpath(hook._judge_path()), os.path.normpath(str(fake_judge)))
            self.assertTrue(os.path.isfile(hook._judge_path()))
        finally:
            os.environ.pop("CONCLAVE_AGY_SOURCE", None)
        state = hook.load_state("conv-8")
        state["design_seen"] = ["x%d" % i for i in range(watch.SEEN_LIMIT)]
        hook.save_state("conv-8", state)
        state = hook.load_state("conv-8")
        hook._watch_design({"hookEventName": "PostToolUse", "conversationId": "conv-8", "cwd": self.tmp.name,
                            "toolCall": {"name": "exit_plan_mode", "args": {"plan": "A full list, then this."}}},
                           "conv-8", state)
        self.assertIn(watch.sha256("A full list, then this."), hook.load_state("conv-8")["design_seen"])

    def test_hooks_json_sends_plan_tools_to_the_hook(self):
        data = json.loads((HOOKS.parent / "hooks.json").read_text(encoding="utf-8"))
        matchers = [group["matcher"] for group in data["powertools-hooks"]["PostToolUse"]]
        self.assertTrue(any("exit_plan_mode" in m and "write_to_file" in m for m in matchers))


if __name__ == "__main__":
    unittest.main()
