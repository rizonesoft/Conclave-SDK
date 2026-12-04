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

    # ---- daily $8 spend cap, concurrency, crash recovery and consistency ----

    def _seed_ledger(self, rows, switch=None, baseline_usd=0.0, pending=None, pending_commit=None):
        folder = self.home / ".conclave"
        folder.mkdir(parents=True, exist_ok=True)
        total_micros = sum(round(r.get("cost_usd", 0.0) * 1_000_000) for r in rows)
        state = {
            "schema_version": 2,
            "total_usd": round(total_micros / 1_000_000, 6),
            "baseline_usd": baseline_usd,
            "calls": len(rows),
            "switch": switch,
            "pending": pending,
            "pending_commit": pending_commit,
        }
        (folder / "mechanics-spend.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        if rows:
            (folder / "mechanics-calls.jsonl").write_text(
                "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows), encoding="utf-8"
            )
        else:
            (folder / "mechanics-calls.jsonl").unlink(missing_ok=True)

    def test_daily_cap_six_decimal_sum_across_uses_repos_cache_hit_rollover_and_reset_switch(self):
        import unittest.mock
        day1 = ["2026-12-03T10:00:00Z"]
        with unittest.mock.patch.object(judge, "_now", side_effect=lambda: day1[0]):
            # Prime one cached answer first (cost $0.014).
            cached_req = request(question="Cached before cap?")
            c0, out0, err0 = self.call(body=cached_req, outcomes=[response('{"repeats": true, "reason": "cached"}')])
            self.assertEqual((c0, err0), (0, []))
            # Seed three 6-decimal rows across uses and repositories whose float sum is 7.999999999999999.
            self._seed_ledger([
                {"at": "2026-12-03T01:00:00Z", "backend": "api", "cost_usd": 7.97, "use": "use-a", "repository": "repo-a"},
                {"at": "2026-12-03T02:00:00Z", "backend": "api", "cost_usd": 0.02, "use": "use-b", "repository": "repo-b"},
                {"at": "2026-12-03T03:00:00Z", "backend": "api", "cost_usd": 0.01, "use": "use-c", "repository": "repo-c"},
            ])
            st = judge.status(self.home)
            self.assertEqual(st["daily_utc_date"], "2026-12-03")
            self.assertEqual(st["daily_spend_usd"], 8.0)
            self.assertEqual(st["daily_cap_usd"], 8.0)
            self.assertEqual(st["total_usd"], 8.0)
            self.assertIsNone(st["pending"])

            # Uncached paid call on day 1 is refused with exit 1 and zero API or CLI calls.
            self.keys_seen.clear()
            code, out, err = self.call(body=request(question="Blocked at $8?"), outcomes=[])
            self.assertEqual((code, out), (1, ""))
            self.assertIn("daily spend cap", err[0])
            self.assertEqual(self.keys_seen, [])
            self.assertEqual(self.cli_runs(), [])
            self.assertIsNone(self.ledger()["switch"])

            # Cached hit on day 1 still succeeds while capped.
            code, out, err = self.call(body=cached_req, outcomes=[])
            self.assertEqual((code, err), (0, []))
            self.assertEqual(json.loads(out), json.loads(out0))
            self.assertEqual(self.keys_seen, [])

            # Same-day reset_switch preserves daily spend and refusal.
            st_reset = judge.reset_switch(self.home)
            self.assertEqual(st_reset["daily_spend_usd"], 8.0)
            code, _, err = self.call(body=request(question="Still blocked after reset_switch?"), outcomes=[])
            self.assertEqual(code, 1)
            self.assertIn("daily spend cap", err[0])
            self.assertEqual(self.keys_seen, [])

            # Next UTC day: daily spend resets to 0.0 and a new paid call succeeds.
            day1[0] = "2026-12-04T00:00:01Z"
            st_next = judge.status(self.home)
            self.assertEqual((st_next["daily_utc_date"], st_next["daily_spend_usd"]), ("2026-12-04", 0.0))
            code, out, err = self.call(body=request(question="Allowed tomorrow?"),
                                       outcomes=[response('{"repeats": false, "reason": "next day"}')])
            self.assertEqual((code, err), (0, []))
            self.assertEqual(len(self.keys_seen), 1)

    def test_default_client_disables_retries_and_lost_response_keeps_pending_until_recovery(self):
        import types
        import unittest.mock
        captured = {}

        class FakeAnthropic:
            def __init__(self, **kwargs):
                captured.update(kwargs)

        fake_mod = types.SimpleNamespace(Anthropic=FakeAnthropic)
        with unittest.mock.patch.dict(sys.modules, {"anthropic": fake_mod}):
            judge.default_client("k-test")
        self.assertEqual(captured.get("max_retries"), 0)

        now = ["2026-12-03T12:00:00Z"]
        with unittest.mock.patch.object(judge, "_now", side_effect=lambda: now[0]):
            self._seed_ledger([
                {"at": "2026-12-03T01:00:00Z", "backend": "api", "cost_usd": 7.99, "use": "u1", "repository": "r1"},
            ])
            # Lost provider response (no cost record) leaves pending set.
            code, _, err = self.call(body=request(question="Lost response?"),
                                     outcomes=[RuntimeError("connection reset")])
            self.assertEqual(code, 1)
            self.assertIsNotNone(judge.status(self.home)["pending"])

            # Distinct question refuses with zero provider calls while pending is set.
            self.keys_seen.clear()
            code, _, err = self.call(body=request(question="Second question?"), outcomes=[])
            self.assertEqual(code, 1)
            self.assertIn("--reset-pending", err[0])
            self.assertEqual((self.keys_seen, self.cli_runs()), ([], []))

            # Bare reset_pending without accounting flag refuses with BadRequest (CLI exit 2).
            with self.assertRaises(judge.BadRequest):
                judge.reset_pending(self.home)
            self.assertIsNotNone(judge.status(self.home)["pending"])

            # Confirmed $0.02 charge clears pending and keeps day 1 capped at $8.01.
            st = judge.reset_pending(self.home, cost_usd=0.02)
            self.assertIsNone(st["pending"])
            self.assertEqual(st["daily_spend_usd"], 8.01)
            code, _, err = self.call(body=request(question="Still capped after $0.02 recovery?"), outcomes=[])
            self.assertEqual(code, 1)
            self.assertIn("daily spend cap", err[0])
            self.assertEqual(self.keys_seen, [])

            # On day 2, lost response resolved with --zero-cost allows the next call.
            now[0] = "2026-12-04T09:00:00Z"
            code, _, _ = self.call(body=request(question="Day 2 lost?"), outcomes=[RuntimeError("timeout")])
            self.assertEqual(code, 1)
            self.assertIsNotNone(judge.status(self.home)["pending"])
            st2 = judge.reset_pending(self.home, zero_cost=True)
            self.assertIsNone(st2["pending"])
            self.assertEqual(st2["daily_spend_usd"], 0.0)
            code, _, err = self.call(body=request(question="Day 2 after zero-cost?"),
                                     outcomes=[response('{"repeats": false, "reason": "ok"}')])
            self.assertEqual((code, err), (0, []))

    def test_dispatch_lock_serializes_concurrent_distinct_questions_and_reset_pending_and_windows_wait(self):
        import threading
        import unittest.mock
        now = ["2026-12-03T12:00:00Z"]
        with unittest.mock.patch.object(judge, "_now", side_effect=lambda: now[0]):
            # (a) Room remaining: caller 2 waits on dispatch_lock for caller 1, then succeeds.
            entered = threading.Event()
            release = threading.Event()
            order = []

            def slow_first(**kwargs):
                order.append("first-start")
                entered.set()
                release.wait(10)
                order.append("first-end")
                return response('{"repeats": false, "reason": "first"}', input_tokens=50000, output_tokens=40000)

            def fast_second(**kwargs):
                order.append("second")
                return response('{"repeats": true, "reason": "second"}', input_tokens=1000, output_tokens=500)

            c1 = FakeClient([])
            c1.beta.messages.create = slow_first
            c2 = FakeClient([])
            c2.beta.messages.create = fast_second
            res = {}

            def run_q(slot, q, cl):
                res[slot] = judge.run("spiral-detector", request(question=q), home=self.home, environ=self.environ,
                                      client_factory=lambda key: cl, claude_command=self.claude, cwd=self.tmp.name)

            t1 = threading.Thread(target=run_q, args=("q1", "Distinct A?", c1))
            t2 = threading.Thread(target=run_q, args=("q2", "Distinct B?", c2))
            t1.start()
            self.assertTrue(entered.wait(10))
            t2.start()
            import time
            time.sleep(0.15)
            self.assertEqual(order, ["first-start"])
            release.set()
            t1.join(15)
            t2.join(15)
            self.assertEqual((res["q1"][0], res["q2"][0]), (0, 0))
            self.assertEqual(order, ["first-start", "first-end", "second"])

            # (b) At $7.99: caller 1 charges $0.05 -> caller 2 waits, sees $8.04, exits 1 with zero API/CLI calls.
            self._seed_ledger([
                {"at": "2026-12-03T01:00:00Z", "backend": "api", "cost_usd": 7.99, "use": "u1", "repository": "r1"},
            ])
            entered2 = threading.Event()
            release2 = threading.Event()
            c2_called = []

            def cap_first(**kwargs):
                entered2.set()
                release2.wait(10)
                # 5000 in ($0.02) + 1500 out ($0.03) = $0.05 -> $8.04 total
                return response('{"repeats": false, "reason": "crosses cap"}', input_tokens=5000, output_tokens=1500)

            def cap_second(**kwargs):
                c2_called.append(kwargs)
                return response('{"repeats": false, "reason": "never"}')

            cl_a = FakeClient([])
            cl_a.beta.messages.create = cap_first
            cl_b = FakeClient([])
            cl_b.beta.messages.create = cap_second
            res2 = {}
            ta = threading.Thread(target=lambda: res2.setdefault(
                "a", judge.run("spiral-detector", request(question="Cross cap A?"), home=self.home,
                               environ=self.environ, client_factory=lambda k: cl_a, claude_command=self.claude,
                               cwd=self.tmp.name)))
            tb = threading.Thread(target=lambda: res2.setdefault(
                "b", judge.run("spiral-detector", request(question="Cross cap B?"), home=self.home,
                               environ=self.environ, client_factory=lambda k: cl_b, claude_command=self.claude,
                               cwd=self.tmp.name)))
            ta.start()
            self.assertTrue(entered2.wait(10))
            tb.start()
            time.sleep(0.15)
            release2.set()
            ta.join(15)
            tb.join(15)
            self.assertEqual(res2["a"][0], 0)
            self.assertEqual(res2["b"][0], 1)
            self.assertIn("daily spend cap", res2["b"][2][0])
            self.assertEqual(c2_called, [])
            self.assertEqual(self.cli_runs(), [])

            # (c) reset_pending waits behind a blocked live provider call and does not strip its charge.
            self._seed_ledger([])
            entered3 = threading.Event()
            release3 = threading.Event()
            reset_done = threading.Event()

            def live_call(**kwargs):
                entered3.set()
                release3.wait(10)
                return response('{"repeats": false, "reason": "live"}', input_tokens=2500, output_tokens=500)

            cl_live = FakeClient([])
            cl_live.beta.messages.create = live_call
            live_res = {}
            t_live = threading.Thread(target=lambda: live_res.setdefault(
                "r", judge.run("spiral-detector", request(question="Live call?"), home=self.home,
                               environ=self.environ, client_factory=lambda k: cl_live, claude_command=self.claude,
                               cwd=self.tmp.name)))

            def run_reset():
                judge.reset_pending(self.home, zero_cost=True)
                reset_done.set()

            t_reset = threading.Thread(target=run_reset)
            t_live.start()
            self.assertTrue(entered3.wait(10))
            t_reset.start()
            self.assertFalse(reset_done.wait(0.2))  # blocked on dispatch_lock while live call runs
            release3.set()
            t_live.join(15)
            t_reset.join(15)
            self.assertTrue(reset_done.is_set())
            self.assertEqual(live_res["r"][0], 0)
            self.assertEqual(judge.status(self.home)["calls"], 1)

        # (d) Windows lock wait honors DISPATCH_LOCK_WAIT (> 75s) before timing out.
        if judge.IS_WINDOWS:
            lock_path = self.home / ".conclave" / "wait-test.lock"
            ticks = iter([0.0, 75.0, 200.0, float(judge.DISPATCH_LOCK_WAIT) + 1.0])
            with (
                unittest.mock.patch.object(judge.time, "monotonic", side_effect=lambda: next(ticks)),
                unittest.mock.patch.object(judge.time, "sleep"),
                unittest.mock.patch("msvcrt.locking", side_effect=OSError("locked")),
            ):
                with self.assertRaises(judge.JudgeFailure) as ctx:
                    with judge.locked(lock_path, wait=judge.DISPATCH_LOCK_WAIT):
                        pass
                self.assertIn(str(judge.DISPATCH_LOCK_WAIT), str(ctx.exception))

    def test_ledger_consistency_empty_states_pending_commit_recovery_and_corrupt_pre_mutation(self):
        import unittest.mock
        now = ["2026-12-03T12:00:00Z"]
        folder = self.home / ".conclave"
        spend_path = folder / "mechanics-spend.json"
        calls_path = folder / "mechanics-calls.jsonl"
        with unittest.mock.patch.object(judge, "_now", side_effect=lambda: now[0]):
            # (a) Valid empty states: legacy zero-call summary without JSONL; first-call pending without JSONL.
            self._seed_ledger([])
            self.assertFalse(calls_path.exists())
            self.assertEqual(judge.status(self.home)["daily_spend_usd"], 0.0)
            self._seed_ledger([], pending={"id": "p1", "at": now[0], "use": "u1", "repository": "r1", "model": judge.DEFAULT_MODEL})
            self.assertIsNotNone(judge.status(self.home)["pending"])
            code, _, err = self.call(body=request(question="Blocked by first-call pending?"), outcomes=[])
            self.assertEqual(code, 1)
            self.assertIn("--reset-pending", err[0])

            # (b) Missing summary with existing log -> refused.
            spend_path.unlink()
            calls_path.write_text(json.dumps({"at": now[0], "cost_usd": 1.0}) + "\n", encoding="utf-8")
            with self.assertRaises(judge.JudgeFailure):
                judge.status(self.home)

            # (c) Positive-call summary with missing log -> refused.
            calls_path.unlink()
            spend_path.write_text(json.dumps({"schema_version": 2, "total_usd": 1.0, "baseline_usd": 0.0,
                                              "calls": 1, "switch": None}), encoding="utf-8")
            with self.assertRaises(judge.JudgeFailure):
                judge.status(self.home)

            # (d) Shortened log (missing 1 complete row) -> refused.
            self._seed_ledger([
                {"at": now[0], "backend": "api", "cost_usd": 1.0},
                {"at": now[0], "backend": "api", "cost_usd": 2.0},
            ])
            calls_path.write_text(json.dumps({"at": now[0], "backend": "api", "cost_usd": 1.0}) + "\n", encoding="utf-8")
            with self.assertRaises(judge.JudgeFailure):
                judge.status(self.home)

            # (e) Corrupt JSONL: cache hit and reset_switch both refuse and preserve both files byte-for-byte.
            self._seed_ledger([])
            cached_req = request(question="Cached before corruption?")
            self.assertEqual(self.call(body=cached_req, outcomes=[response('{"repeats": true, "reason": "ok"}')])[0], 0)
            calls_path.write_text("{corrupt-json\n", encoding="utf-8")
            spend_before = spend_path.read_bytes()
            calls_before = calls_path.read_bytes()
            code, _, _ = self.call(body=cached_req, outcomes=[])
            self.assertEqual(code, 1)
            self.assertEqual((spend_path.read_bytes(), calls_path.read_bytes()), (spend_before, calls_before))
            with self.assertRaises(judge.JudgeFailure):
                judge.reset_switch(self.home)
            self.assertEqual((spend_path.read_bytes(), calls_path.read_bytes()), (spend_before, calls_before))

            # (f) pending_commit recovery across all 4 cases: before append, partial prefix, after append, unrelated.
            base_row = {"at": now[0], "backend": "api", "cost_usd": 1.0, "use": "u1"}
            new_row = {"at": now[0], "backend": "api", "cost_usd": 2.5, "use": "u2"}
            base_raw = (json.dumps(base_row, sort_keys=True) + "\n").encode("utf-8")
            new_raw = (json.dumps(new_row, sort_keys=True) + "\n").encode("utf-8")
            for label, tail_bytes in (
                ("before-append", b""),
                ("partial-prefix", new_raw[:15]),
                ("after-full-append", new_raw),
            ):
                with self.subTest(recovery=label):
                    calls_path.write_bytes(base_raw + tail_bytes)
                    spend_path.write_text(json.dumps({
                        "schema_version": 2, "total_usd": 3.5, "baseline_usd": 0.0, "calls": 2,
                        "switch": None, "pending": None,
                        "pending_commit": {"entry": new_row, "offset": len(base_raw)},
                    }), encoding="utf-8")
                    st_a = judge.status(self.home)
                    st_b = judge.status(self.home)  # reopen twice -> idempotent
                    self.assertEqual((st_a["calls"], st_a["total_usd"], st_a["daily_spend_usd"]), (2, 3.5, 3.5))
                    self.assertEqual((st_b["calls"], st_b["total_usd"], st_b["daily_spend_usd"]), (2, 3.5, 3.5))
                    self.assertEqual(len(judge.Ledger(self.home).entries()), 2)

            # Unrelated trailing corruption at offset -> refused and preserved byte-for-byte.
            corrupt_bytes = base_raw + b"NOT_EXPECTED_ROW\n"
            calls_path.write_bytes(corrupt_bytes)
            spend_path.write_text(json.dumps({
                "schema_version": 2, "total_usd": 3.5, "baseline_usd": 0.0, "calls": 2,
                "switch": None, "pending": None,
                "pending_commit": {"entry": new_row, "offset": len(base_raw)},
            }), encoding="utf-8")
            with self.assertRaises(judge.JudgeFailure):
                judge.status(self.home)
            self.assertEqual(calls_path.read_bytes(), corrupt_bytes)

    def test_restart_safe_schema1_migration_and_mid_call_utc_midnight_rollover(self):
        import unittest.mock
        folder = self.home / ".conclave"
        folder.mkdir(parents=True, exist_ok=True)
        old_rows = [
            {"at": "2026-12-03T08:00:00Z", "backend": "api", "cost_usd": 1.25, "use": "u1"},
            {"at": "2026-12-03T09:00:00Z", "backend": "api", "cost_usd": 2.75, "use": "u2"},
        ]
        # Simulate crash after atomic JSONL write before schema-1 spend.json was replaced.
        (folder / "mechanics-spend.json").write_text(json.dumps({
            "schema_version": 1, "switch": None, "calls": old_rows
        }), encoding="utf-8")
        (folder / "mechanics-calls.jsonl").write_text(
            "".join(json.dumps(r, sort_keys=True) + "\n" for r in old_rows), encoding="utf-8"
        )
        now = ["2026-12-03T23:59:59Z"]
        with unittest.mock.patch.object(judge, "_now", side_effect=lambda: now[0]):
            st = judge.status(self.home)
            self.assertEqual((st["calls"], st["total_usd"], st["daily_spend_usd"]), (2, 4.0, 4.0))
            self.assertEqual(len(judge.Ledger(self.home).entries()), 2)

            # Mid-call UTC midnight rollover: admitted on Dec 3, finishes on Dec 4 -> recorded on Dec 4.
            def midnight_call(**kwargs):
                now[0] = "2026-12-04T00:00:02Z"
                return response('{"repeats": false, "reason": "after midnight"}', input_tokens=5000, output_tokens=1500)

            cl = FakeClient([])
            cl.beta.messages.create = midnight_call
            code, _, err = self.call(body=request(question="Crosses midnight?"), factory=lambda k: cl)
            self.assertEqual((code, err), (0, []))
            st_dec4 = judge.status(self.home)
            self.assertEqual(st_dec4["daily_utc_date"], "2026-12-04")
            self.assertEqual(st_dec4["daily_spend_usd"], 0.05)
            now[0] = "2026-12-03T23:59:59Z"
            st_dec3 = judge.status(self.home)
            self.assertEqual(st_dec3["daily_spend_usd"], 4.0)

    def test_round1_fixes_pending_preservation_commit_finish_newline_predispatch_dates_processes_and_io(self):
        import subprocess
        import unittest.mock
        folder = self.home / ".conclave"
        spend_path = folder / "mechanics-spend.json"
        calls_path = folder / "mechanics-calls.jsonl"
        now = ["2026-12-03T12:00:00Z"]
        with unittest.mock.patch.object(judge, "_now", side_effect=lambda: now[0]):
            # 1. Cache hit while pending is set succeeds AND keeps pending intact for the next distinct question.
            cached_req = request(question="Cached while pending?")
            self.assertEqual(self.call(body=cached_req, outcomes=[response('{"repeats": true, "reason": "ok"}')])[0], 0)
            self.assertEqual(self.call(body=request(question="Lost paid?"), outcomes=[RuntimeError("lost")])[0], 1)
            self.assertIsNotNone(judge.status(self.home)["pending"])
            self.keys_seen.clear()
            c_hit, _, err_hit = self.call(body=cached_req, outcomes=[])
            self.assertEqual((c_hit, err_hit), (0, []))
            self.assertIsNotNone(judge.status(self.home)["pending"])
            c_next, _, err_next = self.call(body=request(question="Still blocked after cache hit?"), outcomes=[])
            self.assertEqual(c_next, 1)
            self.assertIn("--reset-pending", err_next[0])
            self.assertEqual(self.keys_seen, [])

            # 2. Interrupted cache pending_commit during an in-flight paid call is finished before paid settlement.
            self._seed_ledger([])
            cache_row = {"at": now[0], "backend": "cache", "cost_usd": 0.0, "model": judge.DEFAULT_MODEL,
                         "ok": True, "repository": "r", "tokens": {}, "use": "u", "cache_key": "k"}

            def inject_interrupted_cache(**kwargs):
                st = json.loads(spend_path.read_text(encoding="utf-8"))
                st["calls"] += 1
                st["pending_commit"] = {"entry": cache_row, "offset": 0}
                spend_path.write_text(json.dumps(st), encoding="utf-8")
                return response('{"repeats": false, "reason": "settled"}', input_tokens=2500, output_tokens=500)

            cl_settle = FakeClient([])
            cl_settle.beta.messages.create = inject_interrupted_cache
            code, _, err = self.call(body=request(question="Finish cache commit?"), factory=lambda k: cl_settle)
            self.assertEqual((code, err), (0, []))
            st_after = judge.status(self.home)
            self.assertEqual(st_after["calls"], 2)
            self.assertEqual(len(judge.Ledger(self.home).entries()), 2)

            # 3. Missing final newline (1-byte truncation) is refused.
            raw_bytes = calls_path.read_bytes()
            self.assertTrue(raw_bytes.endswith(b"\n"))
            calls_path.write_bytes(raw_bytes[:-1])
            with self.assertRaises(judge.JudgeFailure) as ctx_nl:
                judge.status(self.home)
            self.assertIn("trailing newline", str(ctx_nl.exception))

            # 4. Pre-dispatch OSError in call_claude_cli (scratch dir full) returns exit 1 AND clears pending.
            self._seed_ledger([])
            with unittest.mock.patch.object(judge.tempfile, "TemporaryDirectory", side_effect=OSError("disk full")):
                code, _, err = self.call(body=request(question="Disk full fallback?"), outcomes=[CreditError()])
            self.assertEqual(code, 1)
            self.assertIn("scratch dir failed", err[-1])
            self.assertIsNone(judge.status(self.home)["pending"])

            # 5. Impossible calendar date 2026-02-31T12:00:00Z refused in reset_pending and log verification.
            with self.assertRaises(judge.BadRequest):
                judge.reset_pending(self.home, cost_usd=0.01, at="2026-02-31T12:00:00Z")
            self._seed_ledger([{"at": "2026-02-31T12:00:00Z", "backend": "api", "cost_usd": 1.0}])
            with self.assertRaises(judge.JudgeFailure):
                judge.status(self.home)

            # 7. Failed log append returns exit 1 (no traceback) and preserves pending_commit for automatic recovery.
            self._seed_ledger([])
            orig_append = judge.Ledger._append_raw

            def fail_append(self_l, raw):
                raise judge.JudgeFailure("could not append: disk full")

            with unittest.mock.patch.object(judge.Ledger, "_append_raw", fail_append):
                code, _, err = self.call(body=request(question="Disk full append?"),
                                         outcomes=[response('{"repeats": false, "reason": "ok"}',
                                                            input_tokens=5000, output_tokens=1500)])
            self.assertEqual(code, 1)
            self.assertIn("could not append", err[0])
            raw_state = json.loads(spend_path.read_text(encoding="utf-8"))
            self.assertIsNotNone(raw_state["pending_commit"])
            # Next status() auto-recovers the pending_commit cleanly!
            st_rec = judge.status(self.home)
            self.assertEqual((st_rec["calls"], st_rec["daily_spend_usd"]), (1, 0.05))
            self.assertIsNone(json.loads(spend_path.read_text(encoding="utf-8"))["pending_commit"])

        # 6. Real two-process concurrency test (under-cap waiting success AND $7.99 cap-crossing refusal).
        worker = Path(self.tmp.name) / "judge_proc_worker.py"
        worker.write_text(textwrap.dedent("""
            import importlib.util, json, os, sys, time
            from pathlib import Path
            from types import SimpleNamespace
            spec = importlib.util.spec_from_file_location("judge", sys.argv[1])
            judge = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(judge)
            cfg = json.loads(sys.argv[2])
            judge._now = lambda: cfg["now"]
            class ProcClient:
                def __init__(self):
                    self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))
                def _create(self, **kwargs):
                    with open(cfg["calls_log"], "a", encoding="utf-8") as fh:
                        fh.write(cfg["tag"] + "\\n")
                    if cfg.get("signal_file"):
                        Path(cfg["signal_file"]).write_text("entered", encoding="utf-8")
                    if cfg.get("release_file"):
                        deadline = time.monotonic() + 15
                        while not Path(cfg["release_file"]).exists() and time.monotonic() < deadline:
                            time.sleep(0.05)
                    usage = SimpleNamespace(input_tokens=cfg["in_tok"], output_tokens=cfg["out_tok"],
                                            cache_creation_input_tokens=0, cache_read_input_tokens=0, iterations=None)
                    return SimpleNamespace(stop_reason="end_turn", stop_details=None, model="claude-opus-5-5",
                                           usage=usage, _request_id="req_p",
                                           content=[SimpleNamespace(type="text", text='{"repeats": false, "reason": "proc"}')])
            body = json.dumps({"use": "spiral-detector", "question": cfg["question"],
                               "evidence": [{"source": "a.py:1", "text": "x"}],
                               "schema": {"type": "object", "additionalProperties": False,
                                          "required": ["repeats", "reason"],
                                          "properties": {"repeats": {"type": "boolean"}, "reason": {"type": "string"}}}})
            code, out, err = judge.run("spiral-detector", body, home=cfg["home"], environ=os.environ,
                                       client_factory=lambda k: ProcClient(), cwd=cfg["cwd"])
            print(json.dumps({"code": code, "err": err}))
        """), encoding="utf-8")
        no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        judge_path = str(GLOBAL / "mechanics" / "judge.py")

        def run_pair(seed_rows, in_tok, out_tok, prefix):
            self._seed_ledger(seed_rows)
            sig = Path(self.tmp.name) / (prefix + "_sig")
            rel = Path(self.tmp.name) / (prefix + "_rel")
            clog = Path(self.tmp.name) / (prefix + "_calls.log")
            c1 = {"now": "2026-12-03T12:00:00Z", "home": str(self.home), "cwd": self.tmp.name, "tag": "p1",
                  "question": prefix + " Q1?", "in_tok": in_tok, "out_tok": out_tok,
                  "signal_file": str(sig), "release_file": str(rel), "calls_log": str(clog)}
            c2 = {"now": "2026-12-03T12:00:00Z", "home": str(self.home), "cwd": self.tmp.name, "tag": "p2",
                  "question": prefix + " Q2?", "in_tok": 1000, "out_tok": 500, "calls_log": str(clog)}
            p1 = subprocess.Popen([sys.executable, str(worker), judge_path, json.dumps(c1)],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, creationflags=no_win)
            p2 = None
            try:
                import time
                deadline = time.monotonic() + 15
                while not sig.exists() and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertTrue(sig.exists(), "process 1 did not enter provider call")
                p2 = subprocess.Popen([sys.executable, str(worker), judge_path, json.dumps(c2)],
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, creationflags=no_win)
                time.sleep(0.25)
                rel.write_text("go", encoding="utf-8")
                out1, err1 = p1.communicate(timeout=20)
                out2, err2 = p2.communicate(timeout=20)
                self.assertEqual(p1.returncode, 0, err1)
                self.assertEqual(p2.returncode, 0, err2)
                calls = clog.read_text(encoding="utf-8").splitlines() if clog.exists() else []
                return json.loads(out1), json.loads(out2), calls
            finally:
                for proc in (p1, p2):
                    if proc is not None and proc.poll() is None:
                        judge._kill_tree(proc)

        # (6a) Under cap: both processes succeed sequentially (2 provider calls).
        r1, r2, calls_room = run_pair([], 5000, 1500, "room")
        self.assertEqual((r1["code"], r2["code"]), (0, 0))
        self.assertEqual(calls_room, ["p1", "p2"])

        # (6b) At $7.99: p1 charges $0.05 -> p2 waits and exits 1 with zero provider calls (1 provider call total).
        r1c, r2c, calls_cap = run_pair(
            [{"at": "2026-12-03T01:00:00Z", "backend": "api", "cost_usd": 7.99, "use": "u1", "repository": "r1"}],
            5000, 1500, "cap",
        )
        self.assertEqual((r1c["code"], r2c["code"]), (0, 1))
        self.assertIn("daily spend cap", r2c["err"][0])
        self.assertEqual(calls_cap, ["p1"])

    # ---- named API keys, per-key switches and ledger attribution (D06 T06 s2) ----

    def _write_integrator_key(self, value="sk-ant-test-integrator-9876543210"):
        key_file, key_var = judge.KEY_MAP["integrator"]
        secretfile.write_private_file(self.folder / key_file, "%s=%s\n" % (key_var, value))
        return value

    def _ledger_bytes(self):
        folder = self.home / ".conclave"
        return (
            (folder / "mechanics-spend.json").read_bytes() if (folder / "mechanics-spend.json").exists() else None,
            (folder / "mechanics-calls.jsonl").read_bytes() if (folder / "mechanics-calls.jsonl").exists() else None,
        )

    def test_named_key_routing_loads_distinct_credentials_and_attributes_receipts(self):
        int_key = self._write_integrator_key()
        # Integrator request uses integrator secret and attributes spend to integrator.
        code, out, err = self.call(
            body=request(question="Integrator Q1?", key="integrator"),
            outcomes=[response('{"repeats": true, "reason": "int"}', input_tokens=2000, output_tokens=1000)],
        )
        self.assertEqual((code, err), (0, []))
        self.assertEqual(self.keys_seen, [int_key])
        # Explicit mechanics and omitted key both use mechanics secret.
        code, _, err = self.call(
            body=request(question="Mechanics Q1?", key="mechanics"),
            outcomes=[response('{"repeats": false, "reason": "mech1"}', input_tokens=1000, output_tokens=500)],
        )
        self.assertEqual((code, err), (0, []))
        code, _, err = self.call(
            body=request(question="Mechanics Q2?"),
            outcomes=[response('{"repeats": false, "reason": "mech2"}', input_tokens=1000, output_tokens=500)],
        )
        self.assertEqual((code, err), (0, []))
        self.assertEqual(self.keys_seen, [int_key, KEY, KEY])
        # Failed paid API call with usage on integrator charges integrator.
        code, _, err = self.call(
            body=request(question="Integrator refusal?", key="integrator"),
            outcomes=[response("", stop_reason="refusal", input_tokens=1000, output_tokens=250)],
        )
        self.assertEqual(code, 1)
        self.assertIn("declined", err[0])
        led = self.ledger()
        self.assertEqual([c["key"] for c in led["calls"]], ["integrator", "mechanics", "mechanics", "integrator"])
        expected_int = 2000 * 4 + 1000 * 20 + 1000 * 4 + 250 * 20
        expected_mech = 2 * (1000 * 4 + 500 * 20)
        self.assertEqual(led["spend_by_key"], {"integrator": expected_int, "mechanics": expected_mech})
        self.assertEqual(judge.status(self.home)["spend_by_key"], led["spend_by_key"])
        for secret in (KEY, int_key):
            self.assertNotIn(secret, out)
            self.assertNotIn(secret, "\n".join(err))
            self.assertNotIn(secret, self.ledger_text())
            cache_dir = self.home / ".conclave" / "mechanics-cache"
            for cf in cache_dir.glob("*.json"):
                self.assertNotIn(secret, cf.name)
                self.assertNotIn(secret, cf.read_text(encoding="utf-8"))

    def test_invalid_key_values_exit_2_before_disk_read_and_never_echo(self):
        self._loosen(self.folder)  # would exit 1 if disk were read before validating "key"
        bad_values = [
            "../anthropic-mechanics",
            "sk-ant-raw-secret-never-echo-999",
            "",
            "MECHANICS",
            "unknown",
            123,
            None,
            True,
            ["integrator"],
        ]
        for bad in bad_values:
            with self.subTest(bad=bad):
                code, out, err = self.call(body=request(key=bad), outcomes=[])
                self.assertEqual((code, out), (2, ""))
                self.assertIn("bad request", err[0])
                if isinstance(bad, str) and bad:
                    self.assertNotIn(bad, "\n".join(err))
        # Duplicate JSON key member (e.g. {"key":"../bad","key":"mechanics"}) exits 2 without echoing.
        dup_body = '{"use":"spiral-detector","question":"Dup?","evidence":[],"schema":' + json.dumps(SCHEMA) + ',"key":"../bad","key":"mechanics"}'
        code, out, err = self.call(body=dup_body, outcomes=[])
        self.assertEqual((code, out), (2, ""))
        self.assertIn("duplicate JSON key", err[0])
        self.assertNotIn("../bad", err[0])
        self.assertEqual(self.keys_seen, [])
        self.assertEqual(self.cli_runs(), [])

    def test_integrator_secret_file_refusals_and_read_errors_on_cold_and_warm_cache(self):
        from unittest import mock
        int_key = self._write_integrator_key()
        int_path = self.folder / judge.KEY_MAP["integrator"][0]
        # Warm cache with a valid mechanics call on the same question.
        q = "Warm cache refusal question?"
        code, _, _ = self.call(body=request(question=q),
                               outcomes=[response('{"repeats": true, "reason": "cached"}')])
        self.assertEqual(code, 0)
        calls_before = len(self.ledger()["calls"])

        def assert_refused(question):
            code, out, err = self.call(body=request(question=question, key="integrator"), outcomes=[])
            self.assertEqual((code, out), (1, ""))
            self.assertEqual(len(err), 1)
            self.assertIn("refused", err[0])
            self.assertNotIn(int_key, err[0])
            self.assertEqual(self.cli_runs(), [])
            self.assertEqual(len(self.ledger()["calls"]), calls_before)

        # (a) Extra variable in integrator key file.
        secretfile.write_private_file(int_path, "%s=%s\nOTHER=x\n" % (judge.KEY_MAP["integrator"][1], int_key))
        assert_refused("Cold extra var?")
        assert_refused(q)

        # (b) Invalid UTF-8 bytes in integrator key file.
        secretfile.write_private_file(int_path, "placeholder\n")
        int_path.write_bytes(b"\xff\xfe\xfd")
        assert_refused("Cold bad utf8?")
        assert_refused(q)

        # (c) Post-permission OSError (Windows sharing violation).
        self._write_integrator_key(int_key)
        orig_read_text = Path.read_text

        def sharing_violation(p, *a, **kw):
            if p == int_path:
                raise PermissionError("sharing violation")
            return orig_read_text(p, *a, **kw)

        with mock.patch.object(Path, "read_text", sharing_violation):
            assert_refused("Cold sharing violation?")
            assert_refused(q)

        # (d) Loose permissions on integrator key file.
        self._loosen(int_path)
        assert_refused("Cold loose file?")
        assert_refused(q)

        # (e) Dangling symlink on key file AND dangling symlink on secrets directory.
        int_path.unlink()
        missing_target = Path(self.tmp.name) / "missing-target"
        symlink_ok = False
        try:
            os.symlink(str(missing_target), str(int_path))
            symlink_ok = True
        except OSError:
            symlink_ok = False
        if symlink_ok:
            assert_refused("Cold dangling file symlink?")
            assert_refused(q)
            int_path.unlink()
        else:
            orig_lstat = Path.lstat
            orig_is_symlink = Path.is_symlink
            fake_stat = self.folder.lstat()
            with mock.patch.object(Path, "lstat", lambda p: fake_stat if p == int_path else orig_lstat(p)), \
                    mock.patch.object(Path, "is_symlink", lambda p: True if p == int_path else orig_is_symlink(p)):
                assert_refused("Cold dangling file symlink?")
                assert_refused(q)
        # Dangling secrets directory symlink.
        orig_lstat = Path.lstat
        orig_is_symlink = Path.is_symlink
        fake_stat = self.folder.lstat()
        with mock.patch.object(Path, "lstat", lambda p: fake_stat if p == self.folder else orig_lstat(p)), \
                mock.patch.object(Path, "is_symlink", lambda p: True if p == self.folder else orig_is_symlink(p)):
            assert_refused("Cold dangling dir symlink?")
            assert_refused(q)

        # (f) Metadata access denial (PermissionError from Path.lstat) on secrets dir and key file.
        self._write_integrator_key(int_key)
        orig_lstat = Path.lstat

        def deny_lstat(target):
            def _lstat(p):
                if p == target:
                    raise PermissionError("metadata access denied")
                return orig_lstat(p)
            return _lstat

        with mock.patch.object(Path, "lstat", deny_lstat(self.folder)):
            assert_refused("Cold dir lstat denied?")
            assert_refused(q)
        with mock.patch.object(Path, "lstat", deny_lstat(int_path)):
            assert_refused("Cold file lstat denied?")
            assert_refused(q)

    def test_integrator_env_var_stripped_from_subscription_fallback(self):
        int_key = "sk-ant-test-integrator-env-strip-999"
        self.environ["ANTHROPIC_API_KEY_INTEGRATOR"] = int_key
        # No integrator key file -> triggers subscription fallback for integrator.
        code, out, err = self.call(body=request(question="Fallback strip?", key="integrator"), outcomes=[])
        self.assertEqual(code, 3, err)
        self.assertIn("anthropic-integrator.env", err[0])
        self.assertIn("ANTHROPIC_API_KEY_INTEGRATOR", err[0])
        runs = self.cli_runs()
        self.assertEqual(len(runs), 1)
        self.assertNotIn("ANTHROPIC_API_KEY_INTEGRATOR", runs[0]["env"])
        self.assertNotIn("ANTHROPIC_API_KEY_MECHANICS", runs[0]["env"])
        self.assertNotIn("ANTHROPIC_API_KEY", runs[0]["env"])
        for text in (out, "\n".join(err), json.dumps(runs[0]["argv"]), self.ledger_text()):
            self.assertNotIn(int_key, text)

    def test_per_key_switches_isolate_keys_and_upgrade_legacy_switches(self):
        int_key = self._write_integrator_key()
        # (a) Missing integrator key switches only integrator; mechanics stays on API.
        (self.folder / judge.KEY_MAP["integrator"][0]).unlink()
        code, _, err = self.call(body=request(question="Int missing?", key="integrator"), outcomes=[])
        self.assertEqual(code, 3, err)
        self.assertIn("anthropic-integrator.env", err[0])
        code, _, err = self.call(body=request(question="Mech healthy?", key="mechanics"),
                                 outcomes=[response('{"repeats": false, "reason": "ok"}')])
        self.assertEqual((code, err), (0, []))
        self.assertEqual(self.keys_seen, [KEY])
        # Now remove mechanics key too: reports anthropic-mechanics.env independently.
        (self.folder / judge.KEY_FILE).unlink()
        code, _, err = self.call(body=request(question="Mech missing?", key="mechanics"), outcomes=[])
        self.assertEqual(code, 3, err)
        self.assertIn("anthropic-mechanics.env", err[0])
        # Restore integrator key: integrator returns to API while mechanics stays switched.
        self._write_integrator_key(int_key)
        code, _, err = self.call(body=request(question="Int restored?", key="integrator"),
                                 outcomes=[response('{"repeats": true, "reason": "restored"}')])
        self.assertEqual((code, err), (0, []))
        self.assertEqual(self.keys_seen[-1], int_key)
        st = judge.status(self.home)
        self.assertNotIn("integrator", st["switches_by_key"])
        self.assertIn("mechanics", st["switches_by_key"])

        # (b) Credit exhaustion on integrator does not affect healthy mechanics.
        secretfile.write_private_file(self.folder / judge.KEY_FILE, "%s=%s\n" % (judge.KEY_VAR, KEY))
        judge.reset_switch(self.home)
        code, _, err = self.call(body=request(question="Int credit?", key="integrator"), outcomes=[CreditError()])
        self.assertEqual(code, 3, err)
        code, _, err = self.call(body=request(question="Mech still API?", key="mechanics"),
                                 outcomes=[response('{"repeats": false, "reason": "still api"}')])
        self.assertEqual((code, err), (0, []))
        self.assertEqual(self.keys_seen[-1], KEY)

        # (c) Legacy pre-s2 upgrade: global credit/no-key switch maps to mechanics only.
        for kind in ("credit", "no-key"):
            with self.subTest(legacy_kind=kind):
                self.setUp()
                int_key = self._write_integrator_key()
                if kind == "no-key":
                    (self.folder / judge.KEY_FILE).unlink()
                self._seed_ledger([], switch={"at": "2026-12-03T10:00:00Z", "reported": False,
                                              "kind": kind, "reason": "legacy " + kind})
                # Remove switches_by_key to simulate exact pre-s2 file on disk.
                raw = json.loads((self.home / ".conclave" / "mechanics-spend.json").read_text(encoding="utf-8"))
                raw.pop("switches_by_key", None)
                raw.pop("spend_by_key", None)
                (self.home / ".conclave" / "mechanics-spend.json").write_text(json.dumps(raw), encoding="utf-8")
                # First request for integrator uses API!
                code, _, err = self.call(body=request(question="Upgrade int?", key="integrator"),
                                         outcomes=[response('{"repeats": false, "reason": "int api"}')])
                self.assertEqual((code, err), (0, []))
                self.assertEqual(self.keys_seen, [int_key])
                # First request for mechanics uses subscription and reports exit 3 once.
                code, _, err = self.call(body=request(question="Upgrade mech?", key="mechanics"), outcomes=[])
                self.assertEqual(code, 3, err)
                self.assertIn("legacy " + kind, err[0])
                # Read back after restart: reported=True in switches_by_key["mechanics"].
                st = judge.status(self.home)
                self.assertTrue(st["switches_by_key"]["mechanics"]["reported"])
                self.assertNotIn("integrator", st["switches_by_key"])

        # (d) Global $180 spend switch routes BOTH keys to subscription.
        self.setUp()
        self._write_integrator_key()
        self._seed_ledger([{"at": "2026-12-01T01:00:00Z", "backend": "api", "cost_usd": 180.0,
                            "use": "u", "repository": "r", "key": "mechanics"}])
        code, _, err = self.call(body=request(question="Spend switch int?", key="integrator"), outcomes=[])
        self.assertEqual(code, 3, err)
        self.assertIn("$180", err[0])
        code, _, err = self.call(body=request(question="Spend switch mech?", key="mechanics"), outcomes=[])
        self.assertEqual((code, err), (0, []))
        self.assertEqual(self.keys_seen, [])

    def test_cross_key_cache_reuse_records_selected_key_at_zero_cost(self):
        self._write_integrator_key()
        q = "Shared cache question?"
        code, out1, err = self.call(
            body=request(question=q, key="mechanics"),
            outcomes=[response('{"repeats": true, "reason": "paid by mech"}', input_tokens=1000, output_tokens=500)],
        )
        self.assertEqual((code, err), (0, []))
        code, out2, err = self.call(body=request(question=q, key="integrator"), outcomes=[])
        self.assertEqual((code, err), (0, []))
        self.assertEqual(out1, out2)
        led = self.ledger()
        self.assertEqual([(c["backend"], c["key"], c["cost_usd"]) for c in led["calls"]],
                         [("api", "mechanics", 0.014), ("cache", "integrator", 0.0)])
        self.assertEqual(led["spend_by_key"], {"integrator": 0, "mechanics": 14000})

    def test_interrupted_integrator_admission_and_reset_pending_key_validation(self):
        import subprocess
        self._write_integrator_key()
        # Real interrupted integrator admission (provider raises without a usage record).
        code, _, _ = self.call(body=request(question="Lost int?", key="integrator"),
                               outcomes=[RuntimeError("connection dropped")])
        self.assertEqual(code, 1)
        self.assertEqual(judge.status(self.home)["pending"]["key"], "integrator")
        env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        judge_py = str(GLOBAL / "mechanics" / "judge.py")
        proc = subprocess.run([sys.executable, judge_py, "--reset-pending", "--cost-usd", "0.07"],
                              capture_output=True, text=True, env=env, timeout=30, creationflags=no_win)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        st = json.loads(proc.stdout)
        self.assertIsNone(st["pending"])
        self.assertEqual(st["spend_by_key"], {"integrator": 70000})
        self.assertEqual(self.ledger()["calls"][-1]["key"], "integrator")

        # Legacy keyless pending record (absent "key") recovers as mechanics.
        self.setUp()
        self._seed_ledger([], pending={"id": "leg1", "at": "2026-12-03T10:00:00Z", "use": "u", "repository": "r"})
        st = judge.reset_pending(self.home, cost_usd=0.03)
        self.assertEqual(st["spend_by_key"], {"mechanics": 30000})
        self.assertEqual(self.ledger()["calls"][-1]["key"], "mechanics")

        # Present invalid pending["key"] (including raw secret) refuses in BOTH --status and --reset-pending.
        for bad in ("", None, False, "evil", "sk-ant-pending-secret-999"):
            with self.subTest(bad_pending_key=bad):
                self.setUp()
                self._seed_ledger([], pending={"id": "bad1", "at": "2026-12-03T10:00:00Z",
                                               "use": "u", "repository": "r", "key": bad})
                before = self._ledger_bytes()
                with self.assertRaises(judge.JudgeFailure) as ctx_s:
                    judge.status(self.home)
                if isinstance(bad, str) and bad:
                    self.assertNotIn(bad, str(ctx_s.exception))
                with self.assertRaises(judge.JudgeFailure):
                    judge.reset_pending(self.home, cost_usd=0.01)
                self.assertEqual(self._ledger_bytes(), before)

    def test_pre_s2_keyless_ledger_and_tampered_key_attribution_refusals(self):
        from unittest import mock
        self._write_integrator_key()
        # (a) Pre-s2 ledger without spend_by_key or per-row "key" loads cleanly as mechanics.
        self._seed_ledger([{"at": "2026-12-03T01:00:00Z", "backend": "api", "cost_usd": 0.05,
                            "use": "u", "repository": "r"}])
        spend_path = self.home / ".conclave" / "mechanics-spend.json"
        calls_path = self.home / ".conclave" / "mechanics-calls.jsonl"
        raw = json.loads(spend_path.read_text(encoding="utf-8"))
        raw.pop("spend_by_key", None)
        raw.pop("switches_by_key", None)
        spend_path.write_text(json.dumps(raw), encoding="utf-8")
        self.assertEqual(judge.status(self.home)["spend_by_key"], {"mechanics": 50000})
        # Cache hit on legacy ledger scans mechanics-calls.jsonl only once.
        q_cache = "Legacy single-scan cache?"
        req_obj = judge.parse_request("spiral-detector", request(question=q_cache, key="mechanics"))
        ck = judge.cache_key(req_obj)
        judge._write_json(judge.cache_path(self.home, ck),
                          {"answer": {"repeats": True, "reason": "c"}, "at": "2026-12-03T02:00:00Z",
                           "use": req_obj["use"], "model": req_obj["model"]})
        orig_read_text = Path.read_text
        scan_count = 0

        def count_reads(p, *a, **kw):
            nonlocal scan_count
            if p == calls_path:
                scan_count += 1
            return orig_read_text(p, *a, **kw)

        with mock.patch.object(Path, "read_text", count_reads):
            code, _, err = self.call(body=request(question=q_cache, key="mechanics"), outcomes=[])
        self.assertEqual((code, err), (0, []))
        self.assertEqual(scan_count, 1)

        code, _, err = self.call(body=request(question="After upgrade?", key="integrator"),
                                 outcomes=[response('{"repeats": false, "reason": "ok"}',
                                                    input_tokens=1000, output_tokens=500)])
        self.assertEqual((code, err), (0, []))
        self.assertEqual(judge.status(self.home)["spend_by_key"], {"integrator": 14000, "mechanics": 50000})

        # (b) Tampered spend_by_key OR explicit null spend_by_key refuses byte-for-byte unchanged.
        for bad_sbk in ({"integrator": 990000, "mechanics": 50000}, None, {"integrator": 0.014, "mechanics": 50000}):
            with self.subTest(bad_sbk=bad_sbk):
                tampered = json.loads(spend_path.read_text(encoding="utf-8"))
                tampered["spend_by_key"] = bad_sbk
                spend_path.write_text(json.dumps(tampered), encoding="utf-8")
                before = self._ledger_bytes()
                code, _, _ = self.call(body=request(question="Tampered?"), outcomes=[])
                self.assertEqual(code, 1)
                self.assertEqual(self._ledger_bytes(), before)

        # (c) Unknown "key" in mechanics-calls.jsonl refuses byte-for-byte unchanged.
        self.setUp()
        self._seed_ledger([{"at": "2026-12-03T01:00:00Z", "backend": "api", "cost_usd": 0.05,
                            "use": "u", "repository": "r", "key": "evil"}])
        before = self._ledger_bytes()
        with self.assertRaises(judge.JudgeFailure):
            judge.status(self.home)
        self.assertEqual(self._ledger_bytes(), before)

        # (d) Invalid "key" in pending_commit refuses before mutating either file.
        self.setUp()
        spend_path = self.home / ".conclave" / "mechanics-spend.json"
        bad_entry = {"at": "2026-12-03T01:00:00Z", "backend": "api", "cost_usd": 0.05,
                     "use": "u", "repository": "r", "key": "evil"}
        self._seed_ledger([], pending_commit={"entry": bad_entry, "offset": 0})
        raw = json.loads(spend_path.read_text(encoding="utf-8"))
        raw["calls"] = 1
        raw["total_usd"] = 0.05
        spend_path.write_text(json.dumps(raw), encoding="utf-8")
        before = self._ledger_bytes()
        with self.assertRaises(judge.JudgeFailure):
            judge.status(self.home)
        self.assertEqual(self._ledger_bytes(), before)

        # (e) Invalid "key" in schema-1 inline calls refuses before migrating either file.
        self.setUp()
        spend_path = self.home / ".conclave" / "mechanics-spend.json"
        spend_path.parent.mkdir(parents=True, exist_ok=True)
        spend_path.write_text(json.dumps({"schema_version": 1, "switch": None,
                                          "calls": [{"cost_usd": 0.05, "use": "u", "key": "evil"}]}), encoding="utf-8")
        before = self._ledger_bytes()
        with self.assertRaises(judge.JudgeFailure):
            judge.status(self.home)
        self.assertEqual(self._ledger_bytes(), before)

        # (f) Duplicate JSON members in call log or spend_by_key refuse byte-for-byte unchanged in either order.
        for dup_row in (
            '{"at":"2026-12-03T01:00:00Z","backend":"api","cost_usd":0.05,"key":"unknown","key":"mechanics","repository":"r","use":"u"}\n',
            '{"at":"2026-12-03T01:00:00Z","backend":"api","cost_usd":0.05,"key":"mechanics","key":"unknown","repository":"r","use":"u"}\n',
        ):
            with self.subTest(dup_row=dup_row[:60]):
                self.setUp()
                self._seed_ledger([{"at": "2026-12-03T01:00:00Z", "backend": "api", "cost_usd": 0.05,
                                    "use": "u", "repository": "r", "key": "mechanics"}])
                (self.home / ".conclave" / "mechanics-calls.jsonl").write_text(dup_row, encoding="utf-8")
                before = self._ledger_bytes()
                with self.assertRaises(judge.JudgeFailure):
                    judge.status(self.home)
                self.assertEqual(self._ledger_bytes(), before)

        self.setUp()
        self._seed_ledger([{"at": "2026-12-03T01:00:00Z", "backend": "api", "cost_usd": 0.05,
                            "use": "u", "repository": "r", "key": "mechanics"}])
        sp = self.home / ".conclave" / "mechanics-spend.json"
        sp.write_text(
            '{"baseline_usd":0.0,"calls":1,"pending":null,"pending_commit":null,"schema_version":2,'
            '"spend_by_key":{"mechanics":50000,"mechanics":50000},"switch":null,"switches_by_key":{},"total_usd":0.05}\n',
            encoding="utf-8",
        )
        before = self._ledger_bytes()
        with self.assertRaises(judge.JudgeFailure):
            judge.status(self.home)
        self.assertEqual(self._ledger_bytes(), before)

    def test_injected_io_failures_during_pending_commit_repair_and_schema1_migration(self):
        import subprocess
        from unittest import mock
        no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        judge_py = str(GLOBAL / "mechanics" / "judge.py")
        # (a) Interrupted pending_commit with real OSError in _write_json -> fresh-process retry yields 1 keyed charge.
        entry = {"at": "2026-12-03T12:00:00Z", "backend": "api", "cost_usd": 0.04,
                 "use": "u", "repository": "r", "key": "integrator"}
        raw_line = (json.dumps(entry, sort_keys=True) + "\n").encode("utf-8")
        calls_path = self.home / ".conclave" / "mechanics-calls.jsonl"
        spend_path = self.home / ".conclave" / "mechanics-spend.json"
        calls_path.parent.mkdir(parents=True, exist_ok=True)
        calls_path.write_bytes(raw_line[:15])  # partial prefix
        spend_path.write_text(json.dumps({
            "schema_version": 2, "total_usd": 0.04, "baseline_usd": 0.0, "calls": 1,
            "switch": None, "switches_by_key": {}, "spend_by_key": {"integrator": 40000},
            "pending": None, "pending_commit": {"entry": entry, "offset": 0},
        }), encoding="utf-8")
        with mock.patch.object(judge, "_write_json", side_effect=OSError("disk full")):
            with self.assertRaises(judge.JudgeFailure):
                judge.status(self.home)
        # Fresh subprocess retry succeeds with exactly one keyed charge and zero redispatch.
        env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        proc = subprocess.run([sys.executable, judge_py, "--status"], capture_output=True, text=True,
                              env=env, timeout=30, creationflags=no_win)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        st = json.loads(proc.stdout)
        self.assertEqual((st["calls"], st["total_usd"], st["spend_by_key"]), (1, 0.04, {"integrator": 40000}))

        # (b) Schema-1 migration with real OSError in _write_json after _write_calls_atomic -> fresh-process retry succeeds.
        self.setUp()
        spend_path = self.home / ".conclave" / "mechanics-spend.json"
        spend_path.parent.mkdir(parents=True, exist_ok=True)
        spend_path.write_text(json.dumps({
            "schema_version": 1, "switch": None,
            "calls": [{"at": "2026-12-03T12:00:00Z", "cost_usd": 0.06, "use": "u", "key": "integrator"}],
        }), encoding="utf-8")
        with mock.patch.object(judge, "_write_json", side_effect=PermissionError("sharing violation")):
            with self.assertRaises(judge.JudgeFailure):
                judge.status(self.home)
        env2 = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        proc2 = subprocess.run([sys.executable, judge_py, "--status"], capture_output=True, text=True,
                               env=env2, timeout=30, creationflags=no_win)
        self.assertEqual(proc2.returncode, 0, proc2.stderr)
        st2 = json.loads(proc2.stdout)
        self.assertEqual((st2["calls"], st2["total_usd"], st2["spend_by_key"]), (1, 0.06, {"integrator": 60000}))

    def test_cli_status_subprocess_reports_spend_by_key_and_switches_by_key_before_and_after_reset(self):
        import subprocess
        self._write_integrator_key()
        self.call(body=request(question="CLI mech?", key="mechanics"),
                  outcomes=[response('{"repeats": false, "reason": "m"}', input_tokens=1000, output_tokens=500)])
        self.call(body=request(question="CLI int?", key="integrator"),
                  outcomes=[response('{"repeats": false, "reason": "i"}', input_tokens=2000, output_tokens=1000)])
        # Trigger per-key credit switch on integrator.
        self.call(body=request(question="CLI int credit?", key="integrator"), outcomes=[CreditError()])
        env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        judge_py = str(GLOBAL / "mechanics" / "judge.py")
        proc = subprocess.run([sys.executable, judge_py, "--status"], capture_output=True, text=True,
                              env=env, timeout=30, creationflags=no_win)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        st1 = json.loads(proc.stdout)
        self.assertEqual(st1["spend_by_key"], {"integrator": 28000, "mechanics": 14000})
        self.assertIn("integrator", st1["switches_by_key"])
        self.assertEqual(st1["switches_by_key"]["integrator"]["kind"], "credit")
        self.assertNotIn("mechanics", st1["switches_by_key"])
        # Reset switch in fresh subprocess, then re-read --status.
        proc_rst = subprocess.run([sys.executable, judge_py, "--reset-switch"], capture_output=True, text=True,
                                  env=env, timeout=30, creationflags=no_win)
        self.assertEqual(proc_rst.returncode, 0, proc_rst.stderr)
        proc2 = subprocess.run([sys.executable, judge_py, "--status"], capture_output=True, text=True,
                               env=env, timeout=30, creationflags=no_win)
        self.assertEqual(proc2.returncode, 0, proc2.stderr)
        st2 = json.loads(proc2.stdout)
        self.assertEqual(st2["switches_by_key"], {})
        self.assertIsNone(st2["switch"])
        self.assertEqual(st2["spend_by_key"], {"integrator": 28000, "mechanics": 14000})

    # ---- ordered multi-provider routing and fallback (D06 T06 s3) ----

    def _write_provider_key(self, provider, key_name="mechanics", value=None):
        key_file, key_var = judge.PROVIDER_KEY_MAP[provider][key_name]
        val = value or ("sk-%s-%s-secret-012345" % (provider, key_name))
        secretfile.write_private_file(self.folder / key_file, "%s=%s\n" % (key_var, val))
        return val

    def _fake_openai_response(self, answer_text, model="gpt-5.4", status="completed",
                              input_tokens=1000, output_tokens=500, cached_tokens=0):
        usage = SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens,
                                input_tokens_details=SimpleNamespace(cached_tokens=cached_tokens))
        return SimpleNamespace(id="resp_oai_1", model=model, status=status, output_text=answer_text, usage=usage)

    def _fake_google_response(self, answer_text, model_version="gemini-3.1-pro",
                              prompt_tokens=1000, cand_tokens=400, thought_tokens=100, cached_tokens=0,
                              finish_reason="STOP"):
        usage = SimpleNamespace(prompt_token_count=prompt_tokens, candidates_token_count=cand_tokens,
                                thoughts_token_count=thought_tokens, cached_content_token_count=cached_tokens)
        cands = [SimpleNamespace(finish_reason=finish_reason)] if finish_reason is not False else []
        return SimpleNamespace(response_id="resp_goo_1", model_version=model_version, text=answer_text,
                               usage_metadata=usage, candidates=cands)

    def _openai_factory(self, outcomes, calls_out, keys_out):
        outcomes = list(outcomes)

        class FakeOpenAI:
            def __init__(inner):
                inner.responses = SimpleNamespace(create=inner._create)

            def _create(inner, **kwargs):
                calls_out.append(kwargs)
                outcome = outcomes.pop(0)
                if isinstance(outcome, Exception):
                    raise outcome
                return outcome

        def make(api_key):
            keys_out.append(api_key)
            return FakeOpenAI()
        return make

    def _google_factory(self, outcomes, calls_out, keys_out):
        outcomes = list(outcomes)

        class FakeGoogle:
            def __init__(inner):
                inner.models = SimpleNamespace(generate_content=inner._gen)

            def _gen(inner, **kwargs):
                calls_out.append(kwargs)
                outcome = outcomes.pop(0)
                if isinstance(outcome, Exception):
                    raise outcome
                return outcome

        def make(api_key):
            keys_out.append(api_key)
            return FakeGoogle()
        return make

    def test_providers_validation_exits_2_without_disk_read_or_echo(self):
        import io
        from unittest import mock
        bad_cases = {
            "not list": "openai",
            "empty list": [],
            "overlong": [{"provider": "openai", "model": "gpt-5.%d" % i} for i in range(9)],
            "non-dict item": ["openai:gpt-5.4"],
            "missing model": [{"provider": "openai"}],
            "extra key": [{"provider": "openai", "model": "gpt-5.4", "extra": 1}],
            "unknown provider": [{"provider": "evil-provider-secret", "model": "gpt-5.4"}],
            "bad anthropic model": [{"provider": "anthropic", "model": "gpt-5.4"}],
            "bad google model": [{"provider": "google", "model": "gpt-5.4"}],
            "bad openai model": [{"provider": "openai", "model": "BAD MODEL!"}],
            "newline openai model": [{"provider": "openai", "model": "gpt-5.4\n"}],
            "newline anthropic model": [{"provider": "anthropic", "model": "claude-opus-5-5\n"}],
            "newline google model": [{"provider": "google", "model": "gemini-3.1-pro\n"}],
            "duplicate entry": [{"provider": "openai", "model": "gpt-5.4"},
                                {"provider": "openai", "model": "gpt-5.4"}],
        }
        # Combine CPython PEP 578 audit hook (for all open/dir/process events including direct io.open)
        # with metadata-lookup interception (os.stat, os.lstat, Path.stat, Path.lstat, Path.exists, _lstat_or_none).
        watched_events = {
            "open", "os.listdir", "os.scandir", "os.mkdir", "os.remove", "os.rmdir", "os.rename",
            "subprocess.Popen",
        }
        active = [False]
        observed = []

        def audit_hook(event, args):
            if active[0] and event in watched_events:
                observed.append((event, args))

        sys.addaudithook(audit_hook)

        def record_meta(name):
            def _wrapped(*args, **kwargs):
                if active[0]:
                    observed.append((name, args))
                return orig_funcs[name](*args, **kwargs)
            return _wrapped

        orig_funcs = {
            "os.stat": os.stat,
            "os.lstat": os.lstat,
            "Path.stat": Path.stat,
            "Path.lstat": Path.lstat,
            "Path.exists": Path.exists,
            "judge._lstat_or_none": judge._lstat_or_none,
            "judge.read_provider_key": judge.read_provider_key,
        }

        probe_file = Path(self.tmp.name) / "audit_probe.txt"
        probe_file.write_text("ok", encoding="utf-8")

        with mock.patch.object(os, "stat", side_effect=record_meta("os.stat")), \
                mock.patch.object(os, "lstat", side_effect=record_meta("os.lstat")), \
                mock.patch.object(Path, "stat", record_meta("Path.stat")), \
                mock.patch.object(Path, "lstat", record_meta("Path.lstat")), \
                mock.patch.object(Path, "exists", record_meta("Path.exists")), \
                mock.patch.object(judge, "_lstat_or_none", side_effect=record_meta("judge._lstat_or_none")), \
                mock.patch.object(judge, "read_provider_key", side_effect=record_meta("judge.read_provider_key")):
            # Positive controls: verify both direct io.open() AND a successful metadata read (os.stat/Path.lstat) trip.
            active[0] = True
            try:
                with io.open(str(probe_file), "r", encoding="utf-8") as fh:
                    fh.read(1)
                os.stat(str(probe_file))
                probe_file.lstat()
            finally:
                active[0] = False
            self.assertTrue(any(ev == "open" for ev, _ in observed), "audit hook did not observe io.open")
            self.assertTrue(any(ev == "os.stat" for ev, _ in observed), "metadata spy did not observe os.stat")
            self.assertTrue(any(ev == "Path.lstat" for ev, _ in observed), "metadata spy did not observe Path.lstat")
            observed.clear()

            for label, bad in bad_cases.items():
                with self.subTest(label=label):
                    active[0] = True
                    try:
                        code, out, err = judge.run("spiral-detector", request(providers=bad), home=self.home,
                                                   environ=self.environ, cwd=self.tmp.name)
                    finally:
                        active[0] = False
                    self.assertEqual(observed, [], "filesystem/process events during %s: %r" % (label, observed))
                    self.assertEqual((code, out), (2, ""), label)
                    self.assertIn("bad request", err[0], label)
                    self.assertNotIn("evil-provider-secret", "\n".join(err))
                    self.assertNotIn("BAD MODEL!", "\n".join(err))

    def test_ordered_provider_fallback_across_missing_key_sdk_credit_http_and_refusal(self):
        oai_key = self._write_provider_key("openai")
        goo_key = self._write_provider_key("google")
        oai_calls, oai_keys, goo_calls, goo_keys = [], [], [], []
        # (a) Missing key on first provider (anthropic removed) -> falls through to openai.
        (self.folder / judge.KEY_FILE).unlink()
        pf = {
            "openai": self._openai_factory([self._fake_openai_response('{"repeats": true, "reason": "from oai"}')],
                                           oai_calls, oai_keys),
            "google": self._google_factory([], goo_calls, goo_keys),
        }
        routes = [{"provider": "anthropic", "model": "claude-opus-5-5"},
                  {"provider": "openai", "model": "gpt-5.4"},
                  {"provider": "google", "model": "gemini-3.1-pro"}]
        code, out, err = judge.run("spiral-detector", request(question="Fall 1?", providers=routes),
                                   home=self.home, environ=self.environ, provider_factories=pf, cwd=self.tmp.name)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"repeats": True, "reason": "from oai"})
        self.assertEqual(judge.validate(json.loads(out), SCHEMA), [])
        self.assertEqual(err, ["judge: served by openai/gpt-5.4 (api)"])
        self.assertEqual(oai_keys, [oai_key])
        self.assertEqual(len(goo_calls), 0)
        self.assertEqual(self.ledger()["calls"][-1]["provider"], "openai")
        self.assertEqual(self.ledger()["calls"][-1]["model"], "gpt-5.4")
        self.assertNotIn(oai_key, out + "\n".join(err) + self.ledger_text())

        # (b) Missing SDK (PreDispatchFailure) on openai -> falls through to google.
        def missing_sdk(_k):
            raise judge.PreDispatchFailure("the openai Python package is not installed")
        pf2 = {
            "openai": missing_sdk,
            "google": self._google_factory([self._fake_google_response('{"repeats": false, "reason": "from goo"}')],
                                           goo_calls, goo_keys),
        }
        code, out, err = judge.run("spiral-detector", request(question="Fall 2?", providers=routes[1:]),
                                   home=self.home, environ=self.environ, provider_factories=pf2, cwd=self.tmp.name)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"repeats": False, "reason": "from goo"})
        self.assertEqual(err, ["judge: served by google/gemini-3.1-pro (api)"])
        self.assertEqual(goo_keys, [goo_key])
        self.assertEqual(self.ledger()["calls"][-1]["provider"], "google")

        # (c) CreditExhausted on anthropic + HTTP 503 rejection on openai -> falls through to google.
        secretfile.write_private_file(self.folder / judge.KEY_FILE, "%s=%s\n" % (judge.KEY_VAR, KEY))
        http503 = type("ServiceUnavailableError", (Exception,), {"status_code": 503})("unavailable")
        pf3 = {
            "anthropic": self.factory([CreditError()]),
            "openai": self._openai_factory([http503], oai_calls, oai_keys),
            "google": self._google_factory([self._fake_google_response('{"repeats": true, "reason": "goo3"}')],
                                           goo_calls, goo_keys),
        }
        code, out, err = judge.run("spiral-detector", request(question="Fall 3?", providers=routes),
                                   home=self.home, environ=self.environ, provider_factories=pf3,
                                   claude_command=self.claude, cwd=self.tmp.name)
        self.assertEqual(code, 0, err)
        self.assertEqual(err, ["judge: served by google/gemini-3.1-pro (api)"])
        self.assertEqual(self.cli_runs(), [])

        # (d) Known billed refusal on anthropic -> records anthropic charge and falls through to openai.
        judge.reset_switch(self.home)
        calls_before = len(self.ledger()["calls"])
        pf4 = {
            "anthropic": self.factory([response("", stop_reason="refusal", input_tokens=1000, output_tokens=500)]),
            "openai": self._openai_factory([self._fake_openai_response('{"repeats": false, "reason": "oai4"}')],
                                           oai_calls, oai_keys),
        }
        code, out, err = judge.run("spiral-detector", request(question="Fall 4?", providers=routes[:2]),
                                   home=self.home, environ=self.environ, provider_factories=pf4, cwd=self.tmp.name)
        self.assertEqual(code, 0, err)
        new_rows = self.ledger()["calls"][calls_before:]
        self.assertEqual([(r["provider"], r["ok"]) for r in new_rows], [("anthropic", False), ("openai", True)])

        # (e) All providers fail -> exit 1 and zero claude -p calls.
        pf5 = {
            "openai": self._openai_factory([http503], oai_calls, oai_keys),
            "google": self._google_factory([http503], goo_calls, goo_keys),
        }
        code, out, err = judge.run("spiral-detector", request(question="All fail?", providers=routes[1:]),
                                   home=self.home, environ=self.environ, provider_factories=pf5,
                                   claude_command=self.claude, cwd=self.tmp.name)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("all providers failed", err[0])
        self.assertEqual(self.cli_runs(), [])

    def test_uncertain_transport_drop_keeps_pending_and_halts_without_next_provider(self):
        import subprocess
        self._write_integrator_key()
        self._write_provider_key("openai", "integrator")
        self._write_provider_key("google", "integrator")
        oai_calls, oai_keys, goo_calls, goo_keys = [], [], [], []
        routes = [
            {"provider": "anthropic", "model": "claude-opus-5-5"},
            {"provider": "openai", "model": "gpt-5.4"},
            {"provider": "google", "model": "gemini-3.1-pro"},
        ]
        pf = {
            "anthropic": self.factory([response("", stop_reason="refusal", input_tokens=1000, output_tokens=500)]),
            "openai": self._openai_factory([RuntimeError("connection dropped mid-response")], oai_calls, oai_keys),
            "google": self._google_factory([self._fake_google_response('{"repeats": true, "reason": "never"}')],
                                           goo_calls, goo_keys),
        }
        code, out, err = judge.run("spiral-detector", request(question="Drop?", key="integrator", providers=routes),
                                   home=self.home, environ=self.environ, provider_factories=pf, cwd=self.tmp.name)
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(len(goo_calls), 0)  # halted on uncertain transport drop, never called google
        st = judge.status(self.home)
        self.assertEqual(st["calls"], 1)  # anthropic billed refusal counted once
        self.assertEqual(st["pending"]["provider"], "openai")
        self.assertEqual(st["pending"]["model"], "gpt-5.4")
        self.assertEqual(st["pending"]["key"], "integrator")
        # Fresh-process --reset-pending --cost-usd attributes recovery to openai/gpt-5.4/integrator.
        env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        judge_py = str(GLOBAL / "mechanics" / "judge.py")
        proc = subprocess.run([sys.executable, judge_py, "--reset-pending", "--cost-usd", "0.05"],
                              capture_output=True, text=True, env=env, timeout=30, creationflags=no_win)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        st2 = json.loads(proc.stdout)
        self.assertIsNone(st2["pending"])
        self.assertEqual(st2["calls"], 2)
        rows = self.ledger()["calls"]
        self.assertEqual([(r["provider"], r["key"], r["backend"]) for r in rows],
                         [("anthropic", "integrator", "api"), ("openai", "integrator", "recovery")])
        self.assertEqual(rows[1]["model"], "gpt-5.4")

        # HTTP 504 (Gateway Timeout) and 408 (Request Timeout) are uncertain: keep pending and do not advance.
        for code_num in (504, 408):
            with self.subTest(timeout_status=code_num):
                self.setUp()
                self._write_provider_key("openai")
                self._write_provider_key("google")
                goo_calls2, goo_keys2, oai_calls2, oai_keys2 = [], [], [], []
                gw_timeout = type("GatewayTimeoutError", (Exception,), {"status_code": code_num})("timeout")
                pf_to = {
                    "openai": self._openai_factory([gw_timeout], oai_calls2, oai_keys2),
                    "google": self._google_factory([self._fake_google_response('{"repeats": true, "reason": "no"}')],
                                                   goo_calls2, goo_keys2),
                }
                code, out, _ = judge.run("spiral-detector", request(question="GW %d?" % code_num, providers=routes[1:]),
                                         home=self.home, environ=self.environ, provider_factories=pf_to, cwd=self.tmp.name)
                self.assertEqual((code, out), (1, ""))
                self.assertEqual(len(goo_calls2), 0)
                self.assertEqual(judge.status(self.home)["pending"]["provider"], "openai")

        # Missing usage metadata OR empty usage object (missing counts) on OpenAI or Google halts with pending set.
        for label, first_prov, bad_resp in (
            ("openai-no-usage", "openai", SimpleNamespace(id="r1", model="gpt-5.4", status="completed",
                                                          output_text='{"repeats": true, "reason": "x"}', usage=None)),
            ("openai-empty-usage", "openai", SimpleNamespace(id="r2", model="gpt-5.4", status="completed",
                                                             output_text='{"repeats": true, "reason": "x"}',
                                                             usage=SimpleNamespace())),
            ("google-no-usage", "google", SimpleNamespace(response_id="g1", model_version="gemini-3.1-pro",
                                                          text='{"repeats": true, "reason": "x"}',
                                                          usage_metadata=None,
                                                          candidates=[SimpleNamespace(finish_reason="STOP")])),
            ("google-empty-usage", "google", SimpleNamespace(response_id="g2", model_version="gemini-3.1-pro",
                                                             text='{"repeats": true, "reason": "x"}',
                                                             usage_metadata=SimpleNamespace(),
                                                             candidates=[SimpleNamespace(finish_reason="STOP")])),
        ):
            with self.subTest(absent_usage=label):
                self.setUp()
                self._write_provider_key("openai")
                self._write_provider_key("google")
                next_calls, next_keys, first_calls, first_keys = [], [], [], []
                if first_prov == "openai":
                    pair = [{"provider": "openai", "model": "gpt-5.4"}, {"provider": "google", "model": "gemini-3.1-pro"}]
                    pf_u = {
                        "openai": self._openai_factory([bad_resp], first_calls, first_keys),
                        "google": self._google_factory([self._fake_google_response('{"repeats": true, "reason": "no"}')],
                                                       next_calls, next_keys),
                    }
                else:
                    pair = [{"provider": "google", "model": "gemini-3.1-pro"}, {"provider": "openai", "model": "gpt-5.4"}]
                    pf_u = {
                        "google": self._google_factory([bad_resp], first_calls, first_keys),
                        "openai": self._openai_factory([self._fake_openai_response('{"repeats": true, "reason": "no"}')],
                                                       next_calls, next_keys),
                    }
                code, out, err = judge.run("spiral-detector", request(question="No usage %s?" % label, providers=pair),
                                           home=self.home, environ=self.environ, provider_factories=pf_u, cwd=self.tmp.name)
                self.assertEqual((code, out), (1, ""))
                self.assertIn("omitted usage metadata", err[0])
                self.assertEqual(len(next_calls), 0)
                self.assertEqual(judge.status(self.home)["pending"]["provider"], first_prov)

        # Google non-STOP, None, or missing finish_reason is refused and not cached even when JSON matches schema.
        for bad_reason, expected_msg in (("MAX_TOKENS", "MAX_TOKENS"), (None, "missing finish_reason"),
                                         (False, "missing finish_reason")):
            with self.subTest(bad_google_finish_reason=bad_reason):
                self.setUp()
                self._write_provider_key("google")
                goo_calls3, goo_keys3 = [], []
                trunc_resp = self._fake_google_response('{"repeats": true, "reason": "looks valid"}',
                                                        finish_reason=bad_reason)
                code, out, err = judge.run(
                    "spiral-detector",
                    request(question="Google finish?", providers=[{"provider": "google", "model": "gemini-3.1-pro"}]),
                    home=self.home, environ=self.environ,
                    provider_factories={"google": self._google_factory([trunc_resp], goo_calls3, goo_keys3)},
                    cwd=self.tmp.name,
                )
                self.assertEqual((code, out), (1, ""))
                self.assertIn(expected_msg, err[0])
                self.assertFalse((self.home / ".conclave" / "mechanics-cache").exists())
                self.assertEqual(self.ledger()["calls"][-1]["ok"], False)

    def test_daily_cap_and_lifetime_spend_switch_halt_between_providers_and_anthropic_isolation(self):
        from unittest import mock
        self._write_provider_key("openai")
        routes = [{"provider": "anthropic", "model": "claude-opus-5-5"},
                  {"provider": "openai", "model": "gpt-5.4"}]
        # (a) Daily cap reached by billed refusal on provider 1 -> halts before provider 2.
        self._seed_ledger([{"at": "2026-12-03T01:00:00Z", "backend": "api", "cost_usd": 7.99,
                            "use": "u", "repository": "r", "key": "mechanics", "provider": "anthropic"}])
        oai_calls, oai_keys = [], []
        pf = {
            "anthropic": self.factory([response("", stop_reason="refusal", input_tokens=5000, output_tokens=1000)]),
            "openai": self._openai_factory([self._fake_openai_response('{"repeats": true, "reason": "no"}')],
                                           oai_calls, oai_keys),
        }
        with mock.patch.object(judge, "_now", return_value="2026-12-03T12:00:00Z"):
            code, _, err = judge.run("spiral-detector", request(question="Cap halt?", providers=routes),
                                     home=self.home, environ=self.environ, provider_factories=pf, cwd=self.tmp.name)
        self.assertEqual(code, 1)
        self.assertIn("daily spend cap", err[0])
        self.assertEqual(len(oai_calls), 0)

        # (b) Lifetime $180 switch crossed by billed refusal on provider 1 (daily < $8) -> halts before provider 2.
        self.setUp()
        self._write_provider_key("openai")
        self._seed_ledger([{"at": "2026-12-01T01:00:00Z", "backend": "api", "cost_usd": 179.99,
                            "use": "u", "repository": "r", "key": "mechanics", "provider": "anthropic"}])
        oai_calls, oai_keys = [], []
        pf2 = {
            "anthropic": self.factory([response("", stop_reason="refusal", input_tokens=5000, output_tokens=1000)]),
            "openai": self._openai_factory([self._fake_openai_response('{"repeats": true, "reason": "no"}')],
                                           oai_calls, oai_keys),
        }
        with mock.patch.object(judge, "_now", return_value="2026-12-03T12:00:00Z"):
            code, _, err = judge.run("spiral-detector", request(question="180 halt?", providers=routes),
                                     home=self.home, environ=self.environ, provider_factories=pf2,
                                     claude_command=self.claude, cwd=self.tmp.name)
        self.assertEqual(code, 1)
        self.assertIn("$180", err[0])
        self.assertEqual(len(oai_calls), 0)
        self.assertEqual(self.cli_runs(), [])

        # (c) Legacy Anthropic credit switch on mechanics does NOT disable OpenAI.
        self.setUp()
        self._write_provider_key("openai")
        self._seed_ledger([], switch={"at": "2026-12-03T01:00:00Z", "reported": True,
                                      "kind": "credit", "reason": "out of credit"})
        oai_calls, oai_keys = [], []
        pf3 = {
            "anthropic": self.factory([]),
            "openai": self._openai_factory([self._fake_openai_response('{"repeats": true, "reason": "oai ok"}')],
                                           oai_calls, oai_keys),
        }
        code, out, err = judge.run("spiral-detector", request(question="Isolated?", providers=routes),
                                   home=self.home, environ=self.environ, provider_factories=pf3,
                                   claude_command=self.claude, cwd=self.tmp.name)
        self.assertEqual(code, 0, err)
        self.assertEqual(err, ["judge: served by openai/gpt-5.4 (api)"])
        self.assertEqual(len(oai_calls), 1)
        self.assertEqual(self.cli_runs(), [])

    def test_anthropic_server_fallback_disabled_on_explicit_routes_and_enabled_on_legacy(self):
        # Legacy omitted providers sends betas and fallbacks="default".
        code, _, err = self.call(body=request(question="Legacy betas?"),
                                 outcomes=[response('{"repeats": true, "reason": "leg"}')])
        self.assertEqual((code, err), (0, []))
        self.assertEqual(self.client.calls[0]["fallbacks"], "default")
        self.assertIn(judge.FALLBACK_BETA, self.client.calls[0]["betas"])
        # Explicit providers route omits betas and fallbacks.
        explicit_calls = []

        class ExplicitAnthropic:
            def __init__(inner):
                inner.messages = SimpleNamespace(create=inner._create)

            def _create(inner, **kwargs):
                explicit_calls.append(kwargs)
                return response('{"repeats": false, "reason": "exp"}')

        routes = [{"provider": "anthropic", "model": "claude-opus-5-5"}]
        code, _, err = judge.run("spiral-detector", request(question="Explicit no betas?", providers=routes),
                                 home=self.home, environ=self.environ,
                                 provider_factories={"anthropic": lambda _k: ExplicitAnthropic()}, cwd=self.tmp.name)
        self.assertEqual(code, 0, err)
        self.assertNotIn("fallbacks", explicit_calls[0])
        self.assertNotIn("betas", explicit_calls[0])
        self.assertEqual(err, ["judge: served by anthropic/claude-opus-5-5 (api)"])

    def test_production_provider_factories_and_adapters_against_fake_sdks(self):
        from unittest import mock
        captured = {}

        class FakeOpenAISDK:
            def OpenAI(inner, **kwargs):
                captured["openai_init"] = kwargs
                return SimpleNamespace(responses=SimpleNamespace(
                    create=lambda **kw: (captured.setdefault("openai_call", kw),
                                         self._fake_openai_response('{"repeats": true, "reason": "sdk oai"}'))[1]))

        class FakeHttpRetryOptions:
            def __init__(self, **kwargs):
                self.kwargs = kwargs

        class FakeHttpOptions:
            def __init__(self, **kwargs):
                self.kwargs = kwargs

        class FakeTypes:
            HttpOptions = FakeHttpOptions
            HttpRetryOptions = FakeHttpRetryOptions

        class FakeGenAI:
            def Client(inner, **kwargs):
                captured["google_init"] = kwargs
                return SimpleNamespace(models=SimpleNamespace(
                    generate_content=lambda **kw: (captured.setdefault("google_call", kw),
                                                   self._fake_google_response('{"repeats": false, "reason": "sdk goo"}'))[1]))

        fake_google_pkg = SimpleNamespace(genai=FakeGenAI())
        fake_genai_mod = fake_google_pkg.genai
        fake_genai_mod.types = FakeTypes
        with mock.patch.dict(sys.modules, {
            "openai": FakeOpenAISDK(),
            "google": fake_google_pkg,
            "google.genai": fake_genai_mod,
            "google.genai.types": FakeTypes,
        }):
            oai_client = judge.default_openai_client("sk-oai-test")
            ans_oai, rec_oai = judge.call_openai_api(judge.parse_request("spiral-detector", request()),
                                                     "gpt-5.4", oai_client)
            self.assertEqual(ans_oai, {"repeats": True, "reason": "sdk oai"})
            self.assertEqual(captured["openai_init"], {"api_key": "sk-oai-test", "timeout": judge.API_TIMEOUT,
                                                       "max_retries": 0})
            self.assertEqual(captured["openai_call"]["reasoning"], {"effort": judge.EFFORT})
            self.assertEqual(captured["openai_call"]["max_output_tokens"], judge.MAX_TOKENS)
            self.assertEqual(rec_oai["provider"], "openai")
            self.assertEqual(rec_oai["cost_usd"], 0.01)  # 1000 * 2.50 + 500 * 15.0 = 10000 micro-dollars
            # OpenAI snapshot ID resolves to base gpt-5.4 rate while preserving served_by, and gpt-6.2-astra uses $40/M out.
            self.assertEqual(round(judge._price("gpt-5.4-2026-03-05", {"input_tokens": 0, "output_tokens": 1000,
                                                                        "cache_creation_input_tokens": 0,
                                                                        "cache_read_input_tokens": 0}), 6), 0.015)
            self.assertEqual(round(judge._price("gpt-6.2-astra", {"input_tokens": 0, "output_tokens": 1000,
                                                                   "cache_creation_input_tokens": 0,
                                                                   "cache_read_input_tokens": 0}), 6), 0.04)
            self.assertGreaterEqual(judge.DISPATCH_LOCK_WAIT, judge.MAX_PROVIDERS * int(judge.API_TIMEOUT) + 60)

            goo_client = judge.default_google_client("sk-goo-test")
            ans_goo, rec_goo = judge.call_google_api(judge.parse_request("spiral-detector", request()),
                                                     "gemini-3.1-pro", goo_client)
            self.assertEqual(ans_goo, {"repeats": False, "reason": "sdk goo"})
            self.assertEqual(captured["google_init"]["api_key"], "sk-goo-test")
            http_opts = captured["google_init"]["http_options"]
            self.assertEqual(http_opts.kwargs["timeout"], int(judge.API_TIMEOUT * 1000))
            self.assertEqual(http_opts.kwargs["retry_options"].kwargs["attempts"], 1)
            self.assertEqual(captured["google_call"]["config"]["thinking_config"], {"thinking_level": "MEDIUM"})
            self.assertEqual(captured["google_call"]["config"]["max_output_tokens"], judge.MAX_TOKENS)
            self.assertEqual(rec_goo["provider"], "google")
            self.assertEqual(rec_goo["cost_usd"], 0.00625)  # 1000 * 1.25 + 500 * 10.0 = 6250 micro-dollars

    def test_provider_secret_error_refused_without_fallback_on_cold_and_warm_cache(self):
        self._write_provider_key("openai")
        oai_path = self.folder / judge.PROVIDER_KEY_MAP["openai"]["mechanics"][0]
        routes = [{"provider": "anthropic", "model": "claude-opus-5-5"},
                  {"provider": "openai", "model": "gpt-5.4"}]
        q = "Warm provider secret refusal?"
        # Warm cache while both keys are valid.
        code, _, err = judge.run("spiral-detector", request(question=q, providers=routes),
                                 home=self.home, environ=self.environ,
                                 provider_factories={"anthropic": self.factory([response('{"repeats": true, "reason": "ok"}')])},
                                 cwd=self.tmp.name)
        self.assertEqual(code, 0, err)
        calls_before = len(self.ledger()["calls"])
        # Now loosen openai key file -> BOTH cold and warm cache requests must refuse with exit 1!
        self._loosen(oai_path)
        for question in ("Cold provider secret refusal?", q):
            code, out, err = judge.run("spiral-detector", request(question=question, providers=routes),
                                       home=self.home, environ=self.environ,
                                       provider_factories={"anthropic": self.factory([])}, cwd=self.tmp.name)
            self.assertEqual((code, out), (1, ""))
            self.assertIn("refused", err[0])
            self.assertEqual(len(self.ledger()["calls"]), calls_before)

    def test_prefix_env_stripping_removes_arbitrary_suffixed_provider_keys(self):
        self.environ["OPENAI_API_KEY_CUSTOM"] = "sk-oai-custom"
        self.environ["GOOGLE_API_KEY_TEAM2"] = "sk-goo-team2"
        self.environ["GEMINI_API_KEY_PROD"] = "sk-gem-prod"
        self.environ["ANTHROPIC_API_KEY_EXTRA"] = "sk-ant-extra"
        (self.folder / judge.KEY_FILE).unlink()
        code, _, err = self.call(body=request(question="Prefix strip?"), outcomes=[])
        self.assertEqual(code, 3, err)
        env_names = self.cli_runs()[0]["env"]
        for forbidden in ("OPENAI_API_KEY_CUSTOM", "GOOGLE_API_KEY_TEAM2",
                          "GEMINI_API_KEY_PROD", "ANTHROPIC_API_KEY_EXTRA"):
            self.assertNotIn(forbidden, env_names)

    def test_provider_cache_separation_metadata_and_ledger_provider_validation(self):
        self._write_provider_key("openai")
        self._write_provider_key("google")
        q = "Cache separation question?"
        # 1. Legacy omitted providers.
        code, out_leg, err = self.call(body=request(question=q),
                                       outcomes=[response('{"repeats": true, "reason": "legacy"}')])
        self.assertEqual((code, err), (0, []))
        # 2. Singleton anthropic -> distinct cache key from omitted providers!
        code, out_ant, err = judge.run("spiral-detector",
                                       request(question=q, providers=[{"provider": "anthropic", "model": "claude-opus-5-5"}]),
                                       home=self.home, environ=self.environ,
                                       provider_factories={"anthropic": self.factory([response('{"repeats": false, "reason": "singleton ant"}')])},
                                       cwd=self.tmp.name)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out_ant)["reason"], "singleton ant")
        # 3. Singleton google vs singleton openai vs reversed [openai, google] vs [google, openai].
        goo_calls, goo_keys, oai_calls, oai_keys = [], [], [], []
        pf = {
            "google": self._google_factory([
                self._fake_google_response('{"repeats": true, "reason": "goo-only"}'),
                self._fake_google_response('{"repeats": true, "reason": "goo-first"}'),
            ], goo_calls, goo_keys),
            "openai": self._openai_factory([
                self._fake_openai_response('{"repeats": false, "reason": "oai-only"}'),
                self._fake_openai_response('{"repeats": false, "reason": "oai-first"}'),
            ], oai_calls, oai_keys),
        }
        code, out_g, err_g = judge.run("spiral-detector",
                                       request(question=q, providers=[{"provider": "google", "model": "gemini-3.1-pro"}]),
                                       home=self.home, environ=self.environ, provider_factories=pf, cwd=self.tmp.name)
        self.assertEqual((code, json.loads(out_g)["reason"]), (0, "goo-only"))
        self.assertEqual(err_g, ["judge: served by google/gemini-3.1-pro (api)"])
        # Warm cache hit on singleton google records cache hit with provider=google and stderr metadata.
        code, out_g2, err_g2 = judge.run("spiral-detector",
                                         request(question=q, providers=[{"provider": "google", "model": "gemini-3.1-pro"}]),
                                         home=self.home, environ=self.environ, provider_factories=pf, cwd=self.tmp.name)
        self.assertEqual((code, out_g2, err_g2), (0, out_g, ["judge: served by google/gemini-3.1-pro (cache)"]))
        self.assertEqual(self.ledger()["calls"][-1]["provider"], "google")
        self.assertEqual(self.ledger()["calls"][-1]["cost_usd"], 0.0)
        # Singleton openai -> distinct cache key.
        code, out_o, _ = judge.run("spiral-detector",
                                   request(question=q, providers=[{"provider": "openai", "model": "gpt-5.4"}]),
                                   home=self.home, environ=self.environ, provider_factories=pf, cwd=self.tmp.name)
        self.assertEqual((code, json.loads(out_o)["reason"]), (0, "oai-only"))
        # Reversed order [google, openai] vs [openai, google] -> distinct cache keys.
        r_go = [{"provider": "google", "model": "gemini-3.1-pro"}, {"provider": "openai", "model": "gpt-5.4"}]
        r_og = list(reversed(r_go))
        code, out_go, _ = judge.run("spiral-detector", request(question=q, providers=r_go),
                                    home=self.home, environ=self.environ, provider_factories=pf, cwd=self.tmp.name)
        code2, out_og, _ = judge.run("spiral-detector", request(question=q, providers=r_og),
                                     home=self.home, environ=self.environ, provider_factories=pf, cwd=self.tmp.name)
        self.assertEqual((code, code2), (0, 0))
        self.assertEqual((json.loads(out_go)["reason"], json.loads(out_og)["reason"]), ("goo-first", "oai-first"))

        # Unknown "provider" in mechanics-calls.jsonl refuses byte-for-byte unchanged.
        self.setUp()
        self._seed_ledger([{"at": "2026-12-03T01:00:00Z", "backend": "api", "cost_usd": 0.05,
                            "use": "u", "repository": "r", "key": "mechanics", "provider": "evil"}])
        before = self._ledger_bytes()
        with self.assertRaises(judge.JudgeFailure):
            judge.status(self.home)
        self.assertEqual(self._ledger_bytes(), before)

    def test_readme_documents_all_provider_key_mappings_and_example(self):
        from unittest import mock
        readme = (GLOBAL / "README.md").read_text(encoding="utf-8")
        self.assertIn('"providers":', readme)
        self.assertIn("served by", readme)
        for prov, kmap in judge.PROVIDER_KEY_MAP.items():
            for _kname, (fname, varname) in kmap.items():
                self.assertIn(fname, readme, prov)
                self.assertIn(varname, readme, prov)
        # Missing-key skips over 8 models scan mechanics-calls.jsonl only once.
        self._seed_ledger([{"at": "2026-12-03T01:00:00Z", "backend": "api", "cost_usd": 0.05,
                            "use": "u", "repository": "r", "key": "mechanics", "provider": "anthropic"}])
        calls_path = self.home / ".conclave" / "mechanics-calls.jsonl"
        orig_read_text = Path.read_text
        scan_count = 0

        def count_reads(p, *a, **kw):
            nonlocal scan_count
            if p == calls_path:
                scan_count += 1
            return orig_read_text(p, *a, **kw)

        eight_missing = [{"provider": "openai", "model": "gpt-5.%d" % i} for i in range(8)]
        with mock.patch.object(Path, "read_text", count_reads):
            code, _, err = judge.run("spiral-detector", request(question="Eight skips?", providers=eight_missing),
                                     home=self.home, environ=self.environ, cwd=self.tmp.name)
        self.assertEqual(code, 1)
        self.assertIn("all providers failed", err[0])
        self.assertEqual(scan_count, 1)


if __name__ == "__main__":
    unittest.main()
