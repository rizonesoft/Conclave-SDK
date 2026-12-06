---
schema_version: 1
id: writer-standard
domain: 00-reviewer
status: active
title: "TODO-06 -- One standard for both writers"
---

# TODO-06 -- One standard for both writers

> **Goal:** Claude and Gemini, the two writers that implement TODO sections, are held to one standard that takes each one's strength as the bar for both: Gemini's plan depth, in-place fixing and evidenced fix notes, and Claude's completion reliability, fewer repeat cycles and stable tooling. Every rule that can be checked is checked by a script (the dispatcher, `stamp`, the heartbeat or CI), not left to the writer's memory. The order is fixed (owner, 2026-11-30): build and prove it in Conclave-SDK first (§1 to §12), then update the kits' shipped defaults (§13), then close what the run-start kit update leaves in every repository on Windows and in WSL (§14), and measure the fleet again (§15).

> **Current state:** Measured 2026-11-30 from the owner's writer comparison (about 9,700 review passes across 31 repositories, 14 on Windows and 17 in WSL; the fair table counts only `gpt-6.2-astra` reviews in the 10 repositories where both writers worked: Claude 188 sections and 1,186 passes, Gemini 310 and 1,908). Plan review: Claude 7.73 findings per pass with a `P1` in 93%, Gemini 5.95 and 75%. Round 1: a tie (6.30 and 6.23 findings), `P1` in 72% and 60%. Completion review: a `P1` gap in 25% (Claude) and 37% (Gemini); passed first time 5% and 10%. Fix-and-recheck cycles per section 2.16 and 3.22; a gap back twice in 28% and 40% of sections. Findings left for a later section 8% and 3% under the same reviewer (26% and 4% all-time). Median hours per section 1.07 and 0.62. Fix notes citing a commit, `file:line` or test result 30 to 38% and 68 to 69%. Tool incidents: none for Claude; Gemini went idle twice with work uncommitted, stalled 11 minutes once, failed to launch on 1.5.9 and refused shell commands in plan mode (2026-11-13 and 14). Gemini ran three models in 8 days (Carbon, Orchestrator, Neon). Commit slips for Claude: a refused commit swept a fix in under the wrong message, and one `--no-verify` commit. Post-approval audits: 273 for Claude (38% found a missed `P1`), 5 for Gemini (3 found one). Receipts naming the exact writer model: 30% and 2%. In the kits today: `review-dispatch.py` records `writer` (family) but no writer model, and `stamp` checks only that the reviewer's family differs (`todo_graph.py:713`); no script samples stamped sections for audit (audit stance in `review-todo-section/SKILL.md` runs only when asked); `D00 T01 §12` checks that resolution entries exist but not that they carry evidence; nothing checks the `Done when:` items before a completion review is dispatched; `unattended-run.py heartbeat` nudges an idle run but has no stall rule for an `agy` session with uncommitted work. Limits of the data: Gemini's numbers are mostly from November and Claude's from mid-October; Gemini worked mostly in Updates, rizonesoft-com and SDK; the Muse, Codex and Copilot writers are left out; one private WordPress repository's 557 parsed receipts use another format; the Berth Gemini trial of 2026-11-19 has no recorded verdict.

## Inputs

- The owner's comparison above and its standard column, binding on every section: plan review at 6 findings or fewer and no `P1` on the first try; every `Done when:` checked before completion; in-scope findings fixed in the same cycle; every fix note names commit, `file:line` and check; one writer model per campaign on every receipt; the same audit rate for both writers; an external stall watchdog for Gemini; never commit around a hook. Speed is not a target: it counts only while the completion `P1` rate holds. Design stays with Opus (`D00 T03 §17`).
- `kits/reviewer/templates/scripts/review-dispatch.py`, `review_pin.py` and their tests; `kits/todo/templates/scripts/lib/todo_graph.py` (`stamp`, receipts); `kits/todo/templates/.claude/skills/process-todo-section/SKILL.md` and `review-todo-section/SKILL.md` (the source of every agent's copy); `kits/unattended/templates/scripts/unattended-run.py` (`heartbeat`, the `agy` argv at `:230`); `kits/base/templates/` entrypoints (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`).
- Global rule 11: a run never restarts itself. The stall watchdog in §10 nudges a live session in its own window and never resumes a session whose window closed or that ended.
- -> XREF: D00 T05 §1 -- the review census whose parser the scorecard reuses
- -> XREF: D00 T05 §3 -- owns "on a second repeat, fix the cause of the whole class" for both writers
- -> XREF: D00 T04 §1 -- the Gemini 4 Neon writer route this file pins per campaign

## Outcome

- `python scripts/writer-scorecard.py` prints the comparison table above for any set of repositories, per writer and per writer model, under one reviewer model.
- Every receipt names the exact writer model; a campaign keeps one; every fix note carries its evidence; a completion review is dispatched only after the writer's `Done when:` check; an in-scope finding cannot be filed away; stamped sections of both writers are audited at one rate; a stalled Gemini session is nudged; a commit made around a hook is caught by CI.
- The SDK's own sections meet the standard first, then the kits ship it, then every repository on Windows and in WSL runs it, and a second scorecard two weeks after rollout is recorded here.

**Adjacency:** list=not-applicable (developer tooling with no records a user finds); document=not-applicable (no user-carried output); settings=applicable @ D00 T06 §9; reporting=applicable @ D00 T06 §1; notifications=not-applicable (refusals and nudges print through the existing dispatcher and heartbeat); permissions=not-applicable (no access control); audit=applicable @ D00 T06 §2; exchange=not-applicable (no import or export); reverse=applicable @ D00 T06 §13

**Adjacency rationale:** The one new setting is the pin's `audit_rate` (§9). The scorecard (§1) is the report. The writer model on every receipt (§2) is the audit trail that makes the comparison possible. Each rule is reversed by its pin key or by the kit update being reverted, which §13 documents.

## Implementation Order

| Order | Section | Deliverable | Depends On | Status |
| ----- | ------- | ----------- | ---------- | ------ |
| 1 | §1 | Writer scorecard over receipts and findings | D00 T05 §1 | [x] |
| 2 | §2 | Exact writer model on every receipt | -- | [x] |
| 3 | §3 | Plan self-check before the plan review | §1 | [x] |
| 4 | §4 | Done-when check before the completion review | -- | [x] |
| 5 | §5 | In-scope findings fixed, not filed | -- | [x] |
| 6 | §6 | Evidence on every fix note | -- | [x] |
| 7 | §7 | Hook checks rerun in CI on every pushed commit | -- | [x] |
| 8 | §8 | One writer model per campaign | §2 | [x] |
| 9 | §9 | Equal audit sampling for both writers | §2 | [x] |
| 10 | §10 | Stall nudge for a live Gemini session | -- | [x] |
| 11 | §11 | Writer standard in the SDK's entrypoints and pin | §3, §4, §5, §6, §7, §8, §9, §10 | [x] |
| 12 | §12 | Proof on the SDK: both writers against the standard | §11 | [ ] |
| 13 | §13 | Kit defaults: entrypoints, template pin and README | §12 | [ ] |
| 14 | §14 | Writer standard hand merges in every repository | §13 | [ ] |
| 15 | §15 | Fleet scorecard two weeks after rollout | §14 | [ ] |

## 1. Writer scorecard over receipts and findings

> **Started:** 2026-12-01T21:32Z

**Corrected 2026-12-01:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-01T21:25Z; its review chain is kept as `docs/reviews/00-reviewer/D00-T06-s1-chain1.md`.

The comparison that started this file was assembled by hand. A script makes it repeatable, so every later section is measured the same way and the rollout can show its effect. It must compare the writers under one reviewer model, because the stricter reviewer saw most of Gemini's work.

**Phase:** 0
**Depends:** D00 T05 §1
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux hosts running Python 3.11+ stdlib only in git repositories; strictly read-only over scanned repositories (`sys.dont_write_bytecode = True` set before any local import, read-only git env from `review-census.py`, never creating or modifying files inside any scanned repo); follows configured `layout.receipts` input paths and refuses symlinked repositories/files (`review_layout.is_link`), path traversal, unreadable/truncated JSON or findings files, and decode errors per-file with path-specific stderr diagnostics and exit 2 while still reporting all surviving readable rows; inputs are live receipt JSON files (`d<dd>-t<tt>-s<s>.json`, ignoring `legacy-receipts.json` and revoked/superseded receipts), findings chains (`D<dd>-T<tt>-s<s>*.md`), TODO `> **Started:**` lines, and CLI flags (`--repo`, `--reviewer-model`, `--since`, `--until`, `--matched`, `--json`).

**Build order:**

1. Write `kits/reviewer/templates/scripts/writer-scorecard.py` setting `sys.dont_write_bytecode = True` before any local import, loading `review-census.py` once via `_load_beside` and reusing its `dispatch` and `review_layout` instances to scan live receipts, all section findings chains, and TODO `Started:` timestamps per repository without writing inside scanned trees. Done when: it computes and prints all comparison metrics per writer (and per writer model when present) plus per-repo and aggregate JSON.
2. Add `--repo` (repeatable, deduplicated), `--reviewer-model`, `--since`, `--until` (date or ISO-8601 UTC timestamp for same-day pre/post-update splits), `--matched` (requiring both `claude` and `gemini`, normalizing `agy` to `gemini`, and listing excluded repos), and `--json`; write comprehensive tests in `kits/reviewer/templates/scripts/tests/test_writer_scorecard.py`, run `python forge.py self-sync`, and record the SDK's `gpt-6.2-astra` baseline table here. Done when: all fixture and CLI tests pass (including off-by-one cycle mutation, zero-write execution check, partial-error exit 2 with surviving rows, and byte-equality after `self-sync`) and the SDK baseline table is verified against source records.

- [x] Read each live section receipt (`d<dd>-t<tt>-s<s>.json`, ignoring `legacy-receipts.json` and revoked/superseded receipts) and all findings chains (`census.FINDINGS_NAME`) under the configured `layout.receipts` directory in `kits/reviewer/templates/scripts/writer-scorecard.py` (reusing `review-census.py` loaded once); normalize `agy` to `gemini`, fall back to findings pass metadata when receipts omit `writer`/`writer_model`, count each `ref` once as one section while folding kept chains into historical passes, and report `writer_model_known_share` and `audit_passes`/`audit_p1_share` plus `untracked_measures`. Done when: fixtures covering archived chains, an unstamped chain, `legacy-receipts.json`, and a nondefault `layout.receipts` yield exact section and pass counts.
- [x] Compute exact pass and finding rates over returned passes only (ignoring failed dispatch attempts): plan-review findings per pass, plan `P1` share, first-try plan `P1` share, round-1 findings per pass and `P1` share, completion open `P1` gap share (excluding closed `P1`s), and first-time completion pass share (a later clean retry is not first-time); report `None` (never `0.0`) when a denominator is zero. Done when: a fixture with a failed dispatch, a returned first plan with `P1` followed by a clean retry, and a closed `P1` beside an open `P2` asserts exact fractions.
- [x] Compute fix cycles per section (returned reconciliations), `gap_back_twice_share` over sections with linked class/gap identity (two distinct gaps is `False`, same class/gap returning twice is `True`, unlinked historical records counted in `gap_back_twice_unknown` rather than coerced to `False`), and `filed_findings_share` (deduplicating `- Filed:` lines against receipt `completion.filed` while counting multiple findings filed to one destination). Done when: fixtures assert exact results for distinct gaps, same gap twice, unknown history, duplicate receipt/findings filing, and two findings to one destination.
- [x] Compute BOTH `evidence_any_share` (commit SHA, `file:line`, or check) and `evidence_all_three_share` (commit SHA AND `file:line` AND check) over `- Implemented:` lines, plus `median_hours` and `duration_sample_size` from `> **Started:**` to the last returned pass `Run:` UTC timestamp (excluding missing, ambiguous date-only, or negative intervals, and reporting `None` when sample size is zero). Done when: fixtures with 0/1/3 evidence forms, missing/negative/date-only intervals, and zero-match filters assert exact values.
- [x] Support `--repo` (repeatable, deduplicated, default current repo), `--reviewer-model` (default all models, filtering passes cleanly when a section spans two reviewers), `--since` and `--until` (`YYYY-MM-DD` inclusive or ISO-8601 UTC timestamp with `--until` strict `<` for same-day update splits; invalid dates exit 2), `--matched` (requiring both `claude` and `gemini` after filters and listing excluded repos), and `--json` (with per-repo breakdown and aggregate totals matching the table). Done when: CLI tests in both JSON and table formats verify Claude/Codex exclusion, Claude/`agy` inclusion, boundary-day and same-day timestamp splits, multi-reviewer sections, duplicate `--repo`, and invalid dates.
- [x] Enforce strictly read-only execution (`sys.dont_write_bytecode = True` before any local import, `review_layout.is_link` refusal, per-file error recovery exiting 2 with path-specific stderr while keeping surviving readable rows on stdout). Done when: tests run the installed script against its own repo checking both zero attempted writes and byte-identical trees, and run mixed good/corrupt/symlinked inputs asserting exit 2, stderr diagnostic, parseable stdout, and surviving rows.
- [x] Test in `kits/reviewer/templates/scripts/tests/test_writer_scorecard.py`, then run `python forge.py self-sync`. Done when: the tests pass, an off-by-one cycle count fails the test, and installed `scripts/writer-scorecard.py` and `scripts/tests/test_writer_scorecard.py` match the kit sources byte-for-byte.
- [x] Record the SDK's baseline here under `gpt-6.2-astra` and cross-check at least one numerator and denominator against the source records. Done when: this section holds the SDK's verified baseline table from `python scripts/writer-scorecard.py --reviewer-model gpt-6.2-astra`.
- [x] Commit: `reviewer: writer-scorecard.py compares writers under one reviewer`

**SDK baseline (`python scripts/writer-scorecard.py --reviewer-model gpt-6.2-astra --until 2026-12-01T21:25:00Z` at `349c4543`):**

| Writer | Sec | Pass | PlanF | PlanP1 | R1F | R1P1 | CmpP1 | 1st | Cyc | 2x | Filed | EvAny | EvAll3 | MedHr |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| claude | 5 | 111 | 7.33 | 100.0% | 7.50 | 100.0% | 80.0% | 0.0% | 15.60 | 100.0% | 0.0% | 100.0% | 1.3% | 4.59 |
| gemini | 40 | 497 | 6.37 | 75.0% | 6.35 | 67.6% | 33.3% | 5.3% | 8.60 | 29.6% | 1.4% | 96.2% | 6.3% | 0.83 |

Cross-check against source records: `gemini` post-approval audits = `3 / 5` (`60.0%` `audit_p1_share`), matching the 5 standalone `docs/reviews/**/audit-*.md` files recorded in `Current state` (`5 for Gemini (3 found one)`); `claude` `reconciliations` = `78 / 5` sections (`15.60` cycles).

**Test checkpoint:** `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_writer_scorecard.py"` passes, and `python scripts/writer-scorecard.py --reviewer-model gpt-6.2-astra` prints a row per writer.

**Corrected 2026-12-01 (plan review):** addressed all 13 plan-review findings (`docs/reviews/00-reviewer/D00-T06-s1-chain1.md`): (1) restricted `--matched` to both `claude` and `gemini` (normalizing `agy` -> `gemini`) and listed excluded repos; (2) specified live receipt regex, `legacy-receipts.json` exclusion, configured `layout.receipts`, and per-`ref` deduplication; (3) required linked class/gap identity for `gap_back_twice_share` with explicit `unknown` bucket; (4) specified returned-pass denominators, open-only completion `P1`s, and first-attempt rules; (5) deduplicated `- Filed:` vs receipt `filed` without undercounting multi-finding destinations; (6) reported both `evidence_any_share` and `evidence_all_three_share`; (7) preserved `None` for zero denominators and explicit `duration_sample_size`; (8) added `--until` (including ISO-8601 timestamps), per-repo JSON, `writer_model_known_share`, `audit_passes`, and `untracked_measures`; (9) extended threat model and tests for partial-error exit 2; (10) enforced `sys.dont_write_bytecode = True` before local imports and zero-write verification; (11) verified CLI JSON/table parity, duplicate `--repo`, invalid dates, and baseline cross-check; (12) aligned `Depends: D00 T05 §1`; (13) loaded `review-census.py` once and reused its `dispatch` instance.

**Corrected 2026-12-01:** before the plan review, added `> **Started:**` and `**Threat model:**`, specified fallback to findings pass metadata for receipts predating `writer`/`writer_model`, defined exact `--since`/`--matched` semantics and read-only refusal behavior, and added byte-equality verification after `self-sync`.

> **Verified:** 2026-12-02 | §1 | 4677e5725dfa39040327e914d5ce503b956e2d6d
> **Review:** `docs/reviews/d00-t06-s1.json`

## 2. Exact writer model on every receipt

> **Started:** 2026-12-01T23:52Z

**Corrected 2026-12-02:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-01T22:55Z; its review chain is kept as `docs/reviews/00-reviewer/D00-T06-s2-chain1.md`.

Only 30% of Claude's receipts and 2% of Gemini's name the writer model, so a writer's numbers blend models (Gemini ran three in 8 days). The dispatcher takes the writer model with the writer, and `stamp` refuses a receipt without it.

**Phase:** 0
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux hosts running Python 3.11+ stdlib only; `review-dispatch.py` resolves the authoritative exact writer model from `--writer-model` (attended work) or `CONCLAVE_WRITER_MODEL` (unattended work), validating the raw value with `fullmatch` without stripping (`^[A-Za-z0-9][A-Za-z0-9._:/@+\[\]-]{0,127}$`, rejecting empty, leading/trailing whitespace, newlines, control chars, and unversioned bare aliases such as `opus`, `sonnet`, `haiku`, `claude`, `gemini`, `agy`, `codex`, `gpt`, `o1`, `o3`, `o4`, `default`, `auto`, `latest`, requiring a hyphen or version digit); explicit `--writer-model ""` or an invalid explicit flag is always refused even when `CONCLAVE_WRITER_MODEL` is valid, and conflicting non-empty `--writer-model` vs `CONCLAVE_WRITER_MODEL` is refused before any reviewer subprocess starts; read-only flags (`--check-pin`, `--list-rounds`, `--ledger`) remain usable without a writer model; `_read_findings` accepts optional `- Writer model: <model>` in both `ROUND_LINE` and `COMPLETION_LINE` (rejecting duplicates or invalid values while remaining backwards-compatible with pre-`§2` findings files); `todo_graph` uses one shared helper over `returned_review` and `returned_one_pass` across every referenced findings file for both construction (`stamp`) and read-back (`receipt_data_ok`/`validate`), requiring every returned pass to carry a valid `writer_model` and agree on one model, persisting `writer_model` at top level and per pass (`plan`, `reviews[*]`, `completion`, and `reconciliations[*]`), and including it in `same_request` retry equality; existing pre-`§2` receipts in any repository's configured `layout.receipts` directory are frozen by canonical `receipt_digest` under `before_writer_model` in `legacy-receipts.json` (with a `todo-graph.py freeze-legacy` adoption step); in-flight sections whose plan review predates `§2` (including `D00 T06 §2` itself) cut over via `todo-graph.py replan` after implementation (preserving the pre-change chain as `*-chain1.md` and starting a qualifying chain where every pass carries genuine `- Writer model:` metadata, never backfilling); `unattended-run.py` refuses bare alias models in `load_profile`, exports `CONCLAVE_WRITER_MODEL=<model>` via `tmux respawn-pane -e`, and records `model` in the run marker (preserving/checking it on resume; full campaign-level pinning in the run file stays owned by `D00 T06 §8`); `writer-scorecard.py` restricts receipt `writer_model` fallback to live-chain passes (never assigning a live receipt's model to archived `*-chainN.md` unknown-model passes); skill templates are edited in `.claude/` and propagated via `forge.py skill-copies` and `forge.py self-sync`.

