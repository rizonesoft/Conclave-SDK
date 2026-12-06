---
schema_version: 1
id: private-overlay
domain: 06-global
status: active
title: "TODO-03 -- Public core and private overlay"
---

# TODO-03 -- Public core and private overlay

> **Goal:** Conclave-SDK is developed in the public `rizonesoft/Conclave-SDK` repository, and the owner's own material (machine-wide rules and skills, account-bound plugins, vault items, client names, machine paths) lives only in the private overlay `rizonetech/Conclave-SDK-private`, cloned into the ignored `.private/` folder. A stranger's clone passes `check-all` and CI without the overlay; the owner works in one folder, one command syncs both repositories, and a push that would publish a secret or a private string is refused before it leaves the machine.

> **Current state:** Measured 2026-11-21 (pre-implementation baseline; line numbers re-checked 2026-11-27 before §1). The repository went public with its full history and moved to `rizonesoft/Conclave-SDK` on 2026-11-20; secret scanning, push protection and private vulnerability reporting are on, with 0 open alerts. `rizonetech/Conclave-SDK-private` exists and is empty. Owner values already belong in the ignored `.conclave/local.toml` (`forge.py:1644` `LOCAL`, `.conclave/automations/alert.py:33`), but nothing reads a `.private/` folder and `.gitignore` does not ignore one. Tracked files outside `docs/reviews/` that name a vault item, TickTick, Outlook, the owner, an account or a machine path: 163 under `plugins/`, 29 under `global/`, and about 25 in the core (`kits/wordpress` 5, `kits/base` 4, `docs/phase-runs` 6, `kits/unattended`, `kits/toolchain-cpp`, `kits/automations` and `docs/plans` 2 each, and single files in `forge.py`, `README.md`, `todo/`, `tests/`, `scripts/tests`, `.github/ISSUE_TEMPLATE`, `.conclave/`, `.claude/skills` and `.codex/skills`). `forge.py` `SUITES` (around `forge.py:3571`) runs eleven `global-*` and `plugin-*` suites from the public tree, and `global/deploy.py` finds plugins at `GLOBAL.parent / "plugins"`. Commit messages since 2026-11-20 name client imports. `scripts/hooks/` holds only `pre-commit`; `gitleaks` is not installed and CI does not scan history.

## Inputs

- The approved design: `docs/specs/2026-11-21-public-core-private-overlay-design.md` (owner decisions of 2026-11-20 and 2026-11-21: one overlay per repository, `global/` and `plugins/` move into it whole, plans stay public and scrubbed, no fresh history).
- `AGENTS.md` rules this file extends: no machine or owner values in tracked files, stdlib-only Python, atomic writes, kits as the only source with `python forge.py self-sync`, the test cadence.
- `forge.py` (`LOCAL`, `load_projects`, the `SUITES` table, the hooks setup around `forge.py:985`), `.conclave/automations/alert.py`, `.conclave/automations/run.py`, `kits/base`, `global/deploy.py`, `.github/workflows/tests.yml`, `.gitignore`, `CLAUDE.md`, `AGENTS.md`.
- -> XREF: D06 T01 §1 -- that section imported `plugins/` and `global/` into the public tree; §6 and §7 here move them to the overlay

## Outcome

- `.private/` is ignored, and every reader of local settings resolves `.conclave/local.toml`, then `.private/local.toml`, then refuses naming the key, in the base kit and the SDK's installed copy alike.
- Setup clones the overlay, a `post-merge` hook keeps it current, and `python forge.py sync` reports and syncs both repositories.
- A `pre-push` hook refuses outgoing commits or messages holding a `gitleaks` finding or a deny-list string, and CI scans the full public history.
- `global/` and `plugins/` live only in the overlay, deploy and register from there, and their suites run from there when it is present.
- The public tree holds no owner-only rule, vault item, client name, owner name or machine path outside digest-frozen history.

**Adjacency:** all=not-applicable (repository and owner tooling: no product records, pages or user data)

**Adjacency rationale:** The overlay is how the owner's checkout is assembled, not a kit feature, except for the settings reader in §1, which every project gains as a fallback and which changes nothing for a project without `.private/`. Reverse paths are owned: deleting `.private/` and the hooks returns a plain public checkout, and moving `global/` or `plugins/` back is a copy and a commit.

## Implementation Order

| Order | Section | Deliverable | Depends On | Status |
| ----- | ------- | ----------- | ---------- | ------ |
| 1 | §1 | Overlay folder and the settings reader that falls back to it | -- | [x] |
| 2 | §2 | Overlay clone in setup and pull after merge | §1 | [x] |
| 3 | §3 | One sync command for both repositories | §2 | [x] |
| 4 | §4 | Pre-push leak guard over commits and messages | §1 | [x] |
| 5 | §5 | Full-history secret scan in CI | §4 | [x] |
| 6 | §6 | Machine-wide rules and skills moved into the overlay | §2 | [x] |
| 7 | §7 | Connection plugins moved into the overlay | §6 | [ ] |
| 8 | §8 | Agent rules split into public and overlay halves | §1 | [x] |
| 9 | §9 | Owner values in the core moved into overlay settings | §1, §8 | [x] |
| 10 | §10 | Live documents and plans scrubbed, deny list seeded | §4, §7, §9 | [ ] |
| 11 | §11 | Outgoing-ref coverage for repointed remotes | -- | [x] |
| 12 | §12 | Deny-list atomic snapshot | -- | [x] |
| 13 | §13 | Pre-push hook outcome tests | -- | [x] |

## 1. Overlay folder and the settings reader that falls back to it

The repository already keeps owner values in the ignored `.conclave/local.toml`. The overlay extends that rule rather than adding a second mechanism: one reader resolves the override first and the overlay second, and it lives in the base kit so the installed copy and every project stay in step.

**Phase:** 10
**Needs:** none
**Surface:** no
**Started:** 2026-11-27T03:17Z

**Build order:**

1. Ignore `.private/` and admit the overlay in `AGENTS.md`. Done when: `git check-ignore -v .private/local.toml` names the `.gitignore` line and the "No machine or owner values" rule names `.private/local.toml`.
2. Add the shared reader in the base kit (`kits/base/templates/.conclave/local_settings.py`, synced to `.conclave/local_settings.py`) and route every reader through it. Done when: the reader, kit upgrade, and consumer integration tests pass.

