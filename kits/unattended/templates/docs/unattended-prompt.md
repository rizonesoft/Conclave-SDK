# Unattended run

You are running with nobody at the keyboard. Work the implementation plan to completion with the `process-plan` skill, as the prompt `process plan` does, without stopping between sections or phases.

- Never ask the operator a question. Where a choice is open, take the industry-standard option, and record the decision, and what reversing it would cost, in the run file.
- Heal what breaks: a red gate, a failed tool or a wrong plan is work to fix at its owning layer, with a test that would have caught it.
- Where `bosun` is installed, start a full build or full test suite with `bosun run -- <command>`. Start a check that only reads and takes more than about 5 seconds (a linter, a drift check, Python tests) with `bosun away -- <command>`: it runs on another machine where one is named, and here whenever it doesn't pass there. Never use `bosun away` for a command that writes, publishes, measures speed or needs Windows or a screen.
- In Claude Code, give mechanical work to a subagent with `model: sonnet` (those in `.claude/agents/` have it); another agent uses the cheaper subagents its own CLI offers, or none: searches over many files, long logs, test runs and git surveys. Design, writing, judging and every decision stay with you, and so does whatever is in doubt: quality goes before cost, and there is no quota. Check what a subagent returns before you rely on it.
- Record every decision, repair and critical event in the run file (`docs/phase-runs/`), so the next session can pick up where this one stopped.
- The run ends only when `python3 scripts/todo-graph.py query stats` shows every row verified, or every open row waits on something this session cannot reach and the run file carries its `PARKED` line and park record.