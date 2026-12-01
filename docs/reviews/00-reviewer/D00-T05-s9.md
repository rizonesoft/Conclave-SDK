## Plan review: astra (`gpt-6.2-astra` via `codex`)

- Writer: agy
- Run: 2026-12-01T19:48:44Z
- Candidate: 2289d84d0cdce05065899263b953fa0a7a04da62
- Effort: medium
- Lenses: plan, simplest
- Lines: 15
- Digest: f91f68e6a7d83d7d

1. **P1.** An external citation can still borrow a tracked file’s blame. §9 lines 334 and 337 change `_starts_with_repo_root`, but its caller can override a rejection when the quoted path contains words such as `is` or `inspect`. Path: A reviewer quotes a sibling archive path ending in `December is archived/old forge.py:7`. Evidence: ran `python -B -c` against the candidate’s `_parse_item_citations`. It returned `([('forge.py', 7)], False)` for that path. Traced `scripts/review-dispatch.py:1372`, where the fallback still accepts it even if the proposed helper returns `False`. Give the quoted span one authoritative interpretation. Test that `has_invalid` is true and blame returns `None` even when `forge.py:7` maps to a known prior class. Checking `None` alone can pass when the fixture has no matching blame.

2. **P1.** The plan validates one filename and can blame another. §9 lines 334 and 337 use existence of the full relative tail to authorize the citation, but the tokenizer then splits the quoted text independently. Path: A reviewer cites a tracked file with spaces, such as `folder name/old forge.py:7`, in a checkout that also contains `forge.py`. Evidence: ran the candidate parser with that quoted pair. Its only parsed citation was `('forge.py', 7)`. Traced `scripts/review-dispatch.py:1402` and `:1681`, where the tokenized path goes to blame. Pass the complete parsed relative path to blame. Use a fixture where the full path and its basename have different blame commits, and assert the class for the full path. Cover the promised semicolon and backslash forms as well.

3. **P1.** Historical attribution would depend on the current worktree. §9 lines 330, 334 and 337 make a live file-existence check part of a decision about a committed revision. Path: A later repair renames or deletes a cited file, then stamp replays the earlier review. The same candidate would now lose its prior class, potentially clearing a recurrence obligation. Evidence: traced historical replay at `scripts/lib/todo_graph.py:1199` through `scripts/review-dispatch.py:1676` and `:1681`. Only the latter receives the candidate revision. Cut the live filesystem probe. Parse a contained repository-relative path once and let the existing candidate-scoped blame establish whether the file and line exist. Test replay after a rename, and add Git or OS read failure to the threat model with an assertion that failed blame preserves the reported slug.

4. **P2.** The redesign checkpoint does not prove refusal or historical compatibility. §9 lines 335 and 338 allow a helper test against one freeze string and one ordinary positive note to satisfy the checkpoint. Path: A writer submits the recorded “Declined further heuristic edits” note, defers the change, or uses `frozen-set` in a genuine redesign. A later stamp also replays earlier writer tails. Evidence: traced the distinct recorded notes at `docs/reviews/00-reviewer/D00-T05-s3.md:1664` and `:2611`, the subtraction of credited classes at `scripts/review-dispatch.py:1795`, and prefix replay at `scripts/lib/todo_graph.py:1199`. Assert that freeze, decline, deferral, and explicit no-change notes leave the class due at the shared gate, while a genuine mechanism using `frozen-set` clears it. Verify an already-stamped record through its normal validation path.

5. **P2.** The self-sync checkpoint can pass with stale installed code. §9 lines 339 and 342 check the sync helper and run the kit’s tests. Path: The kit receives the fix, but a developer runs the SDK’s stale `scripts/review-dispatch.py`. Evidence: traced `tests/test_forge.py:459` and `:463`. The selected test redirects `FORGE_ROOT` to a temporary stand-in, so it cannot detect drift in this checkout. Verify byte equality between the changed kit files and their actual installed copies after self-sync.

LENS plan: findings  
LENS simplest: findings  
HIGHEST: P1  
PLAN: gaps  
OVERALL: needs-attention
