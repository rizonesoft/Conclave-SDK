# Review findings: D06 T04 §8 (Support adopted receipts in todo_graph query rounds)

## Plan self-check:

1. Exact files to touch: `kits/todo/templates/scripts/lib/todo_graph.py`, `scripts/lib/todo_graph.py` (via `python forge.py self-sync`), and `tests/test_todo_graph.py`. Verified all three exist in this checkout.
2. Exact symbols verified in `kits/todo/templates/scripts/lib/todo_graph.py`: `review_rounds(root=ROOT)` at line 4057 (invoked by `query rounds` in `scripts/todo-graph.py`), `adopted_stamps(root)` at line 561, `_read_contained_receipt_bytes` (from `D06 T04 §4`), and `rounds_recorded(root, reviews)` at line 3190.
3. Crash site confirmed: lines 4069-4074 call `json.loads(read_text(root / row.receipt))` and index `data["reviews"]` unconditionally, raising `KeyError: 'reviews'` on legacy `astra`-style adopted receipts, `JSONDecodeError` on adopted `.md` receipts, and `TypeError` in `sum(spent)`/`max(spent)` if `rounds_spent` is `None`.
4. Adopted-section detection: call `_, adopted = adopted_stamps(root)` once in `review_rounds(root)`. Standard (non-adopted) stamped sections keep their existing strict parsing behavior; adopted sections (`row.ref in adopted`) route through `_adopted_rounds_entry(root, row)` and carry `"adopted": True`.
5. Path containment: `_adopted_rounds_entry` reads adopted receipt bytes through `_read_contained_receipt_bytes(root, row.receipt)` so adopted receipt paths stay strictly contained inside `layout.receipts` (matching `D06 T04 §4`).
6. Legacy schema handling in `_adopted_rounds_entry`:
   - Empty `row.receipt`: returns `{"ref": row.ref, "adopted": True, "rounds_spent": None, "round_cap": None, "verdicts": [], "cap_outcome": None, "completion": None}`.
   - JSON with `isinstance(data.get("reviews"), list)`: extracts `rounds_spent` (non-bool int `rounds_spent`, else `rounds_recorded` / `len(reviews)`), `verdicts` from dict entries, `round_cap`, `cap_outcome`, `completion`, `passes_spent`/`pass_cap`, plus `"adopted": True`.
   - Legacy `astra` JSON (`"astra"` key in dict): supports `astra` as dict (int `rounds`/`rounds_spent`, list `rounds`, string `verdict`/`status`), list of round dicts, or verdict string, plus top-level fallbacks (`rounds_spent`, `rounds`, `verdict`, `round_cap`, `cap_outcome`, `completion`).
   - Other legacy JSON dict without `reviews`/`astra`: reads top-level `rounds_spent`/`rounds`/`verdicts`/`verdict` if present, else `rounds_spent: None` and `verdicts: []`.
   - Non-JSON text (e.g. adopted Markdown findings file): parses returned rounds via `review_dispatch().read_findings(text)` when present, else `rounds_spent: None`, `verdicts: []`.
7. Summary aggregation: compute `counted = [s["rounds_spent"] for s in sections if isinstance(s.get("rounds_spent"), int) and not isinstance(s.get("rounds_spent"), bool)]` so `stamped`, `rounds`, `mean`, and `max` include countable adopted sections and never crash on `None`/`bool`; add `"adopted": sum(bool(s.get("adopted")) for s in sections)` to `summary`.
8. Non-regression on existing `review_rounds` tests: checked all 13 `review_rounds` references in `tests/test_todo_graph.py`; none assert exact key-set equality on `summary` and all standard-tree behavior (`stamped`, `rounds`, `mean`, `max`, `stopped_at_cap`, `capped`, `stopped_low_severity`) is preserved identically.
9. `self-sync` ownership verified: `scripts/lib/todo_graph.py` is refreshed via `python forge.py self-sync` and verified both via `tests.test_forge -k self_sync` and direct byte-equality in the new test.
10. Regression test plan: add an un-gated `QueryRoundsAdoptedReceipts` test class in `tests/test_todo_graph.py` (matching `-k query_rounds`) exercising `scripts/todo-graph.py query rounds` and `tg.review_rounds` on a mixed tree with (a) a standard stamped section, (b) adopted legacy `astra` dict receipt, (c) adopted legacy `astra` list receipt, (d) adopted legacy `astra` string receipt, (e) adopted generic legacy JSON with unknown rounds (`rounds_spent: None`), (f) adopted Markdown findings receipt, and (g) receiptless adopted section, asserting exact `sections` and `summary` values plus byte-equality of `scripts/lib/todo_graph.py`.
11. Test checkpoint commands verified: `python -B -m unittest -v tests.test_todo_graph -k query_rounds` and `python -B -m unittest tests.test_forge -k self_sync`.
12. Threat model added to `D06 T04 §8` covering legacy schema crashes, path containment, `None`/`bool` aggregation safety, and non-skipping of adopted sections.
13. No unrelated files or secrets touched; scope is strictly `kits/todo/templates/scripts/lib/todo_graph.py`, `scripts/lib/todo_graph.py`, and `tests/test_todo_graph.py`.

