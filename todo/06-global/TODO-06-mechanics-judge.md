---
schema_version: 1
id: mechanics-judge-routing
domain: 06-global
status: active
title: "TODO-06 -- Mechanics judge daily cap, keys and providers"
---

# TODO-06 -- Mechanics judge daily cap, keys and providers

> **Goal:** Keep `global/mechanics/judge.py` shared across every repository while adding a $8 daily spend cap over the existing ledger, named API keys per request (`mechanics` and `integrator`), and ordered per-use provider routing (`anthropic`, `openai`, `google`) with fallback and medium effort.

> **Current state:** Measured 2026-12-02. `global/mechanics/judge.py` supports Anthropic models only (`claude-*`), reads a single key (`ANTHROPIC_API_KEY_MECHANICS` from `~/.conclave/secrets/anthropic-mechanics.env`), enforces only a lifetime $180 subscription switch (`SPEND_SWITCH_USD = 180.0`) with no daily spend cap, and records spend in `~/.conclave/mechanics-spend.json` and `~/.conclave/mechanics-calls.jsonl` without a key name or provider field.

## Inputs

- `global/mechanics/judge.py` and `global/README.md` (Mechanics judge contract).
- `global/secrets/secretfile.py` (owner-only secret file reader).
- Heliograph request `1796239361250080-9fe24a` from `impossible/main` (operator decisions 2026-12-02; paired with `impossible-os` TODO-08 §95).

## Outcome

- Paid calls stop with exit 1 once daily spend across all uses and repositories reaches $8 UTC, while cached answers still succeed and the lifetime $180 subscription switch remains intact.
- Requests may specify `"key": "mechanics"` (default) or `"key": "integrator"` (name only, never a secret), and the ledger records which key paid.
- Requests may specify an ordered `"providers"` list (`anthropic`, `openai`, `google` with model), tried in order with medium effort and fallback on missing key, exhausted credit, cap, or API error, with the serving provider named in the answer metadata/call log.

**Adjacency:** list=not-applicable (CLI judge with no browsable records); document=not-applicable (no user-carried document); settings=applicable @ D06 T06 §1; reporting=applicable @ D06 T06 §2; notifications=not-applicable (failures print one stderr line and exit non-zero); permissions=applicable @ D06 T06 §2; audit=applicable @ D06 T06 §3; exchange=not-applicable (stdin/stdout JSON only); reverse=applicable @ D06 T06 §3

**Adjacency rationale:** The daily cap is a named constant and status report field (§1); named key files enforce owner-only permissions and key attribution in the ledger (§2); provider routing records the serving provider in the call log and falls back cleanly when `"providers"` is omitted (§3).

## Implementation Order

| Order | Section | Deliverable | Depends On | Status |
| ----- | ------- | ----------- | ---------- | ------ |
| 1 | §1 | Daily $8 spend cap across uses and repositories | -- | [ ] |
| 2 | §2 | Named API key per request and ledger attribution | §1 | [ ] |
| 3 | §3 | Ordered provider routing with fallback and logging | §1, §2 | [ ] |

## 1. Daily $8 spend cap across uses and repositories

> **Started:** 2026-12-03T13:24Z

Enforce a $8 daily UTC spend cap across all uses and repositories from the existing ledger (`mechanics-spend.json` / `mechanics-calls.jsonl`), failing paid calls with exit 1 until the next UTC day while preserving cached hits and the lifetime $180 subscription switch.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux/WSL hosts running Python 3.11+ stdlib (plus optional `anthropic` SDK) with local trusted callers under per-question and ledger file locks (`locked()`); hostile or failing inputs are missing, truncated, unreadable, or corrupt `mechanics-spend.json` / `mechanics-calls.jsonl` files (invalid JSON, non-object rows, non-numeric/NaN/Inf/negative `cost_usd`, invalid `daily_usd` or `daily_date`), concurrent judge processes racing on spend updates across different uses/repositories, callers attempting to bypass the $8 daily cap via `reset_switch` or missing request fields, or loose secret-dir/key-file permissions (`secretfile.SecretError` still refused before cache and cap checks); no symlink/junction traversal outside `~/.conclave/`, and no secret values printed or logged.

**Build order:**

