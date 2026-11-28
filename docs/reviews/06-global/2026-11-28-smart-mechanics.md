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

## Round 2: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-28T18:55:55Z
- Candidate: a3c3a6e8498c799e81646a5cb9d112046d4e4ecc
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 39
- Digest: b622c079c6c3da45

## Adversarial: needs-attention

1. **P1. A malformed trust list authorizes unrelated checkouts.** `plugins/agy/powertools/hooks/design_watch.py:142` iterates `roots` without checking that it is a list. **Path:** An operator enters one absolute path as a JSON string. The `/` character becomes a trusted filesystem root, allowing the hook to launch a checkout’s dispatcher outside the intended directory. **Evidence:** Ran a read-only probe against the candidate with `{"roots":"D:/projects"}`. `is_trusted(Path("D:/elsewhere"), trusted_roots())` returned `True`.
2. **P1. A cache hit bypasses the required permission refusal.** `global/mechanics/judge.py:644` returns a cached answer before reaching the secrets check at line 653. **Path:** After a successful judgment, a restore or permissions change makes the secrets folder or key readable by others. Repeating the original request still authorizes the caller to act. **Evidence:** Ran `_answer` with a valid cached answer and an instrumented `read_api_key`. The result was `cached exit: 0 permission checks: 0`. The handover requires the judge to refuse a looser folder or file.
3. **P2. Concurrent hook events can dispatch the same plan twice.** `plugins/agy/powertools/hooks/powertools_hook.py:1219` loads session state before the worker launch, and line 1213 saves the new hash afterward. **Path:** Two overlapping tool completions in one conversation observe the same plan artifact. **Evidence:** Traced both processes loading the old `design_seen`, passing the hash check at `design_watch.py:171`, and launching workers before either state update is visible. Atomic replacement of the state file does not make the check and launch exclusive. Both workers can request a paid review.
4. **P2. Validation errors can copy model output into a log.** `global/mechanics/judge.py:222` includes an unexpected property name verbatim in the error. **Path:** A malformed backend answer uses text copied from the supplied evidence as a property name. If that text contains a credential, the failure diagnostic exposes it. **Evidence:** Traced the property name through `judge.py:311` to stderr, then through `plugins/agy/powertools/hooks/design_watch.py:310` and its `run_job` diagnostic at line 458 to the worker log. A synthetic marker used as an unexpected key reproduces the disclosure without using a credential.

## Integration: needs-attention

1. **P1. The reviewer receives a different design from the one identified by the review hash.** `plugins/agy/powertools/hooks/design_watch.py:350` silently writes only the first 60,000 characters. **Path:** A writer submits a longer plan with a requirement or verification step near its end. **Evidence:** Traced the full-text digest at line 171 to the dispatch record at line 373, while the governing file supplied at line 403 contains only the prefix. A 60,001-character plan reproduces the mismatch. The reviewer cannot inspect the final character, and the file cannot verify against the advertised digest.
2. **P2. One conversation can receive another conversation’s findings.** `plugins/agy/powertools/hooks/design_watch.py:410` records the shared section file’s size before dispatch, then reads everything appended since that offset at line 417. **Path:** Two sessions review different revisions of the same TODO section concurrently. **Evidence:** Traced both workers recording offset N. If the second review appends before the first worker reads, that worker reads both reviews and delivers the last 6,000 characters to its own inbox. The offset identifies a time interval, not the worker’s review.
3. **P2. Inbox delivery can lose a completed review.** `plugins/agy/powertools/hooks/design_watch.py:223` reads a renamed inbox while workers append without a shared lock at line 83. **Path:** On POSIX, a worker opens the inbox just before `PreInvocation` renames it, then writes after the hook has read it. **Evidence:** Traced the writer’s open descriptor continuing to refer to the renamed file. The hook unlinks that file after reading, so the late message appears in neither the delivered batch nor the next inbox. A read error after a successful rename also reaches the same unlink.

## Source-defect: needs-attention

1. **P1. The judge accepts malformed JSON as a valid answer.** `global/mechanics/judge.py:306` accepts Python’s nonstandard `NaN` literal, and the numeric range check at line 233 accepts it. **Path:** A malformed backend answer supplies `NaN` in a numeric decision field. The caller receives a successful answer where the handover requires fallback. **Evidence:** Ran `parse_answer` with `{"n":NaN}` against a numeric property with `maximum: 1`. It returned `{'n': nan}`. The success path serializes it back to `NaN`, which strict JSON consumers reject.
2. **P2. Malformed caller schemas escape the documented bad-request handling.** `global/mechanics/judge.py:127` converts the supplied type list to a set before validating its members. **Path:** A caller constructs a schema with an object in the type list. **Evidence:** Ran `check_schema({"type":[{}]})` and observed `TypeError`. `run` catches only `BadRequest` at line 627, so this input produces a traceback instead of the documented exit 2 diagnostic.

## Consistency: needs-attention

1. **P1. Secret synchronization can change a credential and still report equality.** `global/secrets/secretfile.py:139` strips the assignment, and line 141 strips the value again. **Path:** A vault credential has significant leading or trailing whitespace. Rebuild writes a different credential, and `--check` subsequently reports it matches the vault. **Evidence:** Ran `parse_env` on `KEY= first  ` and `KEY=first`. The returned mappings compared equal. `global/secrets/secrets-sync.py:116` applies the same normalization to `op inject` output before rebuilding or comparing.
2. **P2. Duplicate assignments evade the one-secret-per-file check.** `global/secrets/secretfile.py:141` overwrites an earlier assignment with the same name. **Path:** An operator appends a replacement credential to an existing file, leaving the old credential above it. **Evidence:** Traced `KEY=old` followed by `KEY=current` through `parse_env` to the single mapping consumed by `global/secrets/secrets-sync.py:151`. With `current` in the vault, `--check` succeeds and rebuild leaves both credential values on disk, contrary to `global/README.md`’s second-assignment refusal.

## Quality: needs-attention

1. **P2. The trust-boundary regression bypasses the production parser.** `tests/test_agy_design_watch.py:270` passes preconstructed `Path` lists directly to `observe`. **Path:** The deployed hook reads the operator’s `design-watch.json`, which is where the P1 trust expansion occurs. **Evidence:** Traced the test’s `roots=[elsewhere]` and `roots=[]` calls past `trusted_roots()`. Both assertions still pass with the parser that accepted the unrelated checkout in the read-only probe.

## Optimization: needs-attention

1. **P3. Every observed event rereads and hashes the entire unchanged plan on the synchronous hook path.** `plugins/agy/powertools/hooks/design_watch.py:116` reads the artifact before line 171 can reject an already-seen hash. **Evidence:** Ran 100 `PreInvocation` observations with one previously seen 60,000-character artifact and an instrumented reader. The result was 100 full reads and 6,000,000 characters rehashed, with zero jobs started. This measures redundant work. The governing documents specify no wall-clock target.

LENS adversarial: findings  
LENS integration: findings  
LENS source-defect: findings  
LENS consistency: findings  
LENS quality: findings  
LENS optimization: findings  
HIGHEST: P1  
OVERALL: needs-attention

## Writer note: round 2 dispositions

