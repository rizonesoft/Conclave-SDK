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
| 1 | §1 | Daily $8 spend cap across uses and repositories | -- | [x] |
| 2 | §2 | Named API key per request and ledger attribution | §1 | [ ] |
| 3 | §3 | Ordered provider routing with fallback and logging | §1, §2 | [ ] |

## 1. Daily $8 spend cap across uses and repositories

> **Started:** 2026-12-03T13:24Z

Enforce a $8 daily UTC spend cap across all uses and repositories from the existing ledger (`mechanics-spend.json` / `mechanics-calls.jsonl`), failing paid calls with exit 1 until the next UTC day while preserving cached hits and the lifetime $180 subscription switch.

**Phase:** 10
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux/WSL hosts running Python 3.11+ stdlib (plus optional `anthropic` SDK with `max_retries=0` so every lost response stays visible to the judge) with local trusted callers; uncached paid calls serialize admission through post-call accounting under a shared dispatch lock (`mechanics-dispatch.lock`) alongside `mechanics-spend.json.lock` (`locked()`); the `$8.00` cap bounds recorded daily UTC spend at the ledger's six-decimal precision (`today_micros >= 8_000_000`), so one admitted call at `$7.99` can carry spend past `$8.00` once billed and the next call is refused; hostile or failure cases are concurrent processes submitting distinct questions near or below `$8.00`, a process crash, disk-full write failure, or lost provider response (timeout/transport error without a cost record) during an in-flight call (guarded by a durable `pending` marker in `mechanics-spend.json` that fails closed until `--reset-pending`, while known pre-dispatch failures clear `pending` and crashes between summary write and log append self-heal idempotently via `pending_commit`), `--reset-pending` racing a live call (serialized via `mechanics-dispatch.lock`), missing/truncated/corrupt `mechanics-spend.json` or `mechanics-calls.jsonl` (with valid empty-ledger states defined as both-absent or zero-call/zero-spend summary without a log, while positive-call missing-log, missing-summary with existing log, or count/micro-dollar mismatch refuse closed), interrupted schema-1 migration, clock crossing UTC midnight mid-call, `reset_switch` non-bypass on a capped day, and loose secret-dir/key-file permissions (`secretfile.SecretError` still refused before cache and cap checks); no secret values printed or logged.

**Build order:**

1. Add `DAILY_SPEND_CAP_USD = 8.0` (`DAILY_SPEND_CAP_MICROS = 8_000_000`), exact six-decimal micro-dollar arithmetic, restart-safe atomic schema-1 migration, strict consistency + daily UTC spend derivation from verified `mechanics-calls.jsonl` rows (`Ledger.verify_and_daily_spend(data, day_utc)` with no duplicate persisted daily counter), idempotent `pending_commit` recovery between `mechanics-spend.json` and `mechanics-calls.jsonl`, durable `pending` admission (kept on uncertain/lost responses, cleared on known pre-dispatch failures or recorded responses) + `dispatch_lock`-serialized `--reset-pending`, shared `mechanics-dispatch.lock` serialization for uncached calls, single post-call `recorded_at = _now()` timestamp, pre-mutation validation on cache hits and `reset_switch()`, and `daily_utc_date`, `daily_spend_usd`, `daily_cap_usd`, `pending` in `status()` in `global/mechanics/judge.py`. Done when: `python -m unittest discover -s global/tests -p test_judge.py` passes with every existing test green plus all new tests.
2. Extend `global/tests/test_judge.py` with regression tests covering under-cap, multi-row six-decimal exact cap (`7.97 + 0.02 + 0.01`), over-cap exit 1 (zero API/CLI calls), cross-use/repo aggregation, two-process distinct-question concurrency both when room remains (second waits and succeeds) and at `$7.99` (second waits and exits 1 with zero API/CLI calls), lost provider response leaving `pending` closed until `--reset-pending`, `--reset-pending` waiting behind a blocked live provider, crash recovery between summary write and log append (`pending_commit`), valid empty-ledger states (zero-call summary + first-call crash) vs missing-summary / missing-log-with-spend / truncated-log refusals, interrupted schema-1 migration idempotency and undated legacy rows, pre-mutation validation on cache hit and `reset_switch` (preserving files byte-for-byte on corruption while healthy cache hits at `$8.00` succeed), mid-call UTC midnight rollover, next-UTC-day cap expiry (`0.0` daily spend and new call succeeds), and same-day `--reset-switch` preserving daily spend and refusal. Done when: `python -m unittest discover -s global/tests -p test_judge.py` passes and fails if the daily cap or lock is bypassed.