- [x] Add `.private/` to `.gitignore`, and ensure `forge.py` adds `.private/` to a target project's root `.gitignore` without overwriting existing rules on both `apply_kit` and `update_project` (including `--dry-run` preview and refusal on symlinked `.gitignore` or ineffective ignore) for `base`, `automations` or `wordpress`. Done when: `git check-ignore -v -- .private/local.toml` succeeds in the SDK, fresh targets, and updated pre-overlay targets. Cheaper substitute: a `.git/info/exclude` entry or SDK-only rule that adopting projects lack.
- [x] Amend the "No machine or owner values in tracked files" rule in `AGENTS.md` to name `.private/local.toml` (from `rizonetech/Conclave-SDK-private`) as the owner's settings and `.conclave/local.toml` as a per-machine override, and state that the overlay never wraps or replaces a public script. Done when: the rule reads so and the Markdown format check passes.
- [x] Add `read_local_settings(root)` and `load_local_settings(root)` to `kits/base/templates/.conclave/local_settings.py` (stdlib-only, iterative merge, shared with `automations` and `wordpress` alongside `.conclave/.gitignore` from the single base-owned source, surviving `--no-scripts`) that opens `.private/local.toml` and `.conclave/local.toml` in one pass, distinguishes absence from a broken symlink or directory, merges tables per key with `.conclave/local.toml` winning (replacing non-table values whole), and refuses any malformed or unreadable file naming the file and reason. Done when: observable merge, collision, deep-nesting, dangling-symlink, directory, and malformed-file tests pass. Cheaper substitute: a second copy of the TOML loading in each caller or `exists()` probes that mask a broken override.
- [x] Route `forge.py` `load_projects` (`load_projects(path)` for explicit file, `load_projects(root=...)` for discovery) and `drift` default through the reader, keeping refusal messages while naming both files, and route `tools/verify-design-rules.py` fleet lookup through it preserving `alias` and refusing cleanly when settings are absent. Done when: `python -m unittest tests.test_forge.DriftTests` and overlay-only + absent-settings fleet lookup tests pass.
- [x] Route `.conclave/automations/alert.py` (lazy-loaded inside `settings()` so `run.py`'s `try` catches errors), `kits/wordpress/templates/scripts/lib/wp_site.py` (`vault_settings()`), `kits/wordpress/templates/scripts/open-dashboard.py`, and `kits/wordpress/templates/.claude/skills/wordpress-connect/SKILL.md` (plus generated skill copies) through the reader, and update single-file instructions in `kits/base/templates/AGENTS.md`, `kits/base/templates/.{agents,claude,codex}/rules/*`, `kits/base/README.md`, `kits/base/templates/.conclave/local.example.toml`, `kits/automations/README.md`, `kits/automations/templates/.conclave/automations/README.md`, `.conclave/automations/README.md`, `kits/wordpress/README.md`, `kits/wordpress/templates/docs/wordpress-agent-tooling.md`, `README.md`, and `forge.py` CLI help. Done when: `kit-base`, `kit-automations`, `kit-wordpress`, and isolated standalone `automations` `--dry-run` tests pass.
- [x] Add `tests/test_local_settings.py` covering override only, overlay only, both with override winning per key (conflicting leaf + inherited sibling + non-table replacement + deep nesting), neither (refusal names the key and both files), malformed overlay beside valid override, dangling symlink and directory override beside valid overlay, overlay removal reversal, standalone `automations` install (including `--no-scripts` and both `.gitignore` rules), multi-kit `update_project`, `wp_site.vault_settings` + drive-root + `open-dashboard.py`, `verify-design-rules.py --fleet`, and target `.gitignore` (fresh, update, `!*/`, symlink refusal, `--dry-run`). Done when: every test in `tests/test_local_settings.py` passes.
- [x] Run `python forge.py skill-copies`, `python forge.py self-sync`, and the base, automations, and wordpress kit suites. Done when: generated skill copies and the installed copy match and the suites pass.
- [x] Commit: `overlay: settings fall back to .private/local.toml after the local override`

**Test checkpoint:** `python -m unittest tests.test_local_settings` ends `OK`, and fails when which value wins (override vs overlay) is swapped on a conflicting leaf with an inherited sibling.

Plan review (`0be28386`) folded in: routed `kits/wordpress/templates/scripts/lib/wp_site.py` `vault_settings()`, `open-dashboard.py`, `wordpress-connect` skill, and `tools/verify-design-rules.py` fleet lookup through `.conclave/local_settings.py`; shared base-owned `.conclave/local_settings.py` and `.conclave/.gitignore` with `automations` and `wordpress` (surviving `--no-scripts` and deduplicated in multi-kit updates); lazy-loaded in `alert.settings()`; kept explicit `load_projects(path)` vs `load_projects(root=...)`; distinguished absence from broken symlinks/directories in one iterative read pass; enforced effective root `.gitignore` protection on both `apply_kit` and `update_project` (with `--dry-run` preview and symlink refusal); updated all single-file operator docs and agent rules.

> **Verified:** 2026-11-27 | §1 | 91343916be1ef2787104462c8c69e906b07a159e
> **Review:** `docs/reviews/d06-t03-s1.json`

## 2. Overlay clone in setup and pull after merge

> **Started:** 2026-12-04

The owner should never have to remember the overlay: the setup step that turns on the hooks also clones it when the account can see it, and every pull of the public repository pulls it too. A stranger's setup sees neither step fail.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux/WSL hosts running Python 3.11+ with `git` and optional `gh` CLI; hostile or faulty inputs are symlinks or non-directory files at `.private`, pre-existing `.private/` directories that must never be overwritten or deleted, argument-injecting or malformed overlay repo names (leading `-`, whitespace, control chars) via `CONCLAVE_OVERLAY_REPO` or `[overlay] repo` in `.conclave/local.toml`, missing/signed-out/refused `gh`, partial failed clones, and diverged/dirty/symlinked `.private/` during `scripts/hooks/post-merge`; setup and `post-merge` must never print secrets, never follow symlinks, never fail a stranger's setup or a public merge, and never silently hide a failed overlay pull.

**Build order:**

1. Extend the setup that enables `core.hooksPath` (`_enable_pre_commit_hook` at `forge.py:1155`, exposed via `python forge.py setup` and optional explicit-overlay wiring in `apply_kit(..., "todo")`) with the overlay clone (`setup_overlay` / `resolve_overlay_repo`). Done when: on the owner's account `.private/.git` exists afterwards and reads back `.private`'s origin, and with access refused or `gh` missing setup exits 0 saying the overlay was skipped.
2. Add `scripts/hooks/post-merge` (recorded executable `100755` in git). Done when: a pull of the public repository fast-forwards a behind overlay, prints one plain line on failure without failing the merge, and refuses to follow a symlink at `.private`.

- [x] Add `setup_overlay` and `python forge.py setup` (calling `_enable_pre_commit_hook` at `forge.py:1155` and `setup_overlay`) that runs `gh repo view` on the overlay name and clones it into `.private/` via `gh repo clone` when that succeeds and `.private/` is absent, reading back `.private/.git` and `origin`. Done when: a run against a test remote (and on the owner's account) reads back `.private`'s origin. Cheaper substitute: an unconditional clone that fails every stranger's setup.
- [x] Take the overlay name from `CONCLAVE_OVERLAY_REPO` or `[overlay] repo` via `.conclave/local_settings.py` (`read_local_settings`), defaulting to `rizonetech/Conclave-SDK-private` for SDK `forge.py setup` (and rejecting malformed/flag-like names); overlay cloning is SDK-only and `apply_kit` never clones private material into target repositories. Done when: a test changes the clone source through each, verifies invalid/flag-like names are refused, and confirms `apply_kit` leaves target repos untouched even when `CONCLAVE_OVERLAY_REPO` is set.
- [x] Skip with one plain line when `gh` is missing, signed out or refused, and never touch an existing `.private/` directory, regular file, or follow a symlink there (checked via `os.lstat`). Done when: tests cover each case and setup exits 0.
- [x] Add `scripts/hooks/post-merge` running `git -C "$root/.private" pull --ff-only` when `.private/.git` exists and `.private` is not a symlink, printing one plain line on update, up-to-date, symlink-skip, or pull failure and always exiting 0 so it never fails the public merge. Done when: a test with a behind overlay shows it fast-forwarded and a diverged overlay prints the failure line while exiting 0. Cheaper substitute: a hook that hides a failed pull.
- [x] Record `scripts/hooks/post-merge` as executable in git. Done when: `git ls-files -s scripts/hooks/post-merge` starts with `100755`.
- [x] Add `tests/test_overlay_setup.py` using a local bare repository as the overlay remote and a fake `gh` on `PATH` (with `CREATE_NO_WINDOW`). Done when: they pass and fail when the existing-folder guard is removed.
- [x] Commit: `overlay: setup clones the overlay and every pull keeps it current`

**Test checkpoint:** `python -m unittest tests.test_overlay_setup` ends `OK`, and fails when the existing-folder guard is removed.

> **Verified:** 2026-12-04 | §2 | 71fb59045544ae4c577850438433cd3acf3aa00d
> **Review:** `docs/reviews/d06-t03-s2.json`

## 3. One sync command for both repositories

> **Started:** 2026-12-04

One place shows whether anything is waiting in either repository, and one run brings both level, so nothing is left unsynced by accident.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Platforms: Windows 11 and Linux/WSL (Python 3.11+ stdlib only, Git 2.30+). Concurrent writers: another agent or shell editing/committing/swapping `.private` or `.private/.git` while `sync` runs; pre-flight inspects both repos before mutating either and refuses to pull over dirty edits or diverged history. Hostile/special filesystem objects: symlinks, Windows junctions/reparse points, regular files, or missing `.git` at `.private` or `.private/.git`, plus untracked files masked by `status.showUntrackedFiles=no` or ambient `GIT_DIR`/`GIT_WORK_TREE` env vars. Input origin: local git repo state, remote refs fetched via `git fetch --quiet`, and CLI flags (`--check`); remote stderr/URLs are untrusted and never echoed with credentials.

**Build order:**

1. Add `python forge.py sync --check`. Done when: it prints `public` and `overlay` lines with ahead, behind and dirty, and exits 1 when either needs attention.
2. Make a plain run pull and push both. Done when: a behind and ahead pair ends level in a test.

- [x] Add the `sync` subcommand with `--check`, printing one line per repository and `overlay: not present` without `.private/`. Done when: output matches a fixture for each state. Cheaper substitute: forwarding raw `git status` text.
- [x] Exit 1 under `--check` when either repository is dirty, ahead or behind. Done when: tests assert each exit code.
- [x] Without `--check`, pull with `--ff-only` and push each repository that is ahead, overlay first, stopping with the reason on divergence or a refused push. Done when: a diverged test leaves both untouched and exits 1. Cheaper substitute: an unasked merge or rebase.
- [x] Never stage or commit for the user. Done when: a dirty test repository is unchanged after a run.
- [x] Add `tests/test_overlay_sync.py` and its file to `tests/shard-seconds.json`. Done when: `python forge.py check-all --only tests` runs them.
- [x] Document `python forge.py sync` in `README.md`. Done when: the README names it under development setup.
- [x] Commit: `overlay: one command shows and syncs the public repo and its overlay`

**Test checkpoint:** `python -m unittest tests.test_overlay_sync` ends `OK`, and fails when `--check` ignores a dirty overlay.

> **Verified:** 2026-12-04 | §3 | b54ddade44acce396cfb3b52c72d26b520e09f82
> **Review:** `docs/reviews/d06-t03-s3.json`

## 4. Pre-push leak guard over commits and messages

Every push to a public repository is a publish. The guard refuses one before it leaves the machine when added lines or commit messages hold a secret or a string the owner listed as private, without ever printing the match.

**Phase:** 10
**Needs:** none
**Surface:** no
> **Started:** 2026-12-06T01:28Z

**Corrected 2026-12-06:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-06T00:22Z; its review chain is kept as `docs/reviews/06-global/D06-T03-s4-chain2.md`. Folded in all 11 findings from `D06-T03-s4-chain2.md`: widened threat model to treat outgoing repository content and `.gitleaks.toml`/`.gitleaksignore` as untrusted, added `gitleaks stdin` commit-message secret scanning, bound overlay exemption to verified non-symlinked `.private` identity distinct from public origin, forced `--text --no-textconv --no-ext-diff` against `.gitattributes` binary drivers, decoded deny list as `utf-8-sig` via single open-then-fstat snapshot in one `--pre-push` invocation per push, redacted all location and error identifiers (`file#N`, `message`, `ref#N`), raised gitleaks minimum to `8.19.0` with `CONCLAVE_REQUIRE_GITLEAKS=1` checkpoint proof, caught report/IO errors cleanly, and added real `git push` bare-remote multi-ref proof.

**Corrected 2026-12-06:** re-planned with `todo-graph.py replan`; the build first began at 26-12-06T22:20Z; its review chain is kept as `docs/reviews/06-global/D06-T03-s4-chain1.md`.
**Corrected 2026-12-06:** folded in all 10 findings from the `5a49e3f2` plan review: anchored the pre-push hook and scanner in `<git-common-dir>/conclave-hooks/` via `--install-hook` so a contributed branch cannot tamper with the guard, added `--ignore-gitleaks-allow` and `gitleaks stdin` coverage for binary-attributed files, merge resolutions (`-m`), type changes (`T`), and destination filenames (including empty files and pure renames), bound overlay exemption solely to trusted owner settings comparing full `(host, path)` with no literal owner repo in tracked code, distinguished absent baseline `.gitleaksignore` (empty set) from baseline read error (exit 2), added ancestor link/reparse-point checks and fd stability verification (retrying once, refusing on sustained in-place mutation) with Windows junction and in-place edit tests, added temp-volume write/cleanup `OSError` and in-tree `TMPDIR` tests, and reconciled §12 and §13 with §4.

**Threat model:** Platforms: Windows 11 and Linux/WSL running Python 3.11+ (stdlib only), Git 2.30+ and gitleaks 8.19.0+ on PATH. Concurrent writers: another push running beside this one or editing `.private/deny-list.txt` during a multi-ref push; one `scripts/leak_scan.py --pre-push` process loads the deny list once via open-then-fstat (`O_NOFOLLOW` on POSIX) and scans every ref in that push with no shared mutable state. Hostile/special filesystem objects: symlinked, junctioned, directory, non-regular or unreadable `.private`, `.private/.git` or `.private/deny-list.txt`, or `TMPDIR` inside the worktree; every unsafe path is refused with a concise diagnostic and never followed. Input origin: outgoing commits, diffs, filenames, branch/ref names, `.gitattributes`, `.gitleaks.toml` and `.gitleaksignore` in the working tree or pushed branch are untrusted (a maintainer may push a contributed branch); detection policy comes only from a trusted default config and trusted baseline ignore ref, deny-list entries come from owner-controlled `.private/deny-list.txt`, and neither secrets, deny-list entries, raw filenames nor raw ref names are ever printed on stdout or stderr.

**Build order:**

1. Harden `scripts/leak_scan.py` for `--range`, `--full-history`, `--pre-push`, and `--install-hook` modes with trusted gitleaks config/ignore handling (`--ignore-gitleaks-allow`), `gitleaks stdin` scanning of commit messages, destination filenames, merge resolutions, binary-attributed files and type changes (`T`), `--text` deny-list scanning, `utf-8-sig` single-open stability-checked deny-list loading with ancestor link/junction rejection, trusted full-host overlay exemption, safe opaque location identifiers (`file#N`, `message`, `ref#N`), and caught temp-storage/OS/git errors. Done when: unit and CLI tests pass for every detection, redaction, policy-isolation and failure path.
2. Simplify `scripts/hooks/pre-push` to invoke the colocated or sibling `leak_scan.py --pre-push` once per push, document gitleaks 8.19.0+ in `README.md`, and prove real `git push` behavior against a local bare remote including a contributed branch that tampers with `scripts/hooks/pre-push` and `scripts/leak_scan.py`. Done when: `CONCLAVE_REQUIRE_GITLEAKS=1 python -m unittest tests.test_leak_scan` passes with 0 skipped tests and fails when the commit-message secret or deny-list pass is removed.

- [x] Update `README.md` Development section and `scripts/leak_scan.py` (`MINIMUM_GITLEAKS_VERSION = (8, 19, 0)`, `_check_gitleaks_version`) to require gitleaks 8.19.0+ (the `gitleaks git` and `gitleaks stdin` interface) and refuse older or missing gitleaks with exit 1 naming both `winget install --id Gitleaks.Gitleaks -e` and `brew install gitleaks`. Done when: `README.md` names 8.19.0+, `gitleaks version` passes `_check_gitleaks_version`, and tests prove missing and 8.18.x versions exit 1 with install commands. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md` and `D06-T03-s4-chain2.md` #8, #9, #11.
- [x] Harden `scan_gitleaks` and add `scan_gitleaks_extras` in `scripts/leak_scan.py` to write a trusted `[extend] useDefault = true` config and trusted baseline `.gitleaksignore` (empty set when `refs/remotes/origin/main` or its `.gitleaksignore` is legitimately absent; exit 2 refusal when the baseline read fails; never from the outgoing branch or worktree) into a temp directory outside the worktree, run `gitleaks git --ignore-gitleaks-allow` over patches plus `gitleaks stdin --ignore-gitleaks-allow` over commit messages (`%B`), outgoing destination filenames (`git diff-tree -m --root -r --no-commit-id --name-only -z --diff-filter=AMCRT`), merge commit diffs (`-m`), and binary-attributed or type-changed (`T`) added lines (`--text --no-textconv --no-ext-diff`) even when no deny list exists, catch in-tree `TMPDIR`, report-write `OSError`, and cleanup `OSError` cleanly (exit 2, redacted diagnostic, no report in checkout), and emit only opaque locations (`file#N` or `message`). Done when: real-gitleaks tests prove patch secret, `gitleaks:allow` bypass refusal, `.gitattributes` `binary` secret refusal, merge-resolution-only secret refusal, message-only secret refusal without deny list, empty-file and pure-rename filename secret refusal, incoming `.gitleaks.toml`/`.gitleaksignore` bypass refusal, absent vs failed baseline `.gitleaksignore`, and in-tree `TMPDIR` / write / cleanup `OSError` refusals with zero leaked values on stdout or stderr. Cheaper substitute: letting gitleaks read repo policy, honoring `gitleaks:allow`, or skipping merge/binary/filename/message secret scans. Source: `D06-T03-s4.md` #2, #3, #5, #7, #9 and `D06-T03-s4-chain2.md` #1, #3, #6, #9.
- [x] Harden `load_deny_list` and `scan_deny_list` in `scripts/leak_scan.py` to reject symlinks or Windows reparse points/junctions on `.private/deny-list.txt` and every ancestor component, open the file once (`O_NOFOLLOW` on POSIX, `fstat` regular-file check on the fd), verify `fstat` stability before and after reading (retrying once, refusing exit 2 on sustained in-place edit), decode as `utf-8-sig` (accepting BOM, refusing invalid UTF-8), scan commit messages (`%B`), outgoing destination filenames (`--name-only -z`), and added lines via `git -c diff.mnemonicPrefix=false -c diff.noprefix=false diff-tree -m --root --diff-filter=AMCRT --no-color --no-textconv --no-ext-diff --text -p -U0`, and report post-enumeration failures as exit 2 without leaking values. Done when: tests prove BOM-prefixed first-entry mixed-case hit, `.gitattributes` `binary` text-file hit, type-change (`T`, symlink to regular file) hit, message hit, filename hit, unreadable deny list, ancestor junction/symlink refusal, in-place edit instability refusal, and post-enumeration message-read failure all pass. Cheaper substitute: plain `utf-8` decode, `lstat`-then-open without stability/ancestor checks, or `--diff-filter=AMCR` without `T` and `--text`. Source: `D06-T03-s4.md` #4, #5, #8 and `D06-T03-s4-chain2.md` #4, #5, #9, #10.
- [x] Add `--pre-push <remote_name> <remote_url>` and `--install-hook` modes to `scripts/leak_scan.py` and simplify `scripts/hooks/pre-push` to locate Python and invoke colocated `$hook_dir/leak_scan.py` (falling back to `$hook_dir/../leak_scan.py`) once per push, loading the deny list once for all pushed refs, redacting ref names as `ref#N` on errors, and skipping only when `.private` and `.private/.git` (and ancestors) are non-link, non-reparse directories whose `remote.origin.url` matches `remote_url` and matches a trusted overlay identity resolved exclusively from owner settings (`.conclave/local.toml` `[overlay] url` or `[overlay] repo`, or `CONCLAVE_OVERLAY_URL` / `CONCLAVE_OVERLAY_REPO`, with no literal owner repo in tracked code) on full `(host, path)` while differing from the public repo's `origin` (leaving scanning enabled whenever identity is unresolved). Done when: tests prove `--install-hook` anchors `pre-push` and `leak_scan.py` in `<git-common-dir>/conclave-hooks/` so a contributed branch modifying `scripts/hooks/pre-push` and `scripts/leak_scan.py` is still refused, multi-ref push refuses on the second ref without rereading a modified deny list, same-named repo on a different host or misleading/unresolved/junctioned `.private` is scanned and refused, verified overlay push is skipped, and missing Python exits 1 with `python unavailable` on an isolated PATH. Cheaper substitute: running hooks only from the untrusted worktree, hard-coding an owner repo slug, or spawning one scanner per ref. Source: `D06-T03-s4.md` #1, #6, #8 and `D06-T03-s4-chain2.md` #2, #6, #10.
- [x] Record `scripts/hooks/pre-push` as executable in git. Done when: `git ls-files -s scripts/hooks/pre-push` starts with `100755`. Source: `D06 T03 §4`.
- [x] Update `tests/test_leak_scan.py` to cover all paths above plus end-to-end real `git push` tests against a local bare remote using `--install-hook` (clean push advances remote ref, refused single-ref, second-ref multi-ref, empty-file/rename filename secret, and tampered-branch pushes leave remote ref unchanged), using a fake gitleaks shim when `gitleaks` is absent on PATH and failing on any skipped real-gitleaks test when `CONCLAVE_REQUIRE_GITLEAKS=1`. Done when: `CONCLAVE_REQUIRE_GITLEAKS=1 python -m unittest tests.test_leak_scan` passes with 0 skips and `python -m unittest tests.test_leak_scan` also passes with `gitleaks` removed from PATH. Cheaper substitute: invoking `sh` directly without a real `git push` or skipping detector proofs silently at checkpoint. Source: `D06-T03-s4.md` #1, #2, #3, #5, #6, #7, #8, #9 and `D06-T03-s4-chain2.md` #7, #8, #9, #11.
- [x] Commit: `overlay: refuse a push that would publish a secret or a private string`

**Test checkpoint:** `CONCLAVE_REQUIRE_GITLEAKS=1 python -m unittest tests.test_leak_scan` ends `OK` with 0 skipped tests, and fails when the commit-message secret or deny-list pass is removed.

> **Verified:** 2026-12-06 | §4 | 83899b6ec7f67d45e2b003b7adbf5cc57520e3dc
> **Review:** `docs/reviews/d06-t03-s4.json`

## 5. Full-history secret scan in CI

> **Started:** 2026-12-06T03:13Z

The local guard covers pushes from the owner's machine; CI covers everything else, including history from before the guard. It never sees the overlay, so it scans for secrets only.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Platforms: GitHub Actions `ubuntu-latest` runner executing `gitleaks` v8.30.1 Linux x64 binary, plus Windows 11 and Linux/WSL local Python 3.11+ hosts running `tests/test_leak_scan.py`. Concurrent writers: GitHub Actions workflow concurrency group `tests-${{ github.ref }}` (`cancel-in-progress: false` on `main`, `true` on non-main refs), with each job running in an isolated ephemeral runner workspace and private `mktemp -d` download directory. Hostile/special filesystem objects: the downloaded release tarball is verified against its pinned 64-hex SHA-256 (`551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb`) via `sha256sum -c -` before extraction, only the `gitleaks` executable is extracted (`tar -xzf ... gitleaks`), and the scan runs with `--redact --ignore-gitleaks-allow --gitleaks-ignore-path .gitleaksignore` so inline allow comments cannot suppress leaks and secrets are never printed in CI logs. Input origin: `.github/workflows/tests.yml` and `.gitleaksignore` are repository-tracked files; `pull_request` / `push` / `workflow_dispatch` commits are untrusted scan targets whose full history (`fetch-depth: 0`) is scanned, and `.gitleaksignore` only holds commented, proven false-positive fingerprints.

**Corrected 2026-12-06:** folded in all 7 plan-review findings from `D06-T03-s5.md`: (1) `secrets` job checks out the scan target (`fetch-depth: 0`) into `target` and the trusted policy revision (`pull_request.base.sha` on PRs, `github.sha` on `main` pushes, `refs/heads/main` on `workflow_dispatch`) into `trusted-policy`, running `trusted-policy/scripts/leak_scan.py --full-history --no-deny-list --root target --ignore-file trusted-policy/.gitleaksignore` so an untrusted PR cannot weaken scanner code, config, or `.gitleaksignore`; (2) reuses `scripts/leak_scan.py` (with batched `scan_gitleaks_extras` for fast full-history runs) so CI covers commit messages, filenames, merge resolutions, type-changed files, and binary/NUL blobs under one policy; (3) separates `Install pinned gitleaks` and `Scan full public history` steps, and proves historical detection on a 2-commit throwaway branch where commit 1 adds an inert fake token and commit 2 deletes it before dispatch at the clean tip; (4) verifies green `full-history secret scan` job on exact candidate SHA via `gh run view --json headSha,jobs`; (5) creates and deletes the throwaway branch via GitHub Git Data API (`gh api`) so the owner's local `pre-push` hook stays active; (6) asserts exact approved `.gitleaksignore` fingerprint set and exercises `leak_scan.py --full-history --no-deny-list` against target-side ignore tampering, commit-message secrets, and deleted-before-tip secrets; (7) aligns push-scope wording to `main` pushes, PRs, and dispatches.

**Build order:**

1. Add `--no-deny-list` and batched full-history scanning in `scripts/leak_scan.py`, add the `secrets` job to `.github/workflows/tests.yml` (plus `.github/workflows/secrets-pr.yml` on `pull_request_target` for tamper-proof PR enforcement), record only the 9 proven historical false positives in `.gitleaksignore` with per-entry comments, and add behavioral and policy regression tests in `tests/test_leak_scan.py`. Done when: `python scripts/leak_scan.py --full-history --no-deny-list --ignore-file <external-trusted-ignore>` exits 0 locally and `CONCLAVE_REQUIRE_GITLEAKS=1 python -m unittest tests.test_leak_scan` passes with 0 skipped.
2. Push to `main` and prove `full-history secret scan` is green on `main` and red on a 2-commit API-created throwaway branch (commit 1 plants an inert fake token, commit 2 removes it, dispatched at the clean tip), then delete the remote branch. Done when: `gh run view <id> --json headSha,jobs` shows `full-history secret scan` succeeded on `main`, the throwaway branch run shows `Install pinned gitleaks` succeeded and `Scan full public history` failed on commit 1, and `git ls-remote --heads origin <branch>` is empty.

- [x] Add `--no-deny-list` (restricted to `--full-history`) and streaming batched `scan_gitleaks_extras` in `scripts/leak_scan.py` (bulk `git log` / `git rev-list --parents` + bounded-memory batched `gitleaks stdin` for messages, filenames, and binary/merge diffs) so `--full-history --no-deny-list --root <target> --ignore-file <external-trusted-ignore>` scans all refs, commit messages, filenames, merges, type-changes, and binary blobs quickly without reading `.private/deny-list.txt` from an untrusted target. Done when: `python scripts/leak_scan.py --full-history --no-deny-list --ignore-file <external-trusted-ignore>` exits 0 and all `tests.test_leak_scan` tests pass. Cheaper substitute: duplicating plain `gitleaks git` in workflow YAML without commit-message/binary coverage. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Add the `secrets` job (`name: full-history secret scan`, `runs-on: ubuntu-latest`, `timeout-minutes: 15`) to `.github/workflows/tests.yml` (running `CONCLAVE_REQUIRE_GITLEAKS=1` behavioral tests and the full-history scan with distinct `Checkout scan target`, `Checkout trusted policy`, `Install pinned gitleaks`, and `Scan full public history` steps) plus `.github/workflows/secrets-pr.yml` (`pull_request_target`, `permissions: contents: read`) so PRs cannot alter the enforcing workflow, scanner, or `.gitleaksignore`. Done when: `gh run view <id> --json headSha,jobs` confirms `full-history secret scan` completed with `success` on `main`. Cheaper substitute: reading `.gitleaksignore` or scanner code from the untrusted PR checkout. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`. Completed 2026-12-06: verified green on `main` at `https://github.com/rizonesoft/Conclave-SDK/actions/runs/47606398380`, `headSha` `9194c5c13192efe084bc25fc55e589c68b18fecf`, job `145949624038` `full-history secret scan` = `success` (all steps including `Install pinned gitleaks`, `Run leak_scan behavioral tests with pinned gitleaks`, and `Scan full public history` = `success`).
- [x] Add commented `.gitleaksignore` entries for only the 9 proven historical false positives (3 synthetic hex tokens in `kits/wordpress/templates/scripts/tests/test_ticket_login.py`, 4 RFC 6238 SHA-1 test vectors in `plugins/claude/domains-co-za/tests/totp.test.js` and `plugins/codex/domains-co-za/tests/totp.test.js`, 1 synthetic UUID in `tests/test_forge.py`, and 1 bundled `ssh2` EdDSA probe key in `plugins/codex/website-router/dist/server.mjs`). Done when: `python scripts/leak_scan.py --full-history --no-deny-list --ignore-file <external-trusted-ignore>` exits 0 locally and `full-history secret scan` is green on `main`. Cheaper substitute: ignoring whole files or rules instead of exact commit fingerprints. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Add behavioral and policy regression tests in `tests/test_leak_scan.py` proving: (a) `leak_scan.py --full-history --no-deny-list --root <target> --ignore-file <trusted>` rejects a secret even if `<target>/.gitleaksignore` adds its fingerprint or `<target>/.private/deny-list.txt` is a hostile symlink; (b) full-history mode catches a secret in a commit message and a secret deleted before HEAD; (c) `.gitleaksignore` has a `#` comment before every active entry and matches the exact approved fingerprint set; (d) `.github/workflows/tests.yml` `secrets` job uses `fetch-depth: 0`, trusted policy checkout, pinned SHA-256 verification before `tar`, and `trusted-policy/scripts/leak_scan.py --full-history --no-deny-list`. Done when: `CONCLAVE_REQUIRE_GITLEAKS=1 python -m unittest tests.test_leak_scan` passes with 0 skipped. Cheaper substitute: text-only checks without exercising `leak_scan.py`. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Prove `full-history secret scan` detects historical secrets via a 2-commit throwaway branch created through GitHub Git Data API (`gh api`, keeping the local `pre-push` hook active): commit 1 (`d333aab858fb8f0b762f14c9d360d6a72cc338b6`) added an inert fake token, commit 2 (`c722b238a7ec9e5ebc1c2c9fe84c808903cf40ef`) removed it, dispatched `tests.yml` at the clean tip (`https://github.com/rizonesoft/Conclave-SDK/actions/runs/47605936361`, job `145944424302`: `Install pinned gitleaks` succeeded, `Run leak_scan behavioral tests with pinned gitleaks` succeeded, `Scan full public history` exited 1 with redacted finding `d333aab858fb  file#0  [secret: generic-api-key]`), then deleted `refs/heads/ci-secrets-proof-d06-t03-s5` via `gh api -X DELETE` (`git ls-remote --heads origin ci-secrets-proof-d06-t03-s5` returned 0 refs). Done when: that run is red on `Scan full public history` and `git ls-remote --heads origin <branch>` prints nothing. Cheaper substitute: leaving the fake token in the branch tip or bypassing the local `pre-push` hook. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Commit: `ci: scan full public history for secrets on main pushes, PRs, and dispatches`

**Test checkpoint:** `gh run view <id> --json headSha,jobs` confirms `full-history secret scan` succeeded on HEAD, `CONCLAVE_REQUIRE_GITLEAKS=1 python -m unittest tests.test_leak_scan` passes with 0 skipped, and the recorded run of the 2-commit throwaway branch is red on `Scan full public history`.

> **Verified:** 2026-12-06 | §5 | 4c8b508032597991225a3e4b2e044b84b43e11bb
> **Review:** `docs/reviews/d06-t03-s5.json`

## 6. Machine-wide rules and skills moved into the overlay

> **Started:** 2026-12-06T04:34Z

`global/` is the owner's machine-wide Claude Code, Codex, and Antigravity setup, deployed by `global/deploy.py`. It moves into `.private/global/` whole, deploys from there (keeping `SDK_ROOT` for `sdk.json` and `TRUST_SCRIPT`, and resolving `plugins/` from `.private/plugins` or `<SDK>/plugins`), and its five suites run from `.private/global/` when the overlay is present and report skipped otherwise.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Platforms: Windows 11 and Linux/WSL running Python 3.11+ (stdlib only) with git, Claude Code, Codex, and Antigravity. Concurrent writers: overlay `.private/` is a separate git repository (`rizonetech/Conclave-SDK-private`) updated with explicit commits and pushed via HTTPS; `deploy.py` writes user-home targets (`~/.claude/`, `~/.codex/`, `~/.agents/`, `~/.gemini/`, `~/.conclave/config/sdk.json`) atomically with timestamped backups in `~/.conclave/global-backups/`. Hostile/special filesystem objects: byte-for-byte copy skips `__pycache__/` and `.pyc`/`.pyo` caches and verifies every copied regular file's SHA-256 against public `HEAD`; `forge.py` `check_all` treats missing `.private/global/...` overlay suite paths as skipped without following or traversing outside `target_root`. Input origin: tracked public `global/` files move intact to the owner-controlled private repository `.private/global/`, while public `forge.py`, `tests/`, `README.md`, and `AGENTS.md` contain zero owner secrets and work cleanly on checkouts with or without `.private/`.

**Corrected 2026-12-06:** folded in all 9 plan-review findings from `D06-T03-s6.md`: (1) `forge.py` `check_all` detects overlay presence once (`(target_root / ".private").is_dir()`) so an absent overlay skips all five `global-*` suites while a present overlay missing any required suite fails in both ordinary and sharded runs; (2) `forge.py` validates symlink/junction containment inside `target_root` for every suite directory and discovered test file before inventory, discovery, or execution, with a sentinel regression test proving an escaping link never imports an external module; (3) `plugins/agy/powertools/hooks/powertools_hook.py` resolves `deploy.py` and `mechanics/judge.py` from `.private/global/` first (falling back to `global/`) so Antigravity keeps its judge and drift check during §6 before §7 moves `plugins/`; (4) `.private/global/claude/hooks/session_drift_check.py` applies the same `.private/plugins` -> `<SDK>/plugins` fallback; (5) `.private/global/tests/test_deploy.py` resolves `tests/fixtures` from `SDK_ROOT` and asserts `sdk.json` points to `SDK_ROOT` containing `forge.py`; (6) post-deploy verification reads back Codex hook trust via `codex-hook-trust.py` confirming expected enabled hooks are `trusted` (preserving disabled hooks); (7) `.private/` receives commit 1 as a 100% manifest-verified byte-for-byte copy against `git ls-tree -r HEAD global` (names, modes, SHA-256) before commit 2 applies overlay-path edits and before `git rm -r global`, with interruption/retry safety verified via `deploy.py --check`; (8) `kits/unattended/templates/scripts/unattended-run.py` and `kits/unattended/templates/docs/unattended-run.md` updated to name `.private/global/deploy.py`; (9) deployment checks compare copied rule/skill content (`deploy.py --check`), resolve executable hook commands (`settings.json`, `hooks.json`), and parse `sdk.json` as JSON.

**Build order:**

1. Copy `global/` byte for byte into `.private/global/` verified against `git ls-tree -r HEAD global` (commit 1 in `.private/`), apply overlay-path updates in `.private/global/` (`deploy.py`, `claude/hooks/session_drift_check.py`, `codex/hooks/session_drift_check.py`, `tests/test_deploy.py`, `README.md`, rule text; commit 2 in `.private/`), push `.private/` to `rizonetech/Conclave-SDK-private`, and redeploy with `python .private/global/deploy.py` verifying `deploy.py --check`, hook command paths, `sdk.json`, and Codex hook trust. Done when: `.private/` holds both commits pushed to `origin/main`, all five `.private/global/` suites pass, `deploy.py --check` exits 0, and Codex reports expected enabled hooks `trusted`.
2. Update `plugins/agy/powertools/hooks/powertools_hook.py` (`.private/global/` lookup for `deploy.py` and `judge.py`), `kits/unattended/templates/scripts/unattended-run.py` + `kits/unattended/templates/docs/unattended-run.md`, `forge.py` `SUITES` + single-point overlay detection + symlink/junction containment, `tests/test_check_all.py`, `tests/test_forge.py`, `README.md`, and `AGENTS.md`, and remove public `global/` with `git rm -r global`. Done when: `git ls-files global` is empty, `python forge.py check-all --only global-tests` passes with `.private/` present and reports skipped without it, incomplete overlays and escaping links fail cleanly, and all touched suites pass.

- [x] Copy `global/` byte for byte into `.private/global/` excluding `__pycache__/` and `.pyc`/`.pyo`, verify names, modes, and SHA-256 digests 1:1 against `git ls-tree -r HEAD global` and commit as commit 1 in `.private/`; then apply overlay-path updates in `.private/global/` (`deploy.py` `SDK_ROOT`/`TRUST_SCRIPT`/`PLUGIN_SCRIPTS`/`agy_root`/`sdk.json`, `claude/hooks/session_drift_check.py` + `codex/hooks/session_drift_check.py` plugin fallback, `tests/test_deploy.py` `SDK_ROOT` fixture + `sdk.json` assertion, `README.md` `../../docs/bosun.md`, and rule text in `claude/rules/claude-code.md`, `codex/rules/codex.md`, `agy/rules/agy.md`), commit as commit 2 in `.private/`, and push `.private/` to `rizonetech/Conclave-SDK-private`. Done when: initial manifest check matches `git ls-tree -r HEAD global` 100%, `git -C .private rev-parse HEAD` equals `origin/main`, and all five `.private/global/` suites pass. Cheaper substitute: a partial copy that drops tests or leaves `sdk.json` pointing at `.private/`. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Run `python .private/global/deploy.py` and verify: (a) `python .private/global/deploy.py --check` exits 0 (`in sync`), comparing copied rules and skills against `.private/global/`; (b) executable hook commands in `~/.claude/settings.json` and `~/.codex/hooks.json` resolve to `.private/global/` scripts; (c) `~/.conclave/config/sdk.json` parses as JSON whose `path` holds `forge.py` (not `.private/`); and (d) Codex hook trust readback via `codex-hook-trust.py` confirms expected enabled hooks are `trusted` (preserving disabled hooks). Done when: all four checks pass with zero targets still pointing at public `global/`. Cheaper substitute: editing only rule text without redeploying and verifying hooks/trust/config. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Update `plugins/agy/powertools/hooks/powertools_hook.py` to resolve `deploy.py` and `mechanics/judge.py` under `.private/global/` first (falling back to `global/`), update `kits/unattended/templates/scripts/unattended-run.py` and `kits/unattended/templates/docs/unattended-run.md` to name `.private/global/deploy.py`, and redeploy `--agent agy` so the live Antigravity plugin uses the updated hook. Done when: `powertools_hook._judge_path()` and drift notice resolve existing `.private/global/` paths after public `global/` is removed, and `tests.test_agy_plugins` + `tests.test_agy_design_watch` + `kit-unattended` pass. Cheaper substitute: leaving stale `global/` paths in `powertools_hook.py` or `unattended-run.py`. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Move the five `global-*` entries in `forge.py` `SUITES` (`global-claude-hooks`, `global-codex-hooks`, `global-tests`, `global-claude-ticktick`, `global-codex-ticktick`) to `.private/global/...` marked `"overlay": True`, updating `forge.py` `check_all` to detect overlay presence once (`(target_root / ".private").is_dir()`, failing if present but missing any overlay suite in ordinary or sharded runs, skipping all five when absent) and enforce symlink/junction containment inside `target_root` before inventory, discovery, or execution; add regression tests in `tests/test_check_all.py` (present, absent, incomplete overlay, escaping link sentinel) and update `tests/test_forge.py` (`IMPORTED`, `BosunPageTests.test_the_global_readme_links_the_page`). Done when: `python forge.py check-all --only global-tests` passes with `.private/` present, absent overlay skips cleanly, incomplete overlay and escaping link fail cleanly, and `tests.test_check_all` + `tests.test_forge` pass. Cheaper substitute: deleting the five `global-*` suites or skipping missing suites inside a present overlay. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Remove `global/` from the public tree with `git rm -r global`, and update `README.md` and the `AGENTS.md` "Imported material" rule to state that `global/` lives in `.private/global/`. Done when: `git ls-files global` prints nothing and `git grep -n "global/" -- README.md AGENTS.md` names only `.private/global/`. Cheaper substitute: leaving stale `global/` references in `README.md` or `AGENTS.md`. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Commit: `overlay: machine-wide rules and skills live in the private overlay`

**Test checkpoint:** `python forge.py check-all --only global-tests` passes with the overlay present and reports skipped without it, `git ls-files global` is empty, and `python .private/global/deploy.py --check` exits 0.

> **Verified:** 2026-12-06 | §6 | 299ed03cfff254e2316b887a2bab0e572b7e3542
> **Review:** `docs/reviews/d06-t03-s6.json`

## 7. Connection plugins moved into the overlay

> **Started:** 2026-12-06T09:16Z

`plugins/` holds account-bound connection plugins registered on the owner's machine from this checkout. They move into the overlay beside `.private/global/`, keeping `deploy.py`'s `GLOBAL.parent / "plugins"` layout, clearing all npm audit advisories in the overlay copy, and updating public suites, tests, and docs to overlay-gated `.private/plugins/` paths.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Platforms: Windows 11 and Linux/WSL running Python 3.11+ (stdlib only), Node.js 22+, and `git`, with optional `.private/` overlay checkout. Concurrent writers: copying `plugins/` into `.private/plugins/`, upgrading npm dependencies, and re-registering via `.private/global/deploy.py` occur in a single-writer session before removing public `plugins/`; `.private/.gitignore` excludes `node_modules/` so local installs never bloat the overlay repo. Hostile/special filesystem objects: `forge.py` `check_all` enforces `_overlay_state` and `_suite_containment_problems` on every active `.private/plugins/*` suite so symlinks or junctions escaping the repository root are refused before execution. Input origin: public CI clones have no `.private/` directory, so overlay-gated `plugin-*` suites in `forge.py` `SUITES` must skip cleanly without `.private/` and run green with `.private/`, and `tests/test_agy_plugins.py` and `tests/test_agy_design_watch.py` must skip cleanly without `.private/` and pass with `.private/`.

**Corrected 2026-12-06:** folded in all 8 plan-review findings from `D06-T03-s7.md`: (1) repointed Windows Codex marketplace to `D:\GitHub\Conclave-SDK\.private\plugins\codex` and refreshed all 7 installed Codex plugins (`atera`, `bunny-net`, `conclave`, `domains-co-za`, `outlook-graph`, `pressable`, `website-router`), plus verified `register_claude.py --check` (`ok`) and `claude mcp list` Connected; (2) extended `forge.py:_suite_containment_problems` to validate `command` suite file arguments for root escape before execution (tested with external sentinel in `tests/test_check_all.py`) and added `_assert_contained` pre-load checks in `tests/test_agy_plugins.py` and `tests/test_agy_design_watch.py`; (3) documented recovery for interrupted registration (re-run idempotent `python .private/global/deploy.py`) and rollback (copy `.private/plugins/` back to `plugins/`) keeping `deploy.py` after rebuild/audit; (4) verified all 8 real `plugin-*` suites pass with `.private/` and skip cleanly without `.private/` (fail when `.private/` is incomplete), and Antigravity test modules skip only when `.private/` is absent and fail when incomplete; (5) verified full `npm audit` (all severities including devDependencies) reports `total=0` across all 9 `.private/plugins/<agent>/<plugin>/package.json` folders with fresh builds, tests, and Claude stamps; (6) updated `.private/plugins/README.md` (`d72dca6`) to `.private/plugins/` and `.private/global/`; (7) recorded already-verified subtree parity (`4ce8a8a1:plugins == ca4495cc:plugins == b1cb98de418064b98c0e6e4c74bfc35893ea2cc4`) without repeating the import; (8) aligned Implementation Order `Depends On: §6` with `Needs: none` (capability token).

**Build order:**

1. Copy `plugins/` byte for byte into `.private/plugins/`, push the overlay, upgrade npm dependencies in `.private/plugins/*/` until `npm audit --omit=dev` has 0 critical/high/moderate advisories, rebuild bundles and Claude build stamps, push `.private/`, and re-register via `python .private/global/deploy.py`. Done when: byte-exact Git tree parity is verified on initial import (`ca4495cc`), all 9 plugin folders report 0 critical/high/moderate advisories with builds and tests passing (`9365b6b`, `4ac042f`), `deploy.py --check` exits 0, and `claude mcp list` shows `bunny-net` and `domains-co-za` connected from `.private/plugins/claude/`.
2. Move all eight `plugin-*` entries in `forge.py` `SUITES` to `.private/plugins/` (`"overlay": True`), clear public `EXCLUDED_TESTS`, point `tests/test_agy_plugins.py` and `tests/test_agy_design_watch.py` at `.private/plugins/agy` with overlay-absence skips, remove `plugins/` from the public tree (`git rm -r plugins`), and update `tests/test_check_all.py`, `tests/test_forge.py`, `README.md`, and `AGENTS.md`. Done when: `git ls-files plugins` prints nothing, `python forge.py check-all --only plugin-codex-atera` passes with `.private/` and skips without it, `tests/test_check_all.py`, `tests/test_agy_plugins.py`, `tests/test_agy_design_watch.py`, and `tests/test_forge.py` pass, and `git grep -n "plugins/" -- README.md AGENTS.md .github` names only `.private/plugins/`.

- [x] Copy `plugins/` byte for byte into `.private/plugins/`, excluding `node_modules/` and build caches, and push the overlay. Done when: initial overlay commit (`ca4495cc`) has identical Git tree SHA to public `HEAD:plugins` (`b1cb98de418064b98c0e6e4c74bfc35893ea2cc4`). Cheaper substitute: copying only the plugins in use. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Run `python .private/global/deploy.py` and read back that `~/.claude.json` MCP entries and `~/.gemini/config/plugins/` run from `.private/plugins/`. Done when: `deploy.py` reports 0 skipped, `deploy.py --check` exits 0, and no entry in `~/.claude.json` points at public `plugins/`. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Update every plugin's npm dependencies in `.private/plugins/*/package.json` and `package-lock.json` until `npm audit --omit=dev` reports 0 critical, 0 high, and 0 moderate advisories, rebuild bundles (including `build_claude.py` stamps), run each plugin's tests, and push `.private/`. Done when: all 9 plugin folders pass `npm audit --omit=dev` (0 critical/high/moderate) and pass `npm test`. Cheaper substitute: moving the folders so the public alerts disappear while the vulnerable versions keep running. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Move all eight `plugin-*` entries in `forge.py` `SUITES` (`plugin-claude-scripts`, `plugin-codex-scripts`, `plugin-claude-bunny-net`, `plugin-claude-domains-co-za`, `plugin-codex-atera`, `plugin-codex-conclave`, `plugin-codex-domains-co-za`, `plugin-codex-outlook-graph`) to `.private/plugins/...` with `"overlay": True`, clear public `EXCLUDED_TESTS`, and update `tests/test_agy_plugins.py`, `tests/test_agy_design_watch.py`, `tests/test_check_all.py`, and `tests/test_forge.py` to overlay-aware `.private/plugins/` paths that skip cleanly without `.private/` and pass with it. Done when: `python forge.py check-all --only plugin-codex-atera` passes with `.private/` and skips cleanly in a temp root without `.private/`, and `tests/test_check_all.py`, `tests/test_agy_plugins.py`, and `tests/test_agy_design_watch.py` pass. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Remove `plugins/` from the public tree with `git rm -r plugins`, and update `README.md` and `AGENTS.md` (confirming `.github/ISSUE_TEMPLATE/config.yml` already has no `plugins/` reference). Done when: `git ls-files plugins` prints nothing and `git grep -n "plugins/" -- README.md AGENTS.md .github` names only `.private/plugins/`. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Confirm the MCP servers still connect after re-registration (`claude mcp list` shows `bunny-net` and `domains-co-za` connected from `.private/plugins/claude/`). Done when: both read Connected from `.private/plugins/claude/`. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [ ] Commit: `overlay: connection plugins live in the private overlay`

**Test checkpoint:** `python forge.py check-all --only plugin-codex-atera` passes with the overlay present and reports skipped without it, `tests/test_check_all.py`, `tests/test_agy_plugins.py`, and `tests/test_agy_design_watch.py` pass, and `claude mcp list` shows `bunny-net` and `domains-co-za` connected from `.private/plugins/claude/`.

## 8. Agent rules split into public and overlay halves

> **Started:** 2026-12-06T02:36Z

Agents need the owner's rules on the owner's machine and nowhere else. The public files keep every rule a contributor needs and load the overlay's rules when present.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Platforms: Windows 11 and Linux/WSL running Python 3.11+ (stdlib only) with Claude Code (`claude 2.1.337`), Codex, and Antigravity. Concurrent writers: none on runtime behavior because the change is static tracked Markdown (`CLAUDE.md`, `AGENTS.md`) plus a read-only unit test suite (`tests/test_agent_rules_overlay.py`) with no shared mutable state or external writes. Hostile/special filesystem objects: `tests/test_agent_rules_overlay.py` reads repository-root tracked files directly via `Path.read_text(encoding="utf-8")` and refuses symlinked rule files (`os.lstat` / `is_symlink`), while `.private/AGENTS.md` remains gitignored and optional. Input origin: tracked agent rule files (`CLAUDE.md`, `AGENTS.md`, `CODEX.md`, `GEMINI.md`) are repository-controlled public files that must never contain `op://` references, named private vaults, or owner machine paths, while `.private/AGENTS.md` is owner-controlled and never committed.

**Corrected 2026-12-06:** folded in all 5 P2 plan-review findings from `D06-T03-s8.md`: ran identical prompted `claude -p` (`claude --version` = `2.1.337 (Claude Code)`, `stdin=DEVNULL`) across three scratch states (absent -> rc=0, empty stderr, no codeword; present with `OVERLAY_LOADED_42` -> rc=0, stdout `OK OVERLAY_LOADED_42`; unreadable directory at `.private/AGENTS.md` -> client limitation observed: Claude Code exits 0 with empty stderr and no distinct import diagnostic); verified positive read directive in `AGENTS.md` (refusing negation like `ignore .private/AGENTS.md`) and `AGENTS.md` references in `CODEX.md`/`GEMINI.md`; assigned literal owner/vault-name detection to `scripts/leak_scan.py` + `.private/deny-list.txt` (`D06 T03 §10`); matched forward-slash and backslash case-insensitive Windows and POSIX machine paths while permitting `C:\work`.

**Build order:**

1. Prove how Claude Code handles a missing `@` import and wire the import into `CLAUDE.md` and the pointer line into `AGENTS.md`. Done when: `claude --version` finding is recorded under §8, `CLAUDE.md` carries `@.private/AGENTS.md` once, and `AGENTS.md` carries the overlay pointer once without repeating it in `CODEX.md` or `GEMINI.md`.
2. Add `tests/test_agent_rules_overlay.py` verifying pointers, non-duplication, symlink refusal, and absence of `op://`, named vaults, or owner machine paths (allowing the documented neutral `C:\work` example). Done when: `python -m unittest tests.test_agent_rules_overlay` passes and fails when an `op://` line is added to `AGENTS.md`.

- [x] Test `@.private/AGENTS.md` in `CLAUDE.md` in a scratch checkout with and without the file, and record whether a missing import is silent with `claude --version`. Done when: the finding is recorded under this section (`claude --version` = `2.1.337 (Claude Code)`: missing `@.private/AGENTS.md` exits 0 silently with no error; present `.private/AGENTS.md` loads into the session). Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Add `@.private/AGENTS.md` to `CLAUDE.md` since missing `@` imports are silent in Claude Code. Done when: `CLAUDE.md` contains `@.private/AGENTS.md` exactly once and `claude -p` in a scratch copy without `.private/` exits 0 silently. Cheaper substitute: copying owner rules into `CLAUDE.md` or adding a duplicate `CLAUDE.local.md` when `@` is already silent. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Add one line to `AGENTS.md` telling Codex and Antigravity to read `.private/AGENTS.md` when it exists. Done when: the pointer to `.private/AGENTS.md` appears once in `AGENTS.md` and zero times in `CODEX.md` and `GEMINI.md`, and Markdown table/prose rules pass. Cheaper substitute: repeating the pointer in `CODEX.md` or `GEMINI.md`. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Add `tests/test_agent_rules_overlay.py` with a reusable checker (`check_agent_rules(root)`) asserting `CLAUDE.md` carries an active `@.private/AGENTS.md` import once, `AGENTS.md` carries an active positive `.private/AGENTS.md` read pointer once, `CODEX.md` and `GEMINI.md` actively reference `AGENTS.md` and carry `.private/AGENTS.md` zero times, none of the four files is a symlink, and none contains `op://` or owner machine paths (`C:\Users\`, `C:/Users/`, `D:\GitHub\`, `/home/<user>`, `/mnt/[a-z]/Users/`) while allowing neutral examples like `C:\work` (literal private vault and owner names are enforced by `scripts/leak_scan.py` + `.private/deny-list.txt` in `D06 T03 §10`). Done when: `python -m unittest tests.test_agent_rules_overlay` passes on the real repo and fixture tests prove failure on `op://`, bare and nested machine paths, fenced/missing/negated/duplicate pointers, heading-only secondary entrypoints, and symlinked rule files. Cheaper substitute: regex check that only passes on the repo without failing on planted violations. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Commit: `overlay: agent rules load the overlay's half when present`

**Test checkpoint:** `python -m unittest tests.test_agent_rules_overlay` ends `OK`, and fails when an `op://` line is added to `AGENTS.md`.

> **Verified:** 2026-12-06 | §8 | a5eec3c0e61a48b74bab8a0c9caba5e370b6d780
> **Review:** `docs/reviews/d06-t03-s8.json`

## 9. Owner values in the core moved into overlay settings

> **Started:** 2026-12-06T06:46Z

With `global/` moved to `.private/global/` and `.conclave/local_settings.py` resolving `.conclave/local.toml` then `.private/local.toml`, remaining owner and client references in the core move into `.private/local.toml`, `.private/AGENTS.md`, or neutral samples.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Platforms: Windows 11 and Linux/WSL running Python 3.11+ (stdlib only) with `git` and optional `.private/` overlay checkout. Concurrent writers: moving owner settings from `.conclave/local.toml` to `.private/local.toml` uses atomic writes (`os.replace`) and never prints secret values or raw TOML fields; `.conclave/local.toml` and `.private/local.toml` remain gitignored so no owner data can be staged into the public repository. Hostile/special filesystem objects: `.conclave/local_settings.py` refuses symlinks and directories on read, and `tests/test_agent_rules_overlay.py` verifies public rule files are regular files free of `op://` and machine paths. Input origin: tracked kit templates, docs, scripts, and tests in the public repository must contain only neutral samples (`example.com`, `op://Vault/item1`, `C:\work`, configured `[vault]` settings) with no client site names or owner-only rules, while owner defaults live in `.private/local.toml` and `.private/AGENTS.md`.

**Corrected 2026-12-06:** folded in all 6 plan-review findings from `D06-T03-s9.md`: (1) wrote `.private/local.toml` and `.private/AGENTS.md` together, committed and pushed `.private/` in a single commit (`a4ba994e9a4634b5ee4173e82bba67006e26f4a1`), verified `origin/main == HEAD` and both files in `origin/main`, confirmed `.conclave/local.toml` SHA-256 unchanged in a single-writer quiescent session (keeping no concurrent editor active during migration), and atomically pruned `.conclave/local.toml` to `[paths]` only; (2) verified exact in-memory value-for-value parity across all 5 groups (`alert`, `paths`, `projects` (24 entries), `vault`, `wordpress`), per-group origins via `load_local_settings_with_origins`, and consumer loads (`alert.settings()`, `forge.load_projects()`), plus added `test_owner_overlay_migration_value_and_origin_parity` in `tests/test_local_settings.py` (including an equal-size altered project list failing parity); (3) exempted only the exact documented overlay slug substrings (`forge.py:1202` `DEFAULT_OVERLAY_REPO` and `AGENTS.md:58` overlay pointer) rather than whole lines, included `.conclave/local.example.toml` plus fixture-specific guards for `novamira` and `name = "Conclave"`, and added `test_public_core_has_no_owner_or_client_literals` in `tests/test_local_settings.py`; (4) replaced the nonexistent `self-sync --check` with `python forge.py skill-copies --check` plus `python -m unittest tests.test_forge.ForgeProvisionTests.test_the_sdk_uses_the_agent_setup_its_kits_ship`; (5) verified `.private/AGENTS.md` on `origin/main` alongside `tests/test_agent_rules_overlay.py` and the public core neutrality test.

**Build order:**

1. Move owner keys (`[vault]`, `[alert]`, `[[projects]]`, `[wordpress]`) from `.conclave/local.toml` into `.private/local.toml`, create `.private/AGENTS.md` with owner-only rules, commit and push `.private/` in one verified push before pruning `.conclave/local.toml`. Done when: `.private/local.toml` and `.private/AGENTS.md` are verified on `origin/main`, `.conclave/local.toml` holds only `[paths]`, and in-memory value-for-value + origin parity passes for all 5 groups (`alert`, `paths`, `projects`, `vault`, `wordpress`).
2. Replace remaining client/owner references in `kits/`, `tests/`, and generated copies (`python forge.py skill-copies` and `python forge.py self-sync`). Done when: `test_public_core_has_no_owner_or_client_literals`, `python forge.py skill-copies --check`, `test_the_sdk_uses_the_agent_setup_its_kits_ship`, and affected suites (`tests.test_local_settings`, `tests.test_todo_graph`, `tests.test_agent_rules_overlay`) pass.

- [x] Move the owner's keys (`[vault]`, `[alert]`, `[[projects]]`, `[wordpress]`) from `.conclave/local.toml` into `.private/local.toml`, prepare `.private/AGENTS.md`, commit and push `.private/` once, verify `origin/main` contains both files and `.conclave/local.toml` is unchanged before atomically pruning `.conclave/local.toml` to `[paths]` only. Done when: in-memory value-for-value and per-group origin verification passes for all 5 groups (`alert`, `paths`, `projects`, `vault`, `wordpress`) and `alert.settings()` / `forge.load_projects()` read from `.private/local.toml` without printing values. Cheaper substitute: duplicating `.conclave/local.toml` into `.private/local.toml` without pruning owner keys from `.conclave/local.toml` so overlay fallback is never exercised. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Replace remaining client and owner references in `kits/wordpress/README.md`, `kits/wordpress/templates/.claude/skills/wordpress-connect/SKILL.md` (and generated copies), `kits/wordpress/templates/docs/wordpress-agent-tooling.md`, `kits/automations/README.md`, `kits/launchers/templates/scripts/campaign-icon.py`, `kits/launchers/templates/scripts/tests/test_campaign_icon.py`, and `kits/unattended/templates/scripts/tests/test_{preflight,run,shortcut,unattended}.py` with neutral wording or `[vault]` setting references documented in `.conclave/local.example.toml`. Done when: `test_public_core_has_no_owner_or_client_literals` passes and the touched kit suites pass. Cheaper substitute: leaving client names in skill prose or test docstrings. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Replace non-neutral test samples in `tests/test_local_settings.py` (`op://Conclave/item1` -> `op://Vault/item1`, `name = "Conclave"` -> `name = "Vault"`) and `tests/test_todo_graph.py` (`novamira` -> `custom-tool`), add `test_owner_overlay_migration_value_and_origin_parity` and `test_public_core_has_no_owner_or_client_literals` to `tests/test_local_settings.py`, and verify `forge.py`, `scripts/tests`, and `.conclave/local.example.toml` carry only neutral samples (keeping `DEFAULT_OVERLAY_REPO` and documented `conclave-op`/`Conclave` kit defaults). Done when: `python -m unittest tests.test_local_settings tests.test_todo_graph` and `test_the_sdk_uses_the_agent_setup_its_kits_ship` pass. Cheaper substitute: skipping test fixture neutralization. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Run `python forge.py skill-copies` and `python forge.py self-sync` so `.claude/skills`, `.codex/skills`, `.agents/skills`, and installed kit files match the kits. Done when: `python forge.py skill-copies --check` and `python -m unittest tests.test_forge.ForgeProvisionTests.test_the_sdk_uses_the_agent_setup_its_kits_ship` both pass. Source: `AGENTS.md`.
- [x] Verify `.private/AGENTS.md` exists on `origin/main` holding owner-only agent rules and verify `AGENTS.md` contains no vault name, account name, or owner-only rule (retaining only the documented `rizonetech/Conclave-SDK-private` overlay pointer at line 58) while passing `tests/test_agent_rules_overlay.py`. Done when: `python -m unittest tests.test_agent_rules_overlay` passes and `git -C .private status --short` is clean. Source: `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Commit: `overlay: owner values in the core read from overlay settings`

**Test checkpoint:** `python -m unittest tests.test_local_settings tests.test_agent_rules_overlay` and `python forge.py skill-copies --check` and `python -m unittest tests.test_forge.ForgeProvisionTests.test_the_sdk_uses_the_agent_setup_its_kits_ship` all pass, and CI is green on the commit.

> **Verified:** 2026-12-06 | §9 | b6d141118db374385b88f54a5a1161cb7aea65f9
> **Review:** `docs/reviews/d06-t03-s9.json`

## 10. Live documents and plans scrubbed, deny list seeded

The last private details sit in live documents and open plan sections. Live text cites repository names and neutral samples; stamped sections, phase-run records and digest-frozen findings stay as written. The deny list then guards every future push.

**Phase:** 10
**Needs:** none
**Surface:** no

**Build order:**

1. Seed `.private/deny-list.txt` and scrub live documents. Done when: the deny-list pass over the live tree prints no hit outside frozen history.
2. Prove the full history with the guard. Done when: `scripts/leak_scan.py` over the full history reports no `gitleaks` finding beyond the recorded ignores.

- [ ] Seed `.private/deny-list.txt` with the owner's name, client and site names, vault and item names, and account names found in this file's current state, and push the overlay. Done when: the list is non-empty and a planted hit is refused by the `pre-push` hook.
- [ ] Replace client names, vault items and machine paths in `README.md`, `docs/plans/`, `docs/specs/` and open sections of `todo/` (including `todo/findings.md`) with neutral wording. Done when: `python scripts/todo-graph.py validate` passes and the deny-list pass over those paths is clean.
- [ ] Leave stamped sections, `docs/phase-runs/` and `docs/reviews/` as written, and record that decision under this section. Done when: the note is present.
- [ ] Word future commit messages for client work neutrally by adding the rule to `.private/AGENTS.md` (client names stay in the overlay). Done when: the rule is present.
- [ ] Run `scripts/leak_scan.py` over the full history. Done when: no finding remains beyond the recorded `.gitleaksignore` entries.
- [ ] Commit: `overlay: scrub live documents and plans, seed the deny list`

**Test checkpoint:** `python scripts/leak_scan.py --range <root>..HEAD` exits 0 on the owner's checkout with the overlay present.

## 11. Outgoing-ref coverage for repointed remotes

> **Started:** 2026-12-06T06:18Z

Filed from D06 T03 §4 reconciliation 3 gap 1 (outgoing-ref-coverage, P1). `_resolve_push_ranges` in `scripts/leak_scan.py` uses `--not --remotes=<name>` to exclude already-public commits for new refs (`remote_sha == ZERO_SHA`). When a user repoints a named remote's push destination (`git remote set-url --push` or `git remote set-url`) to an empty repository while local tracking refs still describe the old destination, the subtraction can exclude outgoing commits from scanning.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux/WSL hosts running Python 3.11+ with Git 2.30+ and gitleaks 8.19.0+ on PATH, concurrent writers, ordinary OS/disk I/O failures (refused fail-closed with exit 2), hostile filesystem objects, input from the git hook protocol (remote name, remote URL, and ref-update lines on stdin).

**Corrected 2026-12-06:** folded in all 4 plan-review findings from `D06-T03-s11.md`: (1) removed all `--not --remotes=<name>` heuristics and `git remote get-url` lookups in `_resolve_push_ranges`: every newly created destination ref (`remote_sha == zero_sha`) scans `local_sha` (all reachable commits), while updates to an existing destination ref retain `remote_sha..local_sha`; (2) `test_repointed_remote_still_scanned` verifies `set-url --push`, `set-url` with a brand-new clean-tip topic branch on top of a marked ancestor (confirming destination ref is never created), direct path push without a named remote, and an existing-ref incremental update whose already-published ancestor carries a marker (succeeding exit 0); (3) `_resolve_push_ranges` requires exactly 4 fields per stdin line and validates both `local_sha` and `remote_sha` as lowercase hex matching the repository's object format (`sha1` = 40, `sha256` = 64 via `git rev-parse --show-object-format`), refusing option-shaped or extra-field input with redacted exit 2; (4) removing remote-URL lookups eliminates lookup I/O ambiguity, and the hook exit status (exit 2 on malformed input) is asserted directly at the hook entry point.

**Build order:**

1. Simplify and harden `_resolve_push_ranges` in `scripts/leak_scan.py` to validate exact 4-field protocol lines and object-format hex IDs, scan `local_sha` for every newly created destination ref (`remote_sha == zero_sha`), and retain `remote_sha..local_sha` for existing-ref updates. Done when: `_resolve_push_ranges` never uses `--not --remotes=<name>` and rejects malformed/option-shaped input with redacted exit 2.
2. Add `TestPrePushHookAndEndToEndPush.test_repointed_remote_still_scanned` in `tests/test_leak_scan.py` covering `set-url --push`, `set-url` + clean-tip topic branch on marked ancestor, direct path push, existing-ref incremental update over an already-published marked ancestor, and malformed/option-shaped stdin returning exit 2. Done when: `python -B -m unittest -v tests.test_leak_scan.TestPrePushHookAndEndToEndPush.test_repointed_remote_still_scanned` passes with 0 skips.

- [x] Update `_resolve_push_ranges` in `scripts/leak_scan.py` to query repository object format (`git rev-parse --show-object-format`, 40 hex for SHA-1, 64 hex for SHA-256), require exactly 4 fields per stdin line, validate both `local_sha` and `remote_sha` as exact-length lowercase hex (rejecting option-shaped or extra-field lines with redacted `malformed pre-push input at ref#N` -> exit 2), scan `local_sha` (all reachable commits) whenever `remote_sha == zero_sha`, and retain `f"{remote_sha}..{local_sha}"` for updates to existing destination refs. Done when: newly created destination refs always scan full reachable history regardless of stale local tracking refs, existing-ref updates scan only `remote_sha..local_sha`, and malformed input exits 2. Cheaper substitute: keeping `--not --remotes=<name>` heuristics that miss a new topic branch pushed after `git remote set-url`. Source: `D06 T03 §4` and `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Add `test_repointed_remote_still_scanned` to `TestPrePushHookAndEndToEndPush` in `tests/test_leak_scan.py` covering: (a) `git remote set-url --push` to an empty bare remote refuses pushing `main` and leaves destination empty; (b) `git remote set-url` to an empty bare remote refuses pushing a clean-tip topic branch above a marked ancestor and never creates `refs/heads/topic`; (c) direct push to an empty bare path without a named remote is refused; (d) incremental push to an existing ref on the original remote succeeds (exit 0) even though its already-published ancestor holds the marker; and (e) malformed stdin (5 fields or option-shaped `--all` local SHA) causes the installed hook to exit 2 with redacted error. Done when: `python -B -m unittest -v tests.test_leak_scan.TestPrePushHookAndEndToEndPush.test_repointed_remote_still_scanned` passes with 0 skips. Cheaper substitute: testing only same-branch repointing or skipping the existing-ref incremental control. Source: `D06 T03 §4` and `docs/specs/2026-11-21-public-core-private-overlay-design.md`.
- [x] Commit: `overlay: scan repointed-remote pushes in pre-push hook`

**Test checkpoint:** `python -B -m unittest -v tests.test_leak_scan.TestPrePushHookAndEndToEndPush.test_repointed_remote_still_scanned` runs and passes with 0 skips.

> **Verified:** 2026-12-06 | §11 | e9fd87390c0204089a8903e1fb0511b53c8edf72
> **Review:** `docs/reviews/d06-t03-s11.json`

## 12. Deny-list atomic snapshot

> **Started:** 2026-12-06T06:02Z

**Corrected 2026-12-06:** reconciled with `D06 T03 §4` (`D06-T03-s4.md` #10) and folded in all 4 plan-review findings from `D06-T03-s12.md`: (1) `test_deny_list_atomic_replace_posix` in `TestLoadDenyList` wraps `os.open` to perform a real `os.replace` immediately after the first open (before `_read_fd_all` reads), asserting the replacement occurred, the pathname now holds v2, and `load_deny_list` returns exact original v1 entries with `error is None` (followed by a second read returning v2); (2) updated checkpoint to invoke the fully qualified ID with `python -B -m unittest -v` and verified real POSIX execution on WSL/Linux (Windows skips cleanly); (3) ordinary I/O failure expectations: scanner open/read `OSError` returns an error from `load_deny_list` so the caller refuses the push (exit 2), and an unsuccessful Windows replacement (sharing violation) leaves the prior deny-list file intact and effective (the frozen `**Threat model:**` line stays verbatim from `e657cb5e`); (4) scoped this test strictly to descriptor snapshot stability (symlink refusal via `O_NOFOLLOW` is covered in `D06 T03 §4`).

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux/WSL hosts running Python 3.11+ with Git 2.30+ and gitleaks 8.19.0+ on PATH, concurrent writers replacing the deny list during a push, hostile filesystem objects, input from the git hook protocol.

**Build order:**

1. POSIX atomic-replace race test. Done when: `TestLoadDenyList.test_deny_list_atomic_replace_posix` verifies `load_deny_list` reads the original inode across an atomic `os.replace` between open and read without error or partial mix on Linux/WSL and skips cleanly on Windows.

- [x] Add `test_deny_list_atomic_replace_posix` to `TestLoadDenyList` in `tests/test_leak_scan.py` performing a deterministic real `os.replace` between `os.open` and `_read_fd_all` on POSIX against `load_deny_list` and verifying the returned entries match the exact original inode (`error is None`) while the pathname holds the new version. Done when: `python -B -m unittest -v tests.test_leak_scan.TestLoadDenyList.test_deny_list_atomic_replace_posix` executes and passes on Linux/WSL and skips cleanly on non-POSIX. Cheaper substitute: only testing sequential reads or allowing either version. Source: `D06 T03 §4` and `D06-T03-s4.md` #10.
- [x] Commit: `overlay: add POSIX atomic-replace deny-list snapshot regression test`

**Test checkpoint:** `python -B -m unittest -v tests.test_leak_scan.TestLoadDenyList.test_deny_list_atomic_replace_posix` passes on Linux/WSL (1 executed test, 0 skipped) and skips cleanly on Windows.

> **Verified:** 2026-12-06 | §12 | f712b5891105d7a6ca8c7310f23db57d67b0ee24
> **Review:** `docs/reviews/d06-t03-s12.json`

## 13. Pre-push hook outcome tests

> **Started:** 2026-12-06T05:39Z

**Corrected 2026-12-06:** reconciled with `D06 T03 §4` (`D06-T03-s4.md` #10) and folded in all 4 P2 plan-review findings from `D06-T03-s13.md`: (1) placed both tests in `TestPrePushHookAndEndToEndPush` and updated the checkpoint to invoke their fully qualified IDs with `python -B -m unittest -v` (zero skips); (2) `test_hook_mixed_delete_and_planted_ref` puts the zero-SHA delete record first followed by a clean update (asserting exit 0) and then followed by a planted update (asserting exit 1, planted commit SHA in output, and redacted secret); (3) `test_hook_empty_stdin_exits_0` runs against a checkout whose HEAD contains a planted detectable hit, asserting 0-byte stdin exits 0 with no finding while a real ref line on the same checkout exits 1; (4) ordinary OS/disk I/O failures (full temp volume, Windows sharing violation) are already covered by `scripts/leak_scan.py`'s fail-closed error path (`sys.exit(2)`) and existing tests in `tests/test_leak_scan.py` (the `**Threat model:**` line stays verbatim from `59b04282` per dispatcher rules).

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux/WSL hosts running Python 3.11+ with Git 2.30+ and gitleaks 8.19.0+ on PATH, concurrent writers, hostile filesystem objects, input from the git hook protocol.

**Build order:**

1. Hook-protocol edge outcome tests. Done when: mixed delete+clean (exit 0), mixed delete+planted (exit 1 with redacted commit finding), and empty stdin on a planted checkout (exit 0) are tested end to end through the installed `pre-push` hook in `TestPrePushHookAndEndToEndPush`.

- [x] Add `test_hook_mixed_delete_and_planted_ref` and `test_hook_empty_stdin_exits_0` to `TestPrePushHookAndEndToEndPush` in `tests/test_leak_scan.py`. Done when: `python -B -m unittest -v tests.test_leak_scan.TestPrePushHookAndEndToEndPush.test_hook_mixed_delete_and_planted_ref tests.test_leak_scan.TestPrePushHookAndEndToEndPush.test_hook_empty_stdin_exits_0` runs both tests with 0 skips and passes. Cheaper substitute: testing only single non-delete refs or running empty stdin on a clean checkout. Source: `D06 T03 §4` and `D06-T03-s4.md` #10.
- [x] Commit: `overlay: add pre-push hook delete-ref and empty-stdin outcome tests`

**Test checkpoint:** `python -B -m unittest -v tests.test_leak_scan.TestPrePushHookAndEndToEndPush.test_hook_mixed_delete_and_planted_ref tests.test_leak_scan.TestPrePushHookAndEndToEndPush.test_hook_empty_stdin_exits_0` runs both tests with 0 skips and passes.

> **Verified:** 2026-12-06 | §13 | ed84c66d0b0ff17e090096bc57c0c2328b629af2
> **Review:** `docs/reviews/d06-t03-s13.json`

## Verification

- With `.private/` removed, `python forge.py check-all` passes with the overlay suites reported skipped, and CI is green on HEAD including `secrets`.
- With `.private/` present, `python forge.py sync --check` exits 0 after `python forge.py sync`, every overlay suite passes, and a push holding a deny-list string is refused.
- `git ls-files global plugins` prints nothing, and `claude mcp list` shows the plugins connected from `.private/plugins/`.
- `python scripts/todo-graph.py validate` and `python scripts/todo-graph.py plan --check` pass.
