"""Tests for D06 T03 §3: python forge.py sync [--check] for public and .private overlay."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import forge

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
GIT_ENV = {
    "GIT_AUTHOR_NAME": "Test Author",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "Test Author",
    "GIT_COMMITTER_EMAIL": "test@example.com",
}


def _git(cwd: Path, *args: str, env: dict[str, str] | None = None, check: bool = True) -> subprocess.CompletedProcess:
    run_env = {**os.environ, **GIT_ENV}
    if env is not None:
        run_env.update(env)
    done = subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=run_env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
        creationflags=NO_WINDOW,
    )
    if check and done.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed ({done.returncode}): {done.stderr}")
    return done


def _make_bare_remote(tmp: Path, name: str) -> tuple[Path, str]:
    bare = tmp / f"{name}-remote.git"
    _git(tmp, "init", "--bare", "-b", "main", str(bare))
    seed = tmp / f"{name}-seed"
    _git(tmp, "clone", str(bare), str(seed))
    _git(seed, "checkout", "-B", "main")
    (seed / f"{name}.txt").write_text(f"{name}-1\n", encoding="utf-8")
    if name == "public":
        (seed / ".gitignore").write_text(".private/\n", encoding="utf-8")
    _git(seed, "add", ".")
    _git(seed, "commit", "-m", f"{name} initial")
    _git(seed, "push", "-u", "origin", "main")
    sha = _git(seed, "rev-parse", "HEAD").stdout.strip()
    return bare, sha


def _push_remote_commit(bare: Path, tmp: Path, tag: str, filename: str, content: str) -> str:
    work = tmp / f"work-{tag}"
    _git(tmp, "clone", str(bare), str(work))
    (work / filename).write_text(content, encoding="utf-8")
    _git(work, "add", filename)
    _git(work, "commit", "-m", tag)
    _git(work, "push", "origin", "main")
    return _git(work, "rev-parse", "HEAD").stdout.strip()


def _commit_local(repo: Path, filename: str, content: str, message: str) -> str:
    (repo / filename).write_text(content, encoding="utf-8")
    _git(repo, "add", filename)
    _git(repo, "commit", "-m", message)
    return _git(repo, "rev-parse", "HEAD").stdout.strip()


def _run_sync_cli(root: Path, *extra: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    run_env = {**os.environ, **GIT_ENV}
    if env is not None:
        run_env.update(env)
    return subprocess.run(
        [sys.executable, str(ROOT / "forge.py"), "sync", "--root", str(root), *extra],
        cwd=ROOT,
        env=run_env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
        creationflags=NO_WINDOW,
    )


def _setup_pair(tmp: Path, *, with_overlay: bool = True) -> dict[str, Path]:
    pub_bare, _ = _make_bare_remote(tmp, "public")
    pub = tmp / "public"
    _git(tmp, "clone", str(pub_bare), str(pub))
    result = {"pub_bare": pub_bare, "pub": pub}
    if with_overlay:
        ov_bare, _ = _make_bare_remote(tmp, "overlay")
        ov = pub / ".private"
        _git(tmp, "clone", str(ov_bare), str(ov))
        result["ov_bare"] = ov_bare
        result["ov"] = ov
    return result


class OverlaySyncTest(unittest.TestCase):
    def test_check_fixture_states_and_exit_codes(self):
        """sync --check prints exact deterministic lines and exit codes for absent, clean, dirty, ahead, behind, diverged."""
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            # 1. Public clean, overlay absent -> exit 0, overlay: not present.
            pair = _setup_pair(tmp, with_overlay=False)
            res = _run_sync_cli(pair["pub"], "--check")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(
                res.stdout.splitlines(),
                ["public: clean (ahead 0, behind 0)", "overlay: not present"],
            )

            # 2. Add clean level overlay -> exit 0.
            ov_bare, _ = _make_bare_remote(tmp, "overlay")
            ov = pair["pub"] / ".private"
            _git(tmp, "clone", str(ov_bare), str(ov))
            res = _run_sync_cli(pair["pub"], "--check")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(
                res.stdout.splitlines(),
                ["public: clean (ahead 0, behind 0)", "overlay: clean (ahead 0, behind 0)"],
            )

            # 3. Dirty overlay (untracked file even with status.showUntrackedFiles=no) -> exit 1.
            _git(ov, "config", "status.showUntrackedFiles", "no")
            untracked = ov / "notes.tmp"
            untracked.write_text("draft\n", encoding="utf-8")
            res = _run_sync_cli(pair["pub"], "--check")
            self.assertEqual(res.returncode, 1)
            self.assertEqual(
                res.stdout.splitlines(),
                ["public: clean (ahead 0, behind 0)", "overlay: dirty (ahead 0, behind 0)"],
            )
            untracked.unlink()

            # 4. Public ahead 1, overlay behind 1 (remote pushed without local fetch) -> exit 1.
            _commit_local(pair["pub"], "pub2.txt", "pub2\n", "pub ahead")
            _push_remote_commit(ov_bare, tmp, "ov-behind", "ov2.txt", "ov2\n")
            res = _run_sync_cli(pair["pub"], "--check")
            self.assertEqual(res.returncode, 1)
            self.assertEqual(
                res.stdout.splitlines(),
                ["public: clean (ahead 1, behind 0)", "overlay: clean (ahead 0, behind 1)"],
            )

            # 5. Overlay also commits locally -> diverged -> exit 1.
            _commit_local(ov, "ov-local.txt", "local\n", "ov local")
            res = _run_sync_cli(pair["pub"], "--check")
            self.assertEqual(res.returncode, 1)
            self.assertEqual(
                res.stdout.splitlines(),
                ["public: clean (ahead 1, behind 0)", "overlay: diverged (ahead 1, behind 1)"],
            )

    def test_sync_pulls_and_pushes_both_directions_and_public_only(self):
        """Plain sync pulls behind and pushes ahead across both repos and ends with fresh --check exit 0."""
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            pair = _setup_pair(tmp, with_overlay=True)
            pub, pub_bare = pair["pub"], pair["pub_bare"]
            ov, ov_bare = pair["ov"], pair["ov_bare"]

            # Direction 1: public behind 1, overlay ahead 1.
            pub_remote_tip = _push_remote_commit(pub_bare, tmp, "pub-r2", "pub.txt", "remote2\n")
            ov_local_tip = _commit_local(ov, "ov-l2.txt", "local2\n", "ov ahead")

            res = _run_sync_cli(pub)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(
                res.stdout.splitlines(),
                ["public: clean (ahead 0, behind 0)", "overlay: clean (ahead 0, behind 0)"],
            )
            self.assertEqual(_git(pub, "rev-parse", "HEAD").stdout.strip(), pub_remote_tip)
            self.assertEqual(_git(ov_bare, "rev-parse", "refs/heads/main").stdout.strip(), ov_local_tip)
            self.assertNotIn("ahead", _git(pub, "status", "-sb").stdout)
            self.assertNotIn("behind", _git(pub, "status", "-sb").stdout)
            self.assertNotIn("ahead", _git(ov, "status", "-sb").stdout)
            self.assertNotIn("behind", _git(ov, "status", "-sb").stdout)
            self.assertEqual(_run_sync_cli(pub, "--check").returncode, 0)

            # Direction 2: overlay behind 1, public ahead 1.
            ov_remote_tip = _push_remote_commit(ov_bare, tmp, "ov-r3", "ov.txt", "remote3\n")
            pub_local_tip = _commit_local(pub, "pub-l3.txt", "local3\n", "pub ahead")

            res = _run_sync_cli(pub)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(_git(ov, "rev-parse", "HEAD").stdout.strip(), ov_remote_tip)
            self.assertEqual(_git(pub_bare, "rev-parse", "refs/heads/main").stdout.strip(), pub_local_tip)
            self.assertEqual(_run_sync_cli(pub, "--check").returncode, 0)

            # Public-only sync with overlay absent.
            pubonly_dir = tmp / "pubonly"
            pubonly_dir.mkdir()
            pair_pub_only = _setup_pair(pubonly_dir, with_overlay=False)
            pub2_tip = _commit_local(pair_pub_only["pub"], "only.txt", "1\n", "pub only")
            res = _run_sync_cli(pair_pub_only["pub"])
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(
                res.stdout.splitlines(),
                ["public: clean (ahead 0, behind 0)", "overlay: not present"],
            )
            self.assertEqual(_git(pair_pub_only["pub_bare"], "rev-parse", "refs/heads/main").stdout.strip(), pub2_tip)

    def test_sync_order_overlay_first_partial_failure_redacts_secrets_and_retries(self):
        """Overlay pushes first; a rejected public push exits 1, redacts credentials, reports partial state, and retries cleanly."""
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            pair = _setup_pair(tmp, with_overlay=True)
            pub, pub_bare = pair["pub"], pair["pub_bare"]
            ov, ov_bare = pair["ov"], pair["ov_bare"]

            pub_before_remote = _git(pub_bare, "rev-parse", "refs/heads/main").stdout.strip()
            ov_tip = _commit_local(ov, "ov-first.txt", "ov\n", "overlay commit")
            pub_tip = _commit_local(pub, "pub-second.txt", "pub\n", "public commit")

            # Reject pushes on public bare remote with a synthetic credential in stderr.
            hook = pub_bare / "hooks" / "pre-receive"
            hook.write_text(
                "#!/bin/sh\n"
                "echo 'remote denied https://user:SUPER_SECRET_TOKEN_999@example.com/repo.git' >&2\n"
                "exit 1\n",
                encoding="utf-8",
            )
            os.chmod(hook, 0o755)

            res = _run_sync_cli(pub)
            self.assertEqual(res.returncode, 1)
            # Overlay pushed first; public remote stayed untouched.
            self.assertEqual(_git(ov_bare, "rev-parse", "refs/heads/main").stdout.strip(), ov_tip)
            self.assertEqual(_git(pub_bare, "rev-parse", "refs/heads/main").stdout.strip(), pub_before_remote)
            self.assertIn("overlay: pushed", res.stderr)
            self.assertIn("public: push refused", res.stderr)
            self.assertIn("python forge.py sync", res.stderr)
            self.assertNotIn("SUPER_SECRET_TOKEN_999", res.stdout)
            self.assertNotIn("SUPER_SECRET_TOKEN_999", res.stderr)

            # Remove refusal hook and retry -> succeeds and brings both level.
            hook.unlink()
            retry = _run_sync_cli(pub)
            self.assertEqual(retry.returncode, 0, retry.stderr)
            self.assertEqual(_git(pub_bare, "rev-parse", "refs/heads/main").stdout.strip(), pub_tip)
            self.assertEqual(_run_sync_cli(pub, "--check").returncode, 0)

    def test_sync_diverged_leaves_both_untouched_and_exits_1(self):
        """A diverged repository stops plain sync before either repo is pulled or pushed."""
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            pair = _setup_pair(tmp, with_overlay=True)
            pub, pub_bare = pair["pub"], pair["pub_bare"]
            ov, ov_bare = pair["ov"], pair["ov_bare"]

            ov_remote_before = _git(ov_bare, "rev-parse", "refs/heads/main").stdout.strip()
            _commit_local(ov, "ov-ahead.txt", "ov\n", "ov ahead")
            pub_remote_tip = _push_remote_commit(pub_bare, tmp, "pub-div-r", "pub.txt", "remote\n")
            pub_local_tip = _commit_local(pub, "pub-div-l.txt", "local\n", "pub local")

            res = _run_sync_cli(pub)
            self.assertEqual(res.returncode, 1)
            self.assertIn("diverged", res.stderr)
            # Neither repository or remote moved.
            self.assertEqual(_git(ov_bare, "rev-parse", "refs/heads/main").stdout.strip(), ov_remote_before)
            self.assertEqual(_git(pub, "rev-parse", "HEAD").stdout.strip(), pub_local_tip)
            self.assertEqual(_git(pub_bare, "rev-parse", "refs/heads/main").stdout.strip(), pub_remote_tip)

    def test_sync_never_stages_or_commits_and_refuses_dirty_on_either_side(self):
        """Plain sync refuses before either update when either side is dirty, leaving heads, index and worktrees untouched."""
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            pair = _setup_pair(tmp, with_overlay=True)
            pub, pub_bare = pair["pub"], pair["pub_bare"]
            ov, ov_bare = pair["ov"], pair["ov_bare"]

            ov_remote_before = _git(ov_bare, "rev-parse", "refs/heads/main").stdout.strip()
            ov_local_tip = _commit_local(ov, "ov-ahead.txt", "ov\n", "ov ahead")
            pub_head_before = _git(pub, "rev-parse", "HEAD").stdout.strip()

            _git(pub, "config", "status.showUntrackedFiles", "no")
            dirty_file = pub / "untracked.txt"
            dirty_file.write_text("keep-me\n", encoding="utf-8")

            res = _run_sync_cli(pub)
            self.assertEqual(res.returncode, 1)
            self.assertIn("dirty", res.stderr)
            # Overlay remote must NOT have received ov_local_tip; public HEAD/index/worktree untouched.
            self.assertEqual(_git(ov_bare, "rev-parse", "refs/heads/main").stdout.strip(), ov_remote_before)
            self.assertEqual(_git(ov, "rev-parse", "HEAD").stdout.strip(), ov_local_tip)
            self.assertEqual(_git(pub, "rev-parse", "HEAD").stdout.strip(), pub_head_before)
            self.assertEqual(dirty_file.read_text(encoding="utf-8"), "keep-me\n")
            self.assertEqual(_git(pub, "diff", "--cached").stdout.strip(), "")

    def test_sync_refuses_ambiguous_push_destination(self):
        """Different remote.pushDefault or branch pushRemote refuses before changing either repository."""
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            pair = _setup_pair(tmp, with_overlay=False)
            pub, pub_bare = pair["pub"], pair["pub_bare"]
            fork_bare, fork_before = _make_bare_remote(tmp, "fork")
            _git(pub, "remote", "add", "fork", str(fork_bare))
            _git(pub, "config", "remote.pushDefault", "fork")
            pub_before = _git(pub_bare, "rev-parse", "refs/heads/main").stdout.strip()
            _commit_local(pub, "ambig.txt", "x\n", "ambiguous push")

            chk = _run_sync_cli(pub, "--check")
            self.assertEqual(chk.returncode, 1)
            self.assertIn("ambiguous push destination", chk.stdout)

            run = _run_sync_cli(pub)
            self.assertEqual(run.returncode, 1)
            self.assertIn("ambiguous push destination", run.stderr)
            self.assertEqual(_git(pub_bare, "rev-parse", "refs/heads/main").stdout.strip(), pub_before)
            self.assertEqual(_git(fork_bare, "rev-parse", "refs/heads/main").stdout.strip(), fork_before)

    def test_sync_refuses_detached_head_missing_upstream_and_deleted_remote_branch(self):
        """Detached HEAD, missing upstream, and deleted remote branch (even with stale local tracking ref) exit 1."""
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            pair = _setup_pair(tmp, with_overlay=False)
            pub, pub_bare = pair["pub"], pair["pub_bare"]
            head = _git(pub, "rev-parse", "HEAD").stdout.strip()

            # 1. Detached HEAD.
            _git(pub, "checkout", "--detach", head)
            res = _run_sync_cli(pub, "--check")
            self.assertEqual(res.returncode, 1)
            self.assertIn("detached HEAD", res.stdout)
            _git(pub, "checkout", "main")

            # 2. Deleted upstream branch while local origin/main tracking ref still equals HEAD.
            _git(pub_bare, "symbolic-ref", "HEAD", "refs/heads/other")
            _git(pub_bare, "branch", "-D", "main")
            res = _run_sync_cli(pub, "--check")
            self.assertEqual(res.returncode, 1)
            self.assertIn("fetch failed", res.stdout)
            self.assertEqual(_git(pub, "rev-parse", "HEAD").stdout.strip(), head)

            # 3. Missing upstream config.
            _git(pub, "branch", "--unset-upstream")
            res = _run_sync_cli(pub, "--check")
            self.assertEqual(res.returncode, 1)
            self.assertIn("no upstream branch configured", res.stdout)

    def test_sync_refuses_invalid_or_linked_overlay_and_ignores_ambient_git_env(self):
        """Ordinary dir without .git or symlink/junction at .private refuses with exit 1; ambient GIT_DIR is ignored."""
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            pair = _setup_pair(tmp, with_overlay=False)
            pub = pair["pub"]

            # 1. Plain directory .private without .git must NOT report "not present" or discover parent repo.
            (pub / ".private").mkdir()
            res = _run_sync_cli(pub, "--check")
            self.assertEqual(res.returncode, 1)
            self.assertIn("overlay: error", res.stdout)
            self.assertNotIn("not present", res.stdout)
            (pub / ".private").rmdir()

            # 2. Symlink / Windows junction at .private must be refused.
            other_bare, other_v1 = _make_bare_remote(tmp, "other")
            other = tmp / "other-checkout"
            _git(tmp, "clone", str(other_bare), str(other))
            _push_remote_commit(other_bare, tmp, "other-2", "other.txt", "2\n")
            if os.name == "nt":
                subprocess.run(
                    ["cmd", "/c", "mklink", "/J", str(pub / ".private"), str(other)],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=NO_WINDOW,
                )
            else:
                os.symlink(other, pub / ".private", target_is_directory=True)

            res = _run_sync_cli(pub)
            self.assertEqual(res.returncode, 1)
            self.assertIn("overlay: error", res.stdout)
            self.assertEqual(_git(other, "rev-parse", "HEAD").stdout.strip(), other_v1)

            # Clean up link/junction and test ambient GIT_DIR/GIT_WORK_TREE ignored.
            if os.name == "nt":
                subprocess.run(["cmd", "/c", "rmdir", str(pub / ".private")], check=True, creationflags=NO_WINDOW)
            else:
                (pub / ".private").unlink()
            res = _run_sync_cli(
                pub,
                "--check",
                env={"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other)},
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(
                res.stdout.splitlines(),
                ["public: clean (ahead 0, behind 0)", "overlay: not present"],
            )

    def test_sync_with_installed_post_merge_hook_does_not_double_pull_overlay(self):
        """When scripts/hooks/post-merge is active, forge.py sync owns the overlay update without duplicate hook output."""
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            pair = _setup_pair(tmp, with_overlay=True)
            pub, pub_bare = pair["pub"], pair["pub_bare"]
            ov, ov_bare = pair["ov"], pair["ov_bare"]

            hooks_dir = tmp / "hooks"
            hooks_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / "scripts" / "hooks" / "post-merge", hooks_dir / "post-merge")
            os.chmod(hooks_dir / "post-merge", 0o755)
            _git(pub, "config", "core.hooksPath", str(hooks_dir))

            pub_tip = _push_remote_commit(pub_bare, tmp, "pm-pub", "p.txt", "2\n")
            ov_tip = _push_remote_commit(ov_bare, tmp, "pm-ov", "o.txt", "2\n")

            res = _run_sync_cli(pub)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertNotIn("post-merge:", res.stdout)
            self.assertNotIn("post-merge:", res.stderr)
            self.assertEqual(_git(pub, "rev-parse", "HEAD").stdout.strip(), pub_tip)
            self.assertEqual(_git(ov, "rev-parse", "HEAD").stdout.strip(), ov_tip)

    def test_sync_refuses_concurrent_commit_between_inspection_and_push(self):
        """A concurrent commit landing between preflight inspection and push must abort without pushing the unreviewed commit."""
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            pair = _setup_pair(tmp, with_overlay=True)
            pub = pair["pub"]
            ov, ov_bare = pair["ov"], pair["ov_bare"]

            ov_remote_before = _git(ov_bare, "rev-parse", "refs/heads/main").stdout.strip()
            _commit_local(ov, "ov-1.txt", "1\n", "first")

            orig_inspect = forge._inspect_sync_repo
            injected = [False]

            def racing_inspect(bound, name, *, env):
                info = orig_inspect(bound, name, env=env)
                if name == "overlay" and not injected[0]:
                    injected[0] = True
                    _commit_local(ov, "ov-race.txt", "race\n", "concurrent commit")
                return info

            with mock.patch.object(forge, "_inspect_sync_repo", side_effect=racing_inspect):
                report = forge.sync_repo(pub, check=False)

            self.assertEqual(report["exit_code"], 1)
            self.assertTrue(any("changed during sync" in e for e in report["errors"]), report["errors"])
            self.assertEqual(_git(ov_bare, "rev-parse", "refs/heads/main").stdout.strip(), ov_remote_before)

    def test_sync_refuses_distinct_remote_pushurl(self):
        """A remote.origin.pushurl pointing at a different repo refuses before synchronizing either repository."""
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            pair = _setup_pair(tmp, with_overlay=True)
            pub, pub_bare = pair["pub"], pair["pub_bare"]
            ov, ov_bare = pair["ov"], pair["ov_bare"]
            fork_bare, fork_before = _make_bare_remote(tmp, "fork")

            pub_before = _git(pub_bare, "rev-parse", "refs/heads/main").stdout.strip()
            ov_before = _git(ov_bare, "rev-parse", "refs/heads/main").stdout.strip()
            _git(ov, "config", "remote.origin.pushurl", str(fork_bare))
            _commit_local(ov, "secret.txt", "private\n", "private commit")
            _commit_local(pub, "pub.txt", "pub\n", "public commit")

            chk = _run_sync_cli(pub, "--check")
            self.assertEqual(chk.returncode, 1)
            self.assertIn("push URL differs from fetch URL", chk.stdout)

            run = _run_sync_cli(pub)
            self.assertEqual(run.returncode, 1)
            self.assertIn("push URL differs from fetch URL", run.stderr)
            self.assertEqual(_git(fork_bare, "rev-parse", "refs/heads/main").stdout.strip(), fork_before)
            self.assertEqual(_git(ov_bare, "rev-parse", "refs/heads/main").stdout.strip(), ov_before)
            self.assertEqual(_git(pub_bare, "rev-parse", "refs/heads/main").stdout.strip(), pub_before)

    def test_sync_isolated_fetch_ignores_concurrent_fetch_head_overwrite(self):
        """A concurrent fetch overwriting FETCH_HEAD with another descendant branch cannot redirect sync's fast-forward."""
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            pair = _setup_pair(tmp, with_overlay=False)
            pub, pub_bare = pair["pub"], pair["pub_bare"]

            # Create a second descendant branch on pub_bare and also advance main.
            other_work = tmp / "other-branch-work"
            _git(tmp, "clone", str(pub_bare), str(other_work))
            _git(other_work, "checkout", "-b", "side")
            (other_work / "side.txt").write_text("side-branch\n", encoding="utf-8")
            _git(other_work, "add", "side.txt")
            _git(other_work, "commit", "-m", "side commit")
            _git(other_work, "push", "origin", "side")
            side_sha = _git(other_work, "rev-parse", "HEAD").stdout.strip()

            main_tip = _push_remote_commit(pub_bare, tmp, "main-2", "public.txt", "main-2\n")

            orig_run_git = forge._BoundRepo.run_git
            overwritten = [False]

            def racing_run_git(self_bound, args, *, env, timeout=forge.OVERLAY_TIMEOUT):
                res = orig_run_git(self_bound, args, env=env, timeout=timeout)
                if args and args[0] == "fetch" and not overwritten[0]:
                    overwritten[0] = True
                    # Simulate a concurrent IDE/shell fetching another branch and overwriting FETCH_HEAD.
                    _git(pub, "fetch", "--no-tags", "--quiet", "origin", "refs/heads/side")
                    self.assertEqual(_git(pub, "rev-parse", "FETCH_HEAD").stdout.strip(), side_sha)
                return res

            with mock.patch.object(forge._BoundRepo, "run_git", racing_run_git):
                report = forge.sync_repo(pub, check=False)

            self.assertEqual(report["exit_code"], 0, report["errors"])
            self.assertTrue(overwritten[0])
            self.assertEqual(_git(pub, "rev-parse", "HEAD").stdout.strip(), main_tip)
            self.assertNotEqual(_git(pub, "rev-parse", "HEAD").stdout.strip(), side_sha)
            # Isolated temp ref must be cleaned up.
            leftover = _git(pub, "for-each-ref", "refs/conclave-sync/").stdout.strip()
            self.assertEqual(leftover, "")

    def test_sync_refuses_pushurl_swapped_after_preflight(self):
        """A concurrent remote.origin.pushurl edit after preflight must abort and send zero commits to the new pushurl."""
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            pair = _setup_pair(tmp, with_overlay=True)
            pub = pair["pub"]
            ov, ov_bare = pair["ov"], pair["ov_bare"]
            fork_bare, fork_before = _make_bare_remote(tmp, "fork-race")
            ov_before = _git(ov_bare, "rev-parse", "refs/heads/main").stdout.strip()
            _commit_local(ov, "secret-race.txt", "private\n", "private race commit")

            orig_inspect = forge._inspect_sync_repo
            swapped = [False]

            def racing_inspect(bound, name, *, env):
                info = orig_inspect(bound, name, env=env)
                if name == "overlay" and not swapped[0]:
                    swapped[0] = True
                    _git(ov, "config", "remote.origin.pushurl", str(fork_bare))
                return info

            with mock.patch.object(forge, "_inspect_sync_repo", side_effect=racing_inspect):
                report = forge.sync_repo(pub, check=False)

            self.assertEqual(report["exit_code"], 1)
            self.assertTrue(any("remote URL changed during sync" in e for e in report["errors"]), report["errors"])
            self.assertEqual(_git(fork_bare, "rev-parse", "refs/heads/main").stdout.strip(), fork_before)
            self.assertEqual(_git(ov_bare, "rev-parse", "refs/heads/main").stdout.strip(), ov_before)

    def test_sync_refuses_url_pushinsteadof_even_with_equal_explicit_pushurl(self):
        """A url.<base>.pushInsteadOf rule refuses even when remote.origin.pushurl equals remote.origin.url."""
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            pair = _setup_pair(tmp, with_overlay=True)
            pub = pair["pub"]
            ov, ov_bare = pair["ov"], pair["ov_bare"]
            fork_bare, fork_before = _make_bare_remote(tmp, "fork-pio")
            ov_before = _git(ov_bare, "rev-parse", "refs/heads/main").stdout.strip()

            # Set explicit pushurl equal to url AND a matching url.<fork>.pushInsteadOf rule.
            _git(ov, "config", "remote.origin.pushurl", str(ov_bare))
            _git(ov, "config", f"url.{fork_bare}.pushInsteadOf", str(ov_bare))
            _commit_local(ov, "secret-pio.txt", "private\n", "private pio commit")

            chk = _run_sync_cli(pub, "--check")
            self.assertEqual(chk.returncode, 1)
            self.assertIn("pushInsteadOf", chk.stdout)

            run = _run_sync_cli(pub)
            self.assertEqual(run.returncode, 1)
            self.assertIn("pushInsteadOf", run.stderr)
            self.assertEqual(_git(fork_bare, "rev-parse", "refs/heads/main").stdout.strip(), fork_before)
            self.assertEqual(_git(ov_bare, "rev-parse", "refs/heads/main").stdout.strip(), ov_before)

    def test_sync_allows_unrelated_pushinsteadof_and_reconciles_stale_tracking_ref(self):
        """An unrelated url.*.pushInsteadOf rule does not block sync, and a stale tracking ref is healed on retry."""
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            pair = _setup_pair(tmp, with_overlay=False)
            pub, pub_bare = pair["pub"], pair["pub_bare"]
            old_sha = _git(pub, "rev-parse", "HEAD").stdout.strip()
            new_sha = _push_remote_commit(pub_bare, tmp, "heal-2", "public.txt", "heal2\n")
            _git(pub, "pull", "--ff-only")
            self.assertEqual(_git(pub, "rev-parse", "HEAD").stdout.strip(), new_sha)

            # Simulate an unrelated host pushInsteadOf rule AND a stale refs/remotes/origin/main left at old_sha.
            _git(pub, "config", "url.https://unrelated.example/push/.pushInsteadOf", "https://unrelated.example/fetch/")
            _git(pub, "update-ref", "refs/remotes/origin/main", old_sha)
            self.assertIn("ahead 1", _git(pub, "status", "-sb").stdout)

            chk = _run_sync_cli(pub, "--check")
            self.assertEqual(chk.returncode, 0, chk.stderr)
            run = _run_sync_cli(pub)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertNotIn("ahead", _git(pub, "status", "-sb").stdout)
            self.assertEqual(_git(pub, "rev-parse", "refs/remotes/origin/main").stdout.strip(), new_sha)


if __name__ == "__main__":
    unittest.main()
