## Plan self-check:

1. The inventory, historical baseline, rollout, hand merges and seven-day measurement cover the operational deliverable. Use the reviewer's historical commit for each baseline.
2. Treat a failed census, unresolved update or occupied tree as incomplete. Capture the refusal and original revision privately so a retry can verify the current state.
3. The named evidence belongs in the private overlay because the public SDK excludes customer names. The run file can carry counts.
4. Checked the census CLI's repeatable `--repo` and `--json` options and its per-chain `reconciliations` field. Compute the requested count strictly above five. The existing summary counts five or more.
5. The Windows registry has 24 projects and 23 pins. Confirm WSL membership on its native host. The private overlay has not been cloned in this checkout.
6. Use the installed revision to identify older pins. Preserve each repository's reviewer routing and recorded policy for prior sections.
7. Count a repository with no qualifying chains as zero with a null rate. Surface unreadable records and unresolved cutoffs before reporting a percentage.
8. Inspect each target's campaign guard and working tree. The fleet publisher checks the base revision before fast-forwarding from its isolated worktree.
9. Use native Windows and WSL Git for their respective repositories. Deduplicate aliases of the same checkout and retain independent checkouts with distinct rollout dates.
10. Verify Git roots and contained paths, and keep project identities and local paths out of the public evidence. Reviewers receive the public contract.
11. The census checkpoints require per-project figures, an observable cap check, retained pin choices and a dated post-rollout measurement.
12. A failed test or conflicting project customization keeps the target on its prior revision. Inspect the local edits, hand-merge only the kit changes and rerun the target's checks.
13. The threat model covers Windows and WSL, concurrent writers, containment and untrusted project input. A revert commit can undo a shipped update while retaining later history.

## Plan review: neon (`gemini-4-neon-medium` via `agy`)

- Writer: codex
- Writer model: gpt-6.2-astra
- Run: 2026-12-03T23:56:02Z
- Candidate: a1178a055ee811f5e9f99b7e8e1e8cd7b5c88d0d
- Effort: medium
- Lenses: plan, simplest
- Lines: 49
- Digest: e0f47e10461acbbf

The proposed `**Threat model:**` is adequate for Windows and WSL hosts, untrusted project files, symlink containment, occupied-tree checks, isolated worktree publication, interruption recovery, and revert-based undo, and is accepted. However, the section's Build order, checklist, and Test checkpoint contradict that threat model, omit required convergence keys, rely on `review-census.py` features that do not exist, and contain factual CLI and privacy contradictions.

1. **P1.** Hand-merge steps omit `finding_classes = true` and `threat_model = true`, and Build order 2's `--caps` check passes when caps are off.
   - Concerns: `todo/00-reviewer/TODO-05-review-convergence.md:384` (Build order 2) and `todo/00-reviewer/TODO-05-review-convergence.md:389` (Checklist item 4).
   - Path: Any repository with a customized `.conclave/reviewers.toml` skipped by `fleet-update` and hand-merged per line 389.
   - Evidence: traced at `scripts/review_pin.py:655-669`, `scripts/review_pin.py:943`, `scripts/review_pin.py:1220-1224`, and `kits/reviewer/templates/.conclave/reviewers.toml:66-69`. Line 389 adds only `recurrence_cap = 3` and `replan_cap = 2`, leaving `finding_classes` and `threat_model` defaulting to `False` so ledger-based recurrence, forced redesign, and threat-model enforcement remain silently disabled while `review_pin.py --check --all` still prints `ok`. Build order 2 (`Done when: review_pin.py --caps prints recurrence_cap and replan_cap in each`) also passes when both are disabled because `review_pin.py --caps` always prints `recurrence_cap none` and `replan_cap none` and never prints `finding_classes` or `threat_model`.
   - Required fix: Require hand-merges on non-exempt `three-pass` pins to enable all four defaults (`finding_classes = true`, `recurrence_cap = 3`, `replan_cap = 2`, `threat_model = true`), and verify non-`none` cap values plus `finding_classes is True` and `threat_model is True` directly via `review_pin.load_pin`.

