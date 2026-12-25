<p align="center">
  <img src="assets/brand/conclave-sdk-banner.png" width="100%" alt="Conclave-SDK: agent kits for Claude Code, Codex and Antigravity">
</p>

<p align="center">
  <a href="https://github.com/rizonesoft/Conclave-SDK/actions/workflows/tests.yml"><img src="https://github.com/rizonesoft/Conclave-SDK/actions/workflows/tests.yml/badge.svg?branch=main" alt="tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/rizonesoft/Conclave-SDK" alt="License"></a>
  <a href="https://github.com/rizonesoft/Conclave-SDK/commits/main"><img src="https://img.shields.io/github/last-commit/rizonesoft/Conclave-SDK/main" alt="Last commit"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-blue?logo=python&logoColor=white" alt="Python 3.11 or later">
  <img src="https://img.shields.io/badge/dependencies-none-brightgreen" alt="No dependencies">
  <img src="https://img.shields.io/badge/agents-Claude%20Code%20%7C%20Codex%20%7C%20Antigravity-orange" alt="Claude Code, Codex and Antigravity">
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20WSL-lightgrey" alt="Windows, Linux and WSL">
</p>

<p align="center">
  <strong>Skills, rules, independent review and a TODO system for three coding agents,<br>
  copied into a project once and owned by it from then on.</strong>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#overlay-kits-kits">Kits</a> ·
  <a href="#commands">Commands</a> ·
  <a href="#todo-workflow-discipline">TODO workflow</a> ·
  <a href="#roadmap">Roadmap</a> ·
  <a href="docs/README.md">Docs</a> ·
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