- [x] Add `DAILY_SPEND_CAP_USD = 8.0` (`DAILY_SPEND_CAP_MICROS = 8_000_000`), exact micro-dollar cost helpers, restart-safe atomic schema-1 migration (`os.replace` on `mechanics-calls.jsonl` before saving schema-2 `mechanics-spend.json`), strict ledger consistency + derived daily UTC spend (`Ledger.verify_and_daily_spend`: both-absent or zero-call/zero-spend summary without log is empty; positive-call missing-log, missing-summary with existing log, count/micro-dollar mismatch, or invalid JSON/non-dict/non-finite/negative cost/malformed `at` raises `JudgeFailure`; undated legacy rows count toward lifetime spend and `0` toward daily spend), idempotent `pending_commit` finalization across summary/log writes, and single post-call `recorded_at = _now()` timestamping in `global/mechanics/judge.py`. Done when: `global/tests/test_judge.py` proves `7.97 + 0.02 + 0.01` reaches `$8.00` in admission/verification/`--status`, interrupted schema-1 retry produces zero duplicates, undated `$180` legacy fixtures pass unchanged, zero-call summary and crash-between-writes recover cleanly, missing/shortened/corrupt files fail closed with exit 1, and mid-call midnight rollover assigns the charge consistently to `recorded_at[:10]`. Cheaper substitute: raw float sums, persisting a duplicate daily total, or treating missing positive-spend history as empty.
- [x] Serialize uncached paid calls through admission, durable `pending` marker write, provider dispatch, and post-call accounting under shared `mechanics-dispatch.lock` in `_answer()` (`global/mechanics/judge.py`), refusing calls when `data["pending"]` is set or `today_micros >= DAILY_SPEND_CAP_MICROS` (exit 1, one stderr line, zero API or `claude -p` calls), keeping `pending` set on uncertain/lost provider responses while clearing on known pre-dispatch failures or recorded responses, adding `--reset-pending` (`reset_pending()`, acquiring `mechanics-dispatch.lock` before `ledger.lock`), and validating ledger consistency before any mutation on cache hits and `reset_switch()`. Done when: `global/tests/test_judge.py` proves two concurrent processes with distinct questions serialize cleanly (both succeeding when under cap, and second exiting 1 with zero API/CLI calls at `$7.99`), lost response keeps `pending` closed until `--reset-pending`, `--reset-pending` waits for a blocked live call, healthy cache hit at `$8.00` exits 0, and cache hit or `reset_switch` against corrupt history exits 1 leaving both ledger files byte-for-byte unchanged. Cheaper substitute: releasing the lock before dispatch, clearing `pending` on lost responses, or skipping `dispatch_lock` in `reset_pending()`.
- [x] Preserve the `$180` lifetime subscription switch (`SPEND_SWITCH_USD`) and `reset_switch()` non-bypass of daily spend, report `daily_utc_date`, `daily_spend_usd`, `daily_cap_usd`, and `pending` in `status()` JSON output alongside existing keys, and add all regression tests in `global/tests/test_judge.py` (including next-UTC-day expiry where status resets to `0.0` and a new call succeeds, and same-day `--reset-switch` preserving the cap). Done when: `python -m unittest discover -s global/tests -p test_judge.py` passes (all existing and new tests green).
- [x] Commit: `mechanics: enforce $8 daily spend cap in global judge`

**Test checkpoint:** `python -m unittest discover -s global/tests -p test_judge.py` passes with all existing judge tests and new daily-cap, six-decimal exact-cap, two-process contention (room + cap), lost-response `pending` + live `--reset-pending`, `pending_commit` partial-write recovery, consistency, restart-safe schema-1 migration, mid-call UTC rollover, next-day expiry, same-day `reset_switch`, and pre-mutation-validation tests green.

**Corrected 2026-12-03 (plan review):** addressed all 4 findings from the returned plan review (`docs/reviews/06-global/D06-T06-s1.md`): (1) disabled automatic SDK retries (`max_retries=0` in `default_client`) so a lost response is always visible to the judge and keeps `pending` set until recovery; (2) added `DISPATCH_LOCK_WAIT = CLI_TIMEOUT + int(API_TIMEOUT) + 60` on both `_answer()` and `reset_pending()` dispatch-lock acquisitions with a controlled-clock Windows deadline test; (3) tracked byte `offset` in `pending_commit` so recovery handles before-append, partial-prefix truncation/repair, after-full-append idempotency, and unrelated trailing corruption (refused and preserved byte-for-byte), tested by reopening twice; (4) required `--cost-usd <amount>` or `--zero-cost` on `--reset-pending` (exiting 2 when omitted, recording confirmed spend on the pending UTC date via `Ledger.record()`, and keeping day 1 capped at `$8.01` after `$0.02` recovery).

