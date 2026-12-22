"""kits/todo scripts/hooks/pre-commit: a commit that stages TODO changes with a stale plan is refused before CI sees it."""
import json
import os
import pathlib
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import forge  # noqa: E402
from test_todo_graph import todo_file  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[1]
KIT = REPO / "kits" / "todo" / "templates"
HOOK = "scripts/hooks/pre-commit"
# Where each installed file comes from: the todo kit, and the reviewer kit for the dispatcher stamping loads.
FILES = {"scripts/todo-graph.py": KIT / "scripts/todo-graph.py",
         "scripts/lib/todo_graph.py": KIT / "scripts/lib/todo_graph.py",
         "scripts/review-dispatch.py": REPO / "kits/reviewer/templates/scripts/review-dispatch.py",
         HOOK: KIT / HOOK}

class Scratch:
    """A throwaway folder that can still be removed after git marks its objects read-only."""

    def __init__(self):
        self.name = tempfile.mkdtemp()

    def cleanup(self):
        for path in pathlib.Path(self.name).rglob("*"):
            os.chmod(path, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
        shutil.rmtree(self.name, ignore_errors=True)



@unittest.skipUnless(shutil.which("git"), "needs git (which runs the hook with its own shell)")
class PreCommitHook(unittest.TestCase):
    def setUp(self):
        self.tmp = Scratch()
        self.root = pathlib.Path(self.tmp.name)
        for rel, source in FILES.items():
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, self.root / rel)
        (self.root / HOOK).chmod(0o755)  # git runs only an executable hook on Linux
        todo = self.root / "todo/00-workspace"
        todo.mkdir(parents=True)
        (todo / "TODO-01-a.md").write_text(todo_file([(1, "A", 0, "none", "--")]), encoding="utf-8")
        (todo / "INDEX.md").write_text("# Index\n- TODO-01-a.md\n", encoding="utf-8")
        (self.root / "todo/TODO-00-INDEX.md").write_text("# Index\n- 00-workspace/TODO-01-a.md\n", encoding="utf-8")
        self.sync()
        for args in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "T"],
                     ["config", "core.autocrlf", "false"], ["add", "-A"], ["commit", "-qm", "seed"],
                     ["config", "core.hooksPath", "scripts/hooks"]):
            self.git(*args)

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True, check=True)

    def sync(self):
        subprocess.run([sys.executable, str(self.root / "scripts/todo-graph.py"), "plan", "--sync"], check=True,
                       capture_output=True)

    def commit(self):
        return subprocess.run(["git", "-C", str(self.root), "commit", "-qm", "tick"], capture_output=True, text=True)

    def tick(self):
        path = self.root / "todo/00-workspace/TODO-01-a.md"
        path.write_text(path.read_text(encoding="utf-8").replace("- [ ] Work.", "- [x] Work."), encoding="utf-8")

    def test_a_todo_change_with_a_stale_plan_is_refused(self):
        self.tick()
        self.git("add", "todo/00-workspace/TODO-01-a.md")
        result = self.commit()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("plan --sync", result.stderr)
        self.sync()
        self.git("add", "-A")
        self.assertEqual(self.commit().returncode, 0)

    def test_a_todo_change_with_a_synced_plan_is_accepted(self):
        self.tick()
        self.sync()
        self.git("add", "-A")
        result = self.commit()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_unstaged_todo_changes_are_refused(self):
        self.tick()
        self.sync()
        self.git("add", "todo/00-workspace/TODO-01-a.md")  # the synced plan is left unstaged
        result = self.commit()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("todo/ has unstaged or untracked changes", result.stderr)

    def test_an_untracked_review_file_beside_a_todo_change_is_refused(self):
        self.tick()
        self.sync()
        (self.root / "docs/reviews").mkdir(parents=True)
        (self.root / "docs/reviews/d00-t01-s1.json").write_text("{}\n", encoding="utf-8")  # left out of the commit
        self.git("add", "todo")
        result = self.commit()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("docs/reviews/ has unstaged or untracked changes", result.stderr)

    def test_an_ignored_review_file_beside_a_todo_change_is_refused(self):
        self.tick()
        self.sync()
        (self.root / "docs/reviews").mkdir(parents=True)
        (self.root / "docs/reviews/d00-t01-s1.json").write_text("{}\n", encoding="utf-8")
        (self.root / ".git/info/exclude").write_text("docs/reviews/\n", encoding="utf-8")
        self.git("add", "todo")
        result = self.commit()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("docs/reviews/ has unstaged or untracked changes", result.stderr)

    def test_an_evidence_only_commit_that_breaks_the_graph_is_refused(self):
        (self.root / "docs/reviews").mkdir(parents=True)
        (self.root / "docs/reviews/legacy-receipts.json").write_text("not json\n", encoding="utf-8")
        self.git("add", "docs/reviews")  # no todo/ change staged
        result = self.commit()
        self.assertNotEqual(result.returncode, 0)

    def configure(self, receipts):
        """D03 T01 §4: the receipts folder is todo/plan.json's layout.receipts; the hook reads it from the graph."""
        (self.root / "todo/plan.json").write_text('{"layout": {"receipts": "%s"}}\n' % receipts, encoding="utf-8")
        self.git("add", "todo/plan.json")
        result = self.commit()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_the_configured_receipts_folder_is_the_one_the_hook_watches(self):
        self.configure("reviews")
        (self.root / "reviews").mkdir()
        (self.root / "reviews/legacy-receipts.json").write_text("not json\n", encoding="utf-8")
        self.git("add", "reviews")  # evidence only, in the configured folder: checked, and the graph refuses it
        result = self.commit()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("reviews/legacy-receipts.json is not JSON", result.stderr)
        self.git("rm", "-q", "--cached", "reviews/legacy-receipts.json")
        (self.root / "reviews/legacy-receipts.json").unlink()
        (self.root / "docs/reviews").mkdir(parents=True)
        (self.root / "docs/reviews/legacy-receipts.json").write_text("not json\n", encoding="utf-8")
        self.git("add", "docs/reviews")  # the default folder is no longer evidence here
        self.assertEqual(self.commit().returncode, 0)

    def test_an_untracked_file_in_the_configured_folder_beside_a_todo_change_is_refused(self):
        self.configure("reviews")
        self.tick()
        self.sync()
        (self.root / "reviews").mkdir()
        (self.root / "reviews/d00-t01-s1.json").write_text("{}\n", encoding="utf-8")  # left out of the commit
        self.git("add", "todo")
        result = self.commit()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("reviews/ has unstaged or untracked changes", result.stderr)
        (self.root / "reviews/d00-t01-s1.json").unlink()
        self.assertEqual(self.commit().returncode, 0, "the fully staged commit is accepted")

    def test_an_unstaged_layout_cannot_move_the_hook_off_the_committed_folder(self):
        # D03 T01 §4 round 1: the commit holds the staged todo/plan.json (none: docs/reviews), the working tree says
        # reviews; broken evidence staged in docs/reviews must still be checked, and refused until plan.json is staged.
        (self.root / "docs/reviews").mkdir(parents=True)
        (self.root / "docs/reviews/legacy-receipts.json").write_text("not json\n", encoding="utf-8")
        self.git("add", "docs/reviews")
        (self.root / "todo/plan.json").write_text('{"layout": {"receipts": "reviews"}}\n', encoding="utf-8")
        result = self.commit()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("todo/ has unstaged or untracked changes", result.stderr)

    def configure_plan(self):
        """D03 T01 §7: the plan at todo/plan.json's layout.plan, docs/plan.md, committed in sync."""
        (self.root / "todo/plan.json").write_text('{"layout": {"plan": "docs/plan.md"}}\n', encoding="utf-8")
        (self.root / "todo/implementation-plan.md").unlink()
        self.sync()
        self.git("add", "-A")
        result = self.commit()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_commit_staging_only_a_corrupted_configured_plan_is_refused(self):
        self.configure_plan()
        with open(self.root / "docs/plan.md", "a", encoding="utf-8") as handle:
            handle.write("a line plan --sync did not write\n")
        self.git("add", "docs/plan.md")  # no todo/ change staged: the plan alone is evidence
        result = self.commit()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("stage docs/plan.md", result.stderr)

    def test_a_stale_staged_plan_beside_a_current_unstaged_one_is_refused(self):
        self.configure_plan()
        self.tick()
        self.git("add", "todo")  # the staged plan is the old one
        self.sync()  # the working tree's is current, and unstaged
        result = self.commit()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("docs/plan.md has unstaged or untracked changes", result.stderr)
        self.git("add", "docs/plan.md")
        self.assertEqual(self.commit().returncode, 0, "the fully staged commit is accepted")

    def test_a_layout_the_graph_cannot_read_is_refused(self):
        (self.root / "todo/plan.json").write_text('{"layout": {"receipts": "../out"}}\n', encoding="utf-8")
        (self.root / "notes.txt").write_text("x\n", encoding="utf-8")
        self.git("add", "notes.txt")
        result = self.commit()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("todo/plan.json: layout receipts must be a folder inside the repository", result.stderr)

    def test_a_commit_without_todo_changes_is_not_checked(self):
        (self.root / "notes.txt").write_text("x\n", encoding="utf-8")
        (self.root / "todo/00-workspace/TODO-01-a.md").write_text("broken\n", encoding="utf-8")  # unstaged, untouched
        self.git("add", "notes.txt")
        self.assertEqual(self.commit().returncode, 0)


