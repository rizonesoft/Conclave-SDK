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
| 1 | §1 | Every open finding scheduled, fixed or closed | -- | [x] |
| 2 | §2 | Wire or report wordpress-phpcs-pre-push hook in doctor | §1 | [x] |
| 3 | §3 | General WordPress code deploy helper with read-back | §1 | [x] |
| 4 | §4 | Contain adopted receipt paths in todo_graph unstamp | §1 | [x] |
| 5 | §5 | Strip attended and production from unattended CONCLAVE_HAVE | §1 | [x] |
| 6 | §6 | Strip CR from Python output in pre-commit under Git Bash | §1 | [x] |
| 7 | §7 | Verify candidate contract parity in todo_graph stamp | §1 | [x] |
| 8 | §8 | Support adopted receipts in todo_graph query rounds | §1 | [x] |
| 9 | §9 | Scope unattended-run stop to this checkout's tmux session | §1 | [x] |
| 10 | §10 | Bound test_review_dispatch linger wait and timeout tree | §1 | [x] |
| 11 | §11 | Pinned review of f630393 mark and campaign shortcuts | §1 | [x] |
| 12 | §12 | Triage open findings lines 28 to 35 in todo/findings.md | §1 | [x] |
| 13 | §13 | Fail closed on unreadable /proc environ in _pgid_for_cleanup | §1 | [x] |
| 14 | §14 | Audit fleet kit adoption and close drift on lines 8 and 9 | §1 | [ ] |
| 15 | §15 | Hold heartbeat stall count while background task is RUNNING | §1 | [x] |
| 16 | §16 | Run follow-up smart-mechanics review round from fa89d842 | §12 | [ ] |
| 17 | §17 | Remove --effort from agy launch in scripts/start-run.ps1 | §12 | [x] |
| 18 | §18 | Remove --effort from external hand-written agy launchers | §12 | [ ] |
| 19 | §19 | Unify cited fix SHA in _capped_implemented_shas | §12 | [x] |
| 20 | §20 | Refuse uncited intermediate commits in three_pass_ok | §12 | [ ] |
| 21 | §21 | Read assembled item gap numbers for completed coverage | §12 | [ ] |
| 22 | §22 | Align OPEN_FINDING with dispatcher numbered findings | §12 | [ ] |
| 23 | §23 | Overlap two observe() calls in test_agy_design_watch.py | §16 | [ ] |
| 24 | §24 | Retry stale design_watch claims after crash in overlay | §16 | [ ] |
| 25 | §25 | Harden secrets-sync case twins and filename validation | §16 | [ ] |
| 26 | §26 | Prevent in-flight judge fallback from undoing reset_switch | §16 | [ ] |
| 27 | §27 | Fix Windows paths and error filtering in design_watch.replay | §16 | [ ] |

## 1. Every open finding scheduled, fixed or closed

> **Started:** 2026-12-06T16:36Z

`todo/findings.md` holds defects and suggestions noticed while building other sections. Unscheduled, they block nothing and are never built, so the plan is not complete while any stays open. This section settles the open findings on lines 7 to 27 as of `6d872a79` (lines 7 to 23 originate from `3435bbf9` with lines 10 and 11 already closed; lines 24 to 27 were added before `6d872a79`), and schedules lines 28 to 35 into `D06 T04 §12` so the whole-file Outcome is fully owned.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Platforms: Windows 11 and Linux/WSL running Python 3.11+ (stdlib only) with Git 2.30+. Concurrent writers: `todo/findings.md`, `todo/06-global/TODO-04-findings-triage.md`, `kits/base/README.md`, and `tests/test_agy_agents.py` are tracked files edited in a single-writer session; `todo-graph.py plan --sync` writes `todo/implementation-plan.md` atomically. Hostile/special filesystem objects: all edited files are regular tracked files inside the repository with no external writes or symlink creation; the `git_path` snippet in `kits/base/README.md` uses `removesuffix(b"\n")` (stripping trailing `\r` only on `os.name == "nt"`) so POSIX checkout paths ending in CR/LF are not silently truncated. Input origin: findings on lines 7 to 27 of `todo/findings.md` (as of `3435bbf9`) are repository-internal defect notes verified against current tracked code and git history; later findings added on lines 28 to 35 are outside §1's stated line range and remain untouched for their own triage.

**Corrected 2026-12-06:** fact-checked every finding on lines 7 to 27 against today's repository: (a) already fixed in git: line 18 (`e636d968`, `c955f479` `_pgid_for_cleanup`), line 20a (`98af1c88` `_section_body_at_commit`), line 22 (`9d6cc5f4` `--url=` before `eval`), line 23 (`4b2d2ae8` `D07 T02 §3` `scripts/ticket-login.py`); (b) superseded by shipped/planned work: lines 8-9 (owner decision 2026-11-16 + `D00 T05 §8`, `D00 T06 §14`), 15 (`AGENTS.md` red-first repair rule); (c) declined with rationale: lines 12 (phase-only runs are attended), 13 (bare `doctor` stays non-spawning), 14 (upstream Codex Windows bug, plugin moved to `.private/` in `D06 T03 §7`), 24 (downstream repo grooming), 26 (historical process note on stamped `D00 T04 §2`), 27 (risk accepted: `fstat` and `ftruncate` are separate operations so the TOCTOU window remains, but the `ENOSPC` plus concurrent-installer race on a ~10-byte `O_APPEND` write is accepted rather than adding cross-process file locking to `forge.py`); (d) fixed directly in §1 with regression test: line 25 (`kits/base/README.md:96,147` `removesuffix(b"\n")` and `tests/test_agy_agents.py:1539` pinned `RECOVERY_REF` plus POSIX CR/LF verification); (e) scheduled as single-responsibility Phase 10 sections in this file (`D06 T04 §2`..`§12`): line 17 (`§2`), line 16 (`§3`), line 19 part 1 (`§4`), line 19 part 2 (`§5`), line 20 part 3 (`§6`), line 20 part 2 (`§7`), line 21 part 1 (`§8`), line 21 part 2 (`§9`), line 21 part 3 (`§10`, covering both bounded linger wait and outer-timeout process-tree cleanup), line 7 (`§11` pinned review of `f630393`), and lines 28, 29, 31, 33, 35 (`§12`). **Corrected 2026-12-06 (completion e5c9d8fb):** line 18's residual unreadable `/proc/<pgid>/environ` fail-closed case is scheduled in `D06 T04 §13` and lines 8 and 9's remaining fleet adoption (RasterFold no-restart guard and launcher templates, plus Office and Isotone registration/measurement in the TOML `[[projects]]` registry) is scheduled in `D06 T04 §14`, bringing the follow-up count to thirteen (`§2`..`§14`).

**Corrected 2026-12-06 (plan review 6d872a79):** folded all 7 Astra plan-review findings into §1: (1) assigned open findings on lines 28, 29, 31, 33, and 35 to `D06 T04 §12` so whole-file Outcome is owned; (2) replaced non-matching `-k orchestrator_migration` with the exact test ID `tests.test_agy_agents.OrchestratorContractTests.test_migration_preserves_custom_agents_and_removes_retired_wrappers` exercising both `git_path` snippets on POSIX CR/LF paths and pinning `RECOVERY_REF`; (3) upgraded the triage checkpoint to compare working `todo/findings.md` line-for-line against `6d872a79:todo/findings.md` so no bullet can be dropped, lines 10-11 and 28-35 stay verbatim, and every scheduled defect maps to its destination section; (4) scheduled `f630393`'s pinned review in `D06 T04 §11`; (5) corrected line 27's threat model and disposition to an accurate risk acceptance without claiming `st_size` closes the race; (6) split compound findings 19, 20, and 21 into separate single-responsibility sections `§4`..`§10`; (7) pinned `6d872a79` as the baseline for lines 7 to 27 and explicitly preserved lines 10 and 11 unchanged.

**Build order:**

1. Classify every open finding on lines 7 to 27 of `todo/findings.md` (baseline `6d872a79`, leaving already-closed lines 10 and 11 unchanged) against the current codebase and git history. Done when: each open line in 7 to 27 is verified as already-fixed (with commit SHA), superseded, declined (with accurate rationale), fixed in §1 (line 25), or scheduled into a dedicated single-responsibility section (`D06 T04 §2`..`§11`), and lines 28 to 35 are owned by `D06 T04 §12`. **Corrected 2026-12-06 (completion e5c9d8fb):** also schedules `§13` (line 18 residual) and `§14` (lines 8-9 fleet adoption).
2. Add the eleven single-responsibility follow-up sections (`D06 T04 §2`..`§12`) to `todo/06-global/TODO-04-findings-triage.md`, fix line 25 in `kits/base/README.md` and `tests/test_agy_agents.py`, strike only the open lines in 7 to 27 of `todo/findings.md` preserving their original text verbatim inside `~~...~~`, and sync `todo/implementation-plan.md`. Done when: the Test checkpoint passes. **Corrected 2026-12-06 (completion e5c9d8fb):** thirteen follow-up sections (`§2`..`§14`) added and synced.

- [x] Triage the open findings on lines 7 to 12 of `todo/findings.md` (baseline `6d872a79`, leaving already-closed lines 10 and 11 unchanged): schedule line 7 (`f630393` review) as `D06 T04 §11`, close lines 8 and 9 citing the 2026-11-16 owner decision and `D00 T05 §8`/`D00 T06 §14`, and decline line 12 with rationale. Done when: lines 10 and 11 are verbatim from `6d872a79`, no open finding remains on lines 7 to 12, and `D06 T04 §11` resolves via `todo-graph.py resolve`. Cheaper substitute: striking line 7 as superseded without scheduling its review. Source: `todo/findings.md` lines 7-12. **Corrected 2026-12-06 (completion e5c9d8fb):** lines 8 and 9's remaining fleet adoption (RasterFold, Office, Isotone) is owned by `D06 T04 §14`.
- [x] Triage the open findings on lines 13 to 17 of `todo/findings.md` (baseline `6d872a79`): schedule lines 17 and 16 as `D06 T04 §2` and `D06 T04 §3` in `todo/06-global/TODO-04-findings-triage.md` (complete five-part sections with `Depends On` and `Test checkpoint`), and strike lines 13 to 15 with their verified reasons. Done when: no open finding remains on lines 13 to 17, `D06 T04 §2` and `§3` resolve via `todo-graph.py resolve`, and each struck line preserves its original text verbatim with its disposition. Cheaper substitute: striking real defects as declined without scheduling them. Source: `todo/findings.md` lines 13-17.
- [x] Triage the open findings on lines 18 to 22 of `todo/findings.md` (baseline `6d872a79`): strike lines 18 (`e636d968`, `c955f479`) and 22 (`9d6cc5f4`) citing the fixing commits, and split lines 19, 20 (noting part 1 fixed in `98af1c88`), and 21 into single-responsibility sections `D06 T04 §4` through `§10` in `todo/06-global/TODO-04-findings-triage.md`. Done when: no open finding remains on lines 18 to 22, `D06 T04 §4`..`§10` resolve via `todo-graph.py resolve`, and every distinct defect (including both linger wait and outer-timeout process-tree cleanup in `§10`) is owned. Cheaper substitute: bundling unrelated fixes into one section or dropping a sub-item from a compound finding. Source: `todo/findings.md` lines 18-22. **Corrected 2026-12-06 (completion e5c9d8fb):** line 18's residual unreadable `/proc/<pgid>/environ` fail-closed case is owned by `D06 T04 §13`.
- [x] Triage the open findings on lines 23 to 27 of `todo/findings.md` (baseline `6d872a79`) and assign lines 28 to 35 to `D06 T04 §12`: strike line 23 (`4b2d2ae8`, `D07 T02 §3`), strike lines 24, 26, and 27 (accurate risk acceptance on line 27 without claiming `st_size` closes the race), keep lines 28 to 35 verbatim for `D06 T04 §12`, and fix line 25 directly in `kits/base/README.md:96,147` (`removesuffix(b"\n")`, stripping `\r` on Windows only) and `tests/test_agy_agents.py:1539` (pin `RECOVERY_REF="pre-orchestrator-migration"` and verify both `git_path` snippets on POSIX CR/LF paths). Done when: no open finding remains on lines 23 to 27, `D06 T04 §12` resolves via `todo-graph.py resolve`, and `tests.test_agy_agents.OrchestratorContractTests.test_migration_preserves_custom_agents_and_removes_retired_wrappers` passes. Cheaper substitute: striking line 25 without fixing `kits/base/README.md` and `tests/test_agy_agents.py`, or leaving lines 28 to 35 unowned. Source: `todo/findings.md` lines 23-35.
- [x] Commit: `todo: settle findings lines 7 to 27 (D06 T04 §1)`

**Test checkpoint:** `python scripts/todo-graph.py validate`, `python scripts/todo-graph.py plan --check`, `python -B -m unittest tests.test_forge -k markdown_table`, and `python -B -m unittest -v tests.test_agy_agents.OrchestratorContractTests.test_migration_preserves_custom_agents_and_removes_retired_wrappers` all exit 0 (including with an unrelated `RECOVERY_REF` set in the caller environment), and a content-preserving Python check comparing `6d872a79:todo/findings.md` against working `todo/findings.md` confirms lines 1 to 6, 10, 11, and 28 to 35 are verbatim, every open bullet in lines 7 to 27 is preserved verbatim inside `- ~~<orig>~~ <disposition>` with a non-empty disposition, and `D06 T04 §2` through `D06 T04 §13` appear in `todo/implementation-plan.md`. **Corrected 2026-12-06 (completion e5c9d8fb):** confirms `D06 T04 §2` through `D06 T04 §14` appear in `todo/implementation-plan.md`.

> **Verified:** 2026-12-06 | §1 | 24e3fa54c527aff3d0591d2d242ecb06375f7069
> **Review:** `docs/reviews/d06-t04-s1.json`

## 2. Wire or report wordpress-phpcs-pre-push hook in doctor

> **Started:** 2026-12-06T18:22Z