1. Add `DAILY_SPEND_CAP_USD = 8.0`, UTC day tracking (`daily_date`, `daily_usd`), and fail-closed `Ledger.daily_spend(data, day_utc)` (reconciling `mechanics-spend.json` with `mechanics-calls.jsonl` under `ledger.lock`) in `global/mechanics/judge.py`, enforcing the cap in `_answer()` after `read_api_key` and cache lookup but before switch/API/CLI dispatch, and reporting `daily_utc_date`, `daily_spend_usd`, and `daily_cap_usd` in `status()`. Done when: `--status` reports today's UTC spend against `$8.00`, a non-cached call at or above `$8.00` UTC exits 1 with one stderr line and zero API/CLI calls, cached hits still return exit 0, `reset_switch()` does not clear daily spend, and corrupt ledger/call-log files exit 1 closed.
2. Add regression tests in `tests/test_mechanics_judge.py` covering under-cap, exact-at-cap (`$8.00`) and over-cap exit 1 (verifying zero API and zero CLI calls), cross-use/cross-repository aggregation, UTC day rollover, cache hit while capped, preservation of the `$180` lifetime switch and `reset_switch` non-bypass, schema-1 migration + legacy schema-2 call-log aggregation, and corrupt/invalid `mechanics-spend.json` / `mechanics-calls.jsonl` refusal. Done when: `python -m unittest tests.test_mechanics_judge` passes and fails if the daily cap check is bypassed.

- [ ] Add `DAILY_SPEND_CAP_USD = 8.0`, `_today_utc()`, and `Ledger.daily_spend(data, day_utc)` in `global/mechanics/judge.py` (persisting `daily_date` and `daily_usd` in `mechanics-spend.json` on `Ledger.record()` and reconciling against `mechanics-calls.jsonl` under `ledger.lock`, failing closed with `JudgeFailure` on corrupt JSON, non-object lines, or invalid/non-finite/negative costs), and gate non-cached calls in `_answer()` so any call with `today_spend >= DAILY_SPEND_CAP_USD` exits 1 with one stderr line and zero API or `claude -p` calls while cached hits still return exit 0. Done when: `tests/test_mechanics_judge.py` proves under-cap API call succeeds, exact `$8.00` and over-cap exit 1 with zero API/CLI calls across uses/repos, cached hit returns exit 0 while capped, next-UTC-day rollover resets daily spend to `0.0`, and corrupt `mechanics-spend.json` or `mechanics-calls.jsonl` exits 1 closed. Cheaper substitute: checking daily spend only in memory, only per repository, or ignoring `mechanics-calls.jsonl`.
- [ ] Preserve the existing `$180` lifetime subscription switch (`SPEND_SWITCH_USD`) and `reset_switch()` behavior (confirming `reset_switch()` clears only the `$180` switch and never resets daily spend), and include `daily_utc_date`, `daily_spend_usd`, and `daily_cap_usd` in `status()` JSON output alongside existing keys (`total_usd`, `since_reset_usd`, `switch_at_usd`, `calls`, `switch`). Done when: `tests/test_mechanics_judge.py` verifies `--status` JSON output includes all existing and new daily fields, `$180` switch still triggers when daily spend is below `$8`, and `reset_switch()` leaves `daily_spend_usd` intact.
- [ ] Add regression tests in `tests/test_mechanics_judge.py` (stdlib `unittest`, cross-platform Windows/Linux temp home dirs, mocked `client_factory`, `claude_command`, and clock) covering every boundary, rollover, cache hit, legacy ledger migration, `reset_switch`, and corrupt ledger/call-log refusal. Done when: `python -m unittest tests.test_mechanics_judge` passes and fails if the daily cap check is removed.
- [ ] Commit: `mechanics: enforce $8 daily spend cap in global judge`

**Test checkpoint:** `python -m unittest tests.test_mechanics_judge` passes with daily-cap refusal, cross-use/repo aggregation, rollover, cache-hit, lifetime-switch, `reset_switch`, and corrupt-ledger tests.

**Corrected 2026-12-03:** before plan review, added `> **Started:**`, expanded `**Threat model:**` and `Ledger.daily_spend` contract to specify fail-closed handling on corrupt `mechanics-calls.jsonl` / `mechanics-spend.json`, cross-use/repo reconciliation between `mechanics-spend.json` and `mechanics-calls.jsonl`, `status()` JSON key preservation, and `reset_switch()` non-bypass.

## 2. Named API key per request and ledger attribution

Allow each request to pass `"key": "<name>"` (`"mechanics"` default or `"integrator"`), reading only from the mapped owner-only secret file under `~/.conclave/secrets/` and recording which key paid in `mechanics-spend.json` and `mechanics-calls.jsonl`.

**Phase:** 10
**Depends:** D06 T06 §1
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux/WSL hosts running Python 3.11+; hostile inputs are raw API keys or path-traversal strings passed in `"key"`, unknown key names, and symlinked or world-readable secret files; secret values must never appear in stdout, stderr, cache keys, or ledger files.

**Build order:**

1. Map allowed key names (`mechanics` -> `anthropic-mechanics.env`/`ANTHROPIC_API_KEY_MECHANICS`, `integrator` -> `anthropic-integrator.env`/`ANTHROPIC_API_KEY_INTEGRATOR`) in `global/mechanics/judge.py` and reject unknown or malformed `"key"` values with exit 2. Done when: unit tests confirm each allowed key loads its mapped secret file and unknown/traversal names exit 2 without reading disk.
2. Record `"key"` in `mechanics-calls.jsonl` and per-key totals in `mechanics-spend.json` and `--status`. Done when: tests verify key attribution in both ledger files and zero secret leakage.

