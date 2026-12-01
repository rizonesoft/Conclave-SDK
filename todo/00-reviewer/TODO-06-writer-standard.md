---
schema_version: 1
id: writer-standard
domain: 00-reviewer
status: active
title: "TODO-06 -- One standard for both writers"
---

# TODO-06 -- One standard for both writers

> **Goal:** Claude and Gemini, the two writers that implement TODO sections, are held to one standard that takes each one's strength as the bar for both: Gemini's plan depth, in-place fixing and evidenced fix notes, and Claude's completion reliability, fewer repeat cycles and stable tooling. Every rule that can be checked is checked by a script (the dispatcher, `stamp`, the heartbeat or CI), not left to the writer's memory. The order is fixed (owner, 2026-11-30): build and prove it in Conclave-SDK first (§1 to §12), then update the kits' shipped defaults (§13), then close what the run-start kit update leaves in every repository on Windows and in WSL (§14), and measure the fleet again (§15).

> **Current state:** Measured 2026-11-30 from the owner's writer comparison (about 9,700 review passes across 31 repositories, 14 on Windows and 17 in WSL; the fair table counts only `gpt-6.2-astra` reviews in the 10 repositories where both writers worked: Claude 188 sections and 1,186 passes, Gemini 310 and 1,908). Plan review: Claude 7.73 findings per pass with a `P1` in 93%, Gemini 5.95 and 75%. Round 1: a tie (6.30 and 6.23 findings), `P1` in 72% and 60%. Completion review: a `P1` gap in 25% (Claude) and 37% (Gemini); passed first time 5% and 10%. Fix-and-recheck cycles per section 2.16 and 3.22; a gap back twice in 28% and 40% of sections. Findings left for a later section 8% and 3% under the same reviewer (26% and 4% all-time). Median hours per section 1.07 and 0.62. Fix notes citing a commit, `file:line` or test result 30 to 38% and 68 to 69%. Tool incidents: none for Claude; Gemini went idle twice with work uncommitted, stalled 11 minutes once, failed to launch on 1.5.9 and refused shell commands in plan mode (2026-11-13 and 14). Gemini ran three models in 8 days (Carbon, Orchestrator, Neon). Commit slips for Claude: a refused commit swept a fix in under the wrong message, and one `--no-verify` commit. Post-approval audits: 273 for Claude (38% found a missed `P1`), 5 for Gemini (3 found one). Receipts naming the exact writer model: 30% and 2%. In the kits today: `review-dispatch.py` records `writer` (family) but no writer model, and `stamp` checks only that the reviewer's family differs (`todo_graph.py:713`); no script samples stamped sections for audit (audit stance in `review-todo-section/SKILL.md` runs only when asked); `D00 T01 §12` checks that resolution entries exist but not that they carry evidence; nothing checks the `Done when:` items before a completion review is dispatched; `unattended-run.py heartbeat` nudges an idle run but has no stall rule for an `agy` session with uncommitted work. Limits of the data: Gemini's numbers are mostly from November and Claude's from mid-October; Gemini worked mostly in Updates, rizonesoft-com and SDK; the Muse, Codex and Copilot writers are left out; jmr-online's 557 parsed receipts use another format; the Berth Gemini trial of 2026-11-19 has no recorded verdict.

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
| 1 | §1 | Writer scorecard over receipts and findings | D00 T05 §1 | [ ] |
| 2 | §2 | Exact writer model on every receipt | -- | [ ] |
| 3 | §3 | Plan self-check before the plan review | §1 | [ ] |
| 4 | §4 | Done-when check before the completion review | -- | [ ] |
| 5 | §5 | In-scope findings fixed, not filed | -- | [ ] |
| 6 | §6 | Evidence on every fix note | -- | [ ] |
| 7 | §7 | Hook checks rerun in CI on every pushed commit | -- | [ ] |
| 8 | §8 | One writer model per campaign | §2 | [ ] |
| 9 | §9 | Equal audit sampling for both writers | §2 | [ ] |
| 10 | §10 | Stall nudge for a live Gemini session | -- | [ ] |
| 11 | §11 | Writer standard in the SDK's entrypoints and pin | §3, §4, §5, §6, §7, §8, §9, §10 | [ ] |
| 12 | §12 | Proof on the SDK: both writers against the standard | §11 | [ ] |
| 13 | §13 | Kit defaults: entrypoints, template pin and README | §12 | [ ] |
| 14 | §14 | Writer standard hand merges in every repository | §13 | [ ] |
| 15 | §15 | Fleet scorecard two weeks after rollout | §14 | [ ] |