**Corrected 2026-12-03:** refined plan before returned plan review to address all findings from attempt 1 and attempt 2 (`docs/reviews/06-global/D06-T06-s1.md`): (1) serialize uncached admission through accounting under shared `mechanics-dispatch.lock` and test both under-cap waiting success and `$7.99` contention refusal; (2) keep `pending` set on lost/uncertain provider responses (clear on pre-dispatch errors or recorded responses), acquire `mechanics-dispatch.lock` in `--reset-pending`, and make summary-to-log commits self-healing via `pending_commit`; (3) define valid empty-ledger states (both-absent or zero-call/zero-spend summary) vs missing/truncated/mismatched history; (4) use exact six-decimal integer micro-dollars (`7.97 + 0.02 + 0.01 == 8.00`) and derive daily spend solely from verified `mechanics-calls.jsonl` rows (removing duplicate persisted daily totals); (5) make schema-1 migration atomic/restart-safe and keep undated legacy rows lifetime-only; (6) validate before mutation on cache hits and `reset_switch()`, test next-UTC-day expiry and same-day `reset_switch`, and extend `global/tests/test_judge.py`.

> **Verified:** 2026-12-03 | §1 | f6c6b21bdf219c77098c98e2576e746d62c8c43a
> **Review:** `docs/reviews/d06-t06-s1.json`

## 2. Named API key per request and ledger attribution

> **Started:** 2026-12-04T01:08Z

Allow each request to pass `"key": "<name>"` (`"mechanics"` default or `"integrator"`), reading only from the mapped owner-only secret file under `~/.conclave/secrets/` and recording which key paid in `mechanics-spend.json` and `mechanics-calls.jsonl`.

**Phase:** 10
**Depends:** D06 T06 §1
**Needs:** none
**Surface:** no
**Threat model:** Windows and Linux/WSL hosts running Python 3.11+ stdlib (plus optional `anthropic` SDK) with local callers; concurrent uncached calls and `--reset-pending` remain serialized via per-question locks, `mechanics-dispatch.lock`, and `mechanics-spend.json.lock`; hostile or malformed inputs are raw API keys, path-traversal strings, empty/uppercase/unknown/non-string values in `"key"` (refused with exit 2 before any filesystem read or lock and never echoed in stderr), symlinked, world-readable, or multi-variable secret files (refused via `secretfile.SecretError` with exit 1 on every route including cache hits), `ANTHROPIC_API_KEY_INTEGRATOR` in the caller environment during subscription fallback (stripped alongside existing API key env vars), and tampered or unknown `"key"` / `spend_by_key` entries in `mechanics-calls.jsonl` or `mechanics-spend.json` (refused closed with exit 1 without mutating either file while pre-§2 ledgers without `"key"` or `spend_by_key` load cleanly as `"mechanics"`); secret values must never appear in stdout, stderr, cache keys, or ledger files.

**Build order:**

1. Add `DEFAULT_KEY = "mechanics"` and `KEY_MAP` (`mechanics` -> `anthropic-mechanics.env`/`ANTHROPIC_API_KEY_MECHANICS`, `integrator` -> `anthropic-integrator.env`/`ANTHROPIC_API_KEY_INTEGRATOR`, keeping `KEY_FILE`/`KEY_VAR` aliases), validate optional `"key"` in `parse_request` (exit 2 without echoing the bad value or touching disk), parameterize `read_api_key(folder, key_name=DEFAULT_KEY)` and `"no-key"` switch messages, and add `ANTHROPIC_API_KEY_INTEGRATOR` to `STRIPPED_FROM_FALLBACK` in `global/mechanics/judge.py`. Done when: `global/tests/test_judge.py` proves `"mechanics"`, `"integrator"`, omitted `"key"`, invalid `"key"` (traversal, raw secret, non-string, uppercase, empty) exiting 2 with zero disk/API/CLI calls and zero value echo, loose/multi-var integrator key file refusal, missing-key fallback naming `anthropic-integrator.env`, and `ANTHROPIC_API_KEY_INTEGRATOR` stripped from `claude -p` env.
2. Record `"key": "<name>"` on every call entry in `mechanics-calls.jsonl` (`api`, `subscription`, `cache`, and `recovery` via `pending["key"]` in `reset_pending`), maintain exact integer micro-dollar `spend_by_key` in `mechanics-spend.json` (with schema-1 migration and pre-§2 backward compatibility) and `status()`, and verify `spend_by_key` and per-row `"key"` consistency in `Ledger.verify_ledger` / `verify_and_daily_spend`. Done when: `global/tests/test_judge.py` verifies per-key attribution in `mechanics-calls.jsonl`, `mechanics-spend.json`, `--status`, and `--reset-pending --cost-usd`, backward-compatible loading of pre-§2 keyless ledgers, and fail-closed exit 1 on corrupt/mismatched `spend_by_key` or unknown call-log `"key"` with zero secret leakage.