- [ ] Validate optional `"key"` in request JSON in `global/mechanics/judge.py`, defaulting to `"mechanics"`, mapping `"integrator"` to `~/.conclave/secrets/anthropic-integrator.env` (`ANTHROPIC_API_KEY_INTEGRATOR`), and refusing unknown or non-string names with exit 2. Done when: `tests/test_mechanics_judge.py` proves `"mechanics"`, `"integrator"`, omitted `"key"`, and invalid `"key"` (including path traversal and raw key strings) behave as specified. Cheaper substitute: interpolating `"key"` directly into a filename.
- [ ] Strip `ANTHROPIC_API_KEY_INTEGRATOR` alongside existing API key env vars on subscription fallback and never log or echo secret values. Done when: fallback env tests assert `ANTHROPIC_API_KEY_INTEGRATOR` is absent from subprocess env and stderr/ledger contain only the key name.
- [ ] Record `"key": "<name>"` on every call entry in `mechanics-calls.jsonl` and per-key spend totals in `mechanics-spend.json` and `--status`. Done when: `tests/test_mechanics_judge.py` verifies both ledger files attribute spend to the requesting key and existing ledger entries without `"key"` still load cleanly.
- [ ] Commit: `mechanics: support named key per request and ledger attribution`

**Test checkpoint:** `python -m unittest tests.test_mechanics_judge` passes with key-selection, refusal, env-stripping, and ledger-attribution tests.

## 3. Ordered provider routing with fallback and logging

Support an ordered `"providers"` list of `{"provider": "anthropic|openai|google", "model": "<model>"}` in the request JSON, trying each entry in order at medium effort and falling back to the next on missing key, exhausted credit, cap, or API error, and recording the serving provider in the answer metadata and call log.

Heliograph: 1796239361250080-9fe24a

**Phase:** 10
**Depends:** D06 T06 §1, D06 T06 §2
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux/WSL hosts running Python 3.11+; hostile inputs are unknown providers, malformed `"providers"` lists, empty or overly long provider lists, invalid model names, missing provider SDKs/keys, and API/network errors; secret keys are loaded only from mapped owner-only secret files and never logged.

**Build order:**

1. Validate optional `"providers"` list (`anthropic`, `openai`, `google` with validated model names) in `global/mechanics/judge.py` and keep existing single-model Anthropic requests backward compatible when `"providers"` is omitted. Done when: malformed `"providers"` exits 2 and omitted `"providers"` preserves current behavior.
2. Implement ordered provider dispatch with medium effort wherever supported, falling back to the next entry on missing key, exhausted credit, cap, or API error, and naming the serving provider in the call log and output contract (without breaking caller schema validation) plus `global/README.md` documentation. Done when: stubbed provider tests prove ordered fallback, cache keying, ledger provider attribution, and documentation parity.

- [ ] Validate optional `"providers"` array (`[{"provider": "anthropic"|"openai"|"google", "model": "..."}]`) in `global/mechanics/judge.py`, refusing empty lists, unknown providers, or invalid model names with exit 2 while keeping omitted `"providers"` backward compatible. Done when: `tests/test_mechanics_judge.py` covers valid lists, malformed entries, and legacy requests without `"providers"`. Cheaper substitute: accepting arbitrary provider strings.
- [ ] Implement ordered provider execution (`anthropic`, `openai`, `google`) at medium effort where supported, loading each provider's mapped owner-only key file, and falling through to the next provider on missing key, exhausted credit, cap, or API error before failing with exit 1 when all fail. Done when: stubbed provider tests prove fallback from a missing/failing first provider to the next provider and exit 1 when all fail. Cheaper substitute: trying only the first provider.
- [ ] Include provider/model in the cache key and record `"provider"` and `"model"` in `mechanics-calls.jsonl` and the documented answer/stderr metadata without breaking strict `additionalProperties: false` caller schemas, and update `global/README.md`. Done when: tests verify cache separation across providers, call-log provider attribution, strict schema validation, and `tests.test_forge -k markdown_table` passes.
- [ ] Commit: `mechanics: add ordered multi-provider routing and fallback to judge`

**Test checkpoint:** `python -m unittest tests.test_mechanics_judge` and `python -m unittest tests.test_forge -k markdown_table` pass.

## Verification

- `python -m unittest tests.test_mechanics_judge` passes covering the $8 daily cap, named keys (`mechanics` and `integrator`), and ordered provider routing (`anthropic`, `openai`, `google`) with fallback and ledger attribution.
- `python scripts/todo-graph.py validate` and `python -m unittest tests.test_forge -k markdown_table` pass.