**Build order:**

1. Add `--writer-model` and `CONCLAVE_WRITER_MODEL` resolution/validation (raw `fullmatch`, alias rejection, explicit-empty/invalid/conflict refusal, read-only bypass) to `kits/reviewer/templates/scripts/review-dispatch.py`, write `- Writer model: <model>` in `record` and `record_completion`, parse/validate it in `_read_findings`, and limit `kits/reviewer/templates/scripts/writer-scorecard.py` receipt fallback to live-chain passes (not archived `*-chainN.md`). Done when: missing, whitespace-padded, alias, explicit-empty, invalid-explicit-with-valid-env, and conflicting values are refused with exit 2 before any stub reviewer starts; round-trip tests cover all four pass kinds; and scorecard tests prove archived unknown-model passes stay unknown.
2. Add one shared returned-pass model extractor in `kits/todo/templates/scripts/lib/todo_graph.py` used by `stamp` and `receipt_data_ok` (`building=False`), comparing serialized receipt fields in `same_request`, persisting `writer_model` at top level and per pass (`plan`, `reviews[*]`, `completion`, `reconciliations[*]`) across both three-pass and rotation policies, registering `before_writer_model` in `_frozen`, and adding a `freeze-legacy --rev <git-rev>` adoption subcommand (using `git ls-tree -z` and bound to `before_writer_model_rev`; freezing pre-`§2` SDK receipts in `docs/reviews/legacy-receipts.json`); update `kits/unattended/templates/scripts/lib/unattended.py` (`load_profile` rejecting bare/moving/overlength aliases on launch while `strict_model=False` keeps `stop` and `heartbeat` working for pre-upgrade marked runs) and `kits/unattended/templates/scripts/unattended-run.py` (`_launch` exporting `CONCLAVE_WRITER_MODEL` and marker recording/checking `model` across fresh start, resume, and fallback); update all three authored skills (`review-todo-section`, `process-todo-section`, `independent-review`), prompt templates, and README, and run `forge.py skill-copies` + `forge.py self-sync`. Done when: `test_review_dispatch.py`, `tests.test_todo_graph -k writer_model`, `kits/unattended` launch/resume/stop tests, and `tests.test_forge` command/propagation checks all pass.

- [x] Add `--writer-model` and `CONCLAVE_WRITER_MODEL` resolution to `kits/reviewer/templates/scripts/review-dispatch.py` with raw `fullmatch` (no stripping), bare-alias rejection, refusal on explicit-empty, invalid-explicit-with-valid-env, or flag/env conflict before any reviewer starts, and read-only bypass (`--check-pin`, `--list-rounds`, `--ledger`). Done when: dispatcher tests verify every refusal/match case and confirm the stub reviewer never starts. Cheaper substitute: guessing the model from the CLI name.
- [x] Write `- Writer model: <model>` in `record` and `record_completion` in `kits/reviewer/templates/scripts/review-dispatch.py`, read and validate it back as `writer_model` in `_read_findings` (default `None` for pre-`§2` findings, rejecting duplicates or invalid values), and restrict `kits/reviewer/templates/scripts/writer-scorecard.py` receipt `writer_model` fallback to live-chain passes. Done when: round-trip tests pass for plan, round, completion, and reconciliation passes, and a scorecard test with one archived unknown-model pass and one live known-model pass from the same family yields `writer_model_known_share == 0.5`.
- [x] Extract `writer_model` via one shared helper over `returned_review` and `returned_one_pass` in `kits/todo/templates/scripts/lib/todo_graph.py`, record `writer_model` at top level and per pass (`plan`, `reviews[*]`, `completion`, `reconciliations[*]`) in `stamp`, enforce presence and single-model equality across all returned passes in both `stamp` and `receipt_data_ok` (plus `same_request` retry equality), register `before_writer_model` in `_frozen` with a `freeze-legacy` adoption command for any configured `layout.receipts`, and freeze pre-`§2` SDK receipts in `docs/reviews/legacy-receipts.json`. Done when: tests cover both three-pass and rotation policies, failed-attempt-then-success, mismatched intermediate pass, identical vs differing interrupted-stamp retry, standalone `validate` rejecting findings-vs-receipt mismatch, frozen/tampered/malformed/new `before_writer_model` cases, and in-flight cutover via `replan`.
- [x] Reject bare alias models in `kits/unattended/templates/scripts/lib/unattended.py` `load_profile`, export `CONCLAVE_WRITER_MODEL=<model>` in `kits/unattended/templates/scripts/unattended-run.py` `_launch` via `tmux respawn-pane -e`, and record/preserve `model` in the run marker across fresh start, resume (refusing a profile model change on resume while handling legacy markers without `model`), and fallback to fresh start. Done when: launch and resume tests find `CONCLAVE_WRITER_MODEL=<model>` in the tmux argv and verify fresh start, matching resume, mismatched resume refusal, legacy marker transition, and fallback.
- [x] Teach attended work to pass `--writer-model <model>` (noting `CONCLAVE_WRITER_MODEL` for unattended runs) in every non-read-only `review-dispatch.py` command in `kits/todo/templates/.claude/skills/review-todo-section/SKILL.md`, `kits/todo/templates/.claude/skills/process-todo-section/SKILL.md`, and `kits/reviewer/templates/.claude/skills/independent-review/SKILL.md`. Done when: a `tests/test_forge.py` check verifies every non-read-only dispatch command in those three source skills carries `--writer-model`.
- [x] Run `python forge.py skill-copies` and `python forge.py self-sync`, update existing test helpers that invoke `review-dispatch.py` or `stamp` to supply a test writer model, and cut over `D00 T06 §2` itself via `todo-graph.py replan` so its own qualifying chain carries genuine `- Writer model:` metadata on every pass. Done when: `skill-copies --check` exits 0, the self-sync test passes, `docs/reviews/00-reviewer/D00-T06-s2-chain1.md` preserves the pre-change chain, the live plan pass in `docs/reviews/00-reviewer/D00-T06-s2.md` carries `- Writer model:`, and all affected suites pass.
- [x] Commit: `reviewer, todo: every receipt names the writer model`