## 1. Writer scorecard over receipts and findings

> **Started:** 2026-12-01T21:25Z

The comparison that started this file was assembled by hand. A script makes it repeatable, so every later section is measured the same way and the rollout can show its effect. It must compare the writers under one reviewer model, because the stricter reviewer saw most of Gemini's work.

**Phase:** 0
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux hosts running Python 3.11+ stdlib only in git repositories; strictly read-only over scanned repositories (`sys.dont_write_bytecode = True`, read-only git env from `review-census.py`, never creating/modifying files inside any scanned repo); refuses symlinked/unreadable repositories or malformed JSON/findings cleanly with exit 2 and stderr diagnostics while still reporting readable rows; inputs are receipt JSON files (`docs/reviews/*.json`), findings files (`docs/reviews/**/D*-T*-s*.md`), TODO `> **Started:**` lines, and CLI flags (`--repo`, `--reviewer-model`, `--since`, `--matched`, `--json`); no hostile symlinks or junctions beyond `review_layout.is_link` refusal.

**Build order:**

1. Write `kits/reviewer/templates/scripts/writer-scorecard.py` reusing `review-census.py` and `review-dispatch.py` via `_load_beside` to scan receipts, findings files, and TODO `Started:` timestamps per repository without writing inside scanned trees. Done when: it computes and prints all comparison metrics per writer (and per writer model when present) as a table or `--json`.
2. Add `--repo` (repeatable), `--reviewer-model`, `--since` (`YYYY-MM-DD`), `--matched`, and `--json`, write unit/fixture tests in `kits/reviewer/templates/scripts/tests/test_writer_scorecard.py`, run `python forge.py self-sync`, and record the SDK's `gpt-6.2-astra` baseline table here. Done when: all fixture tests pass (including a mutation check where an off-by-one cycle count fails and a byte-identical scanned-tree check) and the SDK baseline table is recorded in this section.

