# Conclave Powertools (`agy-powertools`)

Antigravity engineering rigor bundle packaged for standalone global deployment via `global/deploy.py --agent agy`.

## Contents

| Component | Relative Path | Purpose |
| --------- | ------------- | ------- |
| Rules | `rules/AGENTS.md` | Owning-layer fixes, trunk hygiene, and safety |
| Hooks | `hooks.json` | Catastrophic guard, layer/launcher, NLP checks |
| Design watch | `hooks/design_watch.py` | Sends a new Antigravity design to the pinned reviewer |
| `receiving-code-review` | `skills/receiving-code-review` | Evidence-based review intake and pushback |
| `systematic-debugging` | `skills/systematic-debugging` | Four-phase root-cause analysis at owning layer |
| `verification-before-completion` | `skills/verification-before-completion` | Fresh proving commands and diff checks |
| `test-driven-development` | `skills/test-driven-development` | Red-green-refactor cycle and process hygiene |
| `parallel-precheck` | `skills/parallel-precheck` | Parallel `run_workflow` pre-check and dispatch |
| `code-simplifier` | `skills/code-simplifier` | Post-change clarity pass keeping behavior |
| `improving-agent-configs` | `skills/improving-agent-configs` | Audits rules, skills, and plugin bundles |

## Design watch

Antigravity can write a design and go straight to code, so the hook catches the design instead of relying on the writer. On `PostToolUse`, `PreInvocation` and `Stop` it hashes the plan the session submitted with `exit_plan_mode` and the session's plan artifact (`implementation_plan.md` in the conversation's artifact folder, written with `write_to_file`). A hash the session has already seen does nothing, so edits that leave the plan unchanged never dispatch.

A new hash in a repository that has `.conclave/reviewers.toml` and a dispatch route, inside a folder listed under `roots` in `~/.conclave/design-watch.json` (for example `{"roots": ["~/impossible", "D:/GitHub"]}`), starts a detached worker. A reviewer pin says who reviews, not that a checkout's scripts are safe to run unasked, so a clone outside those folders, or any checkout when the file is missing, is left alone. The worker asks the Conclave judge (`global/mechanics/judge.py`, use `design-detect`) whether the plan is a design for one of the repository's roadmap sections, and which one. The judge only detects; it never reviews. A failed, refused or unusable answer means no dispatch, never a block. A repository with no reviewer pin is left alone, and the judge is never asked.

A design goes to the repository's own pinned reviewer as a `plan` pass. Repositories with `scripts/codex-dispatch.sh` (Impossible OS) get `[review-kind: plan] <todo> section <N> ...`, and Conclave-installed repositories get `scripts/review-prompt.py --kind plan` and then `scripts/review-dispatch.py --kind plan --writer agy`. The design is written to an owner-only file under the hook's data folder, and the prompt names that file, so the design's text never travels in a command line. Each folder in `roots` is resolved first, and one that resolves to a drive or filesystem root trusts nothing. A Conclave-installed repository takes one plan pass per section, so a revised design for a section that already has its plan review gets a notice instead of a second pass. A design the judge finds but cannot place in a section gets a notice too, and a pass that does not complete is reported as not completed, never with an earlier review's findings. The plan's sha256 travels with the dispatch: `CONCLAVE_DESIGN_SHA256` in the dispatcher's environment, a `Design sha256:` line in the prompt, and a line in `~/.conclave/design-dispatches.jsonl`. The findings reach the session through the hook inbox (`<PLUGIN_DATA>/inbox/<conversation>.jsonl`), which the next `PreInvocation` delivers as a system message.

Replay a conversation without dispatching anything:

```text
python3 plugins/agy/powertools/hooks/design_watch.py --replay <brain>/<conversation>/.system_generated/logs/transcript.jsonl --repo <repo> [--since ISO] [--until ISO]
```

## Installation

Deploy on Windows and WSL from this checkout without manually editing `~/.gemini/config/config.json`:

```powershell
python .private/global/deploy.py --agent agy
```

Validate with Antigravity:

```powershell
agy plugin validate plugins/agy/powertools --strict
```