**Test checkpoint:** `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_review_dispatch.py"` and `python -m unittest tests.test_todo_graph -k writer_model` pass.

**Corrected 2026-12-01 (plan review):** addressed all 7 plan-review findings (`docs/reviews/00-reviewer/D00-T06-s2.md`): (1) `todo-graph.py freeze-legacy --rev <git-rev>` reads pre-adoption receipt bytes from an immutable git revision under configured `layout.receipts`, preserves existing entries, writes atomically, and cannot widen exemptions from later working-tree receipts; (2) documented adoption order (finish active sections at `replan_cap` before freezing and upgrading; sections below cap cut over via `replan` to the next available `chainN`) and added a test at `replan_cap`; (3) rejected qualified moving aliases (`-latest`, `:latest`, `/latest`, `-current`, `-default`, `-auto`) alongside bare aliases while accepting digitless fixed IDs like `gemini-pro-orchestrator`; (4) persisted `reconciliations` as an ordered 1-to-1 list of `{run, candidate, writer_model}` (including `[]`) checked for cardinality and content in `receipt_data_ok` and `same_request`; (5) checked `old["model"] != profile["model"]` before cleanup/fallback in `unattended-run.py` and forced a clean fresh-session transition for legacy markers lacking `model`; (6) updated `--writer-model` across all 3 skills plus `plan-review-prompt.md`, `completion-review-prompt.md`, `reconciliation-review-prompt.md`, and `kits/reviewer/README.md` and covered all 7 in `test_forge.py`; (7) kept `same_request` comparing serialized receipt fields without a third findings read.

> **Verified:** 2026-12-02 | §2 | b2b6e33aafd799c577a133881e5995769c5b9798
> **Review:** `docs/reviews/d00-t06-s2.json`

## 3. Plan self-check before the plan review

> **Started:** 2026-12-02T04:15Z

Claude's plans draw 7.7 findings with a `P1` in 93% of plan reviews; Gemini's 6.0 and 75%. The standard is 6 or fewer and no `P1` on the first try. Before the plan review, the writer runs a written self-check that asks what the plan reviewer asks, and records it.

**Phase:** 0
**Depends:** D00 T06 §1
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux hosts running Python 3.11+ stdlib only in git repositories; `writer-scorecard.py --plan-classes` is strictly read-only over scanned repositories and findings files (no bytecode cache, link refusal via `review_layout.is_link`, per-file refusal exiting 2 while keeping readable results); `review-dispatch.py` validates the findings file's `## Plan self-check:` writer block under the existing per-section lock before starting any reviewer, treating writer Markdown (fenced code blocks, HTML comments, empty/placeholder answers, missing or duplicate question numbers) as untrusted text and leaving the findings file byte-identical on refusal; inputs are findings files, `.conclave/reviewers.toml` (`[schedule] plan_self_check = true`, off when absent), skill files, and CLI flags.

**Build order:**

1. Add `--plan-classes` to `kits/reviewer/templates/scripts/writer-scorecard.py` (tested in `test_writer_scorecard.py`), run it over the SDK's findings files, and record the top 10 plan-review `P1` classes with counts here. Done when: `test_writer_scorecard.py` passes and the 10-row table is recorded in this section.
2. Add the numbered plan self-check (13 questions: the 10 classes with counts plus five-part item rule, refusal/recovery paths, and threat model) to `kits/todo/templates/.claude/skills/process-todo-section/SKILL.md` step 2, add optional `[schedule] plan_self_check` (`bool`, off when absent) to `review_pin.py`, enforce the `## Plan self-check:` block before `--kind plan` in `review-dispatch.py` (tested in `test_three_pass.py` and `test_review_pin.py`), regenerate skill copies, and self-sync. Done when: `test_three_pass.py`, `test_review_pin.py`, `test_writer_scorecard.py`, and `tests/test_forge.py -k plan_self_check` pass.

- [x] Add `--plan-classes` (read-only, honoring `--repo`, `--reviewer-model`, `--since`, `--until`, `--json`) to `kits/reviewer/templates/scripts/writer-scorecard.py` extracting open `P1` findings from returned `plan` passes, classifying each by explicit `Class:` slug when present or deterministic ordered keyword/pattern taxonomy (`PLAN_P1_TAXONOMY`) otherwise, ranking the top 10 classes with counts and example refs, and testing it in `kits/reviewer/templates/scripts/tests/test_writer_scorecard.py`; run `python kits/reviewer/templates/scripts/writer-scorecard.py --repo . --plan-classes` on the SDK and record the 10-row table with counts in this section. Done when: `test_writer_scorecard.py` verifies exact counts, `--json` parity, date/model filters, and read-only execution, and the 10-row table is recorded here.
- [x] Write the numbered 13-item plan self-check (the 10 classes as one question each with its source finding count, plus the five-part item rule, refusal and recovery paths, and the `**Threat model:**` check of `D00 T05 §4`) and the exact `## Plan self-check:` writer-block format into `kits/todo/templates/.claude/skills/process-todo-section/SKILL.md` step 2. Done when: a `test_plan_self_check_present_across_all_agents` test in `tests/test_forge.py` verifies every question, source count, and the `## Plan self-check:` heading in all three agent copies (`.claude/`, `.agents/`, `.codex/`) after `skill-copies` and `self-sync`.
- [x] Add optional `[schedule] plan_self_check` (boolean, off when absent; validated in `THREE_PASS_OPTIONAL`, `check_plan_self_check`, `plan_self_check(schedule)`, `check_three_pass`, and `faults`; activated in the SDK pin in §11 and template pin in §13) to `kits/reviewer/templates/scripts/review_pin.py`, and refuse `--kind plan` in `kits/reviewer/templates/scripts/review-dispatch.py` under `plan_self_check = true` when `--record` is omitted or the findings file is missing, linked, non-regular, unreadable/non-UTF-8, or lacks exactly one valid top-level `## Plan self-check:` writer block (outside fenced code blocks and HTML comments, ending at the next top-level `# `/`## ` heading) answering all 13 numbered questions (`1.` through `13.`, each with non-empty non-placeholder plain-text prose, rejecting missing numbers, duplicates, out-of-range numbers, or blocks hidden in fences/comments) before any reviewer starts, leaving the findings file byte-identical. Done when: `test_review_pin.py` tests `true`/`false`/absent/invalid values and `test_three_pass.py` proves exit-2 refusal with zero reviewer calls and unchanged bytes for omitted `--record`, missing/invalid-UTF-8 file, missing/duplicate heading, missing/duplicate/borrowed item number, empty/placeholder/fenced/comment-only answers, and proves full retry acceptance through a stub reviewer with record preservation and `read_findings` read-back (and that `plan_self_check` absent/false preserves existing behavior). Cheaper substitute: a reminder line in the prompt.
- [x] Run `python forge.py skill-copies` and `python forge.py self-sync`. Done when: `python forge.py skill-copies --check` and `python -m unittest tests.test_forge -k self_sync` pass.
- [x] Commit: `todo: a plan self-check before every plan review`

**SDK top 10 plan-review `P1` classes (2026-12-02, `python kits/reviewer/templates/scripts/writer-scorecard.py --repo . --plan-classes`, 178 returned plan passes, 340 plan `P1` findings):**

| Rank | Plan P1 class | Count | Sample section |
| --- | --- | --- | --- |
| 1 | `unfalsifiable-or-weak-checkpoint` | 116 | `D00 T01 §10` (`D00-T01-s10-chain1.md`) |
| 2 | `missing-refusal-or-error-recovery` | 74 | `D00 T01 §1` (`D00-T01-s1.md`) |
| 3 | `other-plan-p1` | 35 | `D00 T01 §1` (`D00-T01-s1.md`) |
| 4 | `unverified-external-or-cli-contract` | 35 | `D00 T01 §10` (`D00-T01-s10-chain1.md`) |
| 5 | `contract-or-path-drift` | 19 | `D00 T01 §10` (`D00-T01-s10-chain1.md`) |
| 6 | `missing-backward-compat-or-migration` | 19 | `D00 T01 §10` (`D00-T01-s10-chain1.md`) |
| 7 | `missing-validation-or-edge-case` | 14 | `D00 T01 §2` (`D00-T01-s2.md`) |
| 8 | `missing-lock-or-concurrency-guard` | 11 | `D00 T01 §13` (`D00-T01-s13.md`) |
| 9 | `cross-platform-or-os-edge` | 7 | `D00 T05 §9` (`D00-T05-s9.md`) |
| 10 | `missing-threat-model-or-link-safety` | 7 | `D00 T02 §2` (`D00-T02-s2.revoked-2026-11-14.md`) |

**Test checkpoint:** `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_three_pass.py"`, `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_review_pin.py"`, `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_writer_scorecard.py"`, and `python -m unittest tests.test_forge -k plan_self_check -k self_sync -k markdown_table` pass.

**Corrected 2026-12-02 (plan review):** addressed all 8 plan-review findings (`docs/reviews/00-reviewer/D00-T06-s3.md`): (1) wired `plan_self_check = true` activation explicitly into §11 (SDK pin) and §13 (template pin) and clarified skill behavior when off; (2) enforced omitted `--record`, block boundary at next `# `/`## ` heading (blocking borrowed items), duplicate heading rejection, and fenced/commented heading rejection; (3) enforced link-ancestor, regular-file, and UTF-8 read refusals under the section lock with zero reviewer calls; (4) added full retry acceptance test through a stub reviewer with block preservation and `read_findings` read-back; (5) tested empty scans, `< 10` classes without padding, and partial error recovery in `test_writer_scorecard.py`; (6) tested explicit `Class:` precedence, ordered fallback, `other-plan-p1`, and stable tie-breaks with verified example refs; (7) ran `--plan-classes` from the kit source before authoring skill questions; (8) checked all 13 questions, source counts, and `## Plan self-check:` across all three generated agent copies after `skill-copies` and `self-sync`.

**Corrected 2026-12-02:** before plan review, added `> **Started:**`, `**Depends:** D00 T06 §1`, and `**Threat model:**`, specified the missing `--plan-classes` flag in `writer-scorecard.py` with unit tests, and gated the dispatcher's `## Plan self-check:` check behind optional `[schedule] plan_self_check = true` in `review_pin.py` (activated in §11/§13, matching `finding_classes` and `threat_model`).

> **Verified:** 2026-12-02 | §3 | 24969aa13f409f41cb042316fdcb4c2a736313b9
> **Review:** `docs/reviews/d00-t06-s3.json`

