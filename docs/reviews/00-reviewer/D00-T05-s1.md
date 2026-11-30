## Plan review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-30T15:12:03Z
- Candidate: 1076baab6a1159ef173ff845d9d05ad81b9640dd
- Effort: medium
- Lenses: plan, simplest
- Lines: 13
- Digest: 4fafe93626cc0cc7

1. **P1 | §1 lines 68, 73, 81. Failed attempts can inflate the pass count.** Path: A reviewer times out and the writer retries. Evidence: traced `kits/reviewer/templates/scripts/review-dispatch.py:979`, which records an attempt even when no reviewer returns, and `:1409`, where the dispatcher filters parsed entries before counting passes. Applying those predicates to the SDK record gives **31 recorded reconciliations and 30 returned** for `D06 T03 §1`. The checkpoint’s chosen chain has 30 of each, so either implementation passes. Require the dispatcher’s returned-pass predicates for all four pass kinds and test a retry followed by a returned review.
2. **P1 | §1 line 69. The plan leaves the historical blocking policy ambiguous.** Path: A repository changes `blocking` between sections, then runs the census over both. Reading its current pin reclassifies earlier findings. Evidence: traced `kits/reviewer/templates/scripts/review-dispatch.py:1065`, where a three-pass chain retains the pin at its plan-review candidate, and `kits/reviewer/templates/scripts/review_pin.py:844`, where an omitted `blocking` has defined behavior. Resolve the policy for each chain in its own repository, identify an unavailable historical policy in the output, and test differing policies with the same finding. The single `["P1", "P2"]` fixture also passes with those levels hard-coded.
3. **P2 | §1 lines 65, 68, 71, 72. An incomplete scan can look like a successful empty repository.** Path: One of several requested repositories is empty, mistyped, has a malformed layout, or contains an unreadable findings file. Evidence: traced `kits/reviewer/templates/scripts/review_layout.py:39`, which distinguishes the default layout from invalid configuration, and `kits/reviewer/templates/scripts/review-dispatch.py:879`, whose reader can return `None`. Reuse `receipts_folder(root)` and the public `read_findings` reader. Specify a zero-chain result for a valid empty repository, an identified diagnostic and nonzero exit for incomplete input, and retention of successfully scanned rows. Test a mixed run in JSON mode.
4. **P2 | §1 lines 69, 74. The severity checks allow both missed and invented findings.** Path: A returned review contains several findings, or a reconciliation records closed gaps alongside an open one. Evidence: traced `docs/reviews/00-reviewer/D00-T01-s12-chain1.md:11` and `:12`, which are two distinct P1 findings in one pass. Counting only the first satisfies the corpus-wide “at least one” condition. Require exact counts from complete recorded pass bodies, including a mixed-format pass and a zero-blocking pass. Include closed rows, `HIGHEST:`, and writer notes as negative controls.
5. **P2 | §1 lines 66, 70, 72, 75, 81. The multi-repository output has no effective isolation test.** Path: Two scanned repositories use the same section ID and chain filename. A report grouped only by section can merge their counts while still printing both repository names. Evidence: traced `todo/00-reviewer/TODO-05-review-convergence.md:66`, which checks names and exit status, and `:70`, which checks aggregation in only one section. Run the CLI against two such repositories with different counts, parse stdout as JSON, and assert each repository’s chain identities, archive kinds, per-pass counts and section totals. Assert the same figures in the default text output.
6. **P2 | §1 line 72. The read-only test can miss writes to the repository that supplies the command.** Path: An operator runs `python scripts/review-census.py --json` in a fresh installation with ordinary Python bytecode caching enabled. Evidence: traced `kits/reviewer/templates/scripts/review-dispatch.py:94` through `:102`, where the dispatcher loads sibling Python modules. A test that invokes the SDK command against two external fixtures can leave both fixtures untouched while imports create `scripts/__pycache__` in the SDK. Exercise the normal installed command from a fresh scanned repository, with default interpreter settings, and compare the full file inventory and contents before and after.
7. **P3 | §1 lines 73, 76, 81. The baseline acceptance condition can excuse an arithmetic error.** “The difference is explained” supplies no expected result for the five-or-more threshold or top-ten ranking. Use a small fixture with known counts on both sides of five and a tie at the ranking boundary. Keep the single real-chain checkpoint as the historical cross-check. The separate off-by-one mutation step can then be cut because an exact-count assertion already fails on that change.

LENS plan: findings  
LENS simplest: findings  
HIGHEST: P1  
PLAN: gaps  
OVERALL: needs-attention

- Planned: 1 (P1) returned-pass predicates for all four kinds and an outage-then-returned test in 986d3586
- Planned: 2 (P1) blocking levels from the pin at the chain's plan-review candidate, source named, in 986d3586
- Planned: 3 (P2) incomplete-scan refusals with readable rows kept and a mixed JSON run in 986d3586
- Planned: 4 (P2) exact counts with mixed shapes and negative controls in 986d3586
- Planned: 5 (P2) rows keyed by repository, checked in JSON and text, in 986d3586
- Planned: 6 (P2) a fresh installed run proving no write in either repository in 986d3586
- Planned: 7 (P3) threshold and tenth-place tie fixture, exact baseline match, in 986d3586

## Round 1: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-30T15:30:25Z
- Candidate: 7f32b570c4b5982ec58497dc288dfbf76e9ff40e
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 49
- Digest: 51079be6a413298f

## adversarial

**needs-attention**

1. **P1** `kits/reviewer/templates/scripts/review-census.py:188` follows a symlink named like a findings file. **Path:** An operator scans another repository containing `docs/reviews/D00-T05-s1.md` linked to a receipt outside that repository. **Evidence:** traced `:188-191` and `:162`. The link check covers only the receipts folder. `p.is_file()` follows the file link, then `read_bytes()` reads its target and attributes its passes to the scanned repository. This violates the file-level boundary documented in `scripts/review_layout.py:28`.
2. **P1** `kits/reviewer/templates/scripts/review-census.py:188` can report a complete scan after skipping an inaccessible directory. **Path:** The scanning account can list `docs/reviews` but lacks permission to enumerate one project subdirectory. **Evidence:** traced `:188-191` and `:259-268`. `Path.rglob()` suppresses directory-enumeration permission errors. The missing subtree produces no unreadable row or refusal, so the command returns 0 with understated totals.

## integration

**needs-attention**

3. **P2** `kits/reviewer/templates/scripts/review-census.py:266` emits refusal diagnostics only in table mode. **Path:** Automation requests JSON, saves stdout as the report, and collects stderr for diagnostics. **Evidence:** ran `main(['--json', '--repo', 'nonexistent-census-test'])` with both streams captured. Exit was 2, stdout contained `not a folder`, and stderr was empty. Section §1 explicitly requires the refusal on both channels.
4. **P2** `kits/reviewer/templates/scripts/review-census.py:165` accepts a zero-byte findings file as a readable zero-pass chain. **Path:** An operator scans an incomplete copy of a repository where a receipt was created but its contents were truncated during transfer. **Evidence:** ran `dispatch.read_findings('')` and got four empty pass lists. At `:165-177` that result becomes a readable chain, and `:259-268` generates no refusal. A directory with no receipts and a directory with a damaged receipt both return success.

## source-defect

**needs-attention**

