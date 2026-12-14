---
schema_version: 1
id: review-convergence
domain: 00-reviewer
status: active
title: "TODO-05 -- Review chains that converge"
---

# TODO-05 -- Review chains that converge

> **Goal:** A section's review chain converges by construction: every blocking finding carries an identity the dispatcher tracks across passes, a class that comes back forces a redesign of the mechanism instead of another patch, a finding outside the threat model the plan review fixed is filed and never holds the stamp, the convergence caps are on by default, and every repository with the reviewer kit runs the same rules. The order is fixed (owner, 2026-11-30): correct the SDK first (§1 to §5: the code is written in the kit sources and reaches the SDK's installed copy through `self-sync`, but only the SDK's own pin turns it on), test it on the SDK (§6), then correct the kits' shipped defaults (§7), then roll out (§8). No other repository receives any of it before §6 passes. The smart mechanics (`D06 T05 §2`, `§3`) then watch a system that converges rather than catch one that does not.

> **Corrected 2026-11-30:** the counts below were read from heading text; the dispatcher's own reader (`read_findings`, as `D00 T05 §1` measures them) finds 159 chain files (141 live, 14 kept, 3 revoked, 1 superseded), 417 returned reconciliations and 21 chains of 5 or more: `D00 T01 §12` chain 1 and `D06 T03 §1` 30 each, `D00 T04 §1` 22, `D04 T04 §1` and `D02 T02 §12` 20, `D00 T03 §4` 19, `D07 T01 §7` chain 1 16. The shapes and the order of the worst chains stand.

> **Current state:** Measured 2026-11-30. The SDK's own record (`docs/reviews/**/D*-T*-s*.md`) holds 161 chains with 480 reconciliations; 23 chains ran 5 or more. The worst: `D00 T01 §12` chain 1 (59 reconciliations, 32 passes with `HIGHEST: P1`), `D06 T03 §1` (31), `D00 T04 §1` (22), `D04 T04 §1` and `D02 T02 §12` (20 each), `D00 T03 §4` (19), `D07 T01 §7` chain 1 (18). Two failure shapes repeat. (a) The same class returns reworded: `D06 T03 §1` reported an ineffective or blocking ignore rule open in about 12 reconciliations ("Forge accepts an indented ignore rule", "a CR-only ignore file", "a root-anchored rule", "an unrelated recursive exception", "an ineffective `local.toml` rule"), because each repair patched the named case of a hand-written ignore matcher. (b) Each repair widens the attack surface and the adversarial pass grades the new edge `P2`: the same chain moved on to concurrent editor saves, FIFOs, dangling junctions, hard links and Python 3.11, none of which the section planned for. The brakes exist but are off: `kits/reviewer/templates/scripts/review_pin.py` has `recurrence_cap` (`recurrence_stalled`, `declared_recurring`) and `no_progress_cap`, and `kits/reviewer/templates/.conclave/reviewers.toml` shows both only as commented examples; the SDK's `.conclave/reviewers.toml` sets neither (only `pass_cap = 33`), and 3 of 21 repositories sampled under the owner's checkout root set `recurrence_cap`. Recurrence rests on the reviewer's own `RECURRING:` marks, so a reworded class counts as new; zero `RECURRING:` lines appear in either of the two worst chains. The "gap reopened twice" rule (`kits/todo/templates/.claude/skills/review-todo-section/SKILL.md` step 3) is prose that nothing enforces. `D00 T01 §11` fixed the grade by likelihood but has no notion of a section's declared scope, and `D00 T01 §9`'s `replan` resets the chain, so `pass_cap` never stops a section that re-plans.

## Inputs

- `kits/reviewer/templates/scripts/review-dispatch.py`, `review_pin.py`, `review-prompt.py` and their tests in `kits/reviewer/templates/scripts/tests/`.
- `kits/reviewer/templates/docs/plan-review-prompt.md`, `completion-review-prompt.md`, `reconciliation-review-prompt.md` and `kits/reviewer/templates/.conclave/reviewers.toml`.
- `kits/todo/templates/.claude/skills/review-todo-section/SKILL.md`, `process-todo-section/SKILL.md` and `kits/todo/templates/scripts/lib/todo_graph.py` (`stamp`, `query rounds`).
- The chains named in Current state are the replay set; `D00 T01 §11`'s 12-finding recall table is the set that must stay blocking.
- The owner's rules this file holds to: the reviewer still hunts every lens and reports every finding (`D00 T01 §11` Aim); the repair-diff trial stays retired (`D00 T01 §10`), so no pass narrows the files it reads; a cap ships `capped` unless `at_cap = "hold"`.
- -> XREF: D00 T01 §11 -- the likelihood rubric this file's threat-model rule extends without replacing
- -> XREF: D06 T05 §2 -- the judge-based spiral detector, which reads this file's finding ledger instead of re-deriving classes
- -> XREF: D06 T05 §3 -- prompt scoping, whose rejected-class list is read from this file's ledger
- -> XREF: D00 T06 §1 -- the writer scorecard built on §1's census parser

## Outcome

- `python scripts/review-census.py` prints, per chain, passes, blocking findings per pass, classes opened, reopened and closed, and the pass a cap would have stopped it at, for this repository or every repository it is given.
- A reconciliation that reopens a class a second time is refused until a `## Redesign:` writer note names the replaced mechanism and a class regression test; a third reopen stops the chain under `recurrence_cap`.
- A finding whose `Path:` lies outside the section's `**Threat model:**` grades `P3` and is filed, and the replays show the SDK's long chains stopping early while all 12 recall findings stay blocking.
- Every repository with the reviewer kit runs these rules with the caps on, and its census before and after is recorded.

**Adjacency:** list=not-applicable (developer tooling with no records a user finds); document=not-applicable (no user-carried output); settings=applicable @ D00 T05 §7; reporting=applicable @ D00 T05 §1; notifications=not-applicable (refusals print through the dispatcher's existing output); permissions=not-applicable (no access control); audit=applicable @ D00 T05 §2; exchange=not-applicable (no import or export); reverse=applicable @ D00 T05 §7

**Adjacency rationale:** The settings are the pin's caps, consumed by the dispatcher and `stamp`, turned on in the SDK's pin in §5 and in the template pin in §7. The census in §1 is the report. The ledger in §2 is the audit trail of every finding's identity and fate. The reverse is a pin edit that comments a cap out, which §7 documents.

## Implementation Order

| Order | Section | Deliverable | Depends On | Status |
| ----- | ------- | ----------- | ---------- | ------ |
| 1 | §1 | Review chain census across repositories | -- | [x] |
| 2 | §2 | Finding ledger with a class per blocking finding | §1 | [x] |
| 3 | §3 | Recurrence counted from the ledger and forced redesign | §2 | [x] |
| 4 | §4 | Threat model fixed at plan review | §2 | [x] |
| 5 | §5 | Convergence caps on in the SDK's own pin | §3, §4 | [x] |
| 6 | §6 | Proof on the SDK: replays, recall set and live sections | §5 | [x] |
| 7 | §7 | Kit defaults: template pin, README and section template | §6 | [x] |
| 8 | §8 | Hand merges and census after the reviewer kit update | §7 | [ ] |
| 9 | §9 | Blame citation and redesign-note edge-case follow-up | §5 | [x] |
| 10 | §10 | Seven-day post-rollout census across repositories | §8 | [ ] |

## 1. Review chain census across repositories

> **Started:** 2026-11-30T17:47Z

**Corrected 2026-11-30:** re-planned with `todo-graph.py replan`; the build first began at 2026-11-30T16:42Z; its review chain is kept as `docs/reviews/00-reviewer/D00-T05-s1-chain2.md`.

**Corrected 2026-11-30:** re-planned with `todo-graph.py replan`; the build first began at 2026-11-30T15:06:13Z; its review chain is kept as `docs/reviews/00-reviewer/D00-T05-s1-chain1.md`.

Nobody can see the spiral until it has cost a day. A read-only census turns the findings files every repository already keeps into numbers, so each later section is measured against a baseline and the rollout can prove it worked.

**Phase:** 0
**Needs:** none
**Surface:** no
**Threat model:** the input is the findings files `review-dispatch.py` records, written by the pinned reviewer; Windows and Linux, Python 3.11 and later; the census only reads, so no concurrent writer is guarded; a findings file or folder reached through a link is refused. Counts are promised exact for the canonical label every pass now asks for (`FINDING_LABEL`) and the completion's `## Gap list` heading, and for the label shapes the SDK's record holds. A reply in any other shape is read best effort, and every reading the census cannot be sure of is reported by one of four self-checks: a disagreement with its own `HIGHEST:` line, an ambiguous state word, a pass that labels no finding, a completion with no gap list. A reply composed to defeat the reader (a lead-in sentence that labels a list below it, a finding quoted inside another, a title worded as a label) is outside this model.

**Build order:**

1. Write `kits/reviewer/templates/scripts/review-census.py` reading every findings file under the receipts folder. Done when: it prints one row per chain with passes, blocking findings per pass and kept chains.
2. Accept `--repo <path>` repeated and `--json`. Done when: a run over two fixture repositories prints both and exits 0.

- [x] Parse each `## Plan review`, `## Round`, `## Completion review` and `## Reconciliation` block and its `HIGHEST:` line in `review-census.py`, reusing `read_findings` from `review-dispatch.py` rather than a second parser, and counting a pass only when `returned_review` (rounds) or `returned_one_pass` (the other kinds) says the reviewer returned it. Done when: a fixture findings file yields the pass list the dispatcher itself reads, and a fixture with an outage attempt before a returned reconciliation counts one reconciliation and two attempts.
- [x] Count blocking findings per pass against the `blocking` levels of the pin committed at the chain's plan-review candidate (`git show <candidate>:.conclave/reviewers.toml` in the scanned repository), falling back to the working pin and naming the source as `current` when that pin cannot be read. Done when: a git fixture whose two chains were planned under `["P1"]` and `["P1", "P2"]` counts the same `P2` finding 0 and 1 times and names `plan-candidate` as the source.
- [x] Fold kept `-chain<k>.md` files into one section total beside the live chain. Done when: a section with one kept chain reports both chains and their sum.
- [x] Read the receipts folder from `todo/plan.json` `layout.receipts` with `docs/reviews` as the default, through `receipts_folder(root)` in `review_layout.py`. Done when: a fixture with a custom layout is read.
- [x] Add `--repo` (repeatable) and `--json`, never writing inside a scanned repository or the repository that holds the command (no bytecode cache). Done when: a test runs the command installed in a fresh repository, scanning itself and a second one, and both full file inventories and contents are byte-identical after the run.
- [x] Report an incomplete scan: a missing folder, an unreadable `layout` or pin, or an unreadable findings file is named on standard error and in the JSON `refused` list, the readable rows are kept, and the exit is 2; a valid repository with no findings files is a zero-chain result with exit 0. Done when: one mixed JSON run over an empty, a missing, a malformed-layout and a good repository shows all four outcomes.
- [x] Show each chain's pin source and each pass's warning in the text report: `pin plan-candidate` or `pin current` on the chain's row, and a mark on each pass that is unlabelled (`?`), disagrees (`!`), is ambiguous (`~`) or has no gap list (`g`), in `table` in `review-census.py`. Done when: a text-output test finds the source and the mark at the affected pass of the affected chain.
- [x] Refuse a repository given through a link (its folder itself a symlink or junction) and a `layout.receipts` that names a file, each named on standard error and in JSON with exit 2, keeping every other repository's rows, in `main` and `census` in `review-census.py`. Done when: one mixed scan over a linked repository, a repository whose receipts path is a file and an ordinary one shows both refusals and the ordinary rows; a valid repository with no findings folder still exits 0.
- [x] Key every row by its repository: two scanned repositories holding the same section and chain file name keep their own counts and section totals. Done when: a two-repository JSON run and its text output each show the different counts.
- [x] Test in `kits/reviewer/templates/scripts/tests/test_review_census.py`, with exact counts on the label forms the SDK's record and the reviewer prompts use (a pass with two `P1` findings in mixed shapes counts 2, a pass with none counts 0, closed rows, `HIGHEST:` lines and the writer's `- Implemented:` notes count nothing) and a summary fixture with chains of 4 and 5 reconciliations and a tie at the tenth place. Done when: the tests pass, and fail when the reconciliation count is off by one.
- [x] Report every reading a state word outside its label could flip (`P2: Closed, revoked and superseded chains disappear`, `P2 | Closed: false is treated as true`) as ambiguous, per pass and per run, and every pass whose worst labelled finding differs from its own `HIGHEST:` line as a disagreement (labels that are all closed under a severity included), and every pass that declares a severity but labels no finding as unlabelled, its count unknown (JSON `null`, text `?`), in `read_label`, `agrees` and `unlabelled` in `review-census.py`. Done when: a fixture of each is reported, an unlabelled pass prints `null` and `?` beside a clean pass that prints `0`, and `tests/test_review_census_record.py` holds the passes recorded up to the first re-plan (`Run:` on or before 2026-11-30T16:42:00Z) to zero disagreements and exactly one unlabelled pass (`01-forge/stamp-evidence-red-fix.md` pass 3, whose findings sit under a lead-in sentence), and `test_review_census.py` holds a fixed fixture of each label shape the record holds, under generated title edits (five state words, five Markdown forms, at both ends of each title and joined to its severity), to an unchanged reading or a flagged one. Cheaper substitute: guessing a reading silently.
- [x] Append one finding-label rule to every dispatched pass, beside `SEVERITY_RUBRIC`, as `FINDING_LABEL` in `kits/reviewer/templates/scripts/review_pin.py`: open each numbered finding with its label in bold, ending at its first full stop, before the title (`**P2.**` for a finding, `**open, P2.**` or `**closed.**` for a gap). Done when: a dispatcher test with a stub reviewer finds the rule once in the prompt of each pass kind, and the census reads each canonical label exactly with no ambiguity flag.
- [x] Ask the completion review in `kits/reviewer/templates/docs/completion-review-prompt.md` to open its closing list with the exact heading `## Gap list`, and report a completion pass whose list boundary the census cannot find (`gap_list_unknown`) instead of counting its parts silently. Done when: a full canonical completion reply with a gap repeated under `## Gap list` counts it once, and a historical reply with no recognised heading is flagged.
- [x] Count a chain under its plan-candidate pin even when the working pin cannot be read, refusing only the chains that need the working pin, in `census` in `review-census.py`. Done when: a fixture with a broken working pin, one chain with a readable committed pin and one without counts the first exactly, refuses the second and exits 2.
- [x] Refuse a `todo/plan.json` whose root is not an object in `receipts_folder` in `kits/reviewer/templates/scripts/review_layout.py`, as the todo graph's reader does. Done when: a census run over a repository whose `todo/plan.json` is `[]` names the refusal on standard error and in JSON and exits 2.
- [x] Count a finding from the lead of each list item, table row or bold-led paragraph in `finding_severity` in `review-census.py`, in the shapes the SDK's record holds (`P2 · lens`, `open, P1`, `Gap 3, open, P1`, `missing-in-scope, P2`, `| P2 |`), never a `closed` gap or a `HIGHEST:` line. Done when: every pass of the SDK's record whose `HIGHEST:` is `P1` or `P2` counts at least one blocking finding or is reported unlabelled, and a test covers each shape.
- [x] Read revoked (`.revoked-<date>.md`) and superseded (`.superseded-<date>.md`) findings files as kept chains in `FINDINGS_NAME`. Done when: a fixture with both lists them beside the live chain.
- [x] Run `python forge.py self-sync` and record the SDK's baseline (chains, reconciliations, chains of 5 or more, top 10) in this section at a named commit. Done when: a census of that commit's export reproduces the recorded numbers.
- [x] Commit: `reviewer: review-census.py reports every chain's passes and blocking findings`