## 4. Done-when check before the completion review

> **Started:** 2026-12-02

Gemini asks for completion too early: a `P1` gap in 37% of completion reviews against Claude's 25%. Before a completion review is dispatched, the writer runs every `Done when:` of the section and records the result; the dispatcher refuses without it.

**Phase:** 0
**Depends:** D00 T06 §3
**Needs:** none
**Surface:** no
**Threat model:** trusted local writer and repository checkout; hostile inputs are malformed, truncated, fenced, commented, link-aliased, failing, mismatched, or placeholder `## Done-when check:` blocks in findings files and malformed checklists in TODO files; every refusal must occur under the section lock before spawning any reviewer CLI subprocess without mutating the findings file.

**Build order:**

1. Define the `## Done-when check:` writer block (`- Candidate: <40-char SHA>` plus one numbered `N. [PASS] <item reference> -> <command or observation> -> <observed result>` line per non-`Commit:` checklist item) and atomic writer update (`--write-done-when`) in the skill. Done when: the skill shows the format with an example in all three agent copies.
2. Add optional `[schedule] done_when_check` (bool, default off when absent; activated in §11 SDK pin and §13 template pin) to `review_pin.py`, and in `review-dispatch.py` add lock-coordinated atomic `--write-done-when` plus `--kind completion` validation (pre-lock refusal for missing/non-section `--record` or lock failure; under-lock candidate-SHA binding, one-to-one item-anchor matching, 3-part command/result validation, and link/UTF-8 safety) and attach the validated block verbatim to the reviewer prompt. Done when: dispatcher tests cover every refusal, atomic write recovery, stale-prompt retry handoff, and full passing completion.

- [x] Add the `#### Done-when check (before --kind completion)` block format (`- Candidate: <40-char SHA>` and `N. [PASS] <item reference> -> <command or observation> -> <observed result>`), atomic update command (`--write-done-when`), example, and rule "run it yourself, every item must pass" to `kits/todo/templates/.claude/skills/review-todo-section/SKILL.md` before the completion step (clarifying behavior when `done_when_check` is off vs on). Done when: `tests/test_forge.py` (`test_done_when_check_present_across_all_agents`) finds the heading, rule, candidate line, and example in all three generated agent copies.
- [x] Add optional `[schedule] done_when_check` (bool, off when absent) to `THREE_PASS_OPTIONAL` and `done_when_check(schedule)` helper in `kits/reviewer/templates/scripts/review_pin.py`. Done when: `test_review_pin.py` tests default `False`, `true`/`false`, and non-bool refusal.
- [x] Implement `check_done_when_check`, `check_section_done_when_check`, and lock-coordinated atomic `--write-done-when <file>` in `kits/reviewer/templates/scripts/review-dispatch.py`: refuse missing/non-section `--record` pre-lock and lock failure before reading; under the section lock verify link-ancestor/regular-file/UTF-8 safety, exact `- Candidate:` SHA binding to `--candidate`, non-empty committed checklist at `--candidate`, one-to-one item number and distinguishing item-anchor match (rejecting shared-anchor copy-paste, extra/missing/duplicate/borrowed rows, malformed items beside valid items, missing command or result fields, and failure/placeholder verdicts), and attach the exact validated block verbatim to the reviewer prompt inside `review()` (so even a retry with a stale `--prompt` delivers the validated block). Done when: `test_three_pass.py` (`DoneWhenCheckTests`) verifies every refusal with zero reviewer calls and unchanged findings bytes, failed/successful atomic `--write-done-when` preserving prior receipts, stale-prompt retry handoff to the stub reviewer, off-by-default preservation, and `read_findings` read-back. Cheaper substitute: counting lines without matching items.
- [x] Run `python forge.py skill-copies`, `python forge.py skill-copies --check`, and `python forge.py self-sync`. Done when: `python forge.py skill-copies --check` exits 0 and `tests.test_forge -k self_sync` passes.
- [x] Commit: `reviewer: a completion review waits for the writer's Done-when check`

**Test checkpoint:** `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_three_pass.py"`, `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_review_pin.py"`, `python forge.py skill-copies --check`, and `python -m unittest tests.test_forge -k done_when_check -k self_sync -k markdown_table` pass.

**Corrected 2026-12-02 (plan review):** addressed all 6 plan-review findings (`docs/reviews/00-reviewer/D00-T06-s4.md`): (1) attached the exact lock-validated `## Done-when check:` block verbatim to the reviewer input inside `review-dispatch.py` (cutting the separate `review-prompt.py` extraction so a retry with a stale `--prompt` still delivers the validated block); (2) bound the block to `- Candidate: <full 40-char SHA>` matching `--candidate`; (3) defined the 3-part `N. [PASS] <item reference> -> <command or observation> -> <observed result>` grammar with distinguishing per-item anchor matching and empty-checklist/extra-row/shared-anchor/borrowed-row refusals; (4) distinguished pre-lock refusals (omitted/non-section `--record`, lock failure) from under-lock validation; (5) added lock-coordinated atomic `--write-done-when` to preserve existing receipt bytes on interrupted writes; (6) added read-only `python forge.py skill-copies --check` to the build and test checkpoint.

**Corrected 2026-12-02:** before plan review, added `> **Started:**`, `**Depends:** D00 T06 §3`, and `**Threat model:**`, gated the completion check behind optional `[schedule] done_when_check = true` in `review_pin.py` (activated in §11/§13, matching `plan_self_check` and `threat_model`), and specified item-anchor matching, link/UTF-8 safety, and verbatim `review-prompt.py` inclusion.

> **Verified:** 2026-12-03 | §4 | 9294c1e4471c7eb842a34a68eeb67281295b0b82
> **Review:** `docs/reviews/d00-t06-s4.json`

## 5. In-scope findings fixed, not filed

> **Started:** 2026-12-03T00:25Z

Claude filed 8% of findings for a later section under the same reviewer (26% all-time) against Gemini's 3%. Only out-of-scope work becomes a new section. A `- Filed:` line must say why the finding is out of scope, and `stamp` refuses a filed `P1` or `P2` whose cited lines are in the section's own change.

**Phase:** 0
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux/WSL hosts running Python 3.11+ stdlib only in a git repository; hostile inputs are `- Filed:` lines omitting `because` or hiding placeholder/empty reasons inside Markdown links, fences, or HTML comments, and filed `P1`/`P2` findings citing lines modified by the section's own commits (`plan_candidate..stamped_sha` or `plan_candidate..last_reviewed_sha`) with or without explicit `gap N` labels; existing stamped receipts in `docs/reviews/` must stay valid under `todo-graph.py validate` (`building=False`).

**Build order:**