- adversarial 1 (malformed trust list): fixed; only a JSON list of absolute folder names is trusted, never a string, a relative path or a filesystem root. Test: `test_the_trust_file_parser_trusts_only_a_list_of_absolute_folders` (drives the real parser).
- adversarial 2 (cache hit skips the permission refusal): fixed; the secrets check runs before the cache.
- adversarial 3 (overlapping events): fixed; each design is claimed with an exclusive create under the hook data folder before a worker starts.
- adversarial 4 (property name echoed): fixed; the error names no answer key.
- integration 1 (truncated design): fixed; the design file holds the whole plan the digest names.
- integration 2 (shared findings file): fixed; dispatches for one section run one at a time under a lock, so the appended bytes are this pass's.
- integration 3 (inbox race): fixed; workers append and the hook drains under one lock, and a failed read leaves the inbox in place.
- source-defect 1 (`NaN`): fixed; non-JSON constants fail the answer.
- source-defect 2 (malformed type list): fixed; it is a bad request (exit 2).
- consistency 1 (stripped values): fixed; values are kept byte for byte.
- consistency 2 (duplicate assignment): fixed; a name assigned twice is refused.
- quality 1 (parser bypassed in the trust test): fixed with the parser test above.
- optimization 1 (P3, rehashing an unchanged plan): fixed; the artifact is read only when its size or modification time moved.

## Round 3: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-28T19:02:34Z
- Candidate: c261695a1664c121ee8d00d9718313e788d70032
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 39
- Digest: 9f3eac2c929b38be

## Adversarial

1. **P1. A configured trust folder can resolve to an entire drive.** `plugins/agy/powertools/hooks/design_watch.py:195` rejects a filesystem root before resolving the path. **Path:** An operator supplies an absolute folder containing `..`, or a directory link whose target is a root. **Evidence:** Ran a read-only `python -B -c` probe against `trusted_roots()` with a mocked configuration containing `D:/work/..`. It returned `[WindowsPath('D:/')]`, and `is_trusted()` returned `True` for the checkout. Any pinned checkout on that drive then passes the authorization check for automatic execution of its dispatcher.
2. **P1. A secret can reach the worker log through the judge’s explanation.** `plugins/agy/powertools/hooks/design_watch.py:513` prints `why` to the job log opened at line 258. **Path:** A submitted plan contains a credential and the judge quotes that excerpt in its schema-valid `reason`. **Evidence:** Traced a negative classification through lines 372–376 and 513. The reason is copied verbatim into the log. Replay also prints the first 90 characters of the plan at line 563, independently of the judge’s answer.
3. **P2. A transient launch failure permanently consumes a design.** `plugins/agy/powertools/hooks/design_watch.py:244` creates the exclusive claim before writing the job or starting its worker. **Path:** A full disk or Windows sharing violation prevents the job write, or process creation fails. **Evidence:** Traced lines 229–251 and `plugins/agy/powertools/hooks/powertools_hook.py:1209`. The hook catches the failure and saves the digest as seen. Even with fresh session state, the surviving claim causes the next observation to skip the job. Submitting the same design after recovery cannot start its review.
4. **P2. A shared temporary filename races across conversations.** `plugins/agy/powertools/hooks/design_watch.py:401` uses `<digest>.md.tmp` for every worker reviewing identical plan text. **Path:** Two sessions submit the same design for different repositories or sections. Their section locks differ, while their design path is shared. **Evidence:** Traced lines 399–405 and 520–523. Both workers can open the same temporary file, after which one worker’s `os.replace` removes the source the other needs. The losing worker exits without notifying its session.

## Integration

1. **P1. The Conclave route cannot review a revised design after the first plan pass.** `plugins/agy/powertools/hooks/design_watch.py:465` sends every revision through `--kind plan` using the same section receipt. **Path:** A writer revises a design in response to the first reviewer’s findings. **Evidence:** Traced the second digest through lines 239–251 and 452–467 to `scripts/review-dispatch.py:1416`, where the three-pass policy refuses a second plan pass. The hook then tells the writer to dispatch that same pass manually at line 496. Repeating the command hits the same refusal.
2. **P1. Rebuild can silently truncate a vault credential and then verify the damaged copy as correct.** `global/secrets/secrets-sync.py:116` parses injected output as independent assignments and selects only the first line’s value. **Path:** A vault field contains a multiline credential, or a pasted value includes a newline and continuation text. **Evidence:** Ran a read-only `python -B -c` probe of `parse_env('VALUE=first\nsecond\n')`. It returned `{'VALUE': 'first'}`. Rebuild writes that shortened value at line 193, and `--check` compares against the same shortened vault read at lines 214–226. A one-line file format needs to refuse an unrepresentable value before replacing the local file.
3. **P1. A case-only filename difference can overwrite the bootstrap token on Windows.** `global/secrets/secrets-sync.py:69` compares template filenames as case-sensitive strings. **Path:** An operator edits the template and gives an entry the bootstrap filename with different capitalization and the same variable name. **Evidence:** Traced template acceptance at lines 58–71, the initial bootstrap read at line 96, and replacement at line 193. On a normal case-insensitive Windows directory, both names designate the same file. The current run retains the original token in memory, while the next run reads the replacement. The same comparison allows two ordinary entries to overwrite each other.

## Source-defect

1. **P2. The documented model override defeats the handover’s model pin.** `global/mechanics/judge.py:280` treats `claude-opus-5-5` as a default. **Path:** A caller uses the optional `model` field documented in `global/README.md:100`. **Evidence:** Ran a read-only `python -B -c` probe of `parse_request()` with `model="claude-sonnet-5"`. It returned `claude-sonnet-5`, which line 381 passes directly to the API. The implementation and README agree with each other but deviate from the supplied governing rule.
2. **P2. A successful judge call can return invalid JSON.** `global/mechanics/judge.py:311` rejects literal `Infinity` but accepts a JSON number whose exponent overflows Python’s float. **Path:** An API response supplies `1e400` for a schema field of type `number`. **Evidence:** Ran `parse_answer('{"x":1e400}', schema)` followed by the same `json.dumps` used for output. The observed result was `{"x": Infinity}`. Lines 715–719 can cache that value and report success to a caller whose strict JSON decoder rejects it.

## Consistency

1. **P2. The judge and bootstrap reader accept files that secret sync rejects.** `global/secrets/secretfile.py:161` selects the requested variable from any number of assignments. **Path:** An operator combines two distinct secrets in the mechanics key file or bootstrap file. **Evidence:** Traced the mechanics read at `global/mechanics/judge.py:358` and bootstrap read at `global/secrets/secrets-sync.py:96`. Both accept the requested value alongside a second assignment. The ordinary sync reader explicitly refuses the same contents at `global/secrets/secrets-sync.py:151`. The one-secret-per-file rule therefore depends on which consumer opens the file.
2. **P2. Malformed schemas escape the documented bad-request handling.** `global/mechanics/judge.py:139` constructs `set(required)` before checking that the elements are property names. **Path:** A caller submits a malformed request with `"required":[[]]`. **Evidence:** Ran `check_schema()` with that input and observed `TypeError: cannot use 'list' as a set element`. `run()` catches only `BadRequest` at line 632, so the CLI produces a traceback instead of its documented exit 2 diagnostic. Wrongly typed limits likewise pass `check_schema` and reach comparisons at lines 228–235.

