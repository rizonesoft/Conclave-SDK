"""Tests for global/secrets/secrets-sync.py and secretfile.py with a fake op. No real vault, no real secret."""
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

GLOBAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GLOBAL / "secrets"))
import secretfile

spec = importlib.util.spec_from_file_location("secrets_sync", GLOBAL / "secrets" / "secrets-sync.py")
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)

TOKEN = "ops_test-service-account-token-0123456789"
VALUE = "sk-ant-test-mechanics-value-0123456789"
OTHER = "sk-ant-test-other-value-9876543210"
REF = "op://Conclave/Test mechanics key/credential"

# The fake op logs every argv and whether the service-account token reached its environment. The vault is a
# JSON file of reference -> value; item create reads its item from standard input, as the real op does.
FAKE_OP = textwrap.dedent("""
    import json, os, re, sys
    state_path, log_path = os.environ["FAKE_OP_STATE"], os.environ["FAKE_OP_LOG"]
    state = json.load(open(state_path, encoding="utf-8"))
    args = sys.argv[1:]
    with open(log_path, "a", encoding="utf-8") as log:
        log.write(json.dumps({"argv": args, "token": os.environ.get("OP_SERVICE_ACCOUNT_TOKEN")}) + "\\n")
    if os.environ.get("FAKE_OP_BROKEN"):
        sys.stderr.write("[ERROR] network is unreachable" + chr(10))
        sys.exit(1)
    if args[:1] == ["inject"]:
        text = sys.stdin.buffer.read().decode("utf-8")
        refs = re.findall(r"\\{\\{ (op://[^}]+?) \\}\\}", text)
        missing = [r for r in refs if r not in state]
        if missing:
            sys.stderr.write("[ERROR] could not resolve item UUID: could not find item x in vault v" + chr(10))
            sys.exit(1)
        # Raw bytes, as op writes them: no newline translation on Windows, any character encodable.
        sys.stdout.buffer.write(re.sub(r"\\{\\{ (op://[^}]+?) \\}\\}", lambda m: state[m.group(1)], text).encode())
    elif args[:2] == ["item", "get"]:
        vault = args[args.index("--vault") + 1]
        if not any(r.startswith("op://%s/%s/" % (vault, args[2])) for r in state):
            sys.stderr.write('"x" isn' + "'" + 't an item in the "Conclave" vault.' + chr(10))
            sys.exit(1)
    elif args[:2] == ["item", "create"]:
        vault = args[args.index("--vault") + 1]
        item = json.loads(sys.stdin.read())
        value = [f["value"] for f in item["fields"] if f["id"] == "credential"][0]
        if os.environ.get("FAKE_OP_CREATE_FAIL"):
            sys.stderr.write("[ERROR] invalid item: " + json.dumps(item) + chr(10))
            sys.exit(1)
        state["op://%s/%s/credential" % (vault, item["title"])] = value
        json.dump(state, open(state_path, "w", encoding="utf-8"))
        print(json.dumps({"id": "fakeid", "title": item["title"]}))
    else:
        sys.exit(2)
""")


class SyncTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.folder = secretfile.make_private_dir(root / "home" / ".conclave" / "secrets")
        secretfile.write_private_file(self.folder / "op-service-account-token.env",
                                      "OP_SERVICE_ACCOUNT_TOKEN=%s\n" % TOKEN)
        self.template = root / "secrets.tpl.json"
        self.template.write_text(json.dumps({
            "schema_version": 1, "vault": "Conclave",
            "bootstrap": {"file": "op-service-account-token.env", "variable": "OP_SERVICE_ACCOUNT_TOKEN"},
            "entries": [{"file": "mech.env", "variable": "MECH_KEY", "reference": REF, "comment": ["A test key."]}],
        }), encoding="utf-8")
        self.state = root / "vault.json"
        self.set_vault({REF: VALUE})
        self.log = root / "op.log"
        fake = root / "fake_op.py"
        fake.write_text(FAKE_OP, encoding="utf-8")
        self.op = [sys.executable, str(fake)]
        os.environ["FAKE_OP_STATE"], os.environ["FAKE_OP_LOG"] = str(self.state), str(self.log)
        self.addCleanup(os.environ.pop, "FAKE_OP_STATE", None)
        self.addCleanup(os.environ.pop, "FAKE_OP_LOG", None)

    def set_vault(self, data):
        self.state.write_text(json.dumps(data), encoding="utf-8")

    def vault(self):
        return json.loads(self.state.read_text(encoding="utf-8"))

    def sync(self, *flags):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = sync.main(list(flags) + ["--dir", str(self.folder), "--template", str(self.template)],
                             op_command=self.op)
        return code, out.getvalue() + err.getvalue()

    def op_calls(self):
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    def assert_no_value_leaked(self, output, *values):
        argv = json.dumps([call["argv"] for call in self.op_calls()])
        for value in values + (TOKEN,):
            self.assertNotIn(value, output)
            self.assertNotIn(value, argv)
        self.assertTrue(all(call["token"] == TOKEN for call in self.op_calls()))
        self.assertNotEqual(os.environ.get("OP_SERVICE_ACCOUNT_TOKEN"), TOKEN)

    def test_rebuild_writes_each_file_owner_only_then_leaves_it_alone(self):
        code, output = self.sync()
        self.assertEqual(code, 0, output)
        self.assertIn("written: mech.env", output)
        secretfile.check_private_file(self.folder / "mech.env")
        self.assertEqual(secretfile.read_private_value(self.folder, "mech.env", "MECH_KEY"), VALUE)
        self.assertIn("# A test key.", (self.folder / "mech.env").read_text(encoding="utf-8"))
        code, output2 = self.sync()
        self.assertEqual(code, 0)
        self.assertIn("unchanged: mech.env", output2)
        self.assert_no_value_leaked(output + output2, VALUE)

    def test_rebuild_fails_when_the_vault_lacks_an_entry(self):
        self.set_vault({})
        code, output = self.sync()
        self.assertEqual(code, 1)
        self.assertIn("failed: mech.env", output)
        self.assertFalse((self.folder / "mech.env").exists())

    def test_check_passes_when_equal_and_fails_on_every_kind_of_drift(self):
        self.sync()
        code, output = self.sync("--check")
        self.assertEqual(code, 0, output)
        self.assertIn("ok: mech.env", output)
        self.set_vault({REF: OTHER})
        code, output = self.sync("--check")
        self.assertEqual(code, 1)
        self.assertIn("FAIL: mech.env differs from the vault", output)
        self.set_vault({REF: VALUE})
        secretfile.write_private_file(self.folder / "stray.env", "STRAY=%s\n" % OTHER)
        code, output = self.sync("--check")
        self.assertEqual(code, 1)
        self.assertIn("FAIL: stray.env has no vault reference", output)
        (self.folder / "stray.env").unlink()
        (self.folder / "mech.env").unlink()
        code, output = self.sync("--check")
        self.assertEqual(code, 1)
        self.assertIn("missing locally", output)
        self.assert_no_value_leaked(output, VALUE, OTHER)

    def test_backup_stores_an_unreferenced_file_through_stdin_and_adds_it_to_the_template(self):
        self.sync()
        secretfile.write_private_file(self.folder / "notify.env", "# url\nNOTIFY_URL=%s\n" % OTHER)
        code, output = self.sync("--backup")
        self.assertEqual(code, 0, output)
        ref = "op://Conclave/Conclave secret notify/credential"
        self.assertIn("backed up: notify.env -> %s" % ref, output)
        self.assertEqual(self.vault()[ref], OTHER)
        creates = [c for c in self.op_calls() if c["argv"][:2] == ["item", "create"]]
        self.assertEqual(len(creates), 1)
        self.assertEqual(creates[0]["argv"][-1], "-")
        entries = json.loads(self.template.read_text(encoding="utf-8"))["entries"]
        self.assertIn({"file": "notify.env", "variable": "NOTIFY_URL", "reference": ref}, entries)
        code, check_output = self.sync("--check")
        self.assertEqual(code, 0, check_output)
        self.assert_no_value_leaked(output + check_output, VALUE, OTHER)

    def test_backup_stores_a_template_entry_the_vault_lacks(self):
        self.sync()
        self.set_vault({})
        code, output = self.sync("--backup")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.vault()[REF], VALUE)
        self.assert_no_value_leaked(output, VALUE)

    def test_backup_never_overwrites_a_vault_item_with_a_different_value(self):
        secretfile.write_private_file(self.folder / "notify.env", "NOTIFY_URL=%s\n" % OTHER)
        ref = "op://Conclave/Conclave secret notify/credential"
        self.set_vault({REF: VALUE, ref: VALUE})
        code, output = self.sync("--backup")
        self.assertEqual(code, 1)
        self.assertIn("different value", output)
        self.assertEqual(self.vault()[ref], VALUE)
        self.assert_no_value_leaked(output, OTHER)

    def test_a_transient_op_error_is_never_taken_as_absence(self):
        self.sync()
        secretfile.write_private_file(self.folder / "notify.env", "NOTIFY_URL=%s" % OTHER + chr(10))
        os.environ["FAKE_OP_BROKEN"] = "1"
        self.addCleanup(os.environ.pop, "FAKE_OP_BROKEN", None)
        code, output = self.sync("--backup")
        self.assertEqual(code, 1)
        self.assertNotIn("backed up", output)
        self.assertEqual(self.vault(), {REF: VALUE})
        code, output = self.sync("--check")
        self.assertEqual(code, 1)
        self.assertIn("op inject failed", output)
        self.assert_no_value_leaked(output, VALUE, OTHER)

    def test_a_failed_create_prints_no_op_message(self):
        secretfile.write_private_file(self.folder / "notify.env", "NOTIFY_URL=%s" % OTHER + chr(10))
        os.environ["FAKE_OP_CREATE_FAIL"] = "1"
        self.addCleanup(os.environ.pop, "FAKE_OP_CREATE_FAIL", None)
        code, output = self.sync("--backup")
        self.assertEqual(code, 1)
        self.assertIn("op item create failed", output)
        self.assert_no_value_leaked(output, OTHER)

    def test_a_template_file_holding_a_second_secret_fails_check_and_rebuild(self):
        self.sync()
        secretfile.write_private_file(self.folder / "mech.env",
                                      "MECH_KEY=%s" % VALUE + chr(10) + "EXTRA=%s" % OTHER + chr(10))
        for flags in (("--check",), ()):
            code, output = self.sync(*flags)
            self.assertEqual(code, 1, flags)
            self.assertIn("one file holds one secret", output)
            self.assert_no_value_leaked(output, VALUE, OTHER)

    def test_a_multiline_vault_value_is_refused_before_writing(self):
        self.set_vault({REF: "first" + chr(10) + "second"})
        code, output = self.sync()
        self.assertEqual(code, 1)
        self.assertIn("spans lines", output)
        self.assertFalse((self.folder / "mech.env").exists())

    def test_a_carriage_return_or_other_line_break_in_a_value_is_refused(self):
        for value in (VALUE + chr(13), "first" + chr(11) + "second", "first" + chr(0x2028) + "second"):
            with self.subTest(value=repr(value[-8:])):
                self.setUp()
                self.set_vault({REF: value})
                code, output = self.sync()
                self.assertEqual(code, 1)
                self.assertIn("spans lines", output)
                self.assertFalse((self.folder / "mech.env").exists())

    @unittest.skipIf(os.name == "nt", "the wrapper rule is WSL and Linux only")
    def test_posix_refuses_bare_op_without_the_wrapper(self):
        saved = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(saved)))
        empty = Path(self.tmp.name) / "emptyhome"
        empty.mkdir()
        os.environ["HOME"] = str(empty)
        os.environ["PATH"] = str(empty)
        with self.assertRaises(sync.SyncError):
            sync.default_op()

    def test_check_lists_every_unreferenced_file_whatever_its_name(self):
        self.sync()
        for name in ("Extra.ENV", "new-key.txt"):
            secretfile.write_private_file(self.folder / name, "X=%s" % OTHER + chr(10))
        code, output = self.sync("--check")
        self.assertEqual(code, 1)
        self.assertIn("FAIL: Extra.ENV has no vault reference", output)
        self.assertIn("FAIL: new-key.txt has no vault reference", output)
        code, output = self.sync("--backup")
        self.assertIn("failed: new-key.txt: only a NAME=value file", output)
        self.assert_no_value_leaked(output, OTHER)

    def test_hidden_credential_files_count_too(self):
        self.sync()
        for name in (".env", ".service.env"):
            secretfile.write_private_file(self.folder / name, "X=%s" % OTHER + chr(10))
        code, output = self.sync("--check")
        self.assertEqual(code, 1)
        self.assertIn("FAIL: .env has no vault reference", output)
        self.assertIn("FAIL: .service.env has no vault reference", output)

    @unittest.skipIf(os.name == "nt", "Windows folders cannot hold A.env and a.env side by side")
    def test_backup_refuses_case_twins_before_any_vault_write(self):
        for name in ("A.env", "a.env"):
            secretfile.write_private_file(self.folder / name, "X=%s" % OTHER + chr(10))
        code, output = self.sync("--backup")
        self.assertEqual(code, 1)
        self.assertIn("differs from it only in case", output)
        self.assertEqual(self.vault(), {REF: VALUE})
        sync.load_template(self.template)  # still loadable

    @unittest.skipIf(os.name == "nt", "Windows folders cannot hold a.env and A.env side by side")
    def test_check_fails_on_a_case_twin_of_a_synced_file(self):
        self.sync()
        secretfile.write_private_file(self.folder / "MECH.env", "MECH_KEY=%s" % OTHER + chr(10))
        code, output = self.sync("--check")
        self.assertEqual(code, 1)
        self.assertIn("MECH.env has a twin", output)
        self.assert_no_value_leaked(output, VALUE, OTHER)

    @unittest.skipIf(os.name == "nt", "Windows folders cannot hold mech.env and MECH.env side by side")
    def test_rebuild_never_writes_beside_a_case_twin(self):
        secretfile.write_private_file(self.folder / "MECH.env", "MECH_KEY=%s" % OTHER + chr(10))
        code, output = self.sync()
        self.assertEqual(code, 1)
        self.assertIn("exists only as MECH.env", output)
        self.assertFalse((self.folder / "mech.env").exists())

    def test_a_template_comment_with_any_line_break_is_refused(self):
        data = json.loads(self.template.read_text(encoding="utf-8"))
        data["entries"][0]["comment"] = ["one" + chr(13) + "SECOND=sample"]
        self.template.write_text(json.dumps(data), encoding="utf-8")
        code, output = self.sync()
        self.assertEqual(code, 2)
        self.assertIn("comment", output)

    def test_backup_refuses_a_file_with_a_continuation_line(self):
        secretfile.write_private_file(self.folder / "multi.env", "TOKEN=first" + chr(10) + "second" + chr(10))
        code, output = self.sync("--backup")
        self.assertEqual(code, 1)
        self.assertIn("failed: multi.env: line 2", output)
        self.assertNotIn("op://Conclave/Conclave secret multi/credential", json.dumps(self.vault()))

    def test_a_vault_value_ending_in_a_newline_is_refused(self):
        self.set_vault({REF: VALUE + chr(10)})
        code, output = self.sync()
        self.assertEqual(code, 1)
        self.assertIn("spans lines", output)

    def test_the_bootstrap_under_another_case_is_never_backed_up(self):
        template = sync.load_template(self.template)
        (self.folder / "op-service-account-token.env").unlink()
        secretfile.write_private_file(self.folder / "OP-SERVICE-ACCOUNT-TOKEN.env",
                                      "OP_SERVICE_ACCOUNT_TOKEN=%s" % TOKEN + chr(10))
        self.assertEqual(sync.unreferenced(self.folder, template), [])

    def test_a_second_backup_is_refused_while_one_runs(self):
        with sync.backup_lock(self.template):
            code, output = self.sync("--backup")
        self.assertEqual(code, 2)
        self.assertIn("another --backup", output)
        self.assertEqual(self.sync("--backup")[0], 0)

    def test_a_lock_file_left_by_a_crashed_backup_blocks_nothing(self):
        Path(str(self.template) + ".lock").write_text("", encoding="utf-8")
        self.assertEqual(self.sync("--backup")[0], 0)

    def test_a_case_only_twin_of_the_bootstrap_is_refused(self):
        data = json.loads(self.template.read_text(encoding="utf-8"))
        data["entries"][0]["file"] = "OP-Service-Account-Token.env"
        self.template.write_text(json.dumps(data), encoding="utf-8")
        code, output = self.sync()
        self.assertEqual(code, 2)
        self.assertIn("bootstrap file", output)

    def test_the_bootstrap_may_not_be_anthropic_api_key(self):
        data = json.loads(self.template.read_text(encoding="utf-8"))
        data["bootstrap"]["variable"] = "ANTHROPIC_API_KEY"
        self.template.write_text(json.dumps(data), encoding="utf-8")
        code, output = self.sync()
        self.assertEqual(code, 2)
        self.assertIn("bootstrap", output)

    def test_a_looser_folder_is_refused(self):
        if os.name == "nt":
            import subprocess
            subprocess.run(["icacls", str(self.folder), "/grant", "*S-1-5-32-545:(OI)(CI)(R)"], check=True,
                           capture_output=True)
        else:
            os.chmod(self.folder, 0o755)
        code, output = self.sync("--check")
        self.assertEqual(code, 2)
        self.assertIn("refused", output)

    def test_the_template_refuses_anthropic_api_key(self):
        data = json.loads(self.template.read_text(encoding="utf-8"))
        data["entries"][0]["variable"] = "ANTHROPIC_API_KEY"
        self.template.write_text(json.dumps(data), encoding="utf-8")
        code, output = self.sync()
        self.assertEqual(code, 2)
        self.assertIn("not allowed", output)

    def test_the_checked_in_template_loads(self):
        data = sync.load_template(sync.TEMPLATE)
        files = {e["file"]: e["variable"] for e in data["entries"]}
        self.assertEqual(files["anthropic-mechanics.env"], "ANTHROPIC_API_KEY_MECHANICS")
        self.assertNotIn("ANTHROPIC_API_KEY", files.values())


