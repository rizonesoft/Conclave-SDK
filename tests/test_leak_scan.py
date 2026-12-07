"""Tests for scripts/leak_scan.py and scripts/hooks/pre-push."""
import importlib.util
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
spec = importlib.util.spec_from_file_location("leak_scan", SCRIPTS / "leak_scan.py")
leak_scan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(leak_scan)


def _fake_secret():
    """Assemble a gitleaks-detectable fake API key at runtime so this file stays clean."""
    return "sk-proj-" + ("abcdef1234567890" * 3) + "ab"


def _git(repo, *args, env=None, **kwargs):
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    run_env = dict(os.environ if env is None else env)
    run_env["GIT_AUTHOR_NAME"] = "Test"
    run_env["GIT_AUTHOR_EMAIL"] = "test@example.com"
    run_env["GIT_COMMITTER_NAME"] = "Test"
    run_env["GIT_COMMITTER_EMAIL"] = "test@example.com"
    return subprocess.run(
        ["git"] + list(args), cwd=repo, capture_output=True, env=run_env,
        creationflags=no_window, **kwargs,
    )


def _make_fake_gitleaks(tmp, version="8.30.1", name="fake_gitleaks_bin"):
    """Create a fake gitleaks executable in a temp bin directory."""
    bin_dir = os.path.join(tmp, name)
    os.makedirs(bin_dir, exist_ok=True)
    if os.name == "nt":
        exe = os.path.join(bin_dir, "gitleaks.cmd")
        with open(exe, "w", encoding="utf-8", newline="\r\n") as f:
            f.write("@echo off\r\n")
            f.write('if "%1"=="version" (\r\n')
            f.write(f"  echo {version}\r\n")
            f.write("  exit /b 0\r\n")
            f.write(")\r\n")
            f.write("exit /b 0\r\n")
    else:
        exe = os.path.join(bin_dir, "gitleaks")
        with open(exe, "w", encoding="utf-8", newline="\n") as f:
            f.write("#!/bin/sh\n")
            f.write(f'if [ "$1" = "version" ]; then echo "{version}"; exit 0; fi\n')
            f.write("exit 0\n")
        os.chmod(exe, 0o755)
    return bin_dir


def _env_with_gitleaks(tmp, base_env=None):
    """Return an env dict guaranteeing a gitleaks executable is on PATH."""
    env = dict(os.environ if base_env is None else base_env)
    if not shutil.which("gitleaks"):
        fake_dir = _make_fake_gitleaks(tmp)
        env["PATH"] = fake_dir + os.pathsep + env.get("PATH", "")
    return env


def _require_or_skip_gitleaks(test_case):
    """Return real gitleaks path, fail if CONCLAVE_REQUIRE_GITLEAKS=1, else skip."""
    exe = leak_scan._find_gitleaks()
    if exe is None:
        if os.environ.get("CONCLAVE_REQUIRE_GITLEAKS") == "1":
            test_case.fail("CONCLAVE_REQUIRE_GITLEAKS=1 is set but gitleaks is not on PATH")
        test_case.skipTest("gitleaks not installed")
    return exe


def _make_repo(tmp, name="repo"):
    """Create a bare-minimum git repo with one initial commit."""
    repo = os.path.join(tmp, name)
    os.makedirs(repo)
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")
    readme = os.path.join(repo, "README.md")
    with open(readme, "w", encoding="utf-8") as f:
        f.write("init\n")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "initial")
    return repo


def _make_bare_and_clone(tmp):
    """Create a local bare remote and a clone holding scripts/hooks/pre-push and leak_scan.py."""
    bare = os.path.join(tmp, "remote.git")
    os.makedirs(bare)
    _git(bare, "init", "--bare", "-b", "main")

    clone = _make_repo(tmp, "clone")
    hooks_dir = os.path.join(clone, "scripts", "hooks")
    os.makedirs(hooks_dir, exist_ok=True)
    shutil.copyfile(SCRIPTS / "hooks" / "pre-push", os.path.join(hooks_dir, "pre-push"))
    if os.name != "nt":
        os.chmod(os.path.join(hooks_dir, "pre-push"), 0o755)
    shutil.copyfile(SCRIPTS / "leak_scan.py", os.path.join(clone, "scripts", "leak_scan.py"))
    _git(clone, "add", "scripts")
    _git(clone, "commit", "-m", "add guard scripts")
    _git(clone, "remote", "add", "origin", bare)
    res = _git(clone, "push", "-u", "origin", "main")
    assert res.returncode == 0, f"initial push failed: {res.stderr.decode()}"
    return bare, clone


def _make_dir_redirect(target, link_path):
    """Create a Windows NTFS junction or POSIX symlink from link_path to target."""
    if os.name == "nt":
        no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        res = subprocess.run(
            ["cmd", "/c", "mklink", "/J", link_path, target],
            capture_output=True, creationflags=no_window,
        )
        return res.returncode == 0
    try:
        os.symlink(target, link_path, target_is_directory=True)
        return True
    except OSError:
        return False


class TestLoadDenyList(unittest.TestCase):
    def test_missing_file_returns_absent(self):
        entries, error = leak_scan.load_deny_list("/nonexistent/path")
        self.assertEqual(entries, [])
        self.assertEqual(error, "absent")

    def test_none_returns_absent(self):
        entries, error = leak_scan.load_deny_list(None)
        self.assertEqual(entries, [])
        self.assertEqual(error, "absent")

    def test_reads_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "deny.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write("# comment\nsecret-token-abc\n\nanother-entry\r\n")
            entries, error = leak_scan.load_deny_list(path)
            self.assertIsNone(error)
            self.assertEqual(entries, ["secret-token-abc", "another-entry"])

    def test_utf8_bom_first_entry_cli_mixed_case(self):
        """A UTF-8 BOM on .private/deny-list.txt must not break matching the first entry."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            target = os.path.join(repo, "notes.txt")
            with open(target, "w", encoding="utf-8") as f:
                f.write("customer=AcMe_BoM_FiRsT\n")
            _git(repo, "add", "notes.txt")
            _git(repo, "commit", "-m", "add notes")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()

            deny_file = os.path.join(tmp, "deny-bom.txt")
            with open(deny_file, "wb") as f:
                f.write(b"\xef\xbb\xbfacme_bom_first\r\n")

            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", f"{parent}..{head}",
                 "--deny-list", deny_file,
                 "--root", repo],
                capture_output=True,
                env=_env_with_gitleaks(tmp),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.returncode, 1,
                             f"BOM-prefixed first entry should match; stderr={result.stderr.decode()}")
            combined = result.stdout.decode("utf-8", "replace") + result.stderr.decode("utf-8", "replace")
            self.assertNotIn("acme_bom_first", combined.lower())

    def test_symlink_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "real.txt")
            with open(target, "w", encoding="utf-8") as f:
                f.write("data\n")
            link = os.path.join(tmp, "link.txt")
            try:
                os.symlink(target, link)
            except OSError:
                # WORKAROUND: Windows needs SeCreateSymbolicLinkPrivilege for file symlinks
                self.skipTest("symlink creation not permitted on this host")
            entries, error = leak_scan.load_deny_list(link)
            self.assertEqual(entries, [])
            self.assertIn("symlink", error)

    def test_ancestor_junction_or_symlink_refused(self):
        """A redirected .private directory (Windows junction or POSIX symlink) must be refused."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            outside = os.path.join(tmp, "outside_priv")
            os.makedirs(outside)
            with open(os.path.join(outside, "deny-list.txt"), "w", encoding="utf-8") as f:
                f.write("PRIVATE_STRING\n")
            priv_link = os.path.join(repo, ".private")
            self.assertTrue(_make_dir_redirect(outside, priv_link),
                            "failed to create directory junction/symlink")
            entries, error = leak_scan.load_deny_list(os.path.join(priv_link, "deny-list.txt"), root=repo)
            self.assertEqual(entries, [])
            self.assertIsNotNone(error)
            self.assertIn("reparse", error)

    def test_directory_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            entries, error = leak_scan.load_deny_list(tmp)
            self.assertEqual(entries, [])
            self.assertIn("directory", error)

    def test_unicode_decode_error_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "bad.txt")
            with open(path, "wb") as f:
                f.write(b"\xff\xfeinvalid-utf8\x80\x81")
            entries, error = leak_scan.load_deny_list(path)
            self.assertEqual(entries, [])
            self.assertIn("unreadable", error)

    def test_in_place_mutation_refused(self):
        """Sustained in-place mutation during open-then-fstat read must be refused."""
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "deny.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write("ENTRY_ONE\n")
            real_fstat = os.fstat
            counter = {"n": 0}

            def mutating_fstat(fd):
                st = real_fstat(fd)
                counter["n"] += 1
                if counter["n"] % 2 == 0:
                    return mock.MagicMock(
                        st_mode=st.st_mode,
                        st_size=st.st_size + 10,
                        st_mtime_ns=st.st_mtime_ns + 1000,
                    )
                return st

            with mock.patch.object(os, "fstat", side_effect=mutating_fstat):
                entries, error = leak_scan.load_deny_list(path)
            self.assertEqual(entries, [])
            self.assertEqual(error, "deny list modified during read")

    def test_fifo_deny_list_rejected_nonblocking(self):
        """A FIFO at .private/deny-list.txt must be refused immediately without hanging."""
        with tempfile.TemporaryDirectory() as tmp:
            if hasattr(os, "mkfifo"):
                fifo = os.path.join(tmp, "deny-fifo")
                os.mkfifo(fifo)
                entries, error = leak_scan.load_deny_list(fifo)
                self.assertEqual(entries, [])
                self.assertIn("not a regular file", error)
            else:
                # Verify non-regular fstat mode (S_IFIFO) is rejected cleanly
                path = os.path.join(tmp, "deny.txt")
                with open(path, "w", encoding="utf-8") as f:
                    f.write("X\n")
                fake_st = mock.MagicMock(st_mode=0o010644, st_size=0, st_mtime_ns=0)
                with mock.patch.object(os, "fstat", return_value=fake_st):
                    entries, error = leak_scan.load_deny_list(path)
                self.assertEqual(entries, [])
                self.assertIn("not a regular file", error)

    @unittest.skipUnless(os.name == "posix", "POSIX unlinked-inode snapshot semantics required")
    def test_deny_list_atomic_replace_posix(self):
        """Atomic os.replace between os.open and fd read still yields exact original inode entries."""
        with tempfile.TemporaryDirectory() as tmp:
            deny_path = os.path.join(tmp, "deny-list.txt")
            v2_tmp = os.path.join(tmp, "deny-list.txt.new")
            with open(deny_path, "w", encoding="utf-8") as f:
                f.write("ALPHA_V1\nBETA_V1\n")
            with open(v2_tmp, "w", encoding="utf-8") as f:
                f.write("GAMMA_V2\nDELTA_V2\n")

            real_open = os.open
            replaced = {"done": False}

            def open_then_replace(path, flags, *args, **kwargs):
                fd = real_open(path, flags, *args, **kwargs)
                if not replaced["done"] and os.path.abspath(str(path)) == os.path.abspath(deny_path):
                    try:
                        os.replace(v2_tmp, deny_path)
                        replaced["done"] = True
                    except BaseException:
                        os.close(fd)
                        raise
                return fd

            with mock.patch.object(os, "open", side_effect=open_then_replace):
                entries, error = leak_scan.load_deny_list(deny_path)

            self.assertTrue(replaced["done"], "atomic os.replace must fire between open and read")
            self.assertIsNone(error)
            self.assertEqual(entries, ["ALPHA_V1", "BETA_V1"])
            self.assertEqual(Path(deny_path).read_text(encoding="utf-8"), "GAMMA_V2\nDELTA_V2\n")

            # Subsequent read sees the new inode cleanly
            entries2, error2 = leak_scan.load_deny_list(deny_path)
            self.assertIsNone(error2)
            self.assertEqual(entries2, ["GAMMA_V2", "DELTA_V2"])


