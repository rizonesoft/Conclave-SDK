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
    def test_missing_file_returns_empty(self):
        self.assertEqual(leak_scan.load_deny_list("/nonexistent/path"), [])

    def test_none_returns_empty(self):
        self.assertEqual(leak_scan.load_deny_list(None), [])

    def test_reads_entries(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("# comment\n")
            f.write("secret-token-abc\n")
            f.write("\n")
            f.write("another-entry\n")
            path = f.name
        try:
            entries = leak_scan.load_deny_list(path)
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
            with self.assertRaises(SystemExit) as cm:
                leak_scan.load_deny_list(link)
            self.assertEqual(cm.exception.code, 2)

    def test_directory_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit) as cm:
                leak_scan.load_deny_list(tmp)
            self.assertEqual(cm.exception.code, 2)


class TestScanDenyList(unittest.TestCase):
    def test_empty_entries_returns_empty(self):
        result = leak_scan.scan_deny_list("git", ".", "HEAD~1..HEAD", [])
        self.assertEqual(result, [])

    def test_deny_list_hit_in_added_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo(tmp)
            deny = os.path.join(tmp, "deny.txt")
            with open(deny, "w") as f:
                f.write("FORBIDDEN_VALUE\n")
            secret_file = os.path.join(repo, "config.txt")
            with open(secret_file, "w") as f:
                f.write("key=FORBIDDEN_VALUE\n")
            _git(repo, "add", "config.txt")
            _git(repo, "commit", "-m", "add config")
            head = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            parent = _git(repo, "rev-parse", "HEAD~1").stdout.decode().strip()
            git_exe = leak_scan._find_git()
            entries = leak_scan.load_deny_list(deny)
            findings = leak_scan.scan_deny_list(git_exe, repo, f"{parent}..{head}", entries)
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
            findings = leak_scan.scan_deny_list(
                git_exe, repo, f"{parent}..{head}", ["SECRET_TOKEN_XYZ"],
            )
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
            findings = leak_scan.scan_deny_list(
                git_exe, repo, f"{parent}..{head}", ["WONT_MATCH_ANYTHING"],
            )
            self.assertEqual(findings, [])


class TestGitleaksMissing(unittest.TestCase):
    def test_exits_1_when_gitleaks_missing(self):
        result = subprocess.run(
            [sys.executable, "-I", str(SCRIPTS / "leak_scan.py"),
             "--range", "HEAD~1..HEAD"],
            capture_output=True,
            env={**os.environ, "PATH": ""},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.assertNotEqual(result.returncode, 0)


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

    def test_hook_skips_private_remote(self):
        hook = SCRIPTS / "hooks" / "pre-push"
        result = subprocess.run(
            ["sh", str(hook), "private", "https://example.com/private.git"],
            capture_output=True, input=b"",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.assertEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