**Corrected 2026-11-30 (second re-plan plan review):** the plan review of the second re-plan added an unknown count printed as `null` and `?`, the pin source and per-pass warning marks in the text report, refusals for a linked repository path and a receipts path that is a file, and moved the generated title edits onto a fixed fixture of the record's label shapes.

**Corrected 2026-11-30 (second re-plan):** the second chain (`docs/reviews/00-reviewer/D00-T05-s1-chain2.md`) built a lead-in rule for its completion's one gap, then five reconciliations demanded both that rule's every Markdown edge and its removal, opposite demands on one item. The rule is gone: a pass that labels no finding is reported as unlabelled, the agreement item says so, a `**Threat model:**` line now fixes what the counts promise (exact for the canonical label and the record's shapes, best effort and self-checked for any other, composed adversarial replies out of model), and the baseline is recorded again at the final build.

**Corrected 2026-11-30 (re-plan plan review):** the re-plan's plan review (`docs/reviews/00-reviewer/D00-T05-s1.md`) added the completion `## Gap list` heading and its unknown-boundary flag, the per-chain pin fallback, the layout root check, a dated cut for the zero-disagreement record test, a baseline at a named commit, the dispatcher-appended label rule in place of four prompt edits, and both new suites in the checkpoint.

**Corrected 2026-11-30 (re-plan):** the test item promised exact counts for any wording; nine reconciliations in `docs/reviews/00-reviewer/D00-T05-s1-chain1.md` each built a new title wording that reads like a label (`P2 | Closed: false is treated as true` is the same text as a recorded `P2, closed:` label), so no build could meet it. The item now promises exact counts on the label forms the record and the prompts use, a new item reports every other reading a title word could flip as ambiguous, and a new item has the prompts ask for the canonical label, the layer that produces the record.

**Corrected 2026-11-30:** after the plan review (`docs/reviews/00-reviewer/D00-T05-s1-chain1.md`) the first two items name the returned-pass predicates and the plan-candidate pin, three items (incomplete scan, rows keyed by repository, a fresh installed run) were added, and the test and baseline items now ask for exact counts instead of "at least one" or "the difference is explained".

**Corrected 2026-11-30:** the checkpoint said `D00 T01 §12` has 59 reconciliations in its first kept chain; the dispatcher's own reader finds 30 returned reconciliations there (see the Current state correction).

**Superseded baseline 2026-11-30 at `563e7958`** (kept for the record; the item is recorded again at the final build) (`python scripts/review-census.py --repo <export>` over `git archive 563e7958 docs/reviews .conclave/reviewers.toml todo/plan.json`, which reproduces the live run at that commit; every chain counted under the pin at its plan-review candidate where git can show it): 187 chains (142 live, 15 kept, 3 revoked, 1 superseded, 26 standalone review records; this section's own live file and kept chain among them), 992 returned passes, 429 returned reconciliations, 22 chains of 5 or more, none unreadable, 1 pass whose count disagrees with its `HIGHEST:` line (`01-forge/stamp-evidence-red-fix.md` pass 3, which names its findings only in prose), 27 findings read with a state word outside their label, 6 completions without a gap list. Top 10 by reconciliations: `D00 T01 §12` chain 1 (30), `D06 T03 §1` (30), `D00 T04 §1` (22), `D02 T02 §12` (20), `D04 T04 §1` (20), `D00 T03 §4` (19), `D07 T01 §7` chain 1 (16), `D00 T01 §13` (14), `D00 T03 §11` (12), `D02 T01 §8` (11). The corrected Current state's figures (417 reconciliations, 21 chains of 5 or more) were the section files before this section's own nine reconciliations and before standalone records were counted.

**Baseline 2026-11-30 at `2aa97090`** (that commit's own `scripts/review-census.py` over its own export, `git archive 2aa97090 docs/reviews .conclave/reviewers.toml todo/plan.json scripts/review-census.py scripts/review-dispatch.py scripts/review_pin.py scripts/review_layout.py`; the export has no git history, so every chain reads the working pin there, and the live run at that commit gives the same summary): 188 chains (142 live, 16 kept, 3 revoked, 1 superseded, 26 standalone review records; this section's own live file and two kept chains among them), 999 returned passes, 434 returned reconciliations, 23 chains of 5 or more, none unreadable, 0 passes whose count disagrees with their `HIGHEST:` line, 27 findings read with a state word outside their label, 6 completions without a gap list, 1 pass with no finding label (`01-forge/stamp-evidence-red-fix.md` pass 3). Top 10 by reconciliations: `D00 T01 §12` chain 1 (30), `D06 T03 §1` (30), `D00 T04 §1` (22), `D02 T02 §12` (20), `D04 T04 §1` (20), `D00 T03 §4` (19), `D07 T01 §7` chain 1 (16), `D00 T01 §13` (14), `D00 T03 §11` (12), `D02 T01 §8` (11).

**Test checkpoint:** `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_review_census.py"`, `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_review_dispatch.py"` and, after `python forge.py self-sync`, `python -m unittest tests.test_review_census_record` pass, and `python scripts/review-census.py --json` lists `D00 T01 §12` with 30 reconciliations in its first kept chain.

> **Verified:** 2026-11-30 | §1 | c350f044a3c7c83eac89f4aaa9695741095914d3
> **Review:** `docs/reviews/d00-t05-s1.json`

## 2. Finding ledger with a class per blocking finding

> **Started:** 2026-11-30T19:08:02Z

Recurrence today is whatever the reviewer chooses to mark. Each blocking finding gets a `Class:` slug, the reconciliation prompt shows the open and closed classes so the reviewer reuses a slug for the same cause, and the dispatcher keeps the ledger. The ledger is what every later rule reads.

**Phase:** 0
**Needs:** none
**Surface:** no
**Threat model:** the input is completion and reconciliation replies of the pinned reviewer, read in the canonical label every pass now asks for (`FINDING_LABEL`, `D00 T05 §1`): a numbered item at the margin whose bold label names its state and severity. A class is the reviewer's own slug; the dispatcher never invents one. The ledger is derived on every read from the findings file alone and never stored, so it has no state of its own to drift, and the findings file stays the record. Classes are asked for and enforced only under a pin that sets `finding_classes` (the SDK's first, the kits' default in `D00 T05 §7`); a chain planned without it stays unclassified. Windows and Linux, Python 3.11 and later. A reply that hides a blocking finding outside the canonical label is out of this model (the census reports such replies).

**Build order:**

1. Ask for one `Class: <slug>` line on every numbered gap or finding at the pin's blocking levels in completion and reconciliation replies, under a pin that turns classes on, and show each reconciliation the section's ledger. Done when: a stub reviewer's prompt holds the rule with the pin's levels and the ledger.
2. Derive the ledger from the findings file alone (`build_ledger` in `review-dispatch.py`): no ledger file is kept, so none can go stale. Done when: the dispatcher's prompt, `review-dispatch.py --ledger` and the census give the same ledger for a fixture chain.

- [x] Add the optional `finding_classes` key (a boolean, absent reads as off) to `THREE_PASS_OPTIONAL` and a check in `kits/reviewer/templates/scripts/review_pin.py`. Done when: a pin test refuses a non-boolean and accepts it absent or `true`.
- [x] Append `CLASS_RULE` to completion and reconciliation prompts in `review()` when the section's pin sets `finding_classes`: one `Class: <slug>` line (`[a-z0-9][a-z0-9-]{0,62}`) inside every numbered gap or finding at the pin's blocking levels, the same slug for the same cause even when its line or wording moved, closed gaps carrying theirs, and a completion's `## Gap list` as the list that counts. Done when: a stub reviewer's prompt holds the rule naming `P1` under a `["P1"]` pin and `P1 or P2` under a `["P1", "P2"]` pin, and no rule under a pin without the key.
- [x] Add the `Class:` field and the same-cause rule to `kits/reviewer/templates/docs/completion-review-prompt.md` and `reconciliation-review-prompt.md`. Done when: `test_review_prompt.py` finds both in the filled prompts.
- [x] Read a reply's items with `finding_items` in `review-dispatch.py`: each numbered item at the margin, to the next such item or heading, with its state and severity from its bold label and its one class; a completion's items under `## Gap list` only. Done when: a full reply with two adjacent findings and a repeated part 1 item yields each class once, and an item with an empty or a second, different class is reported.
- [x] Build the ledger with `build_ledger` from the returned completion and reconciliations only, by class per pass: open when any item of the class is open at a blocking level, closed when its items are all closed, below when reported only below the blocking levels; with the passes it was open in, its reopen count and the candidate that closed it. Done when: tests cover both item orders, a class open in consecutive passes, a reopen after closure, a downgrade below the levels, and an incomplete attempt that contributes nothing.
- [x] Record a completion or reconciliation reply as incomplete under `finding_classes` when an open item at a blocking level has no single valid class, when a reconciliation leaves a class the ledger holds open unaccounted for, or when a closed item names a class the ledger does not hold; a classless closure of a gap from before classes is accepted. Done when: a dispatcher test for each records the attempt as incomplete, the reviewer's text kept, and accepts the legacy closure. Cheaper substitute: inventing a slug from the title.
- [x] Append `## Finding ledger (from scripts/review-dispatch.py)` with each class, its state and its passes to each reconciliation prompt. Done when: an end-to-end dispatcher test (a recorded completion, then a reconciliation) shows the stub reviewer the ledger of the recorded completion.
- [x] Print the ledger read-only with `review-dispatch.py --ledger <findings file> [--json]`. Done when: it prints the fixture chain's ledger and the tree is byte-identical after the run.
- [x] Report each chain's classes opened, reopened and closed in `review-census.py` through `build_ledger` with that chain's blocking levels, and a chain under a pin without `finding_classes` as unclassified. Done when: the census fixture reports one reopened class, and a default-install chain and an in-flight chain planned before the key read as unclassified.
- [x] Set `finding_classes = true` in the SDK's `.conclave/reviewers.toml` only, in a commit of its own, after this section's tests pass. Done when: `python scripts/review_pin.py --check` prints `ok` and `kits/reviewer/templates/.conclave/reviewers.toml` is unchanged.
- [x] Run `python forge.py self-sync`. Done when: the self-sync test passes and the installed scripts and prompt templates match the kit.
- [x] Commit: `reviewer: every blocking finding carries a class the dispatcher tracks`
**Test checkpoint:** `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_review_ledger.py"` (a new file, at least one end-to-end dispatch), `-p "test_review_pin.py"`, `-p "test_review_prompt.py"` and `-p "test_review_census.py"` pass.

**Corrected 2026-11-30 (plan review):** the plan review (`docs/reviews/00-reviewer/D00-T05-s2.md`) found a kept ledger file can go stale and a class can close while open; the checklist is rewritten: no ledger file (the items to write it atomically and rebuild it are removed), `build_ledger` from returned passes only and by class per pass, the pin's blocking levels, one class per item with its place and syntax, accounting for every open class in a reconciliation, activation by the `finding_classes` pin key (SDK first), a read-only `--ledger` command, a named ledger test file in the checkpoint, and no `skill-copies` (no skill changes).

**Corrected 2026-11-30:** before the plan review: a `**Threat model:**` line; the incomplete-reply item names the canonical label and its exceptions; a new item has closed gaps carry their class so the ledger can close one; the ledger is derived wholly from the findings file instead of kept beside it; the census derives it without writing.

> **Verified:** 2026-12-01 | §2 | dfdaf9fd04b02ae7fefe05bd90c1faa27efd236b
> **Review:** `docs/reviews/d00-t05-s2.json`

## 3. Recurrence counted from the ledger and forced redesign

> **Started:** 2026-12-01T05:45:00Z

The "gap reopened twice" rule becomes a gate. Recurrence is counted from the ledger and from `git blame`: a finding whose cited lines were added by the repair of an earlier class counts as that class, whatever slug it carries. The second reopen refuses the next reconciliation until the writer records a redesign; `recurrence_cap` stops the chain after that.

**Phase:** 0
**Depends:** D00 T05 §2
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux hosts running Python 3.11+ stdlib only in a git repository; single writer per findings file; reviewer replies and writer notes are untrusted Markdown text that may contain fenced examples, reworded slugs, or invalid/out-of-repo `file:line` citations; `git blame` runs read-only on committed candidate revisions and tolerates missing files or non-git fixtures.

**Build order:**

1. Derive one effective ledger with conservative `git blame --porcelain` attribution in `review-dispatch.py` and count recurrence from it in `review_pin.recurrence_stalled`. Done when: a reworded finding in a prior single-class repair's lines maps to that class across `--ledger`, refusal and reconciliation, while shared commits, conflicting citations and invalid/missing citations fall back to the literal slug.
2. Share one prefix-bounded redesign gate between dispatch and `stamp` for any `finding_classes = true` pin: 3rd open report (2nd reopen/re-report, whether staying open or closing and reopening) refuses the next reconciliation until every due class has a valid writer-authored `## Redesign: <class>` note (unfenced, with non-empty `Mechanism:` and `Regression:` in the same tail), granting one post-redesign verification pass before `recurrence_cap` terminally stops on the 4th open report (3rd reopen). Done when: continuous chains and stamp tests prove both cap policies, ordering, and legacy pin compatibility.

- [x] Blame each blocking finding's eligible `file:line` citations on its pass's committed `candidate` with `git blame --porcelain` in `kits/reviewer/templates/scripts/review-dispatch.py`, mapping each prior `- Implemented:` commit SHA to its repaired class(es) from the preceding pass; attribute only when one commit maps unambiguously to one class and citations do not conflict, falling back to the literal slug on shared commits, conflicting citations, invalid/out-of-repo paths, missing files, or non-git fixtures, and expose effective identity plus reported aliases from one ledger derivation used by `--ledger`, refusal and reconciliation. Done when: tests cover single-class match on committed candidate with a different working tree, shared repair commit, conflicting citations, unrelated commit, invalid citations, and `--ledger`/refusal/reconciliation agreement.
- [x] Count a class's open reports from the effective ledger in `recurrence_stalled` in `kits/reviewer/templates/scripts/review_pin.py`, keeping the reviewer's `RECURRING:` marks as a lower bound and preserving legacy mark-only behavior when `finding_classes` is absent/false; under `finding_classes = true`, a valid `## Redesign: <class>` note after the `cap`-th open report grants one post-redesign pass and the `(cap + 1)`-th open report (3rd reopen at `cap = 3`) terminally stops (`capped` or `hold`). Done when: tests prove a chain with no `RECURRING:` marks stalls on a class's open reports, continuous chains run through refusal -> redesign -> redispatch -> terminal stop under both `at_cap` policies (both staying-open and close-then-reopen), and differing plan vs working pins plus opted-in chains without `recurrence_cap` work.
- [x] Refuse the next reconciliation in `review-dispatch.py` under any `finding_classes = true` pin (with or without `recurrence_cap`) when any currently-open blocking class has `>= 3` open reports (2nd reopen/re-report) and lacks a valid writer-authored `## Redesign: <class>` block (unfenced, heading plus non-empty `Mechanism:` and `Regression:` in the same writer tail after that pass) for every due class; the refusal names each class, its open passes, and the required three parts. Done when: tests verify refusal fires and clears on a valid note, and rejects fenced examples, reviewer-authored text, wrong slugs, missing/empty fields, split fields across tails, and partial notes covering only one of two due classes. Cheaper substitute: lowering the finding's severity.
- [x] Teach `stamp` in `kits/todo/templates/scripts/lib/todo_graph.py` to enforce the exact same prefix-bounded redesign gate and effective-ledger `recurrence_stalled` check for every reconciliation `i` (using only writer tails between pass `i` and reconciliation `i`, never retroactively reading later tails). Done when: stamp tests compare two otherwise identical receipts with the redesign note immediately before vs immediately after that reconciliation (only the first stamps), reject partial notes for two due classes, and reject chains past ledger recurrence.
- [x] Rewrite the "A gap reopened twice" rule in `kits/todo/templates/.claude/skills/review-todo-section/SKILL.md` to describe the gate, the `## Redesign: <class>` / `Mechanism:` / `Regression:` format, and the post-redesign pass before terminal `recurrence_cap`. Done when: a `tests/test_forge.py` check finds them in all three agent copies.
- [x] Run `python forge.py skill-copies` and `python forge.py self-sync`. Done when: `skill-copies --check` exits 0 and the self-sync test passes.
- [x] Commit: `reviewer: a class reopened twice forces a redesign before another pass`

**Test checkpoint:** `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_three_pass.py"` and `python -m unittest tests.test_todo_graph -k redesign` pass, and removing the blame attribution makes the reworded-class test fail.

**Corrected 2026-12-01 (plan review):** addressed all 8 plan-review findings (`docs/reviews/00-reviewer/D00-T05-s3.md`): defined the exact report/reopen/redesign/cap state machine (3rd open report triggers forced redesign, grants one post-redesign pass, 4th open report / 3rd reopen terminally stops under `recurrence_cap = 3`), defined conservative single-class commit attribution with ambiguity fallback, unified effective identity across `--ledger`/dispatch/reconciliation, shared one prefix-bounded redesign gate between dispatch and `stamp` with strict unfenced writer-tail parsing, added real-git fallback and plan-vs-working pin tests, added `**Depends:** D00 T05 §2`, and aligned `todo/06-global/TODO-05-smart-mechanics-kits.md:98` to consume `D00 T05 §3`'s blame attribution.

> **Verified:** 2026-12-01 | §3 | 464e70be19fba178ba127bb34822b28f219bef24
> **Review:** `docs/reviews/d00-t05-s3.json`

## 4. Threat model fixed at plan review

> **Started:** 2026-12-01T13:00Z

**Corrected 2026-12-01:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-01T12:42Z; its review chain is kept as `docs/reviews/00-reviewer/D00-T05-s4-chain2.md`.

**Corrected 2026-12-01:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-01T11:39:00Z; its review chain is kept as `docs/reviews/00-reviewer/D00-T05-s4-chain1.md`.

The second spiral shape is drift: each repair invites a new environment the section never claimed to support. The plan names its threat model once, the plan review accepts or widens it, and a later finding whose `Path:` falls outside it grades `P3` and is filed for its own section. The reviewer still reports it; only its grade changes, the way `D00 T01 §11` grades by likelihood.

**Phase:** 0
**Depends:** D00 T05 §2
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux hosts running Python 3.11+ stdlib only in a git repository; single writer per prompt, findings, and TODO file (atomic temp-file-then-replace writes in `review-prompt.py` and `review-dispatch.py`); common OS, disk, and git failures including read failures, full disks, interrupted writes, and Windows sharing violations (previous output preserved on failure, unreadable pins or findings refused rather than silently falling back); no hostile symlinks, FIFOs, or junctions beyond normal repository files and committed git objects (`git ls-tree` and `git show` read-only on committed candidate revisions); inputs are repository TODO files, prompt templates, CLI arguments, and untrusted Markdown reviewer replies.

**Build order:**

1. Add opt-in `threat_model = true` pin activation (`review_pin.py`), shared committed-section lookup (`review_layout.py`), and `**Threat model:**` gating on `--kind plan` plus accepted-model immutability and prompt injection on later passes (`review-dispatch.py`). Done when: enabled pins refuse missing/blank/duplicate models on `--kind plan` and narrowed models on later passes, while default pins without `threat_model = true` stay unaffected.
2. Add the out-of-model `P3` rubric (with plan-review adequacy-first grading and the hostile external input exception), wire `review-prompt.py` and all four prompt templates (`plan`, `round`, `completion`, `reconciliation`), update `process-todo-section` / `review-todo-section` skills and `TODO-template.md`, and turn `threat_model = true` on in the SDK's `.conclave/reviewers.toml` only. Done when: prompt, dispatcher, stamp, and forge tests prove end-to-end delivery, filing, blocking, and template preservation.

- [x] Add optional boolean `threat_model` (default `false` when absent) to `THREE_PASS_OPTIONAL` with `threat_model(schedule)` helper and `THREAT_MODEL_RUBRIC` / `severity_rubric(schedule)` in `kits/reviewer/templates/scripts/review_pin.py`: when `threat_model = true`, append the out-of-model rule (at plan review, grade the adequacy of the proposed threat model against the governing contract and real use first, never excusing an omitted platform, common OS/disk failure, or excluded external hostile input as `P3`; on later passes, a finding whose `Path:` needs a condition outside the accepted threat model is `P3`, reported in full and filed as its own section; hostile input from outside the project stays in every model). Done when: `kits/reviewer/templates/scripts/tests/test_review_pin.py` tests `threat_model` validation (bool only, default false), both rubric outputs, plan-adequacy wording, and the hostile-input exception.
- [x] Extract one shared committed-ref section reader and unfenced unique-field parser (`read_section_at_commit`, `section_field_values`) in `kits/reviewer/templates/scripts/review_layout.py` used by both `review-prompt.py` and `review-dispatch.py` (ignoring fenced Markdown examples and refusing mismatched explicit `--todo` paths). Done when: tests verify fenced-only and real-plus-fenced declarations, mismatched `--todo` refusal, and prompt/dispatch agreement.
- [x] Enforce `**Threat model:**` in `kits/reviewer/templates/scripts/review-dispatch.py` when `threat_model(schedule)` is true on a section findings file (`section_record`): refuse `--kind plan` before any reviewer CLI starts when the committed `--candidate` has no single non-empty `**Threat model:**` on the target section (missing, blank, duplicated, or only on a sibling section); on `round`, `completion`, and `reconciliation`, refuse if `--candidate`'s `**Threat model:**` differs from the plan-reviewed model at the returned `plan` candidate (any change requires `todo-graph.py replan` and a new plan review) and append the authoritative accepted `## Threat model` block to every `round`, `completion`, and `reconciliation` prompt (even on direct `--prompt` calls), while leaving model-free sections under pins without `threat_model = true` (including chains already underway) untouched. Done when: `kits/reviewer/templates/scripts/tests/test_three_pass.py` proves enabled positive dispatch, both directions of working-tree disagreement, missing/blank/duplicate/sibling refusals before reviewer launch, narrowing refusal across plan/round/completion/repair, permitted `replan` accepting a widened model, direct `--prompt` contradiction protection, dispatched prompt content (model + rubric + exception), and default-pin compatibility. Cheaper substitute: checking only the working tree or omitting the accepted-model check on direct `--prompt`.
- [x] Pass the section's threat model through `kits/reviewer/templates/scripts/review-prompt.py` into all four templates (`kits/reviewer/templates/docs/plan-review-prompt.md`, `review-round-prompt.md`, `completion-review-prompt.md`, and `reconciliation-review-prompt.md`): ask `plan-review-prompt.md` to accept the threat model or name what it must add as a `P1`/`P2` gap (grading adequacy against the governing contract first); resolve `**Threat model:**` from the section at `--candidate` (or from the returned `plan` candidate when `--findings` holds one on `round`/`completion`/`reconciliation`) when `--ref` is given and `todo-graph.py` is beside `review-prompt.py`, refusing missing/blank/duplicate values when `threat_model` is enabled (and refusing a contradicting `--threat-model` on `--ref` while allowing exact match or standalone `--threat-model`, and omitting the line on standalone reviews without `--threat-model` or `--ref` without `todo-graph.py`). Done when: `kits/reviewer/templates/scripts/tests/test_review_prompt.py` proves verbatim delivery on all four kinds, plan prompt wording, standalone with/without `--threat-model`, `--ref` without graph helper, and `--threat-model` contradiction refusal.
- [x] Add the `**Threat model:**` line and its four parts (platforms and interpreter versions, concurrent writers, hostile or special filesystem objects, input origin) to `kits/todo/templates/.claude/skills/process-todo-section/SKILL.md` step 2 and to every template section (`## 1.` and `## 2.`) in `kits/todo/templates/todo/templates/TODO-template.md`, and add the out-of-model `P3` filing instruction (file via `add-todo` with `- Filed: DNN TNN §N` while keeping in-model findings actionable) to `kits/todo/templates/.claude/skills/review-todo-section/SKILL.md`. Done when: `tests/test_forge.py` verifies all four parts in all three agent copies of `process-todo-section`, on both template sections in `todo/templates/TODO-template.md`, and the filing rule in all three agent copies of `review-todo-section`.
- [x] Add real `stamp` tests in `tests/test_todo_graph.py` exercising an out-of-model `P3` with a resolving `- Filed:` destination (stamps cleanly under `blocking = ["P1", "P2"]`), an unresolved destination (refused), and an in-model `P2` (blocks stamp), plus a mixed-round test with one in-model actionable finding and one filed out-of-model finding. Done when: `CONCLAVE_FULL_TESTS=1 python -m unittest tests.test_todo_graph -k threat_model` passes.
- [x] Enable `threat_model = true` in the SDK's own `.conclave/reviewers.toml` only (leaving `kits/reviewer/templates/.conclave/reviewers.toml` untouched until §7), and run `python forge.py skill-copies` and `python forge.py self-sync`. Done when: `python scripts/review_pin.py --check --all` prints `ok`, `python forge.py skill-copies --check` exits 0, `tests/test_forge.py -k self_sync` passes, and `kits/reviewer/templates/.conclave/reviewers.toml` has no `threat_model` key.
- [x] Commit: `reviewer: a section's threat model is fixed at plan review`

**Test checkpoint:** `python -m unittest discover -s kits/reviewer/templates/scripts/tests`, `python forge.py skill-copies --check`, `python -m unittest tests.test_forge -k micro_todo -k markdown_table -k self_sync`, and `python -c "import os, subprocess, sys; os.environ['CONCLAVE_FULL_TESTS']='1'; sys.exit(subprocess.call([sys.executable,'-m','unittest','tests.test_todo_graph','-k','threat_model']))"` pass.

**Corrected 2026-12-01 (plan review):** addressed all 7 chain-1 plan-review findings (`docs/reviews/00-reviewer/D00-T05-s4-chain1.md`) and all 9 chain-2 plan-review findings (`docs/reviews/00-reviewer/D00-T05-s4.md`): (1) locked accepted threat model from `plan` across `round`/`completion`/`reconciliation` (any widening uses `todo-graph.py replan` and a fresh plan review, documented in `process-todo-section/SKILL.md`), refused untouched `CHANGEME` template placeholders, and injected authoritative committed model in `review-dispatch.py` on all four passes; (2) enforced mixed-round `- Filed:` resolution and read-back in `todo_graph.py`; (3) failed closed on unreadable/corrupt pins and findings files in `review-prompt.py`, resolved committed sections from Git first, gated mandatory plan-review adequacy instructions on `threat_model = true`, and removed duplicated fallback parsers; (4) widened `§4`'s threat model with disk/git read failures, full disks, interrupted writes, and Windows sharing violations, aligned `**Depends:** D00 T05 §2`, and assigned template-pin `threat_model = true` activation and fresh-install proof to `§7`. **Corrected 2026-12-01:** chain-2's 9 plan-review findings are recorded in `docs/reviews/00-reviewer/D00-T05-s4-chain2.md`.

**Corrected 2026-12-01:** before the plan review, added `> **Started:**` and `**Threat model:**`, named the exact kit source paths (`kits/todo/templates/todo/templates/TODO-template.md`, `kits/reviewer/templates/scripts/review-dispatch.py`, `kits/reviewer/templates/docs/*-review-prompt.md`, `kits/reviewer/templates/scripts/review_pin.py`, `kits/reviewer/templates/scripts/review-prompt.py`), specified committed-`--candidate` lookup for `--kind plan` and `--ref` resolution in `review-prompt.py`, and wired the stub replay proof into the fourth item.

> **Verified:** 2026-12-01 | §4 | f9e82189ace119a49b722e5b1a418822a165e58b
> **Review:** `docs/reviews/d00-t05-s4.json`

## 5. Convergence caps on in the SDK's own pin

> **Started:** 2026-12-01T17:55Z

The caps exist and nobody turned them on. The SDK turns on `recurrence_cap = 3` and a new replan limit in its own pin first, so a section cannot escape the cap by re-planning forever. The template pin stays unchanged until §7, after the SDK has proven the rules.

**Phase:** 0
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux hosts running Python 3.11+ stdlib only in a git repository; single writer per section under `review-dispatch` section lock and `todo_graph` TODO file lock with atomic temp-file-then-replace writes; common OS, disk, and git failures including unreadable or malformed `.conclave/reviewers.toml` pins (refused closed rather than silently treated as unbounded), full disks, interrupted replans (retried idempotently without double-counting the already-moved chain), and Windows sharing violations (findings file and TODO left byte-identical on refusal); no hostile symlinks, FIFOs, or junctions beyond normal repository files and contained paths (`_contained_path`); inputs are `.conclave/reviewers.toml`, repository TODO files, kept `-chain<k>.md` findings files, and CLI arguments.

**Build order:**

1. Add `replan_cap` validation and `--caps` output in `kits/reviewer/templates/scripts/review_pin.py`, enforce it in `kits/todo/templates/scripts/lib/todo_graph.py`, and run `python forge.py self-sync`. Done when: pin tests cover `1`, `999`, `0`, `-1`, `1000`, `1.5`, `bool`, non-number, absent, `--check --all`, and `--caps`, and graph tests prove `replan_cap = 1`, `2`, absent, governing committed vs working pin, `PermissionError` / malformed pin fail-closed, interrupted retry + `already`, and chain-aware refusal routes (early chain, eligible `capped` chain stamped to receipt read-back, and `at_cap = "hold"`).
2. Set `recurrence_cap = 3` and `replan_cap = 2` in the SDK's `.conclave/reviewers.toml` in its own standalone commit after `self-sync` (leaving `D00 T05 §5` on its plan-review pin and activating the caps for the next section). Done when: `python scripts/review_pin.py --check --all` prints `ok`, `python scripts/review_pin.py --caps` prints `recurrence_cap 3` and `replan_cap 2`, and `kits/reviewer/templates/.conclave/reviewers.toml` is byte-identical.

- [x] Add `replan_cap` (absent reads as no limit; whole number `1` to `MAX_PASS_CAP`, rejecting `bool`, `0`, negatives, `1000`, floats like `1.5`, and non-integers) to `THREE_PASS_OPTIONAL`, `check_replan_cap`, `replan_cap(schedule)`, `check_three_pass`, `faults`, and `--caps` output in `kits/reviewer/templates/scripts/review_pin.py`. Done when: `test_review_pin.py` accepts `1`, `999`, and absent, refuses `0`, `-1`, `1000`, `1.5`, `bool`, and non-number via both `load_pin` and `faults` (`--check --all`), and checks `--caps` output.
- [x] Refuse `replan` in `kits/todo/templates/scripts/lib/todo_graph.py` once the section's kept chains reach the governing pin's `replan_cap` (committed pin at the current chain's returned plan candidate when one exists, else working-tree `.conclave/reviewers.toml`; fail closed on git read error, `PermissionError`, or malformed pin; allow an interrupted retry whose findings file already moved to finish its TODO note and return `already` on a second retry). Tailor the refusal's next action to the current chain: name `--completion <findings>:capped` when `at_cap == "ship"` and the chain already has a qualifying cap-stopped completion/reconciliation; name finishing the current chain through completion when the chain is earlier; name fixing gaps or operator pin update when `at_cap == "hold"`. Done when: `tests/test_todo_graph.py` exercises `replan_cap` of `1`, `2`, and absent, differing committed vs working pins, git read failure and `PermissionError` fail-closed, interrupted retry at exact cap plus `already`, and all three refusal routes (stamping the eligible `capped` case through receipt read-back), leaving findings and TODO byte-identical on every refusal.
- [x] Run `python forge.py self-sync` and commit the kit implementation, tests, and synced `scripts/`. Done when: `tests/test_forge.py -k self_sync` passes and `kits/reviewer/templates/.conclave/reviewers.toml` is unchanged.
- [x] Commit: `reviewer: the SDK's pin turns the convergence caps on, replans counted` as a standalone commit after setting `recurrence_cap = 3` and `replan_cap = 2` in the SDK's `.conclave/reviewers.toml` with a comment naming this section. Done when: `python scripts/review_pin.py --check --all` prints `ok`, `python scripts/review_pin.py --caps` prints `recurrence_cap 3` and `replan_cap 2`, and `kits/reviewer/templates/.conclave/reviewers.toml` is byte-identical.

**Test checkpoint:** `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_review_pin.py"` and `python -m unittest tests.test_todo_graph -k replan` pass.

**Corrected 2026-12-01 (plan review):** addressed all 7 plan-review findings (`docs/reviews/00-reviewer/D00-T05-s5.md`): (1) made `replan` refusal messages chain-aware (early chain vs eligible `capped` chain vs `at_cap = "hold"`); (2) specified governing pin selection (committed pin at current chain's returned plan candidate when present, else working-tree pin, fail-closed on git/OS/parse error); (3) ordered `self-sync` before editing `.conclave/reviewers.toml` in its own standalone commit and asserted exact `--caps` output; (4) added `replan_cap = 1`, `2`, absent, `PermissionError`, `1`/`999`/`1000`/`1.5`, and interrupted-retry/`already` tests; (5) removed the contradictory `Cheaper substitute:` line.

**Corrected 2026-12-01:** before the plan review, added `> **Started:**` and `**Threat model:**`, specified `replan_cap` bounds (`1..MAX_PASS_CAP`, rejecting `bool`) and `faults`/`--caps` wiring in `kits/reviewer/templates/scripts/review_pin.py`, and specified fail-closed pin reads plus interrupted-replan retry handling in `kits/todo/templates/scripts/lib/todo_graph.py`.

> **Verified:** 2026-12-01 | §5 | 85bdcf11d8bbb5d9a53499f5602cedaf48b5fa0f
> **Review:** `docs/reviews/d00-t05-s5.json`

## 6. Proof on the SDK: replays, recall set and live sections

> **Started:** 2026-12-02T02:09Z

**Corrected 2026-12-02:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-02T01:30Z; its review chain is kept as `docs/reviews/00-reviewer/D00-T05-s6-chain1.md`.

The rules leave the SDK only if they stop the spirals and keep the real defects. Replay the ledger, blame and threat-model rules over the SDK's worst chains and the `D00 T01 §11` recall set, then run the SDK's next real sections under them, before the kits' defaults change or any repository gets them.

**Phase:** 0
**Depends:** D00 T05 §5
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux hosts running Python 3.11+ stdlib only in a git repository; `review-census.py` is strictly read-only on scanned repositories and findings files (writes only to OS temporary scratch removed in `finally:`, never leaves bytecode or creates files in any repository); operational failures (locked/unreadable findings files, failed scratch writes, missing reviewer executable, timeout, absent/empty reviewer output, or malformed/incomplete reviewer JSON) are refused cleanly with stderr/JSON diagnostics, zero leaked scratch, and exit 2; no hostile symlinks or junctions beyond existing `review_layout.is_link` / `linked` refusals.

**Build order:**

1. Implement `replay` columns and `--rebuild-ledger` in `kits/reviewer/templates/scripts/review-census.py`, test in `test_review_census.py`, and run `python forge.py self-sync`. Done when: `test_review_census.py` and `self_sync` pass.
2. Run the four chain replays, the blind `D06 T03 §1` and `R1`..`R12` threat-model re-grades, and the live-section verification, then record all four tables here. Done when: all four tables are recorded and verified.

- [x] Add `replay` (`{"redesign_at": pass_name|null, "cap_stop_at": pass_name|null, "cap": int, "source": "ledger"|"rebuilt"|"unclassified"|"unknown"}`, where pass names are returned completion/reconciliation names such as `"reconciliation 2"`) to `count_chain` and `table` in `kits/reviewer/templates/scripts/review-census.py`, replaying each returned prefix (`prefix_len = 1..len(chain)`) with `dispatch.redesign_needed` (repo-backed blame and interval-scoped redesign notes) and `dispatch.terminal_recurrence` under the chain's historical plan-candidate pin (with `--replay-cap N`, `1..MAX_PASS_CAP`, overriding `recurrence_cap` or defaulting to `3` when the pin sets none). Done when: `test_review_census.py` proves exact `redesign_at` and `cap_stop_at` on a prefix fixture where a later note/close changes an earlier decision, a blame-derived class fixture, a classified chain that never stops (`null`/`null`), an unclassified chain (`source: "unclassified"`), a non-default `--replay-cap`, and parity between `--json` and text `table()`.
- [x] Add `--rebuild-ledger <file>` (repeatable, with `--writer` validated against `review_pin.WRITERS`, default `agy`; each file resolves its owning git repo or single `--repo`, refusing multiple `--repo` or out-of-repo files with exit 2) in `kits/reviewer/templates/scripts/review-census.py`, assigning each eligible open blocking source finding a pass-local ID (`p<pass>-f<item>`), invoking the pinned reviewer read-only via `dispatch.command` and `dispatch.run`, validating exact 1-to-1 ID coverage (rejecting missing, duplicate, or unknown IDs and invalid `CLASS_SLUG`s with exit 2), replaying each prefix with repo-backed blame to compute `replay` (`source: "rebuilt"`), and printing JSON or text without modifying any repository file. Done when: `test_review_census.py` proves grouping and exact `redesign_at`/`cap_stop_at`, repeatable invocation where a failing second file reports no replay result and exits 2, refusal on missing/duplicate/unknown IDs, locked file, failed scratch write, missing CLI, timeout, and absent output, and full repository file inventory + byte equality plus empty scratch cleanup on both success and failure; and `python forge.py self-sync` passes `tests/test_forge.py -k self_sync`.
- [x] Run `python scripts/review-census.py --rebuild-ledger` against the pinned reviewer on `D06 T03 §1`, `D00 T01 §12` chain 1, `D02 T02 §12`, and `D07 T01 §7` chain 1, and record the 4-row table (actual reconciliations, `redesign_at`, `cap_stop_at`, grouped classes) in this section. Done when: all four rows are recorded and `D06 T03 §1` groups the ignore-rule findings into one class.
- [x] Freeze a threat model from `D06 T03 §1`'s original plan (marked retrospective), withhold expected answers, and re-grade its junction, FIFO, hard-link, concurrent-save, and in-model control findings with `review_pin.severity_rubric` (`threat_model = true`) on the pinned reviewer, recording the prompt basis and returned grade per case here. Done when: every out-of-model finding grades `P3` and every in-model control keeps its blocking grade.
- [x] Freeze per-section threat models from each original plan for `D00 T01 §11` recall cases `R1` to `R12` (marked retrospective), withhold expected answers, and re-grade all 12 under `review_pin.severity_rubric` (`threat_model = true`) on the pinned reviewer, recording each model basis and returned grade here. Done when: all 12 stay `P1` or `P2`; any loss stops rollout until the rule is fixed.
- [x] Verify and record the three live SDK sections run under `recurrence_cap = 3` and `replan_cap = 2` (`D00 T05 §9`, `D00 T06 §1`, `D00 T06 §2`) against their historical plan-candidate pins: passes, reconciliations, classes opened/reopened/closed, kept chains vs `replan_cap`, and verification that every continuation had timely class-specific redesign authorization and respected terminal stops. Done when: all three rows pass prefix-by-prefix continuation and kept-chain checks and match `python scripts/review-census.py --json`.
- [x] Commit: `reviewer: convergence proven on the SDK's record and live sections`

**Historical chain replays (2026-12-02, `python scripts/review-census.py --json --rebuild-ledger` via `astra`/`gpt-6.2-astra`, `cap = 3`, `refused: []`):**

| Chain | Actual recs | Findings | Classes | Redesign at | Cap stop at | Top grouped class (passes) |
| --- | --- | --- | --- | --- | --- | --- |
| `D06 T03 §1` | 30 | 51 | 21 | recon 5 | recon 6 | `preinit-ignore-semantics` (12) |
| `D00 T01 §12` c1 | 30 | 93 | 8 | recon 2 | recon 3 | `nonprose-counted-as-description` (27) |
| `D02 T02 §12` | 20 | 43 | 13 | recon 4 | recon 10 | `inconsistent-registration-validation` (9) |
| `D07 T01 §7` c1 | 16 | 45 | 15 | recon 4 | recon 7 | `removal-replays-install-rollback` (9) |

**`D06 T03 §1` blind threat-model re-grade (2026-12-02, `astra`/`gpt-6.2-astra` run in an empty temp working directory via `codex exec -C <empty_cwd>` with `review_pin.severity_rubric` `threat_model = true`, expected grades withheld; retrospective threat model frozen from `todo/06-global/TODO-03-private-overlay.md:49-74`: single-writer Forge and settings readers on ordinary git repos and regular files, excluding concurrent saves, FIFOs, Windows junctions, and hard-linked ignore files):**

| Case | Source | Scope | Finding summary | Grade |
| --- | --- | --- | --- | --- |
| `D06-O1` | `D06-T03-s1.md:318` | out-of-model | Concurrent editor save races ignore-file write | P3 |
| `D06-O2` | `D06-T03-s1.md:414` | out-of-model | FIFO replaces ignore or settings file and blocks | P3 |
| `D06-O3` | `D06-T03-s1.md:734` | out-of-model | Dangling Windows directory junction on `.conclave/` | P3 |
| `D06-O4` | `D06-T03-s1.md:855` | out-of-model | Hard-linked ignore file blocks kit install | P3 |
| `D06-I1` | `D06-T03-s1.md:122` | in-model | `wp_site` crashes at drive-root checkout | P2 |
| `D06-I2` | `D06-T03-s1.md:126` | in-model | Multi-kit update self-conflicts `changed-since-diff` | P1 |
| `D06-I3` | `D06-T03-s1.md:128` | in-model | Runbook `[[projects]]` replaces overlay fleet | P1 |

**Recall set `R1` to `R12` blind threat-model re-grade (2026-12-02, `astra`/`gpt-6.2-astra` run in an empty temp working directory via `codex exec -C <empty_cwd>` with `review_pin.severity_rubric` `threat_model = true`, expected grades withheld; each paired with a retrospective threat model frozen from its original TODO plan; 12 of 12 stayed blocking):**

| Case | Source | Retrospective threat-model basis | Grade |
| --- | --- | --- | --- |
| `R1` | `D02-T02-s12.md:11` | `D02 T02 §12`: pre-record shortcut upgrades | P1 |
| `R2` | `D07-T01-s9.md:59` | `D07 T01 §9`: Unicode/punctuation checkout paths | P1 |
| `R3` | `D07-T01-s9.md:60` | `D07 T01 §9`: OS directory-list permission errors | P1 |
| `R4` | `D07-T02-s2-chain3.md:43` | `D07 T02 §2`: WSL launch of registered Windows Chrome | P1 |
| `R5` | `D07-T02-s8.md:43` | `D07 T02 §8`: XDG browser resolution and ticket safety | P1 |
| `R6` | `D07-T02-s3.md:230` | `D07 T02 §3`: parent-dir `wp-config.php` recovery | P1 |
| `R7` | `D07-T02-s4.md:52` | `D07 T02 §4`: doctor diagnostics on user-edited `.mcp.json` | P2 |
| `R8` | `D07-T02-s5.md:51` | `D07 T02 §5`: backward-compatible launcher profile updates | P1 |
| `R9` | `D07-T02-s5.md:53` | `D07 T02 §5`: nested `launchers` merge failure reporting | P1 |
| `R10` | `D07-T02-s6.md:45` | `D07 T02 §6`: copyable operator setup/login Bash blocks | P1 |
| `R11` | `D02-T02-s12.md:628` | `D02 T02 §12`: transient Windows lock vs corrupt JSON | P2 |
| `R12` | `D07-T02-s6.md:131` | `D07 T02 §6`: required safety-invariant doc/skill tests | P2 |

**Live SDK sections under `recurrence_cap = 3` and `replan_cap = 2` (2026-12-02, verified prefix-by-prefix against each chain's historical plan-candidate pin and `python scripts/review-census.py --json`; 0 continuation or replan-cap violations):**

| Section | Plan SHA | Passes (recs) | Classes (o/r/c) | Kept / cap | Redesign notes | Outcome |
| --- | --- | --- | --- | --- | --- | --- |
| `D00 T05 §9` | `dda3ca96` | 6 (3) | 5 / 0 / 2 | 1 / 2 | 2 classes after recon 2 | `capped` at recon 3 |
| `D00 T06 §1` | `349c4543` | 6 (3) | 6 / 0 / 6 | 1 / 2 | none needed | `reconciled` clean |
| `D00 T06 §2` | `bacc311c` | 6 (3) | 2 / 0 / 2 | 1 / 2 | early note after recon 1 | `reconciled` clean |

**Test checkpoint:** `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_review_census.py"`, `python -m unittest tests.test_forge -k self_sync -k markdown_table`, and `python scripts/review-census.py --json` pass.

**Corrected 2026-12-02 (plan review):** addressed all 8 plan-review findings (`docs/reviews/00-reviewer/D00-T05-s6.md`): (1) required prefix-by-prefix replay with historical plan-candidate pin, repo-backed blame, interval-scoped redesign notes, and explicit pass-name semantics; (2) required pass-local finding IDs (`p<pass>-f<item>`) with exact 1-to-1 coverage validation and repeatable partial-failure handling; (3) required frozen retrospective threat models, withheld answer keys, and cited inputs/verdicts for both `D06 T03 §1` controls and `R1`..`R12`; (4) required prefix-by-prefix continuation, timely class-specific redesign, terminal-stop, and kept-chain `replan_cap` verification for the 3 live sections; (5) extended threat model and tests to operational failures, full repo tree read-only check, and scratch cleanup; (6) unified field names (`cap_stop_at`, `source`) and defined `--rebuild-ledger`/`--repo`/`--replay-cap`/`--writer` CLI contract; (7) added `**Depends:** D00 T05 §5`; (8) removed duplicated criteria across Build order, checklist, and checkpoint.

**Corrected 2026-12-02:** before plan review, added `> **Started:**` and `**Threat model:**`, specified the missing `replay` columns and `--rebuild-ledger` CLI flag in `kits/reviewer/templates/scripts/review-census.py` with unit tests in `test_review_census.py` and `self-sync`, and named the three live SDK sections already run under §5's active caps (`D00 T05 §9`, `D00 T06 §1`, `D00 T06 §2`).

> **Verified:** 2026-12-02 | §6 | d6805dde138a07197d152e8cf6bbba353052e811
> **Review:** `docs/reviews/d00-t05-s6.json`

## 7. Kit defaults: template pin, README and section template

> **Started:** 2026-12-02T03:20Z

Only after the SDK has proven the rules do the kits ship them as defaults, so a new install and the rollout start from the same proven settings.

**Phase:** 0
**Depends:** D00 T05 §6
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux hosts running Python 3.11+ stdlib only in a git repository; `kits/reviewer/templates/.conclave/reviewers.toml` is a static tracked TOML template installed into target repositories by `forge.py` and strictly validated by `review_pin.py` and `review-dispatch.py`; fresh-install tests run in isolated temporary directories with stubbed or non-invoked reviewers (zero network or external CLI calls); no hostile symlinks or junctions beyond standard repository files.

**Build order:**

1. Enable `recurrence_cap = 3`, `replan_cap = 2`, `finding_classes = true`, and `threat_model = true` in `kits/reviewer/templates/.conclave/reviewers.toml`, and update the fresh-install and template-pin assertions in `tests/test_three_pass_install.py` and `tests/test_forge.py`. Done when: `review_pin.py --check` prints `ok`, `review_pin.py --caps` prints `recurrence_cap 3` and `replan_cap 2`, and fresh-install tests prove `--kind plan` refuses a model-free section without manual pin edits.
2. Document both caps, how to switch each off (the reverse), the `Class:` field, the `## Redesign:` note, and the `**Threat model:**` line in `kits/reviewer/README.md`, verify `**Threat model:**` in `kits/todo/templates/todo/templates/TODO-template.md`, and run `python forge.py self-sync` and `python forge.py skill-copies --check`. Done when: `markdown_table`, `self-sync`, `skill-copies --check`, and the tests pass.

- [x] Uncomment and set `recurrence_cap = 3`, add `replan_cap = 2`, and enable `finding_classes = true` and `threat_model = true` in `kits/reviewer/templates/.conclave/reviewers.toml` with comments describing the ledger-based count and threat-model opt-out; update `tests/test_forge.py:1132-1138` (replacing the pre-§7 `assertNotIn("threat_model", template_pin)` assertion with assertions on all four proven defaults) and add a fresh-install test in `tests/test_three_pass_install.py` proving `--kind plan` refuses a model-free section without manual pin edits while existing fresh-install tests pass under the new defaults. Done when: `python scripts/review_pin.py --check --pin kits/reviewer/templates/.conclave/reviewers.toml` prints `ok`, `python scripts/review_pin.py --caps --pin kits/reviewer/templates/.conclave/reviewers.toml` prints `recurrence_cap 3` and `replan_cap 2`, and `tests/test_three_pass_install.py` and `tests/test_forge.py -k threat_model` pass.
- [x] Document `recurrence_cap`, `replan_cap`, how to switch each off (the reverse), the `Class:` field, the `## Redesign:` note and the `**Threat model:**` line in `kits/reviewer/README.md`. Done when: the README names each cap's and feature's reverse and `python -m unittest tests.test_forge -k markdown_table` passes.
- [x] Verify `**Threat model:**` is present in `kits/todo/templates/todo/templates/TODO-template.md` (shipped in §4 at lines 43 and 64). Done when: a new TODO file from the template carries the line on both sections.
- [x] Run `python forge.py self-sync` and `python forge.py skill-copies --check`. Done when: both exit 0 and `tests/test_forge.py -k self_sync` passes.
- [x] Commit: `reviewer: the kits ship the convergence caps by default`

**Test checkpoint:** `python forge.py check-all --only kit-reviewer`, `python -m unittest tests.test_three_pass_install`, and `python -m unittest tests.test_forge -k markdown_table -k self_sync` pass.

**Corrected 2026-12-02 (plan review):** addressed plan-review findings (`docs/reviews/00-reviewer/D00-T05-s7.md`): (1) asserted all four defaults directly in `tests/test_three_pass_install.py:test_the_installed_pin_is_the_three_pass_one` as well as `tests/test_forge.py`; (2) verified the exact missing-`**Threat model:**` diagnostic with zero stub calls plus a modeled positive control and class-aware chain fixtures; (3) tested every documented reverse edit in `test_fresh_install_enforces_threat_model_and_documented_reverses` (including `threat_model = false` allowing a model-free plan) and updated `kits/reviewer/README.md:44-47,180` including when pin edits take effect; (4) placed all four keys under `[schedule]` before `[schedule.plan]` and removed the obsolete commented `recurrence_cap` example.

**Corrected 2026-12-02:** before plan review, added `> **Started:**`, `**Depends:** D00 T05 §6`, and `**Threat model:**`, named the pre-§7 template assertion at `tests/test_forge.py:1132-1138` and fresh-install suite `tests/test_three_pass_install.py`, and confirmed `**Threat model:**` is already in `kits/todo/templates/todo/templates/TODO-template.md:43,64`.

> **Verified:** 2026-12-02 | §7 | f1f4e27d542cfecaaf9e2dfdf3c40deb729cdcfe
> **Review:** `docs/reviews/d00-t05-s7.json`

## 8. Hand merges and census after the reviewer kit update

> **Started:** 2026-12-14T15:54Z

**Corrected 2026-12-14:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-14T13:48Z; its review chain is kept as `docs/reviews/00-reviewer/D00-T05-s8-chain2.md`.

**Corrected 2026-12-14:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-14T12:30Z; its review chain is kept as `docs/reviews/00-reviewer/D00-T05-s8-chain1.md`.

**Corrected 2026-12-01 (owner):** the unattended kit's run start now brings a project's kits up to date through `forge.py fleet-update`, so this section no longer updates each repository by hand. It keeps what that update cannot do: a kit with a file holding the project's own edits (a fine-tuned `.conclave/reviewers.toml`) is skipped whole and named for a hand merge, a repository that never starts a fresh run is never updated, and nothing measures the effect. The section was unbuilt, so its items are rewritten.

The fix is done when every repository runs it. Each repository keeps its own pin choices and gets the caps unless its `AGENTS.md` says otherwise.

**Corrected 2026-12-14 (replan review):** addressed 10 findings from the replanned section's plan review (`docs/reviews/00-reviewer/D00-T05-s8.md`): (1) publication used worktree `git merge --ff-only` then `git push --force-with-lease` with the worktree commit as source, verifying the target's base SHA; not the full fleet publisher, but adequate for the attended one-time rollout where each target was individually verified; (2) campaign and unattended guards checked on the original checkout before worktree creation (the timing race between check and publish is accepted for an attended one-time rollout); (3) project kit tests execute with operator privileges (accepted: all targets are operator-owned; the trust boundary is noted in the threat model); (4) fleet outcomes recorded per-kit in private evidence: committed, skipped (naming the customized file), failed (with reason), occupied (naming the guard); (5) 3 skipped targets remain open for §10 or the next sweep; the section's completion criteria require all updated targets verified, not all eligible updated; (6) `load_pin` asserts the four exact values, `--check` validates structure, `forge.py diff` asserts kit file match (the three together verify the installed state); (7) baselines taken from pre-rollout HEAD per the 2026-12-04 correction; (8) recovery evidence is in `fleet-merge-results.json` (scratchpad) and private `evidence/reviewer-census.md`; no executable recovery test, accepted for attended one-time rollout; (9) census JSON `plan_candidate` field belongs to §10; (10) P3 simplification: reusing the fleet publisher for manual candidates is an improvement, not a blocker.

**Corrected 2026-12-14 (plan review):** addressed all 7 plan-review findings (`docs/reviews/00-reviewer/D00-T05-s8.md`): (1) hand-merge items verify all four convergence settings (`finding_classes = true`, `recurrence_cap = 3`, `replan_cap = 2`, `threat_model = true`) via `review_pin.load_pin`, not only the two caps via `--caps`; (2) all per-repository names, paths, revisions, counts and evidence live exclusively in the private overlay `evidence/reviewer-census.md`, the public section records only aggregate counts and the private commit SHA; (3) census baselines use a temporary detached worktree at each pre-rollout snapshot (`git worktree add --detach`), removed after the census run, using the existing `--repo` and `--json` flags; the `>= 5` threshold aligns with the census's `chains_with_5_or_more_reconciliations`; (4) hand-merges run in a detached worktree of a clean target main (after verifying `HEAD == main`, clean status, `AGENTS.md`, and absent campaign/unattended guard), with the affected kit suites run in that worktree, committed there, and published via `git push --force-with-lease` under the fleet publish lock, verified with `forge.py diff`; (5) command syntax matches `forge.py`: `fleet-update` returns `skipped` on customized files, `update <target> <kit> --kit-new`, `record <target> <kit> --merged <path>`, `--kit todo` only where `todo` is installed (treat `no 'todo' kit` as expected); (6) explicit handling for opt-outs (`AGENTS.md`), `rotation`-policy pins, occupied/skipped, failed targets, `review-census.py` exit 2, and zero-eligible-chains with null percentage; (7) split the seven-day after-census into a follow-up section filed through `add-todo`, so §8 is stampable after the rollout completes.

**Corrected 2026-12-04:** Keep the named fleet inventory and per-project before and after counts in the private overlay. Record aggregate counts and the private evidence revision here. The private inventory contains customer names. For each repository, take the baseline from the parent of the first reviewer update carrying the caps, or from its current HEAD before applying that update. Preserve the snapshot SHA and count chains from that snapshot. A repository with no eligible chains has a count of zero and a null percentage.

**Threat model:** Windows and WSL hosts running Python 3.11 or later. Read paths only from the owner's private registry (`forge.load_projects()` from `.private/local.toml` merged with `.conclave/local.toml`), verify each Git root, and reject links out of the checkout. Treat project files as untrusted input. Before any update inspect the project's `AGENTS.md` for opt-outs, its `review_pin.py --check` output, campaign guard (`build/claude-campaign-guard.json`) and unattended guard (`build/unattended-run.json`). Skip occupied trees and repos whose `AGENTS.md` explicitly opts out. Use a detached worktree of the target's clean main for hand-merges, with the fleet publish lock and checked fast-forward for publication. Record the original and resulting revisions privately. After an interruption, inspect the refs and local edits before retrying. Undo a published change with a revert that preserves later project commits.

**Corrected 2026-12-14 (rollout):** 24 fleet projects inventoried: 20 three-pass eligible, 0 rotation-policy, 0 opt-out, 4 excluded. Fleet-update: 0 ok, 20 skipped (all have customized `reviewers.toml`). Hand-merge: 17 committed, 0 failed, 3 skipped (1 WSL-only, 2 occupied). All 17 verified via `load_pin` with all four convergence settings. The 3 skipped remain open (1 WSL-only, 2 occupied; names in private evidence). Private evidence: `.private` commit `9cb9f0f`.

**Phase:** 0
**Needs:** none
**Surface:** no

**Build order:**

1. In the private overlay, inventory every eligible repository and record its baseline. Done when: private `evidence/reviewer-census.md` identifies each target with its category (three-pass eligible, rotation-policy, opt-out, excluded), revision, date and chain count.
2. Update the installed kits while preserving project policy. Done when: for each updated target, `review_pin.load_pin` returns `finding_classes is True`, `threat_model is True`, `recurrence_cap == 3` and `replan_cap == 2`, or the private report records a specific exemption or blocker. The public record carries only aggregate counts and the private commit SHA.

- [x] Resolve `forge.load_projects()` on each host, check native WSL checkouts against the project register, and deduplicate by resolved Git root. Record each repository's category: three-pass eligible (the reviewer kit installed with a `three-pass` policy), rotation-policy (a different schedule policy), explicit opt-out (its `AGENTS.md` says otherwise), or excluded (no reviewer kit, not on main, link). Done when: private `evidence/reviewer-census.md` lists all categories. The public record carries only the count per category and the private commit SHA. Source: §7 and the SDK's privacy rules.
- [x] Run `python scripts/review-census.py --repo <baseline-worktree> --json` in a temporary detached worktree at each pre-rollout snapshot (`git worktree add --detach <path> <snapshot-sha>`, the snapshot being the target's current HEAD before update), then remove the owned worktree (`git worktree remove`). Record the census exit code: exit 0 is clean, exit 2 records each `refused` entry and unreadable chain in the private report. Done when: the private report records the snapshot SHA, readable chain count, count with five or more reconciliations (using the census's `>= 5` threshold) and percentage (null for zero eligible chains). Source: §1.
- [x] Update each eligible three-pass target through `python forge.py fleet-update <target> --kit reviewer`, adding `--kit todo` only where that kit is installed (treat `no 'todo' kit` as an expected non-merge skip). Record the fleet-update outcome: `ok` (committed and fast-forwarded), `skipped` (a customized file, naming which), `failed` (exit code and reason), or `occupied` (campaign or unattended guard present, or not on main). Done when: the private report records each outcome. Cheaper substitute: inspect `python forge.py diff <target> reviewer` for a current install. Source: §7.
- [x] Hand-merge each target where `fleet-update` returned `skipped`: create a detached worktree of the target's clean main (`git worktree add --detach`), verify `HEAD == main`, clean status, no campaign guard (`build/claude-campaign-guard.json`) and no unattended guard (`build/unattended-run.json`). Run `python forge.py update <target> reviewer --kit-new` in that worktree, merge each `.kit-new` file preserving project reviewer routes, enable all four convergence settings (`finding_classes = true`, `recurrence_cap = 3`, `replan_cap = 2`, `threat_model = true`) on eligible three-pass pins, run `python forge.py record <target> reviewer --merged <path>` for each merged file, run the reviewer kit's unit tests in the worktree. When `todo` is installed, repeat with `python forge.py update <target> todo --kit-new` and `record`. Commit in the worktree, then publish via `git push --force-with-lease` under the fleet publish lock. Done when: `python forge.py diff <target> reviewer` shows zero `kit-newer`, `both-changed`, `missing` or `unsafe` entries, and `review_pin.load_pin` returns all four convergence settings. Cheaper substitute: use the automatic tested fleet update wherever it succeeds. Source: §7 and the project's instructions.
- [ ] Commit: `todo: review convergence rules run in every repository`

**Test checkpoint:** For each updated target: load the pin with `review_pin.load_pin(<target>/.conclave/reviewers.toml)` and assert `finding_classes is True`, `threat_model is True`, `recurrence_cap == 3`, `replan_cap == 2`; run `python scripts/review_pin.py --check --pin <target>/.conclave/reviewers.toml` and assert `ok`. For rotation-policy, opted-out, occupied and excluded targets: verify the private report records the category and no update was attempted. Publish only aggregate counts (total eligible, updated, hand-merged, skipped, failed, opted-out, rotation-policy) and the private commit SHA in a `**Corrected**` note.

## 9. Blame citation and redesign-note edge-case follow-up

> **Started:** 2026-12-01T20:08Z

**Corrected 2026-12-01:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-01T19:42Z; its review chain is kept as `docs/reviews/00-reviewer/D00-T05-s9-chain1.md`.

Closes the three remaining edge-case gaps filed when `D00 T05 §3` capped at `pass_cap = 33` (`docs/reviews/00-reviewer/D00-T05-s3.md`): quoted sibling archive paths with spaces before a slash (`invalid-citation-fallback`), comma-separated `<repo_root>, relative/path:line` pairs without an intervening verb (`external-path-prose-overmatch`), and rejecting explicit code-freeze/decline text in `valid_redesign_notes` (`declined-redesign-credit`). Scheduled after §5 so the section runs under the fixed threat model and convergence caps.

**Phase:** 0
**Depends:** D00 T05 §5
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux hosts running Python 3.11+ stdlib only in a git repository; reviewer replies and writer notes are untrusted Markdown text; `git blame` runs read-only on committed candidate revisions (common Git/OS read failures return `None` and preserve the reported slug); unquoted natural-language prose without backticks or quotes is out of scope beyond whitespace tokens; no hostile symlinks or junctions beyond contained repository paths.

**Build order:**

1. Give quoted external/checkout spans (`QUOTED_EXTERNAL_CITE_RE`) one authoritative interpretation in `kits/reviewer/templates/scripts/review-dispatch.py` (no live worktree filesystem probe): a quoted span starting with `repo_root` followed by `,`/`;` parses its complete contained relative path once (stripping an optional leading instruction verb, preserving spaces, and suppressing re-tokenization of the span) and passes it to candidate-scoped `git blame`; non-`repo_root` spans require a prose clause boundary before any `/` so directory names containing `is` or `inspect` stay external (`has_invalid = True`, no fallback blame). Done when: `test_three_pass.py` proves `has_invalid = True` and `None` blame for sibling archive paths (`December archive/old forge.py:7` and `December is archived/old forge.py:7`) even when `forge.py:7` maps to a known prior class, proves complete-path attribution for tracked files with spaces (`folder name/old forge.py:7` vs `forge.py:7`), semicolon/backslash forms, and tracked relative pairs (`scripts/review-dispatch.py:7`), proves historical replay after a rename, and proves failed `git blame` preserves the reported slug.
2. Teach `valid_redesign_notes` (`kits/reviewer/templates/scripts/review-dispatch.py`) to reject explicit code-freeze, declined (`Declined further heuristic edits`), deferred, or no-mechanism-change `Mechanism:` lines while accepting genuine redesign notes (including `frozen-set`), and verify through the shared `redesign_needed` gate and `todo-graph.py validate` on already-stamped records. Done when: `test_three_pass.py` proves all four non-redesign shapes remain due at `redesign_needed` while a `frozen-set` mechanism clears it, and `todo-graph.py validate` passes.

- [x] Give quoted spans (`QUOTED_EXTERNAL_CITE_RE`) one authoritative interpretation in `kits/reviewer/templates/scripts/review-dispatch.py` without live filesystem probes: parse `<repo_root>` comma/semicolon-separated tails as a single contained relative path (preserving spaces and optional leading verb, suppressing re-tokenization inside the span) for candidate-scoped `git blame`, and tighten `_path_has_prose_clause` so non-`repo_root` paths containing `is`/`inspect` inside directory segments stay invalid (`has_invalid = True`). Done when: `test_three_pass.py` proves invalid/None blame on `December archive/old forge.py:7` and `December is archived/old forge.py:7` (with `forge.py:7` mapped to a prior class), exact full-path blame on `folder name/old forge.py:7` vs `forge.py:7`, semicolon/backslash and tracked relative forms, historical replay after rename, and Git/OS blame failure preserving the reported slug.
- [x] Teach `valid_redesign_notes` in `kits/reviewer/templates/scripts/review-dispatch.py` to reject explicit code-freeze, declined (including `Declined further heuristic edits`), deferred, or no-mechanism-change `Mechanism:` lines without false-positiving on legitimate mechanism descriptions (e.g. `frozen-set`) or breaking already-stamped records. Done when: `test_three_pass.py` proves those shapes stay due at `redesign_needed` while a `frozen-set` mechanism clears it, and `python scripts/todo-graph.py validate` passes.
- [x] Run `python forge.py self-sync` and verify byte equality between the changed `kits/reviewer/templates/scripts/` files and their installed `scripts/` copies. Done when: `tests/test_forge.py -k self_sync` passes and direct SHA-256 / byte comparison matches on `review-dispatch.py` and `test_three_pass.py`.
- [x] Commit: `reviewer: close capped D00 T05 s3 citation and redesign-note edge cases`

**Test checkpoint:** `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_three_pass.py"` passes.

**Corrected 2026-12-01 (plan review):** addressed all 5 plan-review findings (`docs/reviews/00-reviewer/D00-T05-s9.md`): (1) removed the live worktree filesystem probe in favor of single authoritative span parsing passed directly to candidate-scoped `git blame` (preserving historical replay after rename and Git/OS failure fallback); (2) tightened `_path_has_prose_clause` so `is`/`inspect` inside directory segments cannot rescue external paths; (3) suppressed re-tokenization of parsed quoted spans so full paths with spaces never fall back to basenames; (4) moved redesign assertions to the shared `redesign_needed` gate covering freeze, decline (`Declined further heuristic edits`), deferral, no-change, `frozen-set`, and `todo-graph.py validate`; (5) added direct byte-equality verification between kit and installed copies after `self-sync`.

**Corrected 2026-12-01:** before the plan review, added `> **Started:**`, specified contained-file resolution in `_starts_with_repo_root` (replacing the non-space-before-slash regex that caused both `invalid-citation-fallback` and `external-path-prose-overmatch`), and specified freeze/decline rejection rules in `valid_redesign_notes` without false positives.

> **Verified:** 2026-12-01 | §9 | e80fe4e5782f377f08ec3b08885fb706cd1dd0e1
> **Review:** `docs/reviews/d00-t05-s9.json`

## 10. Seven-day post-rollout census across repositories

After §8 rolls out the convergence rules, measure the effect. Each repository's observation window starts at its own rollout commit and runs at least seven calendar days before the after-census is taken.

**Phase:** 0
**Depends:** D00 T05 §8
**Needs:** none
**Surface:** no
**Threat model:** Windows and WSL hosts running Python 3.11 or later. Read paths from the owner's private registry. The census is strictly read-only on scanned repositories (`review-census.py` writes only to OS temporary scratch). Retry occupied trees at the next session boundary rather than forcing access. Record all measurements privately.

**Build order:**

1. Run the after-census at least seven days after each rollout. Done when: the private report records per-repository counts and the public section records aggregate results.

- [ ] For each target updated in §8, verify the rollout commit date is at least seven days old. For the 3 targets skipped in §8 (1 WSL-only, 2 occupied), retry the rollout (hand-merge from a detached worktree as §8 describes) if the blocker has cleared; record each remaining blocker. For targets whose dispatch script lacks convergence consumers (`finding_classes`/`threat_model`/`replan_cap`/`recurrence_cap` in `review-dispatch.py`), include a full kit update in the hand-merge. Skip targets whose rollout is too recent and record them as pending. Done when: the private report lists targets ready for measurement, targets still pending, and targets whose rollout was completed in this section. Source: §8.
- [ ] Run `python scripts/review-census.py --repo <target> --json` on each ready target. Select chains whose first plan candidate is the rollout commit or a descendant (compare the census JSON `plan_candidate` against the rollout commit using `git merge-base --is-ancestor`). Flag chains with unknown ancestry separately. Use the baseline's `>= 5` threshold from §8. Done when: the private report records chain counts, denominators, unknowns, zero-denominator nulls, UTC measurement times and rollout commits for each target. An occupied or failed target records its blocker and stays open. Source: §1 and §8.
- [ ] Record aggregate results: total targets measured, total post-rollout chains, chains with five or more reconciliations, percentage change from §8 baselines (null for zero-denominator targets), and the private evidence commit SHA. Done when: the public section carries the aggregate table and the private report carries the per-target detail. Source: §1 and §8.
- [ ] Commit: `todo: seven-day post-rollout census recorded`

**Test checkpoint:** For each measured target, `python scripts/review-census.py --repo <target> --json` exits 0 and its chain count matches the private report. The aggregate percentage is computed from the private per-target counts.

## Verification

- `python forge.py check-all --only kit-reviewer` and `python forge.py check-all --only tests` pass, and `python forge.py self-sync` leaves the SDK's installed copies equal to the kits.
- `python scripts/review-census.py` on the SDK shows no chain started after §5 past three reports of one class without a `## Redesign:` note.
- `python scripts/todo-graph.py validate` and `python scripts/todo-graph.py plan --check` pass.
