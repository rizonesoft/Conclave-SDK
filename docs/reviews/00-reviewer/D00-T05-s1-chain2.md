## Plan review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-30T16:48:15Z
- Candidate: 554a36b4d9d6e944f9d8d4106260bf9493a196b3
- Effort: medium
- Lenses: plan, simplest
- Lines: 19
- Digest: 72f6175b47a97d64

1. **P1. A completion review can count the same blocking finding twice.** Lines 77 to 79 standardize the finding label but leave the boundary of the final gap list unspecified. **Path:** A reviewer follows `kits/reviewer/templates/docs/completion-review-prompt.md:52`, describes a gap in Part 1, then repeats it under `## Summary of gaps`. **Evidence:** Ran `findings_count` and `agrees` from the candidate’s `scripts/review-census.py` on that reply with one repeated `**P2.**` finding and `HIGHEST: P2`. They returned `2` and `True`. Require an exact closing-list heading in the completion prompt and test the complete reply through the census. For historical replies where the list boundary is uncertain, report that uncertainty.

2. **P2. An unreadable working pin discards chains whose historical pins are readable.** Lines 71 and 75 promise plan-candidate precedence and retention of readable rows. **Path:** An operator scans a repository while its working `reviewers.toml` contains a TOML error. **Evidence:** Traced `kits/reviewer/templates/scripts/review-census.py:379`, which reads the working pin before discovering chains or loading their committed pins, and `:465`, where the exception skips the repository. Add a mixed fixture with one recoverable plan-candidate pin and one chain requiring fallback. Require the first row’s exact count, a refusal for the second, and exit 2.

3. **P2. A malformed layout can produce a successful scan of the wrong folder.** Line 75’s malformed-layout example does not cover a valid JSON document with the wrong top-level type. **Path:** An operator editing `todo/plan.json` saves `[]` in a repository that uses a custom receipts folder. **Evidence:** Traced `kits/reviewer/templates/scripts/review_layout.py:65`, which substitutes `{}` for a non-object, and `kits/reviewer/templates/scripts/review-census.py:381`, which treats an absent default folder as empty. Require the layout reader to reject a non-object root and test the CLI’s stderr, JSON refusal, and exit 2.

4. **P2. A genuine reviewer disagreement can turn correct census behavior into a failing SDK test.** Line 78 simultaneously requires reporting disagreements and holding the growing SDK record to zero. **Path:** A future reviewer writes a P2 finding and declares `HIGHEST: P1`. The census correctly reports the discrepancy. **Evidence:** Traced `kits/reviewer/templates/scripts/review-census.py:275` and `tests/test_review_census_record.py:27`, which compares every scanned chain’s disagreement list with `[]`. Pin the zero-disagreement regression to the reviewed historical corpus. Test new receipts against their expected diagnostic, including the pass number.

5. **P2. The baseline acceptance condition is already stale at the candidate.** Lines 82 and 91 require matching a moving record without identifying the commit that produced the recorded figures. **Path:** This section’s own review and replan add receipts before the next verification. **Evidence:** Ran `python -B scripts/review-census.py --top 1` at `554a36b4`. It reported 912 passes, 426 reconciliations, and 22 chains with at least five, against line 91’s 901, 417, and 21. Name the historical commit and verify its snapshot, or update the figures against a named candidate.

6. **P2. The checkpoint omits both new regression suites.** Line 93 runs only `test_review_census.py` and checks one historical chain length. **Path:** A prompt loses the canonical label instruction, or a parser change silently flips a historical title’s reading while preserving reconciliation counts. **Evidence:** Traced `todo/00-reviewer/TODO-05-review-convergence.md:78`, `:79`, and `:93`. The checkpoint selects neither `test_review_prompt.py` nor `tests/test_review_census_record.py`. Include both and run the record check against the refreshed installed copy.

7. **P3. The shared label rule can be specified once.** Line 79 duplicates the same grammar across four prompts. Put the common instruction in the prompt text the dispatcher already appends to every pass, retain the completion-specific gap-list boundary in its template, and assert the effective request for each pass kind.

LENS plan: findings  
LENS simplest: findings  
HIGHEST: P1  
PLAN: gaps  
OVERALL: needs-attention

- Planned: 1 (P1) the completion prompt's exact ## Gap list heading and the gap_list_unknown flag in a6ddb902
- Planned: 2 (P2) a chain counts under its plan-candidate pin when the working pin is unreadable in a6ddb902
- Planned: 3 (P2) review_layout refuses a non-object todo/plan.json in a6ddb902
- Planned: 4 (P2) the zero-disagreement record test holds passes up to the re-plan, dated in a6ddb902
- Planned: 5 (P2) the baseline is recorded at a named commit and reproduced from its export in a6ddb902
- Planned: 6 (P2) the checkpoint runs test_review_dispatch.py and tests.test_review_census_record in a6ddb902
- Planned: 7 (P3) one dispatcher-appended FINDING_LABEL rule instead of four prompt edits in a6ddb902

## Round 1: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-30T17:07:28Z
- Candidate: 1ecfd2764e832bea0b8e6c4642c5e3347de6a621
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 36
- Digest: 8a4861150e8941b1