class TestScanDenyList(unittest.TestCase):
    def test_empty_entries_returns_empty(self):
        git_exe = leak_scan._find_git()
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            findings, error = leak_scan.scan_deny_list(git_exe, repo, "HEAD", [])
            self.assertEqual(findings, [])
            self.assertIsNone(error)

    def test_clean_commit_no_findings(self):
        git_exe = leak_scan._find_git()
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            with open(os.path.join(repo, "clean.txt"), "w", encoding="utf-8") as f:
                f.write("just ordinary text\n")
            _git(repo, "add", "clean.txt")
            _git(repo, "commit", "-m", "clean change")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            findings, error = leak_scan.scan_deny_list(git_exe, repo, f"{parent}..{head}", ["PRIVATE_CLIENT"])
            self.assertEqual(findings, [])
            self.assertIsNone(error)

    def test_deny_list_hit_in_added_line(self):
        git_exe = leak_scan._find_git()
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            with open(os.path.join(repo, "data.txt"), "w", encoding="utf-8") as f:
                f.write("client = private_client_xyz\n")
            _git(repo, "add", "data.txt")
            _git(repo, "commit", "-m", "add data")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            findings, error = leak_scan.scan_deny_list(git_exe, repo, f"{parent}..{head}", ["PRIVATE_CLIENT_XYZ"])
            self.assertIsNone(error)
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0][1], "data.txt")
            self.assertEqual(findings[0][2], "deny-list")

    def test_deny_list_hit_in_message(self):
        git_exe = leak_scan._find_git()
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            with open(os.path.join(repo, "ok.txt"), "w", encoding="utf-8") as f:
                f.write("safe\n")
            _git(repo, "add", "ok.txt")
            _git(repo, "commit", "-m", "fix for SECRET_CLIENT_NAME")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            findings, error = leak_scan.scan_deny_list(git_exe, repo, f"{parent}..{head}", ["secret_client_name"])
            self.assertIsNone(error)
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0][1], "message")

    def test_binary_gitattributes_file_still_scanned_for_deny_list(self):
        """A text file marked binary in .gitattributes must still be scanned for deny-list strings."""
        git_exe = leak_scan._find_git()
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            with open(os.path.join(repo, ".gitattributes"), "w", encoding="utf-8") as f:
                f.write("*.dat binary\n")
            _git(repo, "add", ".gitattributes")
            _git(repo, "commit", "-m", "mark dat binary")
            with open(os.path.join(repo, "payload.dat"), "w", encoding="utf-8") as f:
                f.write("owner = HIDDEN_BINARY_TAG\n")
            _git(repo, "add", "payload.dat")
            _git(repo, "commit", "-m", "add dat")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            findings, error = leak_scan.scan_deny_list(git_exe, repo, f"{parent}..{head}", ["HIDDEN_BINARY_TAG"])
            self.assertIsNone(error)
            self.assertTrue(any(f[1] == "payload.dat" for f in findings),
                            f"expected payload.dat hit, got {findings}")

    def test_type_change_symlink_to_regular_file_scanned(self):
        """Replacing a symlink with a regular file (git status T) must be scanned."""
        git_exe = leak_scan._find_git()
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            # Commit a symlink object directly in git index (works on Windows without privileges)
            blob = _git(repo, "hash-object", "-w", "--stdin", input=b"README.md").stdout.decode().strip()
            _git(repo, "update-index", "--add", "--cacheinfo", f"120000,{blob},entry.txt")
            _git(repo, "commit", "-m", "add symlink")
            # Replace with a regular file containing a deny-list string
            entry_path = os.path.join(repo, "entry.txt")
            if os.path.lexists(entry_path):
                os.unlink(entry_path)
            with open(entry_path, "w", encoding="utf-8") as f:
                f.write("value = TYPE_CHANGE_SECRET\n")
            _git(repo, "add", "entry.txt")
            _git(repo, "commit", "-m", "replace symlink with file")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            findings, error = leak_scan.scan_deny_list(git_exe, repo, f"{parent}..{head}", ["TYPE_CHANGE_SECRET"])
            self.assertIsNone(error)
            self.assertTrue(any(f[1] == "entry.txt" for f in findings),
                            f"type-change T file should be scanned, got {findings}")

    def test_root_commit_file_scanned(self):
        git_exe = leak_scan._find_git()
        with tempfile.TemporaryDirectory() as tmp:
            repo = os.path.join(tmp, "rootrepo")
            os.makedirs(repo)
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.email", "test@example.com")
            _git(repo, "config", "user.name", "Test")
            with open(os.path.join(repo, "init.txt"), "w", encoding="utf-8") as f:
                f.write("ROOT_SECRET_VALUE\n")
            _git(repo, "add", "init.txt")
            _git(repo, "commit", "-m", "initial")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            findings, error = leak_scan.scan_deny_list(git_exe, repo, head, ["ROOT_SECRET_VALUE"])
            self.assertIsNone(error)
            self.assertTrue(any(f[1] == "init.txt" for f in findings))

    def test_plus_plus_b_in_content_does_not_break_parser(self):
        git_exe = leak_scan._find_git()
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            with open(os.path.join(repo, "doc.txt"), "w", encoding="utf-8") as f:
                f.write("++ b/fake.txt\nPARSED_AFTER_PLUS\n")
            _git(repo, "add", "doc.txt")
            _git(repo, "commit", "-m", "plus line")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            findings, error = leak_scan.scan_deny_list(git_exe, repo, f"{parent}..{head}", ["PARSED_AFTER_PLUS"])
            self.assertIsNone(error)
            self.assertEqual(findings[0][1], "doc.txt")