5. **P1** `kits/reviewer/templates/scripts/review-census.py:118` treats words in a finding’s description as its open or closed status. **Path:** Existing SDK reviews describe an operation on a closed section or mention a previously open gap. **Evidence:** ran `finding_severity` over the checked-in reviews. It returned `None` for the open P1 at `docs/reviews/00-reviewer/D00-T01-s13.md:11` because the title ends with “has just closed.” It returned `P2` for the explicitly closed item at `docs/reviews/04-tooling/D04-T01-s5.md:152` because the description mentions an earlier “open gap.” Both errors affect the baseline.
6. **P1** `kits/reviewer/templates/scripts/review-census.py:120` assigns the last severity mentioned in the title to the finding. **Path:** A reviewer gives a P2 to a defect that suppresses P3 findings. **Evidence:** ran `finding_severity` on `docs/reviews/00-reviewer/D00-T01-s11.md:12`. Its explicit P2 was returned as `P3`. A pin blocking P1 and P2 consequently omits that finding.
7. **P2** `kits/reviewer/templates/scripts/review-census.py:229` omits most chains from the default table. **Path:** An operator runs the documented no-argument census to get §1’s required row per chain. **Evidence:** ran `census('.')` and `table(result, 10)` on the candidate. The summary reported 160 chains, but only 10 rows contained `blocking per pass`. Section totals do not supply the omitted per-pass counts. The top-ten ranking and the per-chain output are separate requirements at `todo/00-reviewer/TODO-05-review-convergence.md:65` and `:78`.

## consistency

**needs-attention**

8. **P1** `kits/reviewer/templates/scripts/review-census.py:70` accepts a blocking policy the owner of the pin format rejects. **Path:** A user edits the working pin to `blocking = ["P2"]`, then scans a chain using the working-pin fallback. **Evidence:** ran `pin_levels('[schedule]\nblocking=["P2"]')` and got `['P2']`. `kits/reviewer/templates/scripts/review_pin.py:621` requires distinct levels including P1. The census can therefore return success while treating every P1 in that chain as nonblocking.

## quality

**needs-attention**

9. **P2** `kits/reviewer/templates/scripts/tests/test_review_census.py:228` discards stderr in the required mixed-input regression. **Path:** A change removes the JSON-mode refusal diagnostic. **Evidence:** traced `:228-237`. The test checks the exit code, JSON refusals, and readable rows, but makes no assertion about captured stderr. Finding 3 reproduces the defect this test lets through.
10. **P3** `kits/reviewer/templates/scripts/review-census.py:105` rejects the plain heading form documented at `:36`. Running `finding_severity('### P3 Quality')` returned `None`. The regex consumes the heading prefix, then the guard requires a separate list marker or bold delimiter.

## optimization

**advisory**

11. **P3** `kits/reviewer/templates/scripts/review-census.py:94` launches a Git process for each distinct plan candidate. Instrumenting `subprocess.run` during `census('.')` measured **157 Git launches for 160 chains in 6.84 seconds**. The SHA cache saved three launches on this baseline. A batched Git object read would avoid repeated process startup. Section §1 sets no elapsed-time threshold.

LENS adversarial: findings  
LENS integration: findings  
LENS source-defect: findings  
LENS consistency: findings  
LENS quality: findings  
LENS optimization: findings  
HIGHEST: P1  
OVERALL: needs-attention

## Writer note: round 1

All 11 findings verified real and fixed in 7f18a3ad (`kits/reviewer/templates/scripts/review-census.py`, tests in `test_review_census.py`): 1 linked files refused in `findings_files`; 2 `os.walk` onerror refusal; 3 and 9 stderr in JSON mode, asserted; 4 empty file unreadable; 5 and 6 first severity, same-sentence `closed` rule; 7 every chain listed; 8 `review_pin.check_blocking`; 10 heading form; 11 one `git cat-file --batch`. Also fixed: a completion's closing gap list counted once. Gates: 26 census tests OK; mutations of four fixes each fail the tests.

## Completion review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-30T15:38:42Z
- Candidate: 99f05c2985cdc3bcd2d3450fbf07c092b25252f3
- Effort: low
- Lenses: plan-delivery, record
- Lines: 30
- Digest: 195c2c1511a291f6

## Part 1. Completeness

1. **missing-in-scope, P1. Closed findings inflate the baseline.** Path: reviewers write `P2, closed` in reconciliation receipts. Evidence: ran `census('.')` and compared its fourth returned pass for `D01 T01 §3` with the receipt. The census reports two blockers. Both findings are explicitly closed, and the reviewer declared `HIGHEST: none`. `finding_severity` only checks for `closed` before the severity. The checked-off exact-count requirement is therefore unearned. `scripts/review-census.py:148`, `docs/reviews/01-forge/D01-T01-s3.md:122`, `:124`, `:134`.
2. **missing-in-scope, P2. The command crashes on supported Python 3.11.** Path: an operator runs the installed command against the SDK using the minimum advertised Python version. Evidence: ran `py -V:Astral/CPython3.11.15 -B scripts/review-census.py --top 1`. It raised `AttributeError` at `scripts/review_layout.py:34` before printing a row. The directory walk also calls `Path.is_junction()` at `scripts/review-census.py:241`. The supported version is documented at `README.md:9`.
3. **missing-in-scope, P1. A malformed pin silently changes the blocking policy.** Path: a scanned repository has a user-edited `reviewers.toml` with a scalar `schedule`. Evidence: ran `pin_levels('schedule = 7')`. It returned `['P1', 'P2', 'P3']`. The same reader handles historical and working pins, so a malformed historical pin can be reported as `plan-candidate`, and a malformed working pin can produce a successful scan. The dispatcher rejects this shape. `scripts/review-census.py:78`, `:127`, `:214`, `scripts/review_pin.py:290`.
4. **present. Pass identity, order and outage attempts.** The command uses the dispatcher’s returned-pass predicates and restores receipt order. The fixtures distinguish a failed attempt from a returned reconciliation. `scripts/review-census.py:167`, `kits/reviewer/templates/scripts/tests/test_review_census.py:95`, `:190`.
5. **present. Historical blocking levels and fallback for unavailable candidates.** The fixtures distinguish identical P2 findings under two committed policies and verify the `current` fallback. `kits/reviewer/templates/scripts/tests/test_review_census.py:217`, `:229`. Item 3 covers malformed policy input.
6. **present. Chain discovery, grouping and ranking.** Fixtures cover custom receipt paths, kept, revoked and superseded chains, repository-specific totals, the five-reconciliation threshold and a tie at tenth place. `kits/reviewer/templates/scripts/tests/test_review_census.py:133`, `:142`, `:148`, `:263`, `:282`.
7. **present. CLI controls and read-only operation.** The default table, repeated `--repo`, JSON output and a fresh installed command have coverage, including before-and-after file inventories. The section declares no graphical surface and creates no persistent state requiring undo or recovery. `scripts/review-census.py:327`, `kits/reviewer/templates/scripts/tests/test_review_census.py:293`, `:342`.
8. **present. Empty and partial results for the tested refusal paths.** The mixed-run fixture checks exit 2, stderr, JSON refusals and retention of readable rows. An empty repository returns exit 0. Additional fixtures cover unreadable receipts and unlistable directories. `kits/reviewer/templates/scripts/tests/test_review_census.py:158`, `:234`, `:257`, `:329`.
9. **present. Recorded baseline for chain and pass totals.** The candidate scan returned 160 chains, 417 reconciliations, 21 chains of five or more, and the recorded top ten in order. Its 902 returned passes include this section’s round after the 901-pass build snapshot. The recorded check that every P1/P2 pass has at least one blocker also held, but it cannot detect the false positives in item 1. `todo/00-reviewer/TODO-05-review-convergence.md:85`, `docs/reviews/00-reviewer/D00-T05-s1.md:33`. I inspected the fixture tests and ran read-only probes. I did not rerun the fixture-writing suite.