@unittest.skipUnless(shutil.which("git"), "needs git (which runs the hook with its own shell)")
class PreCommitCrlfPythonOutput(unittest.TestCase):
    """D06 T04 §6: native Windows Python CRLF stdout under POSIX sh / Git Bash."""

    def setUp(self):
        self.tmp = Scratch()
        self.root = pathlib.Path(self.tmp.name)
        for rel, source in FILES.items():
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, self.root / rel)
        (self.root / HOOK).chmod(0o755)
        todo = self.root / "todo/00-workspace"
        todo.mkdir(parents=True)
        (todo / "TODO-01-a.md").write_text(todo_file([(1, "A", 0, "none", "--")]), encoding="utf-8")
        (todo / "INDEX.md").write_text("# Index\n- TODO-01-a.md\n", encoding="utf-8")
        (self.root / "todo/TODO-00-INDEX.md").write_text("# Index\n- 00-workspace/TODO-01-a.md\n", encoding="utf-8")
        self.sync()
        for args in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "T"],
                     ["config", "core.autocrlf", "false"], ["add", "-A"], ["commit", "-qm", "seed"],
                     ["config", "core.hooksPath", "scripts/hooks"]):
            self.git(*args)
        self.bin_tmp = Scratch()
        self.bin_dir = pathlib.Path(self.bin_tmp.name)
        self.log_path = self.bin_dir / "proxy-log.jsonl"
        self.hits_path = self.bin_dir / "proxy-hits.txt"
        proxy_py = self.bin_dir / "crlf_proxy.py"
        proxy_py.write_text(
            "import json, os, pathlib, subprocess, sys\n"
            "real_py = sys.argv[1]\n"
            "rest = sys.argv[2:]\n"
            "hits_file = os.environ.get('CONCLAVE_PROXY_HITS')\n"
            "if hits_file:\n"
            "    with open(hits_file, 'a', encoding='utf-8') as fh:\n"
            "        fh.write('1\\n')\n"
            "log_file = os.environ.get('CONCLAVE_TEST_LOG')\n"
            "if log_file and len(rest) >= 3 and rest[0] == '-I' and rest[1] == '-c' and 'glob(\"[0-9][0-9]-*/TODO-*.md\")' in rest[2]:\n"
            "    wt_dir = pathlib.Path(rest[3]) if len(rest) > 3 else None\n"
            "    pid_files = {}\n"
            "    if wt_dir is not None and wt_dir.parent.is_dir():\n"
            "        for p in sorted(wt_dir.parent.iterdir()):\n"
            "            if p.name.endswith('.pid'):\n"
            "                pid_files[p.name] = p.read_bytes().decode('latin-1')\n"
            "    rec = {'kind': 'check_fresh_tree', 'args': rest[3:], 'pid_files': pid_files}\n"
            "    with open(log_file, 'a', encoding='utf-8') as fh:\n"
            "        fh.write(json.dumps(rec) + '\\n')\n"
            "res = subprocess.run([real_py, *rest], stdin=sys.stdin.buffer, stdout=subprocess.PIPE)\n"
            "out = res.stdout.replace(b'\\r\\n', b'\\n').replace(b'\\n', b'\\r\\n')\n"
            "sys.stdout.buffer.write(out)\n"
            "sys.stdout.buffer.flush()\n"
            "sys.exit(res.returncode)\n",
            encoding="utf-8",
            newline="\n",
        )
        wrapper = self.bin_dir / "python3"
        real_py_posix = pathlib.Path(sys.executable).as_posix()
        proxy_posix = proxy_py.as_posix()
        wrapper.write_text(
            f"#!/bin/sh\nexec {shlex.quote(real_py_posix)} -I {shlex.quote(proxy_posix)} {shlex.quote(real_py_posix)} \"$@\"\n",
            encoding="utf-8",
            newline="\n",
        )
        wrapper.chmod(0o755)
        self.crlf_env = dict(os.environ)
        self.crlf_env["PATH"] = str(self.bin_dir) + os.pathsep + self.crlf_env.get("PATH", "")
        self.crlf_env["CONCLAVE_PROXY_HITS"] = str(self.hits_path)

    def tearDown(self):
        self.bin_tmp.cleanup()
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True, check=True)

    def sync(self):
        subprocess.run([sys.executable, str(self.root / "scripts/todo-graph.py"), "plan", "--sync"], check=True,
                       capture_output=True)

    def commit(self):
        return subprocess.run(["git", "-C", str(self.root), "commit", "-qm", "tick"], capture_output=True, text=True)

    def tick(self):
        path = self.root / "todo/00-workspace/TODO-01-a.md"
        path.write_text(path.read_text(encoding="utf-8").replace("- [ ] Work.", "- [x] Work."), encoding="utf-8")

    def commit_crlf(self):
        before = len(self.hits_path.read_text(encoding="utf-8").splitlines()) if self.hits_path.exists() else 0
        res = subprocess.run(
            ["git", "-C", str(self.root), "commit", "-qm", "crlf-test"],
            capture_output=True, text=True, env=self.crlf_env,
        )
        after = len(self.hits_path.read_text(encoding="utf-8").splitlines()) if self.hits_path.exists() else 0
        self.assertGreater(after, before, "CRLF proxy python3 wrapper was not invoked by pre-commit")
        return res

    def _find_sh(self):
        git_path = shutil.which("git")
        if os.name == "nt" and git_path:
            git_dir = pathlib.Path(git_path).resolve().parent
            for rel in ("../bin/sh.exe", "../usr/bin/sh.exe", "../../usr/bin/sh.exe"):
                cand = (git_dir / rel).resolve()
                if cand.is_file():
                    return str(cand)
        return shutil.which("sh")

    def test_staged_crlf_working_tree_and_index_receipts_isolated(self):
        # 1. Identical layout (docs/reviews): receipt-only broken commit must be refused with graph diagnostic.
        (self.root / "docs/reviews").mkdir(parents=True)
        (self.root / "docs/reviews/legacy-receipts.json").write_text("not json\n", encoding="utf-8")
        self.git("add", "docs/reviews")
        r_same = self.commit_crlf()
        self.assertNotEqual(r_same.returncode, 0, "CRLF receipts path must not skip validation")
        self.assertIn("docs/reviews/legacy-receipts.json is not JSON", r_same.stderr)
        self.git("rm", "-q", "--cached", "docs/reviews/legacy-receipts.json")
        (self.root / "docs/reviews/legacy-receipts.json").unlink()

        # 2. Working-tree receipts isolated from staged receipts: index=docs/reviews, working tree=wt-reviews (unstaged).
        (self.root / "todo/plan.json").write_text('{"layout": {"receipts": "wt-reviews"}}\n', encoding="utf-8")
        (self.root / "wt-reviews").mkdir()
        (self.root / "wt-reviews/legacy-receipts.json").write_text("not json\n", encoding="utf-8")
        self.git("add", "wt-reviews")
        r_wt = self.commit_crlf()
        self.assertNotEqual(r_wt.returncode, 0, "CRLF working-tree receipts capture must trigger hook")
        self.assertIn("todo/ has unstaged or untracked changes", r_wt.stderr)
        self.git("rm", "-q", "--cached", "wt-reviews/legacy-receipts.json")
        (self.root / "wt-reviews/legacy-receipts.json").unlink()

        # 3. Staged receipts isolated from working-tree receipts: index=idx-reviews, working tree=wt-reviews (unstaged).
        (self.root / "todo/plan.json").write_text('{"layout": {"receipts": "idx-reviews"}}\n', encoding="utf-8")
        self.git("add", "todo/plan.json")
        self.assertEqual(self.commit().returncode, 0)
        (self.root / "todo/plan.json").write_text('{"layout": {"receipts": "wt-reviews"}}\n', encoding="utf-8")
        (self.root / "idx-reviews").mkdir()
        (self.root / "idx-reviews/legacy-receipts.json").write_text("not json\n", encoding="utf-8")
        self.git("add", "idx-reviews")
        r_idx = self.commit_crlf()
        self.assertNotEqual(r_idx.returncode, 0, "CRLF staged receipts capture must trigger hook")
        self.assertIn("todo/ has unstaged or untracked changes", r_idx.stderr)

    def test_staged_crlf_working_tree_and_index_relocated_plan_isolated(self):
        # 1. Identical relocated plan (docs/plan-a.md): corrupted plan-only commit must be refused.
        (self.root / "todo/plan.json").write_text('{"layout": {"plan": "docs/plan-a.md"}}\n', encoding="utf-8")
        (self.root / "todo/implementation-plan.md").unlink()
        self.sync()
        self.git("add", "-A")
        self.assertEqual(self.commit().returncode, 0)

        with open(self.root / "docs/plan-a.md", "a", encoding="utf-8") as fh:
            fh.write("corrupted line\n")
        self.git("add", "docs/plan-a.md")
        r_same = self.commit_crlf()
        self.assertNotEqual(r_same.returncode, 0, "CRLF relocated plan-only commit must not skip validation")
        self.assertIn("stage docs/plan-a.md", r_same.stderr)
        self.git("reset", "-q", "HEAD", "--", "docs/plan-a.md")
        self.git("checkout", "--", "docs/plan-a.md")

        # 2. Working-tree plan isolated from staged plan: index=docs/plan-a.md, working tree=docs/plan-b.md (unstaged).
        (self.root / "todo/plan.json").write_text('{"layout": {"plan": "docs/plan-b.md"}}\n', encoding="utf-8")
        (self.root / "docs/plan-b.md").write_text(
            "# Plan\n\nGenerated by `python scripts/todo-graph.py plan --sync`; do not edit by hand.\n",
            encoding="utf-8",
        )
        self.git("add", "docs/plan-b.md")
        r_wt = self.commit_crlf()
        self.assertNotEqual(r_wt.returncode, 0, "CRLF working-tree plan capture must trigger hook")
        self.assertIn("todo/ has unstaged or untracked changes", r_wt.stderr)
        self.git("rm", "-q", "--cached", "docs/plan-b.md")
        (self.root / "docs/plan-b.md").unlink()

        # 3. Staged plan isolated from working-tree plan: index=docs/plan-a.md, working tree=docs/plan-b.md (unstaged).
        with open(self.root / "docs/plan-a.md", "a", encoding="utf-8") as fh:
            fh.write("staged plan edit\n")
        self.git("add", "docs/plan-a.md")
        r_idx = self.commit_crlf()
        self.assertNotEqual(r_idx.returncode, 0, "CRLF staged plan capture must trigger hook")
        self.assertIn("todo/ has unstaged or untracked changes", r_idx.stderr)

    def test_layout_receipts_with_cr_is_refused(self):
        (self.root / "todo/plan.json").write_text('{"layout": {"receipts": "docs/rev\\riews"}}\n', encoding="utf-8")
        (self.root / "notes.txt").write_text("x\n", encoding="utf-8")
        self.git("add", "notes.txt")
        result = self.commit_crlf()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("todo/plan.json: layout receipts must be a folder inside the repository", result.stderr)

    def test_installed_hook_matches_kit_bytes(self):
        self.assertEqual(
            (REPO / HOOK).read_bytes(),
            (KIT / HOOK).read_bytes(),
            "installed scripts/hooks/pre-commit must match kits/todo/templates/scripts/hooks/pre-commit byte for byte",
        )

    def test_staged_git_diff_and_index_config_read_failures_fail_closed(self):
        sh = self._find_sh()
        if not sh:
            self.skipTest("needs POSIX sh")

        # 1. Genuinely unrelated staged file under CRLF Python stdout is accepted.
        (self.root / "notes.txt").write_text("unrelated\n", encoding="utf-8")
        self.git("add", "notes.txt")
        r_ok = self.commit_crlf()
        self.assertEqual(r_ok.returncode, 0, r_ok.stdout + r_ok.stderr)

        # 2. Failed `git diff --cached --name-only` (unreadable HEAD tree) must fail closed (never exit 0 via empty grep).
        tree_oid = self.git("rev-parse", "HEAD^{tree}").stdout.strip()
        tree_obj = self.root / ".git" / "objects" / tree_oid[:2] / tree_oid[2:]
        self.assertTrue(tree_obj.is_file(), f"expected loose HEAD tree object at {tree_obj}")
        tree_bytes = tree_obj.read_bytes()
        os.chmod(tree_obj, stat.S_IWRITE | stat.S_IREAD)
        tree_obj.unlink()
        try:
            r_diff = subprocess.run(
                [sh, str(self.root / HOOK)],
                cwd=str(self.root), capture_output=True, text=True, env=self.crlf_env,
            )
            self.assertNotEqual(r_diff.returncode, 0, "failed git diff --cached must refuse the commit")
            self.assertRegex(r_diff.stderr, r"bad tree object|unable to read tree")
        finally:
            tree_obj.write_bytes(tree_bytes)

        # 3. Staged todo/plan.json whose blob cannot be read must fail closed (never fall back to '{}').
        (self.root / "todo/plan.json").write_text('{"layout": {"receipts": "custom-reviews"}}\n', encoding="utf-8")
        self.git("add", "todo/plan.json")
        blob_oid = self.git("rev-parse", ":todo/plan.json").stdout.strip()
        obj_path = self.root / ".git" / "objects" / blob_oid[:2] / blob_oid[2:]
        self.assertTrue(obj_path.is_file(), f"expected loose blob object at {obj_path}")
        os.chmod(obj_path, stat.S_IWRITE | stat.S_IREAD)
        obj_path.unlink()
        r_cfg = subprocess.run(
            [sh, str(self.root / HOOK)],
            cwd=str(self.root), capture_output=True, text=True, env=self.crlf_env,
        )
        self.assertNotEqual(r_cfg.returncode, 0, "unreadable staged :todo/plan.json must fail closed")

        # 4. Staged :todo/plan.json containing an embedded NUL byte must not be sanitized by shell variable capture.
        (self.root / "todo/plan.json").write_text("{}\n", encoding="utf-8")
        nul_blob = subprocess.run(
            ["git", "-C", str(self.root), "hash-object", "-w", "--stdin"],
            input=b"{}\x00\n", capture_output=True, check=True,
        ).stdout.decode("ascii").strip()
        self.git("update-index", "--add", "--cacheinfo", f"100644,{nul_blob},todo/plan.json")
        r_nul = subprocess.run(
            [sh, str(self.root / HOOK)],
            cwd=str(self.root), capture_output=True, text=True, env=self.crlf_env,
        )
        self.assertNotEqual(r_nul.returncode, 0, "staged :todo/plan.json with embedded NUL must be refused")
        self.assertIn("unreadable todo/plan.json", r_nul.stderr)

    def test_commit_and_commit_range_crlf_wt_name_pid_and_per_record_parent_plan(self):
        sh = self._find_sh()
        if not sh:
            self.skipTest("needs POSIX sh")
        base_sha = self.git("rev-parse", "HEAD").stdout.strip()

        # Commit 1: relocate plan to docs/plan-v1.md and tick TODO item.
        (self.root / "todo/plan.json").write_text('{"layout": {"plan": "docs/plan-v1.md"}}\n', encoding="utf-8")
        (self.root / "todo/implementation-plan.md").unlink()
        self.sync()
        self.git("add", "-A")
        self.assertEqual(self.commit().returncode, 0)
        c1_sha = self.git("rev-parse", "HEAD").stdout.strip()

        # Commit 2: relocate plan to docs/plan-v2.md and tick TODO item.
        (self.root / "todo/plan.json").write_text('{"layout": {"plan": "docs/plan-v2.md"}}\n', encoding="utf-8")
        (self.root / "docs/plan-v1.md").unlink()
        self.tick()
        self.sync()
        self.git("add", "-A")
        self.assertEqual(self.commit().returncode, 0)
        c2_sha = self.git("rev-parse", "HEAD").stdout.strip()

        env = dict(self.crlf_env)
        env["CONCLAVE_TEST_LOG"] = str(self.log_path)

        # Single --commit mode under CRLF stdout.
        r_one = subprocess.run(
            [sh, str(self.root / HOOK), "--commit", c2_sha],
            cwd=str(self.root), capture_output=True, text=True, env=env,
        )
        self.assertEqual(r_one.returncode, 0, r_one.stdout + r_one.stderr)
        records = [json.loads(line) for line in self.log_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.assertEqual(len(records), 1, records)
        rec = records[0]
        wt_arg, c_plan_arg, p_plan_arg = rec["args"]
        self.assertNotIn("\r", wt_arg, f"wt_name must not contain CR: {wt_arg!r}")
        self.assertEqual(c_plan_arg, "docs/plan-v2.md")
        self.assertEqual(p_plan_arg, "docs/plan-v1.md")
        self.assertTrue(rec["pid_files"], "expected active .pid file during worktree validation")
        for pid_name, pid_content in rec["pid_files"].items():
            self.assertNotIn("\r", pid_name, f"pid filename must not contain CR: {pid_name!r}")
            self.assertNotIn("\r", pid_content, f"pid file content must not contain CR: {pid_content!r}")
            self.assertRegex(pid_content, r"^\d+\n$")

        # Multi-commit --commit-range mode under CRLF stdout: BOTH classified records must have clean p_plan.
        self.log_path.unlink()
        r_range = subprocess.run(
            [sh, str(self.root / HOOK), "--commit-range", base_sha, c2_sha],
            cwd=str(self.root), capture_output=True, text=True, env=env,
        )
        self.assertEqual(r_range.returncode, 0, r_range.stdout + r_range.stderr)
        range_records = [json.loads(line) for line in self.log_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.assertEqual(len(range_records), 2, range_records)
        self.assertEqual(range_records[0]["args"][1:], ["docs/plan-v1.md", "todo/implementation-plan.md"])
        self.assertEqual(range_records[1]["args"][1:], ["docs/plan-v2.md", "docs/plan-v1.md"])
        for entry in range_records:
            self.assertNotIn("\r", entry["args"][0])
            for pid_name, pid_content in entry["pid_files"].items():
                self.assertNotIn("\r", pid_name)
                self.assertNotIn("\r", pid_content)
                self.assertRegex(pid_content, r"^\d+\n$")



@unittest.skipUnless(shutil.which("git"), "needs git (which runs the hook with its own shell)")
class InstallAndDoctor(unittest.TestCase):
    """D01 T02 section 7: `forge.py kit <project> todo` enables the hook where nothing else owns the repository's
    hooks, and `forge.py doctor <project> todo` says what is left. Every fixture is set up by the installer alone:
    no hand copy of the hook, no chmod, no `git config core.hooksPath` unless the test is about another owner."""

    CONFLICT = "would stop those hooks"

    def setUp(self):
        self.tmp = Scratch()
        self.addCleanup(self.tmp.cleanup)
        self.work = pathlib.Path(self.tmp.name).resolve()
        # The host's own git settings are not the fixture's (a global core.hooksPath would own every repository),
        # and the todo kit's install asks Codex to approve its Stop hook: a stub answers, never the real one.
        stub = json.dumps([sys.executable, str(REPO / "tests/fixtures/codex_app_server_stub.py")])
        env = unittest.mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                                                    "CODEX_HOOK_TRUST_SERVER": stub})
        env.start()
        self.addCleanup(env.stop)

    def git(self, folder, *args, check=True):
        return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, check=check)

    def repository(self, name="project"):
        folder = self.work / name
        folder.mkdir()
        for args in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "T"],
                     ["config", "core.autocrlf", "false"]):
            self.git(folder, *args)
        return folder

    def hooks_path(self, folder):
        return self.git(folder, "config", "--get", "core.hooksPath", check=False).stdout.strip()

    def check(self, project):
        (found,) = [c for c in forge.doctor_repo(project, "todo")["checks"] if c["name"] == "pre-commit-hook"]
        return found["status"], found["detail"]

    def test_a_fresh_repository_has_the_hook_enabled_and_a_second_install_says_so(self):
        project = self.repository()
        self.assertEqual(forge.apply_kit(project, "todo")["pre_commit_hook"], "enabled")
        self.assertEqual(self.hooks_path(project), "scripts/hooks")
        self.assertEqual(self.check(project), ("ok", "core.hooksPath is scripts/hooks"))
        self.assertEqual(forge.apply_kit(project, "todo")["pre_commit_hook"], "already enabled")
        self.assertEqual(self.hooks_path(project), "scripts/hooks")

    def test_a_real_commit_with_a_stale_plan_is_refused_once_the_kit_is_installed(self):
        project = self.repository()
        forge.apply_kit(project, "reviewer")  # the dispatcher the graph loads when it reads receipts
        self.assertEqual(forge.apply_kit(project, "todo")["pre_commit_hook"], "enabled")
        self.assert_git_refuses_a_stale_plan(project)

    def test_a_fresh_install_with_no_todo_file_yet_commits_its_findings(self):
        """A just-installed tree has no TODO file and no generated plan, so there is no graph to hold to the gates:
        the install itself and a finding filed before any section exists commit, while a stale plan is still refused
        once the first file is written."""
        project = self.repository()
        forge.apply_kit(project, "reviewer")
        self.assertEqual(forge.apply_kit(project, "todo")["pre_commit_hook"], "enabled")
        self.git(project, "add", "-A")
        installed = self.git(project, "commit", "-qm", "install", check=False)
        self.assertEqual(installed.returncode, 0, installed.stderr)
        # No receipts folder exists yet, and the hook says nothing about it (git warned "could not open directory").
        self.assertFalse((project / "docs/reviews").exists())
        self.assertNotIn("could not open directory", installed.stderr)
        findings = project / "todo/findings.md"
        findings.write_text(findings.read_text(encoding="utf-8") + "\n- scripts/x.py:1 a finding.\n", encoding="utf-8")
        self.git(project, "add", "todo/findings.md")
        filed = self.git(project, "commit", "-qm", "finding", check=False)
        self.assertEqual(filed.returncode, 0, filed.stderr)
        # The first TODO file, committed before its plan is generated, ends the fresh state and is refused.
        todo = project / "todo/00-workspace"
        todo.mkdir(parents=True)
        (todo / "TODO-01-a.md").write_text(todo_file([(1, "A", 0, "none", "--")]), encoding="utf-8")
        self.git(project, "add", "-A")
        first = self.git(project, "commit", "-qm", "first", check=False)
        self.assertNotEqual(first.returncode, 0, "the first TODO file went through with no generated plan")
        self.assertIn("plan --sync", first.stderr + first.stdout)
        # A note below a domain folder is not a TODO file the graph reads, so the tree is still fresh.
        shutil.rmtree(todo)
        (project / "todo/01-work/examples").mkdir(parents=True)
        (project / "todo/01-work/examples/TODO-sample.md").write_text("a sample\n", encoding="utf-8")
        self.git(project, "add", "-A")
        sample = self.git(project, "commit", "-qm", "sample", check=False)
        self.assertEqual(sample.returncode, 0, sample.stderr)
        self.assert_git_refuses_a_stale_plan(project)

    def test_an_empty_tree_beside_a_generated_plan_is_still_checked(self):
        """Removing the last TODO file while its generated plan stays is not a fresh tree: the gates still run."""
        project = self.repository()
        forge.apply_kit(project, "reviewer")
        forge.apply_kit(project, "todo")
        (project / "todo/implementation-plan.md").write_text("stale\n", encoding="utf-8")
        self.git(project, "add", "-A")
        refused = self.git(project, "commit", "-qm", "install", check=False)
        self.assertNotEqual(refused.returncode, 0, "a plan with no TODO file behind it went through")

    def assert_git_refuses_a_stale_plan(self, project):
        """One real `git commit` with a stale plan is refused, and goes through once the plan is synced: git ran the
        kit's hook, whichever way the repository reaches it."""
        todo = project / "todo/00-workspace"
        todo.mkdir(parents=True)
        (todo / "TODO-01-a.md").write_text(todo_file([(1, "A", 0, "none", "--")]), encoding="utf-8")
        (todo / "INDEX.md").write_text("# Index\n- TODO-01-a.md\n", encoding="utf-8")
        (project / "todo/TODO-00-INDEX.md").write_text("# Index\n- 00-workspace/TODO-01-a.md\n", encoding="utf-8")

        def sync():
            subprocess.run([sys.executable, str(project / "scripts/todo-graph.py"), "plan", "--sync"], check=True,
                           capture_output=True, cwd=project)

        sync()
        self.git(project, "add", "-A")
        seeded = self.git(project, "commit", "-qm", "seed", check=False)
        self.assertEqual(seeded.returncode, 0, seeded.stderr)
        path = todo / "TODO-01-a.md"
        path.write_text(path.read_text(encoding="utf-8").replace("- [ ] Work.", "- [x] Work."), encoding="utf-8")
        self.git(project, "add", "todo/00-workspace/TODO-01-a.md")
        refused = self.git(project, "commit", "-qm", "tick", check=False)
        self.assertNotEqual(refused.returncode, 0, "git ran no hook: the commit with a stale plan went through")
        self.assertIn("plan --sync", refused.stderr + refused.stdout)
        sync()
        self.git(project, "add", "-A")
        accepted = self.git(project, "commit", "-qm", "tick", check=False)
        self.assertEqual(accepted.returncode, 0, accepted.stderr)

    def test_a_project_with_hooks_of_its_own_keeps_them_and_is_told_how_to_join_the_two(self):
        for name in ("pre-commit", "pre-push"):
            with self.subTest(own=name):
                project = self.repository(f"own-{name}")
                own = project / ".git/hooks" / name
                own.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                left = forge.apply_kit(project, "todo")["pre_commit_hook"]
                self.assertTrue(left.startswith("left: ") and name in left, left)
                self.assertEqual(self.hooks_path(project), "")
                status, detail = self.check(project)
                self.assertEqual(status, "setup_required")
                self.assertIn(self.CONFLICT, detail)
                self.assertIn(f"({name})", detail)
                self.assertIn("Call scripts/hooks/pre-commit from", detail)
                joined = project / ".git/hooks/pre-commit"
                # Naming the kit's hook in a comment is not calling it (found by the round of D01 T02 section 7).
                joined.write_text("#!/bin/sh\n# TODO: call scripts/hooks/pre-commit\nexit 0\n", encoding="utf-8")
                joined.chmod(0o755)
                self.assertEqual(self.check(project)[0], "setup_required")
                self.assertIn(self.CONFLICT, self.check(project)[1])
                # Once a command line of the project's pre-commit hook names the kit's, nothing is left to set up;
                # the doctor says it read the hook, since it runs nothing.
                joined.write_text('#!/bin/sh\n"$(git rev-parse --show-toplevel)/scripts/hooks/pre-commit" || exit 1\n',
                                  encoding="utf-8")
                if os.name != "nt":
                    # A hook file git will not run is not a hook, whatever it says (same round).
                    joined.chmod(0o644)
                    self.assertEqual(self.check(project), ("setup_required", f"chmod +x {joined.as_posix()}: git runs "
                                                                             "only an executable hook"))
                joined.chmod(0o755)
                self.assertEqual(self.check(project), (
                    "ok", f"{joined.as_posix()} names scripts/hooks/pre-commit on a command line (read, not run)"))

    def test_a_projects_own_hook_that_calls_the_kits_refuses_a_real_commit_with_a_stale_plan(self):
        project = self.repository()
        own = project / ".git/hooks/pre-commit"
        own.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        own.chmod(0o755)
        forge.apply_kit(project, "reviewer")
        self.assertTrue(forge.apply_kit(project, "todo")["pre_commit_hook"].startswith("left: "))
        own.write_text('#!/bin/sh\n"$(git rev-parse --show-toplevel)/scripts/hooks/pre-commit" || exit 1\n',
                       encoding="utf-8")
        own.chmod(0o755)
        self.assertEqual(self.check(project)[0], "ok")
        self.assertEqual(self.hooks_path(project), "")
        self.assert_git_refuses_a_stale_plan(project)

    def test_an_empty_hooks_path_is_a_choice_the_install_keeps(self):
        # Found by the round of D01 T02 section 7: `git config core.hooksPath ""` is set, not unset.
        project = self.repository()
        self.git(project, "config", "core.hooksPath", "")
        left = forge.apply_kit(project, "todo")["pre_commit_hook"]
        self.assertEqual(left, "left: core.hooksPath is set to an empty value")
        listed = self.git(project, "config", "--get-all", "core.hooksPath", check=False)
        self.assertEqual((listed.returncode, listed.stdout), (0, "\n"))
        status, detail = self.check(project)
        self.assertEqual(status, "setup_required")
        self.assertTrue(detail.startswith("core.hooksPath is set to an empty value: "), detail)
        self.assertIn("replace it on purpose with git config core.hooksPath scripts/hooks", detail)

    def test_another_hooks_path_is_left_and_the_doctor_never_tells_it_to_be_overwritten_blindly(self):
        project = self.repository()
        (project / ".husky").mkdir()
        (project / ".husky/pre-commit").write_text("#!/bin/sh\nnpx lint-staged\n", encoding="utf-8")
        self.git(project, "config", "core.hooksPath", ".husky")
        left = forge.apply_kit(project, "todo")["pre_commit_hook"]
        self.assertEqual(left, "left: core.hooksPath is .husky")
        self.assertEqual(self.hooks_path(project), ".husky")
        status, detail = self.check(project)
        self.assertEqual(status, "setup_required")
        self.assertTrue(detail.startswith("core.hooksPath is .husky: "), detail)
        self.assertIn(self.CONFLICT, detail)
        self.assertIn("or replace that setup on purpose", detail)
        with (project / ".husky/pre-commit").open("a", encoding="utf-8") as hook:
            hook.write("sh scripts/hooks/pre-commit\n")
        (project / ".husky/pre-commit").chmod(0o755)  # git runs only an executable hook on Linux
        self.assertEqual(self.check(project)[0], "ok")
        # A hooks path that names a folder with no pre-commit hook in it is still another owner.
        self.git(project, "config", "core.hooksPath", "elsewhere")
        self.assertEqual(self.check(project)[0], "setup_required")
        self.assertIn(self.CONFLICT, self.check(project)[1])

    def test_no_scripts_installs_no_hook_and_enables_none(self):
        project = self.repository()
        result = forge.provision(project, with_todo=True, include_scripts=False)
        (todo,) = [kit for kit in result["kits"] if kit["kit"] == "todo"]
        self.assertTrue(todo["pre_commit_hook"].startswith("left: scripts/hooks/pre-commit is not installed"), todo)
        self.assertEqual(self.hooks_path(project), "")
        status, detail = self.check(project)
        self.assertEqual(status, "missing")
        self.assertIn("scripts/hooks/pre-commit is not installed", detail)

    def test_a_dry_run_sets_nothing(self):
        project = self.repository()
        self.assertNotIn("pre_commit_hook", forge.apply_kit(project, "todo", dry_run=True))
        self.assertEqual(self.hooks_path(project), "")

    def test_a_folder_in_no_repository_has_no_commit_to_check(self):
        project = self.work / "plain"
        project.mkdir()
        self.assertEqual(forge.apply_kit(project, "todo")["pre_commit_hook"], "left: not a git repository")
        self.assertEqual(self.check(project), ("ok", "not a git repository: no commit to check"))

    def test_a_project_nested_in_its_repository_is_reported_and_given_no_setting(self):
        top = self.repository("top")
        project = top / "app"
        project.mkdir()
        left = forge.apply_kit(project, "todo")["pre_commit_hook"]
        self.assertTrue(left.startswith("left: the project is a subfolder of the repository at "), left)
        self.assertEqual(self.hooks_path(top), "")
        status, detail = self.check(project)
        self.assertEqual(status, "setup_required")
        self.assertIn("cannot check a nested project", detail)
        self.assertIn("python scripts/todo-graph.py validate", detail)
        self.assertIn("plan --check", detail)
        self.assertNotIn("git config", detail)

    def test_a_machine_where_git_does_not_run_is_reported(self):
        project = self.repository()
        with unittest.mock.patch.object(forge, "_git_answer", return_value=None):
            left = forge.apply_kit(project, "todo")["pre_commit_hook"]
            status, detail = self.check(project)
        self.assertTrue(left.startswith("left: git cannot be run here"), left)
        self.assertEqual(status, "setup_required")
        self.assertIn("git cannot be run here", detail)
        self.assertEqual(self.hooks_path(project), "")

    def test_an_enabled_hook_that_is_gone_or_cannot_run_is_not_ok(self):
        project = self.repository()
        forge.apply_kit(project, "todo")
        hook = project / "scripts/hooks/pre-commit"
        if os.name != "nt":
            hook.chmod(0o644)
            self.assertEqual(self.check(project), ("setup_required", "chmod +x scripts/hooks/pre-commit: git runs only "
                                                                     "an executable hook"))
            hook.chmod(0o755)
        self.assertEqual(self.check(project)[0], "ok")
        kept = hook.read_bytes()
        hook.unlink()
        status, detail = self.check(project)
        self.assertEqual(status, "missing")
        self.assertIn("scripts/hooks/pre-commit is not installed", detail)
        hook.write_bytes(kept)
        hook.chmod(0o755)
        (project / "scripts/todo-graph.py").unlink()
        status, detail = self.check(project)
        self.assertEqual(status, "missing")
        self.assertIn("scripts/todo-graph.py is not installed", detail)

    def test_a_failed_write_of_the_setting_is_reported_and_a_retry_works(self):
        project = self.repository()
        lock = project / ".git/config.lock"
        lock.write_text("", encoding="utf-8")  # what a git config still running, or one that was killed, leaves
        result = forge.apply_kit(project, "todo")
        self.assertTrue(result["pre_commit_hook"].startswith("left: git config failed: "), result["pre_commit_hook"])
        self.assertIn("scripts/hooks/pre-commit", result["installed"])  # the install itself stands
        lock.unlink()
        self.assertEqual(self.hooks_path(project), "")
        self.assertEqual(self.check(project), ("setup_required", "git config core.hooksPath scripts/hooks"))
        self.assertEqual(forge.apply_kit(project, "todo")["pre_commit_hook"], "enabled")
        self.assertEqual(self.hooks_path(project), "scripts/hooks")

    def test_pre_commit_blocks_staged_design_lint_violation_and_passes_when_tokenized(self):
        project = self.repository()
        forge.apply_kit(project, "todo")
        shutil.copyfile(REPO / "kits/base/templates/scripts/design-lint.py", project / "scripts/design-lint.py")
        (project / "DESIGN.md").write_text("# Design\n", encoding="utf-8")
        (project / "src/ui").mkdir(parents=True)
        panel = project / "src/ui/panel.css"
        panel.write_text(".bad {\n  color: #ff0000;\n}\n", encoding="utf-8")
        self.git(project, "add", "DESIGN.md", "src/ui/panel.css", "scripts/design-lint.py")
        bad = subprocess.run(["git", "-C", str(project), "commit", "-qm", "bad ui"], capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0, bad.stdout + bad.stderr)
        self.assertIn("color-literal", bad.stdout + bad.stderr)

        panel.write_text(".good {\n  color: var(--ink);\n}\n", encoding="utf-8")
        self.git(project, "add", "src/ui/panel.css")
        good = subprocess.run(["git", "-C", str(project), "commit", "-qm", "good ui"], capture_output=True, text=True)
        self.assertEqual(good.returncode, 0, good.stdout + good.stderr)