- [ ] Read each receipt's `writer`, writer model (when §2 has recorded it) and the reviewer model of each pass in `kits/reviewer/templates/scripts/writer-scorecard.py` (falling back to the findings file's pass metadata when a receipt predates `writer`/`writer_model`). Done when: a fixture receipt set yields the writer, writer model, and reviewer model per pass.
- [ ] Compute plan-review findings per pass and `P1` share, round-1 findings per pass and `P1` share, completion `P1` gap share and first-time pass share (using `review-census.py`'s finding parser and severity counter). Done when: a fixture with known counts prints them exactly.
- [ ] Compute fix cycles per section (returned reconciliations), the share of sections with a gap back twice (class or recurring finding open across 3+ passes, or `>= 2` reconciliations with `RECURRING >= 1` / open blocking findings), and the share of findings filed for a later section (`- Filed:` lines and receipt `filed` lists). Done when: the fixture's numbers match.
- [ ] Compute the share of `- Implemented:` lines citing a commit SHA, a `file:line`, or a check command/result, and the median hours from `> **Started:**` in the section's TODO file to the last pass's `Run:` timestamp (or stamp date when no `Run:` timestamp exists). Done when: the fixture's numbers match.
- [ ] Support `--repo` (repeatable), `--reviewer-model`, `--since` (`YYYY-MM-DD`, inclusive on pass/receipt date), `--matched` (restricting to repositories where at least two writers have counted sections after filters), and `--json`. Done when: a fixture with two repositories (one single-writer, one two-writer) verifies filtering by `--reviewer-model`, `--since`, and `--matched`.
- [ ] Never write inside a scanned repository (`sys.dont_write_bytecode = True`, read-only git env, symlink refusal via `review_layout.is_link`). Done when: a test proves every scanned repository tree is byte-identical after a run and symlinked/unreadable repos exit 2 with refusal diagnostics.
- [ ] Test in `kits/reviewer/templates/scripts/tests/test_writer_scorecard.py`, then run `python forge.py self-sync`. Done when: the tests pass, an off-by-one cycle count fails the test, and installed `scripts/writer-scorecard.py` and `scripts/tests/test_writer_scorecard.py` match the kit sources byte-for-byte.
- [ ] Record the SDK's baseline here under `gpt-6.2-astra`. Done when: this section holds the SDK's baseline table from `python scripts/writer-scorecard.py --reviewer-model gpt-6.2-astra`.
- [ ] Commit: `reviewer: writer-scorecard.py compares writers under one reviewer`

**Test checkpoint:** `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_writer_scorecard.py"` passes, and `python scripts/writer-scorecard.py --reviewer-model gpt-6.2-astra` prints a row per writer.

**Corrected 2026-12-01:** before the plan review, added `> **Started:**` and `**Threat model:**`, specified fallback to findings pass metadata for receipts predating `writer`/`writer_model`, defined exact `--since`/`--matched` semantics and read-only refusal behavior, and added byte-equality verification after `self-sync`.

## 2. Exact writer model on every receipt

Only 30% of Claude's receipts and 2% of Gemini's name the writer model, so a writer's numbers blend models (Gemini ran three in 8 days). The dispatcher takes the writer model with the writer, and `stamp` refuses a receipt without it.

**Phase:** 0
**Needs:** none
**Surface:** no

**Build order:**

1. Add `--writer-model` to `review-dispatch.py`, defaulting from `CONCLAVE_WRITER_MODEL`. Done when: every recorded pass carries it.
2. Record it on the receipt and refuse a stamp without it. Done when: a stamp test refuses a findings file whose passes lack it.

- [ ] Add `--writer-model` to `kits/reviewer/templates/scripts/review-dispatch.py`, read `CONCLAVE_WRITER_MODEL` when absent, and refuse a dispatch with neither before any reviewer starts. Done when: the dispatcher test refuses it and the stub reviewer never starts. Cheaper substitute: guessing the model from the CLI name.
- [ ] Write the writer model into the pass heading the dispatcher records and read it back in `_read_findings`. Done when: a round trip test reads the model it wrote.
- [ ] Record `writer_model` per pass on the receipt in `stamp` (`kits/todo/templates/scripts/lib/todo_graph.py`) and refuse a stamp when a counted pass lacks it or two passes name different models. Done when: stamp tests refuse both and accept one model throughout.
- [ ] Export `CONCLAVE_WRITER_MODEL` from `unattended-run.py` for the agent and model it launches. Done when: a test of the launch argv finds the variable set to the model in the argv.
- [ ] Teach the skills to pass `--writer-model` in attended work in `review-todo-section/SKILL.md`. Done when: a `tests/test_forge.py` check finds it in all three agent copies.
- [ ] Run `python forge.py skill-copies` and `python forge.py self-sync`. Done when: `skill-copies --check` exits 0 and the self-sync test passes.
- [ ] Commit: `reviewer, todo: every receipt names the writer model`

**Test checkpoint:** `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_review_dispatch.py"` and `python -m unittest tests.test_todo_graph -k writer_model` pass.

## 3. Plan self-check before the plan review

Claude's plans draw 7.7 findings with a `P1` in 93% of plan reviews; Gemini's 6.0 and 75%. The standard is 6 or fewer and no `P1` on the first try. Before the plan review, the writer runs a written self-check that asks what the plan reviewer asks, and records it.

**Phase:** 0
**Needs:** none
**Surface:** no

**Build order:**

1. Write the self-check into `process-todo-section/SKILL.md` step 2 from the most common plan-review `P1` classes the scorecard finds. Done when: the checklist names each class with its source finding count.
2. Require the self-check block before `--kind plan`. Done when: the dispatcher refuses a plan review without it.

- [ ] List the ten most frequent plan-review `P1` classes across the SDK's findings files with `writer-scorecard.py --plan-classes`. Done when: the list with counts is recorded in this section.
- [ ] Write the plan self-check (each class as one question, plus the five-part item rule, refusal and recovery paths and the threat model of `D00 T05 §4`) into `kits/todo/templates/.claude/skills/process-todo-section/SKILL.md` step 2. Done when: a `tests/test_forge.py` check finds every question in all three agent copies.
- [ ] Refuse `--kind plan` in `review-dispatch.py` when the findings file has no `## Plan self-check:` writer block answering each question. Done when: the dispatcher test refuses it before any reviewer starts. Cheaper substitute: a reminder line in the prompt.
- [ ] Run `python forge.py skill-copies` and `python forge.py self-sync`. Done when: both checks pass.
- [ ] Commit: `todo: a plan self-check before every plan review`

**Test checkpoint:** `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_three_pass.py"` and `python -m unittest tests.test_forge -k plan_self_check` pass.

## 4. Done-when check before the completion review

Gemini asks for completion too early: a `P1` gap in 37% of completion reviews against Claude's 25%. Before a completion review is dispatched, the writer runs every `Done when:` of the section and records the result; the dispatcher refuses without it.

**Phase:** 0
**Needs:** none
**Surface:** no

**Build order:**

1. Define the `## Done-when check:` writer block: one line per checklist item with the command or observation and its result. Done when: the skill shows the format with an example.
2. Refuse `--kind completion` without a block covering every non-Commit item. Done when: the dispatcher test refuses a block missing one item.

- [ ] Add the block format and the rule "run it yourself, every item must pass" to `kits/todo/templates/.claude/skills/review-todo-section/SKILL.md` before the completion step. Done when: a `tests/test_forge.py` check finds it in all three agent copies.
- [ ] Parse the section's checklist and the block in `review-dispatch.py` and refuse a completion dispatch when an item has no line or a line records a failure. Done when: tests refuse a missing item and a `fail` line and accept a full passing block. Cheaper substitute: counting lines without matching items.
- [ ] Hand the block to the completion prompt so the reviewer can check the claims. Done when: a filled completion prompt holds the block verbatim.
- [ ] Run `python forge.py skill-copies` and `python forge.py self-sync`. Done when: both checks pass.
- [ ] Commit: `reviewer: a completion review waits for the writer's Done-when check`

**Test checkpoint:** `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_three_pass.py"` passes with the new refusals.

## 5. In-scope findings fixed, not filed

Claude filed 8% of findings for a later section under the same reviewer (26% all-time) against Gemini's 3%. Only out-of-scope work becomes a new section. A `- Filed:` line must say why the finding is out of scope, and `stamp` refuses a filed `P1` or `P2` whose cited lines are in the section's own change.

**Phase:** 0
**Needs:** none
**Surface:** no

**Build order:**

1. Require `- Filed: DNN TNN §N (gap N, <what>) because <out-of-scope reason>`. Done when: the dispatcher refuses a `- Filed:` line without `because`.
2. Refuse at `stamp` a filed blocking finding whose `file:line` falls in the section's candidate diff. Done when: a stamp test refuses it.

- [ ] Add the `because` clause and the in-scope rule to `review-todo-section/SKILL.md` (`capped` and `filed` routes). Done when: a `tests/test_forge.py` check finds both in all three agent copies.
- [ ] Refuse a `- Filed:` line without `because` in the resolution check of `review-dispatch.py` (`D00 T01 §12`). Done when: the dispatcher test refuses it.
- [ ] Refuse in `stamp` a `- Filed:` `P1` or `P2` whose cited lines were changed by the section's own commits, naming the finding. Done when: a stamp test with an in-diff filed `P2` refuses and an out-of-diff one stamps. Cheaper substitute: trusting the writer's `because`.
- [ ] Run `python forge.py skill-copies` and `python forge.py self-sync`. Done when: both checks pass.
- [ ] Commit: `todo: in-scope findings are fixed in the cycle, never filed`

**Test checkpoint:** `python -m unittest tests.test_todo_graph -k filed` passes.

## 6. Evidence on every fix note

Claude's fix notes cite evidence 30 to 38% of the time, median 130 characters; Gemini's 68%. Every `- Implemented:` line names the commit, the `file:line` and the check it passed, and the dispatcher refuses the next pass otherwise.

**Phase:** 0
**Needs:** none
**Surface:** no

**Build order:**

1. Define the line: `- Implemented: gap N, <what>, in <sha> at <file:line>; <check> -> <result>`. Done when: the skill shows it with an example.
2. Refuse a reconciliation dispatch while a line lacks a resolving SHA, a `file:line` or a check. Done when: the dispatcher test refuses each missing part.

- [ ] Add the line format to `review-todo-section/SKILL.md` and `kits/reviewer/templates/docs/reconciliation-review-prompt.md`. Done when: a `tests/test_forge.py` check finds it in all three agent copies and the prompt.
- [ ] Extend the resolution check of `review-dispatch.py` to parse the three parts and resolve the SHA with git. Done when: tests refuse a missing part and an unknown SHA, and accept a full line. Cheaper substitute: a regex for any 7 hex characters.
- [ ] Check the `file:line` exists at that commit. Done when: a test refuses a line past the end of the file.
- [ ] Run `python forge.py skill-copies` and `python forge.py self-sync`. Done when: both checks pass.
- [ ] Commit: `reviewer: every fix note carries its commit, line and check`

**Test checkpoint:** `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_three_pass.py"` passes with the evidence refusals.

## 7. Hook checks rerun in CI on every pushed commit

Claude's logged slips: a refused commit swept a fix in under the wrong message, and one `--no-verify` commit. A local hook cannot see a commit made around it, so CI reruns the pre-commit checks on each pushed commit, and the skills say to check `git log -1` after every commit.

**Phase:** 0
**Needs:** none
**Surface:** no

**Build order:**

1. Add a CI job that runs `scripts/hooks/pre-commit`'s checks against each commit of a push. Done when: a pushed commit that skipped the hook turns the job red, naming the commit.
2. Add the commit rule to the skills. Done when: the rule is in all three agent copies.

- [ ] Give `scripts/hooks/pre-commit` (todo kit) a `--commit <sha>` mode that checks that commit's tree instead of the index. Done when: a test runs it on a fixture commit that broke a rule and gets exit 1.
- [ ] Add a job to `.github/workflows/tests.yml` that runs that mode over `github.event.before..github.sha`. Done when: the SDK's CI runs it on the next push and a deliberately broken fixture branch fails it.
- [ ] Add "never `--no-verify`; after a refused commit re-stage only the intended files and commit again; check `git log --oneline -1` and `git status --short` after every commit" to `process-todo-section/SKILL.md`. Done when: a `tests/test_forge.py` check finds it in all three agent copies.
- [ ] Run `python forge.py skill-copies` and `python forge.py self-sync`. Done when: both checks pass.
- [ ] Commit: `todo: CI reruns the hook checks on every pushed commit`

**Test checkpoint:** `python -m unittest tests.test_forge -k pre_commit_commit_mode` passes, and the push's CI run shows the new job green.

## 8. One writer model per campaign

Gemini's numbers blend three models in 8 days. An unattended campaign records its writer model in the run file at start, and refuses a resume on another model; a model change starts a new campaign.

**Phase:** 0
**Needs:** none
**Surface:** no

**Build order:**

1. Record the writer agent and model in the run file at `start`. Done when: the run file holds both.
2. Refuse a resume with a different model. Done when: a test refuses it and names the new-campaign route.

- [ ] Write `writer` and `writer_model` into the run file in `kits/unattended/templates/scripts/unattended-run.py` `start`. Done when: a test reads both back.
- [ ] Refuse `start` that resumes a run whose recorded model differs from the launch model. Done when: the test refuses it and the run file is unchanged. Cheaper substitute: a warning line.
- [ ] Note the campaign's model in the run's final report. Done when: a fixture run's report names it.
- [ ] Commit: `unattended: one writer model per campaign`

**Test checkpoint:** `python -m unittest discover -s kits/unattended/templates/scripts/tests -p "test_*model*.py"` passes.

## 9. Equal audit sampling for both writers

273 audits of Claude's approved work found a missed `P1` 38% of the time; Gemini's work had 5. Stamped sections of each writer are drawn for an independent audit at one rate, set in the pin.

**Phase:** 0
**Needs:** none
**Surface:** no

**Build order:**

1. Add `audit_rate` to the pin. Done when: `review_pin.py --check` accepts a fraction from 0 to 1 and refuses anything else.
2. Add `todo-graph.py audit-sample`. Done when: it draws stamped sections per writer at the rate, deterministically from a seed, and lists those not yet audited.

- [ ] Add `audit_rate` (absent reads as 0) to `THREE_PASS_OPTIONAL` and a check in `kits/reviewer/templates/scripts/review_pin.py`. Done when: pin tests refuse 1.5 and a string.
- [ ] Add `audit-sample [--seed N]` to `kits/todo/templates/scripts/lib/todo_graph.py`, drawing per writer from receipts stamped since the last sample. Done when: a fixture with 20 Claude and 20 Gemini receipts at 0.1 draws 2 of each.
- [ ] Record each audit's result beside the receipt as `audit-<ref>.md` and count it in `writer-scorecard.py`. Done when: the scorecard prints audits and missed `P1` per writer.
- [ ] Add the sampling step to `process-phase/SKILL.md` at each phase boundary. Done when: a `tests/test_forge.py` check finds it in all three agent copies.
- [ ] Run `python forge.py skill-copies` and `python forge.py self-sync`. Done when: both checks pass.
- [ ] Commit: `todo: stamped sections of both writers are audited at one rate`

**Test checkpoint:** `python -m unittest tests.test_todo_graph -k audit_sample` passes.

## 10. Stall nudge for a live Gemini session

Gemini went idle twice with work uncommitted and stalled 11 minutes once, with no heartbeat of its own. The unattended heartbeat watches an `agy` session for a stall and nudges it in its own window. It never resumes a session that ended or whose window closed (global rule 11).

**Phase:** 0
**Needs:** none
**Surface:** no

**Build order:**

1. Detect a stall in `heartbeat`: a live `agy` session with no output for `stall_minutes` and uncommitted changes. Done when: a fixture with fixed times reports the stall.
2. Nudge the live session with a resume prompt. Done when: a test proves a nudge goes only to a live session and a closed one is recorded as ended.

- [ ] Compute output silence and dirty-tree state for an `agy` session in `kits/unattended/templates/scripts/unattended-run.py` `heartbeat`. Done when: a test with a fake session reports silence minutes and dirty files.
- [ ] Send a resume prompt to the live session when silence passes `stall_minutes` (default 8) with uncommitted work. Done when: the fake session receives one nudge per stall, not one per tick.
- [ ] Never start, resume or reopen a session whose window is gone or whose process ended. Done when: a test with a dead session finds no process started and the run recorded as ended. Cheaper substitute: relaunching `agy` on a stall.
- [ ] Record each nudge in the run file. Done when: the run's report lists the stalls and nudges.
- [ ] Commit: `unattended: the heartbeat nudges a stalled Gemini session`

**Test checkpoint:** `python -m unittest discover -s kits/unattended/templates/scripts/tests -p "test_*stall*.py"` passes.

## 11. Writer standard in the SDK's entrypoints and pin

The SDK turns the standard on for itself first: its own `AGENTS.md` states it for both writers, and its pin sets `audit_rate`. The kit templates stay unchanged until §13.

**Phase:** 0
**Needs:** none
**Surface:** no

**Build order:**

1. Add a "Writer standard" section to the SDK's `AGENTS.md`. Done when: it names each rule of the standard and the script that checks it.
2. Set `audit_rate = 0.1` in the SDK's `.conclave/reviewers.toml` in a commit between sections. Done when: `review_pin.py --check --all` prints `ok`.

- [ ] Write the standard into `AGENTS.md` (read by Claude through `CLAUDE.md` and by Gemini through `GEMINI.md`). Done when: `markdown_table` passes and each rule names its check. Cheaper substitute: a line in `CLAUDE.md` only.
- [ ] Set `audit_rate = 0.1` in the SDK's pin. Done when: the check prints `ok` and the template pin is byte-identical.
- [ ] Commit: `sdk: the writer standard is on for the SDK's own work`

**Test checkpoint:** `python scripts/review_pin.py --check --all` prints `ok` and `python -m unittest tests.test_forge -k markdown_table` passes.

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
- [ ] Set `audit_rate = 0.1` in the template pin with a comment. Done when: the template check prints `ok`.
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
