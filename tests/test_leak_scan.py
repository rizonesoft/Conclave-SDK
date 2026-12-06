"""tests for scripts/leak_scan.py: gitleaks + deny-list scanning over commit ranges."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
spec = importlib.util.spec_from_file_location("leak_scan", SCRIPTS / "leak_scan.py")
leak_scan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(leak_scan)


def _git(repo, *args, **kwargs):
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    env = dict(os.environ)
    env["GIT_AUTHOR_NAME"] = "Test"
    env["GIT_AUTHOR_EMAIL"] = "test@example.com"
    env["GIT_COMMITTER_NAME"] = "Test"
    env["GIT_COMMITTER_EMAIL"] = "test@example.com"
    return subprocess.run(
        ["git"] + list(args), cwd=repo, capture_output=True, env=env,
        creationflags=no_window, **kwargs,
    )


def _make_fake_gitleaks(tmp):
    """Create a fake gitleaks executable in a temp bin directory for tests without gitleaks."""
    bin_dir = os.path.join(tmp, "fake_gitleaks_bin")
    os.makedirs(bin_dir, exist_ok=True)
    if os.name == "nt":
        exe = os.path.join(bin_dir, "gitleaks.cmd")
        with open(exe, "w", encoding="utf-8", newline="\r\n") as f:
            f.write("@echo off\r\n")
            f.write('if "%1"=="version" (\r\n')
            f.write("  echo 8.30.1\r\n")
            f.write("  exit /b 0\r\n")
            f.write(")\r\n")
            f.write("exit /b 0\r\n")
    else:
        exe = os.path.join(bin_dir, "gitleaks")
        with open(exe, "w", encoding="utf-8", newline="\n") as f:
            f.write("#!/bin/sh\n")
            f.write('if [ "$1" = "version" ]; then echo "8.30.1"; exit 0; fi\n')
            f.write("exit 0\n")
        os.chmod(exe, 0o755)
    return bin_dir


def _env_with_gitleaks(tmp):
    """Return an env dict that guarantees a gitleaks executable is on PATH."""
    env = dict(os.environ)
    if not shutil.which("gitleaks"):
        fake_dir = _make_fake_gitleaks(tmp)
        env["PATH"] = fake_dir + os.pathsep + env.get("PATH", "")
    return env


def _make_repo(tmp):
    """Create a bare-minimum git repo with one initial commit."""
    repo = os.path.join(tmp, "repo")
    os.makedirs(repo)
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")
    readme = os.path.join(repo, "README.md")
    with open(readme, "w") as f:
        f.write("init\n")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "initial")
    return repo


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
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("# comment\n")
            f.write("secret-token-abc\n")
            f.write("\n")
            f.write("another-entry\n")
            path = f.name
        try:
            entries, error = leak_scan.load_deny_list(path)
            self.assertIsNone(error)
            self.assertEqual(entries, ["secret-token-abc", "another-entry"])
        finally:
            os.unlink(path)

    def test_symlink_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "real.txt")
            with open(target, "w") as f:
                f.write("data\n")
            link = os.path.join(tmp, "link.txt")
            try:
                os.symlink(target, link)
            except OSError:
                # WORKAROUND: Windows needs SeCreateSymbolicLinkPrivilege to create symlinks
                self.skipTest("symlink creation not permitted on this host")
            entries, error = leak_scan.load_deny_list(link)
            self.assertEqual(entries, [])
            self.assertIn("symlink", error)

    def test_directory_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            entries, error = leak_scan.load_deny_list(tmp)
            self.assertEqual(entries, [])
            self.assertIn("directory", error)

    def test_unicode_decode_error_reported(self):
        with tempfile.NamedTemporaryFile(mode="wb", suffix=".txt", delete=False) as f:
            f.write(b"\xff\xfe" + "data\n".encode("utf-16-le"))
            path = f.name
        try:
            entries, error = leak_scan.load_deny_list(path)
            self.assertEqual(entries, [])
            self.assertIn("unreadable", error)
        finally:
            os.unlink(path)


class TestScanDenyList(unittest.TestCase):
    def test_empty_entries_returns_empty(self):
        result, error = leak_scan.scan_deny_list("git", ".", "HEAD~1..HEAD", [])
        self.assertEqual(result, [])
        self.assertIsNone(error)

    def test_deny_list_hit_in_added_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            secret_file = os.path.join(repo, "config.txt")
            with open(secret_file, "w") as f:
                f.write("key=FORBIDDEN_VALUE\n")
            _git(repo, "add", "config.txt")
            _git(repo, "commit", "-m", "add config")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            git_exe = leak_scan._find_git()
            findings, error = leak_scan.scan_deny_list(git_exe, repo, f"{parent}..{head}", ["FORBIDDEN_VALUE"])
            self.assertIsNone(error)
            self.assertTrue(len(findings) > 0)
            self.assertEqual(findings[0][1], "config.txt")
            self.assertEqual(findings[0][2], "deny-list")

    def test_deny_list_hit_in_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            dummy = os.path.join(repo, "dummy.txt")
            with open(dummy, "w") as f:
                f.write("clean\n")
            _git(repo, "add", "dummy.txt")
            _git(repo, "commit", "-m", "contains SECRET_TOKEN_XYZ here")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            git_exe = leak_scan._find_git()
            findings, error = leak_scan.scan_deny_list(
                git_exe, repo, f"{parent}..{head}", ["SECRET_TOKEN_XYZ"],
            )
            self.assertIsNone(error)
            self.assertTrue(any(f[1] == "message" for f in findings))

    def test_clean_commit_no_findings(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            clean = os.path.join(repo, "clean.txt")
            with open(clean, "w") as f:
                f.write("nothing special\n")
            _git(repo, "add", "clean.txt")
            _git(repo, "commit", "-m", "add clean file")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            git_exe = leak_scan._find_git()
            findings, error = leak_scan.scan_deny_list(
                git_exe, repo, f"{parent}..{head}", ["WONT_MATCH_ANYTHING"],
            )
            self.assertIsNone(error)
            self.assertEqual(findings, [])

    def test_root_commit_file_scanned(self):
        """A root commit (no parent) should still have its file content scanned."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = os.path.join(tmp, "repo")
            os.makedirs(repo)
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.email", "test@example.com")
            _git(repo, "config", "user.name", "Test")
            readme = os.path.join(repo, "README.md")
            with open(readme, "w") as f:
                f.write("ROOT_FILE_MARKER_XYZ\n")
            _git(repo, "add", "README.md")
            _git(repo, "commit", "-m", "clean message no match")
            root_sha = _git(repo, "rev-list", "--max-parents=0", "HEAD").stdout.decode().strip()
            git_exe = leak_scan._find_git()
            findings, error = leak_scan.scan_deny_list(
                git_exe, repo, root_sha, ["ROOT_FILE_MARKER_XYZ"],
            )
            self.assertIsNone(error)
            self.assertTrue(len(findings) > 0, "root commit file content should be scanned")
            self.assertTrue(any(f[1] != "message" for f in findings),
                            "finding should be from file content, not message")

    def test_plus_plus_plus_line_scanned(self):
        """Content lines starting with '+++' in the actual file should be detected."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            tricky = os.path.join(repo, "tricky.txt")
            with open(tricky, "w") as f:
                f.write("+++PRIVATE_STRING_HERE\n")
            _git(repo, "add", "tricky.txt")
            _git(repo, "commit", "-m", "add tricky file")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            git_exe = leak_scan._find_git()
            findings, error = leak_scan.scan_deny_list(
                git_exe, repo, f"{parent}..{head}", ["PRIVATE_STRING_HERE"],
            )
            self.assertIsNone(error)
            self.assertTrue(len(findings) > 0, "content starting with +++ should be scanned")

    def test_plus_plus_b_in_content_does_not_break_parser(self):
        """A file line starting with '++ b/' must not switch the parser out of hunk mode."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            tricky = os.path.join(repo, "doc.txt")
            with open(tricky, "w") as f:
                f.write("++ b/fake-header\n")
                f.write("AFTER_FAKE_HEADER_SECRET\n")
            _git(repo, "add", "doc.txt")
            _git(repo, "commit", "-m", "add doc with diff-like content")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            git_exe = leak_scan._find_git()
            findings, error = leak_scan.scan_deny_list(
                git_exe, repo, f"{parent}..{head}", ["AFTER_FAKE_HEADER_SECRET"],
            )
            self.assertIsNone(error)
            self.assertTrue(any(f[1] == "doc.txt" for f in findings),
                            "line after ++ b/ content should still be scanned")

    def test_multi_file_findings_identify_correct_file(self):
        """In a multi-file commit, each finding should identify its own file."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            f1 = os.path.join(repo, "first.txt")
            with open(f1, "w") as f:
                f.write("clean content\n")
            f2 = os.path.join(repo, "second.txt")
            with open(f2, "w") as f:
                f.write("MULTI_FILE_SECRET_XYZ\n")
            _git(repo, "add", "first.txt", "second.txt")
            _git(repo, "commit", "-m", "add two files")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            git_exe = leak_scan._find_git()
            findings, error = leak_scan.scan_deny_list(
                git_exe, repo, f"{parent}..{head}", ["MULTI_FILE_SECRET_XYZ"],
            )
            self.assertIsNone(error)
            self.assertTrue(len(findings) > 0, "should find the secret in second file")
            self.assertTrue(any(f[1] == "second.txt" for f in findings),
                            "finding should identify second.txt, not first.txt")


class TestOutputRedaction(unittest.TestCase):
    def test_output_redacts_path_containing_deny_entry(self):
        """A file path containing a deny-list entry must be replaced with file#N."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            secret_dir = os.path.join(repo, "CLIENT_NAME_SECRET")
            os.makedirs(secret_dir)
            secret_file = os.path.join(secret_dir, "data.txt")
            with open(secret_file, "w") as f:
                f.write("key=CLIENT_NAME_SECRET\n")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "add data")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            deny_file = os.path.join(tmp, "deny.txt")
            with open(deny_file, "w") as f:
                f.write("CLIENT_NAME_SECRET\n")
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", f"{parent}..{head}",
                 "--deny-list", deny_file,
                 "--root", repo],
                capture_output=True,
                env=_env_with_gitleaks(tmp),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.returncode, 1, "should report findings")
            stdout = result.stdout.decode("utf-8", "replace")
            stderr = result.stderr.decode("utf-8", "replace")
            combined = stdout + stderr
            self.assertNotIn("CLIENT_NAME_SECRET", combined,
                             "file path containing private string must not appear in output")
            self.assertIn("file#", stdout, "redacted path should use file#N")

    def test_output_shows_safe_path(self):
        """A file path not containing any deny-list entry should be shown as-is."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            safe_file = os.path.join(repo, "config.txt")
            with open(safe_file, "w") as f:
                f.write("key=LISTED_VALUE_XYZ\n")
            _git(repo, "add", "config.txt")
            _git(repo, "commit", "-m", "add config")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            deny_file = os.path.join(tmp, "deny.txt")
            with open(deny_file, "w") as f:
                f.write("LISTED_VALUE_XYZ\n")
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", f"{parent}..{head}",
                 "--deny-list", deny_file,
                 "--root", repo],
                capture_output=True,
                env=_env_with_gitleaks(tmp),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.returncode, 1, "should report findings")
            stdout = result.stdout.decode("utf-8", "replace")
            self.assertIn("config.txt", stdout,
                          "safe path should appear in output")


class TestGitleaksDetection(unittest.TestCase):
    def test_gitleaks_detects_planted_secret(self):
        """Gitleaks should detect a planted AWS-style key in a committed file."""
        gitleaks = leak_scan._find_gitleaks()
        if gitleaks is None:
            self.skipTest("gitleaks not installed")
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            secret_file = os.path.join(repo, "creds.txt")
            with open(secret_file, "w") as f:
                prefix = "sk-proj-"
                suffix = "abcdef1234567890" * 3 + "ab"
                f.write(f'api_key = "{prefix}{suffix}"\n')
            _git(repo, "add", "creds.txt")
            _git(repo, "commit", "-m", "add creds")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            findings, error = leak_scan.scan_gitleaks(gitleaks, repo, f"{parent}..{head}")
            self.assertIsNone(error)
            self.assertTrue(len(findings) > 0, "gitleaks should detect the planted key")
            self.assertIn("secret:", findings[0][2])


    def test_gitleaks_cli_exits_1_on_planted_secret(self):
        """The CLI should exit 1 and print the finding when gitleaks detects a secret."""
        gitleaks = shutil.which("gitleaks")
        if gitleaks is None:
            self.skipTest("gitleaks not installed")
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            secret_file = os.path.join(repo, "creds.txt")
            with open(secret_file, "w") as f:
                prefix = "sk-proj-"
                suffix = "abcdef1234567890" * 3 + "ab"
                f.write(f'api_key = "{prefix}{suffix}"\n')
            _git(repo, "add", "creds.txt")
            _git(repo, "commit", "-m", "add creds")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", f"{parent}..{head}"],
                capture_output=True,
                cwd=repo,
            )
            self.assertEqual(result.returncode, 1, "CLI should exit 1 on a finding")
            stdout_text = result.stdout.decode("utf-8", "replace")
            self.assertIn("secret:", stdout_text)
            self.assertIn(head[:12], stdout_text, "output must include commit hash")
            self.assertIn("creds.txt", stdout_text, "output must include filename")
            self.assertNotIn(prefix + suffix, stdout_text, "secret value must be redacted")
            stderr_text = result.stderr.decode("utf-8", "replace")
            self.assertNotIn(prefix + suffix, stderr_text, "secret must not leak to stderr")


class TestTmpdirGuard(unittest.TestCase):
    def test_tmpdir_inside_worktree_refused(self):
        """scan_gitleaks refuses when TMPDIR resolves inside the worktree."""
        gitleaks = shutil.which("gitleaks")
        if gitleaks is None:
            self.skipTest("gitleaks not installed")
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            inner_tmp = os.path.join(repo, "tmp_inside")
            os.makedirs(inner_tmp, exist_ok=True)
            old_tmp = os.environ.get("TMPDIR"), os.environ.get("TEMP"), os.environ.get("TMP")
            try:
                os.environ["TMPDIR"] = inner_tmp
                os.environ["TEMP"] = inner_tmp
                os.environ["TMP"] = inner_tmp
                tempfile.tempdir = None
                findings, err = leak_scan.scan_gitleaks(gitleaks, repo, "HEAD~1..HEAD")
                self.assertIsNotNone(err)
                self.assertIn("temp directory", err)
            finally:
                for var, val in zip(("TMPDIR", "TEMP", "TMP"), old_tmp):
                    if val is None:
                        os.environ.pop(var, None)
                    else:
                        os.environ[var] = val
                tempfile.tempdir = None


class TestGitleaksMissing(unittest.TestCase):
    def test_exits_1_when_gitleaks_missing(self):
        git_exe = leak_scan._find_git()
        if not git_exe:
            self.skipTest("git not found")
        git_dir = os.path.dirname(git_exe)
        result = subprocess.run(
            [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
             "--range", "HEAD~1..HEAD"],
            capture_output=True,
            env={**os.environ, "PATH": git_dir},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.assertEqual(result.returncode, 1)
        stderr = result.stderr.decode()
        self.assertIn("gitleaks", stderr.lower())


class TestScanErrors(unittest.TestCase):
    def test_message_read_failure_returns_error(self):
        """A failed commit message read should return an error, not pass silently."""
        git_exe = leak_scan._find_git()
        if not git_exe:
            self.skipTest("git not found")
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            findings, error = leak_scan.scan_deny_list(
                git_exe, repo, "deadbeef00000000000000000000000000000000", ["SOMETHING"],
            )
            self.assertIsNotNone(error, "bad range should produce an error")


class TestFindGit(unittest.TestCase):
    def test_finds_git(self):
        git = leak_scan._find_git()
        self.assertIsNotNone(git)
        self.assertTrue(os.path.isfile(git))


class TestPrePushHook(unittest.TestCase):
    def test_hook_is_executable_in_git(self):
        result = subprocess.run(
            ["git", "ls-files", "-s", "scripts/hooks/pre-push"],
            capture_output=True, cwd=str(SCRIPTS.parent),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        output = result.stdout.decode()
        self.assertTrue(output.startswith("100755"), f"pre-push not 100755: {output}")

    def test_hook_blocks_without_python(self):
        """The hook must exit 1 (block), not 0 (allow), when python is unavailable."""
        sh_exe = shutil.which("sh")
        if not sh_exe:
            self.skipTest("sh not found")
        git_exe = leak_scan._find_git()
        if not git_exe:
            self.skipTest("git not found")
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

    def test_hook_allows_clean_push(self):
        """A push with clean content should exit 0 (allow)."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            clean = os.path.join(repo, "safe.txt")
            with open(clean, "w") as f:
                f.write("nothing secret here\n")
            _git(repo, "add", "safe.txt")
            _git(repo, "commit", "-m", "clean content")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            hook = SCRIPTS / "hooks" / "pre-push"
            stdin_line = f"refs/heads/main {head} refs/heads/main {parent}\n".encode()
            result = subprocess.run(
                ["sh", str(hook), "origin", "https://example.com/repo.git"],
                capture_output=True, input=stdin_line, cwd=repo,
                env=_env_with_gitleaks(tmp),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(result.returncode, 0,
                             f"clean push should be allowed; stderr: {result.stderr.decode()}")


class TestGitleaksVersion(unittest.TestCase):
    def test_check_gitleaks_version(self):
        gitleaks = leak_scan._find_gitleaks()
        if gitleaks is None:
            self.skipTest("gitleaks not installed")
        self.assertTrue(leak_scan._check_gitleaks_version(gitleaks))


if __name__ == "__main__":
    unittest.main()
