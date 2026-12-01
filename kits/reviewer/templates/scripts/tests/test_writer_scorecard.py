"""Tests for kits/reviewer/templates/scripts/writer-scorecard.py."""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "writer-scorecard.py"


def _load_scorecard():
    spec = importlib.util.spec_from_file_location("writer_scorecard_under_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _tree_snapshot(root):
    snap = {}
    for p in sorted(Path(root).rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_symlink():
            snap[rel] = ("link", os.readlink(p))
        elif p.is_dir():
            snap[rel] = ("dir", "")
        elif p.is_file():
            snap[rel] = ("file", hashlib.sha256(p.read_bytes()).hexdigest())
    return snap


def _pass_block(heading, *, writer="claude", reviewer="astra", cli="codex", model="gpt-6.2-astra",
                run="2026-11-15T10:00:00Z", candidate="a" * 40, body="1. **P2.** Issue.\nLENS adversarial: findings\nHIGHEST: P2\nOVERALL: needs-attention",
                writer_model=None, tail=""):
    who = f"{reviewer} (`{model}` via `{cli}`)" if reviewer else "none"
    lines = [
        f"## {heading}: {who}",
        "",
        f"- Writer: {writer}",
    ]
    if writer_model:
        lines.append(f"- Writer model: {writer_model}")
    body_lines = body.splitlines()
    dig = hashlib.sha256("\n".join(line.rstrip() for line in body_lines).encode("utf-8")).hexdigest()[:16]
    lines.extend([
        f"- Run: {run}",
        f"- Candidate: {candidate}",
        "- Effort: medium",
        "- Lenses: adversarial",
        f"- Lines: {len(body_lines)}",
        f"- Digest: {dig}",
        "",
        body,
    ])
    if tail:
        lines.extend(["", tail])
    return "\n".join(lines) + "\n\n"


def _write(path, content):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")


class WriterScorecardTests(unittest.TestCase):
    def setUp(self):
        self.mod = _load_scorecard()

    def _run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", err):
            rc = self.mod.main(list(args))
        return rc, out.getvalue(), err.getvalue()

    def test_layout_receipts_audits_handoff_and_first_attempt_denominators(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "repo"
            # Non-default receipts layout.
            _write(repo / "todo" / "plan.json", json.dumps({"schema_version": 1, "layout": {"receipts": "custom/rev"}}))
            _write(repo / "todo" / "00-core" / "TODO-01-core.md",
                   "# TODO\n\n## 1. One\n\n> **Started:** 2026-11-15T08:00:00Z\n\n## 2. Two\n\n> **Started:** 2026-11-15T09:00:00Z\n")
            rev = repo / "custom" / "rev"
            # legacy-receipts.json and revoked receipt must be ignored as live receipts.
            _write(rev / "legacy-receipts.json", json.dumps({"schema_version": 1, "receipts": {}}))
            _write(rev / "d00-t01-s1.revoked-2026-11-14.json", json.dumps({"ref": "D00 T01 §1", "writer": "codex"}))
            _write(rev / "d00-t01-s1.json", json.dumps({
                "ref": "D00 T01 §1", "date": "2026-11-15", "writer": "agy",
                "completion": {"verdict": "reconciled", "filed": ["D00 T02 §1"]},
            }))

            # Section 1: Claude runs plan (P1) + failed attempt + round 1; Gemini (agy) runs clean plan retry,
            # completion (closed P1 + open P2 -> NOT completion P1 gap!), and 1 reconciliation (clean).
            chain1 = (
                "# Review findings\n\n"
                + _pass_block("Plan review", writer="claude", run="2026-11-15T09:00:00Z",
                              body="1. **P1.** Plan bug.\nLENS plan: findings\nHIGHEST: P1\nPLAN: gaps\nOVERALL: needs-attention")
                + _pass_block("Plan review", writer="claude", reviewer=None, run="2026-11-15T09:10:00Z",
                              body="No reviewer returned a plan review. This pass is not an approval.")
                + _pass_block("Round 1", writer="claude", run="2026-11-15T09:30:00Z",
                              body="1. **P1.** Round bug.\n2. **P2.** Minor.\nLENS adversarial: findings\nHIGHEST: P1\nOVERALL: needs-attention")
            )
            live = (
                "# Review findings\n\n"
                + _pass_block("Plan review", writer="agy", run="2026-11-15T10:00:00Z",
                              body="No issues.\nLENS plan: clean\nHIGHEST: none\nPLAN: complete\nOVERALL: approve")
                + _pass_block(
                    "Completion review", writer="agy", run="2026-11-15T10:30:00Z",
                    body="## Gap list\n\n1. **closed, P1.** Already fixed.\n2. **P2.** Real gap.\n   Class: gap-a\nLENS plan-delivery: findings\nHIGHEST: P2\nCOMPLETION: gaps",
                    tail="- Implemented: fixed gap in abc1234 at src/a.py:10; pytest passed.\n- Filed: D00 T02 §1 (gap A).\n- Filed: D00 T02 §1 (gap B).",
                )
                + _pass_block(
                    "Reconciliation review", writer="agy", run="2026-11-15T11:00:00Z",
                    body="1. **closed.** Fixed.\n   Class: gap-a\nLENS adversarial: clean\nHIGHEST: none\nRECONCILIATION: complete",
                )
            )
            _write(rev / "00-core" / "D00-T01-s1-chain1.md", chain1)
            _write(rev / "00-core" / "D00-T01-s1.md", live)

            # Standalone post-approval audit (heading says Round 1, must ONLY count in audit_passes, not round1!).
            _write(
                rev / "00-core" / "audit-d00-t01-s1.md",
                "# Audit\n\n" + _pass_block("Round 1", writer="agy", run="2026-11-15T12:00:00Z",
                                            body="1. **P1.** Audit finding.\nLENS adversarial: findings\nHIGHEST: P1\nOVERALL: needs-attention"),
            )

            # Section 2: Unstamped zero-cycle completed section by Claude.
            _write(
                rev / "00-core" / "D00-T01-s2.md",
                "# Review findings\n\n"
                + _pass_block("Completion review", writer="claude", run="2026-11-15T11:00:00Z",
                              body="Clean.\nLENS plan-delivery: clean\nHIGHEST: none\nCOMPLETION: complete"),
            )

            rc, out, err = self._run_cli("--repo", str(repo), "--reviewer-model", "gpt-6.2-astra", "--json")
            self.assertEqual(rc, 0, err)
            data = json.loads(out)
            cl = data["writers"]["claude"]
            gm = data["writers"]["gemini"]

            # Handoff attribution: Claude owns s2 (1 section, 0 stamped) + s1's plan & round 1; Gemini owns s1 (1 section, 1 stamped).
            self.assertEqual(cl["sections"], 1)
            self.assertEqual(cl["stamped_sections"], 0)
            self.assertEqual(cl["plan_passes"], 1)
            self.assertEqual(cl["first_try_plan_p1_share"], 1.0)
            self.assertEqual(cl["round1_passes"], 1)
            self.assertEqual(cl["round1_findings_per_pass"], 2.0)
            self.assertEqual(cl["round1_p1_share"], 1.0)
            self.assertEqual(cl["completion_first_time_pass_share"], 1.0)
            self.assertEqual(cl["gap_back_twice_known"], 1)
            self.assertEqual(cl["gap_back_twice_share"], 0.0)
            self.assertEqual(cl["median_hours"], 2.0)

            self.assertEqual(gm["sections"], 1)
            self.assertEqual(gm["stamped_sections"], 1)
            self.assertEqual(gm["plan_passes"], 1)
            self.assertIsNone(gm["first_try_plan_p1_share"])  # clean retry was NOT first try!
            self.assertEqual(gm["round1_passes"], 0)  # audit did NOT contaminate round1!
            self.assertEqual(gm["audit_passes"], 1)
            self.assertEqual(gm["audit_p1_share"], 1.0)
            self.assertEqual(gm["completion_p1_gap_share"], 0.0)  # closed P1 excluded!
            self.assertEqual(gm["completion_first_time_pass_share"], 0.0)
            self.assertEqual(gm["reconciliations"], 1)
            self.assertEqual(gm["fix_cycles_per_section"], 1.0)
            # Two - Filed: lines to D00 T02 §1 counted as 2; receipt completion.filed duplicate NOT double-counted!
            self.assertEqual(gm["filed_findings"], 2)
            self.assertEqual(gm["median_hours"], 3.0)  # 08:00Z -> 11:00Z
            self.assertEqual(data["untracked_measures"], ["tool_incidents", "commit_slips"])

    def test_gap_back_twice_evidence_combinations_and_filter_boundaries(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "repo"
            _write(repo / "todo" / "00-core" / "TODO-01-core.md",
                   "# TODO\n\n## 1. Distinct\n\n> **Started:** 2026-11-15T10:00:00Z\n\n"
                   "## 2. Twice\n\n> **Started:** 2026-11-15T12:00:00Z\n\n"
                   "## 3. Unknown\n\n> **Started:** 2026-11-15T14:00:00Z\n")
            rev = repo / "docs" / "reviews" / "00-core"

            # s1: two distinct gaps (gap-a closed, gap-b opened) -> gap_back_twice = False.
            # Also tests all evidence combinations (0, 1, bare test mention, all 3 two-of-three, and all 3).
            ev_tail = "\n".join([
                "- Implemented: cleaned up helper.",  # 0
                "- Implemented: mentioned recorder tests without outcome.",  # 0 (no result!)
                "- Implemented: fixed in abc1234.",  # commit only
                "- Implemented: fixed at src/a.py:12.",  # loc only
                "- Implemented: unittest passed.",  # check+result only
                "- Implemented: fixed in abc1234 at src/a.py:12.",  # commit+loc (2 of 3)
                "- Implemented: fixed in abc1234; unittest passed.",  # commit+check (2 of 3)
                "- Implemented: fixed at src/a.py:12; unittest passed.",  # loc+check (2 of 3)
                "- Implemented: fixed in abc1234 at src/a.py:12; unittest passed.",  # all 3!
            ])
            _write(
                rev / "D00-T01-s1.md",
                "# Review findings\n\n"
                + _pass_block("Completion review", writer="claude", run="2026-11-15T10:30:00Z",
                              body="## Gap list\n\n1. **P2.** A.\n   Class: gap-a\nLENS plan-delivery: findings\nHIGHEST: P2\nCOMPLETION: gaps",
                              tail=ev_tail)
                + _pass_block("Reconciliation review", writer="claude", run="2026-11-15T11:00:00Z",
                              body="1. **closed.** A.\n   Class: gap-a\n2. **open, P2.** B.\n   Class: gap-b\nLENS adversarial: findings\nHIGHEST: P2\nRECONCILIATION: gaps")
                + _pass_block("Reconciliation review", writer="claude", run="2026-11-15T11:30:00Z",
                              body="1. **closed.** B.\n   Class: gap-b\nLENS adversarial: clean\nHIGHEST: none\nRECONCILIATION: complete"),
            )

            # s2: same class `gap-x` open in completion + recon 1 + recon 2 -> gap_back_twice = True!
            # Also has a negative duration if Started > Run? No, Started 12:00Z -> Run 13:00Z (1.0h).
            _write(
                rev / "D00-T01-s2.md",
                "# Review findings\n\n"
                + _pass_block("Completion review", writer="claude", run="2026-11-15T12:15:00Z",
                              body="## Gap list\n\n1. **P2.** X.\n   Class: gap-x\nLENS plan-delivery: findings\nHIGHEST: P2\nCOMPLETION: gaps")
                + _pass_block("Reconciliation review", writer="claude", run="2026-11-15T12:30:00Z",
                              body="1. **open, P2.** X again.\n   Class: gap-x\nLENS adversarial: findings\nHIGHEST: P2\nRECONCILIATION: gaps")
                + _pass_block("Reconciliation review", writer="claude", run="2026-11-15T13:00:00Z",
                              body="1. **open, P2.** X third.\n   Class: gap-x\nLENS adversarial: findings\nHIGHEST: P2\nRECONCILIATION: gaps"),
            )

            # s3: 2 unlinked historical reconciliations (no class, no gap number) -> gap_back_twice = unknown!
            # Also has negative duration (Started 14:00Z, Run 13:30Z) -> excluded from duration_sample_size!
            _write(
                rev / "D00-T01-s3.md",
                "# Review findings\n\n"
                + _pass_block("Completion review", writer="claude", run="2026-11-15T13:10:00Z",
                              body="## Gap list\n\n1. **P2.** Old.\nLENS plan-delivery: findings\nHIGHEST: P2\nCOMPLETION: gaps")
                + _pass_block("Reconciliation review", writer="claude", run="2026-11-15T13:20:00Z",
                              body="1. **P2.** Still something.\nLENS adversarial: findings\nHIGHEST: P2\nRECONCILIATION: gaps")
                + _pass_block("Reconciliation review", writer="claude", run="2026-11-15T13:30:00Z",
                              body="1. **P2.** Another.\nLENS adversarial: findings\nHIGHEST: P2\nRECONCILIATION: gaps"),
            )

            rc, out, err = self._run_cli("--repo", str(repo), "--json")
            self.assertEqual(rc, 0, err)
            cl = json.loads(out)["writers"]["claude"]
            self.assertEqual(cl["sections"], 3)
            self.assertEqual(cl["reconciliations"], 6)
            self.assertEqual(cl["fix_cycles_per_section"], 2.0)
            # Off-by-one mutation check: reconciliations must be exact (6, not 5 or 7).
            self.assertNotEqual(cl["fix_cycles_per_section"], round(5 / 3, 4))
            self.assertEqual(cl["gap_back_twice_known"], 2)
            self.assertEqual(cl["gap_back_twice_unknown"], 1)
            self.assertEqual(cl["gap_back_twice_share"], 0.5)
            # Evidence: 9 lines -> 7 any, 1 all_three.
            self.assertEqual(cl["implemented_lines"], 9)
            self.assertEqual(cl["evidence_any_share"], round(7 / 9, 4))
            self.assertEqual(cl["evidence_all_three_share"], round(1 / 9, 4))
            # Duration: s1=1.5h, s2=1.0h, s3=-0.5h (excluded) -> sample_size=2, median=1.25h.
            self.assertEqual(cl["duration_sample_size"], 2)
            self.assertEqual(cl["median_hours"], 1.25)

            # Filter cutoff before s2's final pass (13:00Z): s2 is unfinished -> duration excluded!
            rc2, out2, _ = self._run_cli("--repo", str(repo), "--since", "2026-11-15T12:00:00Z",
                                         "--until", "2026-11-15T12:45:00Z", "--json")
            self.assertEqual(rc2, 0)
            cl2 = json.loads(out2)["writers"]["claude"]
            self.assertEqual(cl2["duration_sample_size"], 0)
            self.assertIsNone(cl2["median_hours"])

            # Zero-match filter returns empty writers (never 0.0 rates).
            rc3, out3, _ = self._run_cli("--repo", str(repo), "--reviewer-model", "nonexistent-model", "--json")
            self.assertEqual(rc3, 0)
            self.assertEqual(json.loads(out3)["writers"], {})

    def test_matched_pooling_same_day_cutoffs_duplicate_repo_and_table_parity(self):
        with tempfile.TemporaryDirectory() as td:
            # repo_ab: Claude + agy (Gemini) -> INCLUDED by --matched; has D00 T01 §1.
            repo_ab = Path(td) / "repo_ab"
            _write(repo_ab / "docs" / "reviews" / "00-core" / "D00-T01-s1.md",
                   "# Findings\n\n" + _pass_block("Completion review", writer="claude", run="2026-11-20T09:00:00Z",
                                                  body="Clean.\nLENS plan-delivery: clean\nHIGHEST: none\nCOMPLETION: complete"))
            _write(repo_ab / "docs" / "reviews" / "00-core" / "D00-T01-s2.md",
                   "# Findings\n\n" + _pass_block("Completion review", writer="agy", run="2026-11-20T15:00:00Z",
                                                  body="Clean.\nLENS plan-delivery: clean\nHIGHEST: none\nCOMPLETION: complete"))

            # repo_ab2: Claude + Gemini, ALSO has D00 T01 §1 (overlapping ref must NOT collide!).
            repo_ab2 = Path(td) / "repo_ab2"
            _write(repo_ab2 / "docs" / "reviews" / "00-core" / "D00-T01-s1.md",
                   "# Findings\n\n"
                   + _pass_block("Completion review", writer="claude", run="2026-11-20T10:00:00Z",
                                 body="## Gap list\n\n1. **P1.** Gap.\nLENS plan-delivery: findings\nHIGHEST: P1\nCOMPLETION: gaps")
                   + _pass_block("Reconciliation review", writer="claude", run="2026-11-20T11:00:00Z",
                                 body="Clean.\nLENS adversarial: clean\nHIGHEST: none\nRECONCILIATION: complete"))
            _write(repo_ab2 / "docs" / "reviews" / "00-core" / "D00-T01-s2.md",
                   "# Findings\n\n" + _pass_block("Completion review", writer="gemini", run="2026-11-20T16:00:00Z",
                                                  body="Clean.\nLENS plan-delivery: clean\nHIGHEST: none\nCOMPLETION: complete"))

            # repo_cc: Claude + Codex (NO Gemini) -> EXCLUDED by --matched!
            repo_cc = Path(td) / "repo_cc"
            _write(repo_cc / "docs" / "reviews" / "00-core" / "D00-T01-s1.md",
                   "# Findings\n\n" + _pass_block("Completion review", writer="claude", run="2026-11-20T10:00:00Z",
                                                  body="Clean.\nLENS plan-delivery: clean\nHIGHEST: none\nCOMPLETION: complete"))
            _write(repo_cc / "docs" / "reviews" / "00-core" / "D00-T01-s2.md",
                   "# Findings\n\n" + _pass_block("Completion review", writer="codex", run="2026-11-20T10:00:00Z",
                                                  body="Clean.\nLENS plan-delivery: clean\nHIGHEST: none\nCOMPLETION: complete"))

            # Duplicate --repo must not double-count.
            rc, out_json, err = self._run_cli(
                "--repo", str(repo_ab), "--repo", str(repo_ab), "--repo", str(repo_ab2), "--repo", str(repo_cc),
                "--matched", "--json",
            )
            self.assertEqual(rc, 0, err)
            data = json.loads(out_json)
            self.assertEqual(len(data["repos"]), 2)
            self.assertEqual(data["excluded_by_matched"], [str(repo_cc)])
            # Pooled Claude: 2 sections (D00 T01 §1 in repo_ab + D00 T01 §1 in repo_ab2), 1 recon -> 0.5 cycles, 50% P1.
            self.assertEqual(data["writers"]["claude"]["sections"], 2)
            self.assertEqual(data["writers"]["claude"]["fix_cycles_per_section"], 0.5)
            self.assertEqual(data["writers"]["claude"]["completion_p1_gap_share"], 0.5)
            self.assertEqual(data["writers"]["gemini"]["sections"], 2)

            # Table output matches JSON values.
            rc_t, out_table, _ = self._run_cli(
                "--repo", str(repo_ab), "--repo", str(repo_ab2), "--repo", str(repo_cc), "--matched"
            )
            self.assertEqual(rc_t, 0)
            self.assertIn("excluded by --matched: 1", out_table)
            self.assertIn("50.0%", out_table)

            # Same-day timestamp cutoff splits 09:00Z (before 12:00Z) from 15:00Z (after 12:00Z).
            rc_pre, out_pre, _ = self._run_cli("--repo", str(repo_ab), "--until", "2026-11-20T12:00:00Z", "--json")
            self.assertEqual(rc_pre, 0)
            pre_w = json.loads(out_pre)["writers"]
            self.assertIn("claude", pre_w)
            self.assertNotIn("gemini", pre_w)

            # Invalid date exits 2.
            rc_bad, _, err_bad = self._run_cli("--repo", str(repo_ab), "--since", "not-a-date")
            self.assertEqual(rc_bad, 2)
            self.assertIn("invalid date/timestamp", err_bad)

    def test_partial_errors_read_only_and_zero_writes(self):
        with tempfile.TemporaryDirectory() as td:
            good = Path(td) / "good"
            _write(good / "docs" / "reviews" / "d00-t01-s1.json", "{truncated json")
            _write(good / "docs" / "reviews" / "00-core" / "D00-T01-s1.md",
                   "# Findings\n\n" + _pass_block("Completion review", writer="claude", run="2026-11-20T10:00:00Z",
                                                  body="Clean.\nLENS plan-delivery: clean\nHIGHEST: none\nCOMPLETION: complete"))
            (good / "docs" / "reviews" / "00-core" / "D00-T01-s2.md").write_bytes(b"\xff\xfeinvalid-utf8")

            bad_layout = Path(td) / "bad_layout"
            _write(bad_layout / "todo" / "plan.json", json.dumps({"schema_version": 1, "layout": {"receipts": "../outside"}}))

            before_good = _tree_snapshot(good)
            before_bad = _tree_snapshot(bad_layout)

            # Run as a real subprocess with PYTHONDONTWRITEBYTECODE unset to prove script itself sets dont_write_bytecode.
            env = {k: v for k, v in os.environ.items() if k != "PYTHONDONTWRITEBYTECODE"}
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), "--repo", str(good), "--repo", str(bad_layout), "--json"],
                capture_output=True, text=True, encoding="utf-8", env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(proc.returncode, 2)
            data = json.loads(proc.stdout)
            # Surviving readable section from `good` is still reported!
            self.assertEqual(data["writers"]["claude"]["sections"], 1)
            self.assertGreaterEqual(len(data["refused"]), 3)
            self.assertIn("d00-t01-s1.json", proc.stderr)
            self.assertIn("D00-T01-s2.md", proc.stderr)
            self.assertIn("bad_layout", proc.stderr)
            # Both scanned trees are byte-identical after execution!
            self.assertEqual(_tree_snapshot(good), before_good)
            self.assertEqual(_tree_snapshot(bad_layout), before_bad)


if __name__ == "__main__":
    unittest.main()