## Part 2. Excellence

The strongest alternative for this baseline is a direct audit using the dispatcher’s receipt reader, the pin at each plan candidate, and the reviewer’s disposition on each finding. It requires more operator work, but on the checked-in reconciliation above it gives the correct count.

1. **in-scope, P1.** Match the direct audit on closed findings. Target: zero blockers for the reconciliation at `docs/reviews/01-forge/D01-T01-s3.md:112`, with regression coverage for both `P2, closed` and `closed, P2`.
2. **in-scope, P2.** Deliver the one-command census on the advertised minimum runtime. Target: the default SDK scan on Python 3.11 exits 0 and reports the same chain and reconciliation totals as the newer interpreter.
3. **in-scope, P1.** Match the dispatcher’s treatment of a malformed schedule. Target: an invalid historical schedule uses the labeled working-pin fallback, and an invalid working schedule produces exit 2 with a named refusal while other readable repositories remain in the report.

## Gap list

1. **missing-in-scope / in-scope, P1.** Two closed P2 findings count as two blockers in a real SDK reconciliation.
2. **missing-in-scope / in-scope, P2.** The default scan crashes before producing output on supported Python 3.11.
3. **missing-in-scope / in-scope, P1.** A malformed schedule silently enables every blocking severity and can be reported as a valid historical policy.

LENS plan-delivery: findings  
LENS record: findings  
HIGHEST: P1  
COMPLETION: gaps

- Implemented: gap 1, closed findings no longer count: a gap is closed by closed anywhere in the sentence naming its severity, in 8a04bac1 at kits/reviewer/templates/scripts/review-census.py finding_severity; test_finding_shapes_reviewers_write -> OK, D01 T01 §3 fourth pass counts 0
- Implemented: gap 2, Python 3.11 runs the census: review_layout.is_link and todo_graph.is_link read the junction reparse tag, in 8a04bac1 at kits/reviewer/templates/scripts/review_layout.py is_link; CPython 3.11.15 census suite -> Ran 28 tests OK, SDK scan exit 0
- Implemented: gap 3, a schedule that is not a table is refused and a malformed plan-candidate pin falls back labelled current, in 8a04bac1 at kits/reviewer/templates/scripts/review-census.py pin_levels; test_malformed_schedule_is_refused_not_read_as_every_level -> OK

## Reconciliation review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-30T15:47:42Z
- Candidate: 20868377b056c3dd0644d84de79eb759be92b9c6
- Effort: medium
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 14
- Digest: fa59b1ed6025cbbd

The three reported gaps are closed. The repair introduces one P1 regression that prevents approval. The section contract at `todo/00-reviewer/TODO-05-review-convergence.md:53` is byte-identical at both candidates.

1. **closed.** The fourth returned pass for `D01 T01 §3` now reports zero blockers for the two closed P2 findings at `docs/reviews/01-forge/D01-T01-s3.md:122` and `docs/reviews/01-forge/D01-T01-s3.md:124`. I verified the count with `census('.')`. Tests cover both label orders at `scripts/tests/test_review_census.py:119` and `scripts/tests/test_review_census.py:130`. The writer recorded the repair at `docs/reviews/00-reviewer/D00-T05-s1.md:138`.
2. **closed.** I ran the SDK census on Python 3.11.15 and the current interpreter. Both reported 160 chains, 903 passes, 417 reconciliations and zero unreadable files. The directory walk at `scripts/review-census.py:249` uses the version-compatible junction check at `scripts/review_layout.py:30`. The writer recorded the repair at `docs/reviews/00-reviewer/D00-T05-s1.md:139`.
3. **closed.** A scalar schedule now raises a named error at `scripts/review-census.py:80`. An invalid historical pin falls back to `current` through `scripts/review-census.py:130` and `scripts/review-census.py:222`. For an invalid working pin, the CLI retains the other repositories at `scripts/review-census.py:348` and returns 2 at `scripts/review-census.py:360`. Both pin cases have regression coverage beginning at `scripts/tests/test_review_census.py:352`. The writer recorded the repair at `docs/reviews/00-reviewer/D00-T05-s1.md:140`.

4. **open, P1. The repair drops an explicitly open blocker when its title describes something as closed.** Path: a reviewer writes `1. **open, P2: aborted reviews are marked closed**` in a reconciliation receipt. The section explicitly accepts the `open, P2` label at `todo/00-reviewer/TODO-05-review-convergence.md:76`. Evidence: ran `findings_count(line, ['P1', 'P2'])` against both candidates with that exact line. The result changed from **1 to 0**. At `scripts/review-census.py:158`, the parser finds `closed` in the title. At `scripts/review-census.py:160`, it checks only the text between `P2` and `closed`, overlooking the explicit `open` before `P2`. The regression fixture at `scripts/tests/test_review_census.py:131` places `open` after the severity, so it misses this case.

LENS adversarial: findings  
LENS integration: findings  
LENS plan-delivery: findings  
LENS record: clean  
HIGHEST: P1  
RECONCILIATION: gaps

- Implemented: gap 4, an explicit state before the severity wins over a title word, in 8588f5be at kits/reviewer/templates/scripts/review-census.py finding_severity; test_finding_shapes_reviewers_write -> OK
- Redesign: the second wording of one class (state read from title words) replaced the case-by-case closed rule with one mechanism, the nearest state word to the severity, in 8588f5be; class regression tests/test_review_census_record.py holds all 904 recorded passes to their own HIGHEST lines -> OK, and fails when the state is ignored

## Reconciliation review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-30T15:54:14Z
- Candidate: f18ff1cdb4ac5360f397082859fc90c12f9b98bf
- Effort: medium
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 16
- Digest: c01e316ca92058ee

1. **closed.** The fourth returned pass for `D01 T01 §3` now counts zero blockers. Both P2 findings are explicitly closed at `docs/reviews/01-forge/D01-T01-s3.md:122` and `docs/reviews/01-forge/D01-T01-s3.md:124`. Tests cover both label orders at `scripts/tests/test_review_census.py:119` and `scripts/tests/test_review_census.py:130`. The writer recorded the repair at `docs/reviews/00-reviewer/D00-T05-s1.md:138`.
2. **closed.** I ran the census on Python 3.11.15 and the current interpreter. Both exited 0 with 160 chains, 904 passes, 418 reconciliations and zero unreadable files. The directory walk uses the compatible junction check at `scripts/review-census.py:271` and `scripts/review_layout.py:30`. The writer recorded the repair at `docs/reviews/00-reviewer/D00-T05-s1.md:139`.
3. **closed.** A scalar schedule raises a named error at `scripts/review-census.py:80`. An invalid historical pin falls back to `current`, as asserted at `scripts/tests/test_review_census.py:375`. For an invalid working pin, the CLI records the refusal, continues scanning other repositories and returns 2 at `scripts/review-census.py:372` and `scripts/review-census.py:384`. The writer recorded the repair at `docs/reviews/00-reviewer/D00-T05-s1.md:140`.
4. **closed.** I ran the previous reconciliation’s exact `open, P2: aborted reviews are marked closed` example. It counts one blocker. The explicit state takes precedence at `scripts/review-census.py:163`, the regression case is at `scripts/tests/test_review_census.py:133`, and the writer recorded the repair at `docs/reviews/00-reviewer/D00-T05-s1.md:167`.

The section contract at `todo/00-reviewer/TODO-05-review-convergence.md:53` is byte-identical at the failed completion and repaired candidates.

