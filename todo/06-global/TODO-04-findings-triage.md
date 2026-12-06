---
schema_version: 1
id: findings-triage
domain: 06-global
status: active
title: "TODO-04 -- Findings triage"
depends_on: ["private-overlay"]
---

# TODO-04 -- Findings triage

> **Goal:** Every entry in `todo/findings.md` is either scheduled in an open section, fixed with a test, or struck with its reason, so the plan holds all known work and nothing waits outside it.

> **Current state:** Measured 2026-11-21 at `3435bbf9`. `todo/findings.md` holds 16 open entries (lines starting `- ` without `~~`), mostly completion-review suggestions and defects noticed in passing, none of them owned by a section.

## Inputs

- `todo/findings.md` and the header rule it carries: strike an entry with its `DNN TNN §N` once scheduled via `add-todo`.
- The `add-todo` skill, which decides whether a finding becomes a new section or joins an open one.

## Outcome

- `grep -cE '^- [^~]' todo/findings.md` prints 0.
- Every struck entry names the section that owns it, the commit that fixed it, or why it was declined.

**Adjacency:** all=not-applicable (plan maintenance: no product records or user data)

**Adjacency rationale:** Triage moves known work into the plan; the work itself is built and reviewed in the sections it lands in.

## Implementation Order

| Order | Section | Deliverable | Depends On | Status |
| ----- | ------- | ----------- | ---------- | ------ |
| 1 | §1 | Every open finding scheduled, fixed or closed | -- | [ ] |

## 1. Every open finding scheduled, fixed or closed

> **Started:** 2026-12-06T16:36Z

`todo/findings.md` holds defects and suggestions noticed while building other sections. Unscheduled, they block nothing and are never built, so the plan is not complete while any stays open. This section settles the open findings on lines 7 to 27 (including `D00 T03 §15` finding #4 on line 24, `D00 T04 §1`..`§2` P3s on lines 25 to 26, and `D06 T03 §1` Reconciliation 9 P3 on line 27).

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Platforms: Windows 11 and Linux/WSL running Python 3.11+ (stdlib only) with Git 2.30+. Concurrent writers: `todo/findings.md`, `todo/06-global/TODO-04-findings-triage.md`, `kits/base/README.md`, and `tests/test_agy_agents.py` are tracked files edited in a single-writer session; `todo-graph.py plan --sync` writes `todo/implementation-plan.md` atomically. Hostile/special filesystem objects: all edited files are regular tracked files inside the repository with no external writes or symlink creation; the `git_path` snippet in `kits/base/README.md` uses `removesuffix(b"\n")` (stripping trailing `\r` only on `os.name == "nt"`) so POSIX checkout paths ending in CR/LF are not silently truncated. Input origin: findings on lines 7 to 27 of `todo/findings.md` (as of `3435bbf9`) are repository-internal defect notes verified against current tracked code and git history; later findings added on lines 28 to 35 are outside §1's stated line range and remain untouched for their own triage.

**Corrected 2026-12-06:** fact-checked every finding on lines 7 to 27 against today's repository: (a) already fixed in git: line 18 (`e636d968`, `c955f479` `_pgid_for_cleanup`), line 20a (`98af1c88` `_section_body_at_commit`), line 22 (`9d6cc5f4` `--url=` before `eval`), line 23 (`4b2d2ae8` `D07 T02 §3` `scripts/ticket-login.py`); (b) superseded by shipped/planned work: lines 7 (`D07 T01`, `D00 T04 §1`, `D00 T06 §2`), 8-9 (owner decision 2026-11-16 + `D00 T05 §8`, `D00 T06 §14`), 15 (`AGENTS.md` red-first repair rule); (c) declined with rationale: lines 12 (phase-only runs are attended), 13 (bare `doctor` stays non-spawning), 14 (upstream Codex Windows bug, plugin moved to `.private/` in `D06 T03 §7`), 24 (downstream repo grooming), 26 (historical process note on stamped `D00 T04 §2`), 27 (low-probability disk-full + concurrent-append race already guarded by `st_size` check); (d) fixed directly in §1 with regression test: line 25 (`kits/base/README.md:96,147` `removesuffix(b"\n")` and `tests/test_agy_agents.py:1537` pinned `RECOVERY_REF`); (e) scheduled as new single-responsibility Phase 10 sections in this file (`D06 T04 §2`..`§7`): line 17 (`§2` WordPress PHPCS hook doctor row), line 16 (`§3` WordPress code deploy helper), line 19 (`§4` `_unstamp_adopted` containment + unattended `CONCLAVE_HAVE` guard), line 20b/c (`§5` `pre-commit` CR strip + `stamp` contract check), line 21a (`§6` `query rounds` adopted receipts), line 21b/c (`§7` checkout-scoped `unattended-run.py stop` + bounded `test_review_dispatch.py` linger). Updated checkpoint to also run `tests.test_agy_agents` (for line 25's fix) and `tests.test_forge -k markdown_table`.

