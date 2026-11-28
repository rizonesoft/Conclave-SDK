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
HOOKS = SDK_ROOT / "plugins" / "agy" / "powertools" / "hooks"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


watch = _load("design_watch_under_test", HOOKS / "design_watch.py")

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

    def event(self, tool="edit_file", args=None, name="PostToolUse", **extra):
        data = {"hookEventName": name, "conversationId": "conv-1", "artifactDirectoryPath": str(self.brain),
                "toolCall": {"name": tool, "args": args or {}}}
        data.update(extra)
        return watch.observe(data, self.state, str(self.repo), self.base, self.judge, launch=self.launched.append)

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
            log = Path(cwd) / ".claude" / "overnight" / "reviews" / "x-plan-direct.out"
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text(transcript_text, encoding="utf-8")
            return 0, "", "[codex-dispatch] transcript: .claude/overnight/reviews/x-plan-direct.out\n"
        return run, calls

    def run_jobs(self, run):
        records = []
        for path in self.launched:
            job = json.loads(Path(path).read_text(encoding="utf-8"))
            records.append(watch.run_job(job, run=run, ledger=self.ledger))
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
        self.assertEqual(watch.observe(data, {}, str(outside), self.base, self.judge, self.launched.append), [])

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
        self.assertIn(DESIGN, argv[2])
        self.assertEqual(calls[0]["env_sha"], sha)
        self.assertEqual(record["design_sha256"], sha)
        ledger = [json.loads(line) for line in self.ledger.read_text(encoding="utf-8").splitlines()]
        self.assertEqual((ledger[0]["design_sha256"], ledger[0]["section"], ledger[0]["rc"]), (sha, 74, 0))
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

    def test_candidates_put_a_section_the_plan_names_first(self):
        cands = watch.candidates(self.repo, "Work for section 73 only")
        self.assertEqual(cands[0][:2], (TODO, 73))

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
        self.assertTrue(os.path.isfile(hook._judge_path()))

    def test_hooks_json_sends_plan_tools_to_the_hook(self):
        data = json.loads((HOOKS.parent / "hooks.json").read_text(encoding="utf-8"))
        matchers = [group["matcher"] for group in data["powertools-hooks"]["PostToolUse"]]
        self.assertTrue(any("exit_plan_mode" in m and "write_to_file" in m for m in matchers))


if __name__ == "__main__":
    unittest.main()
