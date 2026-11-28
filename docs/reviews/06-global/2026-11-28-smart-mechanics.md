## Round 1: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-28T18:38:48Z
- Candidate: 3baf5ecf356fcbb697f98e4824104cb3c69e4364
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 59
- Digest: bdc4e39f029cc31b

## adversarial

**Verdict `needs-attention`**

1. **P1. The design hook automatically executes code from the working checkout with the user’s environment.** Path: an Antigravity session opens a newly cloned repository or switches to a branch that changes its dispatcher. Evidence: traced `plugins/agy/powertools/hooks/design_watch.py:136`, where the existence of three files is sufficient to select a route. Line 323 copies the full environment, and lines 329 and 350 execute the checkout’s shell or Python script. A reviewer pin can select a reviewer, but its presence does not establish trust in the current dispatcher bytes. An ordinary plan event is enough to trigger execution.
2. **P1. A plan containing a credential can expose it in process arguments.** Path: a submitted plan includes a pasted configuration example and the repository uses `codex-dispatch.sh`. Evidence: traced `plugins/agy/powertools/hooks/design_watch.py:309`, which interpolates the entire plan into the prompt, and line 329, which passes that prompt as one `bash` argument. The 8,000-character excerpt limit applies only to the judge request. The dispatcher also risks failing to start on long plans because this argument is unbounded.
3. **P1. A subscription switch bypasses the refusal for loose secret permissions.** Path: a user loosens the key file’s permissions after a spend or credit switch, with `CLAUDE_CODE_OAUTH_TOKEN` available in the environment. Evidence: traced `global/mechanics/judge.py:589`, which records the permission refusal, line 610, which checks it only when the judge has not switched, and line 626, which proceeds to the fallback. Separately, line 335 treats an existing loose folder with a missing key as an ordinary missing key without checking the folder.
4. **P2. Child diagnostics can publish secret-bearing text.** Path: `op item create` fails during backup, or `claude -p` returns an error result that quotes its input. Evidence: traced `global/secrets/secrets-sync.py:123`, which copies up to 200 characters of child stderr into the message printed at line 259, and `global/mechanics/judge.py:457`, which copies the CLI’s free-form `result` into judge stderr. The design worker can then persist the judge diagnostic in its log at `plugins/agy/powertools/hooks/design_watch.py:385`. Neither path restricts output to known-safe error fields.
5. **P2. Backup treats lookup failures as proof that a vault item is absent.** Path: an existing item lookup encounters a transient service, network, or permission error during `--backup`. Evidence: traced `global/secrets/secrets-sync.py:110` and line 116. Every nonzero exit becomes a missing value or item. At line 254 this authorizes creation. If the create succeeds after a transient lookup failure, backup can create a duplicate before read-back detects a problem.
6. **P2. Concurrent cache misses can pay twice and overshoot the spend switch.** Path: two hook workers start before either API call finishes. Evidence: traced `global/mechanics/judge.py:573`, where both can miss the cache, line 597, where each sees only completed spend, and line 615, where both call the API outside the lock. The cache entry appears only at line 654. The ledger lock preserves completed records but reserves neither the request nor its spend.
7. **P2. Cancelling a fallback can leave the subscription process running.** Path: the judge is interrupted or its parent worker times out while `claude -p` is active. Evidence: traced `global/mechanics/judge.py:437`, which starts a separate POSIX session, and line 443, which kills it only for `TimeoutExpired`. An interrupt bypasses cleanup. The outer worker’s group kill at `plugins/agy/powertools/hooks/design_watch.py:254` cannot reach that separate session.

## integration

**Verdict `needs-attention`**