Conclave-SDK is the central repository of overlay kits that carry agent skills, rules and subagent definitions (the table under [Overlay Kits](#overlay-kits-kits) lists them, and `python forge.py kits` prints the same list), prompts, plugins, templates, and the canonical TODO graph tooling (`todo-graph.py`).

It is designed to be imported into any **new** or **existing** repository by **Google Antigravity / Gemini (`gemini` / `agy`)**, **Claude Code (`claude`)**, and **OpenAI Codex (`codex`)**:

- **Google Antigravity / Gemini (`gemini` / `agy`):** `.agents/skills/`, `.agents/rules/`, and `GEMINI.md`
- **Claude Code (`claude`):** `.claude/skills/`, `.claude/rules/`, `.claude/agents/`, and `CLAUDE.md`
- **OpenAI Codex (`codex`):** `.codex/skills/` (with `agents/openai.yaml`), `.codex/rules/`, and `CODEX.md`

Each agent reads only its own isolated folder and entrypoint alongside the shared project rules in `AGENTS.md`.

## Why it exists

- **One source for three agents.** A skill is written once per agent folder and installed the same way for Claude Code, Codex and Antigravity, so a project does not keep three setups by hand.
- **Copied once, owned by the project.** Nothing links a project back to the SDK. The project adapts its copy, `forge.py` never overwrites a file the project changed, and `diff` and `update` bring in later kit improvements safely.
- **Review by another model family.** The `reviewer` kit pins a reviewer that is never the writer's own model family, and the `todo` kit will not mark a section done without that review on record.
- **A plan that finishes.** The `todo` kit turns a plan into small sections with checkable steps, a generated plan file and a run guard that keeps an unattended run going.
- **Nothing to install.** Every script is Python 3 standard library only, with atomic writes, on Windows, Linux and WSL.

## Quick start

Clone the repository, then run `forge.py` from the clone against the project you want to set up.

```powershell
git clone https://github.com/rizonesoft/Conclave-SDK.git
cd Conclave-SDK

# A new project: the base kit, plus the TODO system and independent review
python forge.py init ..\MyProject --kit todo --kit reviewer

# See what a project has and what its machine still needs
python forge.py check ..\MyProject
python forge.py doctor ..\MyProject
```

Then open the project in Claude Code, Codex or Antigravity. Each agent finds its own skills in its own folder.

## Overlay Kits (`kits/`)

| Kit | What it installs (for `.agents`, `.claude` and `.codex`) | Install when |
| --- | --- | --- |
| `base` | Entry docs, safety and authoring skills, subagents, rules | Every repository |
| `todo` | 8 TODO skills, `todo-graph.py`, starter `todo/` tree | Work planned in TODO files |
| `reviewer` | Reviewer pin, `review-dispatch.py`, review skill | Independent review |
| `automations` | `tasks.json`, runner, failure email, installers, skill | Scheduled checks |
| `launchers` | Desktop link profile for agents, commands and the site | Desktop links on Windows |
| `unattended` | Preflight, tmux launcher, heartbeat, shortcuts, `unattended-run` skill | Runs nobody watches |
| `desktop-tests` | UI Automation tests by default, opt-in real-input smoke runs; being built | Windows desktop apps |
| `lsp` | Server table, presets per stack, `lsp-servers.py`; client and wiring to come | Language servers |
| `toolchain-cpp` | Pins for Ninja, a compiler cache, a linker, clangd and a compiler; a check | C or C++ |
| `toolchain-web` | Pins for PHP, Composer, Node, a package manager and static tools; a check | PHP or Node |
| `laravel` | `boost.json`, `.mcp.json`, `laravel-boost`, and the `lsp` kit with its servers | `artisan` exists |
| `wordpress` | Site pin, SSH/SFTP, WordPress MCP, DDEV, PHPCS | A WordPress site |

## Commands

| Command | What it does |
| ------- | ------------ |
| `python forge.py init <project> [--kit <kit>]` | Install the base kit plus the kits you name |
| `python forge.py kit <project> <kit>` | Add one kit to an existing project, copying only missing files |
| `python forge.py diff <project> [kit]` | Report each kit file's state against the kit, writing nothing |
| `python forge.py update <project> [kit]` | Write only the kit files the project lacks or never changed |
| `python forge.py record <project> [kit]` | Adopt an older install: record the files still identical to the kit |
| `python forge.py fleet-update [project...]` | Update, test and commit kits; never over fine-tuned files |
| `python forge.py drift` | Report which projects in `.conclave/local.toml` drifted (exit 3 if any) |
| `python forge.py doctor <project> [kit]` | Read-only checks of a kit's files and the tools it needs |
| `python forge.py check <project>` | List the kits and skills a project has |
| `python forge.py kits` | List the kits this SDK ships |
| `python forge.py self-sync` | Refresh the SDK's own installed copy of its kits |
| `python forge.py skill-copies [--check]` | Generate the Antigravity and Codex skill copies from the Claude files |
| `python forge.py check-all [--full]` | Run every test suite the repository holds, as CI does |

`kit` and `init` take `--agent all|gemini|agy|claude|codex`, and `kit` takes `--dry-run` to preview.

## Importing into a New or Existing Project (Gemini, Claude, or Codex)

Conclave-SDK is a template, not a master copy. `init` and `kit` copy files into the project once and never overwrite a file that is already there, and they note what they installed in the project's `.conclave/kits.json`: the SDK commit, and for each file its kit and a digest of its bytes as installed. The record holds no path back to the SDK and the project may delete it: nothing breaks, and forge then only knows less about which files are still as installed. From then on the project owns its copy: adapt the skills, scripts and pins to the project. To pick up a later SDK improvement, `diff` shows what changed and `update` takes only the files the project never edited; a file both sides changed is merged by hand with `update --kit-new` (see below).

Nothing is installed unless you ask for it: `init` always installs the `base` kit and adds only the kits you name. Run it from the clone, in Windows PowerShell or inside WSL.

### 1. New Project

```powershell
# Base only: AGENTS.md and the entry docs, safety and authoring skills, subagents, rules, verify-agent-tiers.mjs
python forge.py init ..\MyProject

# Add the TODO system (--with-todo is shorthand for --kit todo), or a stack kit
python forge.py init ..\MyProject --kit todo
python forge.py init ..\MyWordPressSite --kit wordpress --wp-host wpcom
python forge.py init ..\MyLaravelApp --kit todo --kit laravel

# State the project's goal: written under ## Goal in the AGENTS.md init installs
python forge.py init ..\MyProject --kit todo --goal "Ship the importer that turns supplier price lists into catalogue updates"
```

`--acceptance` sets the plan's acceptance bar in the `todo/plan.json` the todo kit installs, which `todo-graph.py plan` then prints at the top of the generated plan; it needs `--kit todo` and follows the same rules as `--goal`:

```powershell
python forge.py init ..\MyProject --kit todo --acceptance "every screen in the SPEC works end to end"
```

`--goal` takes one line of at most 600 characters and is refused, before anything is written, when it is empty, longer, holds a line break or an em or en dash. It is written into an `AGENTS.md` that is not yet the project's: one this run installs, one `--force` replaces, or one still byte for byte the kit's (so a run that failed before writing it can be run again). A project whose `AGENTS.md` is its own keeps it as it is, and the result says why (`goal_applied`, `goal_reason`). The install record keeps the kit's digest, so `diff` shows the filled `AGENTS.md` as the project's change.

`init` plans every kit you name before it writes a file, so a kit that refuses (no `artisan` for `laravel`, an unknown name) leaves the folder as it was. `init --force` replaces the four entry docs (`AGENTS.md`, `GEMINI.md`, `CLAUDE.md`, `CODEX.md`, or only those for `--agent`) with the kit's, and first keeps each one it replaces as `<name>.replaced`; a doc that already holds what `init` would leave is not touched. To undo, copy the backup back (`Copy-Item AGENTS.md.replaced AGENTS.md`). `--force` refuses, before writing anything, to replace a doc whose `.replaced` holds an earlier version, since that is the only copy of it: move the old backup aside (`Rename-Item AGENTS.md.replaced AGENTS.md.replaced-1`) and run it again. A run cut short after backing a doc up can simply be run again.

### 2. Existing Project

`kit` adds one kit and only copies missing files: every file the project already has, its own or one an earlier copy left, is listed under `preserved` and left exactly as it is. It takes `--agent all|gemini|claude|codex` and `--dry-run` to preview. `check` lists the kits a repository appears to have, judged by their files alone.

```powershell
python forge.py kit ..\ExistingRepo base
python forge.py kit ..\ExistingRepo todo

# Read-only health and setup checks
python forge.py check ..\ExistingRepo
python forge.py doctor ..\ExistingRepo
```

A project installed before forge kept a record has no `.conclave/kits.json`, so `diff` cannot tell a file the kit has since changed from one the project edited. Adopt it first: `record` notes each file still exactly as the kit ships it (the only files whose installed bytes are known), leaves every entry already recorded alone, and lists the rest under `skipped` with the reason. Then see what changed, and take what is safe:

```powershell
python forge.py record ..\ExistingRepo --dry-run
python forge.py record ..\ExistingRepo
python forge.py diff ..\ExistingRepo
python forge.py update ..\ExistingRepo
```

### 3. Prompting Gemini, Claude, or Codex to Import Conclave-SDK

Paste the prompt from [`prompts/bootstrap-project-prompt.md`](prompts/bootstrap-project-prompt.md) into any Gemini, Claude, or Codex session open in your target repository.

### `diff`: what the SDK has that the project lacks

`python forge.py diff <project> [kit]` reads the project, the kits and `.conclave/kits.json`, and writes nothing. It prints JSON with each kit the project has (those the record names and those its files show), the agents compared for it, and a state for every kit file. `--patch` adds a unified diff, project side first, for each changed text file, or `binary`.

| State | What it means for the project |
| ----- | ----------------------------- |
| `missing` | The kit ships it and the project does not have it |
| `identical` | The project's bytes are the kit's (line endings aside) |
| `kit-newer` | Untouched since installed, and the kit has changed it since: safe to take |
| `project-changed` | The project edited it and the kit has not changed: the edit is the project's |
| `both-changed` | The project edited it and the kit changed it too: a hand merge (never the run profile) |
| `project-removed` | Installed, then deleted by the project |
| `project-only` | Installed, and the kit no longer ships it |
| `differs` | No record entry (a kit installed before the record, or a file the project had first) |
| `unsafe` | A link, a folder, or under one: never read |
| `unreadable` | The read failed; `reason` says why |
| `generated` | Built by the kit (the Laravel `.mcp.json`), so there is no template to compare |

```powershell
python forge.py diff ..\ExistingRepo
python forge.py diff ..\ExistingRepo todo --patch
```

### `update`: take what is safe to take

`python forge.py update <project> [kit]` writes only the files `diff` calls `missing` or `kit-newer`, and never writes over a file the project changed: every other differing file is listed under `left` with its state and patch, for you to merge by hand. A file the project deleted (`project-removed`) comes back only when `--only` names it or its folder. Each file is recorded as it is written, so an update cut short is settled by the next `kit` or `update`. The generated Laravel `.mcp.json` is never copied (`kit` builds it). Without a record entry a differing file's installed bytes are unknown, so it is left.

```powershell
python forge.py update ..\ExistingRepo --dry-run
python forge.py update ..\ExistingRepo --only scripts/todo-graph.py --only .claude/skills/process-plan
python forge.py update ..\ExistingRepo --no-scripts
```

`--dry-run` lists what would be written and writes nothing. `--only` (repeatable) takes a file or folder relative to the project. `--no-scripts` leaves the kits' `scripts/` out, as `init --no-scripts` does.

A file both sides changed (`both-changed`, or `differs` with no record entry) is merged by hand. `--kit-new` writes the kit's version beside it as `<name>.kit-new`, never over it and never over a copy already there. Compare the two, edit the project's file, then record the merge: `record --merged` checks that the copy is still the kit's current version, records that version as the one installed and removes the copy. The file then reads `project-changed`, and a later kit change to it reads `both-changed` again.

```powershell
python forge.py update ..\ExistingRepo --kit-new
python forge.py record ..\ExistingRepo --merged .claude/skills/process-plan/SKILL.md
```

### `fleet-update`: bring kits up to date across projects

`python forge.py fleet-update` brings every kit of each named project (or only `--kit` ones) up to date, and finds more projects with `--scan <folder>` (any project with a `.conclave/kits.json` up to two folders below it). A project's fine-tuned mechanics take precedence over the kit: a file is replaced only while the project's copy is still standard, byte for byte a version the SDK once shipped; a copy with the project's own edits is never written, and that kit is skipped and named for a hand merge (`update --kit-new`, then `record --merged`). A project off `main`, or with a live unattended run (`build/unattended-run.json`), is skipped; only that run's own agent may take the `todo` and `reviewer` kits, between two sections; local tracked edits that conflict with the update leave the project untouched (the fast-forward refuses), while unrelated untracked files stay as they are. Each updated kit's own tests run (directly, never through the `bosun` queue, so a run's start never waits behind builds; `--jobs` bounds how many run at once; where `bosun suite` names a server, a kit with more than 3 test files runs there first, and here when it does not pass there) and the kit is committed on its own; a kit whose tests fail is undone, so the project is left as it was. One JSON line per project and kit says what happened; the exit is 1 when any failed. An unattended run calls it for its own project at every fresh start, through the SDK path `.private/global/deploy.py` records in `~/.conclave/config/sdk.json`, so a project picks up kit fixes when its next run starts.

```powershell
python forge.py fleet-update ..\ExistingRepo
python forge.py fleet-update --kit unattended --scan C:\work --jobs 2
```

### `drift`: which projects need an update

`python forge.py drift` runs `diff` over every project listed under `[[projects]]` in the SDK's `.conclave/local.toml` or `.private/local.toml` (the SDK keeps the list, because a project holds no path back to it; both files are ignored by git, because where a project lives is one machine's fact, and `.conclave/local.example.toml` is its template) and prints one line per project: how many files can update, need a merge, are unrecorded (run `record`), missing, retired or incomplete, with up to 20 paths under each. It writes nothing and exits 3 when any project has one. The SDK's own scheduled task `conclave-sdk-drift` runs it every Monday at 07:30, and an exit of 3 sends the automations failure email, which is the report. Add a project by adding a `[[projects]]` table with its `name` and its `windows` path, its `posix` path or both; see `.conclave/automations/README.md`.

