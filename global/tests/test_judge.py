"""Tests for global/mechanics/judge.py with a fake API client and a fake claude CLI. No network, no real key."""
import importlib.util
import json
import os
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from types import SimpleNamespace

GLOBAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GLOBAL / "secrets"))
import secretfile


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


judge = _load("judge", GLOBAL / "mechanics" / "judge.py")

KEY = "sk-ant-test-mechanics-0123456789"
OAUTH = "sk-ant-oat-test-subscription-0123"
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["repeats", "reason"],
          "properties": {"repeats": {"type": "boolean"}, "reason": {"type": "string", "maxLength": 200}}}
FAKE_CLAUDE = textwrap.dedent("""
    import json, os, sys
    prompt = sys.stdin.read()
    with open(os.environ["FAKE_CLAUDE_LOG"], "a", encoding="utf-8") as log:
        log.write(json.dumps({"argv": sys.argv[1:], "env": sorted(os.environ), "prompt": prompt,
                              "oauth": os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"),
                              "config_dir": os.environ.get("CLAUDE_CONFIG_DIR"), "cwd": os.getcwd()}) + "\\n")
    if os.environ.get("FAKE_CLAUDE_HANG"):
        import subprocess, time
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
        with open(os.environ["FAKE_CLAUDE_HANG"], "w") as handle:
            handle.write(str(child.pid))
        time.sleep(120)
    if os.environ.get("FAKE_CLAUDE_SHAPE"):
        print(os.environ["FAKE_CLAUDE_SHAPE"])
        sys.exit(0)
    if os.environ.get("FAKE_CLAUDE_FAIL"):
        print(json.dumps({"is_error": True, "result": "Not logged in; your request was: " + prompt}))
        sys.exit(1)
    print(json.dumps({"is_error": False, "structured_output": {"repeats": True, "reason": "from the CLI"},
                      "usage": {"input_tokens": 10, "output_tokens": 5}}))
""")


def _alive(pid):
    if os.name == "nt":
        import subprocess
        out = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH"], capture_output=True, text=True)
        return str(pid) in out.stdout
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:
        with open("/proc/%d/stat" % pid) as handle:
            return handle.read().split(")")[-1].split()[0] != "Z"  # a zombie is dead, awaiting its reaper
    except OSError:
        return False


def request(question="Does finding B repeat finding A's class?", **extra):
    body = {"use": "spiral-detector", "question": question,
            "evidence": [{"source": "review.md:10-12", "text": "A: rollback kills a pane"}], "schema": SCHEMA}
    body.update(extra)
    return json.dumps(body)


def response(answer_text, stop_reason="end_turn", input_tokens=1000, output_tokens=500, iterations=None):
    usage = SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens, cache_creation_input_tokens=0,
                            cache_read_input_tokens=0, iterations=iterations)
    return SimpleNamespace(stop_reason=stop_reason, stop_details=SimpleNamespace(category="cyber"),
                           model="claude-opus-5-5", usage=usage, _request_id="req_test",
                           content=[SimpleNamespace(type="thinking", thinking=""),
                                    SimpleNamespace(type="text", text=answer_text)])


class FakeClient:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class CreditError(Exception):
    status_code = 400

    def __init__(self):
        super().__init__("Your credit balance is too low to access the Anthropic API.")


class JudgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "home"
        self.folder = secretfile.make_private_dir(secretfile.secrets_dir(self.home))
        secretfile.write_private_file(self.folder / judge.KEY_FILE, "# test\n%s=%s\n" % (judge.KEY_VAR, KEY))
        self.log = Path(self.tmp.name) / "claude.log"
        fake = Path(self.tmp.name) / "fake_claude.py"
        fake.write_text(FAKE_CLAUDE, encoding="utf-8")
        self.claude = [sys.executable, str(fake)]
        self.environ = dict(os.environ, FAKE_CLAUDE_LOG=str(self.log), ANTHROPIC_API_KEY="must-not-reach-cli",
                            ANTHROPIC_API_KEY_MECHANICS=KEY, CLAUDE_CODE_OAUTH_TOKEN=OAUTH)
        self.keys_seen = []
        self.client = None

    def factory(self, outcomes):
        self.client = FakeClient(outcomes)

        def make(api_key):
            self.keys_seen.append(api_key)
            return self.client
        return make

    def call(self, body=None, outcomes=(), factory=None):
        return judge.run("spiral-detector", body or request(), home=self.home, environ=self.environ,
                         client_factory=factory or self.factory(outcomes), claude_command=self.claude,
                         cwd=self.tmp.name)

    def ledger(self):
        state = json.loads((self.home / ".conclave" / "mechanics-spend.json").read_text(encoding="utf-8"))
        return dict(state, calls=judge.Ledger(self.home).entries())

    def ledger_text(self):
        folder = self.home / ".conclave"
        return "".join(p.read_text(encoding="utf-8") for p in (folder / "mechanics-spend.json",
                                                               folder / "mechanics-calls.jsonl") if p.exists())

    def cli_runs(self):
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    # ---- the API path ----

    def test_valid_answer_is_returned_costed_and_the_request_is_shaped_as_the_plan_says(self):
        code, out, err = self.call(outcomes=[response('{"repeats": false, "reason": "new code"}')])
        self.assertEqual((code, err), (0, []))
        self.assertEqual(json.loads(out), {"repeats": False, "reason": "new code"})
        self.assertEqual(self.keys_seen, [KEY])
        sent = self.client.calls[0]
        self.assertEqual(sent["model"], "claude-opus-5-5")
        self.assertEqual(sent["output_config"]["effort"], "medium")
        self.assertEqual(sent["thinking"], {"type": "adaptive"})
        self.assertEqual((sent["betas"], sent["fallbacks"]), (["server-side-fallback-2026-07-01"], "default"))
        sent_schema = sent["output_config"]["format"]["schema"]
        self.assertNotIn("maxLength", json.dumps(sent_schema))
        self.assertEqual(sent_schema["properties"]["reason"]["description"], "Must be at most 200 characters.")
        self.assertIn("rollback kills a pane", sent["messages"][0]["content"])
        calls = self.ledger()["calls"]
        self.assertEqual(len(calls), 1)
        self.assertAlmostEqual(calls[0]["cost_usd"], 1000 * 4 / 1e6 + 500 * 20 / 1e6)
        self.assertEqual((calls[0]["use"], calls[0]["tokens"]["output_tokens"]), ("spiral-detector", 500))
        self.assertTrue(calls[0]["repository"])
        self.assertNotIn(KEY, self.ledger_text())
        self.assertEqual(self.cli_runs(), [])

    def test_fallback_iterations_are_costed_per_attempt(self):
        iterations = [SimpleNamespace(type="message", model="claude-opus-5-5", input_tokens=1000, output_tokens=0,
                                      cache_creation_input_tokens=0, cache_read_input_tokens=0),
                      SimpleNamespace(type="fallback_message", model="claude-opus-5", input_tokens=1000,
                                      output_tokens=100, cache_creation_input_tokens=0, cache_read_input_tokens=0)]
        code, _, _ = self.call(outcomes=[response('{"repeats": true, "reason": "x"}', iterations=iterations)])
        self.assertEqual(code, 0)
        self.assertAlmostEqual(self.ledger()["calls"][0]["cost_usd"], 0.004 + 0.005 + 100 * 25 / 1e6)

    def test_an_answer_that_breaks_the_schema_is_a_failure_and_is_not_cached(self):
        bad = [response('{"repeats": "yes"}'), response('{"repeats": true, "reason": "' + "x" * 201 + '"}'),
               response("not json")]
        for outcome in bad:
            code, out, err = self.call(outcomes=[outcome])
            self.assertEqual((code, out), (1, ""), err)
            self.assertIn("judge:", err[0])
        self.assertEqual(len(self.ledger()["calls"]), 3)  # failed calls still cost money and are recorded
        self.assertFalse((self.home / ".conclave" / "mechanics-cache").exists())

    def test_refusal_and_early_stop_are_failures(self):
        for outcome, words in ((response("", stop_reason="refusal"), "declined (cyber)"),
                               (response('{"repeats"', stop_reason="max_tokens"), "stopped early")):
            code, out, err = self.call(outcomes=[outcome])
            self.assertEqual((code, out), (1, ""))
            self.assertIn(words, err[0])

    def test_an_api_error_is_a_failure_without_switching(self):
        code, _, err = self.call(outcomes=[RuntimeError("connection reset")])
        self.assertEqual(code, 1)
        self.assertIn("RuntimeError", err[0])
        self.assertIsNone(self.ledger()["switch"])
        self.assertEqual(self.cli_runs(), [])

    def test_the_same_question_is_never_paid_for_twice(self):
        factory = self.factory([response('{"repeats": true, "reason": "same class"}')])
        first = self.call(factory=factory)
        second = self.call(factory=factory)
        self.assertEqual(first, second)
        self.assertEqual(len(self.client.calls), 1)
        self.assertEqual([c["backend"] for c in self.ledger()["calls"]], ["api", "cache"])
        third = self.call(body=request(question="Another question?"),
                          outcomes=[response('{"repeats": false, "reason": "new"}')])
        self.assertEqual(json.loads(third[1])["repeats"], False)

    # ---- requests ----

    def test_bad_requests_exit_2(self):
        loose = dict(SCHEMA, additionalProperties=True)
        cases = {"not json": "{",
                 "whole file": request(evidence=[{"source": "a.py", "text": "x" * 8001}]),
                 "loose schema": request(schema=loose),
                 "unknown keyword": request(schema=dict(SCHEMA, patternProperties={})),
                 "use mismatch": request(use="other-use"),
                 "unknown key": request(extra=1),
                 "evidence shape": request(evidence=["just a string"])}
        for label, body in cases.items():
            code, out, err = self.call(body=body, outcomes=[])
            self.assertEqual(code, 2, label)
            self.assertIn("bad request", err[0], label)
        self.assertEqual(self.keys_seen, [])

    def test_validate_handles_the_supported_keywords(self):
        schema = {"type": "object", "additionalProperties": False, "required": ["kind", "items"],
                  "properties": {"kind": {"enum": ["a", "b"]},
                                 "items": {"type": "array", "maxItems": 2, "items": {"anyOf": [
                                     {"type": "integer", "minimum": 0}, {"type": "null"}]}}}}
        judge.check_schema(schema)
        self.assertEqual(judge.validate({"kind": "a", "items": [1, None]}, schema), [])
        self.assertTrue(judge.validate({"kind": "c", "items": []}, schema))
        self.assertTrue(judge.validate({"kind": "a", "items": [1, 2, 3]}, schema))
        self.assertTrue(judge.validate({"kind": "a", "items": [-1]}, schema))
        self.assertTrue(judge.validate({"kind": "a", "items": [True]}, schema))
        self.assertTrue(judge.validate({"kind": "a"}, schema))

    # ---- permissions ----

    def _loosen(self, path):
        if os.name == "nt":
            import subprocess
            subprocess.run(["icacls", str(path), "/grant", "*S-1-5-32-545:(R)"], check=True, capture_output=True)
        else:
            os.chmod(path, 0o755 if path.is_dir() else 0o644)

    def test_a_looser_key_file_is_refused(self):
        self._loosen(self.folder / judge.KEY_FILE)
        code, out, err = self.call(outcomes=[])
        self.assertEqual((code, out), (1, ""))
        self.assertIn("refused", err[0])
        self.assertEqual(self.keys_seen, [])

    def test_a_looser_folder_is_refused(self):
        self._loosen(self.folder)
        code, _, err = self.call(outcomes=[])
        self.assertEqual(code, 1)
        self.assertIn("refused", err[0])
        self.assertEqual(self.keys_seen, [])

    # ---- the subscription fallback ----

    def assert_cli_env_clean(self, run, *outputs):
        self.assertNotIn("ANTHROPIC_API_KEY", run["env"])
        self.assertNotIn("ANTHROPIC_API_KEY_MECHANICS", run["env"])
        self.assertEqual(run["oauth"], OAUTH)
        self.assertNotIn(KEY, json.dumps(run["argv"]))
        self.assertNotIn(OAUTH, json.dumps(run["argv"]))
        for text in outputs + (self.ledger_text(),):
            self.assertNotIn(OAUTH, text)
            self.assertNotIn(KEY, text)
        self.assertTrue(run["config_dir"])
        for flag in ("-p", "--tools", "--setting-sources", "--strict-mcp-config", "--json-schema"):
            self.assertIn(flag, run["argv"])
        argv = run["argv"]
        self.assertEqual((argv[argv.index("--model") + 1], argv[argv.index("--effort") + 1]), ("opus", "medium"))
        self.assertEqual(argv[argv.index("--tools") + 1], "")
        self.assertIn("rollback kills a pane", run["prompt"])

    def test_180_dollars_of_spend_switches_to_the_subscription_and_reports_it_once(self):
        ledger = {"schema_version": 1, "switch": None, "calls": [{"cost_usd": 180.0, "use": "x"}]}
        path = self.home / ".conclave" / "mechanics-spend.json"
        path.write_text(json.dumps(ledger), encoding="utf-8")
        code, out, err = self.call(outcomes=[])
        self.assertEqual(code, 3)
        self.assertEqual(json.loads(out)["reason"], "from the CLI")
        self.assertIn("switched to the subscription fallback", err[0])
        self.assertIn("$180", err[0])
        self.assertEqual(self.keys_seen, [])
        self.assert_cli_env_clean(self.cli_runs()[0], out, "\n".join(err))
        self.assertEqual(self.ledger()["calls"][-1]["backend"], "subscription")
        code, _, err = self.call(body=request(question="Next question?"), outcomes=[])
        self.assertEqual((code, err), (0, []))
        self.assertEqual(self.keys_seen, [])
        self.assertTrue(self.ledger()["switch"]["reported"])

    def test_a_credit_exhausted_error_switches_with_both_key_variables_absent(self):
        for error in (CreditError(), type("PaymentRequiredError", (Exception,), {"status_code": 402})("402")):
            with self.subTest(error=type(error).__name__):
                self.setUp()
                code, out, err = self.call(outcomes=[error])
                self.assertEqual(code, 3, err)
                self.assertIn("out of credit", err[0])
                runs = self.cli_runs()
                self.assertEqual(len(runs), 1)
                self.assert_cli_env_clean(runs[0])
                self.assertIsNotNone(self.ledger()["switch"])
                code, _, _ = self.call(body=request(question="After the switch?"), outcomes=[])
                self.assertEqual(code, 0)
                self.assertEqual(len(self.keys_seen), 1)  # the API is not tried again
                self.assertEqual(len(self.cli_runs()), 2)

    def test_a_missing_or_empty_key_file_switches_until_the_key_is_back(self):
        for content in (None, "# placeholder\n%s=\n" % judge.KEY_VAR):
            with self.subTest(content=content):
                self.setUp()
                if content is None:
                    (self.folder / judge.KEY_FILE).unlink()
                else:
                    secretfile.write_private_file(self.folder / judge.KEY_FILE, content)
                code, out, err = self.call(outcomes=[])
                self.assertEqual(code, 3, err)
                self.assertIn("missing or holds no", err[0])
                self.assertEqual(self.keys_seen, [])
                self.assert_cli_env_clean(self.cli_runs()[0], out, "\n".join(err))
                secretfile.write_private_file(self.folder / judge.KEY_FILE, "%s=%s\n" % (judge.KEY_VAR, KEY))
                code, _, err = self.call(body=request(question="Key restored?"),
                                         outcomes=[response('{"repeats": false, "reason": "api"}')])
                self.assertEqual((code, err), (0, []))
                self.assertEqual(self.keys_seen, [KEY])
                self.assertIsNone(self.ledger()["switch"])
                self.assertEqual([c["backend"] for c in self.ledger()["calls"]], ["subscription", "api"])

    def test_a_cache_hit_is_recorded_as_the_cache_route(self):
        factory = self.factory([response('{"repeats": true, "reason": "same"}')])
        self.call(factory=factory)
        self.call(factory=factory)
        self.assertEqual([c["backend"] for c in self.ledger()["calls"]], ["api", "cache"])
        self.assertEqual(self.ledger()["calls"][1]["cost_usd"], 0.0)

    def test_the_fallback_timeout_kills_the_whole_process_group(self):
        pid_file = Path(self.tmp.name) / "grandchild.pid"
        self.environ["FAKE_CLAUDE_HANG"] = str(pid_file)
        saved = judge.CLI_TIMEOUT
        judge.CLI_TIMEOUT = 3
        self.addCleanup(setattr, judge, "CLI_TIMEOUT", saved)
        import time
        started = time.monotonic()
        code, out, err = self.call(outcomes=[CreditError()])
        self.assertLess(time.monotonic() - started, 30, "the call waited for a grandchild that should be dead")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("timed out", err[-1])
        pid = int(pid_file.read_text())
        for _ in range(50):
            if not _alive(pid):
                break
            import time
            time.sleep(0.1)
        self.assertFalse(_alive(pid), "the fallback's grandchild outlived the timeout")

    def test_reset_switch_returns_to_the_api_after_a_spend_switch(self):
        path = self.home / ".conclave" / "mechanics-spend.json"
        path.write_text(json.dumps({"schema_version": 1, "switch": None, "calls": [{"cost_usd": 180.0}]}),
                        encoding="utf-8")
        self.assertEqual(self.call(outcomes=[])[0], 3)
        state = judge.reset_switch(self.home)
        self.assertEqual((state["switch"], state["since_reset_usd"]), (None, 0.0))
        code, _, err = self.call(body=request(question="After the top-up?"),
                                 outcomes=[response('{"repeats": false, "reason": "api"}')])
        self.assertEqual((code, err, self.keys_seen), (0, [], [KEY]))
        self.assertEqual(self.ledger()["calls"][0]["cost_usd"], 180.0)  # schema 1 history kept in the log

    def test_a_looser_key_file_is_refused_even_on_the_subscription(self):
        path = self.home / ".conclave" / "mechanics-spend.json"
        path.write_text(json.dumps({"schema_version": 1, "switch": None, "calls": [{"cost_usd": 180.0}]}),
                        encoding="utf-8")
        self._loosen(self.folder / judge.KEY_FILE)
        code, _, err = self.call(outcomes=[])
        self.assertEqual(code, 1)
        self.assertIn("refused", err[0])
        self.assertEqual(self.cli_runs(), [])

    def test_a_looser_folder_with_no_key_file_is_refused_not_switched(self):
        (self.folder / judge.KEY_FILE).unlink()
        self._loosen(self.folder)
        code, _, err = self.call(outcomes=[])
        self.assertEqual(code, 1)
        self.assertIn("refused", err[0])
        self.assertEqual(self.cli_runs(), [])

    def test_json_equality_and_refused_format(self):
        self.assertTrue(judge.validate(True, {"enum": [1]}))
        self.assertTrue(judge.validate(0, {"const": False}))
        self.assertEqual(judge.validate(1, {"enum": [1]}), [])
        code, _, err = self.call(body=request(schema=dict(SCHEMA, properties=dict(
            SCHEMA["properties"], reason={"type": "string", "format": "date"}))), outcomes=[])
        self.assertEqual(code, 2)
        self.assertIn("format", err[0])

    def test_a_cache_hit_is_refused_when_the_secrets_turned_loose(self):
        factory = self.factory([response('{"repeats": true, "reason": "cached"}')])
        self.assertEqual(self.call(factory=factory)[0], 0)
        self._loosen(self.folder)
        code, out, err = self.call(factory=factory)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("refused", err[0])

    def test_answers_that_are_not_strict_json_or_echo_keys_fail_quietly(self):
        number = {"type": "object", "additionalProperties": False, "required": ["n"],
                  "properties": {"n": {"type": "number", "maximum": 1}}}
        with self.assertRaises(judge.JudgeFailure):
            judge.parse_answer('{"n": NaN}', number)
        with self.assertRaises(judge.JudgeFailure) as caught:
            judge.parse_answer('{"n": 0, "MARKER-SECRET-123": 1}', number)
        self.assertNotIn("MARKER-SECRET-123", str(caught.exception))

    def test_a_malformed_type_list_is_a_bad_request(self):
        for schema in (dict(SCHEMA, properties=dict(SCHEMA["properties"], reason={"type": [{}]})),
                       dict(SCHEMA, required=[[]]),
                       dict(SCHEMA, properties=dict(SCHEMA["properties"], reason={"type": "string",
                                                                                 "maxLength": "200"}))):
            code, _, err = self.call(body=request(schema=schema), outcomes=[])
            self.assertEqual(code, 2, schema)
            self.assertIn("bad request", err[0])

    def test_bad_requests_never_echo_the_callers_values_and_labels_count(self):
        code, _, err = self.call(body=json.dumps({"use": "REDACTION_CANARY"}), outcomes=[])
        self.assertEqual(code, 2)
        self.assertNotIn("REDACTION_CANARY", " ".join(err))
        code, _, err = self.call(body=json.dumps({"SYNTHETIC_MARKER": 1}), outcomes=[])
        self.assertEqual(code, 2)
        self.assertNotIn("SYNTHETIC_MARKER", " ".join(err))
        code, _, err = self.call(body=request(schema=dict(SCHEMA, allOf=[{"required": 1}])), outcomes=[])
        self.assertEqual(code, 2)
        code, _, err = self.call(body=request(evidence=[{"source": "x" * 201, "text": ""}]), outcomes=[])
        self.assertEqual(code, 2)
        code, _, err = self.call(body=request(evidence=[{"source": "s" * 200, "text": "t" * 7800}] * 8),
                                 outcomes=[])
        self.assertEqual(code, 2)
        self.assertIn("over the", err[0])

    def test_text_that_is_not_utf8_is_a_bad_request(self):
        body = json.dumps({"use": "spiral-detector", "question": chr(0xD800), "evidence": [], "schema": SCHEMA})
        code, _, err = self.call(body=body, outcomes=[])
        self.assertEqual(code, 2)
        self.assertIn("surrogate", err[0])

    def test_json_integers_and_length_limits(self):
        self.assertEqual(judge.validate(1.0, {"type": "integer"}), [])
        self.assertTrue(judge.validate(1.5, {"type": "integer"}))
        for bad in ({"type": "string", "minLength": -1}, {"type": "string", "maxLength": 1.5},
                    {"type": "array", "maxItems": -2}):
            with self.assertRaises(judge.BadRequest):
                judge.check_schema(bad)

    def test_an_overflowing_number_fails_the_answer(self):
        number = {"type": "object", "additionalProperties": False, "required": ["n"],
                  "properties": {"n": {"type": "number"}}}
        with self.assertRaises(judge.JudgeFailure):
            judge.parse_answer('{"n": 1e400}', number)

    def test_a_key_file_holding_a_second_secret_is_refused(self):
        secretfile.write_private_file(self.folder / judge.KEY_FILE,
                                      "%s=%s" % (judge.KEY_VAR, KEY) + chr(10) + "OTHER=x" + chr(10))
        code, out, err = self.call(outcomes=[])
        self.assertEqual((code, out), (1, ""))
        self.assertIn("one file holds one secret", err[0])
        self.assertEqual((self.keys_seen, self.cli_runs()), ([], []))

    def test_an_api_answer_never_takes_the_subscription_notice(self):
        home = self.home

        def concurrent_switch(**kwargs):
            ledger = judge.Ledger(home)  # another question switches while this API call runs
            with judge.locked(ledger.lock):
                data = ledger.load()
                data["switch"] = {"at": "now", "reported": False, "kind": "credit", "reason": "credit"}
                ledger.save(data)
            return response('{"repeats": true, "reason": "api"}')
        client = FakeClient([])
        client.beta.messages.create = concurrent_switch
        code, _, err = self.call(factory=lambda key: client)
        self.assertEqual((code, err), (0, []))
        self.assertFalse(self.ledger()["switch"]["reported"])
        code, _, err = self.call(body=request(question="Now on the fallback?"), outcomes=[])
        self.assertEqual(code, 3, err)

    def test_two_callers_of_the_same_question_pay_once(self):
        import threading
        import time
        gate = threading.Event()

        class Slow(FakeClient):
            def _create(inner, **kwargs):
                gate.set()
                time.sleep(0.5)
                return FakeClient._create(inner, **kwargs)

        client = Slow([response('{"repeats": true, "reason": "once"}')])
        results = []

        def ask():
            results.append(judge.run("spiral-detector", request(), home=self.home, environ=self.environ,
                                     client_factory=lambda key: client, claude_command=self.claude,
                                     cwd=self.tmp.name))
        threads = [threading.Thread(target=ask) for _ in range(2)]
        threads[0].start()
        gate.wait(10)
        threads[1].start()
        for thread in threads:
            thread.join(30)
        self.assertEqual([r[0] for r in results], [0, 0])
        self.assertEqual(len(client.calls), 1)
        self.assertEqual(sorted(c["backend"] for c in self.ledger()["calls"]), ["api", "cache"])

    def test_a_malformed_or_failed_fallback_result_is_a_failure_without_its_text(self):
        for shape in ("null", "[1, 2]"):
            with self.subTest(shape=shape):
                self.setUp()
                self.environ["FAKE_CLAUDE_SHAPE"] = shape
                code, out, err = self.call(outcomes=[CreditError()])
                self.assertEqual((code, out), (1, ""))
                self.assertIn("not an object", err[-1])
        self.setUp()
        self.environ["FAKE_CLAUDE_FAIL"] = "1"
        code, _, err = self.call(outcomes=[CreditError()])
        self.assertEqual(code, 1)
        self.assertNotIn("rollback kills a pane", " ".join(err))
        self.assertNotIn("Not logged in", " ".join(err))

    def test_the_fallback_reads_the_oauth_token_file_when_the_environment_lacks_it(self):
        del self.environ["CLAUDE_CODE_OAUTH_TOKEN"]
        secretfile.write_private_file(self.folder / judge.OAUTH_FILE, "%s=%s\n" % (judge.OAUTH_VAR, OAUTH))
        code, _, err = self.call(outcomes=[CreditError()])
        self.assertEqual(code, 3, err)
        self.assert_cli_env_clean(self.cli_runs()[0])

    def test_a_failed_fallback_returns_the_failure_and_reports_the_switch_later(self):
        self.environ["FAKE_CLAUDE_FAIL"] = "1"
        code, out, err = self.call(outcomes=[CreditError()])
        self.assertEqual((code, out), (1, ""))
        self.assertIn("subscription fallback failed", err[-1])
        self.assertFalse(self.ledger()["switch"]["reported"])
        del self.environ["FAKE_CLAUDE_FAIL"]
        code, _, err = self.call(outcomes=[])
        self.assertEqual(code, 3, err)

    def test_the_fallback_without_a_token_fails(self):
        del self.environ["CLAUDE_CODE_OAUTH_TOKEN"]
        code, _, err = self.call(outcomes=[CreditError()])
        self.assertEqual(code, 1)
        self.assertIn("no Claude Code token", err[-1])
        self.assertEqual(self.cli_runs(), [])


if __name__ == "__main__":
    unittest.main()
