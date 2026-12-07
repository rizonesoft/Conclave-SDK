# Review findings: D06 T04 §9

## Plan self-check:

1. Exact files to touch: `kits/unattended/templates/scripts/unattended-run.py` and `kits/unattended/templates/scripts/tests/test_run.py` (plus `todo/06-global/TODO-04-findings-triage.md` for `Started`/`Threat model`/`Build order`). The `unattended` kit is not installed in the SDK itself, so `forge.py self-sync` is not required.
2. Exact symbols verified: `_launch` (`:555`), `_launch_heartbeat` (`:874`), `_alive`, `tmux`, `names` (`:194`), `stop` (`:2283`), `INSIDE` (`:87`), `HAVE_ENV` (`:89`), `STOPPED`, `HOST_MARKERS` (`test_run.py:248`).
3. Every tmux session creation site in `unattended-run.py` checked via `Select-String`: only `_launch` (`:561`) and `_launch_heartbeat` (`:893`) call `tmux("new-session", ...)`.
4. Every `kill-session` site in `stop` checked: `:2312` (`run_session`), `:2314` (`heartbeat` when `not session`), and `:2343` (`heartbeat` when `recorded and same_server`, which also executes when `not marker`). All three plus `:2311` (`set-environment STOPPED`) must be guarded.
5. Tagging mechanism: `ROOT_ENV = "CONCLAVE_UNATTENDED_ROOT"`, value `_resolved_root(root) = str(root.resolve())`, set via both `-e` on `new-session` and `tmux("set-environment", "-t", f"={session}", ROOT_ENV, resolved_root, check=True)` in `_launch` and `_launch_heartbeat`.
6. Tag read mechanism: `_session_root(session_name)` runs `tmux("show-environment", "-t", f"={session_name}", ROOT_ENV)` (session-scoped, never `-g`), checks `returncode == 0`, strips only `\r\n` with `rstrip("\r\n")`, and requires exact `f"{ROOT_ENV}="` prefix (returning `None` for `-CONCLAVE_UNATTENDED_ROOT`, empty value, or tmux error).
7. Ownership decision policy: when `not marker`, fail closed for each live session (`_alive(sess) is not False`) unless `_session_root(sess) == expected_root`; when `marker` is present, refuse if `_session_root(sess)` is non-`None` and `!= expected_root` (preserving pre-upgrade marked runs whose sessions lack `ROOT_ENV`). Return `1` if any live session is refused; return `0` when no live sessions exist (preserving `test_stop_under_the_lock_once_then_a_no_op`).
8. Corrupt-marker edge case: if `read_marker(root)` returns `(None, problem)` and a live session belongs to another checkout, refusing to kill it returns `1` without touching the foreign session.
9. Test isolation: add `"CONCLAVE_UNATTENDED_ROOT"` to `HOST_MARKERS` in `kits/unattended/templates/scripts/tests/test_run.py` so an enclosing unattended run cannot leak its root into tests.
10. Regression test coverage: tests matching `-k stop_checkout` in `test_run.py` will prove (a) two checkouts A and B sharing a profile name where unmarked `stop` from B leaves A's `run_session` and `heartbeat` running and returns 1, (b) unmarked `stop` from A (including symlinked checkout path) kills both sessions and returns 0, (c) unmarked `stop` against an untagged live session fails closed and returns 1, (d) marked `stop` from B with a stale marker refuses to kill or set `STOPPED` on A's tagged sessions, (e) live tmux check where tmux is available.
11. Test checkpoint commands verified: `python -B -m unittest -v kits.unattended.templates.scripts.tests.test_run -k stop_checkout` and `python scripts/todo-graph.py validate`.
12. Formatting and kit rules: zero external dependencies, no em/en dashes, one line per Markdown paragraph/list item, `<= 88` char Deliverable/title, `<= 120` char table rows.
13. Threat model added to `todo/06-global/TODO-04-findings-triage.md` covering platforms, concurrent writers across checkouts, fail-closed untagged/unreadable sessions, stale-marker foreign protection, symlink normalization, and `HOST_MARKERS` isolation.

