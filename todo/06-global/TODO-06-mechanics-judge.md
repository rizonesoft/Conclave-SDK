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
**Threat model:** Windows and Linux/WSL hosts running Python 3.11+ stdlib (plus optional `anthropic` SDK) with local trusted callers; uncached paid calls serialize admission through post-call accounting under a shared dispatch lock (`mechanics-dispatch.lock`) alongside `mechanics-spend.json.lock` (`locked()`); the $8.00 cap bounds recorded daily UTC spend (`today_spend >= DAILY_SPEND_CAP_USD`), so one admitted call at $7.99 can carry spend past $8.00 once billed and the next call is refused; hostile or failure cases are concurrent processes submitting distinct questions near $8.00, a process crash or disk-full write failure during an in-flight billed call (guarded by a durable `pending` marker in `mechanics-spend.json` that fails closed until `--reset-pending`), missing/truncated/corrupt `mechanics-spend.json` or `mechanics-calls.jsonl` (including one-file-missing, count/spend mismatch, malformed JSON, non-object rows, non-finite/negative `cost_usd`, or malformed `at`), interrupted schema-1 migration, clock crossing UTC midnight mid-call, `reset_switch` non-bypass, and loose secret-dir/key-file permissions (`secretfile.SecretError` still refused before cache and cap checks); no secret values printed or logged.

**Build order:**

1. Add `DAILY_SPEND_CAP_USD = 8.0`, restart-safe atomic schema-1 migration, strict consistency + daily UTC spend verification (`Ledger.verify_and_daily_spend(data, day_utc)`), durable `pending` admission + `--reset-pending` recovery, single-timestamp recording (`recorded_at = _now()` owning both `mechanics-calls.jsonl` `at` and `mechanics-spend.json` `daily_date`/`daily_usd`), shared `mechanics-dispatch.lock` serialization for uncached calls, pre-mutation validation on cache hits and `reset_switch()`, and daily fields (`daily_utc_date`, `daily_spend_usd`, `daily_cap_usd`, `pending`) in `status()` in `global/mechanics/judge.py`. Done when: `python -m unittest discover -s global/tests -p test_judge.py` passes with every existing test green plus all new daily-cap, concurrency, pending-crash, consistency, migration, rollover, and pre-mutation-validation tests.
2. Extend `global/tests/test_judge.py` with regression tests covering under-cap, exact `$8.00` and over-cap exit 1 (zero API/CLI calls), cross-use/repo aggregation, two-process distinct-question concurrency at `$7.99` on Windows/Linux, in-flight crash `pending` fail-closed + `--reset-pending` recovery, missing-summary / missing-log / truncated-log consistency refusal, interrupted schema-1 migration idempotency and undated legacy rows, pre-mutation validation on cache hit and `reset_switch` (preserving both files byte-for-byte on corruption while healthy cache hits at `$8.00` succeed), and mid-call UTC midnight rollover. Done when: `python -m unittest discover -s global/tests -p test_judge.py` passes and fails if the daily cap or lock is bypassed.

- [ ] Add `DAILY_SPEND_CAP_USD = 8.0`, restart-safe atomic schema-1 migration (`os.replace` on `mechanics-calls.jsonl` before saving schema-2 `mechanics-spend.json`), strict ledger consistency + daily UTC spend calculation (`Ledger.verify_and_daily_spend`: both-files-absent is fresh, one-file-missing or count/spend divergence or invalid JSON/non-dict/non-finite/negative cost/malformed `at` raises `JudgeFailure`, undated legacy rows count toward lifetime spend and `0.0` toward daily spend), and single-timestamp recording (`recorded_at = _now()` owning both log `at` and summary `daily_date`/`daily_usd`) in `global/mechanics/judge.py`. Done when: `global/tests/test_judge.py` proves interrupted schema-1 retry produces zero duplicate rows, undated `$180` legacy fixtures pass unchanged, missing-summary / missing-log / shortened-log / corrupt-JSONL fail closed with exit 1, and mid-call UTC midnight rollover assigns the charge consistently to `recorded_at[:10]` across both files. Cheaper substitute: reading only `mechanics-spend.json` or treating missing history as empty.
- [ ] Serialize uncached paid calls through admission, durable `pending` marker write, provider dispatch, and post-call accounting under shared `mechanics-dispatch.lock` in `_answer()` (`global/mechanics/judge.py`), refusing calls when `data["pending"]` is set or `today_spend >= DAILY_SPEND_CAP_USD` (exit 1, one stderr line, zero API or `claude -p` calls), adding `--reset-pending` (`reset_pending()`), and validating ledger consistency before any mutation on cache hits and `reset_switch()`. Done when: `global/tests/test_judge.py` proves two concurrent processes with distinct questions at `$7.99` dispatch only once (second exits 1 with zero API/CLI calls), a leftover `pending` marker fails closed until `--reset-pending`, a healthy cache hit at `$8.00` exits 0, and cache hit or `reset_switch` against corrupt history exits 1 leaving both ledger files byte-for-byte unchanged. Cheaper substitute: releasing the lock before API dispatch or skipping `pending` persistence.
- [ ] Preserve the `$180` lifetime subscription switch (`SPEND_SWITCH_USD`) and `reset_switch()` non-bypass of daily spend, report `daily_utc_date`, `daily_spend_usd`, `daily_cap_usd`, and `pending` in `status()` JSON output alongside existing keys, and add all regression tests in `global/tests/test_judge.py`. Done when: `python -m unittest discover -s global/tests -p test_judge.py` passes (all existing and new tests green).
- [ ] Commit: `mechanics: enforce $8 daily spend cap in global judge`

**Test checkpoint:** `python -m unittest discover -s global/tests -p test_judge.py` passes with all existing judge tests and new daily-cap, two-process concurrency, `pending` crash recovery, consistency, restart-safe schema-1 migration, mid-call UTC rollover, and pre-mutation-validation tests green.

**Corrected 2026-12-03:** refined plan before returned plan review to address all 7 findings from attempt 1 (`docs/reviews/06-global/D06-T06-s1.md`): (1) serialize uncached admission through accounting under shared `mechanics-dispatch.lock` with a two-process distinct-question concurrency test; (2) add durable `pending` admission, fail-closed restart, `--reset-pending` recovery, and explicit single-call overshoot bound in the threat model; (3) separate both-files-absent initialization from inconsistent/missing/truncated history with count and spend consistency checks; (4) make schema-1 migration restart-safe via atomic `mechanics-calls.jsonl` replace and define undated legacy rows as lifetime-only (`0.0` daily); (5) validate ledger consistency before mutating on cache hits or `reset_switch()` (preserving files byte-for-byte on corruption); (6) derive both files' UTC date from one post-call `recorded_at = _now()` timestamp and test mid-call midnight rollover; (7) extend the existing `global/tests/test_judge.py` suite.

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