## Quality

1. **P2. The Conclave route test substitutes success for the dispatcher contract that rejects revisions.** `tests/test_agy_design_watch.py:104` supplies a fake dispatcher that appends findings and returns a configured exit code. **Path:** The production route sends a second design to a section with an existing plan receipt. **Evidence:** Traced the fake and the assertions beginning at line 227. They verify arguments for one dispatch but never exercise the existing-receipt decision at `scripts/review-dispatch.py:1416`. The revision failure therefore passes the route test. Exercising the real scheduling decision needs no live reviewer.

## Optimization

1. **P2. The hook still rereads and hashes an unchanged plan on every invocation after a metadata-only change.** `plugins/agy/powertools/hooks/powertools_hook.py:1212` saves state only when `design_seen` changes. **Path:** An editor rewrites an artifact with identical text, or the artifact appears after `exit_plan_mode` already supplied that text. `plan_sources()` updates `plan_stat`, but the known digest leaves `design_seen` unchanged. **Evidence:** Ran a read-only `python -B -c` probe through `_watch_design()` with a known digest, fresh state loaded per invocation, and instrumented reads and saves. Five invocations produced `reads 5 saves 0`. The regression test retains one mutable state object across events, so it misses the production persistence boundary.

LENS adversarial: findings  
LENS integration: findings  
LENS source-defect: findings  
LENS consistency: findings  
LENS quality: findings  
LENS optimization: findings  
HIGHEST: P1  
OVERALL: needs-attention

## Writer note: round 3 dispositions

- adversarial 1 (`..` or a link to a root): fixed; each root is resolved before the root check.
- adversarial 2 (judge reason in the worker log): fixed; the log and the replay print only the verdict word, never the judge's reason or plan text.
- adversarial 3 (claim kept after a failed launch): fixed; the claim and the seen hash are given back when the job write or launch fails.
- adversarial 4 (shared temporary name): fixed; the design file is written through `mkstemp`.
- integration 1 (revised design on the Conclave route): the route now matches the repository's own schedule instead of being patched around it. A section whose findings file already holds a plan review is not sent a second plan pass, and the writer is told the revision goes to the next pass the schedule allows. The Impossible OS route still sends every new design, as its dispatcher accepts repeated plan passes. Test: `test_a_revised_design_after_a_conclave_plan_review_is_not_sent_again`.
- integration 2 (multiline vault value): fixed; refused before anything is written or compared.
- integration 3 (case-only twin of the bootstrap): fixed; file names compare without case.
- source-defect 1 (model override): not changed. The owner's handover says "a use may name another model in its config"; the default stays `claude-opus-5-5`.
- source-defect 2 (`1e400`): fixed; an overflowing number fails the answer.
- consistency 1 (second secret in the key or bootstrap file): fixed in `read_private_value`, which every reader uses.
- consistency 2 (malformed `required` and limits): fixed; both are bad requests.
- quality 1 (Conclave revision untested): fixed with the test above.
- optimization 1 (metadata-only change rereads every time): fixed; the hook saves when `plan_stat` changes too.

## Round 4: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-28T19:12:29Z
- Candidate: 9a6979f0ed01a4958c3444126963da2c3ed567e1
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 47
- Digest: ce4d376b529f21c3

## Adversarial

**Verdict: needs-attention**

1. **P1. Backup can copy the bootstrap token into a new vault item.** `global/secrets/secrets-sync.py:168` excludes known filenames using case-sensitive equality, although template validation compares them without case. **Path:** On Windows, the bootstrap file has different capitalization on disk. Windows opens it successfully to authenticate `op`, but `--backup` then classifies that same file as an unreferenced secret. **Evidence:** Ran a read-only `python -B` probe of `unreferenced()` with the directory entry `OP-SERVICE-ACCOUNT-TOKEN.env` and the template name `op-service-account-token.env`. It returned the bootstrap filename. Lines 247, 283 and 292 then read its value, create a vault item and add an entry that line 69 rejects on the next invocation.
2. **P2. Concurrent backups can lose template entries or leave a partial template.** `global/secrets/secrets-sync.py:84` gives every writer the same `.tmp` path. **Path:** Two `--backup` processes overlap, each after loading its own snapshot of the template. **Evidence:** Traced lines 83–86 and 291–295. Both processes can update the vault before either saves the template. One can overwrite the other's entries. On POSIX, if both open the temporary file before the first rename, the second can still write to the inode now installed as the live template. Its subsequent `os.replace` then fails.

## Integration

**Verdict: needs-attention**

1. **P1. A failed plan review is reported as completed.** `plugins/agy/powertools/hooks/design_watch.py:462` treats any `## Plan review` heading as proof that the section received a review. **Path:** A reviewer times out or returns no review, the dispatcher records `## Plan review: none`, and the writer submits a revised design. **Evidence:** Traced `scripts/review-dispatch.py:30–36` and `:679`, which explicitly support retrying a no-review pass. The hook matches that heading, sets `rc=0` and `skipped=True`, and tells the writer at `design_watch.py:466` to proceed to the post-build round. The required pre-build review never happened.
2. **P2. An artifact-only design does not retry after worker launch fails.** `plugins/agy/powertools/hooks/design_watch.py:165` records the artifact's size and modification time before launching the worker. **Path:** Antigravity writes `implementation_plan.md`, worker creation fails transiently, and the next `PreInvocation` observes the same file. **Evidence:** Traced lines 157–159, 165 and 253–259. Launch failure removes the claim and seen hash but retains `plan_stat`. `powertools_hook.py:1210–1216` persists the changed state, so the next event skips the artifact before it can reclaim the design. The retry test at `tests/test_agy_design_watch.py:290` resubmits the plan in tool arguments, bypassing the failing artifact path.
3. **P1. Rebuild silently changes a credential ending in a newline, and `--check` accepts it.** `global/secrets/secrets-sync.py:116` strips *all* trailing line endings when checking for a multiline vault value. **Path:** A vault field contains a credential copied with a trailing newline. `op inject` emits the value followed by the template's own newline. **Evidence:** Ran a read-only `python -B` probe of `Op.read()` with simulated stdout `KEY=marker\n\n`. It returned `marker`. Rebuild writes that shortened value at line 196, and check compares against the same shortened result at lines 217–229.

## Source-defect

**Verdict: needs-attention**

1. **P2. WSL silently falls back to bare `op`.** `global/secrets/secrets-sync.py:141` selects `op` whenever `conclave-op` is absent from `PATH`. **Path:** A WSL automation starts with a reduced `PATH` that contains the vendor CLI but omits the owner's wrapper directory. **Evidence:** Traced lines 139–144 and 315–322. The default route then performs reads and backup writes through bare `op`. The supplied WSL governing rule requires `/home/derickpayne/.local/bin/conclave-op` for every lookup and change. The new global README documents the conflicting behavior.

## Consistency

**Verdict: needs-attention**

1. **P1. The judge still accepts a mechanics key file containing a second secret.** `global/mechanics/judge.py:369` selects `KEY_VAR` directly from `read_private_env()`, bypassing the single-variable check at `global/secrets/secretfile.py:162`. **Path:** An operator places the mechanics key and another credential in the same private `.env` file, then runs the judge. **Evidence:** Ran a read-only `python -B` probe of `read_api_key()` with the parsed assignments for the mechanics key and `SECOND`. It returned the mechanics key. Secret sync rejects the same layout at `global/secrets/secrets-sync.py:154`. This contradicts the one-secret rule and the round-three disposition that every reader uses `read_private_value()`.