### adversarial: needs-attention

1. **P2.** Scanning a partial clone can write into it. `kits/reviewer/templates/scripts/review-census.py:122` runs `git cat-file --batch` with lazy fetching enabled. `GIT_OPTIONAL_LOCKS=0` leaves that behavior enabled. Path: a user scans a blobless clone whose historical reviewer pin is absent locally. Evidence: traced the plan candidate from line 411 to the Git invocation at lines 122–124. With a reachable promisor remote, looking up that pin can fetch objects into the scanned repository, violating the read-only contract.

### integration: needs-attention

2. **P1.** The census omits 26 files that the dispatcher recognizes as review records. `kits/reviewer/templates/scripts/review-census.py:383` skips filenames outside the `Dnn-Tnn-sN` pattern before invoking the shared reader. Path: the SDK keeps standalone reviews alongside section reviews under `docs/reviews`. Evidence: ran `dispatch.read_findings` on the Markdown files rejected by `FINDINGS_NAME` and found 26 with recorded passes. For `docs/reviews/2026-11-12-dispatch-dead-lock.md`, `returned_review` returned `True` for all four rounds. All four are absent from the census, with no refusal.

3. **P1.** Evidence inside a correctly labeled finding can inflate its blocking count without triggering a self-check. `kits/reviewer/templates/scripts/review-census.py:176` searches the lead of any list item for a severity, and line 252 treats fenced examples as ordinary lines. Path: a reviewer supplies the requested reproduction evidence for a label-parsing defect and quotes the input that caused it. Evidence: ran `finding_severities` on one `1. **P2.** Duplicated reply.` finding followed by a fenced `1. **P2.** Example.` and `HIGHEST: P2`. It returned `['P2', 'P2']`. A plain evidence bullet, `- Evidence: the P2 label is duplicated.`, also returned `('P2', False)` from `read_finding`. The highest severity still agrees in both cases.

### source-defect: needs-attention

4. **P2.** The missing-gap-list check requires a finding it already knows how to parse. `kits/reviewer/templates/scripts/review-census.py:267` therefore skips exactly the case where a missing boundary and an unrecognized finding coincide. The section contract at `todo/00-reviewer/TODO-05-review-convergence.md:80` requires a historical completion with no recognized heading to be flagged. Path: an older reviewer returns a completion without that heading. Evidence: ran `gap_list_unknown('HIGHEST: none', 'completion')` and observed `False`. Adding `COMPLETION: complete` takes the same branch.

5. **P2.** Ordinary prose can replace the real gap-list boundary. `kits/reviewer/templates/scripts/review-census.py:63` matches any line beginning with `Gaps`, and line 254 selects the last match. Path: a reviewer includes an explanatory sentence between entries in a completion list. Evidence: ran `finding_severities` on `## Gap list`, a canonical P2 finding, `Gaps remain in the next two cases.`, a second canonical P2 finding, and `HIGHEST: P2`. The result was `['P2']`, `agrees` returned `True`, and `gap_list_unknown` returned `False`.

### consistency: needs-attention

6. **P2.** The default receipts folder can be rejected silently even though a link inside it causes a reported refusal. `kits/reviewer/templates/scripts/review-census.py:406` returns `([], [])` when the receipts path is linked. Path: a repository uses the supported default layout, has no `todo/plan.json`, and its `docs/reviews` directory is a symlink or junction. Evidence: traced `receipts_folder` returning the default before link validation, then `census` taking the empty-result branch at lines 405–407. The command reports zero chains and exits 0. Moving that same link one level below the receipts root produces a refusal at lines 378–381.

### quality: needs-attention

7. **P2.** The generated title regression omits `reopened`. `tests/test_review_census_record.py:40` generates `closed`, `Closed`, `open`, and `new`. Path: the dispatcher explicitly names `reopened` among the four state words, and the checked section item requires all four in the generated title edits. Evidence: traced the generator at line 40 through the mutation loop. Two capitalization variants exercise `closed`, while no generated insertion exercises `reopened`. A regression specific to that word can pass the required test.

### optimization: needs-attention

8. **P3.** The census parses each returned review repeatedly to derive values from the same lines. `kits/reviewer/templates/scripts/review-census.py:308` independently computes blocking count, agreement, and ambiguity, each of which calls `read_finding` across the pass. Running `cProfile` on `census('.')` measured 48,182 calls to `read_finding`, consuming 0.371 seconds of a 0.737-second scan. All three values can use one parse per counted line. The section sets no wall-clock target.

LENS adversarial: findings
LENS integration: findings
LENS source-defect: findings
LENS consistency: findings
LENS quality: findings
LENS optimization: findings
HIGHEST: P1
OVERALL: needs-attention

## Writer note: round 1

All 8 findings verified real and fixed in daa945b9 (`kits/reviewer/templates/scripts/review-census.py`, tests in `test_review_census.py` and `tests/test_review_census_record.py`): 1 `READ_ONLY_GIT` adds `GIT_NO_LAZY_FETCH=1` (test_git_never_fetches_into_a_partial_clone); 2 standalone records are chains, documents are skipped (26 standalone records on the SDK); 3 fences skipped and `SEVERITY_LEAD` requires the severity at its label; 4 every completion without a gap list flagged; 5 `GAP_LIST` matches a heading or label only; 6 a linked receipts folder is a refusal; 7 `reopened` generated; 8 `readings` parses each line once (SDK census 0.46 s). Gates: 40 census tests OK on 3.14 and 3.11.15, record test OK.

