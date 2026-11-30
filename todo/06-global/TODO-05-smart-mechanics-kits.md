---
schema_version: 1
id: smart-mechanics-kits
domain: 06-global
status: draft
title: "TODO-05 -- Oliver Grant (the smart mechanics) in the kits"
---

# TODO-05 -- Oliver Grant (the smart mechanics) in the kits

> **Owner:** Oliver Grant (Head of Development, Rizonetech Cadence). The owner named the smart mechanics "Oliver Grant" on 2026-11-29 and made their rollout a standing order: once a use is proven it reaches every repository and moves from report-only to acting. The Cadence morning job `jobs/oliver_mechanics.py` (rizonetech/Cadence) reads this file's Implementation Order, Impossible OS's `.conclave/mechanics.json` and every kit-installed repository's record, and keeps an issue and a Heliograph job open for Oliver until the last repository acts. Keep the Implementation Order table's `§N` and `[x]` shape, which that job parses.

> **Goal:** Every project forge installs gets the smart-mechanics uses that Impossible OS proved first: a spiral detector and review prompt scoping in the reviewer kit, a duplicate-section check in the todo kit, and loop detection in the unattended kit's heartbeat. Each use is a deterministic script that asks the Conclave judge one narrow question, acts only after a replay on the project's own history passes, and keeps today's behaviour on any judge failure. The judge advises and never reviews.

> **Current state:** Measured 2026-11-28. The judge exists once, at `global/mechanics/judge.py` (request `{use, question, evidence, schema}`, exit 0, 1, 2 or 3, cache, spend ledger, subscription fallback; contract in `global/README.md`), and has one caller, the Antigravity design watch `plugins/agy/powertools/hooks/design_watch.py`. No kit calls it. `kits/reviewer/templates/scripts/review-dispatch.py` and `review-prompt.py` build and run passes with no notion of a repeated finding class or of rejected classes. `kits/todo/templates/scripts/todo-graph.py` validates structure but has no duplicate-section check. `kits/unattended/templates/scripts/unattended-run.py` `heartbeat` nudges an idle run but cannot tell a loop from a wait. `kits/base/templates/.conclave/local.example.toml` has `[paths]`, `[vault]`, `[alert]` and `[wordpress]`, and no judge path. The uses are specified for Impossible OS in Part 2 of the owner's handover `2026-11-28-smart-mechanics.md`, and the owner decided on 2026-11-28 that the kits port them only after Impossible OS's replays pass.

## Inputs

- The judge contract: `global/README.md` (Mechanics judge) and `global/mechanics/judge.py`.
- The rules that bind every use (handover Part 2): the judge advises and a script decides; it never writes a review receipt, counts toward `pass_cap` or ranks a reviewer's findings by merit; deterministic first; each use runs report-only until its replay passes.
- Impossible OS's proven implementations (its automation-hardening TODO, Part 2 section) are the source each port copies, with that repository's replay sets as the shape for each kit replay.
- `kits/reviewer/templates/scripts/review-dispatch.py`, `review-prompt.py`; `kits/todo/templates/scripts/todo-graph.py`; `kits/unattended/templates/scripts/unattended-run.py`; `kits/base/templates/.conclave/local.example.toml`.
- -> XREF: D00 T05 §2 -- the finding ledger §2 and §3 read their classes and rejected classes from
- -> XREF: D00 T05 §3 -- owns the deterministic `git blame` attribution; §2 keeps only the judge's class question

## Outcome

- A project's `.conclave/local.toml` `[mechanics] judge` names the judge, and every use is silent and unchanged when it is empty or the judge fails.
- `.conclave/mechanics.json` records, per use, whether its replay passed (with the replay's evidence), and a use acts only when it is recorded as passed; otherwise it logs what it would have done.
- The reviewer kit refuses a further `round` when a finding class repeats in lines the previous fix added, and prepends a scope paragraph to each pass prompt; the todo kit warns on a new section that duplicates an existing one; the heartbeat nudges a looping run and names the loop.

**Adjacency:** list=not-applicable (no records to find); document=not-applicable (no user-carried output); settings=applicable @ D06 T05 §1; reporting=not-applicable (the judge's spend ledger and --status already report); notifications=not-applicable (each use reports through its caller's existing output); permissions=not-applicable (no access control); audit=applicable @ D06 T05 §1; exchange=not-applicable (no import or export); reverse=applicable @ D06 T05 §1

**Adjacency rationale:** The one setting is the judge path, consumed by every use through the shared caller in §1. The audit trail is the judge's own ledger plus each use's report-only log, both written in §1's caller. The reverse of every use is switching it back to report-only in `.conclave/mechanics.json`, or emptying the judge path, which §1 owns. The park matcher from the handover is not ported: no kit owns parked questions with recorded answers (Impossible OS's `todo/answers.md` and `stale_parks.py` have no kit counterpart), so it waits for a kit that owns parks.

