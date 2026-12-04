#!/usr/bin/env python3
"""The mechanics judge: one narrow question from a deterministic script, one structured JSON answer back.

    python3 <SDK>/global/mechanics/judge.py <use> < request.json
    python3 <SDK>/global/mechanics/judge.py --status

The judge advises and the caller decides. It never reviews: it writes no review receipt and stands in for no
reviewer's pass. Every failure (no key, a refusal, an invalid answer, an API error, an exhausted budget) exits
non-zero with one stderr line, and the caller falls back to its behaviour without the judge.

Request (standard input, JSON):
    {"use": "<use>", "question": "...", "evidence": [{"source": "path:12-30", "text": "..."}], "schema": {...},
     "model": "claude-opus-5-5" (optional), "repository": "<name>" (optional, default: the git top level's name)}
`evidence` holds only the excerpts the caller chose, never whole files. `schema` is a JSON Schema for the answer
(an object; every object sets "additionalProperties": false).

Answer (standard output): the JSON object, validated against `schema` before it is printed.

Exit codes: 0 answered; 1 failed (fall back); 2 bad request (fix the caller); 3 answered, and this call is the
first to run on the subscription fallback (stderr says why), so the caller can tell its operator.

Model: claude-opus-5-5 at effort medium with adaptive thinking and the server-side refusal fallback. The key is
ANTHROPIC_API_KEY_MECHANICS in ~/.conclave/secrets/anthropic-mechanics.env (owner-only), passed to the client as
api_key and nowhere else; ANTHROPIC_API_KEY is never read or set. Answers are cached by
sha256(use, model, question, evidence, schema) in ~/.conclave/mechanics-cache/, and every paid call is recorded in
~/.conclave/mechanics-spend.json with one line per call in mechanics-calls.jsonl (each names its route:
api, subscription or cache). At $180 of recorded
spend, on a credit-exhausted error, or when the key file is missing or empty, the judge switches to
`claude -p --model opus --effort medium` with no tools, no settings, no MCP servers and no CLAUDE.md, with both
API key variables removed from its environment so it runs on the subscription. Run `judge.py --reset-switch`
after topping up (a missing-key switch ends by itself when the key is back). Requires the `anthropic` Python
package for the API path; nothing else outside the
standard library.
"""
import argparse
import contextlib
import hashlib
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "secrets"))
import secretfile

DEFAULT_MODEL = "claude-opus-5-5"
EFFORT = "medium"
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_TOKENS = 16000
API_TIMEOUT = 300.0
CLI_TIMEOUT = 600
MAX_PROVIDERS = 8
DISPATCH_LOCK_WAIT = max(CLI_TIMEOUT + int(API_TIMEOUT) + 60, MAX_PROVIDERS * int(API_TIMEOUT) + 60)
DEFINITE_UNBILLED_STATUS = frozenset({400, 401, 403, 404, 405, 409, 410, 413, 415, 422, 429, 500, 502, 503, 529})
PRICE_SNAPSHOT_RE = re.compile(r"-(?:\d{4}-\d{2}-\d{2}|\d{8}|\d{3})$")
SPEND_SWITCH_USD = 180.0
DAILY_SPEND_CAP_USD = 8.0
DAILY_SPEND_CAP_MICROS = 8_000_000
UTC_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
KEY_MAP = {
    "mechanics": ("anthropic-mechanics.env", "ANTHROPIC_API_KEY_MECHANICS"),
    "integrator": ("anthropic-integrator.env", "ANTHROPIC_API_KEY_INTEGRATOR"),
}
PROVIDER_KEY_MAP = {
    "anthropic": KEY_MAP,
    "openai": {
        "mechanics": ("openai-mechanics.env", "OPENAI_API_KEY_MECHANICS"),
        "integrator": ("openai-integrator.env", "OPENAI_API_KEY_INTEGRATOR"),
    },
    "google": {
        "mechanics": ("google-mechanics.env", "GOOGLE_API_KEY_MECHANICS"),
        "integrator": ("google-integrator.env", "GOOGLE_API_KEY_INTEGRATOR"),
    },
}
PROVIDERS = ("anthropic", "openai", "google")
DEFAULT_PROVIDER = "anthropic"
DEFAULT_KEY = "mechanics"
KEY_FILE, KEY_VAR = KEY_MAP[DEFAULT_KEY]
OAUTH_FILE, OAUTH_VAR = "claude-oauth-token.env", "CLAUDE_CODE_OAUTH_TOKEN"
STRIPPED_FROM_FALLBACK = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_API_KEY_MECHANICS",
    "ANTHROPIC_API_KEY_INTEGRATOR",
    "ANTHROPIC_AUTH_TOKEN",
    "OPENAI_API_KEY",
    "OPENAI_API_KEY_MECHANICS",
    "OPENAI_API_KEY_INTEGRATOR",
    "GOOGLE_API_KEY",
    "GOOGLE_API_KEY_MECHANICS",
    "GOOGLE_API_KEY_INTEGRATOR",
    "GEMINI_API_KEY",
)
STRIPPED_FALLBACK_PREFIXES = (
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "GOOGLE_API_KEY",
    "GEMINI_API_KEY",
)

MAX_QUESTION_CHARS = 4000
MAX_EXCERPTS = 40
MAX_EXCERPT_CHARS = 8000
MAX_EVIDENCE_CHARS = 60000
MAX_SOURCE_CHARS = 200
USE_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
MODEL_NAME = re.compile(r"^claude-[a-z0-9-]{1,60}$")
PROVIDER_MODEL_RE = {
    "anthropic": MODEL_NAME,
    "openai": re.compile(r"^[a-z0-9][a-z0-9._-]{1,60}$"),
    "google": re.compile(r"^gemini-[a-z0-9][a-z0-9._-]{0,60}$"),
}

# USD per million tokens: input, output (thinking is billed as output), 5-minute cache write, cache read.
PRICES = {
    "claude-opus-5-5": (4.0, 20.0, 5.0, 0.20),
    "claude-opus-5": (5.0, 25.0, 6.25, 0.50),
    "claude-opus-4-8": (5.0, 25.0, 6.25, 0.50),
    "claude-sonnet-5-5": (2.0, 10.0, 2.50, 0.10),
    "claude-sonnet-5": (2.0, 10.0, 2.50, 0.20),
    "claude-haiku-5-5": (0.10, 0.50, 0.125, 0.01),
    "claude-fable-5-2": (8.0, 40.0, 10.0, 0.20),
    "gpt-6.2-astra": (5.0, 40.0, 0.0, 0.50),
    "gpt-5.4": (2.50, 15.0, 0.0, 0.25),
    "o3": (2.0, 8.0, 0.0, 0.50),
    "o4-mini": (1.10, 4.40, 0.0, 0.275),
    "gemini-4-neon": (1.25, 10.0, 0.0, 0.31),
    "gemini-3.1-pro": (1.25, 10.0, 0.0, 0.31),
    "gemini-2.5-pro": (1.25, 10.0, 0.0, 0.31),
}
UNKNOWN_PRICE = (10.0, 50.0, 12.5, 1.0)  # an unlisted model is priced high so the $180 switch errs early

EXIT_OK, EXIT_FAILED, EXIT_BAD_REQUEST, EXIT_SWITCHED = 0, 1, 2, 3
IS_WINDOWS = os.name == "nt"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

SYSTEM_PROMPT = (
    "You are the judge behind a deterministic script in a software repository. The script asks one narrow "
    "question, acts on your answer itself, and falls back to its own rule if you fail: you advise, it decides. "
    "Answer from the evidence excerpts alone. Do not state anything the excerpts do not support; where they "
    "cannot settle a point, say so in the fields the schema gives you. Reply with one JSON object that matches "
    "the schema."
)


class BadRequest(Exception):
    """The caller's request is malformed; the caller must change it."""


class JudgeFailure(Exception):
    """The judge could not answer; the caller falls back."""


class CreditExhausted(JudgeFailure):
    """The API account has no credit left."""


class PreDispatchFailure(JudgeFailure):
    """Failed before any request reached a provider (safe to clear `pending`)."""


# ---- schema ------------------------------------------------------------------------------------------------

ANNOTATIONS = {"description", "title"}
API_KEYWORDS = {"type", "properties", "required", "additionalProperties", "items", "enum", "const", "anyOf",
                "allOf"}  # `format` is refused: validate() could not enforce it on a cached or fallback answer
LOCAL_KEYWORDS = {"minLength", "maxLength", "minimum", "maximum", "minItems", "maxItems"}  # checked here only
TYPES = {"object", "array", "string", "integer", "number", "boolean", "null"}