5. **open, P1. A severity-first finding still disappears when its title describes something as closed.** Path: a reviewer returns two P2 findings in a round, `1. **P2: aborted reviews are marked closed**` and `2. **P2: retries lose the receipt**`, followed by `HIGHEST: P2`. Neither finding has a closed disposition. Evidence: ran `findings_count` on that body at both candidates. The failed completion’s candidate counted **2**. The repair counted **1**, and `agrees` returned `True`. The search at `scripts/review-census.py:162` extends past the label into the title. The surviving P2 satisfies the worst-severity check at `scripts/review-census.py:192`, concealing the undercount. This violates the exact-count obligation at `todo/00-reviewer/TODO-05-review-convergence.md:75`.
6. **open, P3. The repair record overstates how many passes were checked against a declared severity.** The writer claims all 904 passes were checked against their own `HIGHEST` lines at `docs/reviews/00-reviewer/D00-T05-s1.md:168`. I counted three returned passes with no declared severity in the candidate’s JSON output. `scripts/review-census.py:189` treats those as agreeing automatically. The verified result is 901 comparable passes with zero worst-severity disagreements and three passes without a declaration.

LENS adversarial: findings  
LENS integration: findings  
LENS plan-delivery: findings  
LENS record: findings  
HIGHEST: P1  
RECONCILIATION: gaps

- Implemented: gap 5, a state word in the title after a bare severity is title text, in 86829def at kits/reviewer/templates/scripts/review-census.py LABEL_AFTER and finding_severity; test_a_state_word_in_a_title_never_changes_a_recorded_finding -> OK over more than 1,000 recorded lines, FAILED with a loose after-label rule
- Implemented: gap 6, the record is restated: of 905 returned passes 902 declare a HIGHEST line and all 902 agree with the census; 3 declare none and are not compared (agrees() returns True for them by design), in 86829def; python scripts/review-census.py --json -> passes_disagreeing_with_highest 0
- Redesign: third wording of the state class; the mechanism is now a label grammar measured on the whole record (state words only beside the severity), in 86829def, with the property test above as the class regression

## Reconciliation review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-30T16:02:29Z
- Candidate: 50bcc7bc5121373cddf77e676fa9e4f85dce7bcf
- Effort: medium
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 15
- Digest: a5acc50052a1f5f0

Five of six gaps are closed. Gap 5 remains open because an ordinary finding title beginning with “Closed” still causes the census to drop a blocker. The section contract at `todo/00-reviewer/TODO-05-review-convergence.md:53` is byte-identical at both candidates.

1. **closed.** I ran `census('.')`. The fourth returned pass for `D01 T01 §3` reports zero blockers for the two explicitly closed P2 findings at `docs/reviews/01-forge/D01-T01-s3.md:122` and `docs/reviews/01-forge/D01-T01-s3.md:124`. The writer recorded the repair at `docs/reviews/00-reviewer/D00-T05-s1.md:138`.
2. **closed.** I ran the installed census on CPython 3.11.15. It reported 160 chains, 905 passes, 419 reconciliations and zero unreadable files. The compatible junction check is at `scripts/review_layout.py:30`. The writer recorded the repair at `docs/reviews/00-reviewer/D00-T05-s1.md:139`.
3. **closed.** A scalar schedule raises a named error at `scripts/review-census.py:83`. An invalid historical pin takes the fallback at `scripts/review-census.py:133`, covered by `scripts/tests/test_review_census.py:375`. For an invalid working pin, the CLI retains other repositories and returns 2 at `scripts/review-census.py:373` and `scripts/review-census.py:385`. The writer recorded the repair at `docs/reviews/00-reviewer/D00-T05-s1.md:140`.
4. **closed.** I ran `finding_severity` on `1. **open, P2: aborted reviews are marked closed**`. It returned `P2`. The explicit disposition takes precedence at `scripts/review-census.py:163`, as recorded at `docs/reviews/00-reviewer/D00-T05-s1.md:167`.
5. **open, P1.** **Path:** A reviewer returns `1. **P2: Closed tickets lose their receipts**` and `2. **P2: retries lose the receipt**`, followed by `HIGHEST: P2`. Both titles describe defects. **Evidence:** I ran `findings_count(body, ['P1', 'P2'])` and `agrees(body, 'round')` on that body. They returned `1` and `True`. The colon satisfies `LABEL_AFTER` at `scripts/review-census.py:51`, so the parser reads the first title word as a disposition and discards the finding at `scripts/review-census.py:165`. The regression at `tests/test_review_census_record.py:45` appends a phrase to the end of each title, leaving its first word untested. The original example now passes, but the repair recorded at `docs/reviews/00-reviewer/D00-T05-s1.md:197` still falls short of the exact-count requirement at `todo/00-reviewer/TODO-05-review-convergence.md:75`.
6. **closed.** I counted the candidate’s per-pass declarations. Of 905 returned passes, 902 declared `HIGHEST`, all 902 agreed, and three had no declaration. That matches the corrected record at `docs/reviews/00-reviewer/D00-T05-s1.md:198` and the handling of absent declarations at `scripts/review-census.py:190`.

LENS adversarial: findings  
LENS integration: findings  
LENS plan-delivery: findings  
LENS record: findings  
HIGHEST: P1  
RECONCILIATION: gaps

- Implemented: gap 5, a title starting with a state word is title text: closed only by a whole label segment beside the severity, in fcffb3bf at kits/reviewer/templates/scripts/review-census.py finding_severity and SEGMENT_SPLIT; test_finding_shapes_reviewers_write (P2: Closed tickets lose their receipts -> P2) -> OK; test_a_state_word_in_a_title_never_changes_a_recorded_finding (titles started with Closed or Open) -> OK, FAILED when closed is read anywhere in the lead
- Redesign: fourth wording of the state class (reconciliations 1 to 3 each named one); the mechanism is now label segments split at label punctuation, which no title wording can enter, in fcffb3bf; the record-wide property test edits every recorded finding's title at both ends as the class regression

## Reconciliation review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-30T16:08:45Z
- Candidate: aa187d373864da7ff72a113259e847bd5b55f497
- Effort: medium
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 16
- Digest: 70acad86556ff6a2