## Implementation Order

| Order | Section | Deliverable | Depends On | Status |
| ----- | ------- | ----------- | ---------- | ------ |
| 1 | §1 | Judge path setting and the shared report-only caller | -- | [ ] |
| 2 | §2 | Spiral detector in the reviewer kit's dispatcher | §1 | [ ] |
| 3 | §3 | Review prompt scoping in the reviewer kit | §1 | [ ] |
| 4 | §4 | Duplicate-section check in the todo kit | §1 | [ ] |
| 5 | §5 | Loop detection in the unattended heartbeat | §1 | [ ] |
| 6 | §6 | Rollout to every repository, report-only to acting | §2, §3, §4, §5 | [ ] |

## 1. Judge path setting and the shared report-only caller

Every use needs the same three things: where the judge is, whether this use may act yet, and a call that turns every failure into "no answer". This section builds them once in the base kit so the four uses stay small. It must not change any behaviour while the judge path is empty.

**Phase:** 10
**Needs:** third-party
**Surface:** no

**Build order:**

1. Add the setting and the caller in `kits/base/templates/scripts/mechanics.py`. Done when: `ask()` returns None for an empty path, a missing judge, an exit other than 0 or 3, or an answer that fails the schema, and returns the answer on exit 0 and 3.
2. Add the acting record `.conclave/mechanics.json` and its reader. Done when: a use not recorded as passed is report-only and logs its would-be action.

- [ ] Add `[mechanics] judge = ""` with its meaning and default to `kits/base/templates/.conclave/local.example.toml`. Done when: the example documents the key and an empty value means every use is off. Cheaper substitute: a hard-coded SDK path in a kit script.
- [ ] Write `ask(use, question, evidence, schema)` in `kits/base/templates/scripts/mechanics.py` that runs the judge by path with the request on stdin under a timeout that kills the process group (source: `global/mechanics/judge.py` contract). Done when: exit 0 and 3 return the answer, and exit 1, 2, a timeout or invalid JSON return None. Cheaper substitute: importing judge.py into the kit process.
- [ ] Write `may_act(use)` reading `.conclave/mechanics.json` (`{"uses": {"<use>": {"replay": "passed", "evidence": "<path or commit>", "at": "<date>"}}}`) with an atomic write helper for recording a replay. Done when: an unknown or failed use returns False and a recorded pass returns True. Cheaper substitute: an environment variable flag.
- [ ] Ship `scripts/mechanics.py` with every kit that hosts a use (reviewer, todo, unattended) through `forge.py`'s base shared-file list, the way `automations` and `wordpress` carry `.conclave/local_settings.py` (`forge.py` `_plan`). Done when: installing only `reviewer`, only `todo` or only `unattended` into an empty project installs `scripts/mechanics.py`, and a test proves it. Measured 2026-11-29: base is in 155 of 157 kit-installed repositories (`projects/jmr-online` and `D:/GitHub/Resolute` lack it). Cheaper substitute: relying on base being installed.
- [ ] Write `report_only(use, action)` appending one JSON line to the scratch folder's `mechanics-report.jsonl`. Done when: a report-only use leaves a line naming the use and what it would have done, and nothing else changes.
- [ ] Test `kits/base/templates/scripts/tests/test_mechanics.py` with a fake judge for every failure path and the acting record. Done when: the tests pass and fail when `ask()` returns a failed call's output.
- [ ] Commit: `base: add the shared smart-mechanics caller and judge setting`

**Test checkpoint:** `python -m unittest discover -s kits/base/templates/scripts/tests -p "test_mechanics.py"` passes.