## Isolation

`forge.py` copies tracked skills and rules into `.agents/`, `.claude/` and `.codex/` inside the target repository with zero external path dependencies: no link or stamp points at the SDK, and the install record names files and digests only. Every repository is 100% self-contained and each agent is isolated in its own directory.

The SDK itself is the one exception: it plans, reviews and schedules its own work with the `base`, `todo`, `reviewer` and `automations` kits, so it keeps an installed copy of them that `python forge.py self-sync` refreshes from the kits (`tests/test_forge.py` fails until the two match).

## TODO Workflow Discipline

The `todo` kit's eight skills (`add-todo`, `create-todo`, `groom-plan`, `process-phase`, `process-plan`, `process-todo-file`, `process-todo-section`, `review-todo-section`), its starter `todo/` tree and `docs/todo-workflow.md` enforce the canonical Conclave-SDK execution contract:

* **Small, single-responsibility sections:** Multi-subsystem, multi-dialog, or multi-workflow work is split into small, single-responsibility sections rather than coarse umbrella sections.
* **Readable table descriptions (`<= 88` chars):** Every section heading (`## N. <Title>`), `Deliverable` cell in `Implementation Order`, and `Scope` cell in index tables is a clear noun phrase of at most 88 characters (enforced by `todo-graph.py validate`) so raw Markdown table rows stay within the `table_row` cap (120 characters unless the project sets its own) and do not wrap in raw `.md` editors.
* **Granular five-part micro-steps:** Every section carries 1 to 30 concrete micro-step items (typically 4 to 15 micro-steps, never a 1-bullet summary stub), ending with `- [ ] Commit: <message>`. Each non-Commit item names: (1) one action, (2) a concrete path/symbol/command in backticks, (3) `Done when:` observable end state in the same bullet, (4) `Cheaper substitute:` on UI and write items, and (5) a source citation when copying behavior.
* **100% complete development plan:** Running `process-plan` from start to finish leaves a 100% complete, shippable product with zero unowned SPEC controls, settings, refusal/error paths, undo/reverse paths, or persistence read-backs, and zero silent scope drops.
* **Logical step commits:** Commits follow logical steps within a section; review fix-loop commits append to the candidate range without amending.