## Quality

**Verdict: needs-attention**

1. **P2. The regression test for the judge's key-file refusal never calls the judge's reader.** `global/tests/test_judge.py:446` calls `secretfile.read_private_value()` directly. **Path:** The production reader bypasses that helper, as it does at this tip, while the test continues to pass. **Evidence:** Traced the test at lines 442–446 and the production call at `global/mechanics/judge.py:661` to `read_api_key()` at line 369. The read-only probe above confirmed the divergence. Exercising the judge entry point and checking that neither backend was called would catch this regression.

## Optimization

**Verdict: needs-attention**

1. **P3. An ordinary API cache miss rewrites the spend ledger twice.** `global/mechanics/judge.py:685` unconditionally saves the ledger before calling the API, even when the key, switch and spend state are unchanged. After the response, lines 716–717 and 589–592 save it again. A successful uncached call below the switch threshold therefore performs two atomic state-file replacements against the README's stated one small state write per call. The first save is needed only when the switch state changes.

LENS adversarial: findings  
LENS integration: findings  
LENS source-defect: findings  
LENS consistency: findings  
LENS quality: findings  
LENS optimization: findings  
HIGHEST: P1  
OVERALL: needs-attention

## Writer note: round 4 dispositions

- adversarial 1 (bootstrap under another case backed up): fixed; `unreferenced` compares names without case.
- adversarial 2 (concurrent backups): fixed; `--backup` takes an exclusive lock beside the template and rereads it under the lock, and the template is written through `mkstemp`.
- integration 1 (`## Plan review: none` read as done): fixed; only a returned plan review skips the pass.
- integration 2 (artifact retry after a failed launch): fixed; a failed launch also forgets the artifact's stamp.
- integration 3 (credential ending in a newline): fixed; only the template's own newline is removed, and any other line break is refused.
- source-defect 1 (`conclave-op` off PATH): fixed; on POSIX the default also finds `~/.local/bin/conclave-op` before bare `op`.
- consistency 1 (judge key file with a second secret): fixed in `read_api_key`. Test now drives the judge entry point (quality 1).
- optimization 1 (P3, two state writes): fixed; the state is written before the call only when the switch changes.

## Round 5: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-28T19:18:28Z
- Candidate: a50bb488eea7a6bda6efffbd8c204b6f8262b3ac
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 38
- Digest: 9fd4aae39ed5a390

## Adversarial

1. **P1. An unlisted TODO value reaches the worker log.** `plugins/agy/powertools/hooks/design_watch.py:388` includes the model-supplied `todo` in the diagnostic. Line 534 prints everything before the first colon. This diagnostic has no colon, so it prints the entire value. **Path:** The judge returns a schema-valid answer that copies plan text into `todo` instead of selecting a listed path. Any credential in that text reaches the log. **Evidence:** Ran `python -B` against `run_job()` with a synthetic unlisted TODO. The worker printed `the judge named no listed section ('SYNTHETIC_MARKER' section 1)`. Replay uses the same formatting at line 583.

2. **P2. A crash can permanently suppress a design that never reached a worker.** `plugins/agy/powertools/hooks/design_watch.py:247` creates a persistent claim before writing the job or starting the worker. **Path:** Antigravity or the host stops between claim creation and worker launch. **Evidence:** Traced lines 247–257. On restart, the next event for that conversation and digest takes the `FileExistsError` branch and skips dispatch. Only the original process’s exception handler removes a failed claim.

## Integration

3. **P1. Vault sync can shorten a credential and then report it matches.** `global/secrets/secrets-sync.py:120` uses universal-newline decoding before line 134 removes the template newline. On POSIX, a value ending in carriage return followed by the template’s line feed becomes one newline. Separately, `secretfile.parse_env()` splits on more separators than `Op.read()` rejects. **Path:** An owner imports a credential containing a trailing carriage return or an embedded line separator. **Evidence:** Ran `python -B` against `Op.read()` with a text-mode pipe simulation. `KEY=marker\r\n` returned `marker`, and `KEY=first\x0bsecond\n` returned `first`. Rebuild writes that result at line 217. `--check` uses the same shortened result at line 238 and accepts it.

4. **P2. A failed launch still loses a plan delivered through both normal sources.** `plugins/agy/powertools/hooks/design_watch.py:226` retains the submitted plan as the source when the artifact has identical text. **Path:** Antigravity writes `implementation_plan.md` and submits the same text through `exit_plan_mode`, then worker launch fails. **Evidence:** Traced lines 141–165, 226–229 and 257–260. Reading the artifact sets `plan_stat`, but rollback clears it only when the retained source is the artifact. On the next `PreInvocation`, the submitted argument is gone and the unchanged artifact is skipped.

5. **P2. An API answer can consume the subscription’s one-time notification.** `global/mechanics/judge.py:720` marks the switch reported whenever an answer exists and the shared ledger contains a switch. **Path:** Two different questions are in flight. One takes the credit fallback while an already-started API call finishes. **Evidence:** Traced lines 693–709 and 715–736. If the fallback fails and records the switch first, the successful API call returns exit 3 and claims it used the subscription. The next actual subscription success returns exit 0.

## Source-defect

6. **P2. The design hook discards the required fallback notification.** `global/README.md:109` assigns the caller responsibility for telling the operator on exit 3. **Path:** The design hook receives the first successful subscription answer after a credit, spend or missing-key switch. **Evidence:** Traced `plugins/agy/powertools/hooks/design_watch.py:376`. It handles exits 0 and 3 identically and drops successful stderr. At `global/mechanics/judge.py:721` the judge has already marked the notice reported, so later calls cannot deliver it.

## Consistency

7. **P2. WSL can invoke bare `op` when the required wrapper is missing.** `global/secrets/secrets-sync.py:162` falls through to `shutil.which("op")`. **Path:** A WSL installation has the 1Password CLI installed while `conclave-op` is missing. **Evidence:** Traced lines 158–165 and 336–345. The default invocation passes the bare executable to `Op` and proceeds with vault operations. The supplied WSL rule requires every lookup and change to use the Conclave wrapper.

## Quality

8. **P2. The unlisted-TODO regression test passes while rejected model text reaches the log.** `tests/test_agy_design_watch.py:200` already supplies an unlisted TODO. **Path:** The rejection path leaks that string while correctly declining dispatch. **Evidence:** Traced assertions at lines 214–217. They check calls, ledger and inbox, but never capture worker output. The read-only probe in finding 1 demonstrated the missed behavior.

## Optimization

9. **P3. Every Windows cache hit repeats two external permission-check commands.** `global/mechanics/judge.py:366` checks the secrets directory, and `global/secrets/secretfile.py:153` checks it again while reading the key. A read-only `python -B` call-count probe observed checks for `folder, folder, key-file`. Each directory check launches both `icacls` and `whoami`. This costs six process launches for two paths before the cache lookup at `judge.py:670`. No latency target was supplied.