1. **P1. The Conclave route cannot build its plan-review prompt.** Path: a new design matches a TODO section in this SDK or a repository using its reviewer kit. Evidence: traced `plugins/agy/powertools/hooks/design_watch.py:350`. The command omits `--governing`, which `docs/plan-review-prompt.md:15` requires and `scripts/review-prompt.py:400` enforces. The hook returns at line 354 before invoking the reviewer, then `deliver()` at line 370 tells the writer the design went to the pinned reviewer.
2. **P2. One event can dispatch the same design twice.** Path: `exit_plan_mode` submits the same text already present in `implementation_plan.md`, and this is the first observation of that hash. Evidence: traced `plugins/agy/powertools/hooks/design_watch.py:113` and line 120, which return both copies. Line 152 filters both against the same old `seen` list. Line 166 gives them the same job filename and line 168 launches two workers, which can race to read or unlink that file.
3. **P2. A failed dispatch can deliver an earlier review as findings for the new design.** Path: a section already has a findings file and the dispatcher refuses the new pass before appending a result. Evidence: traced `plugins/agy/powertools/hooks/design_watch.py:357`. Lines 361 through 365 read the existing file regardless of the exit code and prefer its last heading and text over the current error. Line 371 instructs the writer to act on those findings.
4. **P2. A standalone design is silently dropped.** Path: a pinned repository receives a genuine design for a change that has no existing TODO section. Evidence: traced `plugins/agy/powertools/hooks/design_watch.py:62`, which explicitly directs the judge to return null identifiers in this case. Line 287 rejects that answer even when `is_design` is true, and line 387 exits without dispatch or a notice to the writer.

## source-defect

**Verdict `needs-attention`**

1. **P1. The judge can accept an answer that violates the caller’s declared schema.** Path: a caller uses the documented `format` keyword or an enum containing a JSON number, and a cached or subscription answer fails that constraint. Evidence: ran `python -B` against the candidate’s `judge.validate`. Both `validate('invalid', dict(type='string', format='date'))` and `validate(True, dict(enum=[1]))` returned `[]`, meaning valid. `global/mechanics/judge.py:110` accepts `format`, line 216 checks only string length, and line 198 uses Python equality, under which `True == 1`. Line 544 trusts the same validator for cache hits.
2. **P1. Secrets sync can set `ANTHROPIC_API_KEY` despite the explicit prohibition.** Path: an operator uses the supported `--template` option with the bootstrap variable set to that name. Evidence: traced `global/secrets/secrets-sync.py:57`. Bootstrap validation accepts any matching variable name, while the forbidden-name check at line 70 applies only to ordinary entries. Line 97 then assigns the bootstrap secret to that environment variable for every `op` child.
3. **P2. Removing the recorded switch cannot restore API use after reaching $180.** Path: the operator tops up the account and follows the recovery instruction in `global/README.md` to delete the switch key. Evidence: traced `global/mechanics/judge.py:517`, which reconstructs lifetime spend from all calls, and line 597, which immediately recreates the switch when that unchanged total is at least $180. Following the documented procedure leaves the operator on the subscription.

## consistency

**Verdict `needs-attention`**

1. **P2. The default WSL sync path bypasses the required 1Password wrapper.** Path: an operator runs the documented sync command without an executable override. Evidence: traced `global/secrets/secrets-sync.py:132` and line 287. The default resolves bare `op` from `PATH`, while the governing WSL rule requires `conclave-op` for every lookup and change. This affects `--backup` writes as well as reads.
2. **P2. `--check` can certify a file that contains multiple secrets.** Path: an operator adds a second assignment to an existing template-managed file while leaving its expected value intact. Evidence: traced `global/secrets/secrets-sync.py:144`, which selects only the named assignment, and line 205, which reports `ok` when that value matches. Rebuild likewise reports `unchanged` at line 175. The one-variable check at line 225 applies only to previously unreferenced files during backup.
3. **P2. The tracked template contains an owner-specific vault item identifier.** Path: every checkout receives the same reference, including installations with another vault layout. Evidence: traced `global/secrets/secrets.tpl.json:22`, which embeds a concrete item ID in the OAuth reference. The repository’s architecture rule explicitly places owner-specific vault items in private configuration.

## quality

**Verdict `needs-attention`**

1. **P2. The Conclave route test passes without generating a review prompt.** Path: the required `--governing` argument is omitted, as it is in this candidate. Evidence: traced `tests/test_agy_design_watch.py:94`. The fake returns success and writes a shell-route transcript for the Python prompt generator. Production code at `plugins/agy/powertools/hooks/design_watch.py:355` then opens the absent prompt in append mode, creating a file containing only the design. The assertions at `tests/test_agy_design_watch.py:221` inspect dispatcher arguments, so the test misses the production refusal.
2. **P2. Malformed fallback JSON can produce a traceback instead of the documented failure.** Path: the subscription CLI returns valid JSON with the wrong top-level type, such as `null` or a list. Evidence: traced `global/mechanics/judge.py:451`, which recognizes a non-object for usage extraction, then line 456, which calls `result.get()` anyway. The caller at line 628 catches `JudgeFailure` only.
3. **P2. State persistence stops recognizing changes when the seen-hash list fills.** Path: a long-running conversation reaches 200 distinct plan revisions. Evidence: traced `plugins/agy/powertools/hooks/design_watch.py:157`, which trims the list back to 200, and `plugins/agy/powertools/hooks/powertools_hook.py:1212`, which saves only when its length changes. On an event with no other state write, the next invocation reloads the old hashes and can dispatch the same revision again.