## Roadmap

The SDK plans its own work with its own `todo` kit. The live plan is [`todo/implementation-plan.md`](todo/implementation-plan.md), generated from the TODO files, and the reasoning behind it is in [`docs/plans/2026-11-11-sdk-audit-and-roadmap.md`](docs/plans/2026-11-11-sdk-audit-and-roadmap.md).

| Phase | What it delivers |
| ----- | ---------------- |
| 0 | Three-pass review: a plan review, one round, a completion review (done) |
| 1 | An install record, `diff`, `update` and a weekly drift report |
| 2 | Unattended running: run guard for all three agents and an `unattended` kit |
| 3 | A todo graph that takes a project's own phases, Needs and caps |
| 4 | Antigravity and Codex as first-class writers |
| 5 | One command that runs every test, and generated skill copies |
| 6 | Tooling kits: language servers and build toolchains |
| 7 | The operating directive in the base kit |
| 8 | Project launchers: desktop links for each project |
| 9 | Design and safety lenses across projects |
| 10 | Public release: the private overlay and the Gemini 4 Neon writer |
| 99 | Manual work the owner does |

## Running the SDK's own plan unattended

On Windows, `pwsh scripts/start-run.ps1` starts a Claude Code session in this checkout on the latest Opus at medium effort (`-Effort` names another), with permission prompts off and a `/goal` to finish the plan through the `process-plan` skill; `-Runner agy` starts it in Antigravity on Gemini 4 Neon (`gemini-4-neon-medium`) at the same `-Effort` instead (for example `pwsh scripts/start-run.ps1 -Runner agy -Effort high`). `pwsh scripts/start-run.ps1 -InstallShortcut` puts "Conclave-SDK Claude campaign" and "Conclave-SDK Gemini campaign" on the desktop, each with the SDK's mark and its runner's badge (the shape Office's and Isotone's launchers have), and `-DryRun` prints what would run and changes nothing. A run starts only when you start it: closing its window, a crash or a reboot ends it, and nothing restarts it. When a run guard from an earlier session is held, it names that session and waits for Enter before the new session may take the run over; with no guard held, the new session is told never to take one over, so two launches cannot both write to the tree. The standing rules for such a run are in the Autonomy and ambition section of [`AGENTS.md`](AGENTS.md). The session signs in with the long-lived token in the user variable `CLAUDE_CODE_OAUTH_TOKEN` when one is stored, and with the claude.ai sign-in otherwise. The token is never printed.