LENS adversarial: findings  
LENS integration: findings  
LENS source-defect: findings  
LENS consistency: findings  
LENS quality: findings  
LENS optimization: findings  
HIGHEST: P1  
OVERALL: needs-attention

## Writer note: round 5 dispositions

- adversarial 1 (unlisted TODO in the worker log): fixed; every worker and replay diagnostic is a fixed phrase. Test: `test_nothing_the_judge_wrote_reaches_the_worker_log` captures the worker output (quality 8).
- adversarial 2 (crash between claim and launch): fixed; a claim is `pending` until its worker launches, and a pending claim older than five minutes is taken over once.
- integration 3 (carriage return and other separators): fixed; `op` output is read as bytes, only its own final newline is removed, and any line separator `str.splitlines` knows is refused.
- integration 4 (rollback with both sources): fixed; a failed launch always forgets the artifact stamp.
- integration 5 (API answer takes the switch notice): fixed; only an answer from the subscription marks the switch reported.
- source-defect 6 (exit 3 dropped by the hook): fixed; the design worker puts a notice for the operator in the session inbox.
- consistency 7 (bare `op` on WSL): fixed; on WSL and Linux the sync requires `conclave-op` unless `--op` names another.
- optimization 9 (P3, repeated permission checks): fixed; the key path checks the folder and the file once each.

## Round 6: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-28T19:26:18Z
- Candidate: 006aa6205fd274036022fafb18037bb0c076cda2
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 52
- Digest: 311b2d98eac2c1ab

## Adversarial

**Verdict `needs-attention`**

1. **P1. A plan artifact link can send an unrelated private file to the judge.** `plugins/agy/powertools/hooks/design_watch.py:154` follows links when inspecting `implementation_plan.md`, and line 161 reads the target as plan text. **Path:** An agent or tool leaves a linked artifact in a session working in a trusted, pinned checkout. The checkout trust check covers the repository, while the artifact lives elsewhere. **Evidence: traced.** With a link to a harmless marker file, the next `PreInvocation` reads the marker, line 252 persists it in the job, and lines 355-359 put it in the judge request. No plan submission is required.

2. **P2. A dispatcher error can put a secret into the conversation.** `plugins/agy/powertools/hooks/design_watch.py:521` copies the tail of raw dispatcher stdout and stderr into `findings`. Lines 543-551 then queue that text for the session. The shell-dispatch route does the same at line 478. **Path:** A supported dispatcher or its child exits unsuccessfully and includes sensitive request or configuration text in its diagnostic. **Evidence: traced.** Return a nonzero exit with a harmless marker on stderr from either dispatcher. The next `PreInvocation` delivers the marker to chat. The judge’s fixed-message handling does not cover this path.

## Integration

**Verdict `needs-attention`**

3. **P1. Backup reports success after discarding part of a local credential.** `global/secrets/secretfile.py:143` silently skips a non-comment line that does not match `NAME=value`. `global/secrets/secrets-sync.py:281` then backs up the shortened value and verifies it against the same shortened string. **Path:** An operator pastes a multiline credential into a new secret file and runs `--backup` before relying on the vault for recovery. **Evidence: ran.** A read-only `python -B -` probe called `backup()` with an in-memory fake vault and a dummy file containing `TOKEN=first\nsecond\n`. It printed `backed up: dummy.env`, returned `0`, and stored only `first`.

4. **P2. A failed first launch loses the second design in the same event.** `plugins/agy/powertools/hooks/design_watch.py:232` marks every fresh digest seen before launching any worker. On failure, line 257 removes only the current digest and line 259 exits the loop. **Path:** `exit_plan_mode` supplies a plan, the on-disk artifact contains a different revision, and the first worker fails to start. **Evidence: ran.** A `python -B -` probe called `observe()` with those two sources, made the first launch raise `OSError`, then repeated the event with a working launcher. The result was `jobs on retry ['first']`. The artifact revision never launched.

5. **P2. An early retry defeats stale-claim recovery.** `plugins/agy/powertools/hooks/design_watch.py:246` leaves the digest in `design_seen` when `_claim()` declines a still-fresh pending claim. **Path:** A hook process dies after creating its claim but before starting the worker. Another session event arrives within the five-minute grace period. **Evidence: traced.** The second event adds the digest at line 233, skips the launch at line 247, and persists that state through `powertools_hook.py:1212`. After five minutes, the seen check at `design_watch.py:228` prevents `_claim()` from ever reconsidering the unchanged plan.

6. **P2. A malformed judge reply can authorize a review.** `plugins/agy/powertools/hooks/design_watch.py:409` tests truthiness, and line 414 tests tuple membership using Python equality. **Path:** A configured judge executable returns exit 0 with valid JSON of the wrong shape. The hook explicitly supports an alternative executable through `CONCLAVE_JUDGE`. **Evidence: ran.** A `python -B -` probe passed `ask_judge()` a reply with `"is_design":"false"` and `"section":true` for a listed section numbered `1`. It returned `({'todo': 'todo/example.md', 'section': True, 'reason': ''}, 'design')`, allowing dispatch where the handover requires fallback.

## Source-defect

**Verdict `needs-attention`**

7. **P2. The kit plan gives incompatible instructions for exit 3.** `todo/06-global/TODO-05-smart-mechanics-kits.md:52` requires `ask()` to discard every nonzero exit. Line 56 requires it to return the answer on exit 3. **Path:** A kit implementer follows the first `Done when:` and drops the first successful subscription answer. **Evidence: traced.** `global/mechanics/judge.py:736` returns `EXIT_SWITCHED` with the validated answer, and the design hook at `plugins/agy/powertools/hooks/design_watch.py:399` both processes the notice and accepts that answer. No implementation can satisfy both checklist statements.

8. **P2. The schema validator rejects valid integer answers and accepts invalid length constraints.** `global/mechanics/judge.py:189` checks the Python representation of an integer, so a JSON number with zero fractional part can fail. Line 143 also accepts negative or fractional length and item-count limits. **Path:** A caller supplies a JSON Schema, or a backend emits `1.0` for an integer field. **Evidence: ran.** With `python -B -`, `validate(1.0, {'type':'integer'})` returned `['answer is not integer']`, while `check_schema({'type':'string','minLength':-1})` returned normally. The former discards a valid answer and the latter lets a malformed request reach a backend.

## Consistency

**Verdict `needs-attention`**

9. **P2. `--check` can certify a secrets folder that contains credentials with no vault reference.** `global/secrets/secrets-sync.py:197` filters the directory inventory by a case-sensitive `.env` filename pattern before checking for missing references. **Path:** An operator places `Extra.ENV` or `new-key.txt` in the secrets folder. Both are ordinary filenames on the supported systems. **Evidence: ran.** A `python -B -` probe supplied those directory entries to `unreferenced()` and received `[]`. Lines 234-236 therefore record no failure for either file, contrary to the `--check` contract in `global/README.md:69`. Backup uses the same filtered inventory.

## Quality

**Verdict `needs-attention`**

10. **P2. The stale-claim regression test passes while session recovery is broken.** `tests/test_agy_design_watch.py:247` calls `_claim()` directly on manually aged files. **Path:** The crash and early retry in finding 5 pass through `observe()` and persist session state, which the test bypasses. **Evidence: traced.** The assertions at lines 253-259 all pass even when `design_seen` permanently suppresses a retry. The regression needs to exercise an event before expiry and another after expiry with the same session state.