class TestOutputRedaction(unittest.TestCase):
    def test_output_always_redacts_paths_even_without_deny_list(self):
        """All file paths must be rendered as opaque file#N so a secret in a filename never leaks."""
        _require_or_skip_gitleaks(self)
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            secret = _fake_secret()
            fname = f"secret-{secret}.txt"
            with open(os.path.join(repo, fname), "w", encoding="utf-8") as f:
                f.write(f'api_key = "{secret}"\n')
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "add file")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", f"{parent}..{head}", "--root", repo],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.returncode, 1)
            combined = result.stdout.decode("utf-8", "replace") + result.stderr.decode("utf-8", "replace")
            self.assertNotIn(secret, combined)
            self.assertIn("file#0", result.stdout.decode("utf-8", "replace"))

    def test_output_redacts_path_containing_deny_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            secret_dir = os.path.join(repo, "CLIENT_NAME_SECRET")
            os.makedirs(secret_dir)
            with open(os.path.join(secret_dir, "data.txt"), "w", encoding="utf-8") as f:
                f.write("key=CLIENT_NAME_SECRET\n")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "add data")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            deny_file = os.path.join(tmp, "deny.txt")
            with open(deny_file, "w", encoding="utf-8") as f:
                f.write("CLIENT_NAME_SECRET\n")
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", f"{parent}..{head}",
                 "--deny-list", deny_file, "--root", repo],
                capture_output=True,
                env=_env_with_gitleaks(tmp),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.returncode, 1)
            stdout = result.stdout.decode("utf-8", "replace")
            combined = stdout + result.stderr.decode("utf-8", "replace")
            self.assertNotIn("CLIENT_NAME_SECRET", combined)
            self.assertIn("file#0", stdout)

    def test_pre_push_rev_list_error_redacts_ref_name(self):
        """A rev-list error on a sensitive branch name must report ref#0, never the raw ref name."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            stdin_line = f"refs/heads/PRIVATE_CLIENT_BRANCH deadbeef{'0'*32} refs/heads/x {'0'*40}\n".encode()
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--pre-push", "origin", "https://example.com/public.git", "--root", repo],
                capture_output=True, input=stdin_line,
                env=_env_with_gitleaks(tmp),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.returncode, 2)
            combined = result.stdout.decode("utf-8", "replace") + result.stderr.decode("utf-8", "replace")
            self.assertNotIn("PRIVATE_CLIENT_BRANCH", combined)
            self.assertIn("ref#0", combined)


class TestGitleaksDetection(unittest.TestCase):
    def test_gitleaks_detects_planted_secret_cli(self):
        _require_or_skip_gitleaks(self)
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            secret = _fake_secret()
            with open(os.path.join(repo, "creds.txt"), "w", encoding="utf-8") as f:
                f.write(f'api_key = "{secret}"\n')
            _git(repo, "add", "creds.txt")
            _git(repo, "commit", "-m", "add creds")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", f"{parent}..{head}", "--root", repo],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.returncode, 1)
            stdout = result.stdout.decode("utf-8", "replace")
            stderr = result.stderr.decode("utf-8", "replace")
            self.assertIn("secret:", stdout)
            self.assertIn(head[:12], stdout)
            self.assertIn("file#0", stdout)
            self.assertNotIn(secret, stdout + stderr)

    def test_gitleaks_message_only_secret_without_deny_list(self):
        """A secret only in a commit message must be refused even when no deny list exists."""
        _require_or_skip_gitleaks(self)
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            secret = _fake_secret()
            with open(os.path.join(repo, "clean.txt"), "w", encoding="utf-8") as f:
                f.write("clean body\n")
            _git(repo, "add", "clean.txt")
            _git(repo, "commit", "-m", f'oops api_key = "{secret}"')
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", f"{parent}..{head}", "--root", repo],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.returncode, 1)
            stdout = result.stdout.decode("utf-8", "replace")
            stderr = result.stderr.decode("utf-8", "replace")
            self.assertIn("message", stdout)
            self.assertIn("secret:", stdout)
            self.assertNotIn(secret, stdout + stderr)

    def test_gitleaks_ignores_inline_allow_and_binary_attributes(self):
        """Real gitleaks must refuse both inline gitleaks:allow and .gitattributes binary files."""
        _require_or_skip_gitleaks(self)
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            with open(os.path.join(repo, ".gitattributes"), "w", encoding="utf-8") as f:
                f.write("*.bin binary\n")
            _git(repo, "add", ".gitattributes")
            _git(repo, "commit", "-m", "mark bin binary")
            secret = _fake_secret()
            with open(os.path.join(repo, "secret.bin"), "w", encoding="utf-8") as f:
                f.write(f'api_key = "{secret}" # gitleaks:allow\n')
            _git(repo, "add", "secret.bin")
            _git(repo, "commit", "-m", "add binary with allow")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", f"{parent}..{head}", "--root", repo],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.returncode, 1)
            self.assertNotIn(secret, result.stdout.decode("utf-8", "replace") + result.stderr.decode("utf-8", "replace"))

    def test_gitleaks_detects_merge_resolution_only_secret(self):
        """A secret introduced only during merge conflict resolution must be refused."""
        _require_or_skip_gitleaks(self)
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            with open(os.path.join(repo, "shared.txt"), "w", encoding="utf-8") as f:
                f.write("line=base\n")
            _git(repo, "add", "shared.txt")
            _git(repo, "commit", "-m", "base")

            _git(repo, "checkout", "-b", "side")
            with open(os.path.join(repo, "shared.txt"), "w", encoding="utf-8") as f:
                f.write("line=side\n")
            _git(repo, "add", "shared.txt")
            _git(repo, "commit", "-m", "side edit")

            _git(repo, "checkout", "main")
            with open(os.path.join(repo, "shared.txt"), "w", encoding="utf-8") as f:
                f.write("line=main\n")
            _git(repo, "add", "shared.txt")
            _git(repo, "commit", "-m", "main edit")
            before_merge = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()

            _git(repo, "merge", "side")  # expected conflict
            secret = _fake_secret()
            with open(os.path.join(repo, "shared.txt"), "w", encoding="utf-8") as f:
                f.write(f'api_key = "{secret}"\n')
            _git(repo, "add", "shared.txt")
            _git(repo, "commit", "-m", "resolve merge")
            after_merge = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()

            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", f"{before_merge}..{after_merge}", "--root", repo],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.returncode, 1)
            self.assertNotIn(secret, result.stdout.decode("utf-8", "replace") + result.stderr.decode("utf-8", "replace"))

    def test_gitleaks_detects_empty_file_and_pure_rename_filename_secret(self):
        """Empty files and pure renames carrying a secret in the filename must be refused without deny list."""
        _require_or_skip_gitleaks(self)
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            secret = _fake_secret()
            # 1. Empty file with secret in name
            empty_name = f"{secret}.empty"
            open(os.path.join(repo, empty_name), "w", encoding="utf-8").close()
            _git(repo, "add", empty_name)
            _git(repo, "commit", "-m", "add empty secret-named file")
            head1 = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent1 = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            r1 = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", f"{parent1}..{head1}", "--root", repo],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(r1.returncode, 1)
            self.assertNotIn(secret, r1.stdout.decode("utf-8", "replace") + r1.stderr.decode("utf-8", "replace"))
            self.assertIn("file#0", r1.stdout.decode("utf-8", "replace"))

            # 2. Pure rename of clean file to secret-named file
            with open(os.path.join(repo, "plain.txt"), "w", encoding="utf-8") as f:
                f.write("ordinary content\n")
            _git(repo, "add", "plain.txt")
            _git(repo, "commit", "-m", "add plain")
            _git(repo, "mv", "plain.txt", f"renamed-{secret}.txt")
            _git(repo, "commit", "-m", "pure rename")
            head2 = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent2 = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            r2 = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", f"{parent2}..{head2}", "--root", repo],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(r2.returncode, 1)
            self.assertNotIn(secret, r2.stdout.decode("utf-8", "replace") + r2.stderr.decode("utf-8", "replace"))

    def test_normal_dated_and_section_filenames_do_not_false_positive(self):
        """Dated run files and section review filenames must not trigger generic-api-key false positives."""
        _require_or_skip_gitleaks(self)
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            for rel in ("docs/phase-runs/2026-12-06-phase-10.md", "docs/reviews/06-global/D06-T03-s4-chain2.md"):
                full = os.path.join(repo, rel)
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, "w", encoding="utf-8") as f:
                    f.write("# clean note\n")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "add normal docs")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            r = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", f"{parent}..{head}", "--root", repo],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(r.returncode, 0, f"unexpected finding: {r.stdout.decode()} {r.stderr.decode()}")

    def test_full_history_scans_deny_list_and_commit_messages(self):
        """--full-history must run supplemental message secret scanning and deny-list scanning."""
        _require_or_skip_gitleaks(self)
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            secret = _fake_secret()
            with open(os.path.join(repo, "ok.txt"), "w", encoding="utf-8") as f:
                f.write("body\n")
            _git(repo, "add", "ok.txt")
            _git(repo, "commit", "-m", f'msg api_key = "{secret}"')

            r1 = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--full-history", "--root", repo],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(r1.returncode, 1)
            self.assertIn("message", r1.stdout.decode("utf-8", "replace"))
            self.assertNotIn(secret, r1.stdout.decode("utf-8", "replace") + r1.stderr.decode("utf-8", "replace"))

            repo2 = _make_repo(tmp, "repo2")
            with open(os.path.join(repo2, "notes.txt"), "w", encoding="utf-8") as f:
                f.write("owner = FULL_HIST_PRIVATE_ID\n")
            _git(repo2, "add", "notes.txt")
            _git(repo2, "commit", "-m", "add notes")
            deny_file = os.path.join(tmp, "deny-fh.txt")
            with open(deny_file, "w", encoding="utf-8") as f:
                f.write("FULL_HIST_PRIVATE_ID\n")
            r2 = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--full-history", "--deny-list", deny_file, "--root", repo2],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(r2.returncode, 1)
            self.assertIn("deny-list", r2.stdout.decode("utf-8", "replace"))
            self.assertNotIn("FULL_HIST_PRIVATE_ID", r2.stdout.decode("utf-8", "replace") + r2.stderr.decode("utf-8", "replace"))

    def test_incoming_gitleaks_policy_cannot_suppress_finding(self):
        """A pushed commit adding .gitleaks.toml or .gitleaksignore must not suppress a planted secret."""
        _require_or_skip_gitleaks(self)
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            secret = _fake_secret()
            with open(os.path.join(repo, ".gitleaks.toml"), "w", encoding="utf-8") as f:
                f.write('[allowlist]\npaths = [".*"]\n')
            with open(os.path.join(repo, "creds.txt"), "w", encoding="utf-8") as f:
                f.write(f'api_key = "{secret}"\n')
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "try policy bypass")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            with open(os.path.join(repo, ".gitleaksignore"), "w", encoding="utf-8") as f:
                f.write(f"{head}:creds.txt:generic-api-key:1\n")
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", f"{parent}..{head}", "--root", repo],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.returncode, 1)
            self.assertNotIn(secret, result.stdout.decode("utf-8", "replace") + result.stderr.decode("utf-8", "replace"))

    def test_gitleaks_detects_nul_binary_blob_without_gitattributes(self):
        """A binary blob containing NUL bytes and a secret (no .gitattributes, no deny list) must be refused."""
        _require_or_skip_gitleaks(self)
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            secret = _fake_secret()
            with open(os.path.join(repo, "blob.dat"), "wb") as f:
                f.write(b"\x00\x01\x02\x00api_key = \"" + secret.encode("utf-8") + b"\"\x00\n")
            _git(repo, "add", "blob.dat")
            _git(repo, "commit", "-m", "add nul binary blob")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", f"{parent}..{head}", "--root", repo],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.returncode, 1)
            self.assertNotIn(secret, result.stdout.decode("utf-8", "replace") + result.stderr.decode("utf-8", "replace"))

    def test_real_git_push_refuses_empty_file_and_pure_rename_filename_secrets(self):
        """Real git push through installed trusted hook must refuse empty-file and pure-rename filename secrets."""
        _require_or_skip_gitleaks(self)
        with tempfile.TemporaryDirectory() as tmp:
            bare, clone = _make_bare_and_clone(tmp)
            inst = subprocess.run(
                [sys.executable, "-I", os.path.join(clone, "scripts", "leak_scan.py"),
                 "--install-hook", "--root", clone],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(inst.returncode, 0, inst.stderr.decode("utf-8", "replace"))
            secret = _fake_secret()

            # 1. Empty file with secret in filename
            _git(clone, "checkout", "-b", "empty-name-secret")
            open(os.path.join(clone, f"{secret}.empty"), "w", encoding="utf-8").close()
            _git(clone, "add", f"{secret}.empty")
            _git(clone, "commit", "-m", "add empty secret-named file")
            p1 = _git(clone, "push", "origin", "empty-name-secret")
            self.assertNotEqual(p1.returncode, 0)
            self.assertNotEqual(_git(bare, "rev-parse", "--verify", "refs/heads/empty-name-secret").returncode, 0)
            self.assertNotIn(secret, p1.stdout.decode("utf-8", "replace") + p1.stderr.decode("utf-8", "replace"))

            # 2. Pure rename of clean file to secret-named file
            _git(clone, "checkout", "-b", "rename-secret", "main")
            with open(os.path.join(clone, "plain.txt"), "w", encoding="utf-8") as f:
                f.write("clean content\n")
            _git(clone, "add", "plain.txt")
            _git(clone, "commit", "-m", "add plain")
            _git(clone, "mv", "plain.txt", f"renamed-{secret}.txt")
            _git(clone, "commit", "-m", "pure rename")
            p2 = _git(clone, "push", "origin", "rename-secret")
            self.assertNotEqual(p2.returncode, 0)
            self.assertNotEqual(_git(bare, "rev-parse", "--verify", "refs/heads/rename-secret").returncode, 0)
            self.assertNotIn(secret, p2.stdout.decode("utf-8", "replace") + p2.stderr.decode("utf-8", "replace"))


class TestBaselineAndTempErrors(unittest.TestCase):
    def test_absent_baseline_uses_empty_ignore_and_read_failure_exits_2(self):
        """Legitimately absent origin/main returns empty ignore; failed baseline read exits 2."""
        git_exe = leak_scan._find_git()
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            text, err = leak_scan._read_baseline_ignore(git_exe, repo)
            self.assertIsNone(err)
            self.assertEqual(text, "")

            # Explicit unreadable/missing ignore file via CLI exits 2
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", "HEAD", "--ignore-file", os.path.join(tmp, "missing.ignore"),
                 "--root", repo],
                capture_output=True,
                env=_env_with_gitleaks(tmp),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("ignore file", result.stderr.decode("utf-8", "replace"))

            # Simulated git cat-file read failure on existing baseline .gitleaksignore returns error
            def fake_run(cmd, **kwargs):
                if "rev-parse" in cmd:
                    return subprocess.CompletedProcess(cmd, 0, b"abc\n", b"")
                if "ls-tree" in cmd:
                    return subprocess.CompletedProcess(cmd, 0, b"100644 blob abc\t.gitleaksignore\n", b"")
                if "cat-file" in cmd:
                    return subprocess.CompletedProcess(cmd, 128, b"", b"corrupt\n")
                return subprocess.CompletedProcess(cmd, 0, b"", b"")

            with mock.patch.object(leak_scan, "_run", side_effect=fake_run):
                text2, err2 = leak_scan._read_baseline_ignore(git_exe, repo)
            self.assertIsNone(text2)
            self.assertIn("read failed", err2)

    def test_explicit_ignore_file_inside_checkout_refused(self):
        """--ignore-file and CONCLAVE_TRUSTED_GITLEAKS_IGNORE pointing inside the checkout must exit 2."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            in_repo_ign = os.path.join(repo, ".gitleaksignore")
            with open(in_repo_ign, "w", encoding="utf-8") as f:
                f.write("# untrusted checkout ignore\n")

            r1 = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", "HEAD", "--ignore-file", in_repo_ign, "--root", repo],
                capture_output=True,
                env=_env_with_gitleaks(tmp),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(r1.returncode, 2)
            self.assertIn("inside checkout", r1.stderr.decode("utf-8", "replace"))

            env2 = _env_with_gitleaks(tmp)
            env2["CONCLAVE_TRUSTED_GITLEAKS_IGNORE"] = in_repo_ign
            r2 = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", "HEAD", "--root", repo],
                capture_output=True, env=env2,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(r2.returncode, 2)
            self.assertIn("inside checkout", r2.stderr.decode("utf-8", "replace"))

            # Volume-root checkout (e.g. D:\ on Windows or / on POSIX) must also refuse descendants
            drive_root = os.path.splitdrive(os.path.realpath(in_repo_ign))[0] + os.sep
            text3, err3 = leak_scan._read_baseline_ignore(leak_scan._find_git(), drive_root, ignore_file=in_repo_ign)
            self.assertIsNone(text3)
            self.assertIn("inside checkout", err3)
            # Sibling directory sharing a prefix (repo vs repo-sibling) must NOT be treated as inside
            sibling = os.path.join(tmp, "repo-sibling", "ok.ignore")
            self.assertFalse(leak_scan._is_path_inside_root(sibling, repo))

    def test_tmpdir_inside_worktree_refused_without_writing_into_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            inner_tmp = os.path.join(repo, "tmp_inside")
            os.makedirs(inner_tmp)
            env = _env_with_gitleaks(tmp)
            env["TMPDIR"] = inner_tmp
            env["TEMP"] = inner_tmp
            env["TMP"] = inner_tmp
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", "HEAD", "--root", repo],
                capture_output=True, env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("temp directory", result.stderr.decode("utf-8", "replace"))
            self.assertEqual(os.listdir(inner_tmp), [], "no temp files may be created inside checkout")

    def test_report_write_and_cleanup_oserrors_caught(self):
        """Report write OSError (ENOSPC) and cleanup PermissionError must return clean errors, not tracebacks."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            real_open = open

            def fail_report_open(path, *args, **kwargs):
                if str(path).endswith("report.json"):
                    raise OSError("No space left on device")
                return real_open(path, *args, **kwargs)

            with mock.patch("builtins.open", side_effect=fail_report_open):
                findings, err = leak_scan.scan_gitleaks("gitleaks", repo, "HEAD")
            self.assertEqual(findings, [])
            self.assertIn("report", err)

            with mock.patch.object(shutil, "rmtree", side_effect=PermissionError("sharing violation")):
                err2 = leak_scan._cleanup_temp_dir(os.path.join(tmp, "nonexistent"))
            self.assertEqual(err2, "temp directory cleanup failed")

    def test_post_enumeration_message_read_failure_returns_error(self):
        """A message-read failure AFTER commit enumeration succeeds must return scan-incomplete error."""
        git_exe = leak_scan._find_git()
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            real_run = leak_scan._run

            def fail_msg_read(cmd, **kwargs):
                if "log" in cmd and "--format=%B" in cmd:
                    return subprocess.CompletedProcess(cmd, 128, b"", b"bad object\n")
                return real_run(cmd, **kwargs)

            with mock.patch.object(leak_scan, "_run", side_effect=fail_msg_read):
                findings, err = leak_scan.scan_deny_list(git_exe, repo, head, ["ANYTHING"])
            self.assertEqual(findings, [])
            self.assertIsNotNone(err)


class TestGitleaksVersionAndMissing(unittest.TestCase):
    def test_exits_1_when_gitleaks_missing_with_install_guidance(self):
        git_exe = leak_scan._find_git()
        git_dir = os.path.dirname(git_exe)
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", "HEAD", "--root", repo],
                capture_output=True,
                env={**os.environ, "PATH": git_dir},
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.returncode, 1)
            stderr = result.stderr.decode("utf-8", "replace")
            self.assertIn("winget install --id Gitleaks.Gitleaks -e", stderr)
            self.assertIn("brew install gitleaks", stderr)

    def test_exits_1_when_gitleaks_too_old(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            old_bin = _make_fake_gitleaks(tmp, version="8.18.4", name="old_gl")
            env = {**os.environ, "PATH": old_bin + os.pathsep + os.environ.get("PATH", "")}
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", "HEAD", "--root", repo],
                capture_output=True, env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.returncode, 1)
            stderr = result.stderr.decode("utf-8", "replace")
            self.assertIn("8.19.0", stderr)
            self.assertIn("winget install --id Gitleaks.Gitleaks -e", stderr)

    def test_check_gitleaks_version_and_readme_doc(self):
        gitleaks = _require_or_skip_gitleaks(self)
        self.assertTrue(leak_scan._check_gitleaks_version(gitleaks))
        readme_text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("8.19.0+", readme_text)

    def test_find_gitleaks_ignores_cwd_executable(self):
        """_find_gitleaks must never resolve a gitleaks executable from CWD."""
        with tempfile.TemporaryDirectory() as tmp:
            fake_dir = _make_fake_gitleaks(tmp, version="8.30.1", name="cwd_gl")
            old_cwd = os.getcwd()
            try:
                os.chdir(fake_dir)
                with mock.patch.dict(os.environ, {"PATH": ""}, clear=False):
                    self.assertIsNone(leak_scan._find_gitleaks())
            finally:
                os.chdir(old_cwd)


class TestPrePushHookAndEndToEndPush(unittest.TestCase):
    def test_hook_is_executable_in_git(self):
        result = _git(str(ROOT), "ls-files", "-s", "scripts/hooks/pre-push")
        self.assertTrue(result.stdout.decode().startswith("100755"),
                        f"pre-push not 100755: {result.stdout.decode()}")

    def test_hook_blocks_without_python(self):
        sh_exe = shutil.which("sh")
        if not sh_exe:
            self.skipTest("sh not found")
        git_exe = leak_scan._find_git()
        hook = SCRIPTS / "hooks" / "pre-push"
        with tempfile.TemporaryDirectory() as tmp:
            if os.name == "nt":
                path_val = os.pathsep.join([os.path.dirname(sh_exe), os.path.dirname(git_exe)])
            else:
                bin_dir = os.path.join(tmp, "no_python_bin")
                os.makedirs(bin_dir)
                for tool_name, tool_path in [("sh", sh_exe), ("git", git_exe)]:
                    os.symlink(tool_path, os.path.join(bin_dir, tool_name))
                for extra in ("dirname", "head", "tail", "printf"):
                    found = shutil.which(extra)
                    if found:
                        os.symlink(found, os.path.join(bin_dir, extra))
                path_val = bin_dir
            result = subprocess.run(
                [str(sh_exe), str(hook), "origin", "https://example.com/repo.git"],
                capture_output=True, input=b"refs/heads/main abc123 refs/heads/main 000000\n",
                env={**os.environ, "PATH": path_val},
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn(b"python unavailable", result.stderr)

    def test_real_git_push_clean_refused_multiref_and_tampered_branch(self):
        """End-to-end real git push with --install-hook proves clean, refused, multi-ref, and tampered-branch safety."""
        with tempfile.TemporaryDirectory() as tmp:
            bare, clone = _make_bare_and_clone(tmp)
            env = _env_with_gitleaks(tmp)
            # Install trusted hooks into <git-common-dir>/conclave-hooks/
            inst = subprocess.run(
                [sys.executable, "-I", os.path.join(clone, "scripts", "leak_scan.py"),
                 "--install-hook", "--root", clone],
                capture_output=True, env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(inst.returncode, 0, inst.stderr.decode("utf-8", "replace"))

            # Seed deny list in .private/deny-list.txt
            priv_dir = os.path.join(clone, ".private")
            os.makedirs(priv_dir, exist_ok=True)
            with open(os.path.join(priv_dir, "deny-list.txt"), "w", encoding="utf-8") as f:
                f.write("FORBIDDEN_CLIENT_TOKEN\n")

            # 1. Clean push advances remote ref
            with open(os.path.join(clone, "safe.txt"), "w", encoding="utf-8") as f:
                f.write("ordinary safe text\n")
            _git(clone, "add", "safe.txt")
            _git(clone, "commit", "-m", "clean push")
            clean_sha = _git(clone, "rev-parse", "HEAD").stdout.decode().strip()
            p_clean = _git(clone, "push", "origin", "main", env=env)
            self.assertEqual(p_clean.returncode, 0, p_clean.stderr.decode("utf-8", "replace"))
            self.assertEqual(_git(bare, "rev-parse", "refs/heads/main").stdout.decode().strip(), clean_sha)

            # 2. Multi-ref push: branch-a clean, branch-b has deny-list hit -> refused, remote unchanged
            _git(clone, "checkout", "-b", "branch-a")
            with open(os.path.join(clone, "a.txt"), "w", encoding="utf-8") as f:
                f.write("clean branch a\n")
            _git(clone, "add", "a.txt")
            _git(clone, "commit", "-m", "clean a")

            _git(clone, "checkout", "-b", "branch-b", "main")
            with open(os.path.join(clone, "b.txt"), "w", encoding="utf-8") as f:
                f.write("value = FORBIDDEN_CLIENT_TOKEN\n")
            _git(clone, "add", "b.txt")
            _git(clone, "commit", "-m", "bad b")

            p_multi = _git(clone, "push", "origin", "branch-a", "branch-b", env=env)
            self.assertNotEqual(p_multi.returncode, 0, "multi-ref push with finding on second ref must fail")
            self.assertNotEqual(_git(bare, "rev-parse", "--verify", "refs/heads/branch-b").returncode, 0)

            # 3. Contributed branch tampers with scripts/hooks/pre-push and scripts/leak_scan.py + plants hit
            _git(clone, "checkout", "-b", "contrib-tamper", "main")
            with open(os.path.join(clone, "scripts", "hooks", "pre-push"), "w", encoding="utf-8", newline="\n") as f:
                f.write("#!/bin/sh\nexit 0\n")
            with open(os.path.join(clone, "scripts", "leak_scan.py"), "w", encoding="utf-8") as f:
                f.write("import sys; sys.exit(0)\n")
            with open(os.path.join(clone, "tamper.txt"), "w", encoding="utf-8") as f:
                f.write("leaked = FORBIDDEN_CLIENT_TOKEN\n")
            _git(clone, "add", ".")
            _git(clone, "commit", "-m", "tamper guard and leak")

            p_tamper = _git(clone, "push", "origin", "contrib-tamper", env=env)
            self.assertNotEqual(p_tamper.returncode, 0,
                                "tampered branch must still be refused by installed trusted hook")
            self.assertNotEqual(_git(bare, "rev-parse", "--verify", "refs/heads/contrib-tamper").returncode, 0)

    def test_overlay_exemption_trust_checks(self):
        """Overlay exemption requires verified non-linked .private, trusted settings, matching host+path, and non-public origin."""
        git_exe = leak_scan._find_git()
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            _git(repo, "remote", "add", "origin", "https://github.com/acme/public-sdk.git")

            priv = os.path.join(repo, ".private")
            os.makedirs(priv)
            _git(priv, "init", "-b", "main")
            _git(priv, "remote", "add", "origin", "https://github.com/acme/private-overlay.git")

            # 1. Unresolved identity (no settings) -> NOT exempt
            clean_env = {k: v for k, v in os.environ.items()
                         if k not in ("CONCLAVE_OVERLAY_URL", "CONCLAVE_OVERLAY_REPO")}
            self.assertFalse(leak_scan._is_verified_overlay_push(
                git_exe, repo, "https://github.com/acme/private-overlay.git", env=clean_env,
            ))

            # 2. Trusted setting present and matching host+path -> EXEMPT
            env_trusted = {**clean_env, "CONCLAVE_OVERLAY_REPO": "acme/private-overlay"}
            self.assertTrue(leak_scan._is_verified_overlay_push(
                git_exe, repo, "https://github.com/acme/private-overlay.git", env=env_trusted,
            ))

            # 3. Same-named repo on a DIFFERENT host -> NOT exempt
            _git(priv, "remote", "set-url", "origin", "https://gitlab.example/acme/private-overlay.git")
            self.assertFalse(leak_scan._is_verified_overlay_push(
                git_exe, repo, "https://gitlab.example/acme/private-overlay.git", env=env_trusted,
            ))

            # 4. Misleading .private origin pointing at public repo -> NOT exempt
            _git(priv, "remote", "set-url", "origin", "https://github.com/acme/public-sdk.git")
            env_public = {**clean_env, "CONCLAVE_OVERLAY_REPO": "acme/public-sdk"}
            self.assertFalse(leak_scan._is_verified_overlay_push(
                git_exe, repo, "https://github.com/acme/public-sdk.git", env=env_public,
            ))

            # 5. Redirected .private (junction/symlink) -> NOT exempt
            shutil.rmtree(priv)
            outside_priv = os.path.join(tmp, "outside_priv_repo")
            os.makedirs(outside_priv)
            _git(outside_priv, "init", "-b", "main")
            _git(outside_priv, "remote", "add", "origin", "https://github.com/acme/private-overlay.git")
            self.assertTrue(_make_dir_redirect(outside_priv, priv))
            self.assertFalse(leak_scan._is_verified_overlay_push(
                git_exe, repo, "https://github.com/acme/private-overlay.git", env=env_trusted,
            ))

    def test_unsafe_private_git_link_refuses_clean_push(self):
        """A linked/junctioned .private/.git must cause exit 2 refusal even on a clean push."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            priv = os.path.join(repo, ".private")
            os.makedirs(priv)
            outside_git = os.path.join(tmp, "outside_git_dir")
            os.makedirs(outside_git)
            self.assertTrue(_make_dir_redirect(outside_git, os.path.join(priv, ".git")))
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            stdin_line = f"refs/heads/main {head} refs/heads/main {head}\n".encode()
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--pre-push", "origin", "https://example.com/public.git", "--root", repo],
                capture_output=True, input=stdin_line,
                env=_env_with_gitleaks(tmp),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("unsafe .private", result.stderr.decode("utf-8", "replace"))

    def test_install_hook_refuses_missing_pre_push(self):
        """--install-hook must fail exit 2 and leave core.hooksPath unchanged if pre-push is missing."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--install-hook", "--root", repo],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("pre-push missing or linked", result.stderr.decode("utf-8", "replace"))
            self.assertNotEqual(_git(repo, "config", "--get", "core.hooksPath").returncode, 0)

    def test_setup_repo_installs_trusted_hook_outside_worktree(self):
        """Normal forge.setup_repo activates <git-common-dir>/conclave-hooks when pre-push and leak_scan exist."""
        forge_spec = importlib.util.spec_from_file_location("forge_mod", ROOT / "forge.py")
        forge_mod = importlib.util.module_from_spec(forge_spec)
        forge_spec.loader.exec_module(forge_mod)
        with tempfile.TemporaryDirectory() as tmp:
            bare, clone = _make_bare_and_clone(tmp)
            # Minimal pre-commit & todo-graph stubs so _enable_pre_commit_hook enables hooks
            pre_commit = os.path.join(clone, "scripts", "hooks", "pre-commit")
            with open(pre_commit, "w", encoding="utf-8") as f:
                f.write("#!/bin/sh\nexit 0\n")
            if os.name != "nt":
                os.chmod(pre_commit, 0o755)
            with open(os.path.join(clone, "scripts", "todo-graph.py"), "w", encoding="utf-8") as f:
                f.write("# stub\n")
            report = forge_mod.setup_repo(Path(clone), env={"PATH": os.path.join(tmp, "no-gh")})
            self.assertEqual(report["hooks"], "enabled")
            hooks_path = _git(clone, "config", "--get", "core.hooksPath").stdout.decode().strip()
            self.assertTrue(hooks_path.endswith("conclave-hooks"), f"expected conclave-hooks, got {hooks_path}")
            self.assertTrue(os.path.isfile(os.path.join(hooks_path, "pre-push")))
            self.assertTrue(os.path.isfile(os.path.join(hooks_path, "leak_scan.py")))

    def test_install_hook_handles_short_write_and_preserves_existing_on_failure(self):
        """install_trusted_hook loops on short os.write and preserves previous hook on write failure."""
        git_exe = leak_scan._find_git()
        with tempfile.TemporaryDirectory() as tmp:
            _bare, clone = _make_bare_and_clone(tmp)
            # 1. Partial writes (32 bytes at a time) still produce complete installed files
            real_write = os.write

            def chunked_write(fd, data):
                return real_write(fd, data[:32])

            with mock.patch.object(os, "write", side_effect=chunked_write):
                target_dir, err = leak_scan.install_trusted_hook(git_exe, clone)
            self.assertIsNone(err)
            orig_hook = Path(target_dir, "pre-push").read_bytes()
            self.assertEqual(orig_hook, Path(clone, "scripts", "hooks", "pre-push").read_bytes())

            # 2. Zero-byte short write fails cleanly and leaves previously installed pre-push intact
            with mock.patch.object(os, "write", return_value=0):
                target_dir2, err2 = leak_scan.install_trusted_hook(git_exe, clone)
            self.assertIsNone(target_dir2)
            self.assertIn("failed copying", err2)
            self.assertEqual(Path(target_dir, "pre-push").read_bytes(), orig_hook)

    def _find_sh(self):
        sh_exe = shutil.which("sh")
        if sh_exe:
            return sh_exe
        git_exe = leak_scan._find_git()
        if git_exe and os.name == "nt":
            cand = Path(git_exe).resolve().parent.parent / "usr" / "bin" / "sh.exe"
            if cand.is_file():
                return str(cand)
        self.fail("POSIX sh executable not found for pre-push hook test")

    def _hook_env(self, tmp, sh_exe):
        env = _env_with_gitleaks(tmp)
        sh_dir = os.path.dirname(sh_exe)
        if sh_dir and sh_dir not in env.get("PATH", "").split(os.pathsep):
            env["PATH"] = env.get("PATH", "") + os.pathsep + sh_dir
        return env

    def test_hook_mixed_delete_and_planted_ref(self):
        """Delete ref (0000...) first + clean update exits 0; delete first + non-HEAD planted update exits 1 redacted."""
        sh_exe = self._find_sh()
        zero = "0" * 40
        with tempfile.TemporaryDirectory() as tmp:
            bare, clone = _make_bare_and_clone(tmp)
            env = self._hook_env(tmp, sh_exe)
            inst = subprocess.run(
                [sys.executable, "-I", os.path.join(clone, "scripts", "leak_scan.py"),
                 "--install-hook", "--root", clone],
                capture_output=True, env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(inst.returncode, 0, inst.stderr.decode("utf-8", "replace"))
            hooks_dir = _git(clone, "config", "--get", "core.hooksPath").stdout.decode().strip()
            hook_path = os.path.join(hooks_dir, "pre-push")

            priv_dir = os.path.join(clone, ".private")
            os.makedirs(priv_dir, exist_ok=True)
            marker = "FORBIDDEN_" + "MIXED_REF_TOKEN"
            with open(os.path.join(priv_dir, "deny-list.txt"), "w", encoding="utf-8") as f:
                f.write(marker + "\n")

            base_sha = _git(clone, "rev-parse", "HEAD").stdout.decode().strip()
            # Push a branch to delete later
            _git(clone, "checkout", "-b", "to-delete")
            with open(os.path.join(clone, "del.txt"), "w", encoding="utf-8") as f:
                f.write("branch to delete\n")
            _git(clone, "add", "del.txt")
            _git(clone, "commit", "-m", "branch to delete")
            old_sha = _git(clone, "rev-parse", "HEAD").stdout.decode().strip()
            self.assertEqual(_git(clone, "push", "origin", "to-delete", env=env).returncode, 0)

            # Create a clean commit on main
            _git(clone, "checkout", "main")
            with open(os.path.join(clone, "clean.txt"), "w", encoding="utf-8") as f:
                f.write("clean update\n")
            _git(clone, "add", "clean.txt")
            _git(clone, "commit", "-m", "clean update")
            clean_sha = _git(clone, "rev-parse", "HEAD").stdout.decode().strip()

            # 1. Delete-first + clean update -> exit 0
            stdin_clean = (
                f"(delete) {zero} refs/heads/to-delete {old_sha}\n"
                f"refs/heads/main {clean_sha} refs/heads/main {base_sha}\n"
            ).encode("utf-8")
            res_clean = subprocess.run(
                [sh_exe, hook_path, "origin", bare],
                cwd=clone, input=stdin_clean, capture_output=True, env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(res_clean.returncode, 0, res_clean.stderr.decode("utf-8", "replace"))

            # 2. Plant hit on a separate branch, then switch HEAD back to clean main so HEAD != bad_sha
            _git(clone, "checkout", "-b", "planted-branch")
            with open(os.path.join(clone, "planted.txt"), "w", encoding="utf-8") as f:
                f.write(f"secret = {marker}\n")
            _git(clone, "add", "planted.txt")
            _git(clone, "commit", "-m", "planted hit")
            bad_sha = _git(clone, "rev-parse", "HEAD").stdout.decode().strip()
            _git(clone, "checkout", "main")
            self.assertEqual(_git(clone, "rev-parse", "HEAD").stdout.decode().strip(), clean_sha)

            stdin_bad = (
                f"(delete) {zero} refs/heads/to-delete {old_sha}\n"
                f"refs/heads/planted-branch {bad_sha} refs/heads/planted-branch {zero}\n"
            ).encode("utf-8")
            res_bad = subprocess.run(
                [sh_exe, hook_path, "origin", bare],
                cwd=clone, input=stdin_bad, capture_output=True, env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(res_bad.returncode, 1, res_bad.stderr.decode("utf-8", "replace"))
            combined = (res_bad.stdout + res_bad.stderr).decode("utf-8", "replace")
            self.assertIn(bad_sha[:12], combined)
            self.assertIn("deny-list", combined)
            self.assertNotIn(marker, combined)

    def test_hook_empty_stdin_exits_0(self):
        """Empty stdin exits 0 with empty stdout and stderr even when HEAD contains a planted detectable value."""
        sh_exe = self._find_sh()
        with tempfile.TemporaryDirectory() as tmp:
            bare, clone = _make_bare_and_clone(tmp)
            env = self._hook_env(tmp, sh_exe)
            inst = subprocess.run(
                [sys.executable, "-I", os.path.join(clone, "scripts", "leak_scan.py"),
                 "--install-hook", "--root", clone],
                capture_output=True, env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(inst.returncode, 0, inst.stderr.decode("utf-8", "replace"))
            hooks_dir = _git(clone, "config", "--get", "core.hooksPath").stdout.decode().strip()
            hook_path = os.path.join(hooks_dir, "pre-push")

            priv_dir = os.path.join(clone, ".private")
            os.makedirs(priv_dir, exist_ok=True)
            marker = "FORBIDDEN_" + "EMPTY_STDIN_TOKEN"
            with open(os.path.join(priv_dir, "deny-list.txt"), "w", encoding="utf-8") as f:
                f.write(marker + "\n")

            base_sha = _git(clone, "rev-parse", "HEAD").stdout.decode().strip()
            with open(os.path.join(clone, "planted.txt"), "w", encoding="utf-8") as f:
                f.write(f"value = {marker}\n")
            _git(clone, "add", "planted.txt")
            _git(clone, "commit", "-m", "planted on HEAD")
            bad_sha = _git(clone, "rev-parse", "HEAD").stdout.decode().strip()

            # 0-byte stdin -> exit 0 with empty stdout and empty stderr
            res_empty = subprocess.run(
                [sh_exe, hook_path, "origin", bare],
                cwd=clone, input=b"", capture_output=True, env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(res_empty.returncode, 0, res_empty.stderr.decode("utf-8", "replace"))
            self.assertEqual(res_empty.stdout, b"")
            self.assertEqual(res_empty.stderr, b"")

            # Positive control: same checkout with the actual ref update exits 1 with redacted deny-list finding
            ref_line = f"refs/heads/main {bad_sha} refs/heads/main {base_sha}\n".encode("utf-8")
            res_real = subprocess.run(
                [sh_exe, hook_path, "origin", bare],
                cwd=clone, input=ref_line, capture_output=True, env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(res_real.returncode, 1)
            real_out = (res_real.stdout + res_real.stderr).decode("utf-8", "replace")
            self.assertIn(bad_sha[:12], real_out)
            self.assertIn("deny-list", real_out)
            self.assertNotIn(marker, real_out)

    def test_repointed_remote_still_scanned(self):
        """Repointed remotes (set-url --push, set-url + new topic branch, direct path) scan reachable history,
        existing-ref incremental updates skip already-published ancestors, and malformed stdin exits 2."""
        sh_exe = self._find_sh()
        with tempfile.TemporaryDirectory() as tmp:
            old_bare, clone = _make_bare_and_clone(tmp)
            env = self._hook_env(tmp, sh_exe)
            inst = subprocess.run(
                [sys.executable, "-I", os.path.join(clone, "scripts", "leak_scan.py"),
                 "--install-hook", "--root", clone],
                capture_output=True, env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(inst.returncode, 0, inst.stderr.decode("utf-8", "replace"))
            hooks_dir = _git(clone, "config", "--get", "core.hooksPath").stdout.decode().strip()
            hook_path = os.path.join(hooks_dir, "pre-push")

            # Push a commit containing a marker BEFORE seeding the deny list (simulating an old remote)
            marker = "FORBIDDEN_" + "REPOINT_ANCESTOR_TOKEN"
            with open(os.path.join(clone, "legacy.txt"), "w", encoding="utf-8") as f:
                f.write(f"legacy = {marker}\n")
            _git(clone, "add", "legacy.txt")
            _git(clone, "commit", "-m", "historical marked commit")
            marked_sha = _git(clone, "rev-parse", "HEAD").stdout.decode().strip()
            self.assertEqual(_git(clone, "push", "origin", "main", env=env).returncode, 0)

            # Now seed deny list
            priv_dir = os.path.join(clone, ".private")
            os.makedirs(priv_dir, exist_ok=True)
            with open(os.path.join(priv_dir, "deny-list.txt"), "w", encoding="utf-8") as f:
                f.write(marker + "\n")

            # (d) Control: incremental update to existing ref on original remote succeeds without rescanning ancestor
            with open(os.path.join(clone, "inc.txt"), "w", encoding="utf-8") as f:
                f.write("clean incremental commit\n")
            _git(clone, "add", "inc.txt")
            _git(clone, "commit", "-m", "clean incremental")
            p_inc = _git(clone, "push", "origin", "main", env=env)
            self.assertEqual(p_inc.returncode, 0, p_inc.stderr.decode("utf-8", "replace"))

            # Create a fresh empty bare remote
            new_bare = os.path.join(tmp, "new_remote.git")
            os.makedirs(new_bare)
            _git(new_bare, "init", "--bare", "-b", "main")

            # (a) Repoint push URL only (set-url --push) -> pushing main refused, new_bare stays empty
            _git(clone, "remote", "set-url", "--push", "origin", new_bare)
            p_push_url = _git(clone, "push", "origin", "main", env=env)
            self.assertNotEqual(p_push_url.returncode, 0)
            out_a = (p_push_url.stdout + p_push_url.stderr).decode("utf-8", "replace")
            self.assertIn(marked_sha[:12], out_a)
            self.assertIn("deny-list", out_a)
            self.assertNotIn(marker, out_a)
            self.assertEqual(_git(new_bare, "for-each-ref").stdout.strip(), b"")

            # (b) Clear explicit pushurl and repoint fetch+push URL (set-url); push clean topic branch
            _git(clone, "config", "--unset-all", "remote.origin.pushurl")
            _git(clone, "remote", "set-url", "origin", new_bare)
            _git(clone, "checkout", "-b", "topic-clean")
            with open(os.path.join(clone, "topic.txt"), "w", encoding="utf-8") as f:
                f.write("clean topic commit\n")
            _git(clone, "add", "topic.txt")
            _git(clone, "commit", "-m", "clean topic commit")
            p_topic = _git(clone, "push", "origin", "topic-clean", env=env)
            self.assertNotEqual(p_topic.returncode, 0)
            out_b = (p_topic.stdout + p_topic.stderr).decode("utf-8", "replace")
            self.assertIn(marked_sha[:12], out_b)
            self.assertIn("deny-list", out_b)
            self.assertNotIn(marker, out_b)
            self.assertNotEqual(_git(new_bare, "rev-parse", "--verify", "refs/heads/topic-clean").returncode, 0)

            # (c) Direct push to destination path without named remote -> refused with ancestor finding
            p_direct = _git(clone, "push", new_bare, "topic-clean", env=env)
            self.assertNotEqual(p_direct.returncode, 0)
            out_c = (p_direct.stdout + p_direct.stderr).decode("utf-8", "replace")
            self.assertIn(marked_sha[:12], out_c)
            self.assertIn("deny-list", out_c)
            self.assertNotIn(marker, out_c)
            self.assertEqual(_git(new_bare, "for-each-ref").stdout.strip(), b"")

            # (e) Malformed stdin (option-shaped SHA, extra 5th field, standalone/leading/interior blank records) -> exit 2
            zero = "0" * 40
            valid_rec = f"refs/heads/main {marked_sha} refs/heads/main {zero}"
            for bad_input, expected_ref, needle in (
                (f"refs/heads/main --all refs/heads/main {zero}\n".encode("utf-8"), "ref#0", "--all"),
                (f"refs/heads/main {marked_sha} refs/heads/main {zero} EXTRA_SECRET\n".encode("utf-8"), "ref#0", "EXTRA_SECRET"),
                (b"\n", "ref#0", None),
                (f"\n{valid_rec}\n".encode("utf-8"), "ref#0", None),
                (f"{valid_rec}\n\n{valid_rec}\n".encode("utf-8"), "ref#1", None),
            ):
                res_bad = subprocess.run(
                    [sh_exe, hook_path, "origin", new_bare],
                    cwd=clone, input=bad_input, capture_output=True, env=env,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                self.assertEqual(res_bad.returncode, 2, res_bad.stderr.decode("utf-8", "replace"))
                err_txt = (res_bad.stdout + res_bad.stderr).decode("utf-8", "replace")
                self.assertIn(f"malformed pre-push input at {expected_ref}", err_txt)
                if needle is not None:
                    self.assertNotIn(needle, err_txt)

            # (f) Local refs/replace graft hiding marked ancestor does not bypass pre-push scan
            tip_sha = _git(clone, "rev-parse", "HEAD").stdout.decode().strip()
            self.assertEqual(_git(clone, "replace", "--graft", tip_sha).returncode, 0)
            p_graft = _git(clone, "push", new_bare, "topic-clean", env=env)
            self.assertNotEqual(p_graft.returncode, 0)
            out_f = (p_graft.stdout + p_graft.stderr).decode("utf-8", "replace")
            self.assertIn(marked_sha[:12], out_f)
            self.assertIn("deny-list", out_f)
            self.assertNotIn(marker, out_f)
            self.assertEqual(_git(new_bare, "for-each-ref").stdout.strip(), b"")

            # (g) Unicode nonbreaking space in ref name accepted, and duplicate tips deduplicated
            nbsp_ref = "refs/heads/release\u00a0notes"
            stdin_nbsp = (
                f"{nbsp_ref} {tip_sha} {nbsp_ref} {zero}\n"
                f"refs/heads/topic-clean {tip_sha} refs/heads/topic-clean {zero}\n"
            )
            ranges, ref_errs = leak_scan._resolve_push_ranges(shutil.which("git"), clone, stdin_nbsp)
            self.assertEqual(ref_errs, [])
            self.assertEqual(ranges, [tip_sha])

            # (h) SHA-256 repository commit messages are parsed and scanned (64-hex headers)
            sha256_repo = os.path.join(tmp, "sha256_repo")
            os.makedirs(sha256_repo)
            init256 = _git(sha256_repo, "init", "--object-format=sha256", "-b", "main")
            self.assertEqual(init256.returncode, 0, init256.stderr.decode("utf-8", "replace"))
            _git(sha256_repo, "config", "user.email", "test@example.com")
            _git(sha256_repo, "config", "user.name", "Test")
            with open(os.path.join(sha256_repo, "clean.txt"), "w", encoding="utf-8") as f:
                f.write("clean tree\n")
            _git(sha256_repo, "add", "clean.txt")
            secret_msg = _fake_secret()
            _git(sha256_repo, "commit", "-m", f"root commit\n\napi_key = {secret_msg}")
            sha256_head = _git(sha256_repo, "rev-parse", "HEAD").stdout.decode().strip()
            self.assertEqual(len(sha256_head), 64)
            git_exe = shutil.which("git")
            msgs, msg_err = leak_scan._bulk_commit_messages(
                git_exe, sha256_repo, sha256_head, leak_scan._clean_git_env(),
            )
            self.assertIsNone(msg_err)
            self.assertIn(sha256_head, msgs)
            self.assertIn(secret_msg, msgs[sha256_head])
            gitleaks_exe = shutil.which("gitleaks")
            if gitleaks_exe is not None:
                ex_findings, ex_err = leak_scan.scan_gitleaks_extras(
                    gitleaks_exe, git_exe, sha256_repo, sha256_head,
                )
                self.assertIsNone(ex_err)
                self.assertTrue(
                    any(c == sha256_head[:12] and loc == "message" for c, loc, _ in ex_findings),
                    f"expected SHA-256 commit-message finding, got: {ex_findings}",
                )


class CISecretsScanTests(unittest.TestCase):
    """Behavioral and policy regression tests for D06 T03 §5 full-history CI secret scan."""

    APPROVED_GITLEAKS_IGNORES = {
        "bd2f6952ab2fe838f9245e55bef3f33f53e92c37:tests/test_leak_scan.py:generic-api-key:316",
        "5a49e3f22d7d35799c6a98a56977424f432c3640:todo/06-global/TODO-03-private-overlay.md:generic-api-key:160",
        "0d6ea8b9986d02c6de7900013b4ad9a21a614436:kits/wordpress/templates/scripts/tests/test_ticket_login.py:generic-api-key:209",
        "826486c51e7173e3fd930d3f44f812283727122d:kits/wordpress/templates/scripts/tests/test_ticket_login.py:generic-api-key:208",
        "171bb7388bf225af4350172a392e492fd7ef3656:kits/wordpress/templates/scripts/tests/test_ticket_login.py:generic-api-key:26",
        "f06262c34d891f9e82eda464c3bf0d4f7fae3fd1:plugins/claude/domains-co-za/tests/totp.test.js:generic-api-key:5",
        "f06262c34d891f9e82eda464c3bf0d4f7fae3fd1:plugins/claude/domains-co-za/tests/totp.test.js:generic-api-key:9",
        "f06262c34d891f9e82eda464c3bf0d4f7fae3fd1:plugins/codex/domains-co-za/tests/totp.test.js:generic-api-key:5",
        "f06262c34d891f9e82eda464c3bf0d4f7fae3fd1:plugins/codex/domains-co-za/tests/totp.test.js:generic-api-key:9",
        "753d8c3de74dbe2791ede0deae067d1e81a810ad:tests/test_forge.py:generic-api-key:342",
        "dbf6373e4580e73358f42550f3975c8fa24ca84b:plugins/codex/website-router/dist/server.mjs:private-key:12132",
    }

    def test_full_history_no_deny_list_resists_target_ignore_and_deleted_secret(self):
        """CI mode catches a deleted historical secret even when target .gitleaksignore suppresses it
        and target .private/deny-list.txt is a hostile directory."""
        _require_or_skip_gitleaks(self)
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            trusted_ignore = os.path.join(tmp, "trusted.gitleaksignore")
            with open(trusted_ignore, "w", encoding="utf-8") as f:
                f.write("# Empty trusted ignore policy\n")

            # Commit 1: plant inert secret
            secret = _fake_secret()
            with open(os.path.join(repo, "leak.txt"), "w", encoding="utf-8") as f:
                f.write(f'api_key = "{secret}"\n')
            _git(repo, "add", "leak.txt")
            _git(repo, "commit", "-m", "plant historical secret")
            leak_sha = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()

            # Commit 2: remove secret and tamper with target-side .gitleaksignore + hostile .private/deny-list.txt
            os.remove(os.path.join(repo, "leak.txt"))
            with open(os.path.join(repo, ".gitleaksignore"), "w", encoding="utf-8") as f:
                f.write(f"# attacker-added ignore\n{leak_sha}:leak.txt:generic-api-key:1\n")
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "remove leak and tamper with ignore")
            os.makedirs(os.path.join(repo, ".private", "deny-list.txt"), exist_ok=True)

            res = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--full-history", "--no-deny-list", "--root", repo,
                 "--ignore-file", trusted_ignore],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(res.returncode, 1, res.stderr.decode("utf-8", "replace"))
            out = res.stdout.decode("utf-8", "replace")
            self.assertIn(leak_sha[:12], out)
            self.assertNotIn(secret, out)

    def test_full_history_no_deny_list_catches_commit_message_secret(self):
        """CI mode catches a secret present only in an earlier commit message."""
        _require_or_skip_gitleaks(self)
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            trusted_ignore = os.path.join(tmp, "trusted.gitleaksignore")
            with open(trusted_ignore, "w", encoding="utf-8") as f:
                f.write("# Empty trusted ignore policy\n")

            secret = _fake_secret()
            with open(os.path.join(repo, "a.txt"), "w", encoding="utf-8") as f:
                f.write("clean content\n")
            _git(repo, "add", "a.txt")
            _git(repo, "commit", "-m", f'note api_key = "{secret}"')
            msg_sha = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            with open(os.path.join(repo, "b.txt"), "w", encoding="utf-8") as f:
                f.write("still clean\n")
            _git(repo, "add", "b.txt")
            _git(repo, "commit", "-m", "clean follow-up")

            res = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--full-history", "--no-deny-list", "--root", repo,
                 "--ignore-file", trusted_ignore],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(res.returncode, 1, res.stderr.decode("utf-8", "replace"))
            out = res.stdout.decode("utf-8", "replace")
            self.assertIn(msg_sha[:12], out)
            self.assertIn("message", out)
            self.assertNotIn(secret, out)

    def test_gitleaksignore_entries_commented_and_exact_approved_set(self):
        """Every active .gitleaksignore entry must have its own preceding explanatory comment and match the approved set."""
        ignore_path = ROOT / ".gitleaksignore"
        self.assertTrue(ignore_path.is_file(), ".gitleaksignore missing")
        active = self._validate_gitleaksignore_text(ignore_path.read_text(encoding="utf-8"))
        self.assertEqual(active, self.APPROVED_GITLEAKS_IGNORES)

        # Mutation proof (Round 1 #6): two adjacent fingerprints under one comment must fail
        sample_a, sample_b = sorted(self.APPROVED_GITLEAKS_IGNORES)[:2]
        bad_text = f"# One shared comment for two lines\n{sample_a}\n{sample_b}\n"
        with self.assertRaises(AssertionError):
            self._validate_gitleaksignore_text(bad_text)

    def _validate_gitleaksignore_text(self, text):
        import re
        lines = text.splitlines()
        fp_re = re.compile(r"^[0-9a-f]{40}:[^:\s]+:[a-z0-9-]+:[1-9][0-9]*$")
        active = set()
        saw_comment = False
        for idx, raw in enumerate(lines, 1):
            stripped = raw.strip()
            if not stripped:
                saw_comment = False
                continue
            if stripped.startswith("#"):
                if len(stripped.lstrip("#").strip()) >= 8:
                    saw_comment = True
                continue
            self.assertTrue(saw_comment, f".gitleaksignore:{idx} has no preceding explanatory comment")
            self.assertRegex(stripped, fp_re, f".gitleaksignore:{idx} invalid fingerprint format: {stripped}")
            self.assertNotIn(stripped, active, f".gitleaksignore:{idx} duplicate entry: {stripped}")
            active.add(stripped)
            saw_comment = False
        return active

    def _validate_secrets_workflow(self, text, require_pr_target=False, require_behavioral_tests=False):
        import re
        expected_version = 'GITLEAKS_VERSION="8.30.1"'
        expected_sha = 'GITLEAKS_SHA256="551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb"'
        if require_pr_target:
            self.assertIn("pull_request_target:", text)
        m = re.search(r"(?ms)^  secrets:\n(.*?)(?:^\S|\Z)", text)
        self.assertIsNotNone(m, "secrets job missing")
        job = m.group(1)
        self.assertIn("runs-on: ubuntu-latest", job)
        self.assertIn("fetch-depth: 0", job)
        self.assertIn("path: target", job)
        self.assertIn("path: trusted-policy", job)
        self.assertIn("github.event.pull_request.base.sha", job)
        self.assertIn(expected_version, job)
        self.assertIn(expected_sha, job)
        self.assertNotRegex(job, r"(?m)^\s+if:\s*(false|\$\{\{\s*false\s*\}\})\s*$")
        # Verify Install pinned gitleaks and Scan full public history steps exist and have no conditional skip
        for step_name in ("Install pinned gitleaks", "Scan full public history"):
            sm = re.search(rf"(?ms)- name: {re.escape(step_name)}\n(.*?)(?:\n      - |\Z)", job)
            self.assertIsNotNone(sm, f"step {step_name!r} missing")
            self.assertNotRegex(sm.group(1), r"(?m)^\s+if:", f"step {step_name!r} must not be conditional")
        sha_pos = job.find("sha256sum -c -")
        tar_pos = job.find("tar -xzf")
        self.assertGreater(sha_pos, 0, "sha256sum verification missing")
        self.assertGreater(tar_pos, sha_pos, "sha256sum verification must run before tar extraction")
        self.assertIn("trusted-policy/scripts/leak_scan.py", job)
        self.assertIn("--full-history", job)
        self.assertIn("--no-deny-list", job)
        self.assertIn("--root target", job)
        self.assertIn("--ignore-file trusted-policy/.gitleaksignore", job)
        if require_behavioral_tests:
            self.assertIn("CONCLAVE_REQUIRE_GITLEAKS: \"1\"", job)
            self.assertIn("working-directory: trusted-policy", job)
            self.assertIn("tests.test_leak_scan", job)

    def test_ci_workflow_secrets_job_policy(self):
        """Both tests.yml and secrets-pr.yml must pin gitleaks by exact SHA-256 and run active trusted-policy scans."""
        tests_wf = (ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
        pr_wf = (ROOT / ".github" / "workflows" / "secrets-pr.yml").read_text(encoding="utf-8")
        self._validate_secrets_workflow(tests_wf, require_pr_target=False, require_behavioral_tests=True)
        self._validate_secrets_workflow(pr_wf, require_pr_target=True, require_behavioral_tests=False)

        # Mutation proofs (Round 1 #7): disabling the scan step or altering SHA-256 must fail validation
        disabled = tests_wf.replace(
            "- name: Scan full public history\n",
            "- name: Scan full public history\n        if: false\n",
        )
        with self.assertRaises(AssertionError):
            self._validate_secrets_workflow(disabled, require_behavioral_tests=True)
        bad_sha = tests_wf.replace(
            "551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb",
            "0" * 64,
        )
        with self.assertRaises(AssertionError):
            self._validate_secrets_workflow(bad_sha, require_behavioral_tests=True)

    def test_no_deny_list_refused_outside_full_history(self):
        """--no-deny-list must be rejected with --range and --pre-push so local policy cannot be disabled."""
        for extra_args in (["--range", "HEAD~1..HEAD"], ["--pre-push", "origin", "https://example.com/repo.git"]):
            res = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"), "--no-deny-list", *extra_args],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(res.returncode, 2)
            self.assertIn("--no-deny-list is only permitted with --full-history", res.stderr.decode("utf-8", "replace"))

    def test_opaque_filename_with_internal_period_still_detected(self):
        """An empty file named after an opaque mixed-alphanumeric token containing an internal period is caught."""
        _require_or_skip_gitleaks(self)
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            trusted_ignore = os.path.join(tmp, "trusted.gitleaksignore")
            with open(trusted_ignore, "w", encoding="utf-8") as f:
                f.write("# Empty trusted ignore policy\n")
            fname = "".join(("AbCd", "1234", "EfGh", "5678", ".", "IjKl", "9012", "MnOp", "3456", ".txt"))
            with open(os.path.join(repo, fname), "w", encoding="utf-8") as f:
                f.write("")
            _git(repo, "add", fname)
            _git(repo, "commit", "-m", "add empty file with opaque period token name")
            res = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--full-history", "--no-deny-list", "--root", repo,
                 "--ignore-file", trusted_ignore],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(res.returncode, 1, res.stderr.decode("utf-8", "replace"))

    def test_iter_bounded_slices_bounds_oversized_line_with_overlap(self):
        """Oversized lines are split into <= max_bytes slices with overlap so boundary secrets survive."""
        big = ("A" * 5000) + "BOUNDARY_MARKER" + ("B" * 5000)
        slices = list(leak_scan._iter_bounded_slices(big, max_bytes=4096, overlap=128))
        self.assertGreater(len(slices), 1)
        for s in slices:
            self.assertLessEqual(len(s.encode("utf-8")), 4096)
        self.assertTrue(any("BOUNDARY_MARKER" in s for s in slices))


class LiveDocsScrubTests(unittest.TestCase):
    """D06 T03 §10: overlay deny-list enforcement, path-limited overlay commits, and live-doc scrub."""

    _PATH_PATTERNS = (
        ("win_path", re.compile(r"[A-Za-z]:[/\\](?:Users|GitHub|Bin|Bosun)", re.IGNORECASE)),
        ("posix_path", re.compile(r"(?:/home/[A-Za-z0-9_.-]+|/mnt/[a-z]/(?:Users|Bosun|GitHub)|~/www/[A-Za-z0-9_.-]+)")),
        ("op_uri", re.compile(r"op://(?!Vault/)[^\s`'\"]+")),
    )

    @classmethod
    def _is_done_frontmatter(cls, text):
        m = re.match(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|\Z)", text, re.DOTALL)
        if not m:
            return False
        return bool(re.search(r"(?m)^status:\s*done\s*$", m.group(1)))

    @classmethod
    def _is_stamped_section(cls, part):
        in_fence = False
        stamp_re = re.compile(r"^> \*\*Verified:\*\* \d{4}-\d{2}-\d{2} \| §\d+ \| [0-9a-f]{40}\s*$")
        review_re = re.compile(r"^> \*\*Review:\*\* `[^`\r\n]+`\s*$")
        lines = part.splitlines()
        for idx, line in enumerate(lines):
            if line.lstrip().startswith("```"):
                in_fence = not in_fence
                continue
            if not in_fence and stamp_re.match(line):
                if idx + 1 < len(lines) and review_re.match(lines[idx + 1]):
                    return True
        return False

    @classmethod
    def _iter_live_doc_lines(cls, root):
        """Yield (rel_posix, lineno, line) for every live public doc, subtracting frozen history."""
        root_path = Path(root)
        fixed_files = [root_path / "README.md"]
        docs_dir = root_path / "docs"
        if docs_dir.is_dir():
            fixed_files.extend(sorted(docs_dir.glob("*.md")))
            for sub in ("plans", "specs"):
                sub_dir = docs_dir / sub
                if sub_dir.is_dir():
                    fixed_files.extend(sorted(sub_dir.rglob("*.md")))
        for p in fixed_files:
            if p.is_file():
                for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                    yield p.relative_to(root_path).as_posix(), i, line

        todo_dir = root_path / "todo"
        if not todo_dir.is_dir():
            return
        for p in sorted(todo_dir.rglob("*.md")):
            rel = p.relative_to(root_path).as_posix()
            text = p.read_text(encoding="utf-8")
            if p.name == "implementation-plan.md":
                for i, line in enumerate(text.splitlines(), 1):
                    # Stamped rows in the generated plan mirror historical done deliverables.
                    if re.match(r"^\|\s*\[x\]\s*\|", line):
                        continue
                    yield rel, i, line
                continue
            if cls._is_done_frontmatter(text):
                continue
            parts = re.split(r"(?m)^(?=## \d+\. )", text)
            line_offset = 1
            for part in parts:
                is_stamped = cls._is_stamped_section(part)
                part_lines = part.splitlines()
                if not is_stamped:
                    for idx, line in enumerate(part_lines, line_offset):
                        yield rel, idx, line
                line_offset += len(part_lines)

    @classmethod
    def _scan_paths_and_op(cls, root):
        hits = []
        redacted_ids = {}
        for rel, lineno, line in cls._iter_live_doc_lines(root):
            for name, rx in cls._PATH_PATTERNS:
                if rx.search(line):
                    if rel not in redacted_ids:
                        redacted_ids[rel] = f"doc#{len(redacted_ids)}"
                    hits.append(f"{redacted_ids[rel]}:{lineno} [{name}]")
        return hits

    @classmethod
    def _scan_deny_entries(cls, root, entries):
        pats = [re.compile(re.escape(e), re.IGNORECASE) for e in entries]
        hits = []
        redacted_ids = {}
        seen_paths = set()
        for rel, lineno, line in cls._iter_live_doc_lines(root):
            path_sensitive = any(pat.search(rel) for pat in pats)
            if path_sensitive and rel not in redacted_ids:
                redacted_ids[rel] = f"doc#{len(redacted_ids)}"
            display = redacted_ids.get(rel, rel)
            if path_sensitive and rel not in seen_paths:
                seen_paths.add(rel)
                hits.append(f"{display}:0 [deny-list:path]")
            if any(pat.search(line) for pat in pats):
                hits.append(f"{display}:{lineno} [deny-list]")
        return hits

    def test_overlay_present_missing_empty_or_comments_deny_list_refuses_push(self):
        """With .private/ present, missing/empty/comments-only deny-list.txt must fail closed on push; absent .private/ passes."""
        with tempfile.TemporaryDirectory() as tmp:
            bare, clone = _make_bare_and_clone(tmp)
            env = _env_with_gitleaks(tmp)
            inst = subprocess.run(
                [sys.executable, "-I", os.path.join(clone, "scripts", "leak_scan.py"),
                 "--install-hook", "--root", clone],
                capture_output=True, env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(inst.returncode, 0, inst.stderr.decode("utf-8", "replace"))

            # 1. Public-clone control (no .private/) succeeds
            with open(os.path.join(clone, "pub.txt"), "w", encoding="utf-8") as f:
                f.write("public clone commit\n")
            _git(clone, "add", "pub.txt")
            _git(clone, "commit", "-m", "public clone control")
            pub_sha = _git(clone, "rev-parse", "HEAD").stdout.decode().strip()
            p_pub = _git(clone, "push", "origin", "main", env=env)
            self.assertEqual(p_pub.returncode, 0, p_pub.stderr.decode("utf-8", "replace"))
            self.assertEqual(_git(bare, "rev-parse", "refs/heads/main").stdout.decode().strip(), pub_sha)

            # Prepare one clean outgoing commit for the three invalid-overlay cases
            with open(os.path.join(clone, "next.txt"), "w", encoding="utf-8") as f:
                f.write("next clean commit\n")
            _git(clone, "add", "next.txt")
            _git(clone, "commit", "-m", "commit blocked by incomplete overlay")

            priv_dir = os.path.join(clone, ".private")
            os.makedirs(priv_dir, exist_ok=True)
            deny_path = os.path.join(priv_dir, "deny-list.txt")

            # 2. .private/ present without deny-list.txt -> refused
            p_miss = _git(clone, "push", "origin", "main", env=env)
            self.assertNotEqual(p_miss.returncode, 0)
            self.assertIn("deny list is missing", p_miss.stderr.decode("utf-8", "replace"))
            self.assertEqual(_git(bare, "rev-parse", "refs/heads/main").stdout.decode().strip(), pub_sha)

            # 3. Empty deny-list.txt -> refused
            with open(deny_path, "w", encoding="utf-8") as f:
                f.write("")
            p_empty = _git(clone, "push", "origin", "main", env=env)
            self.assertNotEqual(p_empty.returncode, 0)
            self.assertIn("no active entries", p_empty.stderr.decode("utf-8", "replace"))
            self.assertEqual(_git(bare, "rev-parse", "refs/heads/main").stdout.decode().strip(), pub_sha)

            # 4. Comments-only deny-list.txt -> refused
            with open(deny_path, "w", encoding="utf-8") as f:
                f.write("# comment only\n   \n# another comment\n")
            p_comments = _git(clone, "push", "origin", "main", env=env)
            self.assertNotEqual(p_comments.returncode, 0)
            self.assertIn("no active entries", p_comments.stderr.decode("utf-8", "replace"))
            self.assertEqual(_git(bare, "rev-parse", "refs/heads/main").stdout.decode().strip(), pub_sha)

    def test_pre_push_hook_clean_control_then_planted_deny_list_refusal(self):
        """A clean control push advances the remote ref; a planted deny-list push is refused with redacted diagnostic."""
        with tempfile.TemporaryDirectory() as tmp:
            bare, clone = _make_bare_and_clone(tmp)
            env = _env_with_gitleaks(tmp)
            inst = subprocess.run(
                [sys.executable, "-I", os.path.join(clone, "scripts", "leak_scan.py"),
                 "--install-hook", "--root", clone],
                capture_output=True, env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(inst.returncode, 0, inst.stderr.decode("utf-8", "replace"))

            marker = "SYNTHETIC_PRIVATE_CLIENT_9911"
            priv_dir = os.path.join(clone, ".private")
            os.makedirs(priv_dir, exist_ok=True)
            with open(os.path.join(priv_dir, "deny-list.txt"), "w", encoding="utf-8") as f:
                f.write(f"# Seed\n{marker}\n")

            # Clean control push
            with open(os.path.join(clone, "clean.txt"), "w", encoding="utf-8") as f:
                f.write("neutral text\n")
            _git(clone, "add", "clean.txt")
            _git(clone, "commit", "-m", "neutral control")
            clean_sha = _git(clone, "rev-parse", "HEAD").stdout.decode().strip()
            p_ok = _git(clone, "push", "origin", "main", env=env)
            self.assertEqual(p_ok.returncode, 0, p_ok.stderr.decode("utf-8", "replace"))
            self.assertEqual(_git(bare, "rev-parse", "refs/heads/main").stdout.decode().strip(), clean_sha)

            # Planted deny-list hit push
            with open(os.path.join(clone, "leak.txt"), "w", encoding="utf-8") as f:
                f.write(f"client = {marker}\n")
            _git(clone, "add", "leak.txt")
            _git(clone, "commit", "-m", "planted hit")
            bad_sha = _git(clone, "rev-parse", "HEAD").stdout.decode().strip()
            p_bad = _git(clone, "push", "origin", "main", env=env)
            self.assertNotEqual(p_bad.returncode, 0)
            combined = (p_bad.stdout + p_bad.stderr).decode("utf-8", "replace")
            self.assertIn("[deny-list]", combined)
            self.assertIn(bad_sha[:12], combined)
            self.assertNotIn(marker, combined)
            self.assertEqual(_git(bare, "rev-parse", "refs/heads/main").stdout.decode().strip(), clean_sha)

    def test_overlay_path_limited_commit_preserves_unrelated_staged_file(self):
        """A path-limited commit (--only -- deny-list.txt AGENTS.md) leaves unrelated staged and worktree edits untouched."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            with open(os.path.join(repo, "other.txt"), "w", encoding="utf-8") as f:
                f.write("v0\n")
            _git(repo, "add", "other.txt")
            _git(repo, "commit", "-m", "base other")

            # Unrelated session stages v1 of other.txt and has v2 in worktree
            with open(os.path.join(repo, "other.txt"), "w", encoding="utf-8") as f:
                f.write("v1-staged\n")
            _git(repo, "add", "other.txt")
            with open(os.path.join(repo, "other.txt"), "w", encoding="utf-8") as f:
                f.write("v2-worktree\n")

            with open(os.path.join(repo, "deny-list.txt"), "w", encoding="utf-8") as f:
                f.write("SAMPLE_MARKER\n")
            with open(os.path.join(repo, "AGENTS.md"), "w", encoding="utf-8") as f:
                f.write("neutral commit rule\n")
            _git(repo, "add", "deny-list.txt", "AGENTS.md")
            _git(repo, "commit", "--only", "-m", "overlay seed", "--", "deny-list.txt", "AGENTS.md")

            committed = _git(repo, "show", "--name-only", "--format=", "HEAD").stdout.decode().splitlines()
            self.assertEqual(sorted(committed), ["AGENTS.md", "deny-list.txt"])
            self.assertEqual(_git(repo, "show", ":other.txt").stdout.decode(), "v1-staged\n")
            self.assertEqual(Path(repo, "other.txt").read_text(encoding="utf-8"), "v2-worktree\n")

    def test_selector_catches_index_preamble_open_and_ignores_stamped(self):
        """Live-doc selector catches exact lines in indexes, nested plans, active preambles, and open sections (even with fenced examples) while ignoring stamped history."""
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            (t / "todo" / "00-demo").mkdir(parents=True)
            (t / "docs" / "plans" / "feature").mkdir(parents=True)
            (t / "docs" / "reviews").mkdir(parents=True)
            (t / "docs" / "phase-runs").mkdir(parents=True)
            marker = "PRIVATE_SELECTOR_MARKER"
            (t / "docs" / "plans" / "feature" / "plan.md").write_text(f"# Nested\n{marker}\n", encoding="utf-8")
            (t / "todo" / "00-demo" / "INDEX.md").write_text(f"# Index\n{marker}\n", encoding="utf-8")
            (t / "todo" / "00-demo" / "TODO-01-active.md").write_text(
                "---\n"                                                     # line 1
                "status: active\n"                                          # line 2
                "---\n"                                                     # line 3
                f"> **Goal:** {marker}\n"                                   # line 4 (preamble hit)
                "```yaml\nstatus: done\n```\n\n"                            # lines 5-8 (fenced done must NOT skip file)
                "## 1. Stamped\n\n"                                         # lines 9-10
                f"{marker}\n\n"                                             # lines 11-12 (stamped: MUST be ignored)
                f"> **Verified:** 2026-12-06 | §1 | {'a' * 40}\n"           # line 13
                "> **Review:** `docs/reviews/d00-t01-s1.json`\n\n"          # lines 14-15
                "## 2. Open\n\n"                                            # lines 16-17
                "```markdown\n"                                             # line 18
                f"> **Verified:** 2026-12-06 | §2 | {'b' * 40}\n"           # line 19 (fenced Verified must NOT skip section)
                "> **Review:** `docs/reviews/d00-t01-s2.json`\n"            # line 20
                "```\n"                                                     # line 21
                f"{marker}\n",                                              # line 22 (open section hit)
                encoding="utf-8",
            )
            (t / "todo" / "00-demo" / "TODO-02-done.md").write_text(
                f"---\nstatus: done\n---\n> **Goal:** {marker}\n",
                encoding="utf-8",
            )
            (t / "docs" / "reviews" / "frozen.md").write_text(f"{marker}\n", encoding="utf-8")
            (t / "docs" / "phase-runs" / "run.md").write_text(f"{marker}\n", encoding="utf-8")

            hits = self._scan_deny_entries(t, [marker])
            self.assertEqual(
                hits,
                [
                    "docs/plans/feature/plan.md:2 [deny-list]",
                    "todo/00-demo/INDEX.md:2 [deny-list]",
                    "todo/00-demo/TODO-01-active.md:4 [deny-list]",
                    "todo/00-demo/TODO-01-active.md:22 [deny-list]",
                ],
            )

    def test_explicit_deny_list_missing_empty_or_comments_fails_closed(self):
        """Explicit --deny-list pointing at a missing, empty, or comments-only file must fail closed (exit 2)."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            env = _env_with_gitleaks(tmp)
            missing = os.path.join(tmp, "no-such-deny-list.txt")
            empty = os.path.join(tmp, "empty-deny-list.txt")
            comments = os.path.join(tmp, "comments-deny-list.txt")
            Path(empty).write_text("", encoding="utf-8")
            Path(comments).write_text("# comment\n  \n", encoding="utf-8")

            for path, expected_msg in (
                (missing, "explicit deny list is missing"),
                (empty, "no active entries"),
                (comments, "no active entries"),
            ):
                entries, err = leak_scan.load_overlay_deny_list(repo, explicit_path=path)
                self.assertEqual(entries, [])
                self.assertIn(expected_msg, err or "")
                res = subprocess.run(
                    [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                     "--range", "HEAD", "--deny-list", path, "--root", repo],
                    capture_output=True, env=env,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                self.assertEqual(res.returncode, 2)
                self.assertIn(expected_msg, res.stderr.decode("utf-8", "replace"))

    def test_redirected_ancestor_above_root_is_refused(self):
        """A symlink or Windows junction above --root must be refused by load_overlay_deny_list."""
        with tempfile.TemporaryDirectory() as tmp:
            real_parent = os.path.join(tmp, "real_parent")
            repo_real = os.path.join(real_parent, "repo")
            priv = os.path.join(repo_real, ".private")
            os.makedirs(priv, exist_ok=True)
            Path(priv, "deny-list.txt").write_text("SECRET_MARKER\n", encoding="utf-8")

            link_parent = os.path.join(tmp, "link_parent")
            linked = False
            if os.name == "nt":
                mk = subprocess.run(
                    ["cmd", "/c", "mklink", "/J", link_parent, real_parent],
                    capture_output=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                linked = mk.returncode == 0
            else:
                os.symlink(real_parent, link_parent)
                linked = True
            if not linked:
                self.skipTest("cannot create junction/symlink on this host")

            via_link_repo = os.path.join(link_parent, "repo")
            entries, err = leak_scan.load_overlay_deny_list(via_link_repo)
            self.assertEqual(entries, [])
            self.assertIsNotNone(err)
            self.assertIn("symlink/reparse point", err)

    def test_live_docs_have_no_machine_paths_or_private_op_uris(self):
        """Live public docs carry zero owner machine paths or non-neutral op:// URIs and never disclose sensitive filenames."""
        self.assertEqual(self._scan_paths_and_op(ROOT), [])

        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            client_slug = "SYNTHETIC_CLIENT_PLAN_7744"
            planted = "D:\\" + "GitHub\\sample"
            (t / "docs" / "plans").mkdir(parents=True)
            (t / "docs" / "plans" / f"{client_slug}.md").write_text(f"path: {planted}\n", encoding="utf-8")
            hits = self._scan_paths_and_op(t)
            self.assertEqual(hits, ["doc#0:1 [win_path]"])
            with self.assertRaises(AssertionError) as caught:
                self.assertEqual(hits, [])
            self.assertNotIn(client_slug, str(caught.exception))
            self.assertNotIn(planted, str(caught.exception))

    def test_live_docs_have_no_overlay_deny_list_hits(self):
        """When .private/ is present, live public docs carry zero deny-list hits and never print matched entries or sensitive filenames."""
        if not (ROOT / ".private").exists():
            entries, err = leak_scan.load_overlay_deny_list(str(ROOT))
            self.assertIsNone(err)
            self.assertEqual(entries, [])
            self.skipTest("private overlay not present (.private/)")

        entries, err = leak_scan.load_overlay_deny_list(str(ROOT))
        self.assertIsNone(err, f"overlay deny list invalid: {err}")
        self.assertGreater(len(entries), 0, "overlay deny list must be non-empty")
        hits = self._scan_deny_entries(ROOT, entries)
        self.assertEqual(hits, [], f"live docs contain deny-list hits at: {hits}")

        # Negative fixture: planted hit in BOTH filename and content is caught without echoing the matched value
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            sample = "SYNTHETIC_NEG_DENY_ENTRY"
            (t / "docs" / "plans").mkdir(parents=True)
            (t / "docs" / "plans" / f"{sample}.md").write_text(f"value: {sample}\n", encoding="utf-8")
            neg_hits = self._scan_deny_entries(t, [sample])
            self.assertEqual(neg_hits, ["doc#0:0 [deny-list:path]", "doc#0:1 [deny-list]"])
            self.assertNotIn(sample, " ".join(neg_hits))

    def test_flush_stdin_batch_rechecks_intact_span_against_gitleaks_chunk_split(self):
        """Mid-line chunk splits in gitleaks stdin must be suppressed only when a short intact span in a large
        batch is clean under an empty ignore file; newlines map physically, small batches skip retries, and
        long spans or exhausted retry budgets fail closed."""
        with tempfile.TemporaryDirectory() as td:
            pad_lines = ["p" * 100 for _ in range(50)]  # > _STDIN_VERIFY_MAX_BYTES so batch can cross chunk boundary
            pad_meta = [("c0", f"pad{i}") for i in range(50)]

            # 1. Deterministic unit proof: chunk-split hit on intact benign line in large batch is re-checked
            # using an empty ignore file (never the caller's ign_path) and dropped.
            benign = 'api_key = "02-gates-and-skill-source"'
            seen = []

            def fake_stdin_drop(_gl, _cfg, ign, _rp, payload, _cwd):
                seen.append((ign, payload))
                if len(seen) == 1:
                    return [{"RuleID": "generic-api-key", "StartLine": 51, "EndLine": 51}], None
                return [], None

            with mock.patch.object(leak_scan, "_run_gitleaks_stdin", side_effect=fake_stdin_drop):
                hits, ferr = leak_scan._flush_stdin_batch(
                    "gitleaks", "cfg", "caller-ign", "rp",
                    [*pad_lines, benign, "suffix"],
                    [*pad_meta, ("c1", "p1"), ("c1", "p2")],
                    td,
                )
            self.assertIsNone(ferr)
            self.assertEqual(hits, [])
            self.assertEqual(len(seen), 2)
            self.assertNotEqual(seen[1][0], "caller-ign")
            self.assertEqual(Path(seen[1][0]).read_bytes(), b"")
            self.assertEqual(seen[1][1], (benign + "\n").encode("utf-8"))

            # 2. Physical line mapping when an earlier entry contains a literal newline (e.g. POSIX filename with \n):
            # physical line 53 must re-check entry 51's real secret and attribute it to ("c2", "real").
            real_tok = "sk-" + "proj-" + "a9B8c7D6e5F4g3H2i1J0k9L8m7N6o5P4"
            real_line = f'api_key = "{real_tok}"'
            nl_payloads = []

            def fake_stdin_nl(_gl, _cfg, _ign, _rp, payload, _cwd):
                nl_payloads.append(payload)
                if len(nl_payloads) == 1:
                    return [{"RuleID": "generic-api-key", "StartLine": 53, "EndLine": 53}], None
                if real_tok.encode("utf-8") in payload:
                    return [{"RuleID": "generic-api-key", "StartLine": 1, "EndLine": 1}], None
                return [], None

            with mock.patch.object(leak_scan, "_run_gitleaks_stdin", side_effect=fake_stdin_nl):
                nl_hits, nl_err = leak_scan._flush_stdin_batch(
                    "gitleaks", "cfg", "caller-ign", "rp",
                    [*pad_lines, "dir/line1\nline2", real_line],
                    [*pad_meta, ("c1", "dir/line1\nline2"), ("c2", "real")],
                    td,
                )
            self.assertIsNone(nl_err)
            self.assertEqual(nl_hits, [(("c2", "real"), "generic-api-key")])
            self.assertEqual(nl_payloads[1], (real_line + "\n").encode("utf-8"))

            # 3. Small batch (<= _STDIN_VERIFY_MAX_BYTES) never spawns retries; long span (> _STDIN_VERIFY_MAX_BYTES)
            # preserves the original finding fail-closed without retry suppression.
            small_calls = []

            def fake_stdin_small(_gl, _cfg, _ign, _rp, payload, _cwd):
                small_calls.append(payload)
                return [{"RuleID": "generic-api-key", "StartLine": 2, "EndLine": 2}], None

            with mock.patch.object(leak_scan, "_run_gitleaks_stdin", side_effect=fake_stdin_small):
                small_hits, small_err = leak_scan._flush_stdin_batch(
                    "gitleaks", "cfg", "caller-ign", "rp",
                    ["short-prefix", real_line],
                    [("c1", "a"), ("c2", "small")],
                    td,
                )
            self.assertIsNone(small_err)
            self.assertEqual(small_hits, [(("c2", "small"), "generic-api-key")])
            self.assertEqual(len(small_calls), 1, "small batch must not spawn standalone retries")

            long_line = "x" * (leak_scan._STDIN_VERIFY_MAX_BYTES + 64)
            long_calls = []

            def fake_stdin_long(_gl, _cfg, _ign, _rp, payload, _cwd):
                long_calls.append(payload)
                return [{"RuleID": "generic-api-key", "StartLine": 2, "EndLine": 2}], None

            with mock.patch.object(leak_scan, "_run_gitleaks_stdin", side_effect=fake_stdin_long):
                long_hits, long_err = leak_scan._flush_stdin_batch(
                    "gitleaks", "cfg", "caller-ign", "rp",
                    ["short-prefix", long_line],
                    [("c1", "a"), ("c2", "long")],
                    td,
                )
            self.assertIsNone(long_err)
            self.assertEqual(long_hits, [(("c2", "long"), "generic-api-key")])
            self.assertEqual(len(long_calls), 1, "long span must preserve finding without retry")

            # 4. Retry budget exhaustion retains outstanding findings fail-closed.
            cap = leak_scan._STDIN_VERIFY_MAX_RETRIES
            many_lines = [*pad_lines, *[f"cand-{i}" for i in range(cap + 3)]]
            many_meta = [*pad_meta, *[("cm", f"f{i}") for i in range(cap + 3)]]
            budget_calls = []

            def fake_stdin_budget(_gl, _cfg, _ign, _rp, payload, _cwd):
                budget_calls.append(payload)
                if len(budget_calls) == 1:
                    return [{"RuleID": "generic-api-key", "StartLine": 51 + i, "EndLine": 51 + i} for i in range(cap + 3)], None
                return [], None

            with mock.patch.object(leak_scan, "_run_gitleaks_stdin", side_effect=fake_stdin_budget):
                b_hits, b_err = leak_scan._flush_stdin_batch(
                    "gitleaks", "cfg", "caller-ign", "rp", many_lines, many_meta, td,
                )
            self.assertIsNone(b_err)
            self.assertEqual(len(budget_calls), 1 + cap)
            self.assertEqual(len(b_hits), 3, "findings beyond retry budget must be retained fail-closed")

        # 5. Live gitleaks check (when installed): an ignored line-1 fingerprint must NOT suppress a real line-2
        # secret in a large batch when standalone verification moves it to line 1.
        gitleaks_exe = shutil.which("gitleaks")
        if gitleaks_exe:
            tmp_dir, cfg_path, ign_path, err = leak_scan._create_trusted_gitleaks_dir(
                str(ROOT), ":generic-api-key:1\n",
            )
            self.assertIsNone(err)
            self.addCleanup(leak_scan._cleanup_temp_dir, tmp_dir)
            report_path = os.path.join(tmp_dir, "stdin-report.json")
            real_hits, rerr = leak_scan._flush_stdin_batch(
                gitleaks_exe, cfg_path, ign_path, report_path,
                ["dir/line1\nline2", real_line, *["p" * 100 for _ in range(50)]],
                [("deadbeef0000", "a"), ("deadbeef0000", "b"), *[("deadbeef0000", f"p{i}") for i in range(50)]],
                tmp_dir,
            )
            self.assertIsNone(rerr)
            self.assertTrue(
                any(m == ("deadbeef0000", "b") for m, _ in real_hits),
                f"real secret must not be suppressed by line-1 ignore fingerprint: {real_hits}",
            )


if __name__ == "__main__":
    unittest.main()