`kits/wordpress/templates/scripts/hooks/wordpress-phpcs-pre-push.sh` is installed by `forge.py` when provisioning the WordPress kit, but nothing wires it to git's `core.hooksPath` or `pre-push` hook and `forge.py doctor` does not report it as `setup_required`. Add read-only `wordpress-phpcs-hook` status detection and `setup_required` / `ok` / `missing` reporting in `forge.py` `_doctor_wordpress` across all git hook topologies (default `.git/hooks`, kit-owned `scripts/hooks`, custom `core.hooksPath`, empty `core.hooksPath`, nested repo, non-git folder, and POSIX executable bit).

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Platforms: Windows 11 and Linux/WSL running Python 3.11+ (stdlib only) with Git 2.30+. Concurrent writers: `forge.py doctor` is strictly read-only and never mutates git config or hook files; only `forge.py` and `tests/test_forge.py` are modified in this section. Hostile/special filesystem objects: `_wordpress_phpcs_hook_check` checks `_unsafe_destination(target_root, WORDPRESS_PHPCS_HOOK)` before reading `scripts/hooks/wordpress-phpcs-pre-push.sh`, catches `OSError` when reading the active `pre-push` hook, and never executes any hook file (read-only inspection only). Input origin: git config (`core.hooksPath`, `--show-toplevel`, `--git-common-dir`) and the active `pre-push` file come from the inspected project repository and are treated as untrusted text (comment lines stripped, never `eval`'d or executed; `git` invoked with argument list and `CREATE_NO_WINDOW`).

**Corrected 2026-12-06 (plan review 810207a5):** folded all 5 Astra plan-review findings into §2: (1) `_pre_push_invokes_wordpress_phpcs` verifies a reachable, non-sourced, failure-propagating invocation (rejecting invocations after terminal `exec`/`exit`, `source`/`.`, swallowed `|| true`, and non-propagating calls before later commands); (2) `_read_regular_file_bounded` opens with `O_RDONLY | O_NONBLOCK`, verifies `stat.S_ISREG` via `os.fstat(fd)` (preventing FIFO blocking and stat-then-open TOCTOU), and caps reads at 64 KiB; (3) `_git_bytes_answer` queries `rev-parse --git-path hooks/pre-push` in raw bytes (preserving trailing spaces and handling empty `core.hooksPath` explicitly without enumerating sibling hooks); (4) expanded `test_wordpress_phpcs_hook_doctor_reports_unwired_and_wired_states` to cover every topology (non-git, missing script, default `.git/hooks`, kit-owned `scripts/hooks`, `conclave-hooks`, custom `core.hooksPath` with decoy hooks, empty `core.hooksPath`, linked worktree, nested project, git lookup failure, non-regular/FIFO `pre-push`, and POSIX `+x`); (5) removed the mutating wiring alternative so doctor is strictly read-only with actionable remediation verified against unchanged hook bytes and git config.

**Build order:**

1. Add `WORDPRESS_PHPCS_HOOK`, `_git_bytes_answer`, `_read_regular_file_bounded`, `_pre_push_invokes_wordpress_phpcs`, and `_wordpress_phpcs_hook_check` in `forge.py`, and wire `add_check("wordpress-phpcs-hook", *_wordpress_phpcs_hook_check(target_root))` in `_doctor_wordpress`. Done when: `forge.py doctor <project> wordpress` reports `ok`, `setup_required` (with actionable remediation), or `missing` accurately across every git hook topology without mutating any file or git config.
2. Add `test_wordpress_phpcs_hook_doctor_reports_unwired_and_wired_states` in `tests/test_forge.py` covering every topology, decoy hooks, unreachable/sourced/swallowed invocations, non-regular/FIFO hooks, and read-only guarantees. Done when: the Test checkpoint passes.

- [x] Add read-only `wordpress-phpcs-pre-push.sh` hook status detection and `setup_required` / `ok` / `missing` reporting in `forge.py` `_doctor_wordpress` for projects with the `wordpress` kit installed. Done when: `forge.py doctor <project> wordpress` reports `ok` only for reachable, non-sourced, failure-propagating wiring and `setup_required` with actionable remediation naming the active `pre-push` file when unwired, without modifying hooks or git config. Cheaper substitute: printing a warning without a structured doctor row or accepting comment/unreachable/swallowed invocations. Source: `todo/findings.md:17`.
- [x] Add regression tests in `tests/test_forge.py` (`ForgeProvisionTests.test_wordpress_phpcs_hook_doctor_reports_unwired_and_wired_states`) verifying every unwired `setup_required`, `missing`, and wired `ok` topology, decoy hooks, non-regular/FIFO hooks, and unchanged hook/config state. Done when: the new test fails before the fix and passes after it. Cheaper substitute: testing only that the file exists. Source: `todo/findings.md:17`.
- [x] Commit: `wordpress: report wordpress-phpcs-pre-push hook status in doctor (D06 T04 §2)`

**Test checkpoint:** `python -B -m unittest -v tests.test_forge.ForgeProvisionTests.test_wordpress_phpcs_hook_doctor_reports_unwired_and_wired_states` exits 0 and `python scripts/todo-graph.py validate` exits 0.

> **Verified:** 2026-12-06 | §2 | e2816094363601208ec168141fa64aece79d5dad
> **Review:** `docs/reviews/d06-t04-s2.json`

## 3. General WordPress code deploy helper with read-back

> **Started:** 2026-12-06T20:28Z

`kits/wordpress` ships `scripts/ticket-login.py` for the ticket login plugin only, leaving no stdlib helper to deploy a project's own theme, plugin, or must-use plugin with a post-upload read-back check. Add a general `kits/wordpress/templates/scripts/deploy-code.py` helper with `--dry-run`, `--yes` write gate, explicit target allowlist (`theme`, `plugin`, `mu-plugin`), local path containment and symlink refusal, remote staging and independent post-upload SHA-256 read-back verification, plus documentation in `kits/wordpress/README.md` and stdlib unit tests in `kits/wordpress/templates/scripts/tests/test_deploy_code.py`.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Platforms: Linux/WSL for live SSH deploys (`sshpass` via `scripts/lib/site_ssh.py`); Windows 11 and Linux/WSL for `--dry-run` planning and unit tests (Python 3.11+, stdlib only). Concurrent writers: live deploys stage into a per-invocation random temporary path (`secrets.token_hex`) under the target's parent directory and clean up only their own staging path in `finally`; concurrent deploys to the same slug are detected by post-publish SHA-256 read-back mismatch. Hostile/special filesystem objects: local `--source` is resolved inside the project root (`is_relative_to`) with `followlinks=False`, refusing symlinks, special files, empty directories, and unsafe relative names; remote shell commands refuse symlinked target parents or target paths and quote every argument with `shlex.quote`. Input origin: `--kind` is allowlisted (`theme`, `plugin`, `mu-plugin`), `--slug` is validated by `^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$` (refusing `..`, `/`, `\`, leading `.`), `.conclave/wordpress-site.json` is validated by `wp_site.py`, and remote SHA-256 output is parsed strictly against 64-char lowercase hex digests (`^[0-9a-f]{64}$`) without echoing remote secrets or raw credentials.

**Corrected 2026-12-06 (plan review a4cca110):** folded all 9 Astra plan-review findings into §3: (1) `_verify_remote_layout` probes `WP_CONTENT_DIR`, `WP_PLUGIN_DIR`, `WPMU_PLUGIN_DIR`, `get_theme_root()`, and `is_multisite()` before any remote write and refuses relocated directories or multisite; (2) enforced strict source shapes (`theme` dir with `style.css`, `plugin` dir with `.php`, `mu-plugin` single top-level `.php` file); (3) atomic swap with private backup and automatic rollback on publish or read-back failure, replacing the full slug tree so removed files do not remain live; (4) per-target atomic `mkdir` exclusion lock (`$HOME/.conclave-deploy/lock-<kind>-<slug>.d`) covering publish, read-back, and recovery; (5) pre-resolution component-by-component symlink and Windows NTFS junction checks plus in-memory manifest binding (bytes read once via `O_NOFOLLOW` + `fstat` `S_ISREG`); (6) private staging, locking, and backups exclusively under `$HOME/.conclave-deploy/` (mode `0700`, outside web-served directories); (7) offline `--dry-run` and precondition refusals tested with fail-fast mocks proving zero vault or SSH calls; (8) stateful fake remote filesystem CLI tests distinguishing staging from live (live-only corruption, missing file, malformed digest, failed publish, lock contention) and pinned exact module in checkpoint; (9) cut `--json` to keep CLI minimal.

**Build order:**

1. Implement `kits/wordpress/templates/scripts/deploy-code.py` reusing `scripts/lib/wp_site.py` and `scripts/lib/site_ssh.py`, with `--kind theme|plugin|mu-plugin`, `--slug`, `--source`, `--dry-run`, and `--yes`, pre-resolution local link/junction refusal and in-memory manifest binding, WP layout probe, per-target private lock/staging/backup under `$HOME/.conclave-deploy/`, atomic swap with rollback, and independent final-path SHA-256 read-back verification. Done when: `deploy-code.py` passes all stateful CLI tests.
2. Document `scripts/deploy-code.py` and `scripts/tests/test_deploy_code.py` in `kits/wordpress/README.md`, and add stdlib unit tests in `kits/wordpress/templates/scripts/tests/test_deploy_code.py`. Done when: the Test checkpoint passes.

- [x] Implement `kits/wordpress/templates/scripts/deploy-code.py` supporting theme, plugin, and mu-plugin upload via the kit's configured transport with `--dry-run`, path containment, and post-upload read-back hash verification. Done when: `deploy-code.py` refuses unsafe paths, prints planned transfers under `--dry-run`, and verifies uploaded bytes on read-back. Cheaper substitute: copying files without read-back verification or dry-run support. Source: `todo/findings.md:16`.
- [x] Document `scripts/deploy-code.py` in `kits/wordpress/README.md` and add unit tests in `kits/wordpress/templates/scripts/tests/test_deploy_code.py` covering dry-run, path traversal refusal, upload plus read-back success, and read-back mismatch failure. Done when: the WordPress kit test suite runs the new tests and passes. Cheaper substitute: documenting a manual SFTP command instead of shipping a tested helper. Source: `todo/findings.md:16`.
- [x] Commit: `wordpress: add deploy-code helper with read-back verification (D06 T04 §3)`

**Test checkpoint:** `python -B -m unittest -v kits.wordpress.templates.scripts.tests.test_deploy_code`, `python -B -m unittest discover -s kits/wordpress/templates/scripts/tests -v`, and `python -B -m unittest tests.test_forge -k wordpress` all exit 0.

> **Verified:** 2026-12-07 | §3 | a3fbfdb07cf3e6452c130900b50d707bb83e87a3
> **Review:** `docs/reviews/d06-t04-s3.json`

## 4. Contain adopted receipt paths in todo_graph unstamp

> **Started:** 2026-12-06T22:18Z

`kits/todo/templates/scripts/lib/todo_graph.py` `_unstamp_adopted` trusts the receipt path recorded in `legacy-receipts.json`, so a relative path containing `..`, an absolute path, a symlink escaping `receipts_folder(root)`, or a path naming `legacy-receipts.json` itself could rename (`os.replace`) or read a file outside the receipts folder. Resolve the candidate path and refuse any target outside `receipts_folder(root)`, any symlink/junction, or `legacy-receipts.json` itself in `_unstamp_adopted` (and enforce the same containment in `adopted_unchanged` and `adopt_stamps`), then sync the SDK copy via `forge.py self-sync`.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Platforms: Windows 11 and Linux/WSL (Python 3.11+, stdlib only). Concurrent writers: `_unstamp_adopted` already serializes on `repo_lock` and `todo_lock`; containment validation runs under the locks before any registry, TODO, or `os.replace` mutation, so a refused path leaves all files byte-identical. Hostile/special filesystem objects: `entry["review"]` is validated component-by-component and via `Path.resolve(strict=False)` against `(root / receipts_folder(root)).resolve(strict=False)`, refusing empty/NUL/absolute paths, `..` escapes, symlinks or Windows NTFS junctions (both intermediate and final, including dangling symlinks), non-regular files when present, and `legacy-receipts.json` itself; a legitimately absent receipt inside `receipts_folder(root)` still allows reopening (`receipt_path = None`). Input origin: `docs/reviews/legacy-receipts.json` `adopted[ref]["review"]` (untrusted JSON input on disk) and `> **Review:**` lines scanned during `adopt_stamps`.

**Corrected 2026-12-06 (plan review 9c572b6f):** folded all 7 Astra plan-review findings into §4: (1) added public-entry tests for all three callers (`adopt_stamps` refuses unsafe `Review:` before registry write instead of recording `null`; `graph`/`adopted_unchanged` faults on unsafe persisted entry without reading target; `_unstamp_adopted` refuses before any write) plus nested-folder and genuine-`null` positive controls, and expanded the checkpoint to run all three; (2) distinguished `FileNotFoundError` (legitimately absent leaf) from `PermissionError`/other `OSError` (clear `Refused` before mutation); (3) noted `repo_lock`/`todo_lock` serialize only kit callers and bound POSIX reads/renames to `O_DIRECTORY | O_NOFOLLOW` `dir_fd` handles (with pre-use revalidation on Windows) plus directory-swap race test; (4) covered intermediate and final links, internal-target links, real Windows NTFS junctions, non-regular objects, and empty/NUL values; (5) used `os.lstat` (`_path_occupied`) for revoked-name collision checks so dangling symlinks are treated as occupied; (6) required `isinstance(e["review"], str)` in `adopted_stamps` and `_contain_adopted_receipt`; (7) folded inspection into the implementation step.

**Build order:**

1. Add `_contain_adopted_receipt`, `_read_contained_receipt_bytes`, and `dir_fd`-bound `_rename_contained_receipt` plus `_path_occupied` (`lstat`) and non-string `review` refusal in `kits/todo/templates/scripts/lib/todo_graph.py` across `_unstamp_adopted`, `adopted_unchanged`, `adopt_stamps`, and `adopted_stamps`, then run `python forge.py self-sync`. Done when: `tests/test_todo_graph.py` passes all three callers' containment, inspection-error, TOCTOU, junction/symlink, dangling-revoked-name, and non-string regressions.

- [x] Update `_unstamp_adopted` in `kits/todo/templates/scripts/lib/todo_graph.py` to resolve `receipts_folder(root)` and the receipt path (`strict=False` plus `is_relative_to`, refusing symlinks/junctions and `legacy-receipts.json` itself) and refuse any path escaping `receipts_folder(root)` before `os.replace` (and enforce the same containment in `adopted_unchanged` and `adopt_stamps`), then run `python forge.py self-sync`. Done when: traversal, absolute, symlink-escape, and registry-self-target receipt paths raise a clear refusal without touching external files. Cheaper substitute: checking `".." in path` with string matching instead of resolved containment. Source: `todo/findings.md:19`.
- [x] Add regression tests in `tests/test_todo_graph.py` verifying `_unstamp_adopted` refuses `../`, absolute, symlink-escape, and `legacy-receipts.json` paths while external files and registry remain intact. Done when: the test fails before the fix and passes after it. Cheaper substitute: testing only normal receipt paths. Source: `todo/findings.md:19`.
- [x] Commit: `todo: contain adopted receipt paths in _unstamp_adopted (D06 T04 §4)`

**Test checkpoint:** `python -B -m unittest -v tests.test_todo_graph -k unstamp -k adopt` and `python -B -m unittest tests.test_forge -k self_sync` both exit 0.

> **Verified:** 2026-12-07 | §4 | 5722b7f710e34c1741ebaf0ae1983634f95b1961
> **Review:** `docs/reviews/d06-t04-s4.json`

## 5. Strip attended and production from unattended CONCLAVE_HAVE

> **Started:** 2026-12-06T23:27Z

In `kits/todo/templates/scripts/lib/todo_graph.py` (`session_needs`) and `kits/unattended/templates/scripts/unattended-run.py` (`_launch`, `run_preflight`, `_launch_heartbeat`), an inherited `CONCLAVE_HAVE` environment variable (from the caller's shell or the `tmux` server's global environment) can include `attended` or `production` during an unattended run, causing `query ready --have auto` to select rows that require a human or production gate. Strip `attended` and `production` from `CONCLAVE_HAVE` in `unattended-run.py` on every child launch AND in `todo_graph.py` `session_needs` when `CONCLAVE_UNATTENDED_RUN=1`, sync `scripts/lib/todo_graph.py` via `forge.py self-sync`, and cover both layers with regression tests.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Platforms: Linux/WSL for live tmux unattended runs (`unattended-run.py`); Windows 11 and Linux/WSL for pure unit tests and `todo_graph.py` (`session_needs`). Concurrent writers: environment sanitization is pure in-memory string filtering passed explicitly via `tmux respawn-pane -e CONCLAVE_HAVE=...`, `tmux new-session -e CONCLAVE_HAVE=...`, and `subprocess.Popen(env=...)`, with no shared file mutation. Hostile/special inputs: `CONCLAVE_HAVE` is untrusted environment text (may contain whitespace, mixed case like `ATTENDED`/`Production`, duplicate commas, empty tokens, or pre-existing `tmux` global environment values); passing `-e CONCLAVE_HAVE=<sanitized>` unconditionally overrides any inherited `tmux` global `CONCLAVE_HAVE`, and `todo_graph.py` `session_needs` enforces the same strip when `CONCLAVE_UNATTENDED_RUN=1` (even if a child or probe re-injects them). Input origin: operator shell `CONCLAVE_HAVE`, `tmux` server global environment, and `CONCLAVE_UNATTENDED_RUN`.

**Corrected 2026-12-06 (plan review 091df949):** folded all 4 Astra plan-review findings into §5: (1) apply the unattended strip to the final combined `have` set in `todo_graph.py` `session_needs` (after builtin needs, `todo/plan.json` probes, and `CONCLAVE_HAVE`) and test `query ready --have auto` with a successful `production` probe; (2) pass `CONCLAVE_UNATTENDED_RUN=1` alongside sanitized `CONCLAVE_HAVE` into `run_preflight` and `_launch_heartbeat` as well as `_launch` (without mutating the launching terminal's `os.environ`) and test preflight child re-injection; (3) define shell-vs-tmux-global precedence (use `os.environ["CONCLAVE_HAVE"]` when present, including explicit empty `""`; when absent, read and sanitize `tmux show-environment -g CONCLAVE_HAVE`) and set both `CONCLAVE_HAVE` and `CONCLAVE_UNATTENDED_RUN=1` at tmux session creation (`set-environment -t =<session>`) so subsequent windows also inherit sanitized values, verified in both writer pane and fresh window on WSL tmux; (4) assert all three launch boundaries, mixed-case/whitespace/empty/restricted-only (`""`) cases, and an attended positive control where `attended` and `production` remain available.

**Build order:**

1. Add `HAVE_ENV`, `UNATTENDED_STRIPPED_NEEDS`, and `sanitize_conclave_have` to `kits/unattended/templates/scripts/unattended-run.py` and pass sanitized `CONCLAVE_HAVE` unconditionally in `_launch`, `run_preflight`, and `_launch_heartbeat`; strip `attended` and `production` in `kits/todo/templates/scripts/lib/todo_graph.py` `session_needs` when `CONCLAVE_UNATTENDED_RUN=1`, then run `python forge.py self-sync`. Done when: `test_run.py -k conclave_have`, `test_todo_graph.py -k conclave_have`, and `test_forge -k self_sync` all pass on Windows and WSL.

- [x] Sanitize `CONCLAVE_HAVE` in `kits/unattended/templates/scripts/unattended-run.py` (and `kits/todo/templates/scripts/lib/todo_graph.py` `session_needs` under `CONCLAVE_UNATTENDED_RUN=1`, synced via `python forge.py self-sync`) so `attended` and `production` capabilities are always stripped from the child environment while preserving non-restricted capabilities (such as `network` or `windows-host`). Done when: an unattended launch started with `CONCLAVE_HAVE=network,attended,production` passes only `network` to the runner. Cheaper substitute: clearing `CONCLAVE_HAVE` completely and dropping valid host capabilities. Source: `todo/findings.md:19`.
- [x] Add regression tests in `kits/unattended/templates/scripts/tests/test_run.py` and `tests/test_todo_graph.py` verifying `attended` and `production` are stripped from `CONCLAVE_HAVE` (including tmux global env inheritance and `session_needs` under `CONCLAVE_UNATTENDED_RUN=1`) while other capabilities survive. Done when: the tests fail before the fix and pass after it. Cheaper substitute: documenting that operators should unset `CONCLAVE_HAVE`. Source: `todo/findings.md:19`.
- [x] Commit: `unattended: strip attended and production from CONCLAVE_HAVE (D06 T04 §5)`

**Test checkpoint:** `python -B -m unittest -v kits.unattended.templates.scripts.tests.test_run -k conclave_have`, `python -B -m unittest -v tests.test_todo_graph -k conclave_have`, `python -B -m unittest tests.test_forge -k self_sync`, and `python scripts/todo-graph.py validate` all exit 0.

> **Verified:** 2026-12-07 | §5 | 9f48fe9baf36e6e3c1e1aba40f77e22c27e4410e
> **Review:** `docs/reviews/d06-t04-s5.json`

## 6. Strip CR from Python output in pre-commit under Git Bash

> **Started:** 2026-12-07T00:59Z

**Corrected 2026-12-07:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-07; its review chain is kept as `docs/reviews/06-global/D06-T04-s6-chain1.md`.

In `kits/todo/templates/scripts/hooks/pre-commit`, output captured from native Windows Python can carry trailing `\r` characters under Git Bash, causing a receipt-only commit to miss the `docs/reviews/` pathspec check and skip validation (and corrupting `wt_name`, `shell_pid`, and `classify_commits` fields in `--commit`/`--commit-range` modes). Strip only the single trailing `\r` output terminator from Python stdout captures in the hook using POSIX `sh` parameter expansion (`cr=$(printf '\r')`; `${var%"$cr"}`), sync via `forge.py self-sync`, and add regression tests.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** `kits/todo/templates/scripts/hooks/pre-commit` runs under POSIX `sh` (`dash` on Linux, Git Bash on Windows) and consumes stdout from native Windows or POSIX Python (`todo-graph.py receipts`, `plan-path`, `os.getppid()`, `wt_name`, and `classify_commits`). Attack/failure vectors: (1) native Windows Python appends `\r\n` so `$(...)` leaves a trailing `\r`, causing `git diff --cached --name-only -- todo/ "$receipts/" "$staged/" "$plan" "$staged_plan"` to miss a receipt-only commit, a relocated plan-only commit, or a layout-transition commit across working-tree vs index paths; (2) trailing `\r` in `shell_pid`, `wt_name`, or `classify_commits` records corrupts `active_wt`/`active_pid_file` filenames and `p_plan` arguments in `--commit` and `--commit-range` modes; (3) bash-only `$'\r'` fails under POSIX `dash`. Note: `todo_graph.py` (`LAYOUT_PART`) already refuses `\r` in configured `layout.receipts`/`layout.plan` paths. Mitigations: strip only a single trailing CR via POSIX `cr=$(printf '\r')` and `${var%"$cr"}` on every Python stdout capture and per-line in `run_classified_plan`.

**Build order:**

1. Inspect `kits/todo/templates/scripts/hooks/pre-commit` where Python output is captured into shell variables or path checks. Done when: every Python stdout capture in `pre-commit` is identified (`receipts`, `staged`, `plan`, `staged_plan`, `shell_pid`, `wt_name`, and `run_classified_plan` lines from `classify_commits`).
2. Strip only the single trailing Windows output CR terminator via POSIX `cr=$(printf '\r')` and `${var%"$cr"}` (portable to `dash` and Git Bash) in `kits/todo/templates/scripts/hooks/pre-commit`, run `python forge.py self-sync`, and add CRLF regression tests in `tests/test_pre_commit_hook.py` covering all four staged captures (isolating working-tree vs index receipts and relocated plan paths) plus `--commit` and multi-commit `--commit-range` (`wt_name`, PID file, and per-record `p_plan`). Done when: the Test checkpoint passes.

- [x] Strip only the trailing `\r` output terminator via POSIX `cr=$(printf '\r')` and `${var%"$cr"}` from every Python stdout read (`receipts`, `staged`, `plan`, `staged_plan`, `shell_pid`, `wt_name`, and per-line `run_classified_plan`) in `kits/todo/templates/scripts/hooks/pre-commit`, then run `python forge.py self-sync` so `scripts/hooks/pre-commit` matches. Done when: simulated CRLF-terminated Python stdout matches all four staged pathspecs and produces clean `wt_name`, PID file, and per-record `p_plan` in `--commit`/`--commit-range` under POSIX `sh`/Git Bash. Cheaper substitute: running `tr -d '\r'` across whole buffers or stripping only `receipts`. Source: `todo/findings.md:20`.
- [x] Add regression tests in `tests/test_pre_commit_hook.py` exercising `pre-commit` with CRLF-terminated Python stdout across isolated working-tree and index `receipts` and relocated `plan` paths (asserting specific graph/unstaged diagnostics), plus `--commit` and 2-commit `--commit-range` observing clean `wt_name`, PID-file contents, and per-record `p_plan` arguments (and verifying `todo/plan.json` refuses CR in `layout.receipts`). Done when: the tests fail before the fix and pass after it. Cheaper substitute: asserting only on text grep of the hook file or testing only one capture. Source: `todo/findings.md:20`.
- [x] Commit: `todo: strip trailing CR from Python output in pre-commit hook (D06 T04 §6)`

**Test checkpoint:** `python -B -m unittest -v tests.test_pre_commit_hook` and `python -B -m unittest tests.test_forge -k self_sync` both exit 0.

> **Verified:** 2026-12-07 | §6 | da00dca8532e4c39eab558d899fa938184690f99
> **Review:** `docs/reviews/d06-t04-s6.json`

## 7. Verify candidate contract parity in todo_graph stamp

> **Started:** 2026-12-07

`kits/todo/templates/scripts/lib/todo_graph.py` `stamp` writes a receipt for the current section body without comparing its contract (`## N. <Title>`, `Phase`, `Needs`, `Surface`, `Threat model`, `Build order`, checklist text, `Test checkpoint`) against the reviewed `--sha` candidate commit, allowing post-review contract edits to slip into a stamp. Verify candidate contract parity in `stamp` (both before acquiring locks and under `_acquire_todo_lock`), sync via `forge.py self-sync`, and add regression tests.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** In `kits/todo/templates/scripts/lib/todo_graph.py` `stamp`, a writer or concurrent editor can alter a section's contract (`Phase`, `Needs`, `Surface`, heading title, `Threat model`, checklist text, or `Test checkpoint`) in the working tree after the reviewed `--sha` candidate commit and then run `stamp --sha <old-sha>`. Because `stamp` previously read only the working-tree `row.body` without comparing it to `sha`, the receipt would certify a modified promise that the reviewer never saw. Attack/failure vectors: (1) post-review edits to `Needs`/`Surface`/`Phase`/checklist/`Test checkpoint`/heading/inline notes; (2) missing TODO file or section at `--sha`; (3) TOCTOU edit to the TODO file between initial check and locked write; (4) breaking idempotent stamp retries that already have `> **Verified:**` / `> **Review:**` and `- [x] Commit:` written. Mitigations: add a strict `_stamp_contract_text(text)` normalizer (neutralizing only checkbox ticks `[ ]`/`[x]` and `> **Verified:**`/`> **Review:**` lines, never stripping `**Corrected**`, `Completed`, or contract fields) and verify parity of the working-tree `section_text` against `git show <sha>:<row.path>` both before locks and again inside `_acquire_todo_lock`.

**Build order:**

1. Inspect `stamp`, `section_text`, and `section_contract` in `kits/todo/templates/scripts/lib/todo_graph.py`. Done when: the stamp validation points (pre-lock and inside `_acquire_todo_lock`) and commit-tree reader (`_git(root, "show", f"{sha}:{rel}")`) are confirmed.
2. Add `_stamp_contract_text` and `_verify_candidate_contract` in `kits/todo/templates/scripts/lib/todo_graph.py` called by `stamp` (allowing only checkbox `[ ]`->`[x]` and `> **Verified:**`/`> **Review:**` transitions, both pre-lock and under lock), run `python forge.py self-sync`, and add regression tests in `tests/test_todo_graph.py`. Done when: the Test checkpoint passes.

- [x] Add candidate contract parity verification in `kits/todo/templates/scripts/lib/todo_graph.py` `stamp` so modifying a section's `Needs`, `Surface`, `Phase`, checklist text, or `Test checkpoint` after the reviewed `--sha` commit causes `stamp` to refuse, then run `python forge.py self-sync`. Done when: `stamp` accepts checkbox-only updates and refuses altered contract lines. Cheaper substitute: checking only that the section heading exists at `--sha`. Source: `todo/findings.md:20`.
- [x] Add regression tests in `tests/test_todo_graph.py` covering both accepted checkbox-only updates and refused post-review contract drift. Done when: the new tests fail before the fix and pass after it. Cheaper substitute: testing only the happy path. Source: `todo/findings.md:20`.
- [x] Commit: `todo: verify candidate contract parity on stamp (D06 T04 §7)`

**Test checkpoint:** `python -B -m unittest -v tests.test_todo_graph -k stamp_contract` and `python -B -m unittest tests.test_forge -k self_sync` both exit 0.

> **Verified:** 2026-12-07 | §7 | 7b45e2fbd7bc23ac1bdc9e64143b908e508e4007
> **Review:** `docs/reviews/d06-t04-s7.json`

## 8. Support adopted receipts in todo_graph query rounds

> **Started:** 2026-12-07T04:39Z

**Corrected 2026-12-07:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-07; its review chain is kept as `docs/reviews/06-global/D06-T04-s8-chain1.md`.

`kits/todo/templates/scripts/lib/todo_graph.py` `review_rounds` (invoked by `todo-graph.py query rounds`) raises `KeyError: 'reviews'` on a repository whose adopted receipts use a legacy schema (such as `astra` instead of `reviews`), and crashes with `JSONDecodeError` or `TypeError` on adopted Markdown/non-JSON receipts or `None` round counts. Handle adopted/legacy receipt formats cleanly in `review_rounds` using contained receipt reads, sync via `forge.py self-sync`, and add un-gated regression tests on a mixed standard + adopted tree.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** `review_rounds` (`query rounds`) reads receipt files named by `row.receipt` on stamped sections, including adopted sections registered in `legacy-receipts.json`, and may also read findings `report` files referenced by adopted current-schema `reviews` when `rounds_spent` is absent. Attack/failure vectors: (1) adopted legacy receipts (`astra` dict/list/string/int, generic legacy JSON without `"reviews"`, or Markdown findings) crash `review_rounds` with `KeyError`, `JSONDecodeError`, or `TypeError` in `sum`/`max` when `rounds_spent` is `None` or a `bool`; (2) a symlink, junction, or path traversal in either the outer adopted receipt path or an embedded `reviews[*].report` path could escape `layout.receipts` if read via `read_text(root / path)` or uncontained `rounds_recorded`; (3) silently skipping adopted receipts or miscounting `summary.stamped` from only numeric `rounds_spent` entries drops historical sections from `query rounds`; (4) conflating a genuinely receiptless adopted stamp (`entry["review"] is None`) with a recorded receipt that later disappeared, changed, truncated, or failed to read (`OSError`/invalid UTF-8) silently hides tampering or I/O corruption. Mitigations: detect adopted sections via `adopted_stamps(root)[1]`; distinguish genuinely receiptless stamps (`entry["review"] is None` and `not row.receipt`) from recorded receipts (`entry["review"] is not None`), verifying `row.receipt == entry["review"]`, reading bytes strictly through `_read_contained_receipt_bytes`, refusing missing (`None`), digest-mismatched (`_digest(raw) != entry["receipt"]`), unreadable (`OSError`), or non-UTF-8 bytes; contain every embedded `reviews[*].report` read inside `layout.receipts` via `_read_contained_receipt_bytes` in `_adopted_rounds_recorded`; apply deterministic non-bool non-negative integer round extraction (preserving explicit `0`, rejecting `bool`, deduplicating repeated round records via `max`, stripping fenced code blocks and blockquotes before fallback Markdown heading scans, returning `None` only when no round evidence exists); compute `summary.stamped` over all non-open rows, `summary.adopted` over adopted non-open rows, and `rounds`/`mean`/`max` strictly over non-bool non-negative int `rounds_spent` values (excluding open `kept_chains` rows from `stamped`/`adopted`); keep standard (non-adopted) receipt parsing strict.

**Build order:**

1. Update `review_rounds` in `kits/todo/templates/scripts/lib/todo_graph.py` with helpers `_non_bool_int`, `_adopted_rounds_recorded`, and `_adopted_rounds_entry` using `_read_contained_receipt_bytes` and `_digest` verification against `adopted_stamps(root)[1]`, deterministic round counting across current-shaped `reviews`, legacy `astra` (dict/list/string/int), generic legacy JSON, Markdown findings, and receiptless adopted stamps, and independent `summary.stamped` / `summary.adopted` / numeric `rounds`/`mean`/`max` accounting, then run `python forge.py self-sync`. Done when: `scripts/todo-graph.py query rounds` exits 0 on a mixed standard + adopted tree and refuses tampered, missing, escaped, or linked receipts and reports.
2. Add un-gated regression tests in `tests/test_todo_graph.py` (matching `-k query_rounds`) asserting full mixed-tree output at the installed `scripts/todo-graph.py query rounds` CLI boundary (each ref once, exact `adopted`, `rounds_spent`, `verdicts`, `completion`, `passes_spent`/`pass_cap`, `kept_chains`, open-row exclusion, exact `summary` including `stamped` independent of `None` counts and all-unknown summary, representative sanitized legacy `astra` receipts covering repeated rounds, explicit `0`, `bool` rejection, quoted headings, adopted current-schema receipt with legitimate in-receipts `report`, refusal of outer/embedded traversal/symlink and missing/truncated/tampered recorded receipts, strict failure on malformed non-adopted receipts, and byte-equality of `scripts/lib/todo_graph.py`), using direct `tg.review_rounds` only for injected `OSError` read failure. Done when: the Test checkpoint passes.

- [x] Update `query rounds` in `kits/todo/templates/scripts/lib/todo_graph.py` to handle adopted receipts (including legacy `astra`-style receipts without a `reviews` key) and report their round counts cleanly, then run `python forge.py self-sync`. Done when: `query rounds` exits 0 on a tree mixing standard and adopted receipts. Cheaper substitute: silently skipping adopted receipts with `try/except KeyError`. Source: `todo/findings.md:21`.
- [x] Add a regression test in `tests/test_todo_graph.py` running `query rounds` on an adopted tree whose receipts use the legacy `astra` format. Done when: the test fails before the fix and passes after it. Cheaper substitute: testing only current-schema receipts. Source: `todo/findings.md:21`.
- [x] Commit: `todo: support adopted receipts in query rounds (D06 T04 §8)`

**Test checkpoint:** `python -B -m unittest -v tests.test_todo_graph -k query_rounds` and `python -B -m unittest tests.test_forge -k self_sync` both exit 0.

> **Verified:** 2026-12-07 | §8 | afaa3b252d3188cd7e8e730db59d585c0d4a52db
> **Review:** `docs/reviews/d06-t04-s8.json`

## 9. Scope unattended-run stop to this checkout's tmux session

> **Started:** 2026-12-07T09:39Z

**Corrected 2026-12-07:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-07T09:08Z; its review chain is kept as `docs/reviews/06-global/D06-T04-s9-chain1.md`.

`kits/unattended/templates/scripts/unattended-run.py` `stop` kills tmux sessions matching only the profile name when no run marker is present, so a second checkout of the same project can accidentally kill the first checkout's live run. Record the resolved checkout path on every tmux session at start (`CONCLAVE_UNATTENDED_ROOT` via creation-time `-e`) and require it to match before `stop` kills an unmarked session (or a session tagged for a different checkout).

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Platforms: Linux/WSL for live tmux runs (`unattended-run.py`); Windows 11 and Linux/WSL for mocked unit tests in `kits/unattended/templates/scripts/tests/test_run.py`. Concurrent writers: `stop` acquires `lib.launch_lock(root, wait=STOP_LOCK_WAIT_SECONDS)` on its own checkout, which does not serialize against another checkout of the same project sharing the same profile name on the same `conclave-unattended` tmux server. Attack/failure vectors: (1) checkout B with no marker (or a corrupt marker) runs `stop` and kills checkout A's live `run_session` or `heartbeat` session at lines 2312, 2314, or 2343; (2) an untagged or unreadable live session (missing `CONCLAVE_UNATTENDED_ROOT`, `-CONCLAVE_UNATTENDED_ROOT`, or tmux error) would be killed by unmarked or marked `stop` if missing tags or query errors failed open; (3) reusable session names can be replaced by another checkout between lookup and mutation (TOCTOU) or killed by name after an `absent` check; (4) disk-full recovery (`_launch_heartbeat` at lines 878-883) can write `STOPPED_WRITER`/`STOPPED_MODEL` to a foreign heartbeat and unlink `MARKER` while reporting handoff success; (5) mixed ownership (owned run session, foreign heartbeat, or foreign run session) can end the guard or delete `MARKER` before checking tmux ownership; (6) symlinked checkout paths or trailing spaces in paths can mismatch if `str(root.resolve())` and `rstrip("\r\n")` are not used; (7) `CONCLAVE_UNATTENDED_ROOT` from an enclosing run can leak into tests if not stripped in `HOST_MARKERS`. Mitigations: define `ROOT_ENV = "CONCLAVE_UNATTENDED_ROOT"` and `_resolved_root(root)` (`str(root.resolve())`); pass `-e CONCLAVE_UNATTENDED_ROOT=<resolved>` at `new-session` creation time in both `_launch` and `_launch_heartbeat` (single creation-time write, verified by live read-back); resolve session name to immutable tmux `session_id` (`$N`) via `list-sessions -F "#{session_name}\t#{session_id}"` in `_inspect_session` returning distinct `absent`, `present(sid, root_or_none)`, or `error(reason)` states, reading `show-environment -t <sid> CONCLAVE_UNATTENDED_ROOT` with `rstrip("\r\n")` and targeting every `list-panes`, `set-environment`, and `kill-session` strictly at `-t <sid>` (confirmed `absent` is a no-op); fail closed on `error` for both marked and unmarked `stop`; require `recorded_root == expected_root` for unmarked `stop`, and for marked `stop` with an untagged legacy session require independent pane evidence (`marker["pgid"]` or `/proc/<pid>/environ` `CONCLAVE_UNATTENDED_TAG` for `run_session`; `/proc/<pid>/cmdline` `--root <expected_root>` for `heartbeat`); inspect both targets before destructive work in `stop` (refusing before guard/process/claim/marker changes when `run_session` is refused, and leaving foreign `heartbeat` untouched while reporting partial outcome and keeping `MARKER` if recording/handoff fails); extend ownership verification to `_launch_heartbeat` recovery; add `CONCLAVE_UNATTENDED_ROOT` to `HOST_MARKERS` in `test_run.py`.

**Corrected 2026-12-07 (plan review db568c93):** folded all 6 Astra plan-review findings into §9: (1) distinguish `absent`, `present(sid, root_or_none)`, and `error` so query failures always fail closed and marked untagged legacy sessions require independent pane evidence (`pgid`/`CONCLAVE_UNATTENDED_TAG` or heartbeat `--root` cmdline); (2) bind lookup and every mutation to immutable tmux `session_id` (`$N`) and treat confirmed `absent` as a no-op; (3) enforce ownership inside `_launch_heartbeat` recovery and keep `MARKER` when handoff is refused; (4) inspect both targets upfront in `stop` with explicit mixed-ownership behavior and diagnostics; (5) name `StopCheckoutScope` explicitly in `Test checkpoint` and test both production launch paths on live tmux plus trailing-space, unreadable-tag, TOCTOU replacement, legacy marked, mixed-ownership, and disk-full recovery cases; (6) use a single creation-time `new-session -e` write for `CONCLAVE_UNATTENDED_ROOT` (verified on tmux 3.6a).

**Build order:**

1. Add `ROOT_ENV = "CONCLAVE_UNATTENDED_ROOT"`, `_resolved_root`, `_inspect_session`, `_legacy_run_session_owned`, `_legacy_heartbeat_owned`, and `_check_session_ownership` to `kits/unattended/templates/scripts/unattended-run.py`; pass `-e CONCLAVE_UNATTENDED_ROOT=<resolved>` at `new-session` creation in `_launch` and `_launch_heartbeat`; enforce `session_id`-bound ownership checks in `_launch_heartbeat` and upfront in `stop` (refusing before destructive work on foreign/error `run_session`, leaving foreign/error `heartbeat` untouched, keeping `MARKER` if recovery handoff is refused, and treating confirmed `absent` as a no-op). Done when: all ownership, TOCTOU, legacy, mixed-ownership, and recovery-handoff invariants hold.
2. Add `CONCLAVE_UNATTENDED_ROOT` to `HOST_MARKERS` and add `StopCheckoutScope` in `kits/unattended/templates/scripts/tests/test_run.py` covering mocked unit tests and live tmux tests (both production launch paths `_launch` and `_launch_heartbeat` with live read-back, foreign refusal, unmarked same-checkout stop, symlinked and trailing-space paths, unreadable/error tag, TOCTOU replacement between lookup and mutation, legacy marked run, mixed ownership, and disk-full recovery refusal). Done when: the Test checkpoint passes.

- [x] Record the resolved checkout path on every tmux session started by `kits/unattended/templates/scripts/unattended-run.py` and make `stop` refuse to kill an unmarked session whose recorded checkout differs from the current repo root. Done when: `stop` kills this checkout's session and leaves another checkout's same-profile session running. Cheaper substitute: refusing `stop` whenever no marker exists even for the same checkout. Source: `todo/findings.md:21`.
- [x] Add a regression test in `kits/unattended/templates/scripts/tests/test_run.py` simulating two checkouts sharing a profile name and verifying `stop` from checkout B leaves checkout A's tmux session untouched. Done when: the test fails before the fix and passes after it. Cheaper substitute: checking only string formatting of the session name. Source: `todo/findings.md:21`.
- [x] Commit: `unattended: scope stop to this checkout tmux session (D06 T04 §9)`

**Test checkpoint:** `python -B -m unittest -v kits.unattended.templates.scripts.tests.test_run.StopCheckoutScope` exits 0 and `python scripts/todo-graph.py validate` exits 0.

> **Verified:** 2026-12-07 | §9 | a41cfe8505a64be720965a40e0e288b37e75fae6
> **Review:** `docs/reviews/d06-t04-s9.json`

## 10. Bound test_review_dispatch linger wait and timeout tree

> **Started:** 2026-12-07T11:08Z

In `kits/reviewer/templates/scripts/tests/test_review_dispatch.py`, the outer test timeout (`Harness.dispatch` `subprocess.run(..., timeout=60)`) kills only the dispatcher process and not the fake reviewer's own session/process tree, and the `linger` fixture waits without a bound for its helper's ready signal. Bound the `linger` ready wait with a hard deadline and exit check, tear down the entire process tree (dispatcher, fake reviewer sessions, and children) on outer timeout and teardown, sync via `forge.py self-sync`, and add regression tests.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Platforms: Windows 11 and Linux/WSL running `kits/reviewer/templates/scripts/tests/test_review_dispatch.py` and its self-synced copy `scripts/tests/test_review_dispatch.py`. Failure/orphan vectors: (1) in `FAKE_CLI` `mode == "linger"`, `while not os.path.exists(ready): time.sleep(0.05)` loops forever if the `holder` subprocess crashes, exits early, or hangs before creating `ready`, and never kills/reaps `holder` on deadline expiry; (2) in `Harness.dispatch`, `subprocess.run(..., timeout=60)` terminates only the direct `review-dispatch.py` child on timeout, leaving the fake reviewer (launched in its own POSIX session via `start_new_session=True`, or via `.cmd` wrapper on Windows) and its spawned grandchildren (`sleepchild`/`orphan`/`linger`) alive; (3) killing a process group carelessly on POSIX (`os.killpg`) could kill the test runner's own process group if a child shares `os.getpgid(0)`, and on Windows spawning `taskkill` without `CREATE_NO_WINDOW` flashes console windows; (4) editing only the kit template without `python forge.py self-sync` breaks SDK self-sync parity. Mitigations: in `FAKE_CLI`, record the fake reviewer's own PID to `FAKE_REVIEWER_PID` (append-mode per invocation) and in `mode == "linger"` record `holder.pid` to `FAKE_CHILD_PID`, poll with a monotonic deadline (`FAKE_LINGER_READY_TIMEOUT`, default 10s), check `proc.poll() is not None`, and on timeout kill+reap `holder` before exiting nonzero with a clear stderr message; add `kill_process_tree(pid)` (Windows `taskkill /F /T /PID` with `CREATE_NO_WINDOW`; POSIX `os.killpg` only when `pgid != os.getpgid(0)` plus `os.kill(pid, SIGKILL)`); replace `subprocess.run` in `Harness.dispatch` with `Popen` + optional `outer_timeout=60` (`start_new_session=True` on POSIX, Win32 Job Object `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` + `taskkill /T` on Windows) that tears down dispatcher + all `FAKE_REVIEWER_PID` + `FAKE_CHILD_PID` trees on timeout/exception and in `Harness.tearDown`; sync via `python forge.py self-sync`.

**Build order:**

1. Bound the `linger` ready-signal wait in `FAKE_CLI` (`kits/reviewer/templates/scripts/tests/test_review_dispatch.py`) with a monotonic deadline (`FAKE_LINGER_READY_TIMEOUT`, default 10s), early-exit detection (`proc.poll() is not None`), helper PID recording (`FAKE_CHILD_PID`), and kill+reap on timeout, plus record each fake reviewer PID to `FAKE_REVIEWER_PID`. Done when: a dead or hung `linger` helper fails promptly with a clear timeout/exit diagnostic and leaves no surviving helper process.
2. Add `kill_process_tree(pid)`, Windows Job Object + `taskkill /T` (`CREATE_NO_WINDOW`) and POSIX `start_new_session`/`killpg` outer-timeout tree teardown in `Harness.dispatch(..., outer_timeout=60)` and `Harness.tearDown`, add regression tests matching `-k linger` proving bounded ready wait (dead and hung helpers) and whole-tree cleanup on outer timeout (both fake reviewer and `sleepchild` grandchild dead), and run `python forge.py self-sync`. Done when: the Test checkpoint passes on Windows and WSL.

- [x] Bound the `linger` fixture ready-signal wait in `kits/reviewer/templates/scripts/tests/test_review_dispatch.py` with an explicit deadline so a dead helper fails promptly instead of hanging indefinitely. Done when: the helper exits with a clear timeout failure if the ready signal never arrives. Cheaper substitute: raising a longer sleep without a deadline check. Source: `todo/findings.md:21`.
- [x] Update the outer timeout and teardown path in `kits/reviewer/templates/scripts/tests/test_review_dispatch.py` to terminate the entire child process tree (both dispatcher and fake reviewer children) on timeout and teardown, then run `python forge.py self-sync`. Done when: no fake reviewer child process survives after timeout or test teardown, and a regression test proves both bounded wait and tree cleanup. Cheaper substitute: calling `proc.kill()` on the direct child only. Source: `todo/findings.md:21`.
- [x] Commit: `reviewer: bound test_review_dispatch linger wait and tree teardown (D06 T04 §10)`

**Test checkpoint:** `python -B -m unittest -v kits.reviewer.templates.scripts.tests.test_review_dispatch -k linger` and `python -B -m unittest tests.test_forge -k self_sync` both exit 0.

> **Verified:** 2026-12-07 | §10 | 96d06c93e797a3a8e4f49f6ace2a08eb5122e910
> **Review:** `docs/reviews/d06-t04-s10.json`

## 11. Pinned review of f630393 mark and campaign shortcuts

> **Started:** 2026-12-07T12:25Z

Commit `f630393` (green Conclave mark, `campaign-icon.py`, and the two campaign shortcuts) landed without a pinned cross-family review (`todo/findings.md:7`). Run the requested pinned review with `--base f630393~1 --candidate f630393`, verify every finding against today's repository, fix any still-live in-scope defect with a regression test, and record the outcome.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Commit `f6303931d767298aa9186ebd85f83e696031dad2` added `campaign-icon.py` (stdlib PNG/SVG/ICO renderer, later moved to `kits/launchers/templates/scripts/campaign-icon.py` in `ca8c3696`), updated `scripts/start-run.ps1` (campaign launcher and Windows shortcut installer), updated `tests/test_start_run.py` and `test_campaign_icon.py`, and replaced brand assets under `assets/brand/`. Attack/failure vectors: (1) unreviewed image/SVG/ICO parsing or file-write bugs in `campaign-icon.py` (malformed PNG chunks, unbounded allocations, non-atomic writes, path traversal or unchecked dimensions); (2) shell/PowerShell argument injection, unquoted paths, or unsafe shortcut generation in `scripts/start-run.ps1`; (3) silently skipping or misclassifying a finding from the `f630393` review as "superseded" without verifying the actual current `HEAD` code at `kits/launchers/templates/scripts/campaign-icon.py` and `scripts/start-run.ps1`; (4) failing to run affected test suites (`kits/launchers/templates/scripts/tests/test_campaign_icon.py`, `tests/test_start_run.py`) after any fix. Mitigations: dispatch the pinned cross-family reviewer (`review-dispatch.py` via `review-prompt.py --kind round --base f630393~1 --candidate f6303931d767298aa9186ebd85f83e696031dad2`) into `docs/reviews/06-global/D06-T04-s11-f630393.md`; verify every finding line-by-line against current `HEAD` (accounting for the move to `kits/launchers/templates/scripts/campaign-icon.py`); fix every still-live P1/P2 defect at its owning layer with a regression test, and record a per-finding disposition table (live fix commit SHA or verified superseding commit SHA + current `HEAD` evidence) in `docs/reviews/06-global/D06-T04-s11-f630393.md` and `docs/reviews/06-global/D06-T04-s11.md`; run all affected tests and standard three-pass review before stamping.

**Build order:**

1. Inspect `git show --stat f630393` and run the pinned cross-family review on `--base f630393~1 --candidate f6303931d767298aa9186ebd85f83e696031dad2` into `docs/reviews/06-global/D06-T04-s11-f630393.md`. Done when: the pinned review findings and verdict for `f630393` are recorded in `docs/reviews/06-global/D06-T04-s11-f630393.md`.
2. Verify every finding from `docs/reviews/06-global/D06-T04-s11-f630393.md` against current `HEAD` (`kits/launchers/templates/scripts/campaign-icon.py`, `scripts/start-run.ps1`, `assets/brand/`), fix every still-live P1/P2 defect at its owning layer with a regression test (running `test_campaign_icon` and `test_start_run`), record per-finding dispositions with verified commit SHAs, and close out `D06 T04 §11` through standard review and stamp. Done when: the Test checkpoint passes.

- [x] Dispatch the pinned cross-family review for `f630393` (`--base f630393~1 --candidate f630393`) and record it in `docs/reviews/06-global/D06-T04-s11-f630393.md`. Done when: the review artifact records the reviewer verdict and findings for `f630393`. Cheaper substitute: reading the diff without dispatching the pinned reviewer. Source: `todo/findings.md:7`.
- [x] Verify every finding from `docs/reviews/06-global/D06-T04-s11-f630393.md` against current `HEAD`, fix any still-live defect in `campaign-icon.py` or the campaign shortcuts with a regression test, or note the fixing commit SHA if already superseded. Done when: zero unaddressed live P1/P2 findings remain from `f630393` and all affected tests pass. Cheaper substitute: recording findings without checking whether they are still live on `HEAD`. Source: `todo/findings.md:7`.
- [x] Commit: `todo: complete pinned review of f630393 (D06 T04 §11)`

**Test checkpoint:** `docs/reviews/06-global/D06-T04-s11-f630393.md` exists with a recorded pinned-reviewer verdict for `f630393`, every live finding is fixed with passing tests, and `python scripts/todo-graph.py validate` exits 0.

> **Verified:** 2026-12-07 | §11 | 976ca448f52619283feb25f4ac2fd2a6915a3141
> **Review:** `docs/reviews/d06-t04-s11.json`

## 12. Triage open findings lines 28 to 35 in todo/findings.md

> **Started:** 2026-12-07T14:04Z

Five open entries were added to `todo/findings.md` after `3435bbf9` (lines 28, 29, 31, 33, and 35), including `design_watch.py` trust caching, smart-mechanics follow-up review, `--effort` cleanup in hand-written launchers, `D00 T05 §3` capped P1 items, and `todo_graph.py` `three_pass_ok` P1/P2 items. Triage every one of those five entries so `todo/findings.md` reaches zero open entries and `TODO-04-findings-triage.md` meets its whole-file Outcome.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** `D06 T04 §12` edits `todo/findings.md`, `todo/06-global/TODO-04-findings-triage.md`, and the generated `todo/implementation-plan.md` projection. Attack/failure vectors: (1) silently dropping or misclassifying a still-live P1/P2 defect in `todo/findings.md` lines 28-35 without verifying `HEAD` and `.private/` code; (2) mutating or paraphrasing the original text of a struck line in `todo/findings.md` instead of preserving it verbatim inside `- ~~...~~`; (3) printing or committing private overlay deny-list terms, secrets, or owner-specific paths while referencing `.private/` or external repos; (4) introducing malformed TODO sections (missing fields, `> 88` char titles, `> 120` char table rows, broken `Depends On`, or stale `todo/implementation-plan.md`); (5) leaving any unstruck `- ` line in `todo/findings.md`. Mitigations: verify every entry against current `HEAD` (`scripts/start-run.ps1:160`, `kits/todo/templates/scripts/lib/todo_graph.py:72,999,2046-2079`, `docs/reviews/d00-t05-s9.json`, `git show --stat d68965a2`) and `.private/plugins/agy/powertools/hooks/design_watch.py:231-242` without printing any secret or private path/term; schedule each live in-repo P1/P2 or owner-requested review into its own single-responsibility section (`§16` smart-mechanics `--base fa89d842` round, `§17` `scripts/start-run.ps1` `agy` `--effort` removal and `-<effort>` validation, `§18` `todo_graph.py` `three_pass_ok` 4 P1/P2 items), cite `D00 T05 §9` (`e80fe4e5`, `docs/reviews/d00-t05-s9.json`) for line 33, and decline line 28 (P3 in `.private/` already mitigated by `plan_stat`) with explicit rationale; strike all five lines verbatim inside `- ~~...~~`, run `todo-graph.py plan --sync`, and verify `validate`, `plan --check`, `markdown_table`, `todo-graph.py resolve` on `§16`-`§18`, and zero unstruck lines.

**Build order:**

1. Fact-check lines 28, 29, 31, 33, and 35 of `todo/findings.md` against current `HEAD` and `.private/` (without printing secrets or private deny-list values). Done when: each entry is classified as already fixed (with SHA), fixed directly with a regression test, declined with rationale, or scheduled into a new single-responsibility section.
2. Add any needed single-responsibility sections to `todo/06-global/TODO-04-findings-triage.md`, strike lines 28, 29, 31, 33, and 35 verbatim inside `- ~~...~~` with their dispositions, and sync `todo/implementation-plan.md`. Done when: the Test checkpoint passes and `grep -cE '^- [^~]' todo/findings.md` prints 0.

- [x] Triage `todo/findings.md` lines 28, 29, and 31 (`design_watch.py` trust caching, smart-mechanics `--base fa89d842` round, and `--effort` removal from `scripts/start-run.ps1` / hand-written launchers): verify each against `HEAD`, fix small repo-local defects or schedule dedicated sections, and strike each line verbatim with its disposition. Done when: lines 28, 29, and 31 are struck with verified SHAs, section IDs, or rationales. Cheaper substitute: striking live repo defects without fixing or scheduling them. Source: `todo/findings.md` lines 28-31.
- [x] Triage `todo/findings.md` lines 33 and 35 (`D00 T05 §3` three remaining P1 items in `review-dispatch.py` and `three_pass_ok` P1/P2 items in `todo_graph.py`): verify against `HEAD`, schedule each still-live P1/P2 defect in its own single-responsibility section in `todo/06-global/TODO-04-findings-triage.md`, and strike lines 33 and 35 verbatim with their section IDs. Done when: lines 33 and 35 are struck, every scheduled section resolves via `todo-graph.py resolve`, and `todo/findings.md` has 0 unstruck `- ` lines. Cheaper substitute: declining P1 review/stamp defects without scheduling them. Source: `todo/findings.md` lines 33-35.
- [x] Commit: `todo: triage findings lines 28 to 35 (D06 T04 §12)`

**Test checkpoint:** `python scripts/todo-graph.py validate`, `python scripts/todo-graph.py plan --check`, `python -B -m unittest tests.test_forge -k markdown_table`, and `python -c "import pathlib; lines=pathlib.Path('todo/findings.md').read_text(encoding='utf-8').splitlines(); bad=[i+1 for i,l in enumerate(lines) if l.startswith('- ') and not l.startswith('- ~~')]; assert not bad, bad; print('OK 0 unstruck in whole file')"` all exit 0.

> **Verified:** 2026-12-07 | §12 | 26754ddfcd2cf7ca2ec1f4a5451afefffb730c78
> **Review:** `docs/reviews/d06-t04-s12.json`

## 13. Fail closed on unreadable /proc environ in _pgid_for_cleanup

> **Started:** 2026-12-07T15:17Z

In `kits/unattended/templates/scripts/unattended-run.py:624`, `_pgid_for_cleanup` catches `OSError` when reading `/proc/<pgid>/environ` and returns the recorded `pgid` without verifying the run's tag. On a same-boot Linux/WSL host where the numeric PGID was recycled to an unrelated process whose environment is unreadable (`PermissionError` / non-dumpable), recovery can signal that unrelated process group. Verify group membership and run-tag ownership across `/proc` (failing closed to `None` when identity cannot be proven) and add a regression test.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Platforms: Linux/WSL for live `/proc` process-group cleanup (`kits/unattended/templates/scripts/unattended-run.py`); Windows 11 and Linux/WSL for mocked unit tests in `kits/unattended/templates/scripts/tests/test_run.py`. Attack/failure vectors: (1) on a same-boot host where numeric `marker["pgid"]` was recycled to an unrelated non-dumpable or other-user process whose `/proc/<pgid>/environ` raises `PermissionError`, `_pgid_for_cleanup` currently catches `OSError` and returns `pgid`, causing `end_run_processes` to `os.killpg(pgid, SIGKILL)` an unrelated process group; (2) when `/proc` is unavailable or unreadable (`OSError` on `os.listdir("/proc")`), failing open would also signal an unverified PGID; (3) when the group leader has legitimately exited (`FileNotFoundError` on `/proc/<pgid>/environ`) while a tagged child remains alive in that process group, blindly returning `None` on leader `OSError` would skip group cleanup; (4) parsing `/proc/<pid>/stat` with naive `.split()` breaks when `comm` contains spaces or parentheses; (5) trusting another user's `/proc/<pid>/environ` without checking `st_uid == os.getuid()` could allow cross-user tag spoofing; (6) a malformed or non-positive `pgid` or missing `session` in `marker`, or `pgid == os.getpgrp()`, could cause invalid or self-targeted `killpg`. Mitigations: validate `pgid` (positive non-bool `int`, `!= os.getpgrp()` on POSIX) and non-empty `session`; keep the pre-boot check (`started < boot` -> `None`); read `/proc/<pgid>/environ` first (if readable, return `pgid` if `TAG=<session>` is present, else `None` immediately); on `OSError` reading `/proc/<pgid>/environ`, scan `/proc` via `os.listdir("/proc")` (failing closed to `None` on `OSError`), parse each numeric PID's `pgrp` from `/proc/<pid>/stat` after `rpartition(")")[2].split()[2]`, verify `pgrp == pgid` and same UID (`st_uid == os.getuid()` when `os.getuid` exists) and `TAG=<session>` in `/proc/<pid>/environ`, returning `pgid` only when a live readable same-UID member proves ownership, otherwise failing closed to `None`.

**Build order:**

1. Inspect `_pgid_for_cleanup` and `end_run_processes` in `kits/unattended/templates/scripts/unattended-run.py` alongside `kits/unattended/templates/scripts/tests/test_run.py`. Done when: the `OSError` fallback path and existing PGID cleanup tests are confirmed.
2. Tighten `_pgid_for_cleanup` so an unreadable `/proc/<pgid>/environ` fails closed (checking whether any readable member of that PGID carries the run's tag, otherwise returning `None`), and add a regression test in `kits/unattended/templates/scripts/tests/test_run.py`. Done when: the Test checkpoint passes.

- [x] Update `_pgid_for_cleanup` in `kits/unattended/templates/scripts/unattended-run.py` so `OSError` on `/proc/<pgid>/environ` never blindly returns the recorded `pgid` without proving this run's tag on a member of that group (distinguishing an exited leader with tagged children from a recycled unrelated PGID). Done when: an unreadable `/proc/<pgid>/environ` with no tagged group member returns `None`. Cheaper substitute: returning `pgid` on every `OSError` and risking `SIGKILL` on a recycled group. Source: `todo/findings.md:18`.
- [x] Add regression tests in `kits/unattended/templates/scripts/tests/test_run.py` covering both an unreadable recycled PGID (returns `None`) and an exited leader with a live tagged child (still cleans up). Done when: the new tests fail before the fix and pass after it. Cheaper substitute: testing only the boot-time check. Source: `todo/findings.md:18`.
- [x] Commit: `unattended: fail closed on unreadable /proc environ in _pgid_for_cleanup (D06 T04 §13)`

**Test checkpoint:** `python -B -m unittest -v kits.unattended.templates.scripts.tests.test_run -k pgid` exits 0 and `python scripts/todo-graph.py validate` exits 0.

> **Verified:** 2026-12-07 | §13 | 4337d401c4eb3bb860544b366140072266235289
> **Review:** `docs/reviews/d06-t04-s13.json`

## 14. Audit fleet kit adoption and close drift on lines 8 and 9

`todo/findings.md` lines 8 and 9 record the 2026-11-12 drift gaps and the 2026-11-16 owner decision: Impossible OS left the fleet registry, Bosun is exempt, RasterFold must adopt the current kits (`record`, `update` for missing files including the no-restart guard and launcher templates, and `update --kit-new` for hand merges) after its unattended campaign ends (never while it runs), and Office and Isotone need drift measurement in the effective TOML fleet registry (`[[projects]]` in `.private/local.toml` and `.conclave/local.toml`, loaded by `forge.py` `load_projects`). This section stays open until RasterFold's adoption is actually completed and verified (if RasterFold's campaign is still live, pause or park this section rather than closing it with a deferment).

**Phase:** 10
**Needs:** none
**Surface:** no

**Build order:**

1. Inspect the effective TOML fleet registry (`[[projects]]` in `.private/local.toml` and `.conclave/local.toml`, loaded by `forge.py` `load_projects`), run `python forge.py drift`, and check whether RasterFold's unattended campaign is idle (`campaign_guard.py` / run marker) and whether Office and Isotone are registered and recorded. Done when: current drift rows for RasterFold, Office, and Isotone and RasterFold's idle state are verified.
2. Only after RasterFold's campaign is confirmed idle, run `forge.py record`, `forge.py update`, and `forge.py update --kit-new` so RasterFold carries the no-restart guard and launcher templates, apply every adoption-related hand merge and record it with `forge.py record --merged` (clearing its `.kit-new` sibling), and ensure Office and Isotone appear in the effective TOML `[[projects]]` registry with verified kit records and drift rows (leaving Impossible OS absent and Bosun exempt). Done when: the Test checkpoint passes with verified RasterFold adoption and zero remaining `need a merge` files (never closing while RasterFold is still live).

- [ ] Inspect the effective TOML fleet registry (`[[projects]]` in `.private/local.toml` and `.conclave/local.toml`), confirm Impossible OS is absent and Bosun remains exempt, run `python forge.py drift`, and verify whether RasterFold's campaign is idle (never mutating a live campaign; leave this section open if RasterFold is still running). Done when: `load_projects` / `forge.py drift` output for RasterFold, Office, and Isotone is captured and RasterFold is confirmed idle. Cheaper substitute: editing a legacy `.conclave/projects.json` file or assuming drift cleared without running `forge.py drift`. Source: `todo/findings.md:8,9`.
- [ ] Complete RasterFold kit adoption (`record`, `update`, `update --kit-new` for the no-restart guard and launcher templates, then applying every hand merge and recording it through `forge.py record --merged` so no `.kit-new` copy remains) once RasterFold is confirmed idle, ensure Office and Isotone are present in the effective TOML `[[projects]]` registry with measured kit records, and verify each target project's own drift row and adoption evidence (independent of any unrelated project's drift exit code). Done when: RasterFold's own `forge.py drift` entry shows zero unrecorded, zero missing, and zero `need a merge` files (with the no-restart guard and launcher templates installed) and Office and Isotone appear in the effective TOML registry with measured drift rows. Cheaper substitute: closing this section with a live-campaign deferment, leaving `.kit-new` hand merges unrecorded, or citing reviewer-only sections (`D00 T05 §8`, `D00 T06 §14`). Source: `todo/findings.md:8,9`.
- [ ] Commit: `todo: verify fleet kit adoption and drift coverage (D06 T04 §14)`

**Test checkpoint:** `python forge.py drift` reports RasterFold with zero unrecorded, zero missing, and zero `need a merge` files (every hand merge applied and recorded via `forge.py record --merged`, with no-restart guard and launcher templates installed), confirms Office and Isotone appear in the effective TOML `[[projects]]` registry (`.private/local.toml` / `.conclave/local.toml`) with measured drift rows and Impossible OS absent, and `python scripts/todo-graph.py validate` exits 0.

## 15. Hold heartbeat stall count while background task is RUNNING

> **Started:** 2026-12-07T06:50Z

In `kits/todo/templates/scripts/campaign_guard.py`, `fingerprint()` sees no repository tree change while an Antigravity session waits on its own long-running `RUNNING` background check (for example `bosun run -- python3 tools/prove.py .`), and `kits/todo/skill-patches/agents/process-plan/SKILL.md.json` (generated into `kits/todo/templates/.agents/skills/process-plan/SKILL.md`) unconditionally runs `campaign_guard.py heartbeat-still` at heartbeat step 5, ending runs as `end: stall` after ~60 minutes. Update `campaign_guard.py` and the `process-plan` agents skill-patch (never the generated copy directly) so the heartbeat holds the stall count while a session-owned background task is `RUNNING`, bounded by a hard ceiling, regenerate via `forge.py skill-copies` and `forge.py self-sync`, and add regression tests.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** `campaign_guard.py heartbeat-still` runs on Windows and Linux/WSL hosts against `build/claude-campaign-guard.json` and `build/claude-campaign-state.json` under the repo lock. Attack/failure vectors: (1) a wedged or infinitely hung background task could keep a dead run alive forever if `--active-task` disabled stall detection without a hard ceiling; (2) a stuck session rotating fake `--active-task` IDs on every tick could reset the hold timer if `bg_hold_since` reset on task-ID change without real tree progress; (3) an already twice-tripped run (`trips >= 2` from Stop hook) could be rescued by passing `--active-task`; (4) malformed CLI arguments (blank/whitespace/control-char `--active-task`, non-positive or non-integer `--max-hold-minutes`, unknown flags) or corrupted/non-numeric/future `bg_hold_since` in state JSON could crash or bypass the ceiling; (5) editing the generated `.agents/skills/process-plan/SKILL.md` directly instead of `kits/todo/skill-patches/agents/process-plan/SKILL.md.json` would break `forge.py skill-copies --check`. Mitigations: anchor `bg_hold_since` to the unchanged fingerprint window (never resetting when `active_task` changes without real fingerprint progress, clearing `bg_hold_since`/`bg_hold_task`/`bg_hold_ticks` only on real fingerprint change in both `heartbeat_still` and `stop_hook`); enforce a strict hard ceiling `MAX_BACKGROUND_HOLD_MINUTES = 120` (overrideable via `--max-hold-minutes N` or `CAMPAIGN_MAX_BACKGROUND_HOLD_MINUTES`, requiring positive integer `>= 1`) after which ticks advance `hb_still` normally to `trip 1` and `end: stall`; keep `trips >= 2` immediately ending as `stall` even with `--active-task`; treat missing/corrupt/future `bg_hold_since` safely (clamping future timestamps to `now` so a clock jump or forged future value never extends the ceiling); validate `--active-task`, `--max-hold-minutes`, and allowed CLI options strictly; edit only `kits/todo/skill-patches/agents/process-plan/SKILL.md.json` and regenerate via `forge.py skill-copies` and `forge.py self-sync`.

**Build order:**

1. Add bounded background-task hold support (`MAX_BACKGROUND_HOLD_MINUTES = 120`, `--active-task`, `--max-hold-minutes`, fingerprint-anchored `bg_hold_since` cleared only on real tree progress in `heartbeat_still` and `stop_hook`, strict CLI validation) to `kits/todo/templates/scripts/campaign_guard.py`. Done when: `heartbeat-still --active-task <id>` returns `held` without advancing `hb_still` before the ceiling, advances to `trip 1` and `end: stall` once the ceiling is reached (even across rotating task IDs), and still ends immediately when `trips >= 2`.
2. Update `kits/todo/skill-patches/agents/process-plan/SKILL.md.json` (step 5 of the Antigravity heartbeat prompt) to pass `--active-task <task id>` while a session-owned background task is `RUNNING` and treat `held` alongside `progress`/`still`, run `python forge.py skill-copies` and `python forge.py self-sync`, and add regression tests in `tests/test_campaign_guard.py` (matching `-k heartbeat`). Done when: the Test checkpoint passes.

- [x] Update `kits/todo/templates/scripts/campaign_guard.py` (`heartbeat-still`) so a heartbeat tick that observes a session-owned `RUNNING` background task holds the stall counter instead of advancing `hb_still`, subject to an explicit hard ceiling (or `bosun` timeout) so a permanently hung task still ends as `stall`, then run `python forge.py self-sync`. Done when: waiting on a `RUNNING` check past 30 minutes does not trip `trip 1` or `end: stall`, while exceeding the hard ceiling still ends the run. Cheaper substitute: disabling `heartbeat-still` completely without a hard ceiling. Source: Watcher finding 2026-12-06.
- [x] Update `kits/todo/skill-patches/agents/process-plan/SKILL.md.json` (never editing the generated `.agents/` copy directly) so heartbeat step 5 passes the active-task hold signal when a session-started background task is `RUNNING`, run `python forge.py skill-copies` and `python forge.py self-sync`, and add regression tests in `tests/test_campaign_guard.py`. Done when: `forge.py skill-copies --check` and the new `tests/test_campaign_guard.py` tests pass. Cheaper substitute: editing `kits/todo/templates/.agents/skills/process-plan/SKILL.md` directly and breaking `skill-copies --check`. Source: Watcher finding 2026-12-06.
- [x] Commit: `todo: hold heartbeat stall count while background task is RUNNING (D06 T04 §15)`

**Test checkpoint:** `python -B -m unittest -v tests.test_campaign_guard -k heartbeat`, `python forge.py skill-copies --check`, `python -B -m unittest tests.test_forge -k self_sync`, and `python scripts/todo-graph.py validate` all exit 0.

> **Verified:** 2026-12-07 | §15 | 98bf5d4631c746f0e41e33b596d8d76f14fc0581
> **Review:** `docs/reviews/d06-t04-s15.json`

## 16. Run follow-up smart-mechanics review round from fa89d842

> **Started:** 2026-12-07T17:13Z

The smart-mechanics review (`docs/reviews/06-global/2026-11-28-smart-mechanics.md`) stopped after round 9 by owner decision (`todo/findings.md:29`), with instructions to run one more round with `--base fa89d842` on the pushed tip (`d68965a2`) and file what it finds. Run that pinned cross-family round into `docs/reviews/06-global/D06-T04-s16-smart-mechanics.md`, verify every finding against `HEAD` (`tests/test_agy_design_watch.py`) and `.private/` (without printing secrets), file every still-live finding (matching the owner's stop-and-file decision), and record a per-finding disposition table.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** `D06 T04 §16` dispatches the pinned cross-family reviewer on historical range `fa89d842..d68965a2c9ec2b9385c4b29c60706411fdedd161` and files verified live findings per the owner's stop-and-file decision (`todo/findings.md:29`). Attack/failure vectors: (1) accepting a forged or mismatched review record whose reviewer, candidate SHA (`d68965a2c9ec2b9385c4b29c60706411fdedd161`), or prompt base (`fa89d842`) does not match; (2) mutating the captured reviewer reply in `docs/reviews/06-global/D06-T04-s16-smart-mechanics.md` and breaking its recorded digest; (3) silently dropping a live finding (public or private-overlay) without checking current `HEAD` and the private overlay, or failing to file each live finding cleanly; (4) disclosing private-overlay file locators, secrets, or deny-list values in public review records or `todo/` files; (5) omitting the disposition table from either `docs/reviews/06-global/D06-T04-s16-smart-mechanics.md` or `docs/reviews/06-global/D06-T04-s16.md`, or exceeding the 120-char Markdown table limit. Mitigations: build the historical prompt via `scripts/review-prompt.py --kind round --base fa89d842 --candidate d68965a2c9ec2b9385c4b29c60706411fdedd161 --governing AGENTS.md --out <prompt>` and dispatch independently via `scripts/review-dispatch.py --writer agy --writer-model gemini-4-neon-medium --kind round --candidate d68965a2c9ec2b9385c4b29c60706411fdedd161 --prompt <prompt> --record docs/reviews/06-global/D06-T04-s16-smart-mechanics.md`; verify reviewer, candidate, and verdict match; keep the captured reply byte-for-byte intact; reconcile every numbered finding (P1, P2, and P3) against `HEAD` and the private overlay without publishing any private path locator or secret; file every still-live finding (in `todo/06-global/TODO-04-findings-triage.md` for public SDK work or `todo/findings.md` / tracked disposition as appropriate, noting owner stop-and-file scope) or cite the verified superseding commit SHA / disproof; append identical `<= 120`-char disposition tables to both `docs/reviews/06-global/D06-T04-s16-smart-mechanics.md` (outside the captured reply) and `docs/reviews/06-global/D06-T04-s16.md`; run `markdown_table` and `todo-graph.py validate`.

**Build order:**

1. Build the historical prompt (`python scripts/review-prompt.py --kind round --base fa89d842 --candidate d68965a2c9ec2b9385c4b29c60706411fdedd161 --governing AGENTS.md --purpose "<smart-mechanics follow-up with range header and symbol-only overlay citations>" --out <scratch-prompt>`) and dispatch the pinned reviewer into a scratch capture first (`python scripts/review-dispatch.py --writer <writer> --writer-model <model> --kind round --candidate d68965a2c9ec2b9385c4b29c60706411fdedd161 --prompt <scratch-prompt> --record <scratch-capture>`), inspect the full capture to verify zero deny-list or private-overlay path disclosures and bound range `fa89d842..d68965a2c9ec2b9385c4b29c60706411fdedd161`, then publish byte-for-byte to `docs/reviews/06-global/D06-T04-s16-smart-mechanics.md`. Done when: the reviewer's reply, range, and verdict are recorded byte-for-byte with verified digest.
2. Reconcile every numbered finding against `HEAD` and `.private/`, file each still-live finding (as an open section or tracked finding, per the owner's "file what it finds" directive) or cite the superseding commit/rationale, and record the per-finding disposition table in both `docs/reviews/06-global/D06-T04-s16-smart-mechanics.md` (outside the captured reply) and `docs/reviews/06-global/D06-T04-s16.md`. Done when: the Test checkpoint passes.

- [x] Build the `--base fa89d842 --candidate d68965a2c9ec2b9385c4b29c60706411fdedd161` prompt and dispatch the pinned reviewer (`--writer`, `--writer-model`, `--prompt`) into `docs/reviews/06-global/D06-T04-s16-smart-mechanics.md`. Done when: the artifact records the reviewer verdict and findings byte-for-byte. Cheaper substitute: reading `d68965a2` without dispatching the pinned reviewer. Source: `todo/findings.md:29`.
- [x] Verify every finding against `HEAD` and `.private/`, file every still-live finding (never silently dropping public or private-overlay defects), and append the per-finding disposition table in both review records. Done when: every numbered finding has a verified filed/superseded/disproved disposition and `todo-graph.py validate` passes. Cheaper substitute: dropping findings without checking `HEAD` and `.private/`. Source: `todo/findings.md:29`.
- [ ] Commit: `todo: complete smart-mechanics follow-up review from fa89d842 (D06 T04 §16)`

**Test checkpoint:** `docs/reviews/06-global/D06-T04-s16-smart-mechanics.md` holds the pinned reviewer verdict and disposition table, `python -B -m unittest tests.test_forge -k markdown_table` exits 0, and `python scripts/todo-graph.py validate` exits 0.

## 17. Remove --effort from agy launch in scripts/start-run.ps1

> **Started:** 2026-12-07T17:52Z

`scripts/start-run.ps1:207` still passes `--effort=$Effort` to `agy` for non-Orchestrator models, which `agy 1.5.20` rejects with `failed to apply model override: --effort is not supported for model "gemini-4-neon-medium"` because Antigravity carries effort in the model name (`-<effort>` suffix). Remove `--effort` from `agy` invocations in `scripts/start-run.ps1`, compose the default `agy` model as `gemini-4-neon-$Effort`, validate that explicit non-Orchestrator `agy` models carry a valid lowercase `-<effort>` suffix (refusing missing/invalid suffixes, whitespace/NUL, and explicit `-Effort` mismatches against an explicit `-Model` suffix while preserving Orchestrator handling), update header/inline comments to match, and update `tests/test_start_run.py`.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Platforms: Windows 11 running PowerShell 7 (`pwsh`) and Python 3.11+ (stdlib only) with `agy` CLI (`1.5.20+`). Concurrent writers: single operator-started interactive launcher (`scripts/start-run.ps1`) with no concurrent config mutation. Hostile/special inputs: caller-supplied `-Model` and `-Effort` strings are validated before `-DryRun` and launch so whitespace, NUL bytes, missing/invalid `-<effort>` suffixes, or conflicting explicit `-Model` + `-Effort` pairs fail closed with exit 1 instead of launching `agy` with a broken flag or silently ignoring `-Effort`; Orchestrator models (`gemini-pro-orchestrator` or `gemini-pro-orchestrator-<nonempty>` with no whitespace/NUL) continue to launch without `--effort` and without requiring an effort suffix. Input origin: operator CLI flags and desktop shortcuts written by `-InstallShortcut`.

**Corrected 2026-12-07 (plan review c1844919):** folded all 5 Astra plan-review findings into §17: (1) restricted default Neon composition (`gemini-4-neon-<effort>`) to `low`, `medium`, `high`, and `xhigh` (`kits/unattended/README.md:47`), refusing `-Runner agy -Effort max` without `-Model` with exit 1 while keeping `max` for Claude; (2) added explicit non-Orchestrator override tests (`-Model gemini-4-neon-high` alone and with matching `-Effort high`) asserting full stub arguments and `CONCLAVE_WRITER_MODEL`; (3) narrowed Orchestrator matching to case-sensitive `^gemini-pro-orchestrator($|-.+)$` and added tests for a non-empty variant plus refusal of `gemini-pro-orchestratorX` and `gemini-pro-orchestrator-`; (4) required exit 1, diagnostic output, no preview line, and no stub invocation across both `-DryRun` and launch modes for explicit empty `-Model ''`, whitespace, embedded NUL (constructed inside `pwsh`), uppercase suffix, conflicting flags, and mixed-case `-Effort` lowercase normalization; (5) folded the inspection step into the single verifiable implementation and test step.

**Build order:**

1. Update `scripts/start-run.ps1` (header comments, default `agy` model composition with lowercase `$Effort` and Neon `max` refusal, pre-preview/pre-launch `agy` model and effort validation, removal of `--effort` from `agy` invocations) and `tests/test_start_run.py` (`GeminiRunnerTests` covering full stub arguments, `CONCLAVE_WRITER_MODEL`, Orchestrator boundaries, mixed-case effort, and exit-1 refusal cases in both `-DryRun` and launch modes). Done when: the Test checkpoint passes on Windows with 0 skipped in `GeminiRunnerTests`.

- [x] Remove `--effort` from `agy` invocations in `scripts/start-run.ps1`, compose default `agy` model as `gemini-4-neon-<lowercase-effort>` (refusing `-Effort max` for default Neon while keeping `max` for Claude), validate explicit `agy` model names before `-DryRun` and launch (refusing explicit empty `-Model ''`, whitespace, NUL, invalid/missing/uppercase `-<effort>` suffixes, malformed Orchestrator names, and conflicting explicit `-Model`/`-Effort` with exit 1), and update comments to match. Done when: `scripts/start-run.ps1 -Runner agy` never passes `--effort` to `agy`, composes `gemini-4-neon-<effort>` for `low`/`medium`/`high`/`xhigh`, preserves valid Orchestrator models, and exits 1 with a diagnostic before preview or launch on every invalid combination. Cheaper substitute: removing `--effort` without validating `-<effort>` suffixes, Neon `max`, Orchestrator boundaries, or explicit `-Effort` conflicts. Source: `todo/findings.md:31`.
- [x] Update and add regression tests in `tests/test_start_run.py` (`GeminiRunnerTests`) asserting full stub `agy` arguments (zero `--effort`) and `CONCLAVE_WRITER_MODEL` for default, `-Effort high`, mixed-case `-Effort High`, explicit `-Model gemini-4-neon-high` (alone and with `-Effort high`), and Orchestrator (`gemini-pro-orchestrator` and a non-empty variant), plus exit-1 refusal with diagnostic, no preview, and no stub run in both `-DryRun` and launch modes for `-Effort max`, `-Model ''`, whitespace, embedded NUL (built in `pwsh`), uppercase suffix, malformed Orchestrator names (`gemini-pro-orchestratorX`, `gemini-pro-orchestrator-`), and conflicting `-Model`/`-Effort`. Done when: the new assertions fail before the fix and pass after it on Windows with 0 skipped in `GeminiRunnerTests`. Cheaper substitute: testing only `-DryRun` string output or omitting explicit-override and refusal boundaries. Source: `todo/findings.md:31`.
- [x] Commit: `launchers: remove --effort from agy launch in scripts/start-run.ps1 (D06 T04 §17)`

**Test checkpoint:** `python -B -m unittest -v tests.test_start_run` exits 0 on Windows (0 skipped in `GeminiRunnerTests`) and `python scripts/todo-graph.py validate` exits 0.

> **Verified:** 2026-12-07 | §17 | 4ef6ec4b7d0c8a79ba2421ba2906bf2955b7cd7b
> **Review:** `docs/reviews/d06-t04-s17.json`

## 18. Remove --effort from external hand-written agy launchers

Hand-written launchers outside `kits/unattended` (`Office`, `Kami`, `GluonStack`, `Wobble` `start-campaign.ps1`; `Isotone` and `Gemail` `panel_slots.py` / `campaign_guard.py`; `Impossible OS` `scripts/lanes.py`; and per-repo `start-run.ps1` launchers across the fleet) still pass `--effort=<e>` to `agy`, which `agy 1.5.20` rejects. Discover every affected external repository (both the seven named repos and any registered/sibling fleet repo with a `start-run.ps1` launcher), fix every idle target repository first (removing `--effort`, validating the `-<effort>` suffix, and checking actual `agy` arguments in its launcher tests), and park only remaining live-campaign checkouts until idle.

**Phase:** 10
**Needs:** none
**Surface:** no

**Build order:**

1. Discover all target external repositories: the seven named repositories (`Office`, `Kami`, `GluonStack`, `Wobble`, `Isotone`, `Gemail`, `Impossible OS`) plus any registered fleet checkout (`forge.py` `load_projects`) or sibling checkout containing a `scripts/start-run.ps1` launcher; check each repo's campaign idle state (`campaign_guard.py` / run markers) and current `agy` invocation lines. Done when: the full list of examined checkouts, their idle states, and their `--effort` usage is recorded.
2. Process every idle affected repository first: remove `--effort` from `agy` invocations, add `-<effort>` suffix validation, and run actual `agy` argument checks via that repository's launcher tests. Only after all idle affected targets are updated, park this section if any affected repository still has a live campaign. Done when: every examined external launcher is verified fixed or already clean with recorded evidence.

- [ ] Discover and inspect the seven named repositories (`Office`, `Kami`, `GluonStack`, `Wobble`, `Isotone`, `Gemail`, `Impossible OS`) plus every registered/sibling fleet checkout with a per-repo `start-run.ps1` launcher for idle campaign state and `agy` `--effort` usage (never mutating a live campaign). Done when: the full examined checkout inventory, idle state, and `--effort` status is recorded. Cheaper substitute: mutating a running campaign or checking only the seven named repos while skipping per-repo `start-run.ps1` launchers. Source: `todo/findings.md:31`.
- [ ] Update every idle affected repository first (removing `--effort` from `agy` invocations, validating the `-<effort>` suffix, and running actual `agy` argument checks), and leave this section open/parked if any affected repository still has a live campaign. Done when: zero examined external launchers pass `--effort` to `agy` and each updated repo's tests pass. Cheaper substitute: deferring idle targets when another repo is busy, or closing while affected repos still pass `--effort`. Source: `todo/findings.md:31`.
- [ ] Commit: `launchers: verify external hand-written agy launchers omit --effort (D06 T04 §18)`

**Test checkpoint:** Recorded verification naming every examined fleet checkout (all seven named repositories plus all discovered per-repo `start-run.ps1` checkouts) confirms zero remaining `--effort` flags on `agy` invocations with `-<effort>` suffix validation and passing launcher argument checks, and `python scripts/todo-graph.py validate` exits 0.

## 19. Unify cited fix SHA in _capped_implemented_shas

> **Started:** 2026-12-07T19:02Z

In `kits/todo/templates/scripts/lib/todo_graph.py:999`, `_capped_implemented_shas` collects every commit SHA token in `pre_raw`, so a SHA merely mentioned in prose (for example a later revert in parentheses) joins the fix set and can be stamped. Make `_capped_implemented_shas` and `review-dispatch.py`'s `validate_implemented_item` agree on the one commit SHA an `- Implemented:` item cites (sharing one extraction helper in `kits/reviewer/templates/scripts/review-dispatch.py` that masks outer parentheses while preserving inline backtick code spans and requires a single distinct visible commit SHA), sync via `forge.py self-sync`, and add regression tests.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Platforms: Windows 11 and Linux/WSL running Python 3.11+ (stdlib only) with Git 2.30+. Concurrent writers: single-writer review-dispatch and stamp workflows reading tracked review Markdown files (`docs/reviews/*.md`) and writing receipts atomically under `todo_graph.py`'s stamp lock. Hostile/special inputs: writer-authored `- Implemented:` items in review findings files may contain incidental commit SHAs in parentheses (e.g. `(reverted in <sha>)`), multiple distinct visible SHAs in prose, backtick code spans containing unmatched parentheses (e.g. `` `(` `` in historical receipt `D00-T06-s5.md:366`), or historical pre-evidence prose semicolons without `->` (`D06-T03-s1.md:1195`); both `validate_implemented_item` and `_capped_implemented_shas` must extract the exact same single visible commit SHA and refuse incidental/multiple SHAs without breaking existing stamped receipts. Input origin: writer-authored `- Implemented:` lines in `docs/reviews/**/*.md` verified against local git commit objects.

**Corrected 2026-12-07 (plan review cb3bd9d7):** folded all 4 Astra plan-review findings into §19: (1) skip CommonMark inline backtick code spans in both `_mask_filed_hidden_spans` and `_mask_outer_parens` (via shared `_skip_backtick_span`) so `` `(` `` works across `;` delimiter detection, `file:line` extraction, and SHA extraction; (2) remove the `IMPLEMENTED.match` fallback from `_capped_implemented_shas` completely, selecting `item_body[:semi]` when `; ... ->` is present and `item_body` for legacy prose without `->`, then running `_extract_implemented_shas` once with the same visibility, cardinality, and exact-commit checks (refusing parenthesized-only legacy `(in <sha>)`); (3) test both `validate_implemented_item` and `stamp` (`completed` and `capped`) on mixed visible-fix + parenthesized-revert notes (accepting visible fix, refusing incidental SHA), two distinct visible SHAs (refused by both), backticked `(` notes (accepted by both), and legacy prose positive/negative cases; (4) verify fail-closed refusal when Git cannot verify a commit object (`cat-file`/`rev-parse` failure) in both consumers without falling through or overwriting an existing receipt.

**Build order:**

1. Add `_skip_backtick_span` and `_extract_implemented_shas` in `kits/reviewer/templates/scripts/review-dispatch.py` (using `_skip_backtick_span` in both `_mask_filed_hidden_spans` and `_mask_outer_parens`, and enforcing `len(shas) == 1` in `validate_implemented_item`), update `_capped_implemented_shas` in `kits/todo/templates/scripts/lib/todo_graph.py` to select the evidence boundary once and delegate to `_extract_implemented_shas` with zero `IMPLEMENTED.match` fallback, run `python forge.py self-sync`, and add failing-before/passing-after regression tests in `tests/test_todo_graph.py` covering both consumers and Git read failures. Done when: the Test checkpoint passes and `python scripts/todo-graph.py validate` exits 0 across all existing stamped receipts.

- [x] Align `_capped_implemented_shas` in `kits/todo/templates/scripts/lib/todo_graph.py` with `validate_implemented_item` in `kits/reviewer/templates/scripts/review-dispatch.py` via shared `_skip_backtick_span` (in both `_mask_filed_hidden_spans` and `_mask_outer_parens`) and `_extract_implemented_shas` (removing the `IMPLEMENTED.match` fallback, selecting `item_body[:semi]` when `; ... ->` is present else `item_body`, enforcing a single distinct visible exact-commit SHA, and failing closed on Git object read errors), then run `python forge.py self-sync`. Done when: both consumers agree on every `- Implemented:` item while all existing stamped receipts remain valid. Cheaper substitute: stripping only parentheses without sharing extraction, leaving `IMPLEMENTED.match` fallback, or ignoring backticked parens in `_mask_filed_hidden_spans`. Source: `todo/findings.md:35`.
- [x] Add regression tests in `tests/test_todo_graph.py` exercising both `validate_implemented_item` and `stamp` (`completed` and `capped`) on: mixed visible fix + parenthesized revert (visible fix stamps, incidental revert SHA is refused), two distinct visible SHAs (refused by both), backticked `(` before SHA/location/check (accepted by both), legacy prose with `;` (accepted) vs parenthesized-only legacy (refused), and unreadable Git object failure (refused by both, leaving prior receipt intact). Done when: the new assertions fail before the fix and pass after it. Cheaper substitute: testing only a single-SHA line or testing only one consumer. Source: `todo/findings.md:35`.
- [x] Commit: `todo: unify cited fix SHA in _capped_implemented_shas (D06 T04 §19)`

**Test checkpoint:** `python -B -m unittest -v tests.test_todo_graph -k capped_implemented_sha`, `python -B -m unittest tests.test_forge -k self_sync`, and `python scripts/todo-graph.py validate` all exit 0.

> **Verified:** 2026-12-07 | §19 | a43f006d326e4574bfc74835040d2815e90b1014
> **Review:** `docs/reviews/d06-t04-s19.json`

## 20. Refuse uncited intermediate commits in three_pass_ok

In `kits/todo/templates/scripts/lib/todo_graph.py:2046-2079`, `three_pass_ok` verifies that each cited fix SHA lies in `last..sha`, but does not refuse an uncited commit between two cited fixes (such as a revert of the first fix) on either `completed` or `capped` verdict paths. Require every commit in `last..sha` (excluding legacy-frozen receipts) to be accounted for by a cited fix on both `completed` and `capped`, sync via `forge.py self-sync`, and add regression tests.

**Phase:** 10
**Needs:** none
**Surface:** no

**Build order:**

1. Inspect `three_pass_ok` (`verdict in ("capped", "completed")`) in `kits/todo/templates/scripts/lib/todo_graph.py` and existing `completed`/`capped` receipts in `docs/reviews/`. Done when: existing stamped receipts and the `git rev-list <last>..<sha>` check are verified.
2. Require every commit in `last..sha` to be a cited fix on both `completed` and `capped` (preserving compatibility with historical frozen receipts if any), run `python forge.py self-sync`, and add regression tests in `tests/test_todo_graph.py` covering an uncited intervening revert commit on both `completed` and `capped`. Done when: the Test checkpoint passes.

- [ ] Update `three_pass_ok` in `kits/todo/templates/scripts/lib/todo_graph.py` to refuse any uncited intermediate commit in `last..sha` on both `completed` and `capped` verdict paths, then run `python forge.py self-sync`. Done when: an uncited commit between `last` and `sha` is refused for both `completed` and `capped`. Cheaper substitute: enforcing the check only on `completed` and leaving `capped` exposed. Source: `todo/findings.md:35`.
- [ ] Add regression tests in `tests/test_todo_graph.py` placing an uncited revert commit between two cited fixes and verifying `stamp` refuses both `completed` and `capped`. Done when: both tests fail before the fix and pass after it. Cheaper substitute: testing only `completed`. Source: `todo/findings.md:35`.
- [ ] Commit: `todo: refuse uncited intermediate commits in three_pass_ok (D06 T04 §20)`

**Test checkpoint:** `python -B -m unittest -v tests.test_todo_graph -k uncited_intermediate` and `python -B -m unittest tests.test_forge -k self_sync` both exit 0.

## 21. Read assembled item gap numbers for completed coverage

In `kits/todo/templates/scripts/lib/todo_graph.py:2073`, `three_pass_ok` checks `completed` gap coverage by scanning raw first lines (`notes`) with `re.search(rf"\b(?:gap|finding) {n}\b", line, re.I)`, while evidence validation reads assembled multi-line items. As a result, a gap number on a continuation line is missed and one item mentioning another gap number in prose falsely covers it. Parse each assembled `- Implemented:` item's own declared gap number(s) via the dispatcher's item parser, sync via `forge.py self-sync`, and add regression tests.

**Phase:** 10
**Needs:** none
**Surface:** no

**Build order:**

1. Inspect `three_pass_ok` gap-coverage checking in `kits/todo/templates/scripts/lib/todo_graph.py:2049-2076` and `dispatch._iter_implemented_items` / `_extract_gap_numbers` in `kits/reviewer/templates/scripts/review-dispatch.py`. Done when: the exact gap-declaration syntax per assembled item is confirmed.
2. Replace the raw-line `re.search` scan with assembled-item declared gap extraction (rejecting incidental cross-mentions of another gap number in prose while accepting continuation-line declarations), run `python forge.py self-sync`, and add regression tests in `tests/test_todo_graph.py`. Done when: the Test checkpoint passes.

- [ ] Update `three_pass_ok` in `kits/todo/templates/scripts/lib/todo_graph.py` to compute `completed` gap coverage from each assembled `- Implemented:` item's own declared gap number(s) rather than raw first-line `re.search`, then run `python forge.py self-sync`. Done when: an item mentioning another gap number in prose does not falsely cover that gap. Cheaper substitute: keeping `re.search` over raw `notes` lines. Source: `todo/findings.md:35`.
- [ ] Add regression tests in `tests/test_todo_graph.py` proving both that an incidental prose mention of `gap 2` inside gap 1's `- Implemented:` item fails coverage and that a valid assembled multi-line item passes. Done when: the false-credit test fails before the fix and passes after it. Cheaper substitute: testing only single-line happy paths. Source: `todo/findings.md:35`.
- [ ] Commit: `todo: read assembled item gap numbers for completed coverage (D06 T04 §21)`

**Test checkpoint:** `python -B -m unittest -v tests.test_todo_graph -k completed_gap_coverage` and `python -B -m unittest tests.test_forge -k self_sync` both exit 0.

## 22. Align OPEN_FINDING with dispatcher numbered findings

In `kits/todo/templates/scripts/lib/todo_graph.py:72`, `OPEN_FINDING` uses `(?!.{0,24}\bclosed\b)` and requires a dot separator (`\.`), so it disagrees with `review-dispatch.py` on valid open findings such as `2. **P3.** Keep closed records.` (wrongly skipped because `closed` appears within 24 chars) and `2) **P3.**` (wrongly skipped because of `)`). Align `OPEN_FINDING` with the dispatcher's numbered-finding parser so both agree on open vs closed findings, sync via `forge.py self-sync`, and add regression tests.

**Phase:** 10
**Needs:** none
**Surface:** no

**Build order:**

1. Inspect `OPEN_FINDING` in `kits/todo/templates/scripts/lib/todo_graph.py:72` and the numbered-finding / closed-item parser in `kits/reviewer/templates/scripts/review-dispatch.py`. Done when: the exact parity gap between both parsers is confirmed.
2. Align `OPEN_FINDING` (or delegate to the shared dispatcher helper) so `2. **P3.** Keep closed records.` and `2) **P3.**` are recognized as open findings while genuinely closed entries (`1. **closed.** ...`) remain excluded, run `python forge.py self-sync`, and add regression tests in `tests/test_todo_graph.py`. Done when: the Test checkpoint passes.

- [ ] Align `OPEN_FINDING` in `kits/todo/templates/scripts/lib/todo_graph.py` with `review-dispatch.py` so `2. **P3.** Keep closed records.` and `2) **P3.**` are matched as open findings while closed-status items remain excluded, then run `python forge.py self-sync`. Done when: both parsers agree on all open and closed numbered-finding forms. Cheaper substitute: shortening the 24-char lookahead window instead of matching closed-status markers accurately. Source: `todo/findings.md:35`.
- [ ] Add regression tests in `tests/test_todo_graph.py` covering `2. **P3.** Keep closed records.`, `2) **P3.**`, and `1. **closed.** ...` parity with `review-dispatch.py`. Done when: the new tests fail before the fix and pass after it. Cheaper substitute: testing only `1. **P3.**` with a dot. Source: `todo/findings.md:35`.
- [ ] Commit: `todo: align OPEN_FINDING with dispatcher numbered findings (D06 T04 §22)`

**Test checkpoint:** `python -B -m unittest -v tests.test_todo_graph -k open_finding_parity` and `python -B -m unittest tests.test_forge -k self_sync` both exit 0.

## 23. Overlap two observe() calls in test_agy_design_watch.py

In `tests/test_agy_design_watch.py:576`, `test_two_overlapping_events_launch_a_design_once` waits for the first `observe()` call to return before calling the second, so it only exercises a completed launch marker rather than two genuinely overlapping hook events (`D06 T04 §16` finding #5, P2). Coordinate two observers to contend at claim acquisition (not after claim acquisition inside `launch`) so atomic claim exclusion is genuinely tested, and verify that substituting a racy check-then-write claim makes the test fail.

**Phase:** 10
**Needs:** none
**Surface:** no

**Build order:**

1. Inspect `test_two_overlapping_events_launch_a_design_once` in `tests/test_agy_design_watch.py:576` and claim acquisition (`_claim` / `_claim_locked`). Done when: the exact claim-acquisition synchronization point is confirmed.
2. Synchronize two `watch.observe(...)` calls to contend at claim acquisition (for example via a barrier/hook before atomic claim creation) and verify that a racy non-atomic check-then-write fails the test while the atomic claim passes with exactly one launch. Done when: the Test checkpoint passes.

- [ ] Update `test_two_overlapping_events_launch_a_design_once` in `tests/test_agy_design_watch.py` so two `watch.observe(...)` calls contend at claim acquisition (before the first claim completes), proving atomic claim exclusion under real overlap and confirming a racy check-then-write fails the test. Done when: a racy non-atomic claim fails the test while the atomic claim passes. Cheaper substitute: calling `observe()` twice sequentially or only invoking the second call after claim acquisition inside `launch`. Source: `D06 T04 §16` finding #5.
- [ ] Commit: `tests: overlap two observe() calls in test_agy_design_watch.py (D06 T04 §23)`

**Test checkpoint:** `python -B -m unittest -v tests.test_agy_design_watch -k overlapping` and `python scripts/todo-graph.py validate` both exit 0.

## 24. Retry stale design_watch claims after crash in overlay

In the private overlay's `design_watch` hook (`D06 T04 §16` finding #1, P1), `_retry_saved` skips a saved job whenever its claim file exists before `_claim_locked` can check claim age, so a crash between saving the job and spawning the worker permanently loses the design review even after the 300-second timeout. Fix `_retry_saved` in the private overlay to reclaim stale claims via `_claim_locked`, add a regression test, and verify without publishing private paths or secrets.

**Phase:** 10
**Needs:** none
**Surface:** no

**Build order:**

1. Inspect `_retry_saved` and `_claim_locked` in the private overlay's `design_watch` hook and its test suite. Done when: the early `claim.exists()` skip path is confirmed.
2. Route `_retry_saved` through `_claim_locked` so stale claims past the timeout are reclaimed and launched, and add a regression test proving a crashed pre-launch saved job is retried after timeout. Done when: the Test checkpoint passes.

- [ ] Update `_retry_saved` in the private overlay's `design_watch` hook so an existing stale claim is evaluated by `_claim_locked` and retried rather than skipped forever. Done when: a saved job whose claim expired before launch is retried cleanly. Cheaper substitute: deleting claims unconditionally without checking age. Source: `D06 T04 §16` finding #1.
- [ ] Add a regression test in `tests/test_agy_design_watch.py` proving a saved job with a stale pre-launch claim is retried on the next event. Done when: the test fails before the fix and passes after it. Cheaper substitute: testing only missing claims. Source: `D06 T04 §16` finding #1.
- [ ] Commit: `overlay: retry stale design_watch claims after pre-launch crash (D06 T04 §24)`

**Test checkpoint:** `python -B -m unittest -v tests.test_agy_design_watch` and `python scripts/todo-graph.py validate` both exit 0.

## 25. Harden secrets-sync case twins and filename validation

In the private overlay's `secrets-sync` tool (`D06 T04 §16` findings #4 P2, #5 P2, and private-capture #6 P3): (a) `local_value`, `rebuild`, and `backup` proceed on a case-colliding credential pair when both spellings exist even though `--check` rejects it; (b) `VARIABLE.match` and `FILE_NAME.match` accept trailing newlines because `$` matches before `\n`; and (c) `case_twins` rescans all filenames quadratically with `lowered.count(...)`. Fix all three in the private overlay's `secrets-sync` tool with before/after regression tests (reporting boolean/count results only, never secret values or private paths).

**Phase:** 10
**Needs:** none
**Surface:** no

**Build order:**

1. Inspect `local_value`, `rebuild`, `backup`, `VARIABLE`, `FILE_NAME`, and `case_twins` in the private overlay's `secrets-sync` tool and its test suite. Done when: all three defects are reproduced with failing tests.
2. Reject case-colliding pairs on both `rebuild` and `backup` even when the exact spelling exists, anchor `VARIABLE` and `FILE_NAME` with `\Z` (`fullmatch`) and reject non-string template fields cleanly, replace `lowered.count(...)` with a single `collections.Counter` pass plus sorting collisions, and verify all tests pass. Done when: the Test checkpoint passes.

- [ ] Fix `local_value`/`rebuild`/`backup` case-twin collision refusal, strict `\Z` / `fullmatch` `VARIABLE` and `FILE_NAME` validation, and single-pass `Counter`-based `case_twins` in the private overlay's `secrets-sync` tool. Done when: case-colliding folders are refused on rebuild and backup, trailing-newline variable and file names are refused as configuration errors, and `case_twins` uses a single O(n) counting pass followed by sorting the colliding names (O(k log k)). Cheaper substitute: checking only `case_twins` during `--check` while leaving rebuild and backup exposed. Source: `D06 T04 §16` findings #4, #5.
- [ ] Add before/after regression tests in the private overlay's `secrets-sync` test suite covering case-colliding rebuild/backup refusal, trailing-newline variable/filename refusal, and `case_twins` output. Done when: all new tests fail before the fix and pass after it. Cheaper substitute: testing only happy-path rebuilds. Source: `D06 T04 §16` findings #4, #5.
- [ ] Commit: `overlay: harden secrets-sync case-twin and filename validation (D06 T04 §25)`

**Test checkpoint:** Private overlay `secrets-sync` unit tests exit 0 and `python scripts/todo-graph.py validate` exits 0.

## 26. Prevent in-flight judge fallback from undoing reset_switch

In the private overlay's `judge` (`D06 T04 §16` finding #1, P2), an in-flight fallback call holds a local `switched` flag from before the operator ran `--reset-switch`; when it reacquires the ledger lock, it writes a new `credit` switch and undoes the operator's reset. Guard switch write-back against a newer reset epoch/generation in the ledger so a stale in-flight call never undoes `--reset-switch`, and add a regression test.

**Phase:** 10
**Needs:** none
**Surface:** no

**Build order:**

1. Inspect `_answer` and `reset_switch` in the private overlay's `judge` module and its test suite. Done when: the stale local `switched` write-back path is reproduced with a failing test.
2. Record a reset generation/epoch in the ledger under the ledger lock so `reset_switch` advances it and an in-flight call started before the reset does not re-enable the switch after reacquiring the lock; add a regression test. Done when: the Test checkpoint passes.

- [ ] Update `_answer` and `reset_switch` in the private overlay's `judge` module so an in-flight fallback started before `--reset-switch` cannot re-write the `credit` switch when it reacquires the ledger lock. Done when: pausing a fallback call, running `--reset-switch`, and releasing the call leaves the switch cleared. Cheaper substitute: checking only whether a switch exists before starting the call. Source: `D06 T04 §16` finding #1.
- [ ] Add a regression test in the private overlay's `judge` test suite pausing an in-flight fallback across `reset_switch` and verifying `--status` remains reset. Done when: the test fails before the fix and passes after it. Cheaper substitute: testing `reset_switch` only when idle. Source: `D06 T04 §16` finding #1.
- [ ] Commit: `overlay: prevent in-flight judge fallback from undoing reset_switch (D06 T04 §26)`

**Test checkpoint:** Private overlay `judge` unit tests exit 0 and `python scripts/todo-graph.py validate` exits 0.

## 27. Fix Windows paths and error filtering in design_watch.replay

In the private overlay's `design_watch.replay` (`D06 T04 §16` findings #2 P2 and #3 P2): (a) `replay` only reconstructs `implementation_plan.md` when `TargetFile` ends with `/implementation_plan.md`, silently missing native Windows backslash paths (`C:\brain\implementation_plan.md`); and (b) `replay` constructs a `PostToolUse` event for `exit_plan_mode` without propagating the recorded tool `error`, treating failed plan submissions as successful dispatches. Fix both in `design_watch.replay` and add regression tests in `tests/test_agy_design_watch.py`.

**Phase:** 10
**Needs:** none
**Surface:** no

**Build order:**

1. Inspect `replay` and `plan_sources` in the private overlay's `design_watch` module and `tests/test_agy_design_watch.py`. Done when: both Windows backslash `TargetFile` and failed `exit_plan_mode` replay cases are reproduced with failing tests.
2. Normalize path separators (or match basename `PLAN_FILE`) in `replay` and propagate tool `error` into the replayed event so failed `exit_plan_mode` calls are suppressed just like live `observe`; add regression tests in `tests/test_agy_design_watch.py`. Done when: the Test checkpoint passes.

- [ ] Update `design_watch.replay` in the private overlay to match `implementation_plan.md` across both POSIX `/` and Windows `\` paths and to propagate recorded tool `error` fields so failed `exit_plan_mode` calls are not dispatched. Done when: replaying a Windows backslash `TargetFile` reconstructs the plan and replaying a failed `exit_plan_mode` call suppresses dispatch. Cheaper substitute: normalizing only `/` or ignoring `error` in replay. Source: `D06 T04 §16` findings #2, #3.
- [ ] Add regression tests in `tests/test_agy_design_watch.py` covering native Windows backslash `TargetFile` replay and failed `exit_plan_mode` replay suppression. Done when: both tests fail before the fix and pass after it. Cheaper substitute: testing only POSIX paths with successful calls. Source: `D06 T04 §16` findings #2, #3.
- [ ] Commit: `overlay: fix Windows paths and error filtering in design_watch.replay (D06 T04 §27)`

**Test checkpoint:** `python -B -m unittest -v tests.test_agy_design_watch -k replay` and `python scripts/todo-graph.py validate` both exit 0.

## Verification

- `grep -cE '^- [^~]' todo/findings.md` prints 0.
- `python scripts/todo-graph.py validate` and `python scripts/todo-graph.py plan --check` pass.