2. **P1.** Checklist items contradict `Corrected 2026-12-04` and `AGENTS.md` by instructing per-repository tables to be written into the public TODO file.
   - Concerns: `todo/00-reviewer/TODO-05-review-convergence.md:373`, `383` (Build order 1), `387` (Checklist item 2), and `390` (Checklist item 5).
   - Path: An executor following Build order 1 ("the before table is recorded here") and Checklist items 2 and 5 ("each repository has a row", "recorded for each repository") writes customer/project names from the private registry into tracked `TODO-05-review-convergence.md`.
   - Evidence: traced at `todo/00-reviewer/TODO-05-review-convergence.md:373,383,387,390`, `AGENTS.md` ("No machine or owner values in tracked files"), and `docs/reviews/00-reviewer/D00-T05-s8.md:7` (which also notes the private overlay is not cloned in this checkout).
   - Required fix: Update Build order 1 and Checklist items 2 and 5 to write per-repository rows only to a named file in the private overlay, record only aggregate counts and the private overlay commit SHA in `TODO-05`, and state the prerequisite that the private overlay checkout is present before starting.

3. **P1.** Test checkpoint and census steps rely on `review-census.py --json` capabilities that do not exist.
   - Concerns: `todo/00-reviewer/TODO-05-review-convergence.md:387` (Checklist item 2), `390` (Checklist item 5), and `393` (Test checkpoint).
   - Path: Running `python scripts/review-census.py --json` as specified in lines 387, 390, and 393 during baseline, post-rollout measurement, and final verification.
   - Evidence: ran `python scripts/review-census.py --help` (only `--repo`, `--json`, `--top`, `--replay-cap`, `--rebuild-ledger`, `--writer`; no commit, snapshot, or date filter) and traced `scripts/review-census.py:479-544,651-657`. `--json` outputs `blocking` only and never reports `recurrence_cap`, `replan_cap`, `finding_classes`, or `threat_model` (`replay.cap` defaults to `3` even when `recurrence_cap` is unset, and repos with no chains emit `chains: []`). `replay_chain` does not verify whether post-update chains passed `recurrence_cap` without a `## Redesign:` note (an unclassified chain with caps off returns `cap_stop_at: None`). `summary.chains_with_5_or_more_reconciliations` counts `>= 5` (`line 651`), conflicting with line 390's "past 5 reconciliations" (`> 5`). Matching only the commit subject `kits: reviewer from Conclave-SDK` also misses hand-merged updates and misidentifies pre-§7 updates that did not carry the caps.
   - Required fix: For the before-census, run `review-census.py --json` against a temporary detached worktree at each repo's baseline snapshot SHA (parent of the first commit enabling the convergence defaults, or pre-update `HEAD`, keeping `.git` so plan-candidate pins resolve). For the after-census, define the exact post-rollout chain filter and align the `>= 5` vs `> 5` threshold. Replace the hollow Test checkpoint with executable checks that inspect each non-exempt pin via `review_pin.load_pin` and check post-rollout classified chains via `dispatch.redesign_needed` / `replay_chain`.

4. **P1.** Hand-merge workflow in Checklist item 4 violates the section's Threat model and skips kit test verification.
   - Concerns: `todo/00-reviewer/TODO-05-review-convergence.md:375` (Threat model) and `389` (Checklist item 4).
   - Path: Hand-merging a skipped repository by running `forge.py update --kit-new` and `record --merged` directly in its checkout while another session, dirty edit, or failing kit test is present.
   - Evidence: traced at `forge.py:1493-1615` (`update_project`) and `forge.py:1660-1670` (`record_project`), compared with `forge.py:2290-2476` (`fleet_update_project`). Unlike `fleet-update`, `update --kit-new` and `record --merged` mutate the live working tree directly with no detached worktree, no `_fleet_publish_lock`, no `--force-with-lease` fast-forward, no `build/unattended-run.json` campaign guard check, and no kit test run. Line 389's `Done when:` also checks only `review-dispatch.py` and `review_pin.py`, omitting `review-census.py`, `review-prompt.py`, prompt templates, `todo` kit files, and the repository's kit unit tests.
   - Required fix: Execute hand-merges inside a detached worktree of `main` (after verifying `HEAD == main`, clean status, `AGENTS.md`, and absent `build/unattended-run.json`), run the kit's unit tests in the worktree, commit there, publish via checked fast-forward under the publish lock, and verify with `forge.py diff <target> <kit>` (zero `kit-newer`/`both-changed`/`missing`/`unsafe` entries).