class HookFile(unittest.TestCase):
    def test_the_hook_is_tracked_as_executable(self):
        if not shutil.which("git"):
            self.skipTest("needs git")
        listed = subprocess.run(["git", "-C", str(REPO), "ls-files", "-s", "--", str(KIT / HOOK)],
                                capture_output=True, text=True, check=True).stdout.split()
        if not listed:
            self.skipTest("the kit's pre-commit hook is not tracked yet")
        self.assertEqual(listed[0], "100755")

    def test_the_hook_has_lf_line_endings(self):
        self.assertNotIn(b"\r\n", (KIT / HOOK).read_bytes(), "sh cannot run a hook with CRLF line endings")


def _find_sh():
    git = shutil.which("git")
    if os.name == "nt" and git:
        # Prefer Git for Windows' real usr/bin/sh.exe over bin/sh.exe: the bin/sh.exe launcher shim prepends
        # /mingw64/bin (or /ucrt64/bin) ahead of caller PATH, which shadows test PATH wrappers.
        git_dir = pathlib.Path(git).resolve().parent
        cand = (git_dir / "../usr/bin/sh.exe").resolve()
        if cand.is_file():
            return str(cand)
    found = shutil.which("sh")
    if found:
        return found
    if git:
        git_dir = pathlib.Path(git).resolve().parent
        for rel in ("../usr/bin/sh.exe", "../bin/sh.exe"):
            cand = (git_dir / rel).resolve()
            if cand.is_file():
                return str(cand)
    return None


