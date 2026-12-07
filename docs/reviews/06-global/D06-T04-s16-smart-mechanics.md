## Round 1: astra (`gpt-6.2-astra` via `codex`)

- Writer: agy
- Writer model: gemini-4-neon-medium
- Run: 2026-12-07T17:32:48Z
- Candidate: d68965a2c9ec2b9385c4b29c60706411fdedd161
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 34
- Digest: e92da087c817edf8

Reviewed range: fa89d842..d68965a2c9ec2b9385c4b29c60706411fdedd161

### adversarial: needs-attention

1. **P2.** An in-flight fallback can undo an operator’s switch reset. Path: A request starts on the subscription fallback, then the operator tops up and runs `--reset-switch` while the request is pending. Evidence: traced `judge._answer` and `judge.reset_switch`. The reset clears the switch under the ledger lock. When the older call reacquires that lock, its local `switched` flag is still true, so it writes a new `credit` switch. Subsequent requests continue using the fallback until another reset. Reproduce by pausing the fallback before it returns, resetting, releasing it, then reading `--status`.

### integration: needs-attention

2. **P2.** Replay silently misses plan writes recorded with native Windows paths. Path: A Windows transcript records `write_to_file` with `TargetFile` set to `C:\brain\implementation_plan.md`. Evidence: traced `design_watch.replay`, which reconstructs the artifact only when the target ends with `/implementation_plan.md`. Ran `python -B -c "print(r'C:\brain\implementation_plan.md'.endswith('/implementation_plan.md'))"` and observed `False`. With that write as the only design event, replay counts the event but gives the observer no artifact to judge.

### source-defect: needs-attention

3. **P2.** Replay treats a failed plan submission as successful. Path: A recorded `exit_plan_mode` call carries a plan and an error. Evidence: traced `design_watch.replay` into `design_watch.plan_sources`. The live observer explicitly checks `not data.get("error")`. Replay constructs a `PostToolUse` event from the call’s name and arguments and omits the error. Replaying that failed call can therefore report a dispatch that the live observer would suppress.

### consistency: needs-attention

4. **P2.** Rebuild and backup proceed on a case collision that check rejects. Path: A WSL secrets directory contains both the template’s `mech.env` and a separately populated `MECH.env`. Evidence: traced `secrets-sync.local_value`, `secrets-sync.unreferenced`, `secrets-sync.rebuild` and `secrets-sync.backup`. The exact spelling satisfies `local_value`, and case-folded membership hides the second file from `unreferenced`, so rebuild can exit zero. Backup reports the collision but still processes the template entry and can create a missing vault item from one twin. Reproduce with distinct dummy values in the two files and a missing vault item.

### quality: needs-attention

5. **P2.** Template validation admits a trailing newline in a variable name. Path: A user-edited JSON template contains `"variable": "TOKEN\n"`. Evidence: traced `secrets-sync.load_template` and `secrets-sync.Op.read`. Ran the `secrets-sync.VARIABLE` pattern against `TOKEN` followed by LF and observed a match. Python’s `$` accepts the position before the final LF. The malformed name reaches the injection template, where it splits the assignment across two lines, and sync fails downstream. The same anchor affects `secrets-sync.FILE_NAME`.

### optimization: needs-attention

6. **P3.** An untrusted checkout still incurs a full artifact read and hash after each plan change. `design_watch.observe` calls `design_watch.plan_sources` and computes the digest before checking trust. Reproduce by changing the artifact in an untrusted checkout and triggering the observer. The expected artifact-read count for a checkout ineligible for dispatch is zero. This is the previously recorded finding at `todo/findings.md:29`.

LENS adversarial: findings  
LENS integration: findings  
LENS source-defect: findings  
LENS consistency: findings  
LENS quality: findings  
LENS optimization: findings  
HIGHEST: P2  
OVERALL: needs-attention

## Disposition against HEAD and overlay

Range `fa89d842..d68965a2c9ec2b9385c4b29c60706411fdedd161` (bound inside reply digest; prompt sha256 `34489832b0d63b77`).
See `docs/reviews/06-global/D06-T04-s16-smart-mechanics.md` for the captured reply and `docs/reviews/06-global/D06-T04-s16.md` for the section review chain.

| # | Sev | Status | Owner / Ref | Resolution |
| - | --- | ------ | ----------- | ---------- |
| 1 | P2 | Filed | `D06 T04 §26` | Live in overlay `judge._answer`/`reset_switch`; filed for reset guard |
| 2 | P2 | Filed | `D06 T04 §27` | Live in overlay `design_watch.replay`; filed for Windows path match |
| 3 | P2 | Filed | `D06 T04 §27` | Live in overlay `design_watch.replay`; filed for tool error filtering |
| 4 | P2 | Filed | `D06 T04 §25` | Live in overlay `secrets-sync` rebuild/backup; filed for case twins |
| 5 | P2 | Filed | `D06 T04 §25` | Live in overlay `secrets-sync` `VARIABLE`/`FILE_NAME`; filed for `\Z` |
| 6 | P3 | Declined | `D06 T04 §12` | Already triaged & risk-accepted in `todo/findings.md:28` (`198220fd`) |
