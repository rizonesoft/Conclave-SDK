## Plan review: astra (`gpt-6.2-astra` via `codex`)

- Writer: agy
- Writer model: gemini-4-neon-medium
- Run: 2026-12-03T00:38:59Z
- Candidate: e75583cafbe69465603fb5f2cc3a7388fbb9cd3a
- Effort: medium
- Lenses: plan, simplest
- Lines: 19
- Digest: 65446eb03f17a73b

1. **P1.** A capped section can ship an unevidenced fix note. §6 lines 258-262 put enforcement in the reconciliation dispatcher. **Path:** After a shipping cap, the writer records the final fixes and goes straight to `stamp`, with no further reconciliation. **Evidence:** Traced `kits/todo/templates/.claude/skills/review-todo-section/SKILL.md:117` to `kits/todo/templates/scripts/lib/todo_graph.py:764`, where `capped_lines` selects individual matching lines and drops continuations. Apply the same evidence validator to raw writer entries when building a new capped stamp. Test that a commit-only note refuses the stamp and that correcting it with valid multiline evidence succeeds. Preserve read-back of historical receipts.

2. **P1.** A valid entry in one writer tail can mask an invalid entry in another. §6 lines 258 and 261 require mixed-order tests but do not require separate tails. **Path:** A writer adds another note after an unsuccessful review attempt. **Evidence:** Traced `kits/reviewer/templates/scripts/review-dispatch.py:2775` and `:3034`. Filed entries get a check across all tails before `any(...)` accepts the first tail with a resolution. Validating every implemented entry inside `_has_resolution_entry` alone leaves that bypass intact. Validate across all eligible tails first. Test the retry path in both orders and assert the reviewer is never called on refusal. Line 261 also names a nonexistent `check_reconciliation_resolution` symbol. Point it to the actual dispatch branch at `:2775`.

3. **P1.** The prescribed Git command accepts a non-commit SHA. §6 line 258 specifies `rev-parse --verify sha^{commit}`. **Path:** A writer cites an annotated release tag’s object SHA. **Evidence:** Traced the command at `todo/00-reviewer/TODO-06-writer-standard.md:258`. Git peels the tag to its target commit, so the check succeeds even though the cited object is a tag. Require the cited object itself to have type `commit` and test with an annotated tag pointing to a valid commit.

4. **P2.** The evidence tests can pass while checking the wrong revision or counting hidden fields. **Path:** A writer cites an earlier repair after the file has changed, wraps a citation in a Markdown link, or supplies a location and check without saying what was fixed. **Evidence:** Traced §6 lines 258 and 261-262 to `kits/reviewer/templates/scripts/review-dispatch.py:4498`, whose existing contract accepts a Markdown-linked SHA and looks for description text elsewhere in the item. Test a file whose length differs between the cited commit and the working tree in both directions. Independently hide each required field, omit only the description while retaining the location and check, and include one valid and one invalid location on the same item. Add the promised absolute-path, submodule and empty-blob refusals, including Windows path forms on Linux. Assert the diagnostic identifies the failing field.

5. **P2.** Git object-read failures have no defined refusal or recovery. **Path:** On either supported host, the commit lookup succeeds but Git cannot read the tree or blob because repository storage becomes unavailable. **Evidence:** Traced `todo/00-reviewer/TODO-06-writer-standard.md:253` and `:262`. The threat model and checkpoint cover invalid citations but omit failure of the read itself. Add that condition to the model and test a failed blob read through dispatch. It should refuse before calling the reviewer, explain that evidence could not be verified, and accept the same note on retry after access returns.

6. **P2.** The dispatcher’s recovery instructions still prescribe a note its new check will refuse. **Path:** A writer follows the CLI’s instructions after a missing resolution or malformed filing. **Evidence:** Traced `kits/reviewer/templates/scripts/review-dispatch.py:2775` and `:2785` to refusal messages that advertise a description plus commit. §6 line 260 updates the skill and prompt only. Update both diagnostics and test that the advertised format, filled with real evidence, clears the refusal.

7. **P3.** The documentation check can pass after deleting instructions from a route. At §6 lines 257 and 260, one matching example per file plus zero legacy examples does not prove that reconciliation, capped shipping and rotation each tell the writer what to record. The simplest design is one canonical example in the source skill, with an explicit reference from each route. Check those references and the separate reviewer prompt.

LENS plan: findings  
LENS simplest: findings  
HIGHEST: P1  
PLAN: gaps  
OVERALL: needs-attention
