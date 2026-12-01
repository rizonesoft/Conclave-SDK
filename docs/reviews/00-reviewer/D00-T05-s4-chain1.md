## Plan review: astra (`gpt-6.2-astra` via `codex`)

- Writer: agy
- Run: 2026-12-01T12:01:43Z
- Candidate: 2eacecfa5683e7153d26ffc02f9fd03473a108eb
- Effort: medium
- Lenses: plan, simplest
- Lines: 19
- Digest: bd334ff03fefd35b

1. **P1.** A later commit can silently narrow the model that governs a review chain (§4, lines 188, 201, 204). Path: a writer changes the TODO during a repair, then generates the reconciliation prompt at the repaired SHA. A defect covered at plan review can now be filed as P3. Evidence: traced `kits/reviewer/templates/scripts/review-prompt.py:6` uses the repaired candidate, while `kits/reviewer/templates/scripts/review-dispatch.py:4042` already retrieves the chain’s plan candidate. Specify how the accepted model is recorded or recovered, including a widening requested by plan review. Test a chain with different text at plan and repair, a permitted replan, and a direct `--prompt` invocation that omits or contradicts the accepted model. Restrict `--threat-model` overrides to standalone reviews or require an exact match on a section review.

2. **P1.** The proposed model can excuse its own omissions (§4, lines 197, 202, 203). Path: a plan omits a supported platform or ordinary disk failure. The plan reviewer identifies the omission, but the new rubric also tells that reviewer to grade an excluded condition P3. The writer can then file the omission and proceed. Evidence: traced `kits/reviewer/templates/scripts/review_pin.py:1048` applies the rubric to every pass, and `kits/todo/templates/.claude/skills/process-todo-section/SKILL.md:97` requires correcting P1/P2 plan gaps while allowing P3 filing. Grade the adequacy of the proposed model against the governing contract before applying its exclusions. Test an incomplete but nonblank model and a model that attempts to exclude external hostile input.

3. **P2.** The defect round receives the grading rule without the model, and its writer has no filing instruction for that case (§4, lines 198, 203, 204). Path: the regular round reports a genuine defect that requires an excluded environment. The writer is told to fix every real finding. Evidence: traced `kits/todo/templates/.claude/skills/review-todo-section/SKILL.md:62` uses `review-round-prompt.md`, omitted from line 204, and line 69 directs the writer to fix verified findings. Supply the accepted model on the round, tell the writer how to file an out-of-model finding, and test a mixed round where an in-model finding remains actionable and the other receives a resolving filing.

4. **P2.** The change activates in other repositories before the SDK proof (§4, lines 200, 201, 203). Path: a project installs the reviewer kit with its existing pin and submits an existing section without a model. Its next plan review is refused. Evidence: traced `todo/00-reviewer/TODO-05-review-convergence.md:11` requires SDK-only activation through §6, but line 201 conditions refusal only on a section record and line 203 changes the shared rubric. Line 278 also identifies automatic kit updates at run start. Define activation under the section’s pinned policy, including the behavior of chains already underway. Test the same model-free section under the existing kit default and the enabled SDK policy. Leave the shipped template default to §7, which already owns it at line 270.

5. **P2.** The stub replay can pass with grading and filing disconnected (§4, lines 198, 203). Path: the reviewer receives no usable model or exception, but the stub returns the expected P3 and a `Filed:` string anyway. Evidence: traced `kits/reviewer/templates/scripts/tests/test_three_pass.py:172` supplies the fake reviewer’s reply, and `kits/todo/templates/.claude/skills/review-todo-section/SKILL.md:92` requires a writer-created section and filing under the returned review. Assert the model, rule and hostile-input exception in the dispatched prompt. Separately exercise the real filing and stamp decision with a resolving destination, a missing destination and a blocking P2. Leave evidence that a reviewer actually regrades a finding to the replay already owned by §6.

6. **P2.** The refusal tests do not distinguish a working candidate lookup from unconditional refusal (§4, lines 200–204). Path: a valid committed section has an unstaged edit, or only the working copy has the required field. Evidence: traced `kits/reviewer/templates/scripts/tests/test_three_pass.py:140` builds the common fixture from a pin alone, and `kits/reviewer/templates/scripts/review-prompt.py:98` already distinguishes a unique field from blank or duplicate fields. Give enabled positive fixtures a committed model. Test both directions of working-tree disagreement, missing/blank/duplicate fields on the target section, a valid field on a sibling, and successful dispatch of the valid candidate. Specify and test the outcome for `--ref` without the graph helper and for standalone reviews with and without an explicit model. The authoring check should verify all four required parts on each template section, not merely find the field somewhere in the file.

7. **P3.** The checkpoint omits its named synchronization checks (§4, lines 205, 208). The `-k skill -k markdown_table` selection does not select `tests/test_forge.py:458`, `test_self_sync_refreshes_only_the_sdks_own_installed_copy`, and does not run `skill-copies --check`. Name both checks in the checkpoint. For the simplest implementation, reuse the committed-section reader and unique-field parser at `kits/reviewer/templates/scripts/review-prompt.py:196` and `:98` through one shared lookup for filling and dispatch.