**Build order:**

1. Classify every finding on lines 7 to 27 of `todo/findings.md` against the current codebase and git history. Done when: each line 7 to 27 is verified as already-fixed (with commit SHA), superseded, declined (with rationale), fixed in §1 (line 25), or scheduled into a new resolving section (`D06 T04 §2`..`§7`).
2. Add the six single-responsibility follow-up sections (`D06 T04 §2`..`§7`) to `todo/06-global/TODO-04-findings-triage.md`, fix line 25 in `kits/base/README.md` and `tests/test_agy_agents.py`, strike lines 7 to 27 in `todo/findings.md` with their exact resolutions, and sync `todo/implementation-plan.md`. Done when: the Test checkpoint passes.

- [ ] Triage the open findings on lines 7 to 12 of `todo/findings.md` (as of `3435bbf9`): check each against the code, then schedule it through `add-todo` into a new or existing open section, fix it in this section with a test when it is a small defect, or strike it with its reason (the commit that already fixed it, the section that superseded it, or a declined suggestion with why). Done when: no finding on those lines is left unstruck, and each struck one names a `DNN TNN §N`, a commit or a reason. Cheaper substitute: striking a finding as declined without checking the code. Source: `todo/findings.md` lines 7-12.
- [ ] Triage the open findings on lines 13 to 17 of `todo/findings.md` (as of `3435bbf9`): check each against the code, then schedule lines 17 and 16 as `D06 T04 §2` and `D06 T04 §3` in `todo/06-global/TODO-04-findings-triage.md` (complete five-part sections with `Depends On` and `Test checkpoint`), and strike lines 13 to 15 with their verified reasons. Done when: no finding on lines 13 to 17 is left unstruck, `D06 T04 §2` and `§3` resolve via `todo-graph.py resolve`, and each struck line names a `DNN TNN §N`, a commit or a reason. Cheaper substitute: striking real defects as declined without scheduling them. Source: `todo/findings.md` lines 13-17.
- [ ] Triage the open findings on lines 18 to 22 of `todo/findings.md` (as of `3435bbf9`): strike lines 18 (`e636d968`, `c955f479`) and 22 (`9d6cc5f4`) citing the fixing commits, and schedule lines 19, 20b/c (noting 20a fixed in `98af1c88`), and 21 as `D06 T04 §4`, `§5`, `§6`, and `§7` in `todo/06-global/TODO-04-findings-triage.md`. Done when: no finding on lines 18 to 22 is left unstruck, `D06 T04 §4`..`§7` resolve via `todo-graph.py resolve`, and each struck line names a `DNN TNN §N` or verified commit SHA. Cheaper substitute: leaving open kit defects unscheduled. Source: `todo/findings.md` lines 18-22.
- [ ] Triage the open findings on lines 23 to 27 of `todo/findings.md`: strike line 23 (`4b2d2ae8`, `D07 T02 §3`), strike lines 24, 26, and 27 with verified reasons, and fix line 25 directly in `kits/base/README.md:96,147` (`removesuffix(b"\n")`, stripping `\r` on Windows only) and `tests/test_agy_agents.py:1537` (pin `RECOVERY_REF="pre-orchestrator-migration"` in the non-ASCII checkout test env plus a POSIX-CR preservation assertion). Done when: no finding on lines 23 to 27 is left unstruck, `python -B -m unittest -v tests.test_agy_agents -k orchestrator_migration` passes, and `todo/findings.md` lines 7 to 27 have zero unstruck items. Cheaper substitute: striking line 25 without fixing `kits/base/README.md` and `tests/test_agy_agents.py`. Source: `todo/findings.md` lines 23-27.
- [ ] Commit: `todo: settle findings lines 7 to 27 (D06 T04 §1)`

**Test checkpoint:** `python scripts/todo-graph.py validate`, `python scripts/todo-graph.py plan --check`, `python -B -m unittest tests.test_forge -k markdown_table`, and `python -B -m unittest -v tests.test_agy_agents -k orchestrator_migration` all exit 0, and `python -c "import pathlib; lines=pathlib.Path('todo/findings.md').read_text(encoding='utf-8').splitlines()[6:27]; bad=[i+7 for i,l in enumerate(lines) if l.startswith('- ') and not l.startswith('- ~~')]; assert not bad, bad; print('OK 0 unstruck in 7..27')"` prints `OK 0 unstruck in 7..27`.

## Verification

- `grep -cE '^- [^~]' todo/findings.md` prints 0.
- `python scripts/todo-graph.py validate` and `python scripts/todo-graph.py plan --check` pass.