## Plan review: astra (`gpt-6.2-astra` via `codex`)

- Writer: agy
- Writer model: gemini-4-neon-medium
- Run: 2026-12-07T04:38:06Z
- Candidate: 1ec3e9e5f7772a960cf1f0f0e6bdc475fe19b335
- Effort: medium
- Lenses: plan, simplest
- Lines: 19
- Digest: d9fcda0dd938c223

1. **P1.** Containing the receipt leaves a second file read exposed. §8 lines 248 and 252 must cover report paths embedded in adopted `reviews`. Path: an imported, current-shaped receipt omits `rounds_spent` and names a findings file. Evidence: traced `kits/todo/templates/scripts/lib/todo_graph.py:4070` into `rounds_recorded` at line 3226, which joins each supplied `report` to the repository root and reads it. Containing the outer receipt does not constrain this read. Specify the allowed findings location and test the installed query with a legitimate report, traversal, and a linked report. Also exercise the promised refusal for traversal or a link in the outer receipt.

2. **P1.** The plan does not define how legacy evidence becomes a round count. §8 lines 248 and 252 list formats without specifying which fields, list elements, strings, or Markdown headings establish a round. Path: `todo/findings.md:21` identifies 44 real imported `astra` receipts. Evidence: traced `kits/todo/templates/scripts/lib/todo_graph.py:3219`, where existing round accounting uses recorded round numbers and handles repeat evidence for one round. Require a representative sanitized legacy fixture with a known answer. Specify how repeated records, quoted headings, explicit zero, boolean values, and absent evidence map to a count or `null`. A parser returning `null` for every `astra` receipt could otherwise ship.

3. **P1.** Filtering unknown counts can undercount stamped sections. §8 lines 248 and 252 must define `summary.stamped` independently of the numeric sample. Path: a mixed project has a stamped adopted section with no recorded count. Evidence: traced `kits/todo/templates/scripts/lib/todo_graph.py:4081`, where `len(spent)` drives both `stamped` and the mean denominator. Require an exact mixed-tree assertion. For one ordinary section with two rounds and one receiptless adopted stamp, expect `stamped=2`, `adopted=1`, `rounds=2`, `mean=2`, and `max=2`. Also pin the all-unknown result and exclusion of open rows.

4. **P2.** The threat model conflates absent historical evidence with lost or unreadable evidence. §8 lines 248 and 252 need a refusal path for a recorded receipt that disappears, changes, is truncated, or cannot be read. Path: a checkout loses a receipt after adoption, or Windows denies access during a read. Evidence: traced `kits/todo/templates/scripts/lib/todo_graph.py:4355`, where adoption records the path and digest only for bytes actually found, and line 762, where the existing integrity check distinguishes a missing or changed recorded receipt. Use the registry’s recorded state and verify the bytes being parsed. Test a genuinely receiptless stamp, a subsequently missing or truncated file, and a read failure. Only the first should succeed as receiptless.

5. **P2.** The checkpoint can pass after dropping history or weakening strict receipt handling. §8 lines 252 through 259 require successful execution and a red-before/green-after test, but the original `KeyError` supplies the red result even if the fix simply skips adopted rows. Path: an operator queries a mixed project through the installed CLI. Evidence: traced `scripts/todo-graph.py:236` to the row construction at `kits/todo/templates/scripts/lib/todo_graph.py:4063` and line 4071. Parse CLI output and assert each expected ref appears exactly once, its adopted marker and count, and preservation of standard verdicts, completion, pass metadata, and kept chains. Include an adopted current-schema receipt and a malformed non-adopted receipt that must still fail.

6. **P3.** The dependency declarations disagree. §8 line 246 says `Needs: none`, while the section table at `todo/06-global/TODO-04-findings-triage.md:41` names §1. Make them agree so the section has one build order.

7. **P3.** The dedicated regression need not prove the same mixed-tree expectations twice. §8 line 253 requires both the installed CLI and a direct `tg.review_rounds` invocation. The installed CLI already calls that function at `scripts/todo-graph.py:236`. Put the mixed-tree assertions at the CLI boundary and reserve direct tests for failures that need injection.

LENS plan: findings  
LENS simplest: findings  
HIGHEST: P1  
PLAN: gaps  
OVERALL: needs-attention
