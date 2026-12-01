---
schema_version: 1
id: smart-mechanics-kits
domain: 06-global
status: draft
title: "TODO-05 -- Oliver Grant (the smart mechanics) in the kits"
---

# TODO-05 -- Oliver Grant (the smart mechanics) in the kits

> **Owner:** Oliver Grant (Head of Development, Rizonetech Cadence). The owner named the smart mechanics "Oliver Grant" on 2026-11-29 and made their rollout a standing order: once a use is proven it reaches every repository that asks for it and moves from report-only to acting. **Corrected 2026-11-30 (owner):** the mechanics are an optional kit, `mechanics`, installed only when a repository asks for it by name, never with the kits that host a use, because a judge call on every unattended run costs too much; "every repository" in the standing order now means every repository with the `mechanics` kit. The Cadence morning job `jobs/oliver_mechanics.py` (rizonetech/Cadence) reads this file's Implementation Order, Impossible OS's `.conclave/mechanics.json` and every kit-installed repository's record, and keeps an issue and a Heliograph job open for Oliver until the last repository acts. Keep the Implementation Order table's `§N` and `[x]` shape, which that job parses.

> **Goal:** Every project that asks for the optional `mechanics` kit gets the smart-mechanics uses that Impossible OS proved first, within a call and spend budget it sets: a spiral detector and review prompt scoping in the reviewer kit, a duplicate-section check in the todo kit, and loop detection in the unattended kit's heartbeat. Each use is a deterministic script that asks the Conclave judge one narrow question, acts only after a replay on the project's own history passes, and keeps today's behaviour on any judge failure, on a spent budget and wherever the kit is not installed. The judge advises and never reviews.