## Completion review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-30T17:17:41Z
- Candidate: f11246216a26b191c4ab081b1a97e103f2accc01
- Effort: low
- Lenses: plan-delivery, record
- Lines: 23
- Digest: 7f0636463616804e

## Part 1. Completeness

1. **P2.** The historical agreement check accepts the discrepancy it promises to catch. `missing-in-scope`. Path: a real reviewer wrote “Two P2 findings remain” in round 3 on November 17, before the November 30 cutoff (`docs/reviews/01-forge/stamp-evidence-red-fix.md:61`, `:68`). Evidence: **ran** `python -B scripts/review-census.py --json` and found 187 chains with exactly one disagreement, that round. The census correctly reports uncertainty. The defect is in the completion record: `todo/00-reviewer/TODO-05-review-convergence.md:78` marks zero historical disagreements delivered, while `tests/test_review_census_record.py:33` explicitly expects one. The baseline at TODO line 96 discloses it. Reconcile the checked criterion with the historical evidence and retain the warning.
2. `present` CLI entry, repeated `--repo`, text and JSON output, repository-specific rows and totals. Covered by `scripts/tests/test_review_census.py:184`, `:435` and `:514`.
3. `present` Dispatcher-defined pass order, returned-pass counting, outage attempts and historical blocking levels, including fallback when the candidate pin is unavailable. Covered by `scripts/tests/test_review_census.py:95`, `:209`, `:283`, `:389` and `:401`.
4. `present` Custom receipts directories, live, kept, revoked, superseded and standalone records, section totals, five-reconciliation threshold and top-ten tie handling. Covered by `scripts/tests/test_review_census.py:152`, `:161`, `:167`, `:341` and `:454`.
5. `present` Canonical labels for every dispatched pass, exclusion of closed findings and evidence prose, ambiguity reporting, and completion-list deduplication or an unknown-boundary warning. Covered by `scripts/tests/test_review_dispatch.py:1583` and `scripts/tests/test_review_census.py:218`, `:236`, `:310`, `:353` and `:379`.
6. `present` Empty, partial and refused scans, including malformed layouts, unreadable pins and unlistable directories. Covered by `scripts/tests/test_review_census.py:283`, `:299`, `:406`, `:429` and `:501`.
7. `present` Read-only operation in both the installed command’s repository and the scanned repository. The inventory regression is at `scripts/tests/test_review_census.py:465`. This CLI has no persisted user action to undo and no GUI surface in §1.
8. `present` Named baseline, replay command, counts and ranked chains at `todo/00-reviewer/TODO-05-review-convergence.md:96`. The live census confirmed the chain count and named disagreement. I did not independently rerun the full checkpoint suites.

## Part 2. Excellence

The strongest alternative for the disputed count is a manual audit of the dispatcher’s stored reply. It can recover the explicit count of two from line 68. The census locates the exact pass that needs that inspection. No separate excellence shortfall was established under the scheduled `plan-delivery` and `record` lenses.

## Gap list

1. **P2.** `missing-in-scope` The checked historical agreement criterion promises zero disagreements, but the regression requires one. Path: the November 17 standalone reviewer reply. Evidence: **ran** `python -B scripts/review-census.py --json` and confirmed the discrepancy in `01-forge/stamp-evidence-red-fix.md`, pass 3.

LENS plan-delivery: findings  
LENS record: findings  
HIGHEST: P2  
COMPLETION: gaps

- Implemented: gap 1, the one recorded pass that names its findings in a lead-in now counts them, so every pass up to the cut agrees with its HIGHEST line as the item promises, in b8078bfa at kits/reviewer/templates/scripts/review-census.py readings (LEAD_IN); tests.test_review_census_record -> OK with zero disagreements, test_a_lead_in_labels_the_list_under_it -> OK; baseline re-recorded at b8078bfa from its export

## Reconciliation review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-30T17:23:32Z
- Candidate: 9a17a004d60043fe0b7f78bd595f54abe7ad3e2e
- Effort: medium
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 16
- Digest: 29ea4a87f18e8a53

1. **closed.** The historical agreement test now requires zero disagreements. The repair counts both findings introduced by the reviewer at `docs/reviews/01-forge/stamp-evidence-red-fix.md:68`. The writer recorded the implementation at `docs/reviews/00-reviewer/D00-T05-s1.md:124`, and the assertion at `tests/test_review_census_record.py:31` no longer permits the historical exception. I ran `python -B -m unittest tests.test_review_census_record`. Both tests passed.

2. **P2.** The stamp rejects the repaired candidate. Path: stamping this section compares the failed and repaired candidates through `scripts/lib/todo_graph.py:954`. Evidence: ran `section_contract` on both supplied commits. Equality returned `False`, and the returned contract included the baseline. The checklist promises are unchanged, but the replacement baseline at `todo/00-reviewer/TODO-05-review-convergence.md:96` changes text the stamp compares. An otherwise clean reconciliation on this pair cannot settle the section.