## Plan review: astra (`gpt-6.2-astra` via `codex`)

- Writer: agy
- Writer model: gemini-4-neon-medium
- Run: 2026-12-07T09:15:37Z
- Candidate: db568c9355dc81b91ca5801fabba98ed7940ea0e
- Effort: medium
- Lenses: plan, simplest
- Lines: 12
- Digest: 697a64fb3450b66d

1. **P1.** A marked stop can kill a session whose owner it could not read. §9 lines 275 and 279 collapse a missing tag and a failed tmux query into `None`, then allow a marked stop in both cases. Path: B has a stale marker and A owns the live session. A failed ownership read, or an A session started before tagging shipped, lets B proceed. Evidence: traced `unattended-run.py:2294` from B’s marker to the shared session names and `:2309` through `:2314` to the writes. Require positive ownership before mutation. If pre-upgrade marked runs must remain stoppable, specify independent evidence tying the live session to the marker. Test both a genuine legacy run and a failed read against a foreign run.
2. **P1.** The checked name can identify a different session by the time `stop` acts. §9 lines 275 and 279 acknowledge the checkout-local lock but still check and mutate by reusable name. Path: after the ownership check, the original session exits and another checkout starts the same profile. The plan also permits `_alive(sess) is False` to authorize a later kill by name. Evidence: traced the lock at `unattended-run.py:2290`, the name-based kills at `:2312` and `:2314`, and the second heartbeat kill at `:2343`. Treat confirmed absence as a no-op. Bind the ownership read and subsequent mutation to the same tmux session identity. Test replacement between lookup and mutation and assert that the replacement survives untouched.
3. **P2.** Disk-full recovery can mutate a foreign heartbeat and falsely report a successful handoff. §9 lines 275 and 279 cover the direct writes in `stop` but omit the helper it calls. Path: recording the stop fails and another checkout owns the heartbeat name when recovery runs. Evidence: traced `unattended-run.py:2340` through `:2350` to `_launch_heartbeat` at `:878` through `:883`, which writes `STOPPED_WRITER` and `STOPPED_MODEL` to an existing heartbeat and returns. Extend the ownership rule to recovery, retain enough local state to retry a refused handoff, and test that the foreign heartbeat receives no writes and the operator receives an accurate failure.
4. **P2.** A refusal can leave the checkout partially stopped without telling the operator what remains. §9 lines 279 and 280 specify a return code but leave the timing and effects of refusal undefined. Path: a marked checkout owns its guard and run session, but the heartbeat name belongs to another checkout. Evidence: traced `unattended-run.py:2299`, which ends the guard before examining tmux ownership, followed by process cleanup at `:2315`, claim release at `:2338`, and marker deletion at `:2340`. Define the outcome for mixed ownership. Check both targets before destructive work where possible, preserve retry state on partial failure, and assert the resulting guard, marker, claim, sessions and diagnostic.
5. **P2.** The checkpoint can pass without exercising production tagging or even selecting a regression test. Path: a test is renamed outside `stop_checkout`, or a fixture supplies its own tags while one launcher omits them. Evidence: traced §9 lines 280 and 286. The filtered `unittest` command can exit zero with zero matches, and graph validation does not exercise tmux. Name the required tests explicitly. On Linux with tmux, exercise both production launch paths, read back both session tags, then check foreign refusal and same-checkout success. Include the promised unreadable-tag and trailing-space cases.
6. **P3.** The plan requires two writes of the same ownership value without identifying a second consumer. §9 lines 270 and 279 require both `new-session -e` and a later `set-environment` by reusable name. The ownership consumer reads the session environment. Use the creation-time assignment alone if the live read-back verifies it on supported tmux. This also removes a post-creation failure point and a chance to retag a replacement session.

LENS plan: findings  
LENS simplest: findings  
HIGHEST: P1  
PLAN: gaps  
OVERALL: needs-attention