> **Current state:** Measured 2026-11-28. The judge exists once, at `global/mechanics/judge.py` (request `{use, question, evidence, schema}`, exit 0, 1, 2 or 3, cache, spend ledger, subscription fallback; contract in `global/README.md`), and has one caller, the Antigravity design watch `plugins/agy/powertools/hooks/design_watch.py`. No kit calls it. `kits/reviewer/templates/scripts/review-dispatch.py` and `review-prompt.py` build and run passes with no notion of a repeated finding class or of rejected classes. `kits/todo/templates/scripts/todo-graph.py` validates structure but has no duplicate-section check. `kits/unattended/templates/scripts/unattended-run.py` `heartbeat` nudges an idle run but cannot tell a loop from a wait. `kits/base/templates/.conclave/local.example.toml` has `[paths]`, `[vault]`, `[alert]` and `[wordpress]`, and no judge path. The uses are specified for Impossible OS in Part 2 of the owner's handover `2026-11-28-smart-mechanics.md`, and the owner decided on 2026-11-28 that the kits port them only after Impossible OS's replays pass. Cost, measured 2026-11-30 from the judge's own ledger (`~/.conclave/mechanics-calls.jsonl` and `mechanics-spend.json` on the WSL side): 1,005 calls from 2026-11-28 to 2026-11-30, 520 paid and 485 from the cache, $18.84 in all and $16.87 on 2026-11-29 alone, nearly all from Impossible OS on `claude-opus-5-5`; by use: `park-matcher` 358 calls ($9.75), `spiral-detector` 456 ($5.16), `review-scope` 74 ($2.06), `duplicate-section` 58 ($1.16), `design-detect` 43 ($0.63), `loop-detect` 13 ($0.07). The judge defaults to Opus 5.5 at medium effort (`global/mechanics/judge.py`) and, past $180 or on an exhausted key, falls back to `claude -p --model opus` on the owner's subscription, so a budget the caller does not set is spent there instead. The caller has no call cap, per day or per run, and forge has no optional-only kit: `BROUGHT_KITS` (`forge.py:219`) only adds kits. Three repositories touch the mechanics: this one (the judge and this plan), Cadence (`jobs/oliver_mechanics.py`, which today counts every kit-installed repository as owing each use) and Impossible OS (its own `scripts/mechanics.py`, seven uses recorded `passed` in `.conclave/mechanics.json`; its `todo/00-infrastructure/TODO-08-automation-hardening.md` had another session's uncommitted edits on 2026-11-30, so its share is filed here in §9).

## Inputs

- The judge contract: `global/README.md` (Mechanics judge) and `global/mechanics/judge.py`.
- The rules that bind every use (handover Part 2): the judge advises and a script decides; it never writes a review receipt, counts toward `pass_cap` or ranks a reviewer's findings by merit; deterministic first; each use runs report-only until its replay passes.
- Impossible OS's proven implementations (its automation-hardening TODO, Part 2 section) are the source each port copies, with that repository's replay sets as the shape for each kit replay.
- `forge.py` (`KIT_ORDER`, `BROUGHT_KITS`, `apply`): where the optional kit is registered and kept out of every bring rule.
- Cadence `jobs/oliver_mechanics.py` and Impossible OS `scripts/mechanics.py`, `.conclave/mechanics.json` and `docs/infrastructure/smart-mechanics.md`: the other two repositories this file changes, each in its own pipeline and under its own `AGENTS.md`.
- `kits/reviewer/templates/scripts/review-dispatch.py`, `review-prompt.py`; `kits/todo/templates/scripts/todo-graph.py`; `kits/unattended/templates/scripts/unattended-run.py`; `kits/base/templates/.conclave/local.example.toml`.
- -> XREF: D00 T05 §2 -- the finding ledger §2 and §3 read their classes and rejected classes from
- -> XREF: D00 T05 §3 -- owns the deterministic `git blame` attribution; §2 keeps only the judge's class question

## Outcome

- `python forge.py apply mechanics` is the only way a project gets the mechanics: no other kit brings it, and a host kit without it makes no judge call and behaves as today.
- A project's `.conclave/local.toml` `[mechanics] judge` names the judge, and every use is silent and unchanged when it is empty, when the judge fails or when the day's or the run's call budget is spent.
- The caller defaults to Sonnet, asks the judge only after a use's deterministic trigger fires, caps calls per day and per unattended run, never uses the subscription fallback unless the project allows it, and `python scripts/mechanics.py --spend` reports calls and dollars per use and day.
- Cadence's `oliver_mechanics` job tracks only repositories with the `mechanics` kit, and Impossible OS runs the kit's caller under the same budget.
- `.conclave/mechanics.json` records, per use, whether its replay passed (with the replay's evidence), and a use acts only when it is recorded as passed; otherwise it logs what it would have done.
- The reviewer kit refuses a further `round` when a finding class repeats in lines the previous fix added, and prepends a scope paragraph to each pass prompt; the todo kit warns on a new section that duplicates an existing one; the heartbeat nudges a looping run and names the loop.

**Adjacency:** list=not-applicable (no records to find); document=not-applicable (no user-carried output); settings=applicable @ D06 T05 §7; reporting=applicable @ D06 T05 §7; notifications=not-applicable (each use reports through its caller's existing output); permissions=not-applicable (no access control); audit=applicable @ D06 T05 §1; exchange=not-applicable (no import or export); reverse=applicable @ D06 T05 §1

**Adjacency rationale:** The settings are the judge path (§1) and the budget keys (`model`, `daily_calls`, `run_calls`, `max_evidence_chars`, `fallback`, §7), each consumed by the shared caller; installing the kit is itself the opt-in, and removing it (`forge.py remove mechanics`) is the full reverse. The report is `mechanics.py --spend` over the judge's ledger (§7). The audit trail is the judge's own ledger plus each use's report-only log, both written in §1's caller. The reverse of every use is switching it back to report-only in `.conclave/mechanics.json`, or emptying the judge path, which §1 owns. The park matcher from the handover is not ported: no kit owns parked questions with recorded answers (Impossible OS's `todo/answers.md` and `stale_parks.py` have no kit counterpart), so it waits for a kit that owns parks.

## Implementation Order

| Order | Section | Deliverable | Depends On | Status |
| ----- | ------- | ----------- | ---------- | ------ |
| 1 | §1 | Optional mechanics kit with the shared report-only caller | -- | [ ] |
| 2 | §2 | Spiral detector in the reviewer kit's dispatcher | §1, §7 | [ ] |
| 3 | §3 | Review prompt scoping in the reviewer kit | §1, §7 | [ ] |
| 4 | §4 | Duplicate-section check in the todo kit | §1, §7 | [ ] |
| 5 | §5 | Loop detection in the unattended heartbeat | §1, §7 | [ ] |
| 6 | §6 | Rollout to opted-in repositories, report-only to acting | §2, §3, §4, §5, §8, §9 | [ ] |
| 7 | §7 | Call and spend budget in the shared caller | §1 | [ ] |
| 8 | §8 | Cadence job tracks opted-in repositories only | §1 | [ ] |
| 9 | §9 | Impossible OS on the kit's caller and budget | §7 | [ ] |

## 1. Optional mechanics kit with the shared report-only caller

**Corrected 2026-11-30 (owner):** the caller was planned in the base kit and shipped with every kit that hosts a use; it is now its own kit, `mechanics`, installed only when asked for by name, because a judge call on every unattended run of every repository costs too much. The section was unbuilt, so its items are rewritten.

Every use needs the same three things: where the judge is, whether this use may act yet, and a call that turns every failure into "no answer". This section builds them once in a kit of their own, and gives the host kits one guarded import so a repository without the kit makes no judge call and behaves exactly as today.

**Phase:** 10
**Needs:** third-party
**Surface:** no

**Build order:**

1. Create `kits/mechanics` and register it in `forge.py`'s `KIT_ORDER`, outside every bring rule. Done when: `forge.py apply mechanics` installs it, and applying `reviewer`, `todo`, `unattended` or any other kit never does.
2. Write the caller and the acting record in `kits/mechanics/templates/scripts/mechanics.py`. Done when: `ask()` returns None for an empty path, a missing judge, an exit other than 0 or 3, or an answer that fails the schema, and a use not recorded as passed is report-only.
3. Give the host kits one guarded import. Done when: with the kit absent, no host script starts a judge process.

- [ ] Create `kits/mechanics/` with `README.md` and `templates/scripts/mechanics.py`, and add `mechanics` to `KIT_ORDER` in `forge.py` with no entry in `BROUGHT_KITS`. Done when: `python forge.py apply mechanics` into an empty project installs `scripts/mechanics.py` and `.conclave/kits.json` lists `mechanics`. Cheaper substitute: shipping `scripts/mechanics.py` in the base kit's shared files.
- [ ] Prove no other kit brings it in `tests/test_forge.py`. Done when: applying every other kit into an empty project leaves no `scripts/mechanics.py` and `.conclave/kits.json` without `mechanics`, and a test fails if `BROUGHT_KITS` gains it.
- [ ] Document `[mechanics] judge = ""` (and the budget keys §7 adds) in `kits/mechanics/README.md` and, as a commented block read only when the kit is installed, in `kits/base/templates/.conclave/local.example.toml`. Done when: both name the key, its default and that an empty value or an absent kit means every use is off. Cheaper substitute: a hard-coded SDK path in a kit script.
- [ ] Write `ask(use, question, evidence, schema)` in `kits/mechanics/templates/scripts/mechanics.py` that runs the judge by path with the request on stdin under a timeout that kills the process group (source: `global/mechanics/judge.py` contract; Impossible OS `scripts/mechanics.py`). Done when: exit 0 and 3 return the answer, and exit 1, 2, a timeout or invalid JSON return None. Cheaper substitute: importing judge.py into the kit process.
- [ ] Write `may_act(use)` reading `.conclave/mechanics.json` (`{"uses": {"<use>": {"replay": "passed", "evidence": "<path or commit>", "at": "<date>"}}}`) with an atomic write helper for recording a replay. Done when: an unknown or failed use returns False and a recorded pass returns True. Cheaper substitute: an environment variable flag.
- [ ] Write `report_only(use, action)` appending one JSON line to the scratch folder's `mechanics-report.jsonl`. Done when: a report-only use leaves a line naming the use and what it would have done, and nothing else changes.
- [ ] Add `optional_mechanics()` to each host kit's scripts (reviewer, todo, unattended) that imports `scripts/mechanics.py` when present and returns None otherwise. Done when: a test in each host kit's suite, run with the file absent, finds no subprocess started for a judge. Cheaper substitute: catching `ImportError` at every call site.
- [ ] Test `kits/mechanics/templates/scripts/tests/test_mechanics.py` with a fake judge for every failure path and the acting record, and add the kit's suite to `SUITES` in `forge.py`. Done when: `python forge.py check-all --only kit-mechanics` passes and fails when `ask()` returns a failed call's output.
- [ ] Commit: `mechanics: an optional kit with the shared smart-mechanics caller`

**Test checkpoint:** `python forge.py check-all --only kit-mechanics` and `python -m unittest tests.test_forge -k mechanics` pass.

## 2. Spiral detector in the reviewer kit's dispatcher

A repair chain spirals when a defect class keeps returning in the lines the previous fix added. The script finds where each new blocking finding lives with `git blame`; only a model can tell that two differently worded findings are one class. Port Impossible OS's proven detector into the reviewer kit's dispatcher.

**Corrected 2026-11-30:** the reviewer kit now owns convergence at the source (`D00 T05`): the ledger of classes (`D00 T05 §2`) and the `git blame` attribution with the forced redesign (`D00 T05 §3`) are built there. This section's first item reads that attribution instead of building its own, and the judge only matches a new slug to an existing class where the reviewer and blame did not.

**Phase:** 10
**Needs:** third-party
**Surface:** no

**Build order:**

1. Read `D00 T05 §3`'s blame attribution in `kits/reviewer/templates/scripts/review-dispatch.py`. Done when: the spiral detector consumes the existing blame-to-class mapping without re-implementing `git blame`.
2. Ask the judge which earlier finding class each new one repeats, and refuse the next `round` on a repeat in last-fix lines once the use may act. Done when: the refusal names the class, its occurrences and lines, and asks for a redesign pass.

- [ ] Consume `D00 T05 §3`'s blame attribution in `review-dispatch.py` for each blocking finding's cited lines (source: Impossible OS Part 2 use 1). Done when: the spiral detector reads the blamed repair commit/class from `D00 T05 §3` without a duplicate `git blame` pass. Cheaper substitute: a text diff of finding titles.
- [ ] Build the `spiral-detector` request from this pass's findings and the section's earlier findings in its findings file, excerpts only. Done when: a test asserts no request holds a whole file.
- [ ] Refuse the next `round` when a class repeats in last-fix lines and `may_act("spiral-detector")`, else `report_only`. Done when: the refusal message names class, occurrences and lines; the pass itself is still recorded as it is today. Cheaper substitute: lowering a finding's severity.
- [ ] Never write a review receipt, count toward `pass_cap` or reorder findings from a judge answer. Done when: a test diffs the findings file with and without the judge and finds only the refusal line.
- [ ] Add a replay over this repository's own review history in `kits/reviewer/templates/scripts/tests/test_spiral_replay.py`. Done when: it fires on a recorded repeated class and stays silent on a chain whose findings moved to new code.
- [ ] Call the judge from `review-dispatch.py` only through `optional_mechanics()` and only after this use's deterministic trigger has fired, never on every pass, tick or commit. Done when: a test with the `mechanics` kit absent finds no judge process, and a test with it present finds none while the trigger is false.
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
- [ ] Call the judge from `review-prompt.py` only through `optional_mechanics()` and only after this use's deterministic trigger has fired, never on every pass, tick or commit. Done when: a test with the `mechanics` kit absent finds no judge process, and a test with it present finds none while the trigger is false.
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
- [ ] Call the judge from `todo-graph.py` only through `optional_mechanics()` and only after this use's deterministic trigger has fired, never on every pass, tick or commit. Done when: a test with the `mechanics` kit absent finds no judge process, and a test with it present finds none while the trigger is false.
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
- [ ] Call the judge from `unattended-run.py` only through `optional_mechanics()` and only after this use's deterministic trigger has fired, never on every pass, tick or commit. Done when: a test with the `mechanics` kit absent finds no judge process, and a test with it present finds none while the trigger is false.
- [ ] Commit: `unattended: add loop detection to the heartbeat`

**Test checkpoint:** `python -m unittest discover -s kits/unattended/templates/scripts/tests -p "test_loop*.py"` passes.

## 6. Rollout to opted-in repositories, report-only to acting

**Corrected 2026-11-30 (owner):** the rollout reaches only repositories that ask for the `mechanics` kit, not every repository with a host kit. The section was unbuilt, so its items are rewritten.

**Corrected 2026-12-01 (owner):** the unattended kit's run start now updates a project's kits through `forge.py fleet-update`, so the update item covers only repositories that update has not reached and the files it names for a hand merge.

The standing order's last step. A use built in §2 to §5 is done when every repository that installed the `mechanics` kit runs it acting within its budget. The Cadence `oliver_mechanics` job (§8) lists the opted-in repositories still owing each use.

**Phase:** 10
**Needs:** third-party
**Surface:** no

**Build order:**

1. Close the gaps the run-start kit update leaves in every repository the job lists. Done when: each has the `mechanics` kit, its budget keys and the use's updated host script.
2. Replay each use there and record the pass. Done when: the job reports no finding for two mornings running.

- [ ] Update each repository whose `.conclave/kits.json` lists `mechanics` and that the unattended kit's run-start update has not reached (no unattended kit, or no fresh run since the use shipped) with one `python forge.py fleet-update <repo>...`, and hand-merge each file it names with `python forge.py update --kit-new` and `record --merged` under that repository's own `AGENTS.md`. Done when: each has the current `scripts/mechanics.py` and the use's updated host script, and no repository without the kit gained it.
- [ ] Set each opted-in repository's budget in its `.conclave/local.toml` `[mechanics]` from §7's defaults or its own choice. Done when: `python scripts/mechanics.py --spend` there prints its caps. Cheaper substitute: leaving the defaults unread.
- [ ] Run each use's replay in each opted-in repository against its own history, on the model its budget names, and record the pass in its `.conclave/mechanics.json` with the replay's evidence. Done when: `may_act(use)` returns True there. A repository whose history has no case for a use records the replay over the kit's fixture set and says so in `evidence`.
- [ ] Record each opted-in repository's spend for its first week acting from `mechanics.py --spend` in this section. Done when: this section holds calls and dollars per repository and use, and none passed its daily cap.
- [ ] Close the `oliver_mechanics` issue with `cadence done` once the job reports no finding for two mornings running. Done when: the issue is closed.
- [ ] Commit: `todo: the Oliver Grant mechanics act in every opted-in repository`

**Test checkpoint:** `cadence job oliver_mechanics` (in rizonetech/Cadence) prints `ok` with 0 findings.

## 7. Call and spend budget in the shared caller

Measured 2026-11-30: $16.87 in one day from one repository on Opus, with no cap per day or per run and a subscription fallback that keeps spending past the judge's $180 switch. The caller, not each use, owns the budget, so every use is cheap by default and a project raises a limit on purpose.

**Phase:** 10
**Needs:** third-party
**Surface:** no

**Build order:**

1. Add the budget keys and enforce them in `ask()` in `kits/mechanics/templates/scripts/mechanics.py`. Done when: a call past a cap returns None without starting the judge and leaves a `budget` report-only line.
2. Add `--spend`. Done when: it prints calls, cache hits and dollars per use and day from the judge's ledger, and the caps.

- [ ] Default the request's `model` to `claude-sonnet-5-5`, read from `[mechanics] model`, with a per-use override under `[mechanics.models]` (global rule 11: Sonnet is the base, Opus only where quality would suffer). Done when: a fake judge receives Sonnet by default and the override for the named use. Cheaper substitute: changing `DEFAULT_MODEL` in `global/mechanics/judge.py`, which Impossible OS's replays rest on.
- [ ] Enforce `[mechanics] daily_calls` (default 25) per repository per UTC day, counted from the caller's own atomic ledger in the scratch folder, cache hits not counted. Done when: the 26th paid call of a day returns None and logs `budget: daily`.
- [ ] Enforce `[mechanics] run_calls` (default 10) per unattended run, keyed by the run identifier the unattended kit exports. Done when: the 11th call of one run returns None, and a call outside a run counts only against the day.
- [ ] Cap evidence at `[mechanics] max_evidence_chars` (default 8000) before the request leaves. Done when: a larger request is cut to excerpts with sources and a test asserts the length.
- [ ] Pass `"fallback": false` unless `[mechanics] fallback = true`, and teach `global/mechanics/judge.py` to exit 1 instead of switching to the subscription when the request says so. Done when: a judge test with the switch set and `fallback: false` starts no `claude -p` process, and `global/README.md` documents the new key. Cheaper substitute: removing the fallback for every caller.
- [ ] Add `python scripts/mechanics.py --spend [--days N]` reading `~/.conclave/mechanics-calls.jsonl` filtered to this repository. Done when: a fixture ledger prints the expected per-use rows and totals.
- [ ] Re-run each use's replay on Sonnet before the default applies to a use that acts. Done when: each replay passes on Sonnet, or that use keeps an Opus override recorded with the replay that needed it.
- [ ] Commit: `mechanics: a call and spend budget in the shared caller`

**Test checkpoint:** `python forge.py check-all --only kit-mechanics` passes, and `python scripts/mechanics.py --spend` in a project with the kit prints its caps.

## 8. Cadence job tracks opted-in repositories only

Cadence's morning job keeps an issue and a Heliograph job open until every repository with a use's host kit acts. With the kit optional, it must count only repositories that installed `mechanics`, and it should show the spend it is driving.

**Phase:** 10
**Needs:** third-party
**Surface:** no

**Build order:**

1. Change stage 3 of `jobs/oliver_mechanics.py` (rizonetech/Cadence) to read `.conclave/kits.json` and count only repositories listing `mechanics`. Done when: a repository with the reviewer kit and no `mechanics` kit is not reported as owing a use.
2. Report spend. Done when: the job's output names the last day's calls and dollars per opted-in repository.

- [ ] Read `.conclave/kits.json` in `jobs/oliver_mechanics.py` and skip a repository without `mechanics`, in Cadence's own pipeline and under its `AGENTS.md`. Done when: a Cadence test with one opted-in and one host-only fixture repository reports only the first.
- [ ] Update the job's docstring and Cadence's `rules/team.md` mention of the standing order to "every repository with the `mechanics` kit". Done when: neither says "every repository" without the kit.
- [ ] Add the last day's spend per opted-in repository from the judge's ledger to the job's output, as a line, not a finding. Done when: a fixture ledger prints the expected line and the job still prints `ok` with no findings.
- [ ] Update `global/README.md` (Mechanics judge) in this repository to say the uses reach repositories that install the optional `mechanics` kit, within a budget. Done when: the paragraph names the kit and the budget.
- [ ] Commit: `oliver_mechanics: track repositories with the mechanics kit, report spend` (in Cadence) and `global: the mechanics are an optional kit` (here)

**Test checkpoint:** `cadence job oliver_mechanics` (in rizonetech/Cadence) runs, lists only opted-in repositories, and prints the spend line.

## 9. Impossible OS on the kit's caller and budget

Impossible OS proved the uses with its own `scripts/mechanics.py` and is where nearly all the spend comes from. It opts in by installing the kit, which replaces its local caller, and runs under the same budget. Filed here on 2026-11-30 because its own TODO-08 had another session's uncommitted edits; when its tree is free, it is mirrored there as a section of its own and this section points at it.

**Phase:** 10
**Needs:** third-party
**Surface:** no

**Build order:**

1. Install the `mechanics` kit in Impossible OS in its own pipeline. Done when: its `scripts/mechanics.py` is the kit's and its uses' imports still resolve.
2. Set its budget. Done when: `python scripts/mechanics.py --spend` there prints the caps, and a week of runs stays inside them.

- [ ] File this work in Impossible OS's own tree through its `add-todo` once `todo/00-infrastructure/TODO-08-automation-hardening.md` has no foreign uncommitted edits. Done when: its section exists and this section's lead cites it.
- [ ] Diff Impossible OS `scripts/mechanics.py` against the kit's and port anything it has that the kit lacks into `kits/mechanics` first (SDK first). Done when: the diff is empty apart from settings the kit reads from `local.toml`.
- [ ] Run `python forge.py apply mechanics` there under its `AGENTS.md`. Done when: `.conclave/kits.json` lists `mechanics` and its mechanics tests pass.
- [ ] Set `[mechanics]` `daily_calls`, `run_calls` and per-use `models` in its `.conclave/local.toml`, keeping Opus only for a use whose Sonnet replay failed. Done when: `mechanics.py --spend` prints them. Cheaper substitute: leaving every use on Opus.
- [ ] Update its `docs/infrastructure/smart-mechanics.md` to name the kit, the model and the budget. Done when: the page no longer says every call runs on Opus 5.5.
- [ ] Record a week of its spend from `mechanics.py --spend` in this section. Done when: the daily total stays under its cap and below the $16.87 of 2026-11-29.
- [ ] Commit: `mechanics: Impossible OS runs the kit's caller under a budget` (in Impossible OS)

**Test checkpoint:** `python scripts/mechanics.py --spend --days 7` in Impossible OS prints every day within `daily_calls`.

## Verification

- Without the `mechanics` kit, and with `[mechanics] judge` empty, every kit suite passes unchanged and starts no judge process; with a fake judge, each use logs report-only lines until `.conclave/mechanics.json` records its replay, then acts.
- `python forge.py self-sync` leaves the SDK's installed copies equal to the kits, and `python forge.py check-all --only tests` passes.
- `python scripts/todo-graph.py validate` and `python scripts/todo-graph.py plan --check` pass.