## 2. Spiral detector in the reviewer kit's dispatcher

A repair chain spirals when a defect class keeps returning in the lines the previous fix added. The script finds where each new blocking finding lives with `git blame`; only a model can tell that two differently worded findings are one class. Port Impossible OS's proven detector into the reviewer kit's dispatcher.

**Corrected 2026-11-30:** the reviewer kit now owns convergence at the source (`D00 T05`): the ledger of classes (`D00 T05 §2`) and the `git blame` attribution with the forced redesign (`D00 T05 §3`) are built there. This section's first item reads that attribution instead of building its own, and the judge only matches a new slug to an existing class where the reviewer and blame did not.

**Phase:** 10
**Needs:** third-party
**Surface:** no

**Build order:**

1. Blame each blocking finding's cited lines on the candidate in `kits/reviewer/templates/scripts/review-dispatch.py`. Done when: a finding is marked as in-last-fix when its lines came from the section's previous fix commit.
2. Ask the judge which earlier finding class each new one repeats, and refuse the next `round` on a repeat in last-fix lines once the use may act. Done when: the refusal names the class, its occurrences and lines, and asks for a redesign pass.

- [ ] Parse each blocking finding's `Path:` lines and run `git blame --porcelain` on the candidate in `review-dispatch.py` (source: Impossible OS Part 2 use 1). Done when: findings carry the commit that added their lines. Cheaper substitute: a text diff of finding titles.
- [ ] Build the `spiral-detector` request from this pass's findings and the section's earlier findings in its findings file, excerpts only. Done when: a test asserts no request holds a whole file.
- [ ] Refuse the next `round` when a class repeats in last-fix lines and `may_act("spiral-detector")`, else `report_only`. Done when: the refusal message names class, occurrences and lines; the pass itself is still recorded as it is today. Cheaper substitute: lowering a finding's severity.
- [ ] Never write a review receipt, count toward `pass_cap` or reorder findings from a judge answer. Done when: a test diffs the findings file with and without the judge and finds only the refusal line.
- [ ] Add a replay over this repository's own review history in `kits/reviewer/templates/scripts/tests/test_spiral_replay.py`. Done when: it fires on a recorded repeated class and stays silent on a chain whose findings moved to new code.
- [ ] Commit: `reviewer: add the spiral detector to review-dispatch.py`

**Test checkpoint:** `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_spiral*.py"` passes.

## 3. Review prompt scoping in the reviewer kit

Passes repeat classes the writer already rejected with evidence. The judge writes a threat-model paragraph and a "rejected classes, do not re-raise without new evidence" list for the first prompt of each pass. It never removes a lens or narrows the files.

**Phase:** 10
**Needs:** third-party
**Surface:** no

**Build order:**

1. Collect the section text, its files and the findings the writer rejected under `## Writer note:` in `kits/reviewer/templates/scripts/review-prompt.py`. Done when: the collection is excerpts with sources.
2. Prepend the judge's scope block to the filled prompt once the use may act. Done when: the lenses and file list are byte-identical with and without the block.

- [ ] Read rejected findings and their evidence from the section's findings file in `review-prompt.py`. Done when: a test lists them from a fixture findings file.
- [ ] Ask `review-scope` for the threat-model paragraph and the rejected-class list, and prepend them under a marked heading when `may_act`, else `report_only`. Done when: the writer can still edit the block in the prompt file. Cheaper substitute: deleting lenses to save tokens.
- [ ] Test that the lens lines and files are unchanged in `kits/reviewer/templates/scripts/tests/test_review_scope.py`. Done when: the test fails if a lens line is removed.
- [ ] Commit: `reviewer: add review prompt scoping`

**Test checkpoint:** `python -m unittest discover -s kits/reviewer/templates/scripts/tests -p "test_review_scope.py"` passes.

## 4. Duplicate-section check in the todo kit

A near-duplicate section in a second domain gives work two owners. Before a commit adds a new `## N.` section, the todo kit asks the judge whether an existing section, stamped, deferred or in another domain, already covers it. A match is a warning naming the section, never a refusal.

**Phase:** 10
**Needs:** third-party
**Surface:** no

**Build order:**