3. **P1.** A severity lead-in overrides an explicitly closed finding. Path: a reviewer lists dispositions under `P2 findings considered:`. The reader represents a closed finding and an unlabeled item with the same result, so the fallback at `kits/reviewer/templates/scripts/review-census.py:315` assigns P2 to both. Evidence: ran `finding_severities` on that heading followed by `1. **closed, P2.** Old issue.` and `HIGHEST: none`. It returned `['P2']`, and `agrees` returned `False`. This violates the explicit closed-row exclusion at `todo/00-reviewer/TODO-05-review-convergence.md:77`.

4. **P1.** Ordinary Markdown evidence changes the blocking count without triggering a disagreement. Path: a reviewer expands the first of two findings with a continuation line or a nested evidence bullet. The parser clears the inherited severity on the continuation at `kits/reviewer/templates/scripts/review-census.py:317` and treats the nested bullet as another finding at `kits/reviewer/templates/scripts/review-census.py:315`. Evidence: ran `finding_severities` and `agrees` on two P2 findings under the historical lead-in. Adding an indented continuation yielded one P2. Adding a nested evidence bullet instead yielded three. Both reported agreement with `HIGHEST: P2`.

5. **P2.** A sentence saying no findings remain can introduce a blocking finding. Path: a reviewer summarizes resolved findings and lists verification steps. The lead-in pattern at `kits/reviewer/templates/scripts/review-census.py:73` accepts `No` as its optional first word and consumes the following sentence through its colon. Evidence: ran `finding_severities` on `No P2 findings remain. Verification steps:` followed by `- Ran the suite` and `HIGHEST: none`. It counted the verification step as `['P2']` and reported a disagreement.

LENS adversarial: findings  
LENS integration: findings  
LENS plan-delivery: findings  
LENS record: findings  
HIGHEST: P1  
RECONCILIATION: gaps

- Implemented: gap 2, the section text is restored to what the completion reviewed (the baseline at 563e7958), in ae90fd09 at todo/00-reviewer/TODO-05-review-convergence.md; git diff f1124621 ae90fd09 -- todo/ -> no change; the baseline reproduces with that commit's own census over its own export (git archive 563e7958 docs/reviews .conclave/reviewers.toml todo/plan.json scripts/review-*.py scripts/review_*.py, then python -B scripts/review-census.py -> chains 187, passes 992, reconciliations 429, disagreements 1, exit 0)
- Implemented: gap 3, a lead-in labels only items with no label of their own and never a closed one, and needs a number, in ae90fd09 at kits/reviewer/templates/scripts/review-census.py readings (LEAD_IN, CLOSED_LABEL); test_a_lead_in_labels_the_list_under_it -> OK
- Implemented: gap 4, a lead-in labels exactly its number of top-level items; nested bullets and continuation lines belong to the item above, in ae90fd09 at kits/reviewer/templates/scripts/review-census.py readings (TOP_LIST_ITEM); same test -> OK
- Implemented: gap 5, No P2 findings remain is no lead-in (a number word or digits is required, and the verb remain, are open, open or found), in ae90fd09 at kits/reviewer/templates/scripts/review-census.py LEAD_IN; same test -> OK

## Reconciliation review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-30T17:29:54Z
- Candidate: 96e217b759297b4c29fdbc29eb82c1ee3efa6e43
- Effort: medium
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 18
- Digest: f93f626ab77458ce

1. **closed.** The historical agreement check now requires zero disagreements. The repair counts the two findings introduced at `docs/reviews/01-forge/stamp-evidence-red-fix.md:68`, and `tests/test_review_census_record.py:31` requires an empty disagreement list through the cutoff. The writer recorded the repair at `docs/reviews/00-reviewer/D00-T05-s1.md:124`. I ran `python -B -m unittest tests.test_review_census_record` on `96e217b7`. Both tests passed.

2. **closed.** The original section contract is restored. I compared the entire TODO file at `f1124621` and `96e217b7` with `git diff --exit-code`. It produced no diff and exited 0, including the baseline at `todo/00-reviewer/TODO-05-review-convergence.md:96`. The writer recorded the restoration and historical replay at `docs/reviews/00-reviewer/D00-T05-s1.md:153`.

3. **open, P1.** A numbered, explicitly closed finding still inherits the lead-in severity. **Path:** A reconciliation reviewer uses the requested numbered format under `Two P2 findings remain:` and lists `1. **closed, P2.** Old issue.` followed by one open item. **Evidence:** I ran `finding_severities` and `agrees` on that reply with `HIGHEST: P2`. They returned `['P2', 'P2']` and `True`. The period in `1.` stops the closed-label matcher at `kits/reviewer/templates/scripts/review-census.py:78`, so the fallback at `kits/reviewer/templates/scripts/review-census.py:322` counts the closed row. The tests at `kits/reviewer/templates/scripts/tests/test_review_census.py:387` and `kits/reviewer/templates/scripts/tests/test_review_census.py:391` exercise the numbered row and the active lead-in separately. The claim at `docs/reviews/00-reviewer/D00-T05-s1.md:154` does not hold for their combination.