## Repository Layout

| Path | Purpose |
| ---- | ------- |
| `forge.py` / `forge.cmd` | The CLI; the Commands table above lists every command. |
| `kits/base/` | Every repo: entry docs, safety skills, subagents, rules, tier check. |
| `kits/todo/` | TODO skills, `todo-graph.py`, starter `todo/` tree, workflow doc. |
| `kits/reviewer/` | Reviewer pin (one reviewer of another model family) and dispatcher. |
| `kits/automations/` | Scheduled tasks for Task Scheduler and systemd, with a failure email. |
| `kits/launchers/` | Desktop links for a project's agents, commands and site (not in the SDK itself). |
| `kits/desktop-tests/` | Windows desktop UI tests in two kinds (not in the SDK itself). |
| `kits/unattended/` | A run kept going in tmux, with its preflight (not in the SDK itself). |
| `kits/lsp/` | Language servers for the three agents, being built (not in the SDK itself). |
| `kits/toolchain-cpp/` | Build tool pins and their check for C and C++ (not in the SDK itself). |
| `kits/toolchain-web/` | Tool pins and their check for PHP and Node (not in the SDK itself). |
| `kits/laravel/`, `kits/wordpress/` | Stack kits. |
| `prompts/` | Copy-pasteable prompts to import Conclave-SDK from Gemini, Claude, or Codex. |
| `.private/plugins/` | Account-bound connection plugins in the private overlay (never installed). |
| `.private/global/` | Machine-level rules, hooks, skills, and judge in the private overlay (never installed). |
| `assets/brand/` | The banner, the icon, their renders, and the social preview. |
| `docs/` | Review prompts, the TODO workflow, specs, plans and reviews ([index](docs/README.md)). |
| `tools/` | Repository checks that belong to no kit (`verify-design-rules.py`). |
| `tests/fixtures/check-pin/` | Pins and dispatchers freezing the `--check-pin` contract. |
| `todo/` | The SDK's own TODO plan. |
| `.agents/`, `.claude/`, `.codex/` | The SDK's own `base`, `todo`, `reviewer`, `automations`. |
| `scripts/`, `.conclave/` | The SDK's own todo, reviewer and automations scripts and pins. |
| `tests/` | Suites for `todo_graph.py`, `forge.py`, kits, `test_check_pin_contract.py`. |
| `.github/` | The CI workflow (`tests.yml`), issue and pull request templates. |