LENS plan: findings  
LENS simplest: findings  
HIGHEST: P1  
PLAN: gaps  
OVERALL: needs-attention

- Planned: gap 1 (accepted threat model locked from round across completion/reconciliation, direct `--prompt` injection, `--threat-model` restriction) in 468a2faf
- Planned: gap 2 (plan-review adequacy-first grading in `THREAT_MODEL_RUBRIC` and `plan-review-prompt.md`) in 468a2faf
- Planned: gap 3 (threat model on `review-round-prompt.md` and out-of-model P3 filing rule in `review-todo-section/SKILL.md`) in 468a2faf
- Planned: gap 4 (opt-in `threat_model = true` pin activation, SDK `.conclave/reviewers.toml` only, template pin left to §7) in 468a2faf
- Planned: gap 5 (prompt content assertions in `test_three_pass.py` plus real `stamp` filing/blocking tests in `tests/test_todo_graph.py`) in 468a2faf
- Planned: gap 6 (committed vs working-tree disagreement, sibling, standalone, no-graph-helper, and per-section template tests) in 468a2faf
- Planned: gap 7 (`skill-copies --check` and `self_sync` in checkpoint, shared committed-section lookup in `review_layout.py`) in 468a2faf

## Round 1: astra (`gpt-6.2-astra` via `codex`)

- Writer: agy
- Run: 2026-12-01T12:26:11Z
- Candidate: 468a2fafa6e8add8a1887e8cbd15e03b01cbbe66
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 26
- Digest: d1cb28287907d317

### adversarial: needs-attention

1. **P1.** The plan makes the first round a point where the writer can narrow the threat model. `todo/00-reviewer/TODO-05-review-convergence.md:202` tells the dispatcher to accept the round candidate’s model and compare later candidates against that value. **Path:** A plan covers Windows and Linux. During implementation, the writer drops Windows from the TODO before requesting the round. **Evidence:** Traced the specified sequence at line 202. The round accepts “Linux,” and completion sees the same “Linux” value. Both checks pass, so a real Windows defect can be graded P3 and filed. The same line requires a narrowing-refusal test that this sequence would fail. A changed model needs plan-review acceptance before it can govern the round.

### integration: needs-attention

2. **P1.** The committed candidate rejects the advertised opt-in. **Path:** An adopter sets `threat_model = true` in the three-pass schedule and requests a review. **Evidence:** Traced `kits/reviewer/templates/scripts/review_pin.py:439` and `:539` at `468a2faf`. The allowed keys omit `threat_model`, and validation rejects any key outside that set. With the key omitted, `kits/reviewer/templates/scripts/review-dispatch.py:580` still appends the fixed rubric from `review_pin.py:1048`, which contains no out-of-model grading rule. The named commit changes three Markdown files. The implementation visible in the index is outside that commit.

### source-defect: approve

### consistency: approve

### quality: needs-attention

3. **P2.** The required threat-model stamp test selection can pass without running a test. **Path:** A maintainer runs the checkpoint at `todo/00-reviewer/TODO-05-review-convergence.md:209` against the named commit. **Evidence:** Ran `git grep -n -i threat_model 468a2fa -- tests/test_todo_graph.py` over the committed test source and found no match. The checkpoint selects `-k threat_model`, so it exercises none of the filing, unresolved-destination, or blocking cases required at line 205. Running against the staged tests would verify a different candidate.

### optimization: approve

LENS adversarial: findings  
LENS integration: findings  
LENS source-defect: clean  
LENS consistency: clean  
LENS quality: findings  
LENS optimization: clean  
HIGHEST: P1  
OVERALL: needs-attention

## Completion review: astra (`gpt-6.2-astra` via `codex`)

- Writer: agy
- Run: 2026-12-01T12:32:27Z
- Candidate: 98af1c88b5ea1aa49fab783a4b2e17c87ce5f106
- Effort: low
- Lenses: plan-delivery, record
- Lines: 43
- Digest: c46443a3f26eb8e5

## Part 1. Completeness

