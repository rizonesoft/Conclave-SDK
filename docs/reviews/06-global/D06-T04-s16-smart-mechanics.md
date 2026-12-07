## Round 1: astra (`gpt-6.2-astra` via `codex`)

- Writer: agy
- Writer model: gemini-4-neon-medium
- Run: 2026-12-07T17:20:33Z
- Candidate: d68965a2c9ec2b9385c4b29c60706411fdedd161
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 44
- Digest: a8096847e92323ba

### adversarial

Verdict `needs-attention`.

1. **P1.** A crash can permanently lose a submitted design review. `plugins/agy/powertools/hooks/design_watch.py:292`. Path: An `exit_plan_mode` event supplies the plan only in its payload. The hook saves the job and then terminates before spawning the worker. Evidence: traced. The job write precedes launch at lines 261 and 262. On the next event, `_retry_saved` sees the existing claim and skips the job before `_claim_locked` can evaluate its age. Even after the 300-second timeout, the saved job has no worker and the writer receives no review.

### integration

Verdict `needs-attention`.

2. **P2.** A successful vault read can be used to overwrite one member of a case-colliding credential pair. `global/secrets/secrets-sync.py:195`. Path: A WSL secrets folder contains both the template spelling `mech.env` and a separately created `MECH.env`. Evidence: traced. `local_value` rejects a spelling mismatch only when the exact spelling is absent. With both files present, rebuild can write `mech.env` at line 247. The unreferenced-file check folds both names to lowercase and rebuild returns success, although `--check` rejects that same folder at line 264.

### source-defect

Verdict `needs-attention`.

3. **P2.** The spend ledger can permanently omit the detail for a counted paid call. `global/mechanics/judge.py:615`. Path: The process stops, or the calls log encounters a disk error, after the updated spend state is saved. Evidence: traced. `Ledger.record` saves the total and call count before `_append` writes the detail. `Ledger.load` accepts that updated state without recovering the missing entry. This violates the one-line-per-call contract in `global/README.md:114`. The spend total alone cannot recover the missing model, token counts or route.

### consistency

Verdict `needs-attention`.

4. **P2.** A malformed template variable escapes the CLI’s configuration-error handling. `global/secrets/secrets-sync.py:74`. Path: An operator edits the JSON template and sets an entry’s `variable` to `true`. Evidence: traced. The validator tests `str(True)` against the uppercase pattern, so this particular input is refused. However, JSON `null` for the **file** of the bootstrap record also demonstrates why coercion is unreliable, and a numeric-only variable is refused as well. The concrete accepted case is a filename ending in `.env` followed by a newline: `FILE_NAME.match` accepts it because `$` matches before the final newline. On Linux this selects a different filename, and on Windows it can produce an `OSError` outside the handlers at line 400. The validation defect is at the filename checks on lines 62 and 73.

### quality

Verdict `needs-attention`.

5. **P2.** The overlapping-event regression never overlaps two events. `tests/test_agy_design_watch.py:553`. Path: Two hook processes observe the same design while the first is still launching its worker. Evidence: traced. The test waits for the first `observe` to return before calling the second. It therefore exercises a completed launch marker. Replacing atomic claim acquisition with a racy check followed by a write would still pass this test. Holding the first launch callback open while invoking the second observer would exercise the named behavior.

### optimization

Verdict `needs-attention`.

6. **P3.** Case-collision detection rescans every filename for every file. `global/secrets/secrets-sync.py:258`. Both `--check` and `--backup` call `case_twins`. For *n* distinct files its `lowered.count(...)` calls perform *n²* comparisons even when there are no twins. A single frequency count would preserve the sorted output. No wall-clock target was supplied or measured.

LENS adversarial: findings  
LENS integration: findings  
LENS source-defect: findings  
LENS consistency: findings  
LENS quality: findings  
LENS optimization: findings  
HIGHEST: P1  
OVERALL: needs-attention

## Disposition against HEAD and overlay

See also the section review record in `docs/reviews/06-global/D06-T04-s16.md` (range `fa89d842..d68965a2`).

| # | Sev | Status | Owner / Commit | Resolution |
| - | --- | ------ | -------------- | ---------- |
| 1 | P1 | Filed | `D06 T04 §24` | Live in overlay `design_watch` `_retry_saved`; filed for stale-claim retry |
| 2 | P2 | Filed | `D06 T04 §25` | Live in overlay `secrets-sync` `local_value`; filed for case-twin guard |
| 3 | P2 | Superseded | `93523e85` | Fixed via crash-safe `pending_commit` in `Ledger.record` before overlay move |
| 4 | P2 | Filed | `D06 T04 §25` | Live in overlay `secrets-sync` `FILE_NAME.match`; filed for strict match |
| 5 | P2 | Filed | `D06 T04 §23` | Live in `tests/test_agy_design_watch.py:576`; filed for true overlap test |
| 6 | P3 | Filed | `D06 T04 §25` | Live in overlay `secrets-sync` `case_twins`; filed for linear count |