5. **P2.** Command syntax and registry assumptions in Checklist items 1, 3, and 4 do not match `forge.py`.
   - Concerns: `todo/00-reviewer/TODO-05-review-convergence.md:386`, `388`, and `389`.
   - Path: Running the listed commands verbatim on Windows and WSL repositories from the owner's registry.
   - Evidence: ran `python forge.py update --help` and `python forge.py record --help` (both require `<target>`, optional `[kit_name]`, and `--merged <path>`), and traced `forge.py:3161-3216` (`load_projects` reads `.private/local.toml` merged with `.conclave/local.toml`, with `windows` and `posix` keys in one registry), `forge.py:2335-2343` (`fleet-update` returns `skipped` on the first customized file per kit rather than listing all of them), and `forge.py:1291-1292,2306-2307` (`--kit todo` returns `skipped: The project has no 'todo' kit` for repos without `todo`, which does not match line 388's `Done when:`).
   - Required fix: Read the fleet via `forge.load_projects()` (`.private/local.toml` + `.conclave/local.toml`), pass `--kit todo` only for repositories that have `todo` installed (or treat `no 'todo' kit` as an expected non-merge skip), use exact `forge.py update <target> <kit> --kit-new` and `forge.py record <target> <kit> --merged <path>...` arguments, and merge every `.kit-new` file produced for the kit.

6. **P2.** Missing error, refusal, opt-out, and non-`three-pass` handling across Checklist items 2 to 5.
   - Concerns: `todo/00-reviewer/TODO-05-review-convergence.md:371`, `384`, `387`, `388`, `389`, and `390`.
   - Path: A repository in the fleet opts out via `AGENTS.md`, uses a `rotation`-policy pin, fails kit tests or hook checks in `fleet-update`, is skipped as occupied (`not on main` or active `RUN_MARKER`), or produces `review-census.py` exit 2 (`refused` / `problems` / unreadable chains) or zero eligible chains.
   - Evidence: traced at `scripts/review_pin.py:1211-1212` (`--caps` exits 2 on non-`three-pass` pins), `forge.py:2290-2471` (`fleet-update` returns `failed` and non-merge `skipped` outcomes), and `scripts/review-census.py:610-657` (exit 2 on refused repos or unreadable files). None of the checklist `Done when:` clauses or the Test checkpoint account for these states.
   - Required fix: Define explicit private recording and public aggregate accounting for opted-out (`AGENTS.md`), `rotation`-policy, occupied/skipped, and failed repositories, require `review-census.py` exit 0 (or explicit reporting of unreadable chains excluded from the denominator), and reflect the `count = 0`, `null` percentage rule in Checklist items 2 and 5.

7. **P2.** Coupling immediate rollout with a staggered seven-day observation window blocks section completion without a split or deferral rule (`simplest` and `plan`).
   - Concerns: `todo/00-reviewer/TODO-05-review-convergence.md:373`, `378`, `390`, and `391`.
   - Path: Executing §8 in one section when Checklist item 5 requires waiting seven calendar days after each repository's rollout (and indefinitely for any occupied tree skipped in Checklist item 4), while `**Needs:** none` declares no wait or private-overlay prerequisite.
   - Evidence: traced at `todo/00-reviewer/TODO-05-review-convergence.md:373,378,389-391`. Under `simplest`, keeping rollout + hand-merges + before-census in §8 and splitting the seven-day after-census into a follow-up section (and replacing manual file-match checks in line 389 with `forge.py diff <target> <kit>`) avoids holding the rollout section unstamped for a week+.
   - Required fix: Either split the seven-day post-rollout census into its own follow-up section or declare the seven-day wall-clock gate and a concrete deferral/cutoff policy for occupied trees in §8, and simplify line 389's file-matching check to `forge.py diff`.

LENS plan: findings
LENS simplest: findings
HIGHEST: P1
PLAN: gaps
OVERALL: needs-attention

- Planned: gap 1 (all four convergence settings verified via load_pin, not only caps) in correction note
- Planned: gap 2 (all per-repository data stays in private overlay only) in correction note
- Planned: gap 3 (census uses temporary detached worktrees, aligned >= 5 threshold) in correction note
- Planned: gap 4 (hand-merge uses detached worktree, publish lock, kit tests, forge.py diff) in correction note
- Planned: gap 5 (command syntax matches forge.py, --kit todo only where installed) in correction note
- Planned: gap 6 (explicit handling for opt-outs, rotation-policy, occupied, failed, exit 2) in correction note
- Planned: gap 7 (seven-day after-census split into follow-up section via add-todo) in correction note