1. **Missing-in-scope.** Opt-in is incomplete. The dispatcher reads the SDK setting and leaves the kit pin disabled, but prompt generation still tells a reviewer to grade an absent threat model on a default-pin plan. It also rejects a blank or duplicate field before consulting the pin. See gap 1.
2. **Present.** The dispatcher checks the committed section before launching the reviewer, rejects a missing, blank, duplicated or sibling-only model, and compares later candidates with the plan candidate. The tests cover disagreement in both directions between the checkout and the commit. `scripts/review-dispatch.py:2199`, `scripts/review-dispatch.py:2229`, `scripts/tests/test_three_pass.py:2445`, `scripts/tests/test_three_pass.py:2466`.
3. **Missing-in-scope.** A direct `--prompt` plan review can assess a different model from the one subsequently treated as accepted. The later-pass protection does not cover the pass that establishes acceptance. See gap 2.
4. **Missing-in-scope.** The four prompt kinds and standalone option have tests, but the prompt generator can silently substitute the current candidate when it cannot read the named findings file. See gap 3. `scripts/tests/test_review_prompt.py:880`, `scripts/tests/test_review_prompt.py:889`.
5. **Missing-in-scope.** Field parsing is shared, but the two callers still have separate implementations for reading the committed section body. See gap 4.
6. **Present.** The rubric covers plan adequacy, later P3 grading and the hostile-input exception. The agent and template checks cover authoring and filing. The stamp test exercises a resolving P3 destination, an unresolved destination, a blocking P2 and a mixed round. `scripts/review_pin.py:1053`, `tests/test_forge.py:1091`, `tests/test_forge.py:1119`, `tests/test_forge.py:1129`, `tests/test_todo_graph.py:4628`.
7. **Missing-in-scope.** The widening test proves that a fresh chain accepts the new model. It substitutes a file rename for the user’s `replan` command. See gap 5.
8. **Missing-in-scope.** The committed defect-round receipt names the pre-implementation revision. The implementation checklist is ticked, but that receipt cannot establish defect review of the delivered feature. See gap 6. I inspected committed source and receipts without running write-producing tests.

## Part 2. Excellence

The comparison is a reviewer reading the TODO at the plan receipt’s exact Git revision with `git show`. That gives the reviewer the original text independently of the working tree. It also makes an unreadable receipt visible to the person trying to locate the revision.

1. **In-scope.** Direct plan dispatch falls short of that baseline when the supplied prompt contradicts the commit. Target: one committed model identified as authoritative on every enabled plan dispatch, including direct prompts. Gap 2.
2. **In-scope.** Prompt generation hides a failed receipt read that a manual reviewer would have to resolve. Target: zero successful later-pass prompts using a substitute model after a read failure on an explicitly supplied findings file. Gap 3.

## Gap list

1. **P2.** Default-pin projects receive threat-model requirements before opting in. `missing-in-scope`  
   Class: threat-model-opt-in  
   Path: A project updates the kit while retaining its existing pin, then generates a plan prompt for a model-free section or one with an unfilled field. Evidence: traced `docs/plan-review-prompt.md:21`, which unconditionally requests acceptance or a P1/P2 gap, and `scripts/review-prompt.py:430`, which rejects blank or duplicate fields before the pin check at line 442. Test the generated plan for a default-pin project, including its grading instructions.
2. **P1.** Direct plan dispatch can record acceptance against a model the reviewer never saw. `missing-in-scope`, `in-scope`  
   Class: plan-prompt-model-binding  
   Path: A writer supplies a saved plan prompt that describes Linux only, while the committed section covers Windows and Linux. Evidence: traced `scripts/review-dispatch.py:2229`, which reads the committed model and returns `None` for `plan`, and `scripts/review-dispatch.py:578`, which appends authoritative text only on later passes. Those passes then recover the Windows-and-Linux text from the recorded plan SHA. Bind the plan prompt to the committed model and test the actual reviewer input.
3. **P2.** An unreadable findings file silently changes the model used to generate a prompt. `missing-in-scope`, `in-scope`  
   Class: accepted-model-read-fallback  
   Path: A writer generates a reconciliation prompt while a sharing violation or permission error prevents reading the explicitly named findings file. Evidence: traced `scripts/review-prompt.py:385`, which converts a read error to `None`, and `scripts/review-prompt.py:419`, which consequently retains the repair candidate as the lookup SHA. Refuse with the failing path and preserve the distinction between a new chain and an unreadable existing one.
4. **P3.** The committed-section body reader remains duplicated. `missing-in-scope`  
   Class: committed-section-reader  
   `scripts/review-prompt.py:229` still implements its own candidate and path reads, while dispatch uses the reader at `scripts/review_layout.py:140`. The checked item calls for one shared reader. Preserve the prompt command’s repository-discovery checks and share the committed-body lookup.
5. **P2.** The required widening regression bypasses the public replan operation. `missing-in-scope`  
   Class: replan-command-proof  
   Path: A writer follows the dispatcher’s recovery instruction after a legitimate scope change. Evidence: traced `scripts/review-dispatch.py:2240` and `scripts/tests/test_three_pass.py:2505`. The test manually renames the findings file, so it can pass if the actual command refuses or archives the wrong record. Exercise the command and verify the widened model reaches the next round.
6. **P2.** The defect-round receipt predates the implementation it is meant to review. `missing-in-scope`  
   Class: reviewed-candidate-mismatch  
   Path: A maintainer relies on the recorded round when deciding whether the section is ready to stamp. Evidence: ran `git show --stat --oneline 98af1c88` and `git log -3`. The feature and its tests land in `98af1c88`, while `docs/reviews/00-reviewer/D00-T05-s4.md:43` names its parent `468a2faf`. The reviewer explicitly records the absent implementation at line 55. Preserve that receipt and obtain defect-round evidence against the built revision.

LENS plan-delivery: findings  
LENS record: findings  
HIGHEST: P1  
COMPLETION: gaps
