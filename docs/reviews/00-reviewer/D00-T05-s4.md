## Plan review: astra (`gpt-6.2-astra` via `codex`)

- Writer: agy
- Run: 2026-12-01T12:46:54Z
- Candidate: ab96b82daa9c5fa43d78ab8ec7f7ed801e683ca6
- Effort: medium
- Lenses: plan, simplest
- Lines: 23
- Digest: f0453e78cfd2d948

1. **P1.** A mixed round can lose the out-of-model finding and still stamp complete. §4 lines 206-207 require each such finding to reach its own resolving TODO section. **Path:** A reviewer returns an actionable `P2` and an out-of-model `P3`. The writer fixes the `P2`, records the round as `fixed`, and receives a clean completion. **Evidence:** traced `tests/test_todo_graph.py:4645-4653`. The mixed case writes a `- Filed:` line but asserts only that completion is `complete`. The unresolved-destination case at `tests/test_todo_graph.py:4664-4665` uses a different path, a completion with verdict `filed`. Require the mixed round to refuse both a missing filing and a nonexistent destination, then read back the correct destination for that finding on success.

2. **P1.** The proposed threat model leaves common disk and Git read failures unspecified, and the prompt generator can silently disable enforcement. §4 lines 195, 202 and 205. **Path:** An enabled repository generates a prompt while Git cannot read the candidate pin, or while the pin is unreadable. **Evidence:** traced `kits/reviewer/templates/scripts/review-prompt.py:329-347`. A failed `git show` falls through to the working-tree pin, and a pin-load exception returns `False`. That value permits a missing model at lines 393-408. Add read failures, full disks, interrupted writes and Windows sharing violations to the model. Require an actionable refusal when the authoritative pin cannot be read, and test that a failed replacement preserves the previous complete output.

3. **P2.** The writer instructions give two incompatible ways to widen a rejected model. §4 line 204 requires a replan and fresh plan review for *any* change, while line 213 says the round captures plan-review widening. **Path:** The plan reviewer identifies an omitted supported platform. The writer follows the normal plan-gap instruction, corrects the TODO in place and proceeds to the round. **Evidence:** traced `kits/todo/templates/.claude/skills/process-todo-section/SKILL.md:99` and `kits/reviewer/templates/scripts/review-dispatch.py:2235-2241`. The dispatcher compares against the original plan candidate and refuses. Make the replan instruction explicit where the writer handles a model-related gap, correct line 213, and prove that the fresh plan candidate supplies the widened model to the next round.

4. **P2.** A new section can satisfy the model-presence gate with the untouched template placeholder. §4 lines 204 and 206. **Path:** A writer creates a TODO from the shipped template and leaves its model line untouched. **Evidence:** ran `review_layout.section_field(review_layout.extract_section_body(template, 1), "Threat model")` against `kits/todo/templates/todo/templates/TODO-template.md`. It returned `CHANGEME: platforms and interpreter versions; concurrent writers; hostile or special filesystem objects; input origin.` This passes the specified single-nonempty-value check. Leave the value blank with author guidance outside it, or refuse the shipped placeholder. Test plan dispatch from an untouched template.

5. **P2.** Generating a prompt for a committed candidate still depends on the current checkout containing the section. §4 lines 203-205. **Path:** A reviewer regenerates an earlier prompt after the section has been removed from the working tree. **Evidence:** traced `kits/reviewer/templates/scripts/review-prompt.py:383-396`. A missing graph body returns the CLI value before the committed lookup runs. Resolve the committed section by ref first whenever a candidate is supplied. Test with the section present only in Git and with a contradictory CLI value. The generated prompt must contain the committed model or refuse the contradiction.

6. **P2.** The opt-in boundary is incomplete for repositories that document a model before enabling enforcement. §4 lines 199, 202 and 205. **Path:** A default-pin project creates a section from the updated TODO template and fills in its threat model. **Evidence:** traced `kits/reviewer/templates/scripts/review-prompt.py:393-408`. A valid field is returned before the disabled-pin branch, which causes the template’s mandatory `P1`/`P2` adequacy instruction to survive rendering at `review-prompt.py:525-529`. Test the rendered plan prompt with a populated field under an absent or false setting, and gate mandatory grading on the setting.

7. **P2.** The shipped-default handoff has no owner. §4 line 208 says the template pin stays untouched *until §7*. **Path:** A new adopter installs the reviewer kit after the SDK proof and rollout. **Evidence:** traced `todo/00-reviewer/TODO-05-review-convergence.md:270-276`. §7 enables the recurrence and replan caps and documents the model field, but never enables `threat_model`. Assign that setting and its installed-pin read-back to §7. Prove a fresh install refuses a model-free section without a manual pin edit.

8. **P3.** The dependency declarations disagree. The implementation-order row at `todo/00-reviewer/TODO-05-review-convergence.md:47` names §2, while §4 line 193 says `Needs: none`. Make both declarations encode the same build order.

9. **P3.** The prompt generator retains duplicate parsing paths despite §4 line 203 requiring one shared reader. `kits/reviewer/templates/scripts/review-prompt.py:112-146` wraps the layout functions with local alternatives. Use the shared parser for installed section reviews. The standalone path that receives an explicit model needs no committed-section parser. Verify both behaviors instead of treating an import or call as proof that duplication is gone.

LENS plan: findings  
LENS simplest: findings  
HIGHEST: P1  
PLAN: gaps  
OVERALL: needs-attention
