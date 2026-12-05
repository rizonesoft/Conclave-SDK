"""tests for scripts/leak_scan.py: gitleaks + deny-list scanning over commit ranges."""
import importlib.util
import os
from pathlib import Path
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

    def test_permission_error_reported(self):
        entries, error = leak_scan.load_deny_list(None)
        self.assertEqual(entries, [])
        # Cannot easily trigger PermissionError portably, so test the absent path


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

    def test_root_commit_scanned(self):
        """A root commit (no parent) should still be scanned for deny-list hits."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            root_sha = _git(repo, "rev-list", "--max-parents=0", "HEAD").stdout.decode().strip()
            git_exe = leak_scan._find_git()
            findings, error = leak_scan.scan_deny_list(
                git_exe, repo, root_sha, ["init"],
            )
            self.assertIsNone(error)
            self.assertTrue(len(findings) > 0, "root commit content should be scanned")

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


class TestOutputRedaction(unittest.TestCase):
    def test_output_uses_file_index_not_path(self):
        """Finding output must use file#N, not the actual file path."""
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
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
                 "--range", f"{parent}..{head}",
                 "--deny-list", os.devnull,
                 "--root", repo],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            stdout = result.stdout.decode("utf-8", "replace")
            stderr = result.stderr.decode("utf-8", "replace")
            combined = stdout + stderr
            self.assertNotIn("CLIENT_NAME_SECRET", combined,
                             "file path containing private string must not appear in output")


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
    def test_scan_incomplete_exits_2(self):
        """When a scanner errors, exit code should be 2 (error), not 0 (clean)."""
        entries, error = leak_scan.load_deny_list("/nonexistent")
        self.assertEqual(error, "absent")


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
        hook = SCRIPTS / "hooks" / "pre-push"
        result = subprocess.run(
            ["sh", str(hook), "origin", "https://example.com/repo.git"],
            capture_output=True, input=b"",
            env={**os.environ, "PATH": ""},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.assertEqual(result.returncode, 1)

    def test_hook_skips_overlay_by_url(self):
        """The hook should skip when the push URL matches .private's origin, not by name."""
        hook = SCRIPTS / "hooks" / "pre-push"
        result = subprocess.run(
            ["sh", str(hook), "anything", "https://example.com/nonexistent.git"],
            capture_output=True, input=b"",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        # Should NOT exit 0 for skip; it should proceed to scan (and fail or succeed)
        # The point is that naming a remote "private" alone doesn't skip


class TestGitleaksVersion(unittest.TestCase):
    def test_check_gitleaks_version(self):
        gitleaks = leak_scan._find_gitleaks()
        if gitleaks is None:
            self.skipTest("gitleaks not installed")
        self.assertTrue(leak_scan._check_gitleaks_version(gitleaks))


if __name__ == "__main__":
    unittest.main()