def check_schema(schema, where="schema"):
    """Refuse a schema keyword the judge cannot enforce, so no caller relies on a constraint nobody checks."""
    if not isinstance(schema, dict):
        raise BadRequest("%s must be an object" % where)
    unknown = set(schema) - ANNOTATIONS - API_KEYWORDS - LOCAL_KEYWORDS
    if unknown:
        raise BadRequest("%s uses unsupported keywords: %s" % (where, ", ".join(sorted(unknown))))
    kinds = schema.get("type")
    kinds = [kinds] if isinstance(kinds, str) else kinds
    if kinds is not None and (not isinstance(kinds, list) or not kinds
                              or not all(isinstance(k, str) and k in TYPES for k in kinds)):
        raise BadRequest("%s.type is invalid" % where)
    if "object" in (kinds or []) or "properties" in schema:
        if schema.get("additionalProperties") is not False:
            raise BadRequest("%s: every object must set additionalProperties to false" % where)
        props = schema.get("properties", {})
        if not isinstance(props, dict):
            raise BadRequest("%s.properties must be an object" % where)
        for name, sub in props.items():
            check_schema(sub, "%s.properties.%s" % (where, name))
        required = schema.get("required", [])
        if not isinstance(required, list) or not all(isinstance(r, str) and r in props for r in required):
            raise BadRequest("%s.required must list declared properties" % where)
    elif "required" in schema:
        raise BadRequest("%s.required belongs only beside properties" % where)  # validate() reads it everywhere
    for limit in LOCAL_KEYWORDS & set(schema):
        value = schema[limit]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
            raise BadRequest("%s.%s must be a number" % (where, limit))
        if limit in ("minLength", "maxLength", "minItems", "maxItems") and (not isinstance(value, int) or value < 0):
            raise BadRequest("%s.%s must be a whole number of at least 0" % (where, limit))
    if "items" in schema:
        check_schema(schema["items"], where + ".items")
    for key in ("anyOf", "allOf"):
        if key in schema:
            if not isinstance(schema[key], list) or not schema[key]:
                raise BadRequest("%s.%s must be a non-empty list" % (where, key))
            for index, sub in enumerate(schema[key]):
                check_schema(sub, "%s.%s[%d]" % (where, key, index))
    if "enum" in schema and (not isinstance(schema["enum"], list) or not schema["enum"]):
        raise BadRequest("%s.enum must be a non-empty list" % where)


LIMIT_WORDS = {"minLength": "at least %s characters", "maxLength": "at most %s characters",
               "minimum": "at least %s", "maximum": "at most %s",
               "minItems": "at least %s items", "maxItems": "at most %s items"}


def api_schema(schema):
    """Return the schema the API is sent.

    Structured outputs cannot enforce the LOCAL_KEYWORDS limits, so each is removed and stated in the field's
    description instead, where the model reads it; validate() still enforces it on the answer.
    """
    if isinstance(schema, list):
        return [api_schema(v) for v in schema]
    if not isinstance(schema, dict):
        return schema
    out = {}
    for key, value in schema.items():
        if key == "properties":
            out[key] = {name: api_schema(sub) for name, sub in value.items()}
        elif key in ("items", "anyOf", "allOf"):
            out[key] = api_schema(value)
        elif key not in LOCAL_KEYWORDS:
            out[key] = value
    limits = [LIMIT_WORDS[k] % schema[k] for k in LIMIT_WORDS if k in schema]
    if limits:
        note = "Must be %s." % " and ".join(limits)
        out["description"] = ("%s %s" % (schema["description"], note)) if schema.get("description") else note
    return out


def _is_type(value, kind):
    if kind == "integer":  # JSON has one number type: 1.0 is an integer
        return (isinstance(value, int) and not isinstance(value, bool)) or (isinstance(value, float)
                                                                            and value.is_integer())
    if kind == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return {"object": dict, "array": list, "string": str, "boolean": bool,
            "null": type(None)}[kind].__instancecheck__(value)


def _same(a, b):
    """JSON equality: unlike Python's, true is not 1 and false is not 0."""
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return a == b


def validate(value, schema, where="answer"):
    """Return a list of the ways `value` breaks `schema` (empty when it matches)."""
    errors = []
    kinds = schema.get("type")
    kinds = [kinds] if isinstance(kinds, str) else kinds
    if kinds and not any(_is_type(value, k) for k in kinds):
        return ["%s is not %s" % (where, " or ".join(kinds))]
    if "const" in schema and not _same(value, schema["const"]):
        errors.append("%s is not the constant" % where)
    if "enum" in schema and not any(_same(value, option) for option in schema["enum"]):
        errors.append("%s is not one of the allowed values" % where)
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for name in schema.get("required", []):
            if name not in value:
                errors.append("%s.%s is missing" % (where, name))
        for name, item in value.items():
            if name in props:
                errors.extend(validate(item, props[name], "%s.%s" % (where, name)))
            elif schema.get("additionalProperties") is False:
                errors.append("%s has a property the schema does not allow" % where)  # never echo the name
    if isinstance(value, list):
        if "items" in schema:
            for index, item in enumerate(value):
                errors.extend(validate(item, schema["items"], "%s[%d]" % (where, index)))
        if len(value) < schema.get("minItems", 0) or len(value) > schema.get("maxItems", len(value)):
            errors.append("%s has the wrong number of items" % where)
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0) or len(value) > schema.get("maxLength", len(value)):
            errors.append("%s has the wrong length" % where)
    if _is_type(value, "number"):
        if value < schema.get("minimum", value) or value > schema.get("maximum", value):
            errors.append("%s is out of range" % where)
    for sub in schema.get("allOf", []):
        errors.extend(validate(value, sub, where))
    if "anyOf" in schema and all(validate(value, sub, where) for sub in schema["anyOf"]):
        errors.append("%s matches none of the anyOf choices" % where)
    return errors


# ---- request -----------------------------------------------------------------------------------------------