## Optimization

**Verdict `approve`**

LENS adversarial: findings  
LENS integration: findings  
LENS source-defect: findings  
LENS consistency: findings  
LENS quality: findings  
LENS optimization: clean  
HIGHEST: P1  
OVERALL: needs-attention

## Writer note: round 6 dispositions and redesign

Four classes returned for the third time or more, so their mechanisms were replaced instead of patched again (global rules section 7):

- Design-watch bookkeeping (round 2 to 6: duplicate launches, lost retries, stale claims). Replaced: the claim file per conversation and design is the one record (`claimed`, `launched`, `busy`); a design enters the session's `design_seen` cache only once its worker launched, and the artifact stamp is saved only when every design of the event is settled. A failed or raced launch leaves the design to the next event, and the event's other designs go on. Covers adversarial 4 and 5 and quality 10 (`test_a_failed_first_launch_never_loses_the_second_design`, `test_a_busy_claim_is_retried_through_observe_once_it_goes_stale`).
- Lenient secret parsing (round 2 to 6). Replaced: `parse_env` refuses any line that is neither `NAME=value` nor a comment, and every file in the folder counts toward `--check`, whatever its name or case. Covers integration 3 and consistency 9.
- Child text in logs or chat (round 1, 3, 5, 6). Replaced: no child stdout or stderr is copied anywhere; findings come only from a completed pass's transcript or record, and a failure names its exit and transcript path. Covers adversarial 2.
- Judge answer shape (round 2, 3, 6). Replaced: the design answer is type-checked as JSON (`is_design` a boolean, `todo` a string, `section` an integer, never a boolean). Covers integration 6.

Single findings:
- adversarial 1 (linked artifact): fixed; the artifact is read only when it is a plain file (`lstat`).
- source-defect 7 (TODO-05 exit 3): fixed in `D06 T05 §1`.
- source-defect 8 (integer `1.0`, negative limits): fixed.

## Round 7: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-28T19:34:32Z
- Candidate: c5bd442d178b100405b8402989e482c7d319cc2e
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 38
- Digest: d46109b88f0e4ec0

### Adversarial: needs-attention

1. **P2. Two hooks can both take over the same stale claim.** `plugins/agy/powertools/hooks/design_watch.py:297`. **Path:** A hook dies with a pending claim. After five minutes, two events for the same conversation observe the unchanged plan. **Evidence: traced.** Both callers can read the old claim at line 289. The first unlinks it and creates a fresh claim at line 286. The second then unlinks that *fresh* claim using its earlier stale decision. Both callers can reach the worker launch at line 262. On the `codex-dispatch` route, the section lock serializes the duplicate reviews but does not suppress the second one.

2. **P2. Request text can crash the judge before it returns its documented bad-request result.** `global/mechanics/judge.py:297`. **Path:** A caller serializes text containing an unpaired surrogate, which Python can produce when decoding filesystem names on POSIX. **Evidence: ran.** A read-only `python -B -` probe called `run('probe', json.dumps(request))` with `question=chr(0xd800)`, empty evidence, and a valid object schema. `parse_request` accepted it. Cache-key encoding raised `UnicodeEncodeError` before the judge could return exit 2.

### Integration: needs-attention

3. **P2. The hook drops a section number its own judge accepts.** `plugins/agy/powertools/hooks/design_watch.py:434`. **Path:** The backend returns `1.0` for a listed section numbered `1`. **Evidence: ran.** A `python -B -` probe passed the same response through the real `judge.parse_answer` and `design_watch.ask_judge` functions with the hook’s schema. The judge accepted `1.0`. The hook returned `(None, 'malformed judge answer')`, suppressing dispatch. This directly conflicts with the integral-number behavior introduced in round 6.

4. **P2. A transcript path containing a space loses the reviewer’s findings.** `plugins/agy/powertools/hooks/design_watch.py:489`. **Path:** The shell dispatcher reports a transcript under a checkout or transcript directory whose name contains a space. **Evidence: ran** the candidate’s extraction expression on `[codex-dispatch] transcript: C:/Example Project/review.txt`. It returned `C:/Example`. **Traced:** The subsequent read failure is swallowed at line 496, and `deliver` reports the successful pass with `(no findings text)`.

### Source-defect: needs-attention

5. **P1. `--check` can report a clean secrets folder while a credential has no recovery copy.** `global/secrets/secrets-sync.py:200`. **Path:** The owner keeps a credential in `.env` or `.service.env`, alongside correctly synced entries. **Evidence: ran.** A `python -B -` inventory probe supplied a regular hidden credential file and a regular visible file. `unreferenced` returned only the visible file. The condition excludes *every* dot-prefixed filename, although the comment exempts atomic-write temporaries and `global/README.md` promises exit 1 for an unreferenced file. Both `check` at line 236 and `backup` at line 277 use this inventory. With only the hidden credential outstanding, neither reports it.

### Consistency: needs-attention

6. **P1. Backup can successfully write a template that every subsequent sync refuses.** `global/secrets/secrets-sync.py:331`. **Path:** A case-sensitive WSL secrets directory contains two new regular files, `A.env` and `a.env`. Both are legal on that filesystem. **Evidence: ran.** A `python -B -` probe exercised `backup` with those directory entries and an in-memory vault adapter. Backup returned `0` and appended both entries. Passing its resulting template to the real `load_template` produced `entry file 'a.env' is invalid, repeated or the bootstrap file`. The reader enforces case-insensitive uniqueness at line 72. The writer can perform vault writes before detecting that conflict.

7. **P2. Template comments can make rebuild write a secret file its own reader rejects.** `global/secrets/secrets-sync.py:79`. **Path:** A user-edited template contains a JSON comment string with an escaped carriage return, such as `"one\rtwo"`. **Evidence: ran.** A `python -B -` probe passed that template through `load_template`, `render`, and `secretfile.parse_env`. Template validation succeeded. Reading the rendered file raised `SecretError line 2 is neither NAME=value nor a comment`. With `"one\rSECOND=sample"`, the reader instead found two variable names. The template validator checks only `\n`, while the secret reader splits on all recognized line separators.

### Quality: needs-attention

8. **P3. The concurrency test name promises waiting, while its assertion requires immediate rejection.** `global/tests/test_secrets_sync.py:283`. The test pre-creates a lock, expects `--backup` to return exit 2, removes the lock itself, then starts a separate invocation. It never observes either invocation waiting. The test name misstates the behavior an operator can rely on.

### Optimization: needs-attention

9. **P2. An unrelated slow request can make a Windows cache hit fail.** `global/mechanics/judge.py:659`. **Path:** Two concurrent callers have different cache keys with the same first byte. One is running a slow API or subscription call. The other already has a cached answer. **Evidence: ran.** For use `probe`, empty evidence, and an object schema with `additionalProperties: false`, the questions `Question 3` and `Question 24` both selected lock `0e`. **Traced:** The judge acquires that lock before reading the cache at line 674 and holds it through the backend call. Windows gives up after 60 seconds at line 530, while a supported subscription call can run for 600 seconds. The second caller can therefore spend a minute waiting and receive exit 1 for an answer already on disk.