## Development

**Optional tool:** [gitleaks](https://github.com/gitleaks/gitleaks) 8.19.0+ (`winget install --id Gitleaks.Gitleaks -e` on Windows, or `brew install gitleaks` on macOS/Linux) enables the pre-push secret scanner (`scripts/hooks/pre-push`). The hook refuses a push when gitleaks is missing or older than 8.19.0; install it to scan locally.

```powershell
python forge.py setup                                                    # enable hooks and clone the private overlay when accessible
python forge.py sync --check                                             # report public and overlay ahead, behind and dirty state
python forge.py sync                                                     # fast-forward and push both repositories (overlay first)
python forge.py check-all --full                                         # every suite with the gated tests (CI runs this on each push)
python forge.py check-all --only tests                                   # one suite by name; --skip <name> leaves one out
python -m unittest tests.test_forge -k markdown_table                    # while building: only the tests that cover the change
python scripts/todo-graph.py validate                                    # the SDK's own TODO tree
python forge.py self-sync                                                # after changing a kit file
```

Change a kit file in the kit, never in the SDK's installed copy. The working rules are in [`AGENTS.md`](AGENTS.md), and how to propose a change is in [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Security

Report a vulnerability privately, as [`SECURITY.md`](SECURITY.md) describes. The repository holds no secret: credentials stay in a vault and are never printed, logged or committed.

## License

Copyright 2026 Rizonetech. Licensed under the [Apache License 2.0](LICENSE). A project that copies a kit may keep its own licence, closed source included, as long as it keeps the kit's licence and attribution notices.