def _no_duplicate_keys(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise BadRequest("the request holds a duplicate JSON key")
        out[k] = v
    return out


def parse_request(use, text):
    if not USE_NAME.match(use or ""):
        raise BadRequest("the use must be lower-case letters, digits and hyphens")
    try:
        req = json.loads(text, object_pairs_hook=_no_duplicate_keys)
    except ValueError as exc:
        raise BadRequest("the request is not JSON: %s" % exc)
    if not isinstance(req, dict):
        raise BadRequest("the request must be a JSON object")
    unknown = set(req) - {"use", "question", "evidence", "schema", "model", "repository", "key", "providers"}
    if unknown:
        raise BadRequest("the request holds %d unknown key(s); allowed: use, question, evidence, schema, model, "
                         "repository, key, providers" % len(unknown))  # never echo a caller's key, which may hold a value
    if req.setdefault("use", use) != use:
        raise BadRequest("the request's use is not the command's %r" % use)  # never echo the caller's value
    question = req.get("question")
    if not isinstance(question, str) or not question.strip() or len(question) > MAX_QUESTION_CHARS:
        raise BadRequest("question must be a non-empty string of at most %d characters" % MAX_QUESTION_CHARS)
    evidence = req.get("evidence")
    if not isinstance(evidence, list) or len(evidence) > MAX_EXCERPTS:
        raise BadRequest("evidence must be a list of at most %d excerpts" % MAX_EXCERPTS)
    total = 0
    for index, item in enumerate(evidence):
        if not isinstance(item, dict) or set(item) != {"source", "text"} \
                or not isinstance(item["source"], str) or not isinstance(item["text"], str):
            raise BadRequest("evidence[%d] must be {\"source\": str, \"text\": str}" % index)
        if len(item["text"]) > MAX_EXCERPT_CHARS:
            raise BadRequest("evidence[%d] is longer than %d characters: send an excerpt, not a whole file"
                             % (index, MAX_EXCERPT_CHARS))
        if len(item["source"]) > MAX_SOURCE_CHARS:
            raise BadRequest("evidence[%d].source is longer than %d characters: it labels the excerpt"
                             % (index, MAX_SOURCE_CHARS))
        total += len(item["text"]) + len(item["source"])  # both reach the prompt, so both count
    if total > MAX_EVIDENCE_CHARS:
        raise BadRequest("the evidence totals %d characters, over the %d limit" % (total, MAX_EVIDENCE_CHARS))
    schema = req.get("schema")
    check_schema(schema)
    if schema.get("type") != "object":
        raise BadRequest("the answer schema must be an object schema")
    req.setdefault("model", DEFAULT_MODEL)
    if not isinstance(req["model"], str) or not MODEL_NAME.fullmatch(req["model"]):
        raise BadRequest("model must be a Claude model id")
    if "repository" in req and not isinstance(req["repository"], str):
        raise BadRequest("repository must be a string")
    req.setdefault("key", DEFAULT_KEY)
    if not isinstance(req["key"], str) or req["key"] not in KEY_MAP:
        raise BadRequest("key must be one of: %s" % ", ".join(sorted(KEY_MAP)))
    if "providers" in req:
        provs = req["providers"]
        if not isinstance(provs, list) or not provs or len(provs) > MAX_PROVIDERS:
            raise BadRequest("providers must be a non-empty list of at most %d entries" % MAX_PROVIDERS)
        seen = set()
        for index, item in enumerate(provs):
            if not isinstance(item, dict) or set(item) != {"provider", "model"}:
                raise BadRequest("providers[%d] must be {\"provider\": str, \"model\": str}" % index)
            provider, model = item["provider"], item["model"]
            if not isinstance(provider, str) or provider not in PROVIDERS:
                raise BadRequest("providers[%d].provider must be one of: %s" % (index, ", ".join(PROVIDERS)))
            if not isinstance(model, str) or not PROVIDER_MODEL_RE[provider].fullmatch(model):
                raise BadRequest("providers[%d].model is not a valid model id for %s" % (index, provider))
            pair = (provider, model)
            if pair in seen:
                raise BadRequest("providers[%d] duplicates an earlier entry" % index)
            seen.add(pair)
    _encodable(req)
    return req


def _encodable(req):
    try:
        json.dumps(req, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError:
        raise BadRequest("the request holds text that is not valid UTF-8 (an unpaired surrogate)")


def cache_key(req):
    if "providers" in req:
        material = [req["use"], req["providers"], req["question"], req["evidence"], req["schema"]]
    else:
        material = [req["use"], req["model"], req["question"], req["evidence"], req["schema"]]
    return hashlib.sha256(json.dumps(material, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def user_prompt(req):
    parts = ["Question:", req["question"].strip(), "", "Evidence (the excerpts the caller chose):"]
    if not req["evidence"]:
        parts.append("(none)")
    for item in req["evidence"]:
        parts.append('<excerpt source="%s">' % item["source"].replace('"', "'"))
        parts.append(item["text"])
        parts.append("</excerpt>")
    return "\n".join(parts) + "\n"


def _no_constant(name):
    raise ValueError("%s is not JSON" % name)


def _finite(text):
    value = float(text)
    if value in (float("inf"), float("-inf")):
        raise ValueError("%s overflows a JSON number" % text[:20])
    return value


def parse_answer(text, schema):
    try:
        answer = json.loads(text, parse_constant=_no_constant, parse_float=_finite)  # NaN, Infinity, 1e400
    except (TypeError, ValueError):
        raise JudgeFailure("the answer is not JSON")
    errors = validate(answer, schema)
    if errors:
        raise JudgeFailure("the answer does not match the schema: %s" % "; ".join(errors[:5]))
    return answer


# ---- cost --------------------------------------------------------------------------------------------------

def _tokens(entry):
    return {name: int(getattr(entry, name, 0) or 0) for name in
            ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")}


def _resolve_price(model):
    if model in PRICES:
        return PRICES[model]
    base = PRICE_SNAPSHOT_RE.sub("", model)
    return PRICES.get(base, UNKNOWN_PRICE)


def _price(model, tokens):
    rate_in, rate_out, rate_write, rate_read = _resolve_price(model)
    return (tokens["input_tokens"] * rate_in + tokens["output_tokens"] * rate_out
            + tokens["cache_creation_input_tokens"] * rate_write
            + tokens["cache_read_input_tokens"] * rate_read) / 1_000_000


def usage_cost(response, requested_model):
    """Return (tokens, cost_usd) for a response; per-attempt iterations are the source of truth when present."""
    usage = response.usage
    served = getattr(response, "model", None) or requested_model
    iterations = list(getattr(usage, "iterations", None) or [])
    entries = [(getattr(it, "model", None) or served, _tokens(it)) for it in iterations] or [(served,
                                                                                              _tokens(usage))]
    total = {name: sum(t[name] for _, t in entries) for name in entries[0][1]}
    return total, round(sum(_price(model, tokens) for model, tokens in entries), 6)


# ---- the API path ------------------------------------------------------------------------------------------

def _lstat_or_none(path):
    try:
        return path.lstat()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise secretfile.SecretError("cannot inspect %s: %s" % (path, type(exc).__name__))


def read_provider_key(folder, provider, key_name=DEFAULT_KEY):
    """Return the selected provider's named API key, or None when its file is missing or holds no value.

    A folder or file looser than owner-only, symlinked (including dangling symlinks), or unreadable raises
    secretfile.SecretError: that is refused, not switched around.
    """
    if not isinstance(provider, str) or provider not in PROVIDER_KEY_MAP:
        raise secretfile.SecretError("unknown provider name")
    key_map = PROVIDER_KEY_MAP[provider]
    if not isinstance(key_name, str) or key_name not in key_map:
        raise secretfile.SecretError("unknown API key name")
    key_file, key_var = key_map[key_name]
    folder = Path(folder)
    if _lstat_or_none(folder) is None:
        return None
    secretfile.check_private_dir(folder)
    path = folder / key_file
    if _lstat_or_none(path) is None:
        return None
    secretfile.check_private_file(path)  # the folder is already checked: one check per path
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise secretfile.SecretError("cannot read %s: %s" % (path, type(exc).__name__))
    pairs = secretfile.parse_env(text)
    others = sorted(set(pairs) - {key_var})
    if others:
        raise secretfile.SecretError("%s holds %s besides %s; one file holds one secret"
                                     % (path, ", ".join(others), key_var))
    return pairs.get(key_var) or None


def read_api_key(folder, key_name=DEFAULT_KEY):
    """Return the selected Anthropic API key, or None when its file is missing or holds no value."""
    return read_provider_key(folder, DEFAULT_PROVIDER, key_name)


def default_client(api_key):
    try:
        import anthropic
    except ImportError:
        raise PreDispatchFailure("the anthropic Python package is not installed (pip install --user anthropic)")
    return anthropic.Anthropic(api_key=api_key, timeout=API_TIMEOUT, max_retries=0)


def default_openai_client(api_key):
    try:
        import openai
    except ImportError:
        raise PreDispatchFailure("the openai Python package is not installed (pip install --user openai)")
    return openai.OpenAI(api_key=api_key, timeout=API_TIMEOUT, max_retries=0)


def default_google_client(api_key):
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        raise PreDispatchFailure("the google-genai Python package is not installed (pip install --user google-genai)")
    http_opts = types.HttpOptions(timeout=int(API_TIMEOUT * 1000), retry_options=types.HttpRetryOptions(attempts=1))
    return genai.Client(api_key=api_key, http_options=http_opts)


def _is_credit_exhausted(exc):
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(exc, "code", None)
    if status == 402:
        return True
    if type(exc).__name__ in ("PaymentRequiredError", "EnforcedSpendLimitReachedError",
                              "ContractSpendLimitReachedError"):
        return True
    text = str(exc).lower()
    return "credit balance" in text or "insufficient_quota" in text or "exceeded your current quota" in text


def _classify_provider_exc(exc, provider_label="API"):
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(exc, "code", None)
    label = "%s%s" % (type(exc).__name__, " %s" % status if status else "")
    if _is_credit_exhausted(exc):
        raise CreditExhausted("the %s account is out of credit (%s)" % (provider_label, label))
    if isinstance(status, int) and not isinstance(status, bool) and status in DEFINITE_UNBILLED_STATUS:
        raise PreDispatchFailure("the %s call failed: %s" % (provider_label, label))
    raise JudgeFailure("the %s call failed: %s" % (provider_label, label))


def call_api(req, client, model=None, allow_server_fallback=True):
    target_model = model or req["model"]
    kwargs = {
        "model": target_model,
        "max_tokens": MAX_TOKENS,
        "thinking": {"type": "adaptive"},
        "output_config": {"effort": EFFORT,
                          "format": {"type": "json_schema", "schema": api_schema(req["schema"])}},
        "system": SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": user_prompt(req)}],
    }
    try:
        if allow_server_fallback:
            kwargs["betas"] = [FALLBACK_BETA]
            kwargs["fallbacks"] = "default"
            response = client.beta.messages.create(**kwargs)
        else:
            messages_api = getattr(client, "messages", None) or client.beta.messages
            response = messages_api.create(**kwargs)
    except Exception as exc:  # any API or transport error is classified cleanly
        _classify_provider_exc(exc, "API")
    tokens, cost = usage_cost(response, target_model)
    record = {"backend": "api", "provider": "anthropic", "model": target_model,
              "served_by": getattr(response, "model", None) or target_model,
              "tokens": tokens, "cost_usd": cost, "request_id": getattr(response, "_request_id", None)}
    if response.stop_reason == "refusal":
        details = getattr(response, "stop_details", None)
        raise JudgeFailure("the model declined (%s)" % (getattr(details, "category", None) or "no category"),
                           record)
    if response.stop_reason != "end_turn":
        raise JudgeFailure("the answer stopped early (%s)" % response.stop_reason, record)
    text = "".join(block.text for block in response.content if getattr(block, "type", None) == "text")
    try:
        return parse_answer(text, req["schema"]), record
    except JudgeFailure as exc:
        raise JudgeFailure(str(exc), record)


def _req_token_count(usage, attr, label):
    val = getattr(usage, attr, None)
    if isinstance(val, bool) or not isinstance(val, int) or val < 0:
        raise JudgeFailure("the %s response omitted usage metadata (%s)" % (label, attr))
    return val


def call_openai_api(req, model, client):
    try:
        response = client.responses.create(
            model=model,
            max_output_tokens=MAX_TOKENS,
            reasoning={"effort": EFFORT},
            instructions=SYSTEM_PROMPT,
            input=user_prompt(req),
            text={"format": {"type": "json_schema", "name": "judge_answer", "strict": True,
                             "schema": api_schema(req["schema"])}},
        )
    except Exception as exc:
        _classify_provider_exc(exc, "openai API")
    usage = getattr(response, "usage", None)
    if usage is None:
        raise JudgeFailure("the openai API response omitted usage metadata")
    raw_in = _req_token_count(usage, "input_tokens", "openai API")
    raw_out = _req_token_count(usage, "output_tokens", "openai API")
    details = getattr(usage, "input_tokens_details", None)
    cached_in = int(getattr(details, "cached_tokens", 0) or 0) if details is not None else 0
    tokens = {
        "input_tokens": max(0, raw_in - cached_in),
        "output_tokens": raw_out,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": cached_in,
    }
    served = getattr(response, "model", None) or model
    cost = round(_price(served, tokens), 6)
    record = {"backend": "api", "provider": "openai", "model": model, "served_by": served,
              "tokens": tokens, "cost_usd": cost, "request_id": getattr(response, "id", None)}
    status = getattr(response, "status", "completed")
    if status != "completed":
        raise JudgeFailure("the answer stopped early (%s)" % status, record)
    text = getattr(response, "output_text", None)
    if text is None:
        chunks = []
        for item in getattr(response, "output", None) or []:
            for part in getattr(item, "content", None) or []:
                if getattr(part, "type", None) in ("output_text", "text") and getattr(part, "text", None):
                    chunks.append(part.text)
        text = "".join(chunks)
    try:
        return parse_answer(text, req["schema"]), record
    except JudgeFailure as exc:
        raise JudgeFailure(str(exc), record)


def call_google_api(req, model, client):
    config = {
        "system_instruction": SYSTEM_PROMPT,
        "max_output_tokens": MAX_TOKENS,
        "response_mime_type": "application/json",
        "response_json_schema": api_schema(req["schema"]),
        "thinking_config": {"thinking_level": EFFORT.upper()},
    }
    try:
        response = client.models.generate_content(model=model, contents=user_prompt(req), config=config)
    except Exception as exc:
        _classify_provider_exc(exc, "google API")
    usage = getattr(response, "usage_metadata", None)
    if usage is None:
        raise JudgeFailure("the google API response omitted usage metadata")
    prompt_in = _req_token_count(usage, "prompt_token_count", "google API")
    cand_out = _req_token_count(usage, "candidates_token_count", "google API")
    cached_in = int(getattr(usage, "cached_content_token_count", 0) or 0)
    thought_out = int(getattr(usage, "thoughts_token_count", 0) or 0)
    tokens = {
        "input_tokens": max(0, prompt_in - cached_in),
        "output_tokens": cand_out + thought_out,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": cached_in,
    }
    served = getattr(response, "model_version", None) or model
    cost = round(_price(served, tokens), 6)
    record = {"backend": "api", "provider": "google", "model": model, "served_by": served,
              "tokens": tokens, "cost_usd": cost, "request_id": getattr(response, "response_id", None)}
    candidates = getattr(response, "candidates", None) or []
    reason = getattr(candidates[0], "finish_reason", None) if candidates else None
    reason_name = getattr(reason, "name", None) or (str(reason) if reason is not None else "")
    norm = reason_name.split(".")[-1].upper()
    if norm != "STOP":
        raise JudgeFailure("the answer stopped early (%s)" % (norm or "missing finish_reason"), record)
    text = getattr(response, "text", None)
    if not isinstance(text, str) or not text.strip():
        raise JudgeFailure("the answer stopped early (empty response)", record)
    try:
        return parse_answer(text, req["schema"]), record
    except JudgeFailure as exc:
        raise JudgeFailure(str(exc), record)


# ---- the subscription fallback -----------------------------------------------------------------------------

def default_claude():
    found = shutil.which("claude")
    if not found and not IS_WINDOWS and (Path.home() / ".local" / "bin" / "claude").exists():
        found = str(Path.home() / ".local" / "bin" / "claude")
    if not found:
        raise JudgeFailure("the claude CLI is not installed, so the subscription fallback cannot run")
    return [found]


def _is_stripped_env(name):
    cmp_name = name.upper() if IS_WINDOWS else name
    if cmp_name in STRIPPED_FROM_FALLBACK:
        return True
    return any(cmp_name.startswith(prefix) for prefix in STRIPPED_FALLBACK_PREFIXES)


def fallback_env(environ, folder):
    env = {k: v for k, v in environ.items() if not _is_stripped_env(k)}
    if not env.get(OAUTH_VAR):
        try:
            env[OAUTH_VAR] = secretfile.read_private_value(folder, OAUTH_FILE, OAUTH_VAR)
        except secretfile.SecretError as exc:
            raise JudgeFailure("the subscription fallback has no Claude Code token: %s" % exc)
    return env


def _kill_tree(proc):
    if IS_WINDOWS:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True,
                       creationflags=_NO_WINDOW)
    else:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
    proc.communicate()  # reaps the child and closes its pipes


def call_claude_cli(req, command, env):
    model = "opus" if req["model"] == DEFAULT_MODEL else req["model"]
    try:
        scratch_dir = tempfile.TemporaryDirectory(prefix="judge-")
    except OSError as exc:
        raise PreDispatchFailure("claude -p scratch dir failed: %s" % type(exc).__name__)
    with scratch_dir as scratch:
        config, cwd = Path(scratch) / "config", Path(scratch) / "cwd"
        try:
            config.mkdir()
            cwd.mkdir()
        except OSError as exc:
            raise PreDispatchFailure("claude -p scratch dir failed: %s" % type(exc).__name__)
        child_env = dict(env, CLAUDE_CONFIG_DIR=str(config))  # no user CLAUDE.md, settings, hooks or memory
        argv = list(command) + [
            "-p", "--model", model, "--effort", EFFORT, "--tools", "", "--setting-sources", "",
            "--strict-mcp-config", "--no-session-persistence", "--output-format", "json",
            "--system-prompt", SYSTEM_PROMPT, "--json-schema", json.dumps(api_schema(req["schema"])),
        ]
        try:
            proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    cwd=str(cwd), env=child_env, start_new_session=not IS_WINDOWS,
                                    creationflags=_NO_WINDOW)
        except OSError as exc:
            raise PreDispatchFailure("claude -p could not start: %s" % type(exc).__name__)
        try:
            out, _err = proc.communicate(user_prompt(req).encode("utf-8"), timeout=CLI_TIMEOUT)
        except subprocess.TimeoutExpired:
            _kill_tree(proc)
            raise JudgeFailure("claude -p timed out after %d seconds" % CLI_TIMEOUT)
        except BaseException:
            _kill_tree(proc)  # interrupted or terminated: the child's separate session must not outlive the judge
            raise
    record = {"backend": "subscription", "provider": DEFAULT_PROVIDER, "model": model, "served_by": model,
              "tokens": {}, "cost_usd": 0.0}
    try:
        result = json.loads(out.decode("utf-8", "replace"))
    except ValueError:
        raise JudgeFailure("claude -p exited %s without a JSON result" % proc.returncode, record)
    if not isinstance(result, dict):
        raise JudgeFailure("claude -p exited %s with a JSON %s, not an object" % (proc.returncode,
                                                                                  type(result).__name__), record)
    usage = result.get("usage")
    if isinstance(usage, dict):
        record["tokens"] = {k: int(usage.get(k) or 0) for k in
                            ("input_tokens", "output_tokens", "cache_creation_input_tokens",
                             "cache_read_input_tokens")}
    if proc.returncode != 0 or result.get("is_error") or "structured_output" not in result:
        # Only fixed fields: the free-form `result` text can quote the request.
        raise JudgeFailure("claude -p failed (exit %s, subtype %s, API status %s)"
                           % (proc.returncode, str(result.get("subtype"))[:40],
                              str(result.get("api_error_status"))[:10]), record)
    try:
        return parse_answer(json.dumps(result["structured_output"]), req["schema"]), record
    except JudgeFailure as exc:
        raise JudgeFailure(str(exc), record)


# ---- ledger and cache --------------------------------------------------------------------------------------

@contextlib.contextmanager
def locked(path, wait=60):
    """Hold an exclusive lock on `path` (created if missing) so parallel judges never lose a ledger entry."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+b") as handle:
        if IS_WINDOWS:
            import msvcrt
            deadline = time.monotonic() + wait
            while True:
                try:
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() > deadline:
                        raise JudgeFailure("%s stayed locked for %d seconds" % (path.name, wait))
                    time.sleep(0.05)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp", dir=str(path.parent))
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
        handle.write("\n")
    os.replace(tmp, path)


def _valid_utc_ts(value):
    if not isinstance(value, str) or not UTC_TS_RE.match(value):
        return False
    try:
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
        return True
    except ValueError:
        return False


def _usd_to_micros(value, label="cost_usd"):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise JudgeFailure("the spend ledger holds an invalid %s" % label)
    return round(value * 1_000_000)


def _micros_to_usd(micros):
    return round(micros / 1_000_000, 6)


def _no_duplicate_ledger_keys(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise JudgeFailure("the spend ledger holds a duplicate JSON key")
        out[k] = v
    return out


def _validate_key_name(value, label="key"):
    if not isinstance(value, str) or value not in KEY_MAP:
        raise JudgeFailure("the spend ledger holds an invalid %s" % label)
    return value


def _validate_provider_name(value, label="provider"):
    if not isinstance(value, str) or value not in PROVIDERS:
        raise JudgeFailure("the spend ledger holds an invalid %s" % label)
    return value


def _validate_spend_by_key(raw):
    if not isinstance(raw, dict):
        raise JudgeFailure("the spend ledger holds an invalid spend_by_key")
    out = {}
    for k, v in raw.items():
        _validate_key_name(k, "spend_by_key key")
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            raise JudgeFailure("the spend ledger holds an invalid spend_by_key.%s" % k)
        out[k] = v
    return out


def _validate_switches_by_key(raw):
    if not isinstance(raw, dict):
        raise JudgeFailure("the spend ledger holds an invalid switches_by_key")
    out = {}
    for k, v in raw.items():
        _validate_key_name(k, "switches_by_key key")
        if v is not None:
            if not isinstance(v, dict):
                raise JudgeFailure("the spend ledger holds an invalid switches_by_key.%s" % k)
            out[k] = v
    return out


def _sync_legacy_switch(data):
    sw = data.get("switch")
    if isinstance(sw, dict) and sw.get("kind") == "spend":
        return
    data["switch"] = data.get("switches_by_key", {}).get(DEFAULT_KEY)


def _normalize_switches(data):
    switches_by_key = _validate_switches_by_key(data.get("switches_by_key", {}))
    sw = data.get("switch")
    if isinstance(sw, dict) and sw.get("kind") in ("credit", "no-key"):
        if DEFAULT_KEY not in switches_by_key:
            switches_by_key[DEFAULT_KEY] = sw
    data["switches_by_key"] = switches_by_key
    _sync_legacy_switch(data)


class Ledger:
    """The spend ledger: totals and switches in mechanics-spend.json, one line per call in mechanics-calls.jsonl.

    Daily UTC spend and per-key totals are verified from mechanics-calls.jsonl at six-decimal micro-dollar precision.
    """

    def __init__(self, home):
        self.path = Path(home) / ".conclave" / "mechanics-spend.json"
        self.calls = self.path.with_name("mechanics-calls.jsonl")
        self.lock = self.path.with_name(self.path.name + ".lock")
        self.dispatch_lock = self.path.with_name("mechanics-dispatch.lock")
        self.last_spend_by_key = {}
        self._verified_snapshot = None

    def _write_calls_atomic(self, entries):
        self.calls.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix="." + self.calls.name + ".", suffix=".tmp", dir=str(self.calls.parent))
        try:
            with os.fdopen(fd, "wb") as handle:
                for entry in entries:
                    handle.write((json.dumps(entry, sort_keys=True) + "\n").encode("utf-8"))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, self.calls)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise

    def load(self):
        if not self.path.exists():
            if self.calls.exists():
                raise JudgeFailure("the spend ledger %s is missing while %s exists; fix or restore it"
                                   % (self.path, self.calls))
            return {"schema_version": 2, "total_usd": 0.0, "baseline_usd": 0.0, "calls": 0, "switch": None,
                    "switches_by_key": {}, "spend_by_key": {}, "pending": None, "pending_commit": None}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"), object_pairs_hook=_no_duplicate_ledger_keys)
            if not isinstance(data, dict):
                raise TypeError("root")
            if isinstance(data.get("calls"), list):  # schema 1 kept every call inline: validate before migrating
                old = data["calls"]
                if not all(isinstance(c, dict) for c in old):
                    raise TypeError("calls")
                total_micros = 0
                by_key_micros = {}
                for c in old:
                    cm = _usd_to_micros(c.get("cost_usd", 0.0), "cost_usd")
                    at = c.get("at")
                    if at is not None and not _valid_utc_ts(at):
                        raise JudgeFailure("the spend ledger %s holds a malformed timestamp" % self.path)
                    if "key" in c:
                        row_key = _validate_key_name(c["key"], "call log key")
                    else:
                        row_key = DEFAULT_KEY
                    if "provider" in c:
                        _validate_provider_name(c["provider"], "call log provider")
                    total_micros += cm
                    by_key_micros[row_key] = by_key_micros.get(row_key, 0) + cm
                old_switch = data.get("switch")
                if old_switch is not None and not isinstance(old_switch, dict):
                    raise TypeError("switch")
                migrated = {"schema_version": 2, "total_usd": _micros_to_usd(total_micros), "baseline_usd": 0.0,
                            "calls": len(old), "switch": old_switch, "switches_by_key": {},
                            "spend_by_key": {k: m for k, m in sorted(by_key_micros.items())},
                            "pending": None, "pending_commit": None}
                _normalize_switches(migrated)
                self._write_calls_atomic(old)
                self.save(migrated)
                data = migrated
            total_micros = _usd_to_micros(data["total_usd"], "total_usd")
            baseline_micros = _usd_to_micros(data.get("baseline_usd", 0.0), "baseline_usd")
            calls = data.get("calls", 0)
            if isinstance(calls, bool) or not isinstance(calls, int) or calls < 0:
                raise TypeError("calls")
            data["total_usd"] = _micros_to_usd(total_micros)
            data["baseline_usd"] = _micros_to_usd(baseline_micros)
            data["calls"] = calls
            data.setdefault("switch", None)
            data.setdefault("pending", None)
            data.setdefault("pending_commit", None)
            for key in ("switch", "pending", "pending_commit"):
                if data[key] is not None and not isinstance(data[key], dict):
                    raise TypeError(key)
            if data["pending"] is not None and "key" in data["pending"]:
                _validate_key_name(data["pending"]["key"], "pending key")
            if data["pending"] is not None and "provider" in data["pending"]:
                _validate_provider_name(data["pending"]["provider"], "pending provider")
            if "spend_by_key" in data:
                sbk = _validate_spend_by_key(data["spend_by_key"])
                data["spend_by_key"] = {k: m for k, m in sorted(sbk.items())}
            _normalize_switches(data)
            return data
        except JudgeFailure:
            raise
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            raise JudgeFailure("the spend ledger %s is unreadable; fix or move it" % self.path)

    def _append_raw(self, raw):
        try:
            self.calls.parent.mkdir(parents=True, exist_ok=True)
            with open(self.calls, "ab") as handle:
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as exc:
            raise JudgeFailure("could not append to %s: %s" % (self.calls, type(exc).__name__))

    def _scan_calls_text(self, raw_text, data, day_utc):
        expected_total_micros = _usd_to_micros(data["total_usd"], "total_usd")
        stored_by_key = _validate_spend_by_key(data["spend_by_key"]) if "spend_by_key" in data else None
        if raw_text and not raw_text.endswith("\n"):
            raise JudgeFailure("the call log %s is missing its trailing newline; fix or restore it" % self.calls)
        lines = raw_text.splitlines()
        total_micros = 0
        daily_micros = 0
        by_key_micros = {}
        count = 0
        for line in lines:
            if not line.strip():
                raise JudgeFailure("the call log %s holds a blank or corrupt line; fix or restore it" % self.calls)
            try:
                row = json.loads(line, parse_constant=_no_constant, parse_float=_finite,
                                 object_pairs_hook=_no_duplicate_ledger_keys)
            except ValueError:
                raise JudgeFailure("the call log %s holds invalid JSON; fix or restore it" % self.calls)
            if not isinstance(row, dict):
                raise JudgeFailure("the call log %s holds a non-object row; fix or restore it" % self.calls)
            cost_micros = _usd_to_micros(row.get("cost_usd", 0.0), "cost_usd")
            if "key" in row:
                row_key = _validate_key_name(row["key"], "call log key")
            else:
                row_key = DEFAULT_KEY
            if "provider" in row:
                _validate_provider_name(row["provider"], "call log provider")
            total_micros += cost_micros
            by_key_micros[row_key] = by_key_micros.get(row_key, 0) + cost_micros
            count += 1
            at = row.get("at")
            if at is not None:
                if not _valid_utc_ts(at):
                    raise JudgeFailure("the call log %s holds a malformed timestamp; fix or restore it" % self.calls)
                if at[:10] == day_utc:
                    daily_micros += cost_micros
        if count != data["calls"]:
            raise JudgeFailure("the spend ledger %s and call log %s disagree on call count; fix or restore them"
                               % (self.path, self.calls))
        if total_micros != expected_total_micros:
            raise JudgeFailure("the spend ledger %s and call log %s disagree on total spend; fix or restore them"
                               % (self.path, self.calls))
        if stored_by_key is not None:
            nz_stored = {k: m for k, m in stored_by_key.items() if m > 0}
            nz_derived = {k: m for k, m in by_key_micros.items() if m > 0}
            if nz_stored != nz_derived:
                raise JudgeFailure("the spend ledger %s and call log %s disagree on per-key spend; fix or restore them"
                                   % (self.path, self.calls))
        return daily_micros, by_key_micros

    def _finish_pending_commit(self, data):
        pc = data.get("pending_commit")
        if pc is None:
            return
        entry = pc.get("entry")
        offset = pc.get("offset")
        if not isinstance(entry, dict) or isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise JudgeFailure("the spend ledger %s holds a malformed pending_commit" % self.path)
        _usd_to_micros(entry.get("cost_usd", 0.0), "pending_commit cost_usd")
        if entry.get("at") is not None and not _valid_utc_ts(entry["at"]):
            raise JudgeFailure("the spend ledger %s holds a malformed pending_commit timestamp" % self.path)
        if "key" in entry:
            _validate_key_name(entry["key"], "pending_commit key")
        if "provider" in entry:
            _validate_provider_name(entry["provider"], "pending_commit provider")
        expected_raw = (json.dumps(entry, sort_keys=True) + "\n").encode("utf-8")
        try:
            existing = self.calls.read_bytes() if self.calls.exists() else b""
        except OSError:
            raise JudgeFailure("the call log %s is unreadable; fix or move it" % self.calls)
        if len(existing) < offset:
            raise JudgeFailure("the call log %s is shorter than expected; fix or restore it" % self.calls)
        tail = existing[offset:]
        if tail != b"" and not (len(tail) < len(expected_raw) and expected_raw.startswith(tail)) and tail != expected_raw:
            raise JudgeFailure("the call log %s has unexpected trailing bytes; fix or restore it" % self.calls)
        try:
            prospective_text = (existing[:offset] + expected_raw).decode("utf-8")
        except UnicodeDecodeError:
            raise JudgeFailure("the call log %s is unreadable; fix or move it" % self.calls)
        self._scan_calls_text(prospective_text, data, _now()[:10])
        if tail == b"":
            self._append_raw(expected_raw)
        elif len(tail) < len(expected_raw) and expected_raw.startswith(tail):
            try:
                self.calls.parent.mkdir(parents=True, exist_ok=True)
                with open(self.calls, "r+b") as handle:
                    handle.truncate(offset)
                    handle.seek(offset)
                    handle.write(expected_raw)
                    handle.flush()
                    os.fsync(handle.fileno())
            except OSError as exc:
                raise JudgeFailure("could not repair %s: %s" % (self.calls, type(exc).__name__))
        data["pending_commit"] = None
        self.save(data)

    def verify_and_daily_spend(self, data, day_utc):
        """Finish any interrupted commit, verify summary/log/per-key consistency, and return `day_utc` spend in micro-dollars."""
        self._finish_pending_commit(data)
        expected_total_micros = _usd_to_micros(data["total_usd"], "total_usd")
        stored_by_key = _validate_spend_by_key(data["spend_by_key"]) if "spend_by_key" in data else None
        if not self.calls.exists():
            if data["calls"] == 0 and expected_total_micros == 0:
                if stored_by_key is not None and any(m > 0 for m in stored_by_key.values()):
                    raise JudgeFailure("the spend ledger %s and call log %s disagree on per-key spend; fix or restore them"
                                       % (self.path, self.calls))
                self.last_spend_by_key = {}
                self._verified_snapshot = (data["calls"], expected_total_micros)
                return 0
            raise JudgeFailure("the call log %s is missing for a non-empty ledger; fix or restore it" % self.calls)
        try:
            raw_text = self.calls.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            raise JudgeFailure("the call log %s is unreadable; fix or move it" % self.calls)
        daily_micros, by_key_micros = self._scan_calls_text(raw_text, data, day_utc)
        self.last_spend_by_key = {k: m for k, m in sorted(by_key_micros.items())}
        self._verified_snapshot = (data["calls"], expected_total_micros)
        return daily_micros

    def record(self, data, entry, clear_pending=False):
        """Count one call in `data` and log it crash-safely via `pending_commit`."""
        self._finish_pending_commit(data)
        entry_key = _validate_key_name(entry["key"], "entry key") if "key" in entry else DEFAULT_KEY
        cost_micros = _usd_to_micros(entry.get("cost_usd", 0.0), "cost_usd")
        cur_total_micros = _usd_to_micros(data["total_usd"], "total_usd")
        if "spend_by_key" not in data:
            if self._verified_snapshot != (data["calls"], cur_total_micros):
                self.verify_and_daily_spend(data, _now()[:10])
            by_key_micros = dict(self.last_spend_by_key)
        else:
            by_key_micros = _validate_spend_by_key(data["spend_by_key"])
        by_key_micros[entry_key] = by_key_micros.get(entry_key, 0) + cost_micros
        new_total_micros = cur_total_micros + cost_micros
        raw = (json.dumps(entry, sort_keys=True) + "\n").encode("utf-8")
        try:
            offset = self.calls.stat().st_size if self.calls.exists() else 0
        except OSError as exc:
            raise JudgeFailure("could not stat %s: %s" % (self.calls, type(exc).__name__))
        data["total_usd"] = _micros_to_usd(new_total_micros)
        data["spend_by_key"] = {k: m for k, m in sorted(by_key_micros.items())}
        data["calls"] += 1
        if clear_pending:
            data["pending"] = None
        data["pending_commit"] = {"entry": entry, "offset": offset}
        self.save(data)
        self._append_raw(raw)
        data["pending_commit"] = None
        self.save(data)
        self.last_spend_by_key = dict(data["spend_by_key"])
        self._verified_snapshot = (data["calls"], new_total_micros)

    def save(self, data):
        try:
            _write_json(self.path, data)
        except OSError as exc:
            raise JudgeFailure("could not write %s: %s" % (self.path, type(exc).__name__))

    def entries(self):
        if not self.calls.exists():
            return []
        return [json.loads(line) for line in self.calls.read_text(encoding="utf-8").splitlines() if line.strip()]


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def cache_path(home, key):
    return Path(home) / ".conclave" / "mechanics-cache" / ("%s.json" % key)


def read_cache_entry(home, key, schema):
    path = cache_path(home, key)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or "answer" not in payload:
            return None, None
        answer = payload["answer"]
    except FileNotFoundError:
        return None, None
    except (OSError, ValueError, KeyError, TypeError):
        return None, None  # a damaged cache entry is a miss; the fresh answer overwrites it
    if validate(answer, schema):
        return None, None
    return answer, payload


def read_cache(home, key, schema):
    answer, _meta = read_cache_entry(home, key, schema)
    return answer


def repository_name(req, cwd=None):
    if req.get("repository"):
        return req["repository"]
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=10,
                             cwd=cwd, creationflags=_NO_WINDOW)
        if out.returncode == 0 and out.stdout.strip():
            return Path(out.stdout.strip()).name
    except (OSError, subprocess.TimeoutExpired):
        pass  # not in a git checkout, or no git: the folder's own name serves
    return Path(cwd or os.getcwd()).name


# ---- one call ----------------------------------------------------------------------------------------------

def run(use, request_text, home=None, environ=None, client_factory=None, claude_command=None, cwd=None,
        provider_factories=None):
    """Answer one request. Return (exit code, stdout text, stderr lines)."""
    home = Path(home) if home is not None else Path.home()
    environ = dict(os.environ if environ is None else environ)
    try:
        req = parse_request(use, request_text)
    except BadRequest as exc:
        return EXIT_BAD_REQUEST, "", ["judge: bad request: %s" % exc]
    key = cache_key(req)
    repository = repository_name(req, cwd)
    try:
        # One caller per question at a time: a second asker of the same question waits, then reads the cache,
        # so the question is never paid for twice.
        # One lock per question (an empty file beside its cache entry), held as long as one answer can take.
        q_wait = max(CLI_TIMEOUT + 3 * API_TIMEOUT + 60,
                     (len(req["providers"]) if "providers" in req else 1) * int(API_TIMEOUT) + 60)
        with locked(Path(home) / ".conclave" / "mechanics-locks" / ("%s.lock" % key), wait=q_wait):
            if "providers" in req:
                return _answer_providers(req, key, repository, home, client_factory, provider_factories)
            return _answer(req, key, repository, home, environ, client_factory, claude_command)
    except JudgeFailure as exc:
        return EXIT_FAILED, "", ["judge: %s" % exc]


def _record_cache_hit(ledger, req, entry, cached, provider=DEFAULT_PROVIDER, model=None, served_by=None,
                      emit_meta=False):
    hit_model = model or req["model"]
    hit_served = served_by or hit_model
    with locked(ledger.lock):
        data = ledger.load()
        recorded_at = _now()
        ledger.verify_and_daily_spend(data, recorded_at[:10])
        ledger.record(data, dict(entry, backend="cache", provider=provider, model=hit_model,
                                 served_by=hit_served, tokens={}, cost_usd=0.0, at=recorded_at, ok=True))
    err = ["judge: served by %s/%s (cache)" % (provider, hit_served)] if emit_meta else []
    return EXIT_OK, json.dumps(cached, sort_keys=True) + chr(10), err


def _factory_for(provider, client_factory, provider_factories):
    if provider_factories and provider in provider_factories:
        return provider_factories[provider]
    if provider == "anthropic":
        return client_factory or default_client
    if provider == "openai":
        return default_openai_client
    if provider == "google":
        return default_google_client
    raise PreDispatchFailure("unsupported provider")


def _call_provider(provider, req, model, client):
    if provider == "anthropic":
        return call_api(req, client, model=model, allow_server_fallback=False)
    if provider == "openai":
        return call_openai_api(req, model, client)
    if provider == "google":
        return call_google_api(req, model, client)
    raise PreDispatchFailure("unsupported provider")


def _answer_providers(req, key, repository, home, client_factory, provider_factories):
    folder = secretfile.secrets_dir(home)
    ledger = Ledger(home)
    key_name = req["key"]
    entry = {"use": req["use"], "repository": repository, "cache_key": key, "key": key_name}
    api_keys = {}
    for route in req["providers"]:
        prov = route["provider"]
        if prov not in api_keys:
            try:
                api_keys[prov] = read_provider_key(folder, prov, key_name)
            except secretfile.SecretError as exc:
                # A looser, symlinked, or unreadable folder or key file is refused on every route, cache included.
                return EXIT_FAILED, "", ["judge: refused: %s" % exc]

    def _hit_from_cache():
        cached, meta = read_cache_entry(home, key, req["schema"])
        if cached is None:
            return None
        c_prov = meta.get("provider") if isinstance(meta.get("provider"), str) and meta.get("provider") in PROVIDERS else req["providers"][0]["provider"]
        c_model = meta.get("model") if isinstance(meta.get("model"), str) else req["providers"][0]["model"]
        c_served = meta.get("served_by") if isinstance(meta.get("served_by"), str) else c_model
        return _record_cache_hit(ledger, req, entry, cached, provider=c_prov, model=c_model,
                                 served_by=c_served, emit_meta=True)

    hit = _hit_from_cache()
    if hit is not None:
        return hit

    with locked(ledger.dispatch_lock, wait=DISPATCH_LOCK_WAIT):
        hit = _hit_from_cache()
        if hit is not None:
            return hit

        notes = []

        def _check_admission_state(data, admit_at):
            if data.get("pending") is not None:
                pend = data["pending"]
                return EXIT_FAILED, "", [
                    "judge: previous paid call (%s at %s) did not finish recording; inspect spend and run "
                    "judge.py --reset-pending --cost-usd <amount> or --zero-cost"
                    % (pend.get("use", "?"), pend.get("at", "?"))]
            today_micros = ledger.verify_and_daily_spend(data, admit_at[:10])
            if today_micros >= DAILY_SPEND_CAP_MICROS:
                return EXIT_FAILED, "", [
                    "judge: daily spend cap reached ($%.2f / $%.2f UTC); try again tomorrow UTC"
                    % (_micros_to_usd(today_micros), DAILY_SPEND_CAP_USD)]
            global_switch = data["switch"] if (data["switch"] or {}).get("kind") == "spend" else None
            spent_micros = (_usd_to_micros(data["total_usd"], "total_usd")
                            - _usd_to_micros(data["baseline_usd"], "baseline_usd"))
            if global_switch is None and spent_micros >= _usd_to_micros(SPEND_SWITCH_USD, "switch_at_usd"):
                global_switch = {"at": admit_at, "reported": False, "kind": "spend",
                                 "reason": "recorded spend $%.2f reached $%.0f"
                                 % (_micros_to_usd(spent_micros), SPEND_SWITCH_USD)}
                data["switch"] = global_switch
                _sync_legacy_switch(data)
                ledger.save(data)
            if global_switch is not None:
                return EXIT_FAILED, "", [
                    "judge: lifetime spend switch ($%.0f) is active; run judge.py --reset-switch after topping up"
                    % SPEND_SWITCH_USD]
            return None

        # One upfront integrity + cap + switch check so missing-key skips never rescan the call log.
        with locked(ledger.lock):
            data = ledger.load()
            admit_at = _now()
            blocked = _check_admission_state(data, admit_at)
            if blocked is not None:
                return blocked
            anthropic_credit_switched = (data["switches_by_key"].get(key_name) or {}).get("kind") == "credit"

        needs_recheck = False
        for route in req["providers"]:
            prov, model = route["provider"], route["model"]
            if prov == "anthropic" and anthropic_credit_switched:
                notes.append("%s/%s: credit switch active for %s" % (prov, model, key_name))
                continue
            api_key = api_keys[prov]
            if api_key is None:
                key_file, key_var = PROVIDER_KEY_MAP[prov][key_name]
                notes.append("%s/%s: %s is missing or holds no %s" % (prov, model, key_file, key_var))
                continue
            with locked(ledger.lock):
                data = ledger.load()
                admit_at = _now()
                if needs_recheck:
                    blocked = _check_admission_state(data, admit_at)
                    if blocked is not None:
                        return blocked
                data["pending"] = {"id": uuid.uuid4().hex[:12], "at": admit_at, "use": req["use"],
                                   "repository": repository, "provider": prov, "model": model, "key": key_name}
                ledger.save(data)
            needs_recheck = True

            answer, record, failure, keep_pending, credit_out = None, None, None, False, False
            client = None
            try:
                client = _factory_for(prov, client_factory, provider_factories)(api_key)
            except JudgeFailure as exc:
                failure = str(exc.args[0])
            if client is not None:
                try:
                    answer, record = _call_provider(prov, req, model, client)
                except CreditExhausted as exc:
                    failure = str(exc.args[0])
                    credit_out = True
                except PreDispatchFailure as exc:
                    failure = str(exc.args[0])
                except JudgeFailure as exc:
                    failure = str(exc.args[0])
                    record = exc.args[1] if len(exc.args) > 1 else None
                    if record is None:
                        keep_pending = True

            with locked(ledger.lock):
                data = ledger.load()
                ledger._finish_pending_commit(data)
                recorded_at = _now()
                if credit_out and prov == "anthropic":
                    if key_name not in data["switches_by_key"]:
                        data["switches_by_key"][key_name] = {"at": recorded_at, "reported": False, "kind": "credit",
                                                             "reason": failure}
                        _sync_legacy_switch(data)
                    anthropic_credit_switched = True
                if record is not None:
                    ledger.record(data, dict(record, **entry, at=recorded_at, ok=answer is not None),
                                  clear_pending=True)
                else:
                    if keep_pending:
                        if isinstance(data.get("pending"), dict):
                            data["pending"]["reason"] = failure
                    else:
                        data["pending"] = None
                    ledger.save(data)

            if answer is not None:
                served_by = (record or {}).get("served_by") or model
                _write_json(cache_path(home, key), {"answer": answer, "at": recorded_at, "use": req["use"],
                                                    "provider": prov, "model": model, "served_by": served_by})
                return EXIT_OK, json.dumps(answer, sort_keys=True) + chr(10), [
                    "judge: served by %s/%s (api)" % (prov, served_by)]
            if keep_pending:
                return EXIT_FAILED, "", ["judge: %s/%s: %s" % (prov, model, failure)]
            notes.append("%s/%s: %s" % (prov, model, failure))

        return EXIT_FAILED, "", ["judge: all providers failed: %s" % "; ".join(notes)]


def _answer(req, key, repository, home, environ, client_factory, claude_command):
    folder = secretfile.secrets_dir(home)
    ledger = Ledger(home)
    key_name = req["key"]
    key_file, key_var = KEY_MAP[key_name]
    entry = {"use": req["use"], "repository": repository, "cache_key": key, "key": key_name}
    try:
        api_key = read_api_key(folder, key_name)
    except secretfile.SecretError as exc:
        # A looser, symlinked, or unreadable folder or key file is refused on every route, the cache included.
        return EXIT_FAILED, "", ["judge: refused: %s" % exc]
    cached = read_cache(home, key, req["schema"])
    if cached is not None:
        return _record_cache_hit(ledger, req, entry, cached)

    with locked(ledger.dispatch_lock, wait=DISPATCH_LOCK_WAIT):
        cached = read_cache(home, key, req["schema"])
        if cached is not None:
            return _record_cache_hit(ledger, req, entry, cached)

        notes = []
        with locked(ledger.lock):
            data = ledger.load()
            admit_at = _now()
            today_micros = ledger.verify_and_daily_spend(data, admit_at[:10])
            if data.get("pending") is not None:
                pend = data["pending"]
                return EXIT_FAILED, "", [
                    "judge: previous paid call (%s at %s) did not finish recording; inspect spend and run "
                    "judge.py --reset-pending --cost-usd <amount> or --zero-cost"
                    % (pend.get("use", "?"), pend.get("at", "?"))]
            if today_micros >= DAILY_SPEND_CAP_MICROS:
                return EXIT_FAILED, "", [
                    "judge: daily spend cap reached ($%.2f / $%.2f UTC); try again tomorrow UTC"
                    % (_micros_to_usd(today_micros), DAILY_SPEND_CAP_USD)]
            global_switch = data["switch"] if (data["switch"] or {}).get("kind") == "spend" else None
            switches_by_key = data["switches_by_key"]
            key_switch = switches_by_key.get(key_name)
            if (key_switch or {}).get("kind") == "no-key" and api_key:
                switches_by_key.pop(key_name, None)  # the key is back: the API answers again
                key_switch = None
            spent_micros = (_usd_to_micros(data["total_usd"], "total_usd")
                            - _usd_to_micros(data["baseline_usd"], "baseline_usd"))
            if global_switch is None and spent_micros >= _usd_to_micros(SPEND_SWITCH_USD, "switch_at_usd"):
                global_switch = {"at": admit_at, "reported": False, "kind": "spend",
                                 "reason": "recorded spend $%.2f reached $%.0f"
                                 % (_micros_to_usd(spent_micros), SPEND_SWITCH_USD)}
                data["switch"] = global_switch
            elif global_switch is None and key_switch is None and api_key is None:
                key_switch = {"at": admit_at, "reported": False, "kind": "no-key",
                              "reason": "%s is missing or holds no %s" % (key_file, key_var)}
                switches_by_key[key_name] = key_switch
            _sync_legacy_switch(data)
            data["pending"] = {"id": uuid.uuid4().hex[:12], "at": admit_at, "use": req["use"],
                               "repository": repository, "provider": DEFAULT_PROVIDER, "model": req["model"],
                               "key": key_name}
            ledger.save(data)
            switched = (global_switch is not None) or (key_switch is not None)

        answer, record, failure, keep_pending = None, None, None, False
        if not switched:
            client = None
            try:
                client = (client_factory or default_client)(api_key)
            except JudgeFailure as exc:
                failure = str(exc.args[0])
            if client is not None:
                try:
                    answer, record = call_api(req, client)
                except CreditExhausted as exc:
                    switched = True
                    notes.append(str(exc))
                except PreDispatchFailure as exc:
                    failure = str(exc.args[0])
                except JudgeFailure as exc:
                    failure = str(exc.args[0])
                    record = exc.args[1] if len(exc.args) > 1 else None
                    if record is None:
                        keep_pending = True
        if switched and answer is None and failure is None:
            env, cmd = None, None
            try:
                env = fallback_env(environ, folder)
                cmd = claude_command or default_claude()
            except JudgeFailure as exc:
                failure = "subscription fallback failed: %s" % exc.args[0]
            if env is not None and cmd is not None:
                try:
                    answer, record = call_claude_cli(req, cmd, env)
                except PreDispatchFailure as exc:
                    failure = "subscription fallback failed: %s" % exc.args[0]
                except JudgeFailure as exc:
                    failure = "subscription fallback failed: %s" % exc.args[0]
                    record = exc.args[1] if len(exc.args) > 1 else None
                    if record is None:
                        keep_pending = True

        report_switch = None
        with locked(ledger.lock):
            data = ledger.load()
            ledger._finish_pending_commit(data)
            recorded_at = _now()
            global_switch = data["switch"] if (data["switch"] or {}).get("kind") == "spend" else None
            switches_by_key = data["switches_by_key"]
            key_switch = switches_by_key.get(key_name)
            if switched and global_switch is None and key_switch is None:
                key_switch = {"at": recorded_at, "reported": False, "kind": "credit",
                              "reason": notes[0] if notes else "switched"}
                switches_by_key[key_name] = key_switch
            active_sw = global_switch or key_switch
            if (answer is not None and (record or {}).get("backend") == "subscription"
                    and active_sw is not None and not active_sw.get("reported")):  # only a fallback answer
                active_sw["reported"] = True
                report_switch = active_sw["reason"]
            _sync_legacy_switch(data)
            if record is not None:
                ledger.record(data, dict(record, **entry, at=recorded_at, ok=answer is not None), clear_pending=True)
            else:
                if keep_pending:
                    if isinstance(data.get("pending"), dict):
                        data["pending"]["reason"] = failure
                else:
                    data["pending"] = None
                ledger.save(data)

        if answer is None:
            lines = ["judge: %s" % failure]
            if switched:
                lines.insert(0, "judge: on the subscription fallback (claude -p)")
            return EXIT_FAILED, "", lines
        _write_json(cache_path(home, key), {"answer": answer, "at": recorded_at, "use": req["use"],
                                            "provider": DEFAULT_PROVIDER, "model": req["model"]})
        if report_switch:
            return EXIT_SWITCHED, json.dumps(answer, sort_keys=True) + chr(10), [
                "judge: switched to the subscription fallback (claude -p): %s" % report_switch]
        return EXIT_OK, json.dumps(answer, sort_keys=True) + chr(10), []


def status(home=None):
    ledger = Ledger(Path(home) if home is not None else Path.home())
    with locked(ledger.lock):  # load() may migrate a schema 1 ledger or finish pending_commit
        data = ledger.load()
        today = _now()[:10]
        today_micros = ledger.verify_and_daily_spend(data, today)
    return {"total_usd": data["total_usd"], "since_reset_usd": round(data["total_usd"] - data["baseline_usd"], 6),
            "switch_at_usd": SPEND_SWITCH_USD, "daily_utc_date": today,
            "daily_spend_usd": _micros_to_usd(today_micros), "daily_cap_usd": DAILY_SPEND_CAP_USD,
            "spend_by_key": ledger.last_spend_by_key, "calls": data["calls"], "switch": data["switch"],
            "switches_by_key": data["switches_by_key"], "pending": data.get("pending")}


def reset_switch(home=None):
    """Return to the API after a top-up: clear global and per-key switches and count spend toward $180 from now."""
    ledger = Ledger(Path(home) if home is not None else Path.home())
    with locked(ledger.lock):
        data = ledger.load()
        today = _now()[:10]
        ledger.verify_and_daily_spend(data, today)  # validate before mutating
        data["switch"] = None
        data["switches_by_key"] = {}
        data["baseline_usd"] = data["total_usd"]
        ledger.save(data)
    return status(home)


def reset_pending(home=None, cost_usd=None, zero_cost=False, at=None):
    """Resolve a stuck `pending` call marker after an operator checks provider billing."""
    if zero_cost and cost_usd is not None:
        raise BadRequest("pass either --cost-usd or --zero-cost, not both")
    if not zero_cost and cost_usd is None:
        raise BadRequest("pass --cost-usd <amount> or --zero-cost to resolve a pending call")
    if at is not None and not _valid_utc_ts(at):
        raise BadRequest("--at must be a valid UTC timestamp YYYY-MM-DDTHH:MM:SSZ")
    cost_micros = None
    if cost_usd is not None:
        if isinstance(cost_usd, bool) or not isinstance(cost_usd, (int, float)) or not math.isfinite(cost_usd) or cost_usd < 0:
            raise BadRequest("--cost-usd must be a non-negative finite number")
        cost_micros = round(cost_usd * 1_000_000)
    ledger = Ledger(Path(home) if home is not None else Path.home())
    with locked(ledger.dispatch_lock, wait=DISPATCH_LOCK_WAIT):
        with locked(ledger.lock):
            data = ledger.load()
            now_ts = _now()
            ledger.verify_and_daily_spend(data, now_ts[:10])
            pending = data.get("pending")
            if pending is not None:
                pend_key = _validate_key_name(pending.get("key", DEFAULT_KEY), "pending key")
                pend_provider = _validate_provider_name(pending.get("provider", DEFAULT_PROVIDER), "pending provider")
                if zero_cost:
                    data["pending"] = None
                    ledger.save(data)
                else:
                    rec_at = at or pending.get("at") or now_ts
                    if not _valid_utc_ts(rec_at):
                        rec_at = now_ts
                    entry = {
                        "backend": "recovery",
                        "provider": pend_provider,
                        "model": pending.get("model") or DEFAULT_MODEL,
                        "served_by": pending.get("model") or DEFAULT_MODEL,
                        "tokens": {},
                        "cost_usd": _micros_to_usd(cost_micros),
                        "use": pending.get("use") or "unknown",
                        "repository": pending.get("repository") or "unknown",
                        "cache_key": pending.get("id") or "recovery",
                        "key": pend_key,
                        "at": rec_at,
                        "ok": False,
                    }
                    ledger.record(data, entry, clear_pending=True)
    return status(home)


def _terminated(signum, _frame):
    raise SystemExit(128 + signum)  # unwinds through call_claude_cli, which kills its child's group


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("use", nargs="?", help="the calling use, e.g. spiral-detector")
    parser.add_argument("--status", action="store_true", help="print the recorded spend and the switch state")
    parser.add_argument("--reset-switch", action="store_true",
                        help="after topping up: clear the switch and count spend toward $180 from now")
    parser.add_argument("--reset-pending", action="store_true",
                        help="resolve a stuck pending call after verifying provider billing")
    parser.add_argument("--cost-usd", type=float, default=None,
                        help="confirmed USD charge to record with --reset-pending")
    parser.add_argument("--zero-cost", action="store_true",
                        help="confirm the pending call was not billed with --reset-pending")
    parser.add_argument("--at", type=str, default=None,
                        help="UTC timestamp YYYY-MM-DDTHH:MM:SSZ for --reset-pending --cost-usd")
    args = parser.parse_args(argv)
    if not IS_WINDOWS:
        signal.signal(signal.SIGTERM, _terminated)
    if args.status or args.reset_switch or args.reset_pending:
        try:
            if args.reset_pending:
                result = reset_pending(cost_usd=args.cost_usd, zero_cost=args.zero_cost, at=args.at)
            elif args.reset_switch:
                result = reset_switch()
            else:
                result = status()
            print(json.dumps(result, indent=2))
        except BadRequest as exc:
            print("judge: bad request: %s" % exc, file=sys.stderr)
            return EXIT_BAD_REQUEST
        except JudgeFailure as exc:
            print("judge: %s" % exc, file=sys.stderr)
            return EXIT_FAILED
        return EXIT_OK
    if not args.use:
        parser.error("name the use, or pass --status")
    code, out, err = run(args.use, sys.stdin.buffer.read().decode("utf-8", "replace"))
    sys.stdout.write(out)
    for line in err:
        print(line, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