class AclTest(unittest.TestCase):
    def test_icacls_listing_is_parsed_into_grantees(self):
        path = r"C:\Users\me\.conclave\secrets"
        listing = (path + " DESKTOP-1\\me:(OI)(CI)(F)\n"
                   "                              NT AUTHORITY\\SYSTEM:(I)(OI)(CI)(F)\n"
                   "                              Everyone:(DENY)(R)\n"
                   "\nSuccessfully processed 1 files; Failed processing 0 files\n")
        self.assertEqual(secretfile.acl_grantees(listing, path), ["DESKTOP-1\\me", "NT AUTHORITY\\SYSTEM"])

    def test_parse_env_keeps_values_exact_and_refuses_a_second_assignment(self):
        self.assertEqual(secretfile.parse_env("KEY= first  " + chr(10)), {"KEY": " first  "})
        self.assertNotEqual(secretfile.parse_env("KEY= first "), secretfile.parse_env("KEY=first"))
        with self.assertRaises(secretfile.SecretError):
            secretfile.parse_env("KEY=old" + chr(10) + "KEY=current" + chr(10))

    def test_parse_env_skips_comments_and_blank_lines_and_refuses_any_other_line(self):
        self.assertEqual(secretfile.parse_env("# a=b\n\nNAME=value\n"), {"NAME": "value"})
        for stray in ("NAME=first\nsecond\n", "NAME=v\n  OTHER = x\n"):
            with self.assertRaises(secretfile.SecretError):
                secretfile.parse_env(stray)


if __name__ == "__main__":
    unittest.main()