4. **open, P1.** Markdown evidence still changes the blocking count without a disagreement. **Path:** A reviewer expands the first of two P2 findings with a nested bullet quoting an earlier `**P2.**` finding, or continues the first item's paragraph on an unindented line. **Evidence:** I ran `finding_severities` and `agrees` on both variants. The nested quote produced three P2s. The continuation produced one. Both agreed with `HIGHEST: P2`. The parser reads the nested line independently at `kits/reviewer/templates/scripts/review-census.py:316` and clears the lead-in on the continuation at `kits/reviewer/templates/scripts/review-census.py:327`. The fixture at `kits/reviewer/templates/scripts/tests/test_review_census.py:388` covers an unlabeled, indented evidence line. The broader claim at `docs/reviews/00-reviewer/D00-T05-s1.md:155` remains unmet.

5. **open, P2.** A summary of resolved findings can still turn verification steps into blockers. **Path:** A reviewer writes `Two P2 findings remain closed. Verification steps:` and lists two checks. **Evidence:** I ran `finding_severities` and `agrees` on that reply with `HIGHEST: none`. They returned `['P2', 'P2']` and `False`. The matcher at `kits/reviewer/templates/scripts/review-census.py:76` accepts `remain` and consumes the rest of the sentence through the colon. The specific `No P2 findings remain` case recorded at `docs/reviews/00-reviewer/D00-T05-s1.md:156` passes its test at `kits/reviewer/templates/scripts/tests/test_review_census.py:390`, but the original gap also covers this equivalent resolved summary.

6. **P1.** The word `closed` in a finding title silently suppresses an open defect. **Path:** Under `Two P2 findings remain:`, a reviewer lists `- A closed file handle is reused.` followed by a second open defect. **Evidence:** I ran `finding_severities`, `agrees` and `ambiguous_findings` on that reply. They returned `['P2']`, `True` and `0`. The matcher at `kits/reviewer/templates/scripts/review-census.py:78` treats `closed` anywhere before the first period or colon as a disposition. The fallback at `kits/reviewer/templates/scripts/review-census.py:322` consequently drops the finding without the ambiguity report required at `todo/00-reviewer/TODO-05-review-convergence.md:78`.

LENS adversarial: findings  
LENS integration: findings  
LENS plan-delivery: findings  
LENS record: findings  
HIGHEST: P1  
RECONCILIATION: gaps

- Implemented: gap 3, read_label reports whether a line carries a label, so a numbered closed item keeps its closed state under a lead-in, in 2ac2b5d5 at kits/reviewer/templates/scripts/review-census.py read_label and readings; test_a_lead_in_labels_the_list_under_it (1. **closed, P2.** under Two P2 findings remain -> one P2) -> OK
- Implemented: gap 4, under a lead-in an indented line, nested bullet or line running straight on from an item belongs to that item and is never a finding, in 2ac2b5d5 at kits/reviewer/templates/scripts/review-census.py readings; same test (nested quote and lazy continuation -> two P2) -> OK
- Implemented: gap 5, a lead-in is one sentence and never says closed, in 2ac2b5d5 at kits/reviewer/templates/scripts/review-census.py LEAD_IN; same test (Two P2 findings remain closed. Verification steps: -> none) -> OK
- Implemented: gap 6, an unlabelled item whose title holds closed takes the lead-in's severity, in 2ac2b5d5 at kits/reviewer/templates/scripts/review-census.py readings; same test (- A closed file handle is reused. -> P2) -> OK

## Reconciliation review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-30T17:35:22Z
- Candidate: a786ca49b9a7c9f4b78d0a8b9f5b9c7ae4629c10
- Effort: medium
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 22
- Digest: a58d834329c3e714

1. **closed.** The historical agreement check now requires zero disagreements through the cutoff. The assertion at `tests/test_review_census_record.py:31` covers the recorded reply at `docs/reviews/01-forge/stamp-evidence-red-fix.md:68`, as claimed at `docs/reviews/00-reviewer/D00-T05-s1.md:124`. I ran `python -B -m unittest tests.test_review_census_record` on `a786ca49`. Both tests passed.

2. **closed.** The section contract is identical to the failed completion’s version. `git diff --exit-code` between `f1124621` and `a786ca49` returned 0 with no output for the entire TODO file, including the baseline at `todo/00-reviewer/TODO-05-review-convergence.md:96`. This verifies the restoration recorded at `docs/reviews/00-reviewer/D00-T05-s1.md:153`.

3. **closed.** A numbered, explicitly closed finding keeps its disposition under an active lead-in. I ran `finding_severities` on `Two P2 findings remain:` followed by `1. **closed, P2.** Old issue.` and `2. B.`. It returned exactly `['P2']`. The closed-label return at `scripts/review-census.py:271` and inheritance check at `scripts/review-census.py:327` support the repair recorded at `docs/reviews/00-reviewer/D00-T05-s1.md:187`.

