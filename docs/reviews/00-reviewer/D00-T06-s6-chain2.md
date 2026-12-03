## Plan review: astra (`gpt-6.2-astra` via `codex`)

- Writer: agy
- Writer model: gemini-4-neon-medium
- Run: 2026-12-03T00:46:48Z
- Candidate: a7dc82f9e031d82d8f1a6607774c6195c7f2e7a2
- Effort: medium
- Lenses: plan, simplest
- Lines: 12
- Digest: 49c03b43373d5082

1. **P1.** Rotation can dispatch the next reviewer and stamp a commit-only fix note. Section lines 262–265 update the rotation instructions, but put enforcement only on reconciliation dispatch and new capped stamps. Path: A writer using a rotation pin records a fix after completion, runs a regular round, then stamps `:completed` or `:filed`. Evidence: traced `kits/todo/templates/.claude/skills/review-todo-section/SKILL.md:135` through `kits/reviewer/templates/scripts/review-dispatch.py:2702` and `:2785`, where the guard is inside the reconciliation branch. `kits/todo/templates/scripts/lib/todo_graph.py:827` selects capped notes only for `:capped`. Add rotation to the threat model and enforce the same validator before the regular round and on a new rotation stamp. Test refusal at both entry points and successful retry after correcting the note.
2. **P1.** A failed check satisfies the proposed result rule. Section line 250 requires the check the fix **passed**, but lines 255 and 263 require only a visible, non-placeholder result. Path: A writer copies `; unit tests -> 2 failed` from a real run into an otherwise valid note. Evidence: traced the result predicate at `todo/00-reviewer/TODO-06-writer-standard.md:263`. That result is populated, visible and outside the placeholder list. Define how a note records success, include explicit failures in the threat model, and test that a failing result blocks dispatch and stamp until corrected.
3. **P1.** Capped-stamp accounting still needs the assembled multiline item. Section line 265 adds validation over raw entries, but a separate consumer still decides which gaps were addressed and which repair commits are eligible. Path: A writer puts `gap 1, corrected the parser` on the first line and `in <sha> at ...` on the continuation. Evidence: traced `kits/todo/templates/scripts/lib/todo_graph.py:66`, `:764`, `:827` and `:1597`. `capped_lines` filters individual lines using a pattern that requires `- Implemented:` and `in <sha>` on the same line. The valid repair can disappear before gap accounting. Use the assembled item and its parsed SHA for gap coverage and ancestry as well as evidence validation. Put the SHA on a continuation in the acceptance test and verify that an ineligible repair commit there is refused.
4. **P2.** The missing-description test can pass while a numbered note with no description gets through. Path: A writer keeps the canonical `gap 1` prefix, omits what changed, and supplies a real SHA, location and successful check. Evidence: traced `todo/00-reviewer/TODO-06-writer-standard.md:262` and `:263`. The prefix contains a plain-text word distinct from all three evidence fields. Require description text after removing the gap identifier and format delimiters. Test that exact numbered note, then add only the description and verify acceptance.
5. **P2.** A bare `- Implemented:` marker can escape the all-items check. Path: A writer leaves an empty item beside a valid filing, or starts a multiline note with the marker alone. Evidence: traced `kits/reviewer/templates/scripts/review-dispatch.py:771` and `:4498`. The existing recognizer requires at least one character after the colon, so the validator can skip the item entirely and accept the filing. Section line 263 should require recognizing the marker before validating its body. Test a wholly empty item beside a valid filing and a marker whose complete evidence starts on the continuation.
6. **P3.** The checkpoint repeats the generated-copy check. Section lines 266 and 269 both run `python forge.py skill-copies --check`. Generate the copies, self-sync, then run the read-only check once against the final candidate.

LENS plan: findings  
LENS simplest: findings  
HIGHEST: P1  
PLAN: gaps  
OVERALL: needs-attention