1. Find newly added sections in the staged diff and the top 20 lexical candidates in `kits/todo/templates/scripts/todo-graph.py`. Done when: the candidates come from headings and leads only.
2. Ask `duplicate-section` and print a warning naming the covering section once the use may act. Done when: the commit is never refused by this check.

- [ ] Add a `dupe-check` subcommand to `todo-graph.py` listing staged new sections and their lexical candidates. Done when: a fixture tree prints the expected candidates.
- [ ] Ask the judge per new section and warn with the covering `DNN TNN §N` when `may_act`, else `report_only`. Done when: a judge failure prints nothing and exits 0. Cheaper substitute: refusing the commit on a match.
- [ ] Replay on this repository's history of moved or merged sections in `kits/todo/templates/scripts/tests/test_dupe_replay.py`. Done when: known duplicate pairs warn and unrelated sections do not.
- [ ] Commit: `todo: add the duplicate-section check`

**Test checkpoint:** `python -m unittest discover -s kits/todo/templates/scripts/tests -p "test_dupe*.py"` passes.

## 5. Loop detection in the unattended heartbeat

The heartbeat sees idle time but cannot tell a run repeating itself from one waiting on CI. When a session has been active for a long stretch without a commit, review receipt or todo change, the heartbeat asks the judge about the tail of its transcript. It never restarts or stops anything on a judge answer.

**Phase:** 10
**Needs:** third-party
**Surface:** no

**Build order:**

1. Detect the long active stretch with no commit, receipt or todo change in `kits/unattended/templates/scripts/unattended-run.py`. Done when: the stretch is computed from git and the receipts, not from the transcript.
2. Ask `loop-detect` about the transcript tail and nudge only a repeating session. Done when: working and waiting sessions get nothing.

- [ ] Compute the active-without-progress stretch in `heartbeat` from the last commit, receipt and todo change times. Done when: a test with fixed times reports the stretch.
- [ ] Take the bounded transcript tail and ask the judge whether the session is working, waiting or repeating, and which action repeats. Done when: the request holds only the tail excerpt.
- [ ] Nudge a repeating session with the named loop when `may_act`, else `report_only`; never stop, restart or kill on an answer. Done when: a test proves no process call follows any answer. Cheaper substitute: killing the session after a timeout.
- [ ] Replay a recorded looping run and an ordinary CI wait in `kits/unattended/templates/scripts/tests/test_loop_replay.py`. Done when: the loop is flagged and the wait is not.
- [ ] Commit: `unattended: add loop detection to the heartbeat`

**Test checkpoint:** `python -m unittest discover -s kits/unattended/templates/scripts/tests -p "test_loop*.py"` passes.

## 6. Rollout to every repository, report-only to acting

The standing order's last step. A use built in §2 to §5 is not done when the kit holds it: it is done when every repository with its host kit runs it acting. The Cadence `oliver_mechanics` job lists the repositories still owing each use.

**Phase:** 10
**Needs:** third-party
**Surface:** no

**Build order:**

1. Update the kits in every repository the job lists. Done when: each has `scripts/mechanics.py` and the use's updated host script.
2. Replay each use there and record the pass. Done when: the job reports no finding for two mornings running.

- [ ] Run `python forge.py update` for the kits in every repository the job lists, in that repository's own pipeline and under its own `AGENTS.md`. Done when: each listed repository has `scripts/mechanics.py` and the use's updated host script.
- [ ] Run each use's replay in each repository against its own history and record the pass in its `.conclave/mechanics.json` with the replay's evidence. Done when: `may_act(use)` returns True there. A repository whose history has no case for a use records the replay over the kit's fixture set and says so in `evidence`.
- [ ] Done when the `oliver_mechanics` job reports no finding for two mornings running; then close its issue with `cadence done`.
- [ ] Commit: `todo: the Oliver Grant mechanics act in every repository`

**Test checkpoint:** `cadence job oliver_mechanics` (in rizonetech/Cadence) prints `ok` with 0 findings.

## Verification

- With `[mechanics] judge` empty, every kit suite passes unchanged; with a fake judge, each use logs report-only lines until `.conclave/mechanics.json` records its replay, then acts.
- `python forge.py self-sync` leaves the SDK's installed copies equal to the kits, and `python forge.py check-all --only tests` passes.
- `python scripts/todo-graph.py validate` and `python scripts/todo-graph.py plan --check` pass.