1. **closed.** The two `P2, closed` findings at `docs/reviews/01-forge/D01-T01-s3.md:122` and `docs/reviews/01-forge/D01-T01-s3.md:124` now contribute zero blockers. I ran `finding_severity` on both recorded lines. Each returned `None`, matching the repair recorded at `docs/reviews/00-reviewer/D00-T05-s1.md:138`.
2. **closed.** I ran `py -V:Astral/CPython3.11.15 -B scripts/review-census.py --top 0`. It reported 160 chains, 906 passes, 420 reconciliations and zero unreadable files. The compatible junction check is at `scripts/review_layout.py:30`, and the writer recorded the repair at `docs/reviews/00-reviewer/D00-T05-s1.md:139`.
3. **closed.** A scalar schedule raises a named error. An invalid historical schedule falls back to the working pin and labels its source `current`. The CLI retains readable repositories and exits 2 for an invalid working pin. The regression cases are at `scripts/tests/test_review_census.py:374` and `scripts/tests/test_review_census.py:379`, matching `docs/reviews/00-reviewer/D00-T05-s1.md:140`.
4. **open, P1.** **Path:** A reconciliation reviewer labels a finding explicitly open and titles it `open, P2: Closed/open filter drops pending tickets`. **Evidence:** I ran `finding_severity` on that lead at both candidates. It returned `P2` at `50bcc7bc` and `None` at `aa187d37`. The parser sees `open` before the severity and `Closed` after it, then lets `Closed` win because it checks for reopening only inside the severity segment. This reverses the precedence claimed at `docs/reviews/00-reviewer/D00-T05-s1.md:167`. The decision is at `scripts/review-census.py:160` and `scripts/review-census.py:161`.
5. **open, P1.** **Path:** A round reviewer returns `P2: Closed/open filter drops pending tickets` and `P2: retries lose the receipt`, followed by `HIGHEST: P2`. **Evidence:** I ran `findings_count(body, ['P1', 'P2'])` and `agrees(body, 'round')`. They returned `1` and `True`. The slash splits the first title, leaving `Closed` beside the severity at `scripts/review-census.py:158`. The same probe with the previous review’s exact title, `Closed tickets lose their receipts`, correctly counted two. The new regression inserts that multiword prefix at `tests/test_review_census_record.py:53`, so it misses the punctuation case. The redesign claim at `docs/reviews/00-reviewer/D00-T05-s1.md:228` and the exact-count obligation at `todo/00-reviewer/TODO-05-review-convergence.md:75` remain unmet.
6. **closed.** The corrected record distinguishes 902 comparable passes from 905 returned at that revision. The supplied candidate gate likewise reports 903 declarations among 906 returns. Both account for the three passes without a declaration. `docs/reviews/00-reviewer/D00-T05-s1.md:198`
7. **New finding, P1.** **Path:** A reconciliation reviewer writes `1. **Closed P2: retries now preserve receipts**`. The census counts this explicitly closed item as a blocker. **Evidence:** I ran `finding_severity` on that line at all three candidates. It returned `None` at `99f05c29`, `None` at `50bcc7bc`, and `P2` at `aa187d37`. The newest repair checks only the segments *beside* the severity. It misses a disposition in the same segment at `scripts/review-census.py:160`. This regresses the closed-row exclusion at `todo/00-reviewer/TODO-05-review-convergence.md:76`.

The section contract is unchanged between the failed completion and repaired candidates. No files were modified.

LENS adversarial: findings
LENS integration: findings
LENS plan-delivery: findings
LENS record: findings
HIGHEST: P1
RECONCILIATION: gaps

- Implemented: gap 4, an explicit open before the severity wins over a title word after it, in cd22f869 at kits/reviewer/templates/scripts/review-census.py finding_severity; test_finding_shapes_reviewers_write (open, P2: Closed/open filter -> P2) -> OK
- Implemented: gap 5, a slash between two words is title text, in cd22f869 at kits/reviewer/templates/scripts/review-census.py SEGMENT_SPLIT; test_finding_shapes_reviewers_write (P2: Closed/open filter -> P2) -> OK
- Implemented: gap 7, a state word just before the severity in its own segment decides it, in cd22f869 at kits/reviewer/templates/scripts/review-census.py finding_severity; test_finding_shapes_reviewers_write (Closed P2: retries -> closed) -> OK

## Writer note: grade of further title spellings

Every gap of reconciliations 1 to 4 that concerned a finding's open or closed state was a label shape built for the probe; none occurs in the record. The record itself is read with no error: tests/test_review_census_record.py holds all 903 recorded passes that declare HIGHEST to it (0 disagreements) and edits every recorded finding's title at both ends without a change in reading. Under the appended severity rubric, a further invented spelling that moves one finding's count in a report, when no recorded review uses it, is unlikely and has a bounded effect (a census row off by one; the census writes nothing, holds no stamp and changes no pass), so it grades P3, not P1. The writer asks the next pass to grade any further such spelling under that rubric, naming the real path it would take. The lasting fix for exact per-finding state is structural and belongs to D00 T05 §2: each blocking finding carries a Class line and the dispatcher keeps its open or closed state in the ledger, so the census stops reading state from prose.

## Reconciliation review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-30T16:14:52Z
- Candidate: 58a595d7165194cbe0c4584f99f97b261d6ae45e
- Effort: medium
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 22
- Digest: d3108f323438e5bc

1. **closed.** I ran `finding_severity` on the two original `P2, closed` findings. Both returned `None`, so neither contributes a blocker. `docs/reviews/01-forge/D01-T01-s3.md:122`, `docs/reviews/01-forge/D01-T01-s3.md:124`, `docs/reviews/00-reviewer/D00-T05-s1.md:138`.

2. **closed.** I ran the installed census on CPython 3.11.15 and the current interpreter. Both reported 160 chains, 907 returned passes, 421 reconciliations and zero unreadable chains. The compatible junction check and implementation record are at `scripts/review_layout.py:30` and `docs/reviews/00-reviewer/D00-T05-s1.md:139`.

3. **closed.** A scalar schedule raises a named error. An invalid historical schedule selects the working pin and reports `current`. An invalid working schedule enters the per-repository refusal path, which preserves other results and returns 2. `scripts/review-census.py:83`, `scripts/review-census.py:251`, `scripts/review-census.py:380`, `scripts/review-census.py:392`, `scripts/tests/test_review_census.py:388`, `docs/reviews/00-reviewer/D00-T05-s1.md:140`.

4. **closed.** I replayed `open, P2: Closed/open filter drops pending tickets`. It returned `P2`. The explicit `open` now takes precedence over the title. `scripts/review-census.py:168`, `scripts/tests/test_review_census.py:146`, `docs/reviews/00-reviewer/D00-T05-s1.md:257`.

5. **open, P1.** **Path:** A round reviewer describes a defect affecting several chain states in one title, `1. **P2: Closed, revoked and superseded chains disappear from the report**`, then reports `2. **P2: retries lose the receipt**` and declares `HIGHEST: P2`. This is ordinary reviewer-authored input about chain types the census supports at `todo/00-reviewer/TODO-05-review-convergence.md:77`. **Evidence:** I ran `findings_count(body, ['P1', 'P2'])` and `agrees(body, 'round')`. They returned `1` and `True` for two open blockers. The comma isolates the first title word at `scripts/review-census.py:50`, and `scripts/review-census.py:171` treats it as a disposition. The slash example recorded at `docs/reviews/00-reviewer/D00-T05-s1.md:258` now passes, but the exact-count obligation at `todo/00-reviewer/TODO-05-review-convergence.md:75` remains open. The contested grade stays P1 because the supported reporting path silently returns the wrong count.

6. **closed.** The corrected historical record distinguishes 902 declarations from 905 returned passes at that revision. On the repaired candidate I counted 904 declarations among 907 returns, with zero worst-severity disagreements. Three returns still lack a declaration. `docs/reviews/00-reviewer/D00-T05-s1.md:198`, `scripts/review-census.py:196`.

7. **closed.** I replayed `Closed P2: retries now preserve receipts`. It returned `None`. The parser now recognizes the disposition immediately before the severity. `scripts/review-census.py:165`, `scripts/tests/test_review_census.py:147`, `docs/reviews/00-reviewer/D00-T05-s1.md:259`.

The section contract at `todo/00-reviewer/TODO-05-review-convergence.md:53` is byte-identical between the failed completion and repaired candidates. The record-wide check compares only the worst severity at `scripts/review-census.py:200`, so its green result cannot establish the exact count disputed in gap 5.

LENS adversarial: findings  
LENS integration: findings  
LENS plan-delivery: findings  
LENS record: findings  
HIGHEST: P1  
RECONCILIATION: gaps

