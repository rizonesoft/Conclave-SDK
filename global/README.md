# Global agent configuration

The owner's machine-level configuration for Claude Code, Codex, and Antigravity: global rules, hooks, skills and helper scripts. It was imported from two retired personal repositories so that both can be deleted. `forge.py` never installs anything from this folder into a project, and the kits do not read it.

## What is where

| Path | Holds |
| ---- | ----- |
| `claude/rules/claude-code.md` | Master copy of Claude Code's global rules |
| `claude/hooks/` | Claude hooks, their tests, `verify_install.py` and `verify-repos.txt` |
| `claude/skills/<name>/` | Skills: `file-to-ticktick`, `process-email`, `process-ticktick-task` |
| `claude/project-skills/` | `seo-article-writer` and `aioseo`: WordPress skills, not yet in a kit |
| `codex/rules/` | `codex.md` (master Codex rules) and `hooks.json` (the template `deploy.py` fills in) |
| `codex/hooks/` | Codex hooks and their tests |
| `codex/skills/<name>/` | Global Codex skills: `file-to-ticktick`, `process-ticktick-task` |
| `agy/rules/agy.md` | Master copy of Antigravity's global rules |
| `../plugins/agy/<name>/` | Antigravity global plugins deployed to `.gemini/config/plugins/` |
| `deploy.py`, `tests/` | The one deploy script and its tests |
| `codex/scripts/` | `check-approval-policy.mjs` |
| `mechanics/judge.py` | The mechanics judge: one narrow question from a script, one JSON answer back |
| `secrets/` | `secrets-sync.py`, `secretfile.py` and `secrets.tpl.json` for `~/.conclave/secrets/` |
| [`../docs/bosun.md`](../docs/bosun.md) | The Bosun queue behind section 11's "Heavy jobs queue" bullet |

The three agents are maintained independently. Nothing here is shared across `claude/`, `codex/`, `agy/`, and `plugins/agy/`.

## Deploying

`deploy.py` is the one place the live configuration is deployed from, wherever the SDK is checked out. It locates everything relative to its own file and deploys to the home directory of whoever runs it. Run it once on Windows and once in WSL:

```text
python <SDK>/global/deploy.py [--agent claude|codex|agy|all] [--home DIR] [--dry-run] [--check]
```

| Source | Target in the home directory |
| ------ | ---------------------------- |
| `claude/rules/claude-code.md` | `.claude/CLAUDE.md` |
| `claude/skills/<name>/` | `.claude/skills/<name>/`, files copied, destination-only files kept |
| `claude/hooks/` | not copied: the hook commands in `.claude/settings.json` are pointed at it |
| `codex/rules/codex.md` | `.codex/AGENTS.md` |
| `codex/rules/hooks.json` | `.codex/hooks.json`, generated from the template |
| `codex/skills/<name>/` | `.agents/skills/<name>/`, folders that hold a `SKILL.md` |
| `agy/rules/agy.md` | `.gemini/GEMINI.md` |
| `../plugins/agy/<name>/` | `.gemini/config/plugins/<name>/`, mirrored per OS |