LENS adversarial: findings  
LENS integration: findings  
LENS source-defect: findings  
LENS consistency: findings  
LENS quality: findings  
LENS optimization: findings  
HIGHEST: P1  
OVERALL: needs-attention

## Writer note: round 7 dispositions

- adversarial 1 (two takers of a stale claim): fixed; claim decisions run under a per-claim lock. Test: `test_two_takers_of_a_stale_claim_never_both_win`.
- adversarial 2 (unpaired surrogate): fixed; such a request is a bad request (exit 2).
- integration 3 (`1.0` section): fixed; an integral float is the integer section.
- integration 4 (transcript path with spaces): fixed; the whole line is the path.
- source-defect 5 (hidden credential files): fixed; only `mkstemp` temporaries (`.<name>.tmp`) are skipped.
- consistency 6 (`A.env` and `a.env`): fixed; case twins fail before any vault write.
- consistency 7 (line breaks in template comments): fixed; any separator the reader splits on is refused.
- quality 8 (P3, test name): renamed `test_a_second_backup_is_refused_while_one_runs`.
- optimization 9 (shared lock stripes): fixed; one lock per question, and on Windows it waits as long as one answer can take.

## Round 8: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-28T19:40:33Z
- Candidate: 1a481db30347fb2b5e8bba2d8e356d2554f81d24
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 36
- Digest: ae162130a403e9aa

## Adversarial: needs-attention

1. **P2. A queued design review can run after the operator withdraws trust.** `plugins/agy/powertools/hooks/design_watch.py:597`. **Path:** While a detached worker waits for the judge or another review, the operator removes the checkout from `design-watch.json` or removes its reviewer pin. **Evidence: traced.** Lines 239 to 257 check trust and the pin when creating the job. Lines 594 to 597 later acquire the section lock and dispatch using the saved route. On the shell route, line 496 starts the repository script without rechecking either condition. Removing the pin during that interval still allows the script to run.

2. **P2. A malformed request can copy a credential into stderr.** `global/mechanics/judge.py:266`. **Path:** A caller puts sensitive text in the request’s `use` field by mistake. The mismatch diagnostic interpolates the entire supplied value. **Evidence: ran.** A read-only `python -B` probe called `judge.run('probe', json.dumps({'use': 'REDACTION_CANARY'}))`. It returned exit 2 with `REDACTION_CANARY` verbatim in the diagnostic that line 797 prints to stderr. The field name and expected use are sufficient to diagnose the error.

## Integration: needs-attention

3. **P2. The hook drops an explicitly named roadmap section before the judge sees it.** `plugins/agy/powertools/hooks/design_watch.py:366`. **Path:** A writer identifies the work by its canonical reference, such as `D07 T02 §1`. The selector extracts only `1`, gives every section 1 priority, and cuts the list to 20. **Evidence: ran.** On the candidate checkout, `watch.candidates(Path('.'), 'Implement D07 T02 §1')` omitted `todo/07-launchers/TODO-02-wordpress-dashboard-login.md` section 1. The checkout has 22 section-1 headings. Line 442 then rejects an answer naming the omitted target, so even a correct judge cannot route this plan.

## Source-defect: needs-attention

4. **P1. `--check` can certify a secrets folder while a distinct credential has no vault copy.** `global/secrets/secrets-sync.py:200`. **Path:** On a case-sensitive WSL filesystem, `a.env` is already synced and the owner adds `A.env` with a different credential. **Evidence: ran.** A `python -B` probe passed those two directory entries to the candidate’s `unreferenced()` with only `a.env` in the template. It returned `[]`. **Evidence: traced.** Line 238 consequently reports no unreferenced file, and line 243 checks only the exact template path. If `a.env` matches the vault, `--check` exits 0. Backup also omits `A.env` because its case-collision check at line 281 runs after that file has been filtered out. This defeats the recovery guarantee in `global/README.md:69`.

## Consistency: needs-attention

5. **P2. A crashed backup blocks every later backup until someone deletes its lock file.** `global/secrets/secrets-sync.py:99`. **Path:** The host restarts or the process is terminated during `--backup`. **Evidence: traced.** Acquisition uses exclusive file creation, immediately closes the descriptor at line 102, and removes the file only in `finally` at line 106. A subsequent run treats the surviving file as a live owner and exits 2 even after a reboot. The judge’s lock at `global/mechanics/judge.py:528` ties ownership to an open handle, which the OS releases on process exit.

## Quality: needs-attention

6. **P2. The candidate-priority regression passes if named-section priority is removed.** `tests/test_agy_design_watch.py:556`. **Path:** A change removes the named-section sort key from candidate selection. **Evidence: traced.** The fixture declares sections 73 and 74 in the same file. The test asks for section 73, gives neither heading a matching topic word, and asserts that 73 comes first. The ordinary numeric tie-break at `plugins/agy/powertools/hooks/design_watch.py:371` already puts 73 first. Asking for section 74 in that fixture would distinguish the intended behavior.

7. **P3. The concurrency test can pass when three of its four callers crash.** `tests/test_agy_design_watch.py:436`. Reproduce by making losing `_claim()` calls raise instead of returning `"busy"`. The thread exceptions do not propagate through `join()`, and one `"claimed"` result satisfies the sole assertion. The test also never checks whether a thread remained alive after its timed join.

## Optimization: needs-attention

8. **P2. An evidence label can bypass the judge’s input budget and increase paid prompt size.** `global/mechanics/judge.py:277`. **Path:** A caller supplies document content in `evidence[].source`, which the CLI accepts as a string. **Evidence: ran.** A `python -B` probe called `parse_request()` with one empty excerpt and a 100,000-character source. The request was accepted despite the documented 60,000-character total evidence budget. Line 280 charges only `text` against the limit, while line 314 includes the entire source in the backend prompt. This affects both API and subscription calls.

LENS adversarial: findings  
LENS integration: findings  
LENS source-defect: findings  
LENS consistency: findings  
LENS quality: findings  
LENS optimization: findings  
HIGHEST: P1  
OVERALL: needs-attention

## Writer note: round 8 dispositions

- adversarial 1 (trust withdrawn while a worker waits): fixed; trust and the pin are checked again under the section lock, at the moment of dispatch.
- adversarial 2 (`use` echoed): fixed; the mismatch names only the command's use.
- integration 3 (canonical reference cut from the candidates): fixed; `D07 T02 §1` and `todo/<path>.md section N` rank their exact section first.
- source-defect 4 (case twin of a synced file): fixed; `--check` and `--backup` fail on any two files whose names differ only in case.
- consistency 5 (crashed backup blocks the next): fixed; the backup lock is held by an open handle, which the system releases.
- quality 6 (priority test passed by tie-break): fixed; the test asks for section 74.
- quality 7 (P3, crashed threads unseen): fixed; the test records thread exceptions and checks every thread finished.
- optimization 8 (evidence labels outside the budget): fixed; a label is at most 200 characters and counts toward the 60,000.

## Round 9: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Run: 2026-11-28T19:46:23Z
- Candidate: 9ca6d6eebef6313098a96eafd5dacdb14c94aa5f
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 42
- Digest: b8519f6305eba89d

## Adversarial: needs-attention

