## Plan review: astra (`gpt-6.2-astra` via `codex`)

- Writer: agy
- Writer model: gemini-4-neon-medium
- Run: 2026-12-03T03:29:18Z
- Candidate: 93bc849c6143b895e2ab4ca26a1b5fa03f4c0d1d
- Effort: medium
- Lenses: plan, simplest
- Lines: 23
- Digest: 0214bc8086e2af30

1. **P1.** The commit check omits design lint. Path: A writer bypasses the hook on a UI-only change that design lint would refuse. Evidence: traced `kits/todo/templates/scripts/hooks/pre-commit:22-24`, which runs `design-lint.py --staged` before the TODO path filter. Section line 296 specifies only graph validation and plan freshness. Extend the threat model and replay the design check against the committed change, including its baseline behavior. Simply running `--staged` in a clean detached worktree would inspect an empty diff, as `scripts/design-lint.py:747` shows. Require a UI-only fixture that both the local hook and CI refuse.

2. **P1.** The `HEAD` fallback skips pushed commits. Path: A new `main` or a force-push introduces a broken commit followed by its fix. Evidence: traced section line 297, which selects only `HEAD` for an all-zero or non-ancestor `before`. Enumerate the newly reachable history for each case. A known non-ancestor still permits a `before..after` revision walk. Require both fixtures to fail with the intermediate SHA, and make revision-enumeration errors fail the job.

3. **P1.** Workflow concurrency can drop an entire push range. Path: Three pushes reach `main` while the first workflow is running. The third can displace the pending second run, then check only the third push’s range. Evidence: traced `.github/workflows/tests.yml:19-23` and section line 297. Give the per-push check independent scheduling, for example a dedicated workflow without the shared concurrency group. Verify that each push retains a check even when the heavy test runs coalesce.

4. **P1.** A hostile intermediate commit can supply its own validator. Path: A pushed commit changes the graph checker along with invalid TODO data, and a later commit restores the checker and fixes the data. Evidence: traced section lines 293 and 296, which run `todo-graph.py` inside each historical checkout without identifying a trusted source for the executable or its imports. Define the checker’s trust boundary and pass the historical tree to trusted validation code as input. Test that replacing the intermediate tree’s checker with a successful stub cannot turn the range green.

5. **P2.** Fresh installations can receive a different verdict in CI. Path: A newly provisioned repository commits a TODO README or receipts before its first TODO file or generated plan. Evidence: traced `kits/todo/templates/scripts/hooks/pre-commit:46-59`, which explicitly accepts that state, and section line 296, which requires the graph commands on a watched-path change without the exemption. Share the fresh-tree decision with commit mode and test both a fresh tree and an established graph with a missing generated plan.

6. **P2.** The cleanup contract relies on traps for failures they cannot handle. Path: A runner is terminated during checkout, the disk fills, or Windows holds a file open during removal. Evidence: traced section lines 289 and 296. A killed shell cannot run its exit trap, and a failed removal can leave a registered worktree. Extend the threat model to cover these failures. Specify recoverable cleanup scoped to the invocation’s own worktree, preserve the original failure, and report any remaining path. Drop the unconditional repository-wide prune. Test interruption after registration and a cleanup failure while an unrelated worktree exists.

7. **P2.** The checkpoint cannot establish several behaviors the threat model explicitly names. Path: A root commit, merge resolution, or change using relocated receipts or plan paths is accepted because the touched-path detector misses it. Evidence: traced section lines 289, 296 and 302. The listed ordinary stale-plan and invalid-graph fixtures can pass with a detector that knows only the default paths and handles only single-parent commits. Require fixtures with an offending root, a merge that introduces the defect, and changes at configured paths outside `todo/`. Also exercise both argument spellings, an annotated tag object, a blob, and extra arguments on the Windows and Linux test paths.

8. **P2.** Re-staging intended files leaves unwanted files in the index. Path: After a refused commit, a writer stages the intended files again while an unrelated fix remains staged, then retries under the original message. Evidence: traced section lines 284 and 298. The proposed rule still permits the exact wrong-message commit that motivated the section, and `git status --short` after success can be empty. Require the writer to inspect the full staged diff before retrying and unstage unintended paths while preserving their working-tree edits. Check for that instruction in each generated skill.

9. **P3.** The plan requires a full checkout even for commits that touch no relevant input. Section line 296 puts worktree creation before changed-path detection. Resolve the commit, read the two layouts, and classify changed paths from Git objects first. Once all hook checks are accounted for, create a worktree only when a check needs one.

LENS plan: findings  
LENS simplest: findings  
HIGHEST: P1  
PLAN: gaps  
OVERALL: needs-attention