- [ ] Validate optional `"key"` in `parse_request` (`global/mechanics/judge.py`), defaulting to `"mechanics"`, mapping `"mechanics"` and `"integrator"` via `KEY_MAP` to `~/.conclave/secrets/anthropic-mechanics.env` (`ANTHROPIC_API_KEY_MECHANICS`) and `~/.conclave/secrets/anthropic-integrator.env` (`ANTHROPIC_API_KEY_INTEGRATOR`), refusing unknown or non-string names with exit 2 before any disk read and without echoing the caller's value, and updating `read_api_key(folder, key_name=DEFAULT_KEY)` and `"no-key"` switch reasons to use the selected key's file/var. Done when: `global/tests/test_judge.py` proves `"mechanics"`, `"integrator"`, omitted `"key"`, invalid `"key"` (path traversal, raw `sk-ant-...` secret, non-string, uppercase), looser/multi-var integrator secret file refusal, and missing integrator key fallback naming `anthropic-integrator.env`. Cheaper substitute: interpolating `"key"` directly into a filename or echoing the rejected value in stderr. Source: Heliograph `1796239361250080-9fe24a`.
- [ ] Add `ANTHROPIC_API_KEY_INTEGRATOR` to `STRIPPED_FROM_FALLBACK` in `global/mechanics/judge.py` so subscription fallback strips it alongside `ANTHROPIC_API_KEY`, `ANTHROPIC_API_KEY_MECHANICS`, and `ANTHROPIC_AUTH_TOKEN`, and never log, cache-key, or echo any secret value. Done when: `global/tests/test_judge.py` fallback env tests assert `ANTHROPIC_API_KEY_INTEGRATOR` is absent from subprocess env and stdout, stderr, cache paths, and ledger files contain zero secret values. Cheaper substitute: stripping only `ANTHROPIC_API_KEY_MECHANICS`. Source: Heliograph `1796239361250080-9fe24a`.
- [ ] Record `"key": "<name>"` on every call entry in `mechanics-calls.jsonl` (including `api`, `subscription`, `cache`, and `recovery` via `data["pending"]["key"]` in `reset_pending`), maintain exact integer micro-dollar `spend_by_key` in `mechanics-spend.json` and `status()`, verify per-row `"key"` and `spend_by_key` consistency in `Ledger.verify_ledger` / `verify_and_daily_spend`, and preserve backward-compatible loading of pre-§2 ledgers without `"key"` or `spend_by_key` (attributing keyless legacy rows to `"mechanics"`). Done when: `global/tests/test_judge.py` verifies `mechanics` + `integrator` attribution in `mechanics-calls.jsonl`, `mechanics-spend.json`, `--status`, cache hits, and `--reset-pending --cost-usd`, clean loading + subsequent persistence on pre-§2 keyless ledgers, and fail-closed exit 1 without mutating ledger files on unknown `"key"` or tampered `spend_by_key`. Cheaper substitute: raw float addition or omitting `spend_by_key` verification or `reset_pending` key attribution. Source: Heliograph `1796239361250080-9fe24a` and D06 T06 §1.
- [ ] Commit: `mechanics: support named key per request and ledger attribution`

**Test checkpoint:** `python -m unittest discover -s global/tests -p test_judge.py` passes with all existing tests and new key-selection, refusal, env-stripping, `reset_pending` attribution, backward-compatibility, and ledger-consistency tests green.

**Corrected 2026-12-04:** before plan review, added `> **Started:**`, corrected test path from `tests/test_mechanics_judge.py` to `global/tests/test_judge.py` (matching §1), expanded `**Threat model:**` to cover concurrency, symlinks/ACLs, secret non-echo, and tampered `spend_by_key`, and specified integer micro-dollar `spend_by_key` verification, `"no-key"` switch messaging, `reset_pending` key carry-through, and pre-§2 ledger backward compatibility.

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