Codex runs a hook only once its current hash is approved (`hooks.state` in the home's `config.toml`), and a changed `hooks.json` reads `modified`, so after writing `.codex/hooks.json` the deploy approves the hooks it wrote: the user hooks from that file whose command runs a script under `global/codex/hooks`. It does so through Codex's own app-server (`hooks/list`, then `config/value/write`), with the todo kit's `scripts/codex-hook-trust.py`, against the deploy's home (`--home` sets `CODEX_HOME`). A hook disabled in Codex stays disabled, and each hook is reported `approved`, `unchanged` (already trusted) or `skipped` with the reason; a dry run or a machine without `codex` skips the step, and a rerun approves what is still not trusted. To check: run the deploy again (every hook `unchanged`), or list the hooks in a Codex session.

- In `settings.json` the quoted script path of a hook command that runs `article_rules.py`, `layer_rules.py`, `article_check.py` or `session_drift_check.py` changes to the absolute path under `claude/hooks/`, and a `UserPromptSubmit` entry for `session_drift_check.py` is added when there is none, with the interpreter the other hook commands use. Nothing else changes. A missing file, or one with no such command, is reported and left alone. An invalid file is refused and nothing is written.
- `claude/hooks/session_drift_check.py` runs on the first prompt of each Claude Code session, inside a three second budget, and stays silent unless something drifted: it runs `deploy.py --agent claude --check`, and checks that `~/.claude.json` registers the `bunny-net` and `domains-co-za` servers from `plugins/claude` of this checkout with a `dist/server.mjs` built from the current sources (`plugins/claude/scripts/register_claude.py --check` holds those rules). On drift it adds a short warning to the prompt's context and to stderr, and never blocks the prompt. A registration that names another checkout (one that moved or was retired) or is missing, with a current bundle and no `env` block, is repaired as well: the hook starts `register_claude.py --repair` as a detached process and the servers connect from the next session (`CLAUDE_DRIFT_REPAIR=0` turns this off). `deploy.py --agent claude` does the same repair for the real home, so after moving the checkout one deploy from its new place brings the hooks and the MCP servers along (the hook itself runs from the old place until then). The session is remembered by an empty marker file in `R:\scratch\claude-drift` (`/mnt/r/scratch/claude-drift` in WSL), or the temporary folder where `R:` is absent.
- `codex/rules/hooks.json` is a template with `{HOOKS}` (POSIX path of `codex/hooks`), `{HOOKS_WINDOWS}` (the same with a drive letter and forward slashes) and `{PYTHON_WINDOWS}` (the Windows interpreter). A checkout on `X:` maps to `/mnt/x/...` and back. A pure Linux checkout uses its own path for both.
- `codex/hooks/session_drift_check.py` checks the global Codex deployment, SDK marketplace source, cached bundles and bundle freshness once per session and platform, within three seconds. It reuses the deployer's read-only check without starting a child process. Markers live in `R:\scratch\codex-drift` or `/mnt/r/scratch/codex-drift`; clean sessions produce no output. See [Codex plugin operations](../plugins/codex/README.md) for repair and verification.
- Antigravity bundles under `../plugins/agy/<name>/` mirror cleanly into `.gemini/config/plugins/<name>/`: `hooks.json` gets the OS Python command, `powertools_hook.py` stamps `DEPLOYED_FROM`, orphan files inside those plugin folders are backed up and pruned without touching unrelated plugins, and `powertools_hook.py` checks for checkout drift once per session.
- Every write is atomic. An identical file is reported `unchanged` and not rewritten. A differing file is first copied to `.conclave/global-backups/<UTC timestamp>/` under the home directory, keeping its relative path.
- `--dry-run` reports and writes nothing. `--check` verifies without writing and exits 1 on drift. `--home DIR` deploys to `DIR` instead (the tests use it). The exit code is non-zero only on a refusal, drift under `--check`, or error.
- Tests: `python -m unittest discover -s global/tests -v`.

Hook tests live beside the hooks: `python -m unittest discover -s global/claude/hooks -p "test_*.py"` and the same in `global/codex/hooks`.

The copies in `R:\Bin` (themselves from the retired `R:\Claude` and `R:\Codex` repositories) were deleted on 2026-11-16, after a file-by-file comparison showed their content is here or is derived, local or backup material (`docs/reviews/06-global/D06-T01-bin-comparison.md`). Rules, skills and hooks deploy from here, and the plugins are registered from `plugins/` on Windows and in WSL (`plugins/README.md`, "Registered from this checkout").

## Secrets folder

Every secret the owner's tooling uses lives in `~/.conclave/secrets/` (`%USERPROFILE%\.conclave\secrets\` on Windows), one file per secret holding `NAME=value`. The folder is mode 700 and each file 600; on Windows the folder's ACL grants only the current user, with inheritance removed. Readers refuse a looser folder or file. 1Password's Conclave vault is the source of truth, and `secrets/secrets.tpl.json` names each file, its variable and its `op://` reference (no values).

```text
python3 <SDK>/global/secrets/secrets-sync.py [--check | --backup] [--dir DIR] [--template FILE] [--op PATH]
```

- With no flag it rebuilds each template file from the vault with `op inject` (the request on standard input, the value read from standard output), writing only a file whose value differs, atomically and owner-only.
- `--check` exits 1 when a file in the folder has no template entry, a template file is missing, or a value differs from the vault.
- `--backup` stores each file the vault lacks as an `API_CREDENTIAL` item in the Conclave vault with `op item create`, the item JSON (with the value) on standard input, reads it back to confirm, and adds the entry to the template for you to commit. It never overwrites a vault item that holds a different value.
- A secret file holds only its one variable, for every reader (the judge's key, the bootstrap token and the template files): a second variable, or the same name assigned twice, is refused. Values are kept byte for byte, and a vault value that spans lines is refused before anything is written. File names compare without case, as Windows folders do. A lookup that fails for any reason but "not found" (network, permission, service) fails that entry and is never taken as absence, so `--backup` cannot create a duplicate. `op`'s own error text is never printed. On WSL and Linux the default executable is the Conclave wrapper `conclave-op` (on `PATH` or in `~/.local/bin`), and the sync refuses to run without it; on Windows it is `op`. `--op` names another. Values are read as bytes, so no line break of any kind, a carriage return included, can shorten a value unseen.
- It stores credentials the owner already has and never creates or rotates one. `op` runs as the Conclave service account: the token is read from `op-service-account-token.env` in the folder (the bootstrap file, never rebuilt) and placed in the `op` child's environment only. No value is put in argv, printed or logged.
- A template or bootstrap variable named `ANTHROPIC_API_KEY` is refused: Claude Code reads that name first, so a copy would move subscription sessions onto API credits.

## Mechanics judge (Oliver Grant)

The smart mechanics, this judge and every use that calls it, are named Oliver Grant and owned by the Rizonetech agent of that name (Head of Development, rizonetech/Cadence). By the owner's standing order of 2026-11-29, each use is proven in Impossible OS, built into the kits by `todo/06-global/TODO-05-smart-mechanics-kits.md` and rolled out to every repository with its host kit, then moved from report-only to acting there. Cadence's morning job `oliver_mechanics` tracks every stage until it is done.

`mechanics/judge.py` answers one narrow question for a deterministic script in any repository. It is called by path, the way the global hooks are, and is not copied anywhere by `deploy.py`.

```text
python3 <SDK>/global/mechanics/judge.py <use> < request.json
python3 <SDK>/global/mechanics/judge.py --status
python3 <SDK>/global/mechanics/judge.py --reset-switch
```

The judge advises and the caller decides. It never reviews: no judge call writes a review receipt, touches a review manifest, counts toward a pass cap or stands in for a reviewer's pass, and it never ranks a reviewer's findings by merit. A caller computes everything a script can and asks only for the part a script cannot do.

Request, on standard input:

```json
{"use": "spiral-detector", "question": "Which earlier finding class does each new finding repeat?",
 "evidence": [{"source": "review.md:40-52", "text": "the excerpt the caller chose"}],
 "schema": {"type": "object", "additionalProperties": false, "required": ["classes"],
            "properties": {"classes": {"type": "array", "items": {"type": "string"}}}},
 "model": "claude-opus-5-5", "repository": "impossible-os"}
```

- `use` names the caller (lower-case letters, digits and hyphens) and must match the command's `<use>`.
- `evidence` holds only excerpts: at most 40, each at most 8,000 characters, 60,000 in all. A longer one is a bad request: send the lines that matter, never a whole file or a whole `CLAUDE.md`.
- `schema` is a JSON Schema object for the answer. It is a definition, never data: it may travel in a command line (the subscription fallback passes it to `claude --json-schema`), so no `enum`, `const` or description may hold anything private. Supported keywords: `type`, `properties`, `required`, `additionalProperties` (every object sets it to `false`), `items`, `enum`, `const`, `anyOf`, `allOf`, `description`, `title`, and the limits `minLength`, `maxLength`, `minimum`, `maximum`, `minItems`, `maxItems`. Structured outputs cannot enforce the limits, so the judge states them in the field's description for the model and checks them itself. Any other keyword, `format` included (the judge could not check it on a cached or fallback answer), is a bad request. `enum` and `const` compare as JSON does, so `true` never matches `1`.
- `model` is optional (default `claude-opus-5-5`); `repository` is optional (default: the name of the git top level of the working folder); `key` is optional (`"mechanics"` default or `"integrator"`, name only, never a secret; unknown or non-string values exit 2 without echoing the input); `providers` is optional: an ordered list of 1 to 8 unique `{"provider": "anthropic"|"openai"|"google", "model": "<model>"}` objects (example: `"providers": [{"provider": "anthropic", "model": "claude-opus-5-5"}, {"provider": "openai", "model": "gpt-5.4"}, {"provider": "google", "model": "gemini-3.1-pro"}]`), tried in order at medium effort with fallback on missing/empty key, missing SDK, exhausted credit, HTTP rejection, or billed failure, and exiting 1 if all fail or on an uncertain transport drop (keeping `pending` set for `--reset-pending`). When `providers` is omitted, legacy single-model Anthropic behavior (including `claude -p` subscription fallback and server-side refusal fallback) is preserved unchanged.

Answer: the JSON object on standard output, validated against `schema` before it is printed. An answer that does not match is a failure, never returned.

| Exit | Meaning | The caller |
| ---- | ------- | ---------- |
| 0 | Answered | Acts on the answer |
| 1 | Failed: no key, a looser secrets file, a refusal, an invalid answer, an API or CLI error | Falls back |
| 2 | Bad request | Fixes the request; meanwhile falls back |
| 3 | Answered, and this is the first answer on the subscription fallback (stderr says why) | Acts, tells its operator |

- **Model:** `claude-opus-5-5` through the official `anthropic` Python SDK (`pip install --user anthropic`), effort `medium`, adaptive thinking, structured outputs, and the server-side refusal fallback (`server-side-fallback-2026-07-01`, `fallbacks: "default"`). `stop_reason` is checked before the answer is read.
- **Key:** each provider reads only its fixed mapped owner-only secret file under `~/.conclave/secrets/` for the selected `"key"` (`"mechanics"` default or `"integrator"`): Anthropic (`anthropic-mechanics.env` / `ANTHROPIC_API_KEY_MECHANICS`, `anthropic-integrator.env` / `ANTHROPIC_API_KEY_INTEGRATOR`), OpenAI (`openai-mechanics.env` / `OPENAI_API_KEY_MECHANICS`, `openai-integrator.env` / `OPENAI_API_KEY_INTEGRATOR`), and Google (`google-mechanics.env` / `GOOGLE_API_KEY_MECHANICS`, `google-integrator.env` / `GOOGLE_API_KEY_INTEGRATOR`). The selected secret is passed to the SDK client as `api_key` and nowhere else. A looser, symlinked (including dangling symlinks on the secrets folder or any requested provider's key file), multi-variable, or unreadable secret file exits 1 on every route including cache hits and is never fallen back around.
- **Cache:** answers are kept in `~/.conclave/mechanics-cache/<sha256>.json`. Requests omitting `"providers"` key on `sha256(use, model, question, evidence, schema)`; requests supplying `"providers"` (including singletons) key on `sha256(use, providers, question, evidence, schema)` so routes and provider order never collide. Secret values and `"key"` names are never part of the cache key; a cross-key cache hit logs the requesting `"key"` and cached `"provider"`/`"model"` at `$0.00` without altering paid totals.
- **Spend ledger and metadata:** `~/.conclave/mechanics-spend.json` holds the running total, the spend baseline, per-key totals (`spend_by_key`, in exact integer micro-dollars where `1000000` equals `$1.00`, e.g. `$0.014` is `14000`), the global `$180` spend switch (`switch`), per-key Anthropic `no-key`/`credit` switches (`switches_by_key`), and any in-flight `pending` marker (including `"provider"`, `"model"`, and `"key"`), and `~/.conclave/mechanics-calls.jsonl` holds one line per call (`use`, `repository`, `key`, `provider`, `model`, `served_by`, `tokens`, `cost_usd`, `backend`, `at`, `ok`). For explicit `"providers"` requests, `stdout` remains strictly the schema-validated JSON object (never breaking `additionalProperties: false`) while `stderr` emits `judge: served by <provider>/<model> (api|cache)`, Anthropic server-side model fallback is disabled, Anthropic `switches_by_key` never disables OpenAI or Google, and both the `$8.00` daily UTC cap and `$180` lifetime spend switch are checked before every paid attempt. `--status` prints `total_usd`, `since_reset_usd`, `daily_utc_date`, `daily_spend_usd`, `daily_cap_usd`, `spend_by_key` (integer micro-dollars), `calls`, `switch`, `switches_by_key`, and `pending`.
- **Credit fallback:** for legacy requests omitting `"providers"`, at $180 of aggregate spend since the last reset (global across all keys), or per key on a credit-exhausted error or when that key's secret file is missing or empty, the judge switches that route to `claude -p --model opus --effort medium` with no tools, no setting sources, no MCP servers, a fresh `CLAUDE_CONFIG_DIR` and an empty working folder (so no `CLAUDE.md`, hooks or memory), the same request on standard input, and all `ANTHROPIC_API_KEY*`, `OPENAI_API_KEY*`, `GOOGLE_API_KEY*`, `GEMINI_API_KEY*`, and `ANTHROPIC_AUTH_TOKEN` variables stripped by prefix from its environment, so it runs on the subscription. `claude --bare` is not used because it accepts only API keys. The fallback authenticates with `CLAUDE_CODE_OAUTH_TOKEN` from the environment or from `~/.conclave/secrets/claude-oauth-token.env`. The child runs under a 600-second limit, and on timeout its whole process group (process tree on Windows) is killed. Any other API error fails the call without switching, and a looser, symlinked, or unreadable secrets folder or key file is refused on every route, never switched around. Interrupting or terminating the judge kills the fallback's group too, and its failure message carries only fixed fields, never the CLI's free-form text. Per-key `no-key` and `credit` switches live in `switches_by_key` so one key's missing file or exhausted credit never forces a healthy key onto subscription; a per-key `no-key` switch clears automatically when that key is back, and `judge.py --reset-switch` clears both global and per-key switches and resets the `$180` spend baseline while preserving `spend_by_key` history. If the fallback fails too, the call exits 1.
- Tests: `python -m unittest discover -s global/tests -v` (fake API client, fake `claude`, fake `op`).
- Callers today: the Antigravity design watch (`plugins/agy/powertools/hooks/design_watch.py`, use `design-detect`), deployed with `deploy.py --agent agy`; see `plugins/agy/powertools/README.md`.

## Account identifiers

Several files name the owner's mail identities, mailbox addresses or client names as examples or as fixtures: the two `process-ticktick-task` skills (`references/outlook.md` and the helper tests), `claude/rules/claude-code.md`, `codex/rules/codex.md`, `agy/rules/agy.md`, `codex/skills/file-to-ticktick/README.md` and the hook tests. Treat this folder as private to the owner.