1. **P1. A queued worker sends plan content to the judge after trust is withdrawn.** `plugins/agy/powertools/hooks/design_watch.py:591`. **Path:** The operator removes a trusted root or its reviewer pin after the hook queues a job but before the detached worker starts. **Evidence: traced.** `run_job` reads repository headings at line 591 and calls the judge at line 592. The request includes the plan excerpt and headings at line 385. The first worker-side trust check is at line 606, after the external call. Removing the pin before running an already queued job prevents reviewer dispatch but still discloses the plan to the judge.

2. **P2. The failed-request diagnostic prints caller-controlled keys verbatim.** `global/mechanics/judge.py:264`. **Path:** A caller serializes a credential-bearing mapping incorrectly and puts a sensitive value in a JSON key. The CLI copies that value to stderr, which automation can retain. **Evidence: ran.** With `python -B`, `judge.run('probe', json.dumps({'SYNTHETIC_MARKER': 1}))` returned `judge: bad request: unknown request keys: SYNTHETIC_MARKER`. Line 801 prints that diagnostic. The round 8 change at line 266 protects only the mismatched `use` field.

3. **P2. Subscription fallback puts caller-supplied schema content in process arguments.** `global/mechanics/judge.py:486`. **Path:** A caller derives an `enum`, `const` or field description from private input. When credit runs out, the fallback exposes those literals to process inspection. **Evidence: traced.** `api_schema` preserves these values at line 182. `call_claude_cli` serializes the complete schema after `--json-schema` at line 486 and passes that list to `Popen` at line 489. Moving the question and evidence to stdin leaves this second input channel exposed.

## Integration: needs-attention

4. **P2. A failed worker launch loses a plan submitted only through `exit_plan_mode`.** `plugins/agy/powertools/hooks/design_watch.py:263`. **Path:** Antigravity submits a plan with no matching artifact, worker creation fails, and the next event is `PreInvocation`. **Evidence: traced.** Line 261 has already saved the job. The exception handler removes its claim, but no later event scans the saved jobs. Line 150 recovers the submitted text only from the original `PostToolUse` payload. A normal next event therefore has nothing to retry.

5. **P2. The hook offers template placeholders as real review targets.** `plugins/agy/powertools/hooks/design_watch.py:353`. **Path:** A writer proposes a change to section templates in this checkout. **Evidence: ran.** `watch.candidates(Path('.'), 'Design the single-responsibility section template')` returned both `CHANGEME` sections from `todo/templates/TODO-template.md`. Line 448 accepts either as a listed answer. The Conclave dispatcher subsequently rejects the same target at line 516 because it cannot form a section reference. A judge can follow the prompt exactly and still select an undeliverable review.

## Source-defect: needs-attention

6. **P2. Rebuild can create the case collision that `--check` rejects.** `global/secrets/secrets-sync.py:193`. **Path:** On WSL, the template names `mech.env` and the operator already has `MECH.env`. **Evidence: traced.** `local_value` checks the exact spelling. Rebuild treats the existing credential as missing, writes a second file at line 242 and returns success. `unreferenced` folds both names to lowercase at line 214, so rebuild gives no warning. An immediate `--check` fails at line 259. This contradicts the case-insensitive filename contract in `global/README.md:71` and leaves two local credentials that can diverge.

7. **P2. A short plan artifact is sent to the judge in full.** `plugins/agy/powertools/hooks/design_watch.py:382`. **Path:** Antigravity writes an ordinary `implementation_plan.md` of at most 8,000 characters. **Evidence: traced.** Line 165 reads the entire file, line 382 selects the entire string, and line 385 sends it as evidence. `global/README.md:98` explicitly requires excerpts and excludes whole files. The character limit alone does not implement that contract.

## Consistency: needs-attention

8. **P2. Schema admission and answer validation disagree about `required`.** `global/mechanics/judge.py:131`. **Path:** A caller supplies a malformed `required` inside an `allOf` branch. This should produce the documented bad-request exit before contacting a backend. **Evidence: ran.** With `python -B`, `judge.check_schema({'type':'object','additionalProperties':False,'allOf':[{'required':1}]})` returned normally. Passing `{}` to `parse_answer` with that schema raised `TypeError: 'int' object is not iterable` at line 224. Admission checks `required` only inside the object-or-properties branch, while validation reads it for every object value.

9. **P2. `--status` can change the spend ledger without taking its lock.** `global/mechanics/judge.py:760`. **Path:** The operator checks status while another judge process opens a schema-1 ledger for the first time after upgrade. **Evidence: traced.** `status()` calls `load()` directly. For schema 1, `load()` appends every historical entry at line 587 and replaces the totals at line 590. Two readers can append the same history twice. A delayed status write can also replace totals already updated by the active caller. The nominally read-only command needs the same migration lock as the recording path.

## Quality: needs-attention

10. **P2. The launch-recovery tests replay an event the hook does not receive twice.** `tests/test_agy_design_watch.py:371`. **Path:** A transient launch failure is followed by the next real hook event. **Evidence: traced.** The test passes the original `PostToolUse` dictionary to `observe` a second time, resupplying the lost plan. The test at line 476 does the same. Replacing the second invocation with `PreInvocation` and omitting the original tool arguments exposes finding 4. Both tests currently pass without demonstrating recovery across events.

## Optimization: needs-attention

11. **P3. The foreground hook reads and hashes the whole artifact even when no repository can dispatch it.** `plugins/agy/powertools/hooks/design_watch.py:230`. `observe` reads the artifact at line 230 and hashes it at line 233 before resolving the repository at line 239. A read-only `python -B` probe with a mocked 4,000,000-character artifact and `repo_root` returning `None` observed one full read, one remembered digest and zero jobs. The handover calls for leaving an unpinned repository alone. Every changed artifact incurs work proportional to its full size on that path.

LENS adversarial: findings  
LENS integration: findings  
LENS source-defect: findings  
LENS consistency: findings  
LENS quality: findings  
LENS optimization: findings  
HIGHEST: P1  
OVERALL: needs-attention

## Writer note: round 9 dispositions

- adversarial 1 (queued worker judges after trust is withdrawn): fixed; the worker checks trust and the pin before it reads or sends anything, and again at dispatch. A saved job whose trust was withdrawn is dropped.
- adversarial 2 (unknown keys echoed): fixed; only their count is named.
- adversarial 3 (schema in the fallback's argv): not changed. A schema is a definition, never data; the README now says no `enum`, `const` or description may hold anything private, as it can travel in a command line.
- integration 4 (plan from `exit_plan_mode` lost after a failed launch): fixed; the saved job stays and the next event of the conversation launches it. Quality 10's test now uses the next real event (`PreInvocation`).
- integration 5 (template placeholders as targets): fixed; `todo/templates/` and `CHANGEME` headings are skipped.
- source-defect 6 (rebuild beside a case twin): fixed; the entry fails and nothing is written.
- source-defect 7 (a short plan sent whole): not changed. The plan is the subject of the question, not a repository file; the "excerpts, never whole files" rule protects repository content, and plans longer than 8,000 characters are cut.
- consistency 8 (`required` in a branch): fixed; `required` beside no properties is a bad request.
- consistency 9 (`--status` without the lock): fixed.
- optimization 11 (P3): filed in `todo/findings.md`.

Review stopped here by the owner's decision of 2026-11-28 (fix round 9, push, file the rest); the follow-up round is filed in `todo/findings.md`.