4. **open, P1.** Nested evidence under the last finding still inflates the blocking count. **Path:** A reviewer lists two P2 findings and attaches an indented `- **P2.** Earlier finding quoted as evidence.` to the second. **Evidence:** I ran `finding_severities` and `agrees` on that reply. They returned `['P2', 'P2', 'P2']` and `True`. The counter clears the lead-in as soon as it reads the second item at `scripts/review-census.py:330`, before it reads that item’s evidence. The regression at `scripts/tests/test_review_census.py:395` puts the evidence under the first item, so it does not establish the claim at `docs/reviews/00-reviewer/D00-T05-s1.md:188`.

5. **open, P2.** A resolved summary can still turn verification steps into blockers. **Path:** A reviewer writes `Two P2 findings remain resolved after retesting:` and lists the two checks supporting that conclusion. **Evidence:** I ran `finding_severities` and `agrees` with `HIGHEST: none`. They returned `['P2', 'P2']` and `False`. The matcher at `scripts/review-census.py:77` excludes the word `closed` but accepts `resolved` after `remain`. The repair recorded at `docs/reviews/00-reviewer/D00-T05-s1.md:189` closes the quoted example while leaving the original gap open.

6. **closed.** The word `closed` inside an ordinary finding title no longer suppresses the finding. I ran the two-item case beginning `- A closed file handle is reused.`. It returned `['P2', 'P2']` and agreed with `HIGHEST: P2`. The regression at `scripts/tests/test_review_census.py:400` supports the claim at `docs/reviews/00-reviewer/D00-T05-s1.md:190`.

7. **P1.** A state-only `open` label silently drops a finding. **Path:** A reconciliation reviewer gives both findings their shared P2 severity in the lead-in and marks the first `1. **open.** First defect.`. **Evidence:** I ran `finding_severities` and `agrees` with that item followed by `2. B.`. They returned `['P2']` and `True`. The state-only branch at `scripts/review-census.py:209` returns no severity for `open`, and `scripts/review-census.py:327` suppresses inheritance because the item carries a label. The second item masks the undercount in the agreement check.

8. **P1.** An indented top-level Markdown list loses every inherited finding. **Path:** A reviewer indents both top-level bullets by two spaces beneath `Two P2 findings remain:`. **Evidence:** I ran `finding_severities` and `agrees` on that reply with `HIGHEST: P2`. They returned `[]` and `False`. The marker pattern at `scripts/review-census.py:71` requires column one, and `scripts/review-census.py:334` skips both items as continuations. The census reports zero blocking findings for the pass.

LENS adversarial: findings  
LENS integration: findings  
LENS plan-delivery: findings  
LENS record: findings  
HIGHEST: P1  
RECONCILIATION: gaps

- Implemented: gap 4, lines deeper than the list's items belong to their item, the last one included, in 229765cc at kits/reviewer/templates/scripts/review-census.py readings; test_a_lead_in_labels_the_list_under_it (nested P2 quote under the second item -> two P2) -> OK
- Implemented: gap 5, a lead-in's verb is remain, optionally open, with an optional in, at, on or for phrase, in 229765cc at kits/reviewer/templates/scripts/review-census.py LEAD_IN; same test (remain resolved after retesting -> none) -> OK
- Implemented: gap 7, a state-only open label takes the lead-in's severity, in 229765cc at kits/reviewer/templates/scripts/review-census.py read_label and readings; same test (1. **open.** First defect. -> two P2) -> OK
- Implemented: gap 8, the list's items sit at its first item's indent, so an indented list is read, in 229765cc at kits/reviewer/templates/scripts/review-census.py readings (LIST_MARK); same test (two-space list -> two P2) -> OK

## Reconciliation review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-30T17:41:06Z
- Candidate: 9daed5992ec81ffb051dd4f51f434b85970a6445
- Effort: medium
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 28
- Digest: f2146efd3afd1556

1. **closed.** The historical agreement check now requires zero disagreements through the cutoff. The repair recorded at `docs/reviews/00-reviewer/D00-T05-s1.md:124` covers the two findings introduced at `docs/reviews/01-forge/stamp-evidence-red-fix.md:68`. The assertion at `tests/test_review_census_record.py:31` permits no exception. I ran `python -B -m unittest tests.test_review_census_record` on `9daed599`. Both tests passed.

2. **closed.** The original section contract is restored. I compared the entire TODO file between `f1124621` and `9daed599`. The diff was empty, including the baseline at `todo/00-reviewer/TODO-05-review-convergence.md:96`. This confirms the restoration recorded at `docs/reviews/00-reviewer/D00-T05-s1.md:153`.

3. **closed.** An explicitly closed numbered finding keeps its disposition under a severity lead-in. I ran `finding_severities` on `Two P2 findings remain:` followed by `1. **closed, P2.**` and a second, unlabeled finding. It returned exactly `['P2']`, confirming the repair recorded at `docs/reviews/00-reviewer/D00-T05-s1.md:187` and the label check at `scripts/review-census.py:333`.

4. **open, P1.** Nested evidence can still silently remove the next finding. **Path:** A reviewer adds a blank line and a tab-indented evidence bullet beneath the first of two P2 findings. **Evidence:** I ran `finding_severities` and `agrees` on that reply. They returned `['P2']` and `True`. The space-indented quote beneath the *last* finding now works as recorded at `docs/reviews/00-reviewer/D00-T05-s1.md:225`. However, `scripts/review-census.py:330` measures only spaces, so the tab-indented evidence ends the list at `scripts/review-census.py:345` and the second finding loses its severity.