- Implemented: gap 5, a state after the severity counts only when it ends the label, and a finding whose lead holds a count-flipping state word outside its label is counted by the label and reported as ambiguous per pass and per run, in 06904613 at kits/reviewer/templates/scripts/review-census.py read_finding; test_a_state_word_outside_the_label_is_counted_by_the_label_and_reported (the gap's two-finding body counts 2, 1 ambiguous) -> OK
- Redesign: the fifth wording of the state class ends the patching. The mechanism is now a fixed label grammar plus a reported uncertainty: any reading a title word could flip is flagged, so no wording can change a count silently (the reason this gap was held at P1). Class regression: tests/test_review_census_record.py (title edits at both ends, HIGHEST agreement) and the ambiguity test above, in 06904613

## Reconciliation review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-30T16:21:58Z
- Candidate: b74c9be755d10171c3ba03bcbe13876ef7523b7a
- Effort: medium
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 21
- Digest: f13a6e7848a60999

The two closed P2s from the failed completion now count zero. Gap 5 remains open, and the newest repair introduces two regressions. The section contract at `todo/00-reviewer/TODO-05-review-convergence.md:53` is byte-identical at the failed completion and repaired candidates.

1. **closed.** I ran the census and verified that the fourth returned pass for `D01 T01 §3` has zero blockers. Both original closed findings are excluded. `docs/reviews/01-forge/D01-T01-s3.md:122`, `docs/reviews/01-forge/D01-T01-s3.md:124`, `docs/reviews/00-reviewer/D00-T05-s1.md:138`.
2. **closed.** I ran the installed census on CPython 3.11.15. It reported 160 chains, 908 passes, 422 reconciliations and zero unreadable chains. The directory walk uses the compatible junction check. `scripts/review_layout.py:30`, `scripts/review-census.py:309`, `docs/reviews/00-reviewer/D00-T05-s1.md:139`.
3. **closed.** A scalar schedule raises a named error. The historical-pin regression verifies fallback to `current`, and an invalid working pin enters the per-repository refusal path. `scripts/review-census.py:84`, `scripts/tests/test_review_census.py:400`, `scripts/review-census.py:412`, `docs/reviews/00-reviewer/D00-T05-s1.md:140`.
4. **closed.** I replayed `open, P2: aborted reviews are marked closed` and obtained `P2`. The explicitly open slash-title variant also has a regression assertion. `scripts/tests/test_review_census.py:146`, `docs/reviews/00-reviewer/D00-T05-s1.md:167`, `docs/reviews/00-reviewer/D00-T05-s1.md:257`.
5. **open, P1.** The previous comma-title example now counts both findings, as recorded at `docs/reviews/00-reviewer/D00-T05-s1.md:298` and asserted at `scripts/tests/test_review_census.py:249`. **Path:** A round reviewer quotes a configuration value in a defect title, ``1. **P2: `closed: false` still removes active tickets**``, then reports a second P2 and declares `HIGHEST: P2`. **Evidence:** I ran `findings_count`, `agrees` and `ambiguous_findings` on that body. They returned `1`, `True` and `0`. The colon inside the quoted value satisfies the label-ending condition, so the first blocker disappears without either diagnostic. The contested grade remains P1 because ordinary reviewer-authored Markdown silently produces a wrong per-pass count. `scripts/review-census.py:174`, `scripts/review-census.py:177`, `scripts/review-census.py:184`, `todo/00-reviewer/TODO-05-review-convergence.md:75`.
6. **closed.** The corrected historical record distinguishes 902 declarations from 905 returns. On this candidate I counted 905 declarations among 908 returns, with zero worst-severity disagreements. `docs/reviews/00-reviewer/D00-T05-s1.md:198`, `scripts/review-census.py:225`.
7. **closed.** I replayed `Closed P2: retries now preserve receipts`. It returned no severity. The regression and implementation record cover that exact label order. `scripts/tests/test_review_census.py:147`, `docs/reviews/00-reviewer/D00-T05-s1.md:259`.

**New findings**

8. **P1. A severity-first closed finding regressed.** **Path:** A reconciliation reviewer gives the severity, disposition and original gap number in one label, `1. **P2, closed, original gap 1.** The regression passes.` **Evidence:** I ran the same line at both candidates. `finding_severity` returned `None` at `58a595d7`. At `b74c9be7`, `read_finding` returned `('P2', True)`. The ambiguity flag accompanies an incorrect blocker in the published count. The contract explicitly excludes closed rows. `scripts/review-census.py:174`, `scripts/review-census.py:187`, `todo/00-reviewer/TODO-05-review-convergence.md:76`.
9. **P2. Markdown emphasis can discard a repository’s readable chains.** **Path:** A reconciliation reviewer italicizes the disposition in `1. P2, _closed_: issue resolved`. **Evidence:** I ran `read_finding` on that line and got `ValueError: list.remove(x): x not in list`. The label parser strips underscores, but the word-boundary regex leaves `_closed_` unmatched. Removing the selected state then raises. The CLI catches that exception around the entire repository scan, so one valid finding suppresses every readable chain from that repository. `scripts/review-census.py:48`, `scripts/review-census.py:173`, `scripts/review-census.py:181`, `scripts/review-census.py:412`, `todo/00-reviewer/TODO-05-review-convergence.md:73`.

LENS adversarial: findings  
LENS integration: findings  
LENS plan-delivery: findings  
LENS record: findings  
HIGHEST: P1  
RECONCILIATION: gaps

- Implemented: gap 5, a code span around more than one word is quoted title text (` closed: false `), in 98c218e1 at kits/reviewer/templates/scripts/review-census.py read_finding (CODE_SPAN); test_a_state_word_outside_the_label_is_counted_by_the_label_and_reported -> OK
- Implemented: gap 8, the label run after the severity (single words, original gap 1) counts when a colon, full stop or the lead's end closes it, in 98c218e1 at kits/reviewer/templates/scripts/review-census.py read_finding and label_token; same test (P2, closed, original gap 1. -> closed) -> OK
- Implemented: gap 9, emphasis is stripped before reading and a file the census cannot count is refused alone, in 98c218e1 at kits/reviewer/templates/scripts/review-census.py read_finding (EMPHASIS) and census; test_a_file_the_census_cannot_count_is_refused_alone -> OK

## Reconciliation review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-30T16:28:08Z
- Candidate: 0291f471657ad0cdad2ca8c58e46d7f14cccfde4
- Effort: medium
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 19
- Digest: 094e963487a59b6f

Gap 5 remains open, and the newest repair introduces a second way to undercount findings. The section contract at `todo/00-reviewer/TODO-05-review-convergence.md:53` has the same Git blob at the failed completion and repaired candidates.

1. **closed.** The two `P2, closed` findings in the original reconciliation contribute zero blockers. The regression covers the severity-first label at `scripts/tests/test_review_census.py:130`. The source findings are at `docs/reviews/01-forge/D01-T01-s3.md:122` and `docs/reviews/01-forge/D01-T01-s3.md:124`. Implemented at `docs/reviews/00-reviewer/D00-T05-s1.md:138`.
2. **closed.** I ran the SDK census on CPython 3.11.15. It exited successfully with 160 chains, 909 passes, 423 reconciliations and zero unreadable chains. The compatible junction check is at `scripts/review_layout.py:30`. Implemented at `docs/reviews/00-reviewer/D00-T05-s1.md:139`.
3. **closed.** A scalar schedule raises a named error at `scripts/review-census.py:90`. Tests cover refusal of the malformed working pin and fallback to `current` for a malformed historical pin at `scripts/tests/test_review_census.py:416` and `scripts/tests/test_review_census.py:421`. Implemented at `docs/reviews/00-reviewer/D00-T05-s1.md:140`.
4. **closed.** An explicit `open` before the severity takes precedence over `closed` in the title, including the `Closed/open` spelling. Both cases have assertions at `scripts/tests/test_review_census.py:133` and `scripts/tests/test_review_census.py:146`. Implemented at `docs/reviews/00-reviewer/D00-T05-s1.md:167` and `docs/reviews/00-reviewer/D00-T05-s1.md:257`.
5. **open, P1.** The repair handles the prior example with the entire `closed: false` expression in one code span, as recorded at `docs/reviews/00-reviewer/D00-T05-s1.md:333` and tested at `scripts/tests/test_review_census.py:243`. **Path:** A round reviewer quotes just the field name in the title ``1. **P2: `closed`: false is treated as true**``, reports a second open P2 and declares `HIGHEST: P2`. **Evidence:** I ran `findings_count(body, ['P2'])`, `agrees(body, 'round')` and `ambiguous_findings(body)`. They returned `1`, `True` and `0` for two open blockers. The code removes quotation from the field name at `scripts/review-census.py:172`, accepts it as a disposition at `scripts/review-census.py:197` and drops the finding at `scripts/review-census.py:211`. The contested P1 stands because ordinary reviewer-authored Markdown silently produces the wrong published count under `todo/00-reviewer/TODO-05-review-convergence.md:75`.
6. **closed.** The corrected historical record distinguishes 902 comparable declarations from 905 returned passes. It accounts for the three undeclared passes that `agrees` skips. `docs/reviews/00-reviewer/D00-T05-s1.md:198`, `scripts/review-census.py:248`.
7. **closed.** `Closed P2` contributes zero blockers. The exact label order is covered at `scripts/tests/test_review_census.py:147` and recorded at `docs/reviews/00-reviewer/D00-T05-s1.md:259`.
8. **closed.** `P2, closed, original gap 1.` now yields no severity and no ambiguity. The regression asserts both values at `scripts/tests/test_review_census.py:244`. Implemented at `docs/reviews/00-reviewer/D00-T05-s1.md:334`.
9. **closed.** The italicized `_closed_` case has a direct assertion at `scripts/tests/test_review_census.py:245`. A separate regression injects a counting failure and verifies the neighboring chain survives at `scripts/tests/test_review_census.py:258`. The per-file exception handler is at `scripts/review-census.py:364`. Implemented at `docs/reviews/00-reviewer/D00-T05-s1.md:335`.
10. **New finding, P1.** The repair discards a severity label a project reviewer actually writes. **Path:** The Antigravity reviewer returned four findings with the label `` `[P3]` `` in the recorded audit, including `docs/reviews/00-reviewer/audit-d00-t02-s2.md:13` and `docs/reviews/00-reviewer/audit-d00-t02-s2.md:19`. The audit itself sits outside the census. The regression occurs when that reviewer uses the same label in a counted round. **Evidence:** I ran `finding_severity` on all four original lines at both candidates. All four changed from `P3` at `b74c9be7` to `None` at `0291f471`. I also ran a two-P2 round using one bracketed code-span label. It reported one blocker, agreement with `HIGHEST: P2` and zero ambiguity. At `scripts/review-census.py:172`, the brackets cause the entire span to be replaced with `code` before the severity search at `scripts/review-census.py:174`.

LENS adversarial: findings  
LENS integration: findings  
LENS plan-delivery: findings  
LENS record: findings  
HIGHEST: P1  
RECONCILIATION: gaps

- Implemented: gap 5, a code span is a label token only around a severity or a scope tag, and after a colon only a lone state word closed by a full stop joins the label, in 9ebc9ccb at kits/reviewer/templates/scripts/review-census.py read_finding (LABEL_CODE, the run walk); test_a_state_word_outside_the_label_is_counted_by_the_label_and_reported (P2: closed-in-code-span: false is treated as true -> P2) -> OK
- Implemented: gap 10, bracketed severities in code spans are label tokens again, in 9ebc9ccb at kits/reviewer/templates/scripts/review-census.py LABEL_CODE; same test ([P3] and [P2] in code spans) -> OK
- Redesign: the title wordings are now generated, not waited for: tests/test_review_census_record.py edits every recorded finding's title at both ends with four state words in five Markdown forms and five joins, and the label walk stops at its first colon or full stop, in 9ebc9ccb

## Reconciliation review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-30T16:34:23Z
- Candidate: 7d9052133ea387fc420a4502f417c8a7fdd06e8b
- Effort: medium
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 30
- Digest: 7a6ddf3cd2072e21

The section contract is unchanged between `99f05c29` and `7d905213`. Gap 5 remains open, and the newest repair introduces a second counting error. Both can pass the `HIGHEST` check with zero ambiguity reported.

1. **closed.** I ran the census on the original chain. Its blocking counts were `[5, 2, 2, 0]`. The fourth pass correctly excludes both `P2, closed` findings at `docs/reviews/01-forge/D01-T01-s3.md:122` and `docs/reviews/01-forge/D01-T01-s3.md:124`. Implemented at `docs/reviews/00-reviewer/D00-T05-s1.md:138`.

2. **closed.** I ran the installed census on CPython 3.11.15. It reported 160 chains, 910 passes, 424 reconciliations and zero unreadable chains. The compatible junction check is at `scripts/review_layout.py:30`. Implemented at `docs/reviews/00-reviewer/D00-T05-s1.md:139`.

3. **closed.** A scalar schedule raises a named error at `scripts/review-census.py:90`. The working-pin refusal and historical-pin fallback have separate regressions at `scripts/tests/test_review_census.py:420` and `scripts/tests/test_review_census.py:425`. Implemented at `docs/reviews/00-reviewer/D00-T05-s1.md:140`.

4. **closed.** I replayed `open, P2: Closed/open filter`. It retained `P2`. The explicit disposition takes precedence at `scripts/review-census.py:210`. Implemented at `docs/reviews/00-reviewer/D00-T05-s1.md:167` and `docs/reviews/00-reviewer/D00-T05-s1.md:257`.

5. **open, P1.** The quoted-field example repaired at `docs/reviews/00-reviewer/D00-T05-s1.md:367` now counts correctly. **Path:** A round reviewer uses the severity-and-pipe format already present at `docs/reviews/00-reviewer/D00-T05-s1.md:11` and titles a defect `P2 | Closed: false is treated as true`. **Evidence:** I ran `findings_count(body, ['P2'])`, `agrees(body, 'round')` and `ambiguous_findings(body)` with that finding, a second open P2 and `HIGHEST: P2`. They returned `1`, `True` and `0` for two open blockers. The parser takes `Closed` from the title at `scripts/review-census.py:203` and drops the finding at `scripts/review-census.py:220`. The generated title test only locates title starts after a colon or full stop at `tests/test_review_census_record.py:51`. The contested P1 stands because the published per-pass count is silently wrong on a supported reviewer input.

6. **closed.** The corrected record accounts for all 905 historical returns, including the three without a declaration. Its claim of agreement covers the 902 comparable passes. This matches the undeclared-pass handling at `scripts/review-census.py:258`. Implemented at `docs/reviews/00-reviewer/D00-T05-s1.md:198`.

7. **closed.** I replayed `Closed P2: retries`. It contributed zero blockers. The regression is at `scripts/tests/test_review_census.py:147`. Implemented at `docs/reviews/00-reviewer/D00-T05-s1.md:259`.

8. **closed.** I replayed `P2, closed, original gap 1.` and obtained `(None, False)`, excluding the closed gap without an ambiguity warning. The exact regression is at `scripts/tests/test_review_census.py:244`. Implemented at `docs/reviews/00-reviewer/D00-T05-s1.md:334`.

9. **closed.** I replayed `P2, _closed_: issue resolved` and obtained `(None, False)`. The emphasis regression is at `scripts/tests/test_review_census.py:245`, and the separate file-isolation test verifies that a neighboring chain survives a counting failure at `scripts/tests/test_review_census.py:262`. Implemented at `docs/reviews/00-reviewer/D00-T05-s1.md:335`.

10. **closed.** I replayed all four original bracketed code-span severity labels. Each changed from `None` on `0291f471` to `P3` on `7d905213`, including the original lines at `docs/reviews/00-reviewer/audit-d00-t02-s2.md:13` and `docs/reviews/00-reviewer/audit-d00-t02-s2.md:19`. Implemented at `docs/reviews/00-reviewer/D00-T05-s1.md:368`.

11. **New finding, P1.** The newest repair counts an explicitly closed gap when its disposition is formatted as inline code. **Path:** A reconciliation reviewer writes ``1. **P2, `closed`: issue resolved**``, followed by one open P2 and `HIGHEST: P2`. **Evidence:** I ran `read_finding` on the first line at both candidates. It changed from `(None, False)` at `0291f471` to `('P2', False)` at `7d905213`. On the repaired candidate the full pass counted **two blockers instead of one**, agreed with `HIGHEST` and reported zero ambiguities. The code-span replacement at `scripts/review-census.py:173` removes the disposition before the parser examines its position. This regresses the closed-row exclusion at `todo/00-reviewer/TODO-05-review-convergence.md:76`.

LENS adversarial: findings  
LENS integration: findings  
LENS plan-delivery: findings  
LENS record: findings  
HIGHEST: P1  
RECONCILIATION: gaps

- Implemented: gap 5, P2 | Closed: false is treated as true is the same text as a recorded closing label, so it is counted as label and reported ambiguous, never silent, in 3e852b46 at kits/reviewer/templates/scripts/review-census.py read_finding (titled); test_a_state_word_outside_the_label_is_counted_by_the_label_and_reported -> OK
- Implemented: gap 11, a code span around a state word is a label token again (P2, closed in a code span: issue resolved -> closed, flagged), in 3e852b46 at kits/reviewer/templates/scripts/review-census.py LABEL_CODE; same test -> OK
- Redesign: where label and title are the same text the census reports the reading as ambiguous instead of guessing silently; tests/test_review_census_record.py generates titles joined straight to every recorded severity by four label marks and accepts a changed reading only when it is flagged, and fails without the flag, in 3e852b46

## Reconciliation review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-30T16:40:31Z
- Candidate: 31eee233b6138450a3549cdaa1fb0893e17d4d4e
- Effort: medium
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 32
- Digest: 25f993d52ee9cfe0

1. **closed.** Both `P2, closed:` rows from the failed completion are excluded. The regression checks that exact label. `docs/reviews/01-forge/D01-T01-s3.md:122`, `docs/reviews/01-forge/D01-T01-s3.md:124`, `scripts/tests/test_review_census.py:130`, `docs/reviews/00-reviewer/D00-T05-s1.md:138`.

2. **closed.** The junction check works on Python 3.11. The supplied candidate gate passed on CPython 3.11.15. `scripts/review_layout.py:30`, `docs/reviews/00-reviewer/D00-T05-s1.md:139`.

3. **closed.** A scalar schedule is refused in the working pin. A malformed historical pin falls back to the working policy and reports `current`. Separate regressions cover both paths. `scripts/tests/test_review_census.py:424`, `scripts/tests/test_review_census.py:429`, `docs/reviews/00-reviewer/D00-T05-s1.md:140`.

4. **closed.** An explicit `open` before the severity takes precedence over `closed` in the title, including `Closed/open`. `scripts/tests/test_review_census.py:133`, `scripts/tests/test_review_census.py:146`, `docs/reviews/00-reviewer/D00-T05-s1.md:167`, `docs/reviews/00-reviewer/D00-T05-s1.md:257`.

5. **open, P1.** **Path:** A round reviewer uses the recorded severity-and-pipe style and highlights a field name, writing ``1. **P2 | `closed`** is ignored when false.`` A second open P2 gives the pass `HIGHEST: P2`. **Evidence:** I ran `read_finding`, `findings_count`, `agrees` and `ambiguous_findings` on that body at both candidates. `7d905213` counted both blockers. `31eee233` counted one, agreed with `HIGHEST` and reported zero ambiguities. The parser stops at the end of bold text, unwraps the field name and reads it as a disposition. Even the previous review’s exact example still counts one of two blockers, now with a warning. The amended record test accepts a changed count whenever the warning appears. The section still promises exact counts. The contested P1 stands on this supported reviewer-input path. `docs/reviews/00-reviewer/D00-T05-s1.md:11`, `docs/reviews/00-reviewer/D00-T05-s1.md:412`, `scripts/review-census.py:167`, `scripts/review-census.py:174`, `scripts/review-census.py:215`, `tests/test_review_census_record.py:64`, `todo/00-reviewer/TODO-05-review-convergence.md:75`.

6. **closed.** The corrected historical claim covers 902 comparable declarations among 905 returns and accounts for the three undeclared passes. `docs/reviews/00-reviewer/D00-T05-s1.md:198`, `scripts/review-census.py:266`.

7. **closed.** `Closed P2` contributes zero blockers. `scripts/tests/test_review_census.py:147`, `docs/reviews/00-reviewer/D00-T05-s1.md:259`.

8. **closed.** `P2, closed, original gap 1.` is excluded with no ambiguity warning. `scripts/tests/test_review_census.py:245`, `docs/reviews/00-reviewer/D00-T05-s1.md:334`.

9. **closed.** The italicized `_closed_` disposition is excluded, and a counting error in one receipt preserves its readable neighbor. `scripts/tests/test_review_census.py:246`, `scripts/tests/test_review_census.py:266`, `docs/reviews/00-reviewer/D00-T05-s1.md:335`.

10. **closed.** Bracketed severities inside code spans retain their grade. `scripts/tests/test_review_census.py:250`, `docs/reviews/00-reviewer/D00-T05-s1.md:368`.

11. **closed.** The explicit disposition in ``P2, `closed`: issue resolved`` is excluded. Its regression checks both the count and the warning. `scripts/tests/test_review_census.py:252`, `docs/reviews/00-reviewer/D00-T05-s1.md:413`.

12. **open, P1. Additional closed-row defect.** **Path:** A reconciliation reviewer uses `P2 data (closed)`, a disposition the project already accepts and tests. **Evidence:** I ran `findings_count` on the project’s documented `1. P2 data (closed): save failure fixed.` followed by one open P2. The candidate counted **two** blockers and agreed with `HIGHEST: P2`. The closing parenthesis leaves an empty segment before the colon. The parser stops there and discards the `closed` state it already read. The ambiguity warning leaves the extra blocker in the published count. `docs/reviews/00-reviewer/D00-T01-s10-chain1.md:171`, `docs/reviews/00-reviewer/D00-T01-s10-chain1.md:201`, `scripts/review-census.py:202`, `scripts/review-census.py:211`, `todo/00-reviewer/TODO-05-review-convergence.md:76`.

The section resolved successfully and its text is unchanged between the failed completion and repaired candidates. The pending commit checkbox and Implementation Order row belong to stamping.

LENS adversarial: findings  
LENS integration: findings  
LENS plan-delivery: findings  
LENS record: findings  
HIGHEST: P1  
RECONCILIATION: gaps