1. Require `- Filed: DNN TNN §N (gap N, summary) because out-of-scope reason` in `review-todo-section/SKILL.md` and in `review-dispatch.py`'s resolution check (`_has_resolution_entry`) plus new `stamp` checks (`building=True`). Done when: all three generated agent copies carry both rules and `test_three_pass.py` refuses `- Filed:` without a non-empty plain-text `because` reason outside links/placeholders.
2. Refuse at `stamp` (`building=True` in `kits/todo/templates/scripts/lib/todo_graph.py`) a `- Filed:` `P1` or `P2` whose cited `file:line` (parsed through `review-dispatch.py`'s `finding_items` and `_parse_item_citations`) falls in the section's own candidate diff (`git diff -U0 plan_candidate stamped_sha` and `git diff -U0 plan_candidate last_reviewed_sha`), naming the finding and cited `file:line`. Done when: `tests/test_todo_graph.py` refuses in-diff filed `P1`/`P2` (writing no receipt), accepts out-of-diff filed `P2` and in-diff filed `P3`, and `todo-graph.py validate` passes on all existing receipts.

- [x] Add the `- Filed: DNN TNN §N (gap N, summary) because out-of-scope reason` clause and the in-scope rule (only out-of-scope findings are filed; in-scope `P1`/`P2` in the section's diff are fixed in the cycle) across every filing route in `kits/todo/templates/.claude/skills/review-todo-section/SKILL.md` (Round 1, reconciliation, `filed`, `capped`, and rotation completion, removing all contradictory reasonless `- Filed:` examples). Done when: after `skill-copies` and `self-sync`, `tests/test_forge.py` (`test_filed_because_and_in_scope_rule_across_all_agents`) finds both rules and zero reasonless `- Filed:` examples in all three generated agent copies.
- [x] Refuse any unfenced, uncommented `- Filed:` line without a non-empty plain-text `because` reason (outside parentheses, Markdown links, placeholders, fences, and HTML comments) across all writer tails before accepting any resolution in `kits/reviewer/templates/scripts/review-dispatch.py` (`D00 T01 §12`, so a mixed valid `- Implemented:` + invalid `- Filed:` in either order still refuses) and on new stamps (`building=True`) in `kits/todo/templates/scripts/lib/todo_graph.py`, updating any existing fixture lines in `test_three_pass.py` and `tests/test_todo_graph.py` that omit `because`. Done when: both `test_three_pass.py` and `tests/test_todo_graph.py` refuse missing/empty/placeholder/link-only/comment-only `because` and mixed valid+invalid entries in both orders, ignore fenced examples alongside valid filings, and accept a substantive visible `because` reason.
- [x] Refuse in `stamp` (`building=True` in `kits/todo/templates/scripts/lib/todo_graph.py`) any `- Filed:` `P1` or `P2` finding whose cited `file:line` (from `review-dispatch.py`'s `finding_items` and `_parse_item_citations`, checking every citation in the finding) intersects the plan-to-pass diff (`git diff -U0 plan_candidate pass_candidate`, cached per candidate, refusing on nonzero git exit even with partial stdout) for the pass that produced the finding, binding each `- Filed:` line to its pass and finding before destination deduplication (accepting unambiguous unlabeled matches and refusing ambiguous unlabeled filings when multiple open findings include a `P1`/`P2`), naming the finding number, severity, and `file:line` while leaving existing pre-rule stamped receipts valid under `validate` (`building=False`). Done when: `tests/test_todo_graph.py` proves shifted-line Round 1 refusal, multi-citation second-hit refusal, ambiguous vs unambiguous unlabeled filing, nonzero git-diff refusal with partial stdout, zero receipt/TODO mutation on refusal, out-of-diff `P2` and in-diff `P3` acceptance, pre-rule receipt `building=False` parity vs new `stamp` refusal, and `python scripts/todo-graph.py validate` passes. Cheaper substitute: trusting the writer's `because`.
- [x] Run `python forge.py skill-copies`, `python forge.py skill-copies --check`, and `python forge.py self-sync`. Done when: `python forge.py skill-copies --check` exits 0 and `tests.test_forge -k filed_because -k self_sync` passes.
- [x] Commit: `todo: in-scope findings are fixed in the cycle, never filed`

**Test checkpoint:** `python -m unittest tests.test_todo_graph -k filed`, `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_three_pass.py" -k resolution`, `python forge.py skill-copies --check`, `python -m unittest tests.test_forge -k filed_because -k self_sync -k markdown_table`, and `python scripts/todo-graph.py validate` pass.

**Corrected 2026-12-03 (plan review):** addressed all 6 plan-review findings (`docs/reviews/00-reviewer/D00-T06-s5.md`): (1) compare each finding against `git diff -U0 plan_candidate pass_candidate` for the pass that produced its citation (handling shifted lines across rounds); (2) bind each `- Filed:` line to its pass and finding before deduplication, accepting unambiguous unlabeled matches and refusing ambiguous ones; (3) validate every writer-authored `- Filed:` line before accepting any resolution at both dispatch and new-stamp entry points (testing mixed valid+invalid in both orders, link/comment-only reasons, and fenced examples); (4) refuse nonzero git-diff exit even with partial stdout leaving TODO and receipt unchanged; (5) update all filing routes in `review-todo-section/SKILL.md` (Round 1, reconciliation, `filed`, `capped`, rotation) and verify after generation; (6) add `python scripts/todo-graph.py validate` to the checkpoint and pair a pre-rule `building=False` receipt with an equivalent new `stamp` refusal.

**Corrected 2026-12-03:** before plan review, added `> **Started:**` and `**Threat model:**`, grounded the citation parser reuse (`review-dispatch.py` `finding_items` and `_parse_item_citations`), scoped the new `stamp` checks to `building=True` so all existing stamped receipts stay valid under `validate`, specified diff range (`plan_candidate..stamped_sha` and `plan_candidate..last_reviewed_sha`), and added read-only `python forge.py skill-copies --check`.

> **Verified:** 2026-12-03 | §5 | 9013d90051e55c608ec45c7c58d06ed03b6eb09c
> **Review:** `docs/reviews/d00-t06-s5.json`

## 6. Evidence on every fix note

> **Started:** 2026-12-03T00:47Z

**Corrected 2026-12-03:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-03T00:39Z; its review chain is kept as `docs/reviews/00-reviewer/D00-T06-s6-chain2.md`.

**Corrected 2026-12-03:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-03T00:35Z; its review chain is kept as `docs/reviews/00-reviewer/D00-T06-s6-chain1.md`.

Claude's fix notes cite evidence 30 to 38% of the time, median 130 characters; Gemini's 68%. Every `- Implemented:` line names the commit, the `file:line` and the check it passed, and the dispatcher refuses the next pass otherwise.

**Phase:** 0
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux/WSL hosts running Python 3.11+ stdlib only in a git repository; hostile inputs are unfenced, uncommented `- Implemented:` items (single-line, multiline, or bare `- Implemented:` markers with or without continuation lines) missing a plain-text description after stripping optional `gap N` identifiers and format delimiters, a commit-typed git SHA (rejecting annotated tag SHAs that peel to a commit), a `file:line` location, or a passing `; check -> result` clause (rejecting empty/placeholder results and explicit failures such as `failed`, `error`, or nonzero exit codes), hiding any required field inside Markdown links/autolinks/parentheses/HTML comments/fences, citing an unknown or non-commit SHA, a nonexistent or non-blob path (directory/tree or submodule/gitlink), POSIX or Windows absolute/UNC paths or `..` traversal on either OS, a line `<= 0` or past the end of the file at that commit (including 0-line empty blobs or files whose working-tree length differs from the cited commit), mixing a valid resolution (`- Implemented:`, `- Filed:`, `## Writer note:`) with an invalid or bare `- Implemented:` item in the same tail or across separate retry tails in either order, capped-stamp or rotation-pin bypasses (dispatching a regular round under a rotation pin or stamping `:capped`, `:completed`, or `:filed` with commit-only notes or multiline SHAs skipped by single-line regexes), and git object-read failures when repository storage becomes unavailable after commit lookup succeeds (must refuse before calling the reviewer and recover on retry once access returns).

**Build order:**

1. Define one canonical `- Implemented: gap N, what, in sha at file:line; check -> result` example in `kits/todo/templates/.claude/skills/review-todo-section/SKILL.md` referenced explicitly from all three routes (reconciliation after gaps, cap-ships `capped`, rotation completion), and document the same format in `kits/reviewer/templates/docs/reconciliation-review-prompt.md`. Done when: `tests/test_forge.py` verifies the canonical example, all three route references, zero legacy evidence-less examples across all three generated agent copies, and the reconciliation prompt.
2. Extend `_has_resolution_entry`, the reconciliation pre-dispatch branch (`:2775`, `:3034`), and the rotation regular-round pre-dispatch check in `kits/reviewer/templates/scripts/review-dispatch.py`, plus new stamp validation (`building=True` for `:capped`, `:completed`, and `:filed`, using assembled multiline items and their parsed SHAs for both evidence validation and capped gap/ancestry accounting in `kits/todo/templates/scripts/lib/todo_graph.py`), to validate every unfenced, uncommented `- Implemented:` item (recognized by `^- Implemented:(?:\s|$)`) across all eligible writer tails before accepting any resolution: substantive plain-text description after stripping `gap N` and delimiters, git object of exact type `commit` (`git cat-file -t sha == commit`), every cited `file:line` verified as a git `blob` at a cited commit on that item with `1 <= line <= line_count` (refusing git object-read failures before calling the reviewer), and a passing visible `; check -> result` clause (requiring an explicit passing token and refusing explicit failure indicators), with diagnostics naming the failing field and advertising the full format. Done when: dispatcher, capped/rotation stamp, and install tests pass for every refusal, retry-recovery, and acceptance case while historical receipts remain valid under `todo-graph.py validate`.

- [x] Add one canonical `- Implemented: gap N, what, in sha at file:line; check -> result` example to `kits/todo/templates/.claude/skills/review-todo-section/SKILL.md` with explicit references from all three routes (reconciliation after gaps, cap-ships `capped`, rotation completion) and zero legacy evidence-less `- Implemented:` examples, and document the format in `kits/reviewer/templates/docs/reconciliation-review-prompt.md`. Done when: `tests/test_forge.py` (`test_implemented_evidence_format_across_all_agents`) verifies the canonical example, all three route references, and absence of legacy examples in all three generated agent copies plus both reconciliation prompt copies.
- [x] Extend `_has_resolution_entry`, the reconciliation pre-dispatch branch (`:2775` and `:3034`), and the rotation regular-round pre-dispatch check in `kits/reviewer/templates/scripts/review-dispatch.py` to recognize every unfenced, uncommented `- Implemented:` marker (`^- Implemented:(?:\s|$)`, including bare markers and continuation lines) across all eligible writer tails before `any(...)` accepts any tail, requiring: (a) substantive plain-text description outside links after stripping `gap N` prefixes and delimiters; (b) a git object whose own type is `commit` (`git cat-file -t sha == commit`, refusing annotated tag SHAs); (c) at least one `file:line`; and (d) a visible passing `; check -> result` clause (requiring an explicit passing token such as `pass`/`passed`/`ok`/`exit 0`/`0 failed` and rejecting explicit failure indicators such as `fail`/`failed`/`error`/nonzero `exit N` unless zero-prefixed). Update both refusal diagnostics (`:2775` and `:2785`) to advertise the full evidence format and name the failing field, and update existing reconciliation fixtures in `test_three_pass.py` and `tests/test_three_pass_install.py` to supply full evidence lines. Done when: `test_three_pass.py` refuses each independently hidden/missing field, `gap 1`-only description omission (accepting once description is added), bare `- Implemented:` beside a valid `- Filed:` (and accepts a bare marker whose full evidence starts on the continuation line), unknown SHA, annotated tag SHA, empty/placeholder/link-only/comment-only/explicitly-failing (`2 failed`) check results, mixed valid+invalid entries in the same tail and across separate retry tails in both orders, and rotation-pin regular-round dispatch with commit-only notes (with zero reviewer calls on refusal and acceptance on retry after fixing), and verifies the advertised diagnostic format filled with real evidence clears the refusal. Cheaper substitute: a regex for 7 hex chars, `rev-parse sha^{commit}` peeling tags, or checking only the first tail.
- [x] Verify every cited `file:line` on each `- Implemented:` item exists as a git `blob` at a cited commit SHA on that item with `1 <= line <= line_count` (rejecting POSIX `/...` and Windows drive/UNC absolute paths on both OSes, `..` traversal, missing paths, directories/trees, submodules/gitlinks, line `<= 0`, lines past commit EOF including 0-line empty blobs, items mixing one valid and one invalid `file:line`, and git object-read failures with an explicit evidence-unverifiable refusal and zero reviewer calls). Done when: `test_three_pass.py` tests a file whose length differs between cited commit and working tree in both directions, refuses every invalid path/type/line/mixed-location case, refuses a simulated git blob-read failure before calling the reviewer and accepts the same note on retry once access returns, and accepts line 1 through commit EOF.
- [x] Apply the same `- Implemented:` evidence validator to assembled multiline raw writer entries on new stamps (`building=True`) in `kits/todo/templates/scripts/lib/todo_graph.py` across `:capped`, three-pass `:filed`, and rotation `:completed`/`:filed` routes (preserving read-back of historical stamped receipts under `building=False`), using the assembled item and its parsed commit SHA for capped gap coverage and repair-commit ancestry, and update the capped missing-gap diagnostic (`todo_graph.py:833`) to advertise the full `- Implemented: gap N, what, in commit at file:line; check -> result` format. Done when: `tests/test_todo_graph.py` refuses commit-only and failed-check notes on capped, three-pass `:filed` (with a commit-only `- Implemented:` beside a valid `- Filed:`), and rotation stamps, accepts each after correcting the note, accepts multiline capped notes with the SHA on a continuation line, refuses an ineligible repair commit SHA on a continuation line, exercises the updated capped missing-gap diagnostic repair through `stamp`, and `python scripts/todo-graph.py validate` passes on all existing receipts.
- [x] Run `python forge.py skill-copies` and `python forge.py self-sync`. Done when: both commands exit 0 and `tests.test_forge -k self_sync` passes.
- [x] Commit: `reviewer: every fix note carries its commit, line and check`

**Test checkpoint:** `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_three_pass.py"`, `python -m unittest tests.test_todo_graph -k capped_evidence`, `python -m unittest tests.test_three_pass_install`, `python forge.py skill-copies --check`, `python -m unittest tests.test_forge -k implemented_evidence -k self_sync -k markdown_table`, and `python scripts/todo-graph.py validate` pass.

**Corrected 2026-12-03 (plan review, chain 2):** addressed all 4 findings (`docs/reviews/00-reviewer/D00-T06-s6.md`): (1) enforced the `- Implemented:` evidence validator on three-pass `:filed` stamps alongside `:capped` and rotation `:completed`/`:filed` (`building=True` in `todo_graph.py`) and added mixed-tail refusal + corrected acceptance tests; (2) required numeric-zero exit codes (refusing `exit 01`), scoped `0 failed`/`0 errors` to their own count so mixed pass+fail results fail in both orders (`12 passed, 1 failed` / `1 failed, 12 passed`), and added `; -> passed` missing-check refusal; (3) updated `todo_graph.py:833` capped missing-gap diagnostic to advertise the full evidence format and exercised it through `stamp`; (4) updated the checkpoint to run the full `test_three_pass.py` module instead of case-sensitive `-k resolution`.

**Corrected 2026-12-03 (plan review, replan chain 2):** addressed all 6 findings from `docs/reviews/00-reviewer/D00-T06-s6-chain2.md`: (1) enforced the evidence validator on rotation-pin regular-round dispatch and new rotation stamps (`:completed`/`:filed`) and added rotation to `**Threat model:**`; (2) defined passing-result verification rejecting explicit failure indicators (`2 failed`, nonzero exit) and added failed results to `**Threat model:**`; (3) switched capped-stamp gap coverage and repair-commit ancestry to assembled multiline items and their parsed SHAs (testing continuation-line SHA acceptance and ineligible-SHA refusal); (4) required substantive description text after stripping `gap N` prefixes and delimiters; (5) recognized bare `- Implemented:` markers (`^- Implemented:(?:\s|$)`) for both empty-item refusal and continuation-only acceptance; (6) removed duplicate `skill-copies --check` from the build step so it runs once in the checkpoint.

> **Verified:** 2026-12-03 | §6 | dd0fa345234d44c1d3394fced793407e8429a939
> **Review:** `docs/reviews/d00-t06-s6.json`

## 7. Hook checks rerun in CI on every pushed commit

> **Started:** 2026-12-03T03:29Z

**Corrected 2026-12-03:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-03T03:25Z; its review chain is kept as `docs/reviews/00-reviewer/D00-T06-s7-chain1.md`.

Claude's logged slips: a refused commit swept a fix in under the wrong message, and one `--no-verify` commit. A local hook cannot see a commit made around it, so CI reruns the pre-commit checks on each pushed commit, and the skills say to check `git log -1` after every commit.

**Phase:** 0
**Needs:** none
**Surface:** no
**Threat model:** Windows (Git Bash / `sh`) and Linux/WSL hosts running POSIX `sh` and Python 3.11+ stdlib only in a git repository; hostile inputs are commits created with `git commit --no-verify` that introduce design-lint violations or unapproved baseline growth in UI files, or stage TODO/receipts/plan changes with a stale generated plan or invalid TODO graph (including root commits, merge commits, commits moving `layout.plan` or `layout.receipts` outside `todo/`, commits pushed mid-range before a later fix on a normal push, new branch, or force-push, and hostile intermediate commits that replace `scripts/todo-graph.py` or `scripts/design-lint.py` with a passing stub), workflow concurrency coalescing that could drop an intermediate push range, invalid/unknown/non-commit `--commit` arguments (such as an annotated tag or blob SHA or extra args), dirty working trees or staged indexes that `--commit` must never mutate, and interrupted runs, full disks, or Windows locked files where a shell exit trap cannot run or worktree removal fails without leaving silent leftovers or touching unrelated worktrees.

**Build order:**

1. Add `--commit sha` to `kits/base/templates/scripts/design-lint.py` (pure git-object linting + parent baseline check) and `--root path` to `kits/todo/templates/scripts/todo-graph.py` (so trusted caller validation code checks any historical tree as pure input). Done when: unit tests pass for UI-only violations, unapproved baseline growth, and `--root` validation against a tree whose own validator script is a stub returning 0.
2. Add `--commit sha` (`--commit=sha`) and `--commit-range before after` modes to `kits/todo/templates/scripts/hooks/pre-commit` with lazy worktree creation, trusted caller execution of `design-lint.py` and `todo-graph.py`, shared fresh-tree exemption, and recoverable scoped worktree cleanup. Done when: `tests/test_pre_commit_hook.py` passes for all fixtures (clean, non-TODO, UI-only design-lint failure, stale-plan, invalid-graph, fresh-install vs missing-plan, root, merge, relocated layout, stubbed-validator intermediate commit, normal/new-branch/force-push ranges, bad args/refs, dirty-tree preservation, and scoped cleanup failure with an unrelated worktree present).
3. Add a dedicated `.github/workflows/pre-commit-commits.yml` workflow (no shared concurrency group, `fetch-depth: 0`) running `sh scripts/hooks/pre-commit --commit-range` on `push`/`pull_request` and `--commit HEAD` on `workflow_dispatch`, and add the commit hygiene rule to `kits/todo/templates/.claude/skills/process-todo-section/SKILL.md`. Done when: `tests/test_forge.py` verifies the workflow definition and all three generated agent copies, and the SDK's push CI run shows `pre-commit-commits` green.

- [x] Add `--commit sha` mode to `kits/base/templates/scripts/design-lint.py` (mutually exclusive with `--staged` and `--update-baseline`, exit 2) that resolves `conclave-design.json` / auto-detect markers from `sha`'s git tree, lints UI files changed in `sha` (`git diff-tree --no-commit-id --name-only -r -m --first-parent --root -z --diff-filter=ACMR sha`) against `sha`'s baseline, and rejects unapproved baseline growth vs `--base` or `sha^`, and add `--root path` to `kits/todo/templates/scripts/todo-graph.py` so `validate`, `plan`, `receipts`, and `plan-path` read an arbitrary tree using the caller's trusted validator code. Done when: `tests/test_pre_commit_hook.py` verifies UI-only violation and baseline-growth refusals in both `--staged` and `--commit` modes and verifies `--root` catches an invalid graph even when the target tree's `scripts/todo-graph.py` is a stub returning 0. Cheaper substitute: running `--staged` inside a detached worktree or executing scripts from the historical commit checkout.
- [x] Add `--commit sha` (`--commit=sha`) and `--commit-range before after` modes to `kits/todo/templates/scripts/hooks/pre-commit`: validate `sha` is an exact git `commit` object (rejecting annotated tags, blobs, unknown refs, and extra args), run trusted `$root/scripts/design-lint.py --commit sha` when present, resolve commit and parent `todo/plan.json` layouts and classify changed paths from git objects first (creating a temporary detached worktree only when a watched path changed), share the fresh-tree exemption (`[0-9][0-9]-*/TODO-*.md` and configured plan path), run trusted `$root/scripts/todo-graph.py --root` `validate` and `plan --check`, and remove only this invocation's worktree in scoped cleanup (no repo-wide `git worktree prune`, preserving any prior check failure exit code and reporting any remaining path on cleanup failure); in `--commit-range before after`, walk all commits reachable from `after` for all-zero `before`, `before..after` for non-zero `before` (handling force-pushes with known non-ancestor `before`), and fail loudly on any revision-enumeration error. Done when: `tests/test_pre_commit_hook.py` passes for clean, non-TODO (verifying no worktree created), UI-only design-lint failure, `--no-verify` stale-plan/invalid-graph, fresh-install vs missing-plan, root commit, merge commit, relocated `layout.plan`/`layout.receipts` outside `todo/`, stubbed-validator intermediate commit, normal/new-branch/force-push ranges, bad args/refs (both spellings, annotated tag, blob, extra args), unchanged dirty tree/index, and scoped cleanup failure while an unrelated worktree exists. Cheaper substitute: checking only `HEAD`, creating a worktree unconditionally, or running `git worktree prune`.
- [x] Add a dedicated `.github/workflows/pre-commit-commits.yml` workflow (`ubuntu-latest`, `fetch-depth: 0`, `permissions: contents: read`, no `concurrency:` group so rapid pushes never coalesce away an intermediate push range) that runs `sh scripts/hooks/pre-commit --commit-range` on `push` (`github.event.before`, `github.sha`) and `pull_request` (`base.sha`, `head.sha`), and `--commit HEAD` on `workflow_dispatch`. Done when: `tests/test_pre_commit_hook.py` verifies the workflow file has no concurrency group and calls `--commit-range`, and the SDK's push CI run shows `pre-commit-commits` green. Completed 2026-12-03: push run `https://github.com/rizonesoft/Conclave-SDK/actions/runs/47033370980` checked SHA `76101f705ecfda7564c7888c7eaf3f5576b6c453` and completed with `success`.
- [x] Add the commit hygiene rule under `### 7. Commit, then hand to review` in `kits/todo/templates/.claude/skills/process-todo-section/SKILL.md`: never pass `--no-verify`; after a refused commit inspect the full staged diff (`git diff --cached --stat`), unstage unintended paths (`git restore --staged path`) while preserving their working-tree edits, re-stage only the intended files, and commit again; check `git log --oneline -1` and `git status --short` after every commit. Done when: `tests/test_pre_commit_hook.py` finds the rule in all three generated agent copies (`.claude`, `.agents`, `.codex`).
- [x] Run `python forge.py skill-copies` and `python forge.py self-sync`. Done when: both commands exit 0 and `tests.test_forge -k self_sync` passes.
- [x] Commit: `todo: CI reruns the hook checks on every pushed commit`

**Test checkpoint:** `python -m unittest tests.test_pre_commit_hook`, `python -m unittest tests.test_forge -k self_sync -k markdown_table`, `python forge.py skill-copies --check`, and `python scripts/todo-graph.py validate` pass, and the push's CI run shows the dedicated `pre-commit-commits` workflow green.

**Corrected 2026-12-03:** after `D00-T06-s7-chain1.md` plan review (`replan`), added design-lint `--commit` parity and trusted `--root` validator boundary, dedicated `.github/workflows/pre-commit-commits.yml` without shared concurrency, full push range enumeration (`--commit-range`) for new branches and force-pushes, shared fresh-tree exemption, recoverable scoped worktree cleanup (no repo-wide prune), lazy worktree creation, full fixture coverage (root, merge, relocated layout, stubbed validator, UI-only, both flag spellings, tag/blob/extra args), and staged-diff inspection plus unstaging unintended files in the commit hygiene rule.

> **Verified:** 2026-12-03 | §7 | c2f112c38c7581e1a9495c320927288ba17645a9
> **Review:** `docs/reviews/d00-t06-s7.json`

## 8. One writer model per campaign

> **Started:** 2026-12-03T05:37Z

Gemini's numbers blend three models in 8 days. An unattended campaign records its writer model in the run file at start, and refuses a resume on another model; a model change starts a new campaign.

**Phase:** 0
**Needs:** none
**Surface:** no
**Threat model:** Linux/WSL hosts running `kits/unattended/templates/scripts/unattended-run.py` (Python 3.11+ stdlib only) with a JSON run marker (`build/unattended-run.json`), heartbeat state (`build/unattended-heartbeat.json`), and health file (`build/unattended-health.json`); hostile or drifted inputs are a profile or `--agent` switch attempting to resume an active or crashed campaign under a different `writer` or `writer_model` (same agent or cross-agent), legacy pre-§8 markers missing `writer`/`writer_model` (which must still enforce `agent`/`model` mismatch and upgrade on matching resume), and corrupted markers where `writer` disagrees with `agent`, `writer_model` disagrees with `model`, or `writer_model` is blank or contains whitespace.

**Build order:**

1. Record `writer` and `writer_model` in `build/unattended-run.json` in `kits/unattended/templates/scripts/unattended-run.py` `start` (validated by `read_marker`, keeping backwards compatibility with legacy markers via `LEGACY_KEYS`). Done when: `test_writer_model.py` reads both back and rejects corrupted or disagreeing markers.
2. Refuse `start` that resumes a run whose recorded writer or model differs from the launch writer or model before any process cleanup, preflight, or launch, leaving `build/unattended-run.json` byte-for-byte unchanged and naming `stop` as the new-campaign route. Done when: `test_writer_model.py` proves refusal on both same-agent model mismatch and cross-agent mismatch with unchanged marker bytes.
3. Carry `writer` and `writer_model` through heartbeat state (`STATE_KEYS`), `health_of`, `end_run`, `_record_end` (`stop` and retired-run paths), and `status` so the campaign's model is named in the final report and health/status output. Done when: `test_writer_model.py` verifies `writer` and `writer_model` in `end_run` output, `build/unattended-heartbeat.json`, `build/unattended-health.json`, `stop` record, and `status` output.

- [x] Write `writer` and `writer_model` into `build/unattended-run.json` in `kits/unattended/templates/scripts/unattended-run.py` `start` (alongside `agent` and `model`), add both to `MARKER_KEYS` and `LEGACY_KEYS`, and validate their type, non-whitespace format, and consistency with `agent`/`model` in `read_marker`. Done when: `kits/unattended/templates/scripts/tests/test_writer_model.py` reads both back from `start`, verifies legacy marker compatibility, and verifies `read_marker` rejects disagreeing or whitespace `writer`/`writer_model` values.
- [x] Refuse `start` that resumes a run whose recorded writer or model (`writer`/`writer_model`, falling back to `agent`/`model` on legacy markers) differs from the launch profile before process cleanup, preflight, or launch, naming the recorded writer/model, the launch writer/model, and `python3 scripts/unattended-run.py stop` to start a new campaign. Done when: `kits/unattended/templates/scripts/tests/test_writer_model.py` proves refusal on same-agent model mismatch, cross-agent mismatch, and legacy-marker mismatch with zero cleanup/launch calls and byte-identical `build/unattended-run.json`. Cheaper substitute: a warning line or starting a fresh session without stopping the old campaign.
- [x] Note the campaign's `writer` and `writer_model` in heartbeat `STATE_KEYS`, `health_of` (`build/unattended-health.json`), `end_run` final report output and `state["ended"]` (`build/unattended-heartbeat.json`), `_record_end` (`stop` / retired-run paths), and `status` output. Done when: `kits/unattended/templates/scripts/tests/test_writer_model.py` verifies `writer` and `writer_model` appear in a fixture run's `end_run` report, `build/unattended-heartbeat.json`, `build/unattended-health.json`, `_record_end`, and `status` output.
- [x] Commit: `unattended: one writer model per campaign`

**Test checkpoint:** `python -m unittest discover -s kits/unattended/templates/scripts/tests -p "test_*model*.py"` and `python -m unittest kits.unattended.templates.scripts.tests.test_run -k mismatch` pass.

**Corrected 2026-12-03:** before plan review, added `> **Started:**` and `**Threat model:**`, specified exact `MARKER_KEYS`/`LEGACY_KEYS` validation and consistency rules in `read_marker`, extended mismatch refusal to cover both same-agent and cross-agent writer/model changes before cleanup/launch, and specified `writer`/`writer_model` propagation across `STATE_KEYS`, `health_of`, `end_run`, `_record_end`, and `status`.

> **Verified:** 2026-12-03 | §8 | 740c6efb40386defb928f7d838910305069073f9
> **Review:** `docs/reviews/d00-t06-s8.json`

## 9. Equal audit sampling for both writers

> **Started:** 2026-12-03T07:42Z

273 audits of Claude's approved work found a missed `P1` 38% of the time; Gemini's work had 5. Stamped sections of each writer are drawn for an independent audit at one rate, set in the pin.

**Phase:** 0
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux/WSL hosts running Python 3.11+ stdlib only against `.conclave/reviewers.toml`, stamped receipt JSON files, and `audit-dNN-tNN-sN.md` files under `todo/plan.json` `layout.receipts`; hostile or malformed inputs are invalid `audit_rate` values in the pin (booleans, strings, negative numbers, values above 1, NaN/Inf), unnormalized writer names (`agy` vs `gemini`) that could split Gemini's sample pool, already-audited sections being re-drawn, non-receipt JSON files (such as `legacy-receipts.json`) or symlinks inside the receipts folder, and cross-writer RNG coupling where adding receipts for one writer perturbs another writer's deterministic sample.

**Build order:**

1. Add optional `audit_rate` (absent reads as `0.0`) to `THREE_PASS_OPTIONAL` and `check_audit_rate` / `audit_rate` in `kits/reviewer/templates/scripts/review_pin.py`. Done when: `test_review_pin.py` accepts `0`, `0.1`, `1.0`, and absent, and refuses `1.5`, `-0.1`, strings, booleans, and NaN/Inf.
2. Add `audit-sample [--seed N] [--rate R]` to `kits/todo/templates/scripts/lib/todo_graph.py` and `kits/todo/templates/scripts/todo-graph.py`, drawing deterministically per normalized writer (`agy` -> `gemini`) from unaudited stamped receipts at the pin's `audit_rate` and reporting `audit-dNN-tNN-sN.md` paths beside each receipt. Done when: `tests/test_todo_graph.py` (`-k audit_sample`) proves 20 Claude and 20 Gemini receipts at `0.1` draw 2 of each deterministically, skip already-audited receipts, and keep per-writer samples independent.
3. Print audit counts (`Aud`) alongside missed-P1 rate (`AudP1`) per writer in `kits/reviewer/templates/scripts/writer-scorecard.py`, add the phase-boundary audit sampling step to `kits/todo/templates/.claude/skills/process-phase/SKILL.md`, and run `python forge.py skill-copies` and `python forge.py self-sync`. Done when: scorecard tests verify `Aud` and `AudP1` per writer and `tests/test_forge.py` verifies `audit-sample` in all three generated agent copies (`.claude`, `.agents`, `.codex`).

- [x] Add `audit_rate` (absent reads as `0.0`) to `THREE_PASS_OPTIONAL` and add `check_audit_rate` and `audit_rate` in `kits/reviewer/templates/scripts/review_pin.py`, wired into `check_schedule` and `review_pin.py --check`. Done when: `kits/reviewer/templates/scripts/tests/test_review_pin.py` passes for absent (`0.0`), `0`, `0.1`, `1.0`, and refuses `1.5`, `-0.1`, `"0.1"`, `true`, `false`, and NaN/Inf.
- [x] Add `audit_sample(root, seed=0, rate=None)` in `kits/todo/templates/scripts/lib/todo_graph.py` and subcommand `audit-sample [--seed N] [--rate R]` in `kits/todo/templates/scripts/todo-graph.py`, reading `audit_rate` from the pin when `--rate` is omitted, normalizing `agy` to `gemini`, skipping non-receipt JSON and already-audited receipts (having `audit-dNN-tNN-sN.md` or `audit-dNN-tNN-sN-*.md` beside them), and drawing deterministically per writer via an independent per-writer seed. Done when: `tests/test_todo_graph.py` (`-k audit_sample`) verifies 20 Claude and 20 Gemini receipts at `0.1` draw 2 of each deterministically, skips already-audited receipts, handles `0` and `1.0`, and keeps per-writer samples independent.
- [x] Record each audit's target path beside the receipt as `audit-dNN-tNN-sN.md` in `audit-sample` output and print both audit count (`Aud`) and missed `P1` rate (`AudP1`) per writer in `kits/reviewer/templates/scripts/writer-scorecard.py`. Done when: `tests/test_todo_graph.py` (`-k audit_sample`) and `kits/reviewer/templates/scripts/tests/test_writer_scorecard.py` verify the scorecard prints audits and missed `P1` per writer from `audit-dNN-tNN-sN.md` files beside receipts.
- [x] Add the phase-boundary audit sampling step (`python scripts/todo-graph.py audit-sample --seed N`, auditing each drawn section with `review-todo-section` in audit stance into `audit-dNN-tNN-sN.md` beside its receipt) to `kits/todo/templates/.claude/skills/process-phase/SKILL.md`. Done when: `tests/test_forge.py` finds `audit-sample` and `audit-` in all three generated agent copies (`.claude`, `.agents`, `.codex`).
- [x] Run `python forge.py skill-copies` and `python forge.py self-sync`. Done when: both checks pass (`skill-copies --check` returns `check: true` and `tests.test_forge -k self_sync` passes).
- [x] Commit: `todo: stamped sections of both writers are audited at one rate`

**Test checkpoint:** `python -m unittest tests.test_todo_graph -k audit_sample`, `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_review_pin.py" -k audit_rate`, `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_writer_scorecard.py"`, `python -m unittest tests.test_forge -k self_sync -k markdown_table -k audit_sample`, and `python forge.py skill-copies --check` pass.

**Corrected 2026-12-03:** before plan review, added `> **Started:**` and `**Threat model:**`, specified strict `audit_rate` validation (rejecting booleans/strings/out-of-range/NaN/Inf), specified `agy` -> `gemini` normalization and independent per-writer deterministic seeding in `audit-sample`, aligned audit filenames with `writer-scorecard.py`'s `audit-dNN-tNN-sN.md` convention, and added `Aud` count column alongside `AudP1` in `writer-scorecard.py`.

> **Verified:** 2026-12-03 | §9 | 4ef06662b60c75755a5f7df465f0a541c89ada2c
> **Review:** `docs/reviews/d00-t06-s9.json`

## 10. Stall nudge for a live Gemini session

> **Started:** 2026-12-03T09:22Z

Gemini went idle twice with work uncommitted and stalled 11 minutes once, with no heartbeat of its own. The unattended heartbeat watches an `agy` session for a stall and nudges it in its own window. It never resumes a session that ended or whose window closed (global rule 11).

**Phase:** 0
**Needs:** none
**Surface:** no
**Threat model:** Linux and WSL hosts running Python 3.11+ stdlib only with `tmux` and `git` against `.conclave/unattended.json`, `build/unattended-run.json`, `build/unattended-heartbeat.json`, `build/claude-campaign-guard.json`, and the active phase run file; hostile or malformed inputs are invalid `stall_minutes` values in the user-edited run profile (booleans, strings, floats, zero or negative integers), symlinked or repo-escaping `run_file` paths or a stale guard owned by another run, an operator replacing the run between probe and cleanup/send, dead tmux sessions or dead panes (`pane_dead == 1`) that must never be nudged or relaunched (global rule 11), `git status` or `tmux` probe failures that must fail closed without nudging, prompt echo advancing `window_activity`, a crash or failed state write between sending and recording, and bookkeeping-only edits in the run file masquerading as uncommitted agent work.

**Build order:**

1. Add optional `stall_minutes` (default 8, positive integer) to `kits/unattended/templates/scripts/lib/unattended.py`, extend `end_run` in `kits/unattended/templates/scripts/unattended-run.py` to recheck a dead agent pane under `launch_lock`, and implement `agy_stall_state` (silence minutes, pane id/liveness, and non-bookkeeping dirty-tree state). Done when: `test_agy_stall.py` proves `stall_minutes` validation, dead-pane vs replacement vs indeterminate probe handling, and dirty-tree filtering of bookkeeping-only run-file edits.
2. Integrate one shared per-tick nudge decision in `tick` (`_agy_stall_nudge` + shared sender targeting the verified pane id, `STALL_PROMPT` precedence, episode claim persisted before send and immune to prompt echo, owned-guard containment-checked `- bookkeeping:` run-file logging with retry without resend, and `status` reporting), update `kits/unattended/templates/docs/unattended-run.md`, and register `tests/test_agy_stall.py` in `WindowlessTest.KIT_FILES`. Done when: `test_agy_stall.py` and affected `test_run.py` / `test_unattended.py` cases pass end to end across persisted state reloads and `status` output.

- [x] Compute output silence, verified pane id/liveness, and non-bookkeeping dirty-tree state (`agy_stall_state`) for an `agy` session in `kits/unattended/templates/scripts/unattended-run.py` `heartbeat`, and accept optional positive integer `stall_minutes` (default 8) in `kits/unattended/templates/scripts/lib/unattended.py`. Done when: `kits/unattended/templates/scripts/tests/test_agy_stall.py` proves silence minutes, dirty files (ignoring bookkeeping-only run-file diffs), and `load_profile` `stall_minutes` validation (absent, valid override, and rejected types).
- [x] Route `tick` through one per-tick send decision (`STALL_PROMPT` precedence, zero sends on failed probe, non-`agy` unchanged) that sends a resume prompt to the verified live `agy` pane (`_agy_stall_nudge`) when silence passes `stall_minutes` with uncommitted work, respecting `attended` writable clients (while ignoring read-only watchers), persisting the episode claim before send, and rearming only after real post-echo output or tree change. Done when: `kits/unattended/templates/scripts/tests/test_agy_stall.py` proves one nudge per stall across persisted state reloads, echoed prompts, failed persistence writes, attended/read-only clients, clean trees, probe errors, and non-`agy` controls.
- [x] Never start, resume or reopen a session whose window is gone or whose process/pane ended, rechecking `marker == observed` and confirmed pane death under `launch_lock` in `end_run`. Done when: `kits/unattended/templates/scripts/tests/test_agy_stall.py` proves a dead session or dead pane in a live session starts zero agent launches, sends zero nudges, and records the run as ended, while operator replacement or an indeterminate probe never tears down a live run. Cheaper substitute: relaunching `agy` on a stall.
- [x] Record each stall and nudge in the owned guard's run file (`- bookkeeping: agy stall nudge ...`, with ownership, containment, non-symlink checks, and retry-without-resend on write failure) and in `state["stall_nudges"]` / `status` report, document `stall_minutes` in `kits/unattended/templates/docs/unattended-run.md`, and register `tests/test_agy_stall.py` in `WindowlessTest.KIT_FILES`. Done when: `kits/unattended/templates/scripts/tests/test_agy_stall.py`, `test_run.py`, and `test_unattended.py` verify run-file logging (including stale guard and symlinked parent refusal), `status` output, and windowless checks.
- [x] Commit: `unattended: the heartbeat nudges a stalled Gemini session`

**Test checkpoint:** `python -m unittest discover -s kits/unattended/templates/scripts/tests -p "test_*stall*.py"`, `python -m unittest kits.unattended.templates.scripts.tests.test_run -k nudge -k stall -k health`, and `python -m unittest kits.unattended.templates.scripts.tests.test_unattended -k WindowlessTest` pass.

**Corrected 2026-12-03:** refined before returned plan review to incorporate dead-pane lock recheck in `end_run`, single per-tick nudge decision with `STALL_PROMPT` precedence and verified pane-id send, pre-send persisted episode claim immune to prompt echo, owned-guard containment-checked run-file logging with bookkeeping-only dirty filtering and retry-without-resend, `docs/unattended-run.md` documentation, and end-to-end persisted-state + `status` test coverage.

> **Verified:** 2026-12-03 | §10 | f3a0a4ba0ebefb95d6971d4d11b54c271bf5aebe
> **Review:** `docs/reviews/d00-t06-s10.json`

## 11. Writer standard in the SDK's entrypoints and pin

> **Started:** 2026-12-03T12:21Z

The SDK turns the standard on for itself first: its own `AGENTS.md` states it for both writers, and its pin sets `audit_rate`. The kit templates stay unchanged until §13.

**Phase:** 0
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux/WSL hosts running Python 3.11+ stdlib only against `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.conclave/reviewers.toml`, and `kits/reviewer/templates/.conclave/reviewers.toml`; risks are an incomplete or mismatched rule list in `AGENTS.md` that omits an enforcing path (such as stamp-time enforcement alongside dispatch, or Linux/WSL tmux applicability for the unattended stall nudge) or names a wrong path, valid-but-disabled settings in `.conclave/reviewers.toml` (omitted keys, `false` booleans, or `audit_rate = 0`) that pass `review_pin.py --check --all` without activating the standard, the frozen-pin boundary (each section keeps the pin committed at its plan review's candidate, so §11's own completion cannot prove activation and the first subsequent section planned on the §11 commit gets the new gates), invalid TOML or out-of-range/wrong-type values breaking `review_pin.py --check --all`, accidental staged or committed edits under `kits/` before §13, or Markdown formatting violations (em/en dashes, wrapped paragraphs, table rows over 120 chars) failing `tests.test_forge`.

**Build order:**

1. Add a `## Writer standard` section to the SDK's `AGENTS.md` listing every rule of the standard (§2 through §10) with every enforcing script/workflow and platform applicability, and correct `AGENTS.md` line 58 so it notes `.conclave/reviewers.toml` is the SDK's own pin excluded from `self-sync`. Done when: each of the nine bullets matches its shipped section (§2..§10) across all enforcing paths, `CLAUDE.md` and `GEMINI.md` both reference `AGENTS.md`, changed paragraphs are one-line unwrapped, and `tests.test_forge -k markdown_table -k no_em_or_en_dashes` passes.
2. Set `audit_rate = 0.1`, `plan_self_check = true`, and `done_when_check = true` under `[schedule]` in `.conclave/reviewers.toml` (leaving `kits/` unchanged until §13). Done when: `python scripts/review_pin.py --check --all` prints `ok`, reading the SDK pin via `review_pin.plan_self_check`, `review_pin.done_when_check`, and `review_pin.audit_rate` returns `(True, True, 0.1)`, `git diff --exit-code <plan-sha> <impl-sha> -- kits/` exits 0, and `tests.test_forge -k self_sync` passes.

- [x] Write the `## Writer standard` section into `AGENTS.md` (read by Claude through `CLAUDE.md` and by Gemini through `GEMINI.md`), naming every rule (§2 writer model via `review-dispatch.py` and `writer-scorecard.py`, §3 plan self-check via `review-dispatch.py`, §4 Done-when check via `review-dispatch.py`, §5 in-scope fixing and plain-text `because` on filings via both `review-dispatch.py` and `todo-graph.py stamp`, §6 evidence on `- Implemented:` fix notes via both `review-dispatch.py` and `todo-graph.py stamp`, §7 commit hygiene via `scripts/hooks/pre-commit` locally and `.github/workflows/pre-commit-commits.yml` in CI, §8 one writer model per campaign via `kits/unattended/templates/scripts/unattended-run.py`, §9 equal audit sampling via `review_pin.py`, `todo-graph.py audit-sample`, and `writer-scorecard.py`, §10 live Gemini stall nudge on Linux/WSL tmux without dead-pane relaunch via `kits/unattended/templates/scripts/unattended-run.py`), and correct `AGENTS.md` line 58 so `.conclave/reviewers.toml` is noted as the SDK's own pin skipped by `self-sync`. Done when: each bullet is verified against its shipped section (§2..§10), changed paragraphs are single-line unwrapped, and `python -m unittest tests.test_forge -k markdown_table -k no_em_or_en_dashes` passes. Cheaper substitute: a line in `CLAUDE.md` only.
- [x] Set `audit_rate = 0.1`, `plan_self_check = true`, and `done_when_check = true` under `[schedule]` in `.conclave/reviewers.toml` with concise comments explaining how to switch each off, leaving `kits/` untouched until §13. Done when: `python scripts/review_pin.py --check --all` prints `ok`, a Python read-back via `review_pin.plan_self_check`, `review_pin.done_when_check`, and `review_pin.audit_rate` asserts `(True, True, 0.1)`, `git diff --exit-code <plan-sha> <impl-sha> -- kits/` exits 0, and `tests.test_forge -k self_sync` passes.
- [x] Commit: `sdk: the writer standard is on for the SDK's own work`

**Test checkpoint:** `python scripts/review_pin.py --check --all` prints `ok`, Python read-back via `review_pin` helpers asserts `(True, True, 0.1)`, `git diff --exit-code <plan-sha> <impl-sha> -- kits/` exits 0, and `python -m unittest tests.test_forge -k markdown_table -k no_em_or_en_dashes -k self_sync` passes.

**Corrected 2026-12-03:** refined plan before returned plan review to add `> **Started:**`, expand `**Threat model:**` with valid-but-disabled settings and the frozen-pin boundary, verify effective pin activation via `review_pin` helpers `(True, True, 0.1)`, verify zero `kits/` drift via `git diff --exit-code <plan-sha> <impl-sha> -- kits/`, correct `AGENTS.md` line 58 for the SDK pin's `self-sync` exclusion, and require direct verification of all nine §2..§10 rule-to-check mappings plus `no_em_or_en_dashes` and single-line paragraph wrapping.

> **Verified:** 2026-12-03 | §11 | 8ca91500f41115c8b4769f6c2f63186f1f4b990a
> **Review:** `docs/reviews/d00-t06-s11.json`

## 12. Proof on the SDK: both writers against the standard

The standard leaves the SDK only once both writers meet it here. Run sections with each writer under the new rules and compare with the baseline of §1.

**Phase:** 0
**Needs:** none
**Surface:** no

**Build order:**

1. Run at least five SDK sections with Claude and five with Gemini under the standard. Done when: each has a receipt naming its writer model.
2. Score them. Done when: the table here meets the targets or names the rule to fix.

- [ ] Run five sections with each writer, assigning by the next ready rows, not by difficulty. Done when: ten receipts exist with `writer_model`.
- [ ] Run one audit per writer through `audit-sample`. Done when: two audit files exist.
- [ ] Record the scorecard against the targets: plan review 6 findings or fewer and no `P1` first time; completion `P1` gap at or under 25% for both; cycles at or under 2.2; repeat at or under 28%; filed-later at or under 4%; evidence on 100% of fix notes. Done when: each target is marked met or missed with the rule that owns it.
- [ ] Fix a missed target at the rule that owns it before §13 starts. Done when: a re-run of the missed measure meets it, or the owner's decision to proceed is recorded.
- [ ] Commit: `todo: the writer standard proven on the SDK`

**Test checkpoint:** `python scripts/writer-scorecard.py --since <§11 commit date>` prints both writers with every target marked met.

## 13. Kit defaults: entrypoints, template pin and README

With the SDK's proof in hand, the kits ship the standard: the base kit's entrypoints carry it, the template pin sets `audit_rate`, and the READMEs document every rule and its reverse. No new kit is needed: every rule lives in base, todo, reviewer or unattended.

**Phase:** 0
**Needs:** none
**Surface:** no

**Build order:**

1. Add the standard to `kits/base/templates/AGENTS.md`. Done when: a new install's `AGENTS.md` holds it.
2. Set `audit_rate` in `kits/reviewer/templates/.conclave/reviewers.toml` and document it. Done when: `review_pin.py --check` on the template prints `ok`.

- [ ] Copy the SDK's proven "Writer standard" section into `kits/base/templates/AGENTS.md`, with no SDK path in it. Done when: a forge test installs base into an empty project and finds the section.
- [ ] Set `audit_rate = 0.1`, `plan_self_check = true` and `done_when_check = true` in the template pin with comments. Done when: the template check prints `ok` and a fresh-install test refuses a missing `## Plan self-check:` or `## Done-when check:` block.
- [ ] Document `--writer-model`, the plan self-check, the Done-when check, the `because` rule, the fix-note format, `audit_rate`, the stall nudge and how to reverse each in `kits/reviewer/README.md` and `kits/unattended/README.md`. Done when: `markdown_table` passes.
- [ ] Run `python forge.py self-sync` and `python forge.py check-all --only kit-reviewer`. Done when: both pass.
- [ ] Commit: `kits: ship the writer standard by default`

**Test checkpoint:** `python -m unittest tests.test_forge -k writer_standard` and `python forge.py check-all --only kit-reviewer` pass.

## 14. Writer standard hand merges in every repository

**Corrected 2026-12-01 (owner):** the unattended kit's run start now brings a project's kits up to date through `forge.py fleet-update` on whichever side the run starts, so the Windows and WSL rollouts (§14 and §15) are one section and no longer update each repository by hand. It keeps what that update cannot do: a kit with a file holding the project's own edits (its `AGENTS.md`, a fine-tuned `.conclave/reviewers.toml`) is skipped whole and named for a hand merge, a repository that never starts a fresh run is never updated, and the before scorecard must still be taken. The sections were unbuilt, so their items are merged and rewritten, and the fleet scorecard moves from §16 to §15.

Every repository with the kits, on Windows and in WSL (including Cadence and the Impossible OS family), runs the standard under its own `AGENTS.md`.

**Phase:** 0
**Needs:** windows-host
**Surface:** no

**Build order:**

1. List the repositories with `.conclave/kits.json` on both sides and record each one's scorecard before its update. Done when: each has a row here, by name, with no machine path.
2. Close the gaps the run-start update leaves. Done when: each repository's pin, skills and scripts match the kits.

- [ ] List the Windows repositories from `.conclave/local.toml` `[[projects]]` and the WSL repositories from their own side, each with `.conclave/kits.json`. Done when: both lists are recorded here by name.
- [ ] Record each listed repository's scorecard with `writer-scorecard.py --repo`, counting only passes before its kit update commit. Done when: each has a row here.
- [ ] Update the listed repositories the run-start update has not reached (no unattended kit, or no fresh run since §13) with one `python forge.py fleet-update <repo>...` (`python3` from WSL for the WSL ones). Done when: each repository reports `committed` or `current`, or `skipped` naming a file to merge by hand.
- [ ] Hand-merge each file `fleet-update` names with `python forge.py update --kit-new` and `record --merged` in that repository, adding the "Writer standard" section to an `AGENTS.md` of its own and `audit_rate` to its pin, skipping a tree another session holds (an Impossible OS worktree in use by a run) and reporting it. Done when: each `AGENTS.md` holds the section once and each repository's `review-dispatch.py` refuses a dispatch without a writer model.
- [ ] Commit each repository's merge in that repository, pushing only where its own rules say to. Done when: `git log --oneline -1` in each names the merge.
- [ ] Commit: `todo: the writer standard runs in every repository`

**Test checkpoint:** `python scripts/writer-scorecard.py --repo <each>` (`python3` in WSL) runs in every listed repository and every new pass names its writer model.

## 15. Fleet scorecard two weeks after rollout

The fleet is measured the way the owner's comparison was, so the effect of the standard is a number, not a claim.

**Phase:** 0
**Needs:** none
**Surface:** no

**Build order:**

1. Run the scorecard over every Windows and WSL repository for passes since rollout, under one reviewer model. Done when: the table is recorded here beside the 2026-11-30 numbers.
2. File each missed target as a section owned by the rule that missed. Done when: each miss names its new section.

- [ ] Run `writer-scorecard.py --matched --reviewer-model gpt-6.2-astra --since <rollout date>` over both lists. Done when: this section holds the table.
- [ ] Compare each measure with the 2026-11-30 numbers and the targets of §12. Done when: each row is marked met, improved or missed.
- [ ] File each miss through `add-todo`. Done when: each has a `DNN TNN §N`.
- [ ] Commit: `todo: fleet writer scorecard after the standard`

**Test checkpoint:** `python scripts/writer-scorecard.py --matched --reviewer-model gpt-6.2-astra --json` over both lists exits 0 with a row for every listed repository, and the table here marks every target of §12.

## Verification

- `python forge.py check-all --only kit-reviewer`, `--only kit-unattended` and `--only tests` pass, and `python forge.py self-sync` leaves the SDK's installed copies equal to the kits.
- A dispatch without a writer model, a plan review without its self-check, a completion without its Done-when check, a fix note without evidence and an in-scope filed blocking finding are each refused by a test.
- `python scripts/todo-graph.py validate` and `python scripts/todo-graph.py plan --check` pass.