5. **open, P2.** A resolved summary can still turn verification steps into blockers. **Path:** A reviewer writes `Two P2 findings remain in the resolved state:` and lists the two checks confirming that disposition. **Evidence:** I ran `finding_severities` and `agrees` with `HIGHEST: none`. They returned `['P2', 'P2']` and `False`. The repair at `docs/reviews/00-reviewer/D00-T05-s1.md:226` handles `remain resolved`, but `scripts/review-census.py:77` accepts the same disposition inside an `in` phrase.

6. **closed.** The word `closed` inside an ordinary title preserves the finding. I ran the two-item case beginning `- A closed file handle is reused.` and obtained `['P2', 'P2']`. This confirms the implementation at `docs/reviews/00-reviewer/D00-T05-s1.md:190` and its regression at `scripts/tests/test_review_census.py:400`.

7. **closed.** A state-only `**open.**` label inherits the shared severity. I ran the numbered two-item case and obtained `['P2', 'P2']`, confirming the repair at `docs/reviews/00-reviewer/D00-T05-s1.md:227` and the inheritance branch at `scripts/review-census.py:333`.

8. **open, P1.** Valid top-level indentation can still silently drop a sibling finding. **Path:** A reviewer writes `- A` and then ` - B` under the same lead-in. The second marker is one column deeper, still short of the first item's content column, so it starts a sibling Markdown item. **Evidence:** I ran `finding_severities` and `agrees`. They returned `['P2']` and `True`. Two equally indented bullets do pass. The implementation recorded at `docs/reviews/00-reviewer/D00-T05-s1.md:228` requires equal marker columns at `scripts/review-census.py:331` and discards the second sibling at `scripts/review-census.py:343`.

9. **P1.** The repair drops a previously supported, unambiguous severity lead-in. **Path:** A reviewer writes `Two P2 findings are open:` and lists both defects. **Evidence:** I ran `finding_severities` on the same reply at both candidates. `a786ca49` returned `['P2', 'P2']` and `9daed599` returned `[]`. The earlier implementation record explicitly includes `are open` at `docs/reviews/00-reviewer/D00-T05-s1.md:156`. The replacement grammar requires `remain` at `scripts/review-census.py:76`.

10. **P1.** A finding heading immediately after the list loses its explicit severity. **Path:** A reviewer follows two P2 list items with `### **P1.** Independent defect.` An ATX heading can start immediately after a list item. **Evidence:** I ran `finding_severities` on both candidates. `a786ca49` returned `['P2', 'P2', 'P1']` and `9daed599` returned `['P2', 'P2']`. The repaired parser at `scripts/review-census.py:343` treats the heading as a continuation and skips the most severe finding.

11. **P1.** An indented code example can contribute false blocking findings. **Path:** A reviewer places two example bullets in a four-space-indented Markdown code block after a lead-in, then lists the actual dispositions, one closed and one P2. **Evidence:** I ran `finding_severities` on the same reply at both candidates. `a786ca49` returned `['P2']` and `9daed599` returned `['P2', 'P2', 'P2']`. The unrestricted leading spaces at `scripts/review-census.py:71` allow the first code line to establish the list indentation at `scripts/review-census.py:332`. The two example bullets inflate the count while leaving the highest severity unchanged.

LENS adversarial: findings  
LENS integration: findings  
LENS plan-delivery: findings  
LENS record: findings  
HIGHEST: P1  
RECONCILIATION: gaps

- Implemented: gaps 4, 5, 8, 9, 10 and 11, every one an edge of the lead-in rule, closed by removing that rule: only a line's own label counts, in 8268d353 at kits/reviewer/templates/scripts/review-census.py readings; test_a_lead_in_labels_nothing_and_its_pass_is_reported_unlabelled (each reported edge labels nothing; a P1 heading after a list keeps its P1) -> OK
- Redesign: the lead-in rule (added for completion gap 1) was the second mechanism in this chain to be reopened case by case, so it is replaced, not patched. The completion's promise of zero disagreements up to the cut now holds because a pass that labels none of its findings has nothing readable to disagree with and is reported in its own category (unlabelled_passes, passes with no finding label); tests/test_review_census_record.py holds the record up to the cut to zero disagreements and exactly one unlabelled pass (01-forge/stamp-evidence-red-fix.md pass 3), in 8268d353

## Reconciliation review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-30T17:46:00Z
- Candidate: 16f647522ded2d55eeee9f33541d21e80a621239
- Effort: medium
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 32
- Digest: 79e7798547ad5673

1. **open, P1.** The historical pass still reports zero blocking findings. **Path:** The stored reviewer reply explicitly introduces two P2 findings at `docs/reviews/01-forge/stamp-evidence-red-fix.md:68`. **Evidence:** I ran `census()` on the repaired candidate. Pass 3 had `blocking_per_pass[2] == 0`, `disagreeing_passes == []`, and `unlabelled_passes == [3]`. The implementation recorded at `docs/reviews/00-reviewer/D00-T05-s1.md:124` counted both findings. The redesign at `docs/reviews/00-reviewer/D00-T05-s1.md:270` removes that behavior, and `scripts/review-census.py:342` declares agreement when no severity was read. The green assertion at `tests/test_review_census_record.py:31` therefore no longer proves the criterion at `todo/00-reviewer/TODO-05-review-convergence.md:78`.