## optimization

**Verdict `needs-attention`**

1. **P2. A cache hit rewrites the entire lifetime spend history under the shared lock.** Path: routine repeated calls accumulate paid and cached records across repositories. Evidence: traced `global/mechanics/judge.py:576` through line 581. Each hit loads and sums every prior record, appends one zero-cost record, then sums and serializes the entire ledger again at line 524. The work for a hit grows linearly with history, and cumulative ledger I/O grows quadratically. With no `repository` supplied, Git discovery also runs inside the lock with a ten-second timeout. The candidate gives no latency target, so no benchmark miss is claimed.

LENS adversarial: findings  
LENS integration: findings  
LENS source-defect: findings  
LENS consistency: findings  
LENS quality: findings  
LENS optimization: findings  
HIGHEST: P1  
OVERALL: needs-attention

## Writer note: round 1 dispositions

- adversarial 1 (dispatcher runs unasked): fixed. A checkout must sit under a `roots` folder in `~/.conclave/design-watch.json`; no file trusts nothing. Test: `test_a_checkout_outside_the_trusted_roots_is_left_alone`.
- adversarial 2 (plan in argv): fixed. The design goes to an owner-only file under the hook data folder, capped at 60,000 characters, and the prompt names the file.
- adversarial 3 (switch bypasses the permission refusal): fixed. A looser folder or key file is refused on every route, and a looser folder with no key file is refused, not switched.
- adversarial 4 (child diagnostics): fixed. `op` stderr is never printed, and the CLI failure message carries only exit, subtype and API status.
- adversarial 5 (lookup failure taken as absence): fixed. Only 1Password's not-found messages mean absent; any other failure fails the entry.
- adversarial 6 (concurrent misses): the double payment is fixed with a per-question lock (256 stripes), so a second asker reads the first's cache. Different questions running at once can still pass $180 by the cost of the calls in flight (cents each); the switch is a soft budget guard, so that is accepted.
- adversarial 7 (cancelled fallback): fixed. The judge turns SIGTERM into an exit that kills the fallback's group, and the design worker sends SIGTERM before SIGKILL.
- integration 1 (`--governing`): fixed; the design file is passed as `--governing`, and a missing prompt file stops the dispatch.
- integration 2 (same design twice): fixed; one job per hash per event.
- integration 3 (earlier review delivered): fixed; findings come only from this pass's transcript or the bytes it appended, and a failed pass is reported as not completed.
- integration 4 (standalone design dropped): fixed; the writer gets a notice that the design names no section.
- source-defect 1 (`format`, `True == 1`): fixed; `format` is refused and `enum`/`const` compare as JSON.
- source-defect 2 (bootstrap `ANTHROPIC_API_KEY`): fixed; refused for the bootstrap too.
- source-defect 3 (switch cannot be undone): fixed; `judge.py --reset-switch` clears it and counts spend from a baseline.
- consistency 1 (`conclave-op`): that rule is the Codex rules' (`global/codex/rules/codex.md`), which this script does not fall under, but the default now prefers `conclave-op` when it is on PATH.
- consistency 2 (second secret in a file): fixed; `--check` and the rebuild refuse it.
- consistency 3 (vault item ID in the tracked template): not changed, by the owner's decision of 2026-11-28. `global/` is owner material that moves into the private overlay as a whole under D06 T03 §6; the template holds references, never values.
- quality 1 (Conclave route test): fixed; the fake `review-prompt.py` refuses without `--governing` and writes the prompt only with it.
- quality 2 (non-object fallback JSON): fixed; it fails as documented.
- quality 3 (seen list full): fixed; the hook saves when the list's content changes.
- optimization 1 (ledger rewrite): fixed; calls go to an append-only `mechanics-calls.jsonl`, the state file stays small, and the repository name is read before any lock.