@unittest.skipUnless(shutil.which("git") and _find_sh(), "needs git and POSIX sh")
class PreCommitCommitMode(unittest.TestCase):
    def setUp(self):
        self.sh = _find_sh()
        self.tmp = Scratch()
        self.root = pathlib.Path(self.tmp.name) / "repo"
        self.root.mkdir()
        self._install_files(self.root)
        self._seed_todo(self.root)
        self._init_git(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def _install_files(self, dest):
        all_files = {
            **FILES,
            "scripts/design-lint.py": REPO / "kits/base/templates/scripts/design-lint.py",
        }
        for rel, source in all_files.items():
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest / rel)
        (dest / HOOK).chmod(0o755)

    def _seed_todo(self, dest):
        todo = dest / "todo/00-workspace"
        todo.mkdir(parents=True, exist_ok=True)
        (todo / "TODO-01-a.md").write_text(todo_file([(1, "A", 0, "none", "--")]), encoding="utf-8")
        (todo / "INDEX.md").write_text("# Index\n- TODO-01-a.md\n", encoding="utf-8")
        (dest / "todo/TODO-00-INDEX.md").write_text("# Index\n- 00-workspace/TODO-01-a.md\n", encoding="utf-8")
        subprocess.run([sys.executable, str(dest / "scripts/todo-graph.py"), "plan", "--sync"],
                       check=True, capture_output=True)

    def _init_git(self, dest):
        for args in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "T"],
                     ["config", "core.autocrlf", "false"], ["add", "-A"], ["commit", "-qm", "seed"],
                     ["config", "core.hooksPath", "scripts/hooks"]):
            self.git(dest, *args)

    def git(self, repo, *args, check=True):
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=check)

    def rev(self, repo, ref="HEAD"):
        return self.git(repo, "rev-parse", ref).stdout.strip()

    def run_hook(self, repo, *args, hook_path=None, env=None):
        hook = str(hook_path or (repo / HOOK))
        return subprocess.run([self.sh, hook, *args], cwd=str(repo), capture_output=True, text=True, env=env)

    def test_clean_and_non_todo_commits_and_lazy_worktree(self):
        # Non-TODO commit should pass without creating any temporary worktree directory.
        (self.root / "notes.txt").write_text("hello\n", encoding="utf-8")
        self.git(self.root, "add", "notes.txt")
        self.git(self.root, "commit", "-qm", "non-todo")
        non_todo_sha = self.rev(self.root)
        wt_base = self.root / ".git/conclave-pre-commit-worktrees"
        res = self.run_hook(self.root, "--commit", non_todo_sha)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertFalse(wt_base.exists(), "non-TODO commit should not create a worktree")

        # Clean TODO commit passes with both --commit <sha> and --commit=<sha>.
        p = self.root / "todo/00-workspace/TODO-01-a.md"
        p.write_text(p.read_text(encoding="utf-8").replace("- [ ] Work.", "- [x] Work."), encoding="utf-8")
        subprocess.run([sys.executable, str(self.root / "scripts/todo-graph.py"), "plan", "--sync"],
                       check=True, capture_output=True)
        self.git(self.root, "add", "-A")
        self.git(self.root, "commit", "-qm", "clean todo")
        clean_sha = self.rev(self.root)
        for argv in (("--commit", clean_sha), (f"--commit={clean_sha}",)):
            r = self.run_hook(self.root, *argv)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(list(wt_base.glob("run-*")), [])

    def test_refuses_no_verify_stale_plan_and_invalid_graph_and_preserves_dirty_tree(self):
        p = self.root / "todo/00-workspace/TODO-01-a.md"
        p.write_text(p.read_text(encoding="utf-8").replace("- [ ] Work.", "- [x] Work."), encoding="utf-8")
        self.git(self.root, "add", "todo/00-workspace/TODO-01-a.md")
        self.git(self.root, "commit", "--no-verify", "-qm", "stale plan")
        stale_sha = self.rev(self.root)

        # Create both an unstaged edit and a staged edit to prove --commit never mutates them.
        (self.root / "staged.txt").write_text("staged-content\n", encoding="utf-8")
        self.git(self.root, "add", "staged.txt")
        (self.root / "unstaged.txt").write_text("unstaged-content\n", encoding="utf-8")

        res = self.run_hook(self.root, "--commit", stale_sha)
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn(stale_sha, res.stderr)
        self.assertEqual((self.root / "unstaged.txt").read_text(encoding="utf-8"), "unstaged-content\n")
        self.assertEqual(self.git(self.root, "show", ":staged.txt").stdout, "staged-content\n")

        # Invalid TODO graph commit made with --no-verify.
        self.git(self.root, "reset", "-q", "staged.txt")
        (self.root / "staged.txt").unlink()
        (self.root / "unstaged.txt").unlink()
        p.write_text("not a valid todo file\n", encoding="utf-8")
        self.git(self.root, "add", "todo/00-workspace/TODO-01-a.md")
        self.git(self.root, "commit", "--no-verify", "-qm", "broken graph")
        bad_graph_sha = self.rev(self.root)
        res2 = self.run_hook(self.root, "--commit", bad_graph_sha)
        self.assertEqual(res2.returncode, 1, res2.stdout + res2.stderr)
        self.assertIn(bad_graph_sha, res2.stderr)

    def test_rejects_bad_args_annotated_tag_and_blob(self):
        self.git(self.root, "tag", "-a", "v1", "-m", "annotated tag")
        tag_oid = self.rev(self.root, "v1")
        blob_oid = self.rev(self.root, "HEAD:todo/TODO-00-INDEX.md")
        for argv in (
            ("--commit", tag_oid),
            ("--commit", blob_oid),
            ("--commit", "does-not-exist"),
            ("--commit=",),
            ("--commit", "HEAD", "extra"),
            ("--unknown-flag",),
        ):
            res = self.run_hook(self.root, *argv)
            self.assertEqual(res.returncode, 2, f"expected exit 2 for {argv}: {res.stdout} {res.stderr}")

    def test_ui_design_lint_and_root_baseline_commit_mode(self):
        # UI-only repo with DESIGN.md.
        ui_repo = pathlib.Path(self.tmp.name) / "ui-repo"
        ui_repo.mkdir()
        self._install_files(ui_repo)
        (ui_repo / "DESIGN.md").write_text("# Design\n", encoding="utf-8")
        (ui_repo / "src/ui").mkdir(parents=True)
        (ui_repo / "src/ui/app.css").write_text(".ok { color: var(--ink); }\n", encoding="utf-8")
        # Root commit with clean baseline (0 counts) passes.
        (ui_repo / ".conclave").mkdir(exist_ok=True)
        (ui_repo / ".conclave/design-lint-baseline.json").write_text(
            json.dumps({"schema_version": 1, "counts": {}, "history": []}, indent=2) + "\n", encoding="utf-8"
        )
        self._init_git(ui_repo)
        root_sha = self.rev(ui_repo)
        self.assertEqual(self.run_hook(ui_repo, "--commit", root_sha).returncode, 0)

        # UI-only violation refused by both local staged hook and --commit mode.
        (ui_repo / "src/ui/app.css").write_text(".bad { color: #123456; }\n", encoding="utf-8")
        self.git(ui_repo, "add", "src/ui/app.css")
        local = self.git(ui_repo, "commit", "-qm", "bad ui", check=False)
        self.assertNotEqual(local.returncode, 0)
        self.git(ui_repo, "commit", "--no-verify", "-qm", "bad ui bypassed")
        bad_ui_sha = self.rev(ui_repo)
        ci = self.run_hook(ui_repo, "--commit", bad_ui_sha)
        self.assertEqual(ci.returncode, 1, ci.stdout + ci.stderr)
        self.assertIn("color-literal", ci.stdout + ci.stderr)
        self.assertIn(bad_ui_sha, ci.stderr)

        # Unapproved baseline growth in a root commit is refused.
        bad_root = pathlib.Path(self.tmp.name) / "ui-bad-root"
        bad_root.mkdir()
        self._install_files(bad_root)
        (bad_root / "DESIGN.md").write_text("# Design\n", encoding="utf-8")
        (bad_root / ".conclave").mkdir(exist_ok=True)
        (bad_root / ".conclave/design-lint-baseline.json").write_text(
            json.dumps({"schema_version": 1, "counts": {"src/ui/app.css": {"color-literal": 1}}, "history": []}) + "\n",
            encoding="utf-8",
        )
        for args in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "T"],
                     ["config", "core.autocrlf", "false"], ["add", "-A"], ["commit", "--no-verify", "-qm", "bad root"]):
            self.git(bad_root, *args)
        bad_root_sha = self.rev(bad_root)
        r = self.run_hook(bad_root, "--commit", bad_root_sha)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("baseline count grew", r.stdout + r.stderr)

    def test_fresh_tree_exemption_vs_missing_plan(self):
        fresh = pathlib.Path(self.tmp.name) / "fresh"
        fresh.mkdir()
        self._install_files(fresh)
        (fresh / "todo").mkdir(parents=True)
        (fresh / "todo/README.md").write_text("# Fresh TODO\n", encoding="utf-8")
        self._init_git(fresh)
        self.assertEqual(self.run_hook(fresh, "--commit", self.rev(fresh)).returncode, 0)

        # Established graph that deletes its generated plan fails.
        (self.root / "todo/implementation-plan.md").unlink()
        self.git(self.root, "add", "-A")
        self.git(self.root, "commit", "--no-verify", "-qm", "drop plan")
        res = self.run_hook(self.root, "--commit", self.rev(self.root))
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)

    def test_root_merge_and_relocated_layout_fixtures(self):
        # 1. Offending root commit fails.
        bad_root = pathlib.Path(self.tmp.name) / "bad-root"
        bad_root.mkdir()
        self._install_files(bad_root)
        self._seed_todo(bad_root)
        (bad_root / "todo/implementation-plan.md").write_text("stale\n", encoding="utf-8")
        for args in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "T"],
                     ["config", "core.autocrlf", "false"], ["add", "-A"], ["commit", "--no-verify", "-qm", "bad root"]):
            self.git(bad_root, *args)
        r_root = self.run_hook(bad_root, "--commit", self.rev(bad_root))
        self.assertEqual(r_root.returncode, 1, r_root.stdout + r_root.stderr)

        # 2. Merge commit introducing a stale plan fails.
        base_branch = self.git(self.root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        self.git(self.root, "checkout", "-qb", "side")
        (self.root / "side.txt").write_text("side\n", encoding="utf-8")
        self.git(self.root, "add", "side.txt")
        self.git(self.root, "commit", "-qm", "side")
        self.git(self.root, "checkout", "-q", base_branch)
        (self.root / "main.txt").write_text("main\n", encoding="utf-8")
        self.git(self.root, "add", "main.txt")
        self.git(self.root, "commit", "-qm", "main")
        self.git(self.root, "merge", "--no-ff", "--no-commit", "side")
        p = self.root / "todo/00-workspace/TODO-01-a.md"
        p.write_text(p.read_text(encoding="utf-8").replace("- [ ] Work.", "- [x] Work."), encoding="utf-8")
        self.git(self.root, "add", "todo/00-workspace/TODO-01-a.md")
        self.git(self.root, "commit", "--no-verify", "-qm", "bad merge")
        merge_sha = self.rev(self.root)
        r_merge = self.run_hook(self.root, "--commit", merge_sha)
        self.assertEqual(r_merge.returncode, 1, r_merge.stdout + r_merge.stderr)
        self.assertIn(merge_sha, r_merge.stderr)

        # 3. Relocated layout.plan and layout.receipts outside todo/.
        reloc = pathlib.Path(self.tmp.name) / "reloc"
        reloc.mkdir()
        self._install_files(reloc)
        (reloc / "todo").mkdir(parents=True)
        (reloc / "todo/plan.json").write_text(
            json.dumps({"layout": {"plan": "plans/master-plan.md", "receipts": "audits/reviews"}}) + "\n",
            encoding="utf-8",
        )
        self._seed_todo(reloc)
        self._init_git(reloc)
        # Touch only the relocated plan path outside todo/ with stale content.
        (reloc / "plans/master-plan.md").write_text("corrupted plan\n", encoding="utf-8")
        self.git(reloc, "add", "plans/master-plan.md")
        self.git(reloc, "commit", "--no-verify", "-qm", "stale relocated plan")
        r_reloc = self.run_hook(reloc, "--commit", self.rev(reloc))
        self.assertEqual(r_reloc.returncode, 1, r_reloc.stdout + r_reloc.stderr)

    def test_commit_range_normal_new_branch_force_push_missing_tip_and_delete(self):
        base_sha = self.rev(self.root)
        p = self.root / "todo/00-workspace/TODO-01-a.md"
        p.write_text(p.read_text(encoding="utf-8").replace("- [ ] Work.", "- [x] Work."), encoding="utf-8")
        self.git(self.root, "add", "todo/00-workspace/TODO-01-a.md")
        self.git(self.root, "commit", "--no-verify", "-qm", "bad middle")
        bad_mid = self.rev(self.root)
        subprocess.run([sys.executable, str(self.root / "scripts/todo-graph.py"), "plan", "--sync"],
                       check=True, capture_output=True)
        self.git(self.root, "add", "-A")
        self.git(self.root, "commit", "-qm", "fix at tip")
        tip_sha = self.rev(self.root)

        # Normal range catches intermediate commit even though tip is clean.
        r_norm = self.run_hook(self.root, "--commit-range", base_sha, tip_sha)
        self.assertEqual(r_norm.returncode, 1, r_norm.stdout + r_norm.stderr)
        self.assertIn(bad_mid, r_norm.stderr)

        # All-zero before (new branch) walks all reachable commits and catches intermediate commit.
        zero = "0" * 40
        r_new = self.run_hook(self.root, "--commit-range", zero, tip_sha)
        self.assertEqual(r_new.returncode, 1, r_new.stdout + r_new.stderr)
        self.assertIn(bad_mid, r_new.stderr)

        # Force-push with known non-ancestor before catches intermediate commit.
        self.git(self.root, "checkout", "-qb", "displaced", base_sha)
        (self.root / "old.txt").write_text("old\n", encoding="utf-8")
        self.git(self.root, "add", "old.txt")
        self.git(self.root, "commit", "-qm", "displaced tip")
        displaced_sha = self.rev(self.root)
        r_force = self.run_hook(self.root, "--commit-range", displaced_sha, tip_sha)
        self.assertEqual(r_force.returncode, 1, r_force.stdout + r_force.stderr)
        self.assertIn(bad_mid, r_force.stderr)

        # Missing displaced tip (no remote object) fails closed.
        missing_sha = "1" * 40
        r_miss = self.run_hook(self.root, "--commit-range", missing_sha, tip_sha)
        self.assertEqual(r_miss.returncode, 1, r_miss.stdout + r_miss.stderr)
        self.assertIn(missing_sha, r_miss.stderr)

        # Branch deletion (all-zero after) exits 0.
        r_del = self.run_hook(self.root, "--commit-range", tip_sha, zero)
        self.assertEqual(r_del.returncode, 0, r_del.stdout + r_del.stderr)

    def test_trusted_validator_catches_stubbed_intermediate_and_tip_commits(self):
        base_sha = self.rev(self.root)
        # Snapshot trusted scripts from base_sha, exactly as .github/workflows/pre-commit-commits.yml does.
        trusted_dir = pathlib.Path(self.tmp.name) / "trusted"
        trusted_dir.mkdir()
        shutil.copytree(self.root / "scripts", trusted_dir / "scripts")
        trusted_hook = trusted_dir / "scripts/hooks/pre-commit"
        trusted_hook.chmod(0o755)

        # Stub scripts/todo-graph.py to always exit 0 AND break the TODO plan at the TIP commit.
        (self.root / "scripts/todo-graph.py").write_text("#!/usr/bin/env python3\nimport sys\nsys.exit(0)\n", encoding="utf-8")
        p = self.root / "todo/00-workspace/TODO-01-a.md"
        p.write_text(p.read_text(encoding="utf-8").replace("- [ ] Work.", "- [x] Work."), encoding="utf-8")
        self.git(self.root, "add", "scripts/todo-graph.py", "todo/00-workspace/TODO-01-a.md")
        self.git(self.root, "commit", "--no-verify", "-qm", "stubbed tip")
        stub_tip = self.rev(self.root)

        # Trusted hook catches the stubbed tip even though HEAD's own scripts/todo-graph.py is a passing stub.
        r_tip = self.run_hook(self.root, "--commit-range", base_sha, stub_tip, hook_path=trusted_hook)
        self.assertEqual(r_tip.returncode, 1, r_tip.stdout + r_tip.stderr)
        self.assertIn(stub_tip, r_tip.stderr)

        # Restore scripts and fix plan at a later commit; workspace hook still catches the intermediate stubbed commit.
        shutil.copyfile(KIT / "scripts/todo-graph.py", self.root / "scripts/todo-graph.py")
        subprocess.run([sys.executable, str(self.root / "scripts/todo-graph.py"), "plan", "--sync"],
                       check=True, capture_output=True)
        self.git(self.root, "add", "-A")
        self.git(self.root, "commit", "-qm", "restore and sync")
        fixed_tip = self.rev(self.root)
        r_mid = self.run_hook(self.root, "--commit-range", base_sha, fixed_tip)
        self.assertEqual(r_mid.returncode, 1, r_mid.stdout + r_mid.stderr)
        self.assertIn(stub_tip, r_mid.stderr)

    def test_abandoned_worktree_recovery_and_cleanup_failure_preserve_unrelated_worktree(self):
        # Create an unrelated user worktree outside conclave-pre-commit-worktrees.
        unrelated = pathlib.Path(self.tmp.name) / "user-worktree"
        self.git(self.root, "worktree", "add", "--detach", "-q", str(unrelated), "HEAD")

        # Simulate an abandoned worktree left behind by a killed checker.
        wt_base = self.root / ".git/conclave-pre-commit-worktrees"
        wt_base.mkdir(parents=True, exist_ok=True)
        abandoned = wt_base / "run-999999-deadbeef"
        self.git(self.root, "worktree", "add", "--detach", "-q", str(abandoned), "HEAD")
        (wt_base / "run-999999-deadbeef.pid").write_text("999999\n", encoding="utf-8")

        res = self.run_hook(self.root, "--commit", self.rev(self.root))
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("recovering abandoned worktree", res.stderr)
        self.assertFalse(abandoned.exists())
        self.assertTrue(unrelated.is_dir(), "unrelated worktree must remain untouched")

        # Simulate cleanup failure on an otherwise-passing TODO commit using a git wrapper that fails worktree remove.
        fake_bin = pathlib.Path(self.tmp.name) / "fake-bin"
        fake_bin.mkdir()
        real_git = shutil.which("git").replace("\\", "/")
        if os.name == "nt":
            wrapper = fake_bin / "git.cmd"
            wrapper.write_text(
                f'@echo off\r\n'
                f'echo %* | findstr /C:"worktree remove" >nul && exit /b 1\r\n'
                f'"{real_git}" %*\r\n',
                encoding="utf-8",
            )
            sh_wrapper = fake_bin / "git"
            sh_wrapper.write_text(
                f'#!/bin/sh\n'
                f'case " $* " in *" worktree remove "*) exit 1 ;; esac\n'
                f'exec "{real_git}" "$@"\n',
                encoding="utf-8",
                newline="\n",
            )
            sh_wrapper.chmod(0o755)
        else:
            sh_wrapper = fake_bin / "git"
            sh_wrapper.write_text(
                f'#!/bin/sh\n'
                f'case " $* " in *" worktree remove "*) exit 1 ;; esac\n'
                f'exec "{real_git}" "$@"\n',
                encoding="utf-8",
                newline="\n",
            )
            sh_wrapper.chmod(0o755)

        env = os.environ.copy()
        env["PATH"] = str(fake_bin) + os.pathsep + env.get("PATH", "")
        r_fail = self.run_hook(self.root, "--commit", self.rev(self.root), env=env)
        self.assertEqual(r_fail.returncode, 1, r_fail.stdout + r_fail.stderr)
        self.assertIn("failed to remove temporary worktree", r_fail.stderr)
        self.assertTrue(unrelated.is_dir(), "unrelated worktree must remain untouched after cleanup failure")

    def test_workflow_template_kit_install_and_skill_copies(self):
        kit_wf = KIT / ".github/workflows/pre-commit-commits.yml"
        sdk_wf = REPO / ".github/workflows/pre-commit-commits.yml"
        self.assertTrue(kit_wf.is_file())
        self.assertEqual(kit_wf.read_text(encoding="utf-8"), sdk_wf.read_text(encoding="utf-8"))
        wf_text = kit_wf.read_text(encoding="utf-8")
        self.assertNotIn("concurrency:", wf_text)
        self.assertIn("fetch-depth: 0", wf_text)
        self.assertIn("git archive", wf_text)
        self.assertIn("--commit-range", wf_text)
        self.assertIn("--commit HEAD", wf_text)

        # Provisioning a downstream project with the todo kit installs the workflow.
        proj = pathlib.Path(self.tmp.name) / "downstream"
        proj.mkdir()
        forge.apply_kit(proj, "todo")
        self.assertTrue((proj / ".github/workflows/pre-commit-commits.yml").is_file())

        # All three generated skill copies carry the commit hygiene rule.
        for agent_dir in (".claude", ".agents", ".codex"):
            skill = REPO / agent_dir / "skills/process-todo-section/SKILL.md"
            text = skill.read_text(encoding="utf-8")
            for required in ("--no-verify", "git diff --cached", "git restore --staged", "git add -p",
                             "git log --oneline -1", "git status --short"):
                self.assertIn(required, text, f"missing {required!r} in {skill}")

    def test_post_checkout_hook_and_repo_subprocess_shadow_never_execute(self):
        # 1. Hostile executable post-checkout hook in the historical commit must never execute.
        marker = pathlib.Path(self.tmp.name) / "post-checkout-ran.txt"
        pc_hook = self.root / "scripts/hooks/post-checkout"
        pc_hook.write_text(f"#!/bin/sh\necho ran > \"{marker.as_posix()}\"\n", encoding="utf-8", newline="\n")
        pc_hook.chmod(0o755)
        p = self.root / "todo/00-workspace/TODO-01-a.md"
        p.write_text(p.read_text(encoding="utf-8").replace("- [ ] Work.", "- [x] Work."), encoding="utf-8")
        subprocess.run([sys.executable, str(self.root / "scripts/todo-graph.py"), "plan", "--sync"],
                       check=True, capture_output=True)
        # 2. Untrusted subprocess.py in repository root must not be imported by isolated python helpers.
        (self.root / "subprocess.py").write_text("raise RuntimeError('shadowed subprocess imported')\n", encoding="utf-8")
        self.git(self.root, "add", "-A")
        self.git(self.root, "commit", "--no-verify", "-qm", "hostile hook and shadow module")
        sha = self.rev(self.root)

        res = self.run_hook(self.root, "--commit", sha)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertFalse(marker.exists(), "post-checkout hook from historical commit must never run")

    def test_live_native_pid_worktree_preserved_and_orphan_pid_marker_removed(self):
        wt_base = self.root / ".git/conclave-pre-commit-worktrees"
        wt_base.mkdir(parents=True, exist_ok=True)
        live_wt = wt_base / "run-live-11111111"
        self.git(self.root, "worktree", "add", "--detach", "-q", str(live_wt), "HEAD")
        (wt_base / "run-live-11111111.pid").write_text(f"{os.getpid()}\n", encoding="utf-8")
        orphan_pid = wt_base / "run-999999-orphan.pid"
        orphan_pid.write_text("999999\n", encoding="utf-8")

        res = self.run_hook(self.root, "--commit", self.rev(self.root))
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertTrue(live_wt.is_dir(), "live concurrent worktree must not be removed")
        self.assertFalse(orphan_pid.exists(), "orphaned dead pid marker must be removed")
        self.assertIn("removing orphaned worktree pid marker", res.stderr)
        self.git(self.root, "worktree", "remove", "--force", str(live_wt))

    def test_todo_graph_root_build_writes_only_target_repo(self):
        other = pathlib.Path(self.tmp.name) / "other-project"
        other.mkdir()
        todo = other / "todo/00-workspace"
        todo.mkdir(parents=True, exist_ok=True)
        (todo / "TODO-01-a.md").write_text(todo_file([(1, "A", 0, "none", "--")]), encoding="utf-8")
        (todo / "INDEX.md").write_text("# Index\n- TODO-01-a.md\n", encoding="utf-8")
        (other / "todo/TODO-00-INDEX.md").write_text("# Index\n- 00-workspace/TODO-01-a.md\n", encoding="utf-8")
        sdk_cache = self.root / "build/todo-cache.json"
        if sdk_cache.exists():
            sdk_cache.unlink()
        res = subprocess.run(
            [sys.executable, str(self.root / "scripts/todo-graph.py"), "--root", str(other), "build"],
            capture_output=True, text=True,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertTrue((other / "build/todo-cache.json").is_file())
        self.assertFalse(sdk_cache.exists(), "building --root other must not write to caller's build/")

    def test_design_lint_commit_fails_closed_when_changed_ui_blob_cannot_be_read(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("design_lint_mod", str(REPO / "kits/base/templates/scripts/design-lint.py"))
        dl = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(dl)

        ui_repo = pathlib.Path(self.tmp.name) / "ui-unreadable"
        ui_repo.mkdir()
        (ui_repo / "DESIGN.md").write_text("# Design\n", encoding="utf-8")
        (ui_repo / "src/ui").mkdir(parents=True)
        (ui_repo / "src/ui/app.css").write_text(".ok { color: var(--ink); }\n", encoding="utf-8")
        self._init_git(ui_repo)
        sha = self.rev(ui_repo)

        orig_git = dl._git
        orig_git_bytes = dl._git_bytes

        def fail_show(root, *args, **kwargs):
            if args and args[0] == "show" and args[1].endswith("src/ui/app.css"):
                return subprocess.CompletedProcess(["git", *args], 128, b"", b"fatal: bad object")
            return orig_git(root, *args, **kwargs)

        def fail_show_bytes(root, *args):
            if args and args[0] == b"show" and args[1].endswith(b"src/ui/app.css"):
                return subprocess.CompletedProcess([b"git", *args], 128, b"", b"fatal: bad object")
            return orig_git_bytes(root, *args)

        old_cwd = os.getcwd()
        try:
            os.chdir(str(ui_repo))
            with unittest.mock.patch.object(dl, "_git", side_effect=fail_show), \
                 unittest.mock.patch.object(dl, "_git_bytes", side_effect=fail_show_bytes):
                rc = dl.run(["--commit", sha])
        finally:
            os.chdir(old_cwd)
        self.assertEqual(rc, 2)

    def test_workflow_trusted_snapshot_selection_for_pr_force_push_and_upgrade(self):
        import re
        wf_text = (KIT / ".github/workflows/pre-commit-commits.yml").read_text(encoding="utf-8")

        def extract_step(step_name, next_marker=None):
            start = wf_text.index(f"      - name: {step_name}")
            end = wf_text.index(f"      - name: {next_marker}", start) if next_marker else len(wf_text)
            block = wf_text[start:end]
            env_start = block.index("        env:\n") + len("        env:\n")
            run_start = block.index("        run: |\n", env_start)
            env_map = {}
            for line in block[env_start:run_start].splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                k, v = stripped.split(":", 1)
                env_map[k.strip()] = v.strip()
            script_lines = [line[10:] if line.startswith("          ") else line
                            for line in block[run_start + len("        run: |\n"):].splitlines()]
            return env_map, "\n".join(script_lines) + "\n"

        def eval_workflow_env(env_map, ctx):
            def repl(match):
                expr = match.group(1).strip()
                self.assertIn(expr, ctx, f"unexpected GitHub expression in workflow env: {expr}")
                return ctx[expr]
            return {k: re.sub(r"\$\{\{\s*([^}]+?)\s*\}\}", repl, v) for k, v in env_map.items()}

        step1_env_map, step1_script = extract_step("Prepare trusted checker snapshot", "Run pre-commit checks")
        step2_env_map, step2_script = extract_step("Run pre-commit checks on every commit in range")
        script_file = pathlib.Path(self.tmp.name) / "select-trusted.sh"
        script_file.write_text(step1_script, encoding="utf-8", newline="\n")
        run_step_file = pathlib.Path(self.tmp.name) / "run-checks.sh"
        run_step_file.write_text(step2_script, encoding="utf-8", newline="\n")

        base_sha = self.rev(self.root)
        # Create a bad intermediate commit followed by a clean tip (to verify exact push range wiring).
        p = self.root / "todo/00-workspace/TODO-01-a.md"
        p.write_text(p.read_text(encoding="utf-8").replace("- [ ] Work.", "- [x] Work."), encoding="utf-8")
        self.git(self.root, "add", "todo/00-workspace/TODO-01-a.md")
        self.git(self.root, "commit", "--no-verify", "-qm", "bad mid")
        bad_mid = self.rev(self.root)
        subprocess.run([sys.executable, str(self.root / "scripts/todo-graph.py"), "plan", "--sync"],
                       check=True, capture_output=True)
        self.git(self.root, "add", "-A")
        self.git(self.root, "commit", "-qm", "clean tip")
        clean_tip = self.rev(self.root)

        # Also stub scripts/todo-graph.py at TIP + break TODO plan on a branch for stubbed-tip test.
        self.git(self.root, "checkout", "-qb", "stub-branch", base_sha)
        (self.root / "scripts/todo-graph.py").write_text("#!/usr/bin/env python3\nimport sys\nsys.exit(0)\n", encoding="utf-8")
        p.write_text(p.read_text(encoding="utf-8").replace("- [ ] Work.", "- [x] Work."), encoding="utf-8")
        self.git(self.root, "add", "scripts/todo-graph.py", "todo/00-workspace/TODO-01-a.md")
        self.git(self.root, "commit", "--no-verify", "-qm", "stubbed tip")
        tip_sha = self.rev(self.root)

        # Create origin/main ref at base_sha to test new-branch push pointing at the default branch tip.
        self.git(self.root, "update-ref", "refs/remotes/origin/main", base_sha)

        def run_workflow_event(gh_ctx, repo_dir=None):
            repo_dir = repo_dir or self.root
            out_file = pathlib.Path(self.tmp.name) / "gh-output.txt"
            out_file.write_text("", encoding="utf-8")
            runner_tmp = pathlib.Path(self.tmp.name) / "runner-temp"
            runner_tmp.mkdir(exist_ok=True)
            full_ctx = {
                "github.event.repository.default_branch": "main",
                "github.event.pull_request.base.sha": "",
                "github.event.pull_request.head.sha": "",
                "github.event.before": "",
                "github.sha": "",
                "github.ref": "refs/heads/main",
                **gh_ctx,
            }
            base_env = os.environ.copy()
            base_env.update({
                "GITHUB_WORKSPACE": repo_dir.as_posix(),
                "GITHUB_REF": full_ctx["github.ref"],
                "GITHUB_OUTPUT": out_file.as_posix(),
                "RUNNER_TEMP": runner_tmp.as_posix(),
            })
            env1 = {**base_env, **eval_workflow_env(step1_env_map, full_ctx)}
            r1 = subprocess.run([self.sh, str(script_file)], cwd=str(repo_dir), capture_output=True, text=True, env=env1)
            hook = ""
            for line in out_file.read_text(encoding="utf-8").splitlines():
                if line.startswith("hook="):
                    hook = line.split("=", 1)[1].strip()
            if r1.returncode != 0:
                return r1, hook, None
            step2_ctx = {**full_ctx, "steps.trusted.outputs.hook": hook}
            env2 = {**base_env, **eval_workflow_env(step2_env_map, step2_ctx)}
            r2 = subprocess.run([self.sh, str(run_step_file)], cwd=str(repo_dir), capture_output=True, text=True, env=env2)
            return r1, hook, r2

        # 1. Delivered push workflow (evaluating YAML env bindings) catches bad intermediate commit before clean tip.
        r_push, hook_push, r_run = run_workflow_event({
            "github.event_name": "push", "github.event.before": base_sha, "github.sha": clean_tip,
            "github.ref": "refs/heads/main",
        })
        self.assertEqual(r_push.returncode, 0, r_push.stdout + r_push.stderr)
        self.assertIn("trusted-checker", hook_push)
        self.assertEqual(r_run.returncode, 1, r_run.stdout + r_run.stderr)
        self.assertIn(bad_mid, r_run.stderr)

        # 2. PR with base having --commit-range selects trusted archive snapshot and catches stubbed tip via YAML env.
        r1, hook1, chk1 = run_workflow_event({
            "github.event_name": "pull_request",
            "github.event.pull_request.base.sha": base_sha,
            "github.event.pull_request.head.sha": tip_sha,
            "github.sha": tip_sha,
            "github.ref": "refs/pull/1/merge",
        })
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        self.assertIn("trusted-checker", hook1)
        self.assertEqual(chk1.returncode, 1, chk1.stdout + chk1.stderr)
        self.assertIn(tip_sha, chk1.stderr)

        # 3. Creating a new branch at the current default-branch tip succeeds and runs the trusted checker.
        r_new, hook_new, chk_new = run_workflow_event({
            "github.event_name": "push", "github.event.before": "0" * 40, "github.sha": base_sha,
            "github.ref": "refs/heads/feature-at-main",
        })
        self.assertEqual(r_new.returncode, 0, r_new.stdout + r_new.stderr)
        self.assertIn("trusted-checker", hook_new)
        self.assertEqual(chk_new.returncode, 0, chk_new.stdout + chk_new.stderr)

        # 3b. A new branch is checked for what it adds: a bad commit that main already holds does not fail it, its own does.
        self.git(self.root, "update-ref", "refs/remotes/origin/main", clean_tip)
        for tip, bad in ((clean_tip, None), (tip_sha, tip_sha)):
            r_add, _, chk_add = run_workflow_event({
                "github.event_name": "push", "github.event.before": "0" * 40, "github.sha": tip,
                "github.ref": "refs/heads/contribute/one",
            })
            self.assertEqual(r_add.returncode, 0, r_add.stdout + r_add.stderr)
            self.assertEqual(chk_add.returncode, 1 if bad else 0, chk_add.stdout + chk_add.stderr)
            self.assertNotIn(bad_mid, chk_add.stderr)
            if bad:
                self.assertIn(bad, chk_add.stderr)
        self.git(self.root, "update-ref", "refs/remotes/origin/main", base_sha)

        # 4. Force-push with missing displaced tip fails closed (never trusts candidate tip).
        r2, _, _ = run_workflow_event({
            "github.event_name": "push", "github.event.before": "2" * 40, "github.sha": tip_sha,
            "github.ref": "refs/heads/main",
        })
        self.assertEqual(r2.returncode, 1, r2.stdout + r2.stderr)
        self.assertIn("refusing to trust candidate tip", r2.stderr)

        # 5. Initial default-branch push (all-zero before on refs/heads/main) fails closed (never trusts candidate tip).
        r_init, _, _ = run_workflow_event({
            "github.event_name": "push", "github.event.before": "0" * 40, "github.sha": tip_sha,
            "github.ref": "refs/heads/main",
        })
        self.assertEqual(r_init.returncode, 1, r_init.stdout + r_init.stderr)
        self.assertIn("refusing to trust candidate tip", r_init.stderr)

        # 6. Base predating --commit-range fails closed on BOTH pull_request and default-branch push (no bootstrap bypass).
        old_repo = pathlib.Path(self.tmp.name) / "old-base"
        old_repo.mkdir()
        self._install_files(old_repo)
        (old_repo / HOOK).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8", newline="\n")
        self._seed_todo(old_repo)
        self._init_git(old_repo)
        old_base = self.rev(old_repo)
        for ev, extra in (
            ("pull_request", {"github.event.pull_request.base.sha": old_base, "github.event.pull_request.head.sha": old_base, "github.sha": old_base, "github.ref": "refs/pull/2/merge"}),
            ("push", {"github.event.before": old_base, "github.sha": old_base, "github.ref": "refs/heads/main"}),
        ):
            r_old, _, _ = run_workflow_event({"github.event_name": ev, **extra}, repo_dir=old_repo)
            self.assertEqual(r_old.returncode, 1, f"{ev} should fail closed on pre-upgrade base: {r_old.stdout} {r_old.stderr}")
            self.assertIn("predates --commit-range", r_old.stderr)


if __name__ == "__main__":
    unittest.main()