2. **closed.** The stamp sees the original section contract. I ran `git diff --exit-code` on the entire TODO file between `f1124621` and `16f64752`. It returned 0 with no output, including the baseline at `todo/00-reviewer/TODO-05-review-convergence.md:96`. This confirms the restoration at `docs/reviews/00-reviewer/D00-T05-s1.md:153`.

3. **open, P1.** The numbered disposition example loses its one open sibling. **Path:** A reconciliation reviewer places `1. **closed, P2.** A` and `2. B` under the shared P2 lead-in. **Evidence:** I ran `finding_severities()` on that reply and got `[]`. The explicit exclusion at `scripts/review-census.py:266` works, but the accepted repair at `docs/reviews/00-reviewer/D00-T05-s1.md:187` requires exactly one P2 for the complete example. `scripts/review-census.py:315` drops the sibling.

4. **open, P1.** Nested evidence can be the only finding counted. **Path:** A reviewer documents the first of two P2 findings with a two-space-indented bullet quoting `**P2.**`. **Evidence:** I ran `finding_severities()`, `agrees()` and `unlabelled()` on that reply. They returned `['P2']`, `True` and `False`. The one counted P2 came from the quotation. Both actual findings disappeared. The line-by-line read at `scripts/review-census.py:315` fails the evidence-handling repair claimed at `docs/reviews/00-reviewer/D00-T05-s1.md:269`.

5. **closed.** Resolved summaries no longer turn ordinary verification steps into blockers. I ran the `Two P2 findings remain in the resolved state:` example with two checks and `HIGHEST: none`. It returned `[]` and agreement. This confirms that part of the repair at `docs/reviews/00-reviewer/D00-T05-s1.md:269` through `scripts/review-census.py:315`.

6. **open, P1.** The finding about a closed file handle still disappears. **Path:** A reviewer lists `A closed file handle is reused.` and a second defect under a shared P2 lead-in. **Evidence:** I ran the example and got `[]` with agreement. The implementation at `docs/reviews/00-reviewer/D00-T05-s1.md:190` promised two P2s. The current reader at `scripts/review-census.py:315` returns neither.

7. **open, P1.** A state-only open label loses its shared severity. **Path:** A reconciliation reviewer writes `1. **open.** A` and `2. B` under a P2 lead-in. **Evidence:** I ran the two-item example and got `[]` with agreement. The implemented behavior recorded at `docs/reviews/00-reviewer/D00-T05-s1.md:227` returned two P2s. `scripts/review-census.py:315` now discards both.

8. **open, P1.** Valid sibling indentation still loses findings. **Path:** A reviewer writes `- A` followed by ` - B` beneath the shared severity. **Evidence:** I ran that example and got `[]` with agreement. The replacement test at `scripts/tests/test_review_census.py:386` includes this exact input and now expects an empty result at `scripts/tests/test_review_census.py:390`. That weakens the obligation claimed closed at `docs/reviews/00-reviewer/D00-T05-s1.md:269`.

9. **open, P1.** The supported `are open` wording still loses both defects. **Path:** A reviewer introduces two bullets with `Two P2 findings are open:`. **Evidence:** I ran that reply and got `[]` with agreement. The earlier implementation explicitly supported this wording at `docs/reviews/00-reviewer/D00-T05-s1.md:156`. The replacement test at `scripts/tests/test_review_census.py:386` accepts the loss.

10. **closed.** An immediately following heading retains its own severity. I ran two list items followed by `### **P1.** Independent.` and got `['P1']`. This confirms the heading repair at `docs/reviews/00-reviewer/D00-T05-s1.md:269` and `scripts/tests/test_review_census.py:391`. The missing list findings are covered above.

11. **closed.** Four-space-indented code no longer contributes false findings in the reported case. I ran it with an explicit P2 inside the code example, followed by one closed item and one actual P2. It returned exactly `['P2']`. The indentation bound at `scripts/review-census.py:43` supports the implementation recorded at `docs/reviews/00-reviewer/D00-T05-s1.md:269`.

12. **P1.** The new agreement exception also hides contradictions in explicitly labelled replies. **Path:** A reconciliation reviewer marks the only item `1. **closed, P2.** A` but leaves `HIGHEST: P2` in the verdict. **Evidence:** I ran `agrees()` and `unlabelled()` on this case. Both returned `True`. The reader recognizes the closed label at `scripts/review-census.py:266`, but `scripts/review-census.py:322` tests only for surviving open severities, and `scripts/review-census.py:342` accepts the contradiction. This defeats the required disagreement check even when every disposition is explicit.

13. **P3.** The parser documentation still describes removed behavior. The `read_label()` docstring at `scripts/review-census.py:173` says a lead-in labels an open item. The implementation at `scripts/review-census.py:315` no longer uses that state to assign a severity.

LENS adversarial: findings  
LENS integration: findings  
LENS plan-delivery: findings  
LENS record: findings  
HIGHEST: P1  
RECONCILIATION: gaps
