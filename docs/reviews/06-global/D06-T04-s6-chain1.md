# Review findings: D06 T04 §6 (Strip CR from Python output in pre-commit under Git Bash)

## Plan self-check:

1. Exact files to touch: `kits/todo/templates/scripts/hooks/pre-commit`, `scripts/hooks/pre-commit` (via `python forge.py self-sync`), and `tests/test_pre_commit_hook.py`. Verified all three exist in this checkout.
2. Exact symbols and capture sites verified by reading `kits/todo/templates/scripts/hooks/pre-commit` lines 1-545: `receipts` (line 100), `staged` (line 101), `plan` (line 103), `staged_plan` (line 104), `shell_pid` (line 139), `wt_name` (line 280), and `run_classified_plan` `for line in $plan_lines` reading `classify_commits` output (lines 474-484).
3. Shell portability verified: `kits/todo/templates/scripts/hooks/pre-commit` starts with `#!/bin/sh`, so bash-only `$'\r'` is invalid under `dash`; `cr=$(printf '\r')` followed by `${var%"$cr"}` is standard POSIX `sh` parameter expansion supported by `dash`, `bash`, and Git Bash.
4. Trailing-only semantics verified: `${var%"$cr"}` removes at most one trailing `\r` (the CR from a CRLF line terminator after `$(...)` strips `\n`) and leaves any interior `\r` untouched, unlike `tr -d '\r'`.
5. `self-sync` ownership verified: `scripts/hooks/pre-commit` is an installed copy of `kits/todo/templates/scripts/hooks/pre-commit`; `python forge.py self-sync` refreshes it and `tests.test_forge -k self_sync` enforces parity.
6. Test file verified: `tests/test_pre_commit_hook.py` contains `PreCommitHook` (using `Scratch`, `FILES`, `git`, `commit`, `configure`) and `PreCommitCommitRangeMode` (`--commit` / `--commit-range` tests).
7. Regression test plan for CRLF-terminated Python stdout: create a test in `PreCommitHook` that injects a wrapper `python3` on `PATH` (or wraps `todo-graph.py` output) emitting `\r\n` on `receipts` and `plan-path` (and `classify_commits` / `wt_name`), stages only a broken receipt in `docs/reviews/`, and proves `pre-commit` refuses the commit (and fails before the fix).
8. Regression test plan for interior CR preservation: create a test verifying that when Python prints a path containing an interior CR (e.g. `docs/rev\riews` with LF or CRLF termination), `pre-commit` preserves the interior CR in the path passed to `git diff` / checks instead of stripping it as `tr -d '\r'` would.
9. Commit-mode / range-mode coverage: stripping trailing CR on `shell_pid` (line 139), `wt_name` (line 280), and each `line` in `run_classified_plan` (line 475) ensures `--commit` and `--commit-range` modes also handle CRLF Python stdout cleanly without illegal `\r` characters in worktree/pid filenames or `p_plan`.
10. Test checkpoint commands verified: `python -B -m unittest -v tests.test_pre_commit_hook` and `python -B -m unittest tests.test_forge -k self_sync` both run directly in this repo on Windows and WSL.
11. Pre-commit hook and plan sync: `todo/06-global/TODO-04-findings-triage.md` edits require `python scripts/todo-graph.py plan --sync` before committing.
12. Threat model added to `D06 T04 §6` in `todo/06-global/TODO-04-findings-triage.md` covering CRLF pathspec bypass, `wt_name`/`p_plan` corruption, interior CR corruption by `tr -d '\r'`, and `dash` incompatibility of `$'\r'`.
13. No unrelated files or secrets touched; scope is strictly `kits/todo/templates/scripts/hooks/pre-commit`, its synced copy `scripts/hooks/pre-commit`, and `tests/test_pre_commit_hook.py`.

## Plan review: astra (`gpt-6.2-astra` via `codex`)

- Writer: agy
- Writer model: gemini-4-neon-medium
- Run: 2026-12-07T00:39:25Z
- Candidate: 5d7a4398279c8b1c1db6db86c64cba0cf2b2f629
- Effort: medium
- Lenses: plan, simplest
- Lines: 9
- Digest: b128728f4d73fd43

1. **P2.** The threat model and acceptance test require a configuration the product refuses. Section lines 196 and 203–204 require an interior CR in a configured receipts path to survive the hook. Path: a user sets `layout.receipts` in `todo/plan.json`. Evidence: traced `kits/todo/templates/scripts/lib/todo_graph.py:2745`, which requires every path component to match `LAYOUT_PART` before returning it to the hook. An escaped CR fails that check. Correct the threat model and cut the configured-path preservation test. Keep the single-suffix removal and exercise it with a valid path. If testing configuration containing a CR, the expected result is refusal.
2. **P1.** The staged-mode checkpoint can pass while a plan-only commit bypasses validation. Section lines 201–207 require CRLF coverage only for a receipt-only commit. Path: a user stages a stale generated plan at a configured location outside `todo/`, or stages evidence while the working-tree and index layouts differ. Evidence: traced `kits/todo/templates/scripts/hooks/pre-commit:100` through line 105. The hook passes four independently captured paths to one `git diff` and exits successfully on no match. With identical layouts, fixing either receipts capture masks a broken sibling, and neither receipts capture exercises the plan paths. Add CRLF cases that isolate the working-tree and index paths for receipts and for a relocated plan. Assert the expected graph, freshness, or unstaged-change diagnostic so an unrelated failure cannot satisfy the test.
3. **P2.** The checkpoint does not prove CRLF handling in `--commit` or `--commit-range`. Section lines 191 and 200 include the PID, worktree name and classifier records, but lines 204–207 require no CRLF regression for those consumers. Path: CI checks an individual commit or a pushed range using Git Bash and native Windows Python. Evidence: traced `kits/todo/templates/scripts/hooks/pre-commit:139`, `:280` and `:474`. These captures are downstream of the staged-mode exit, and the classifier loop consumes one parent-plan field per record. Add a CRLF historical-mode test that observes the worktree name and PID-file contents during validation, and a range with at least two classified commits that checks the parent-plan argument on both records. Checking only the final record would let whole-buffer trimming pass.

LENS plan: findings  
LENS simplest: findings  
HIGHEST: P1  
PLAN: gaps  
OVERALL: needs-attention
