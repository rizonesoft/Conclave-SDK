"""Tests for D06 T03 §2: overlay clone in setup and post-merge overlay pull."""
from __future__ import annotations

import json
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
        raise AssertionError(f"git {' '.join(args)} failed ({done.returncode}): {done.stdout}\n{done.stderr}")
    return done


def _make_bare_remote(tmp: Path, name: str) -> tuple[Path, str]:
    """Create a local bare repository with one initial commit; returns `(bare_path, head_sha)`."""
    bare = tmp / f"{name}.git"
    seed = tmp / f"{name}-seed"
    bare.mkdir(parents=True, exist_ok=True)
    _git(bare, "init", "--bare")
    seed.mkdir(parents=True, exist_ok=True)
    _git(seed, "init")
    _git(seed, "config", "user.name", "Test Author")
    _git(seed, "config", "user.email", "test@example.com")
    (seed / "README.md").write_text(f"{name} v1\n", encoding="utf-8")
    _git(seed, "add", "README.md")
    _git(seed, "commit", "-m", "init")
    _git(seed, "branch", "-M", "main")
    _git(seed, "remote", "add", "origin", str(bare))
    _git(seed, "push", "-u", "origin", "main")
    _git(bare, "symbolic-ref", "HEAD", "refs/heads/main")
    head = _git(seed, "rev-parse", "HEAD").stdout.strip()
    return bare, head


def _push_commit(bare: Path, tmp: Path, tag: str, filename: str = "README.md", text: str = "v2\n") -> str:
    work = tmp / f"push-{tag}"
    _git(tmp, "clone", str(bare), str(work))
    _git(work, "config", "user.name", "Test Author")
    _git(work, "config", "user.email", "test@example.com")
    (work / filename).write_text(text, encoding="utf-8")
    _git(work, "add", filename)
    _git(work, "commit", "-m", f"update {tag}")
    _git(work, "push", "origin", "main")
    return _git(work, "rev-parse", "HEAD").stdout.strip()


def _make_public_repo(tmp: Path, name: str = "public") -> tuple[Path, Path]:
    """Create a public bare remote and a clone holding `scripts/hooks/pre-commit` and `scripts/hooks/post-merge`."""
    bare, _ = _make_bare_remote(tmp, f"{name}-remote")
    clone = tmp / name
    _git(tmp, "clone", str(bare), str(clone))
    _git(clone, "config", "user.name", "Test Author")
    _git(clone, "config", "user.email", "test@example.com")
    hooks_dir = clone / "scripts" / "hooks"
    hooks_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "scripts" / "hooks" / "post-merge", hooks_dir / "post-merge")
    os.chmod(hooks_dir / "post-merge", 0o755)
    # Minimal pre-commit and todo-graph stubs so `_kit_hook_problem` sees the expected hook files.
    (hooks_dir / "pre-commit").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    os.chmod(hooks_dir / "pre-commit", 0o755)
    (clone / "scripts" / "todo-graph.py").write_text("# stub\n", encoding="utf-8")
    return bare, clone


def _make_fake_gh(
    bin_dir: Path,
    log_file: Path,
    *,
    view_rc: int = 0,
    view_stderr: str = "",
    clone_map: dict[str, str] | None = None,
    clone_rc: int = 0,
    clone_stderr: str = "",
    clone_bad_bytes: bool = False,
    create_competing_dir: str | None = None,
) -> Path:
    """Create a cross-platform fake `gh` executable on `bin_dir` (Windows `.cmd` + POSIX `gh`)."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    cfg = {
        "log": str(log_file),
        "view_rc": view_rc,
        "view_stderr": view_stderr,
        "clone_map": clone_map or {},
        "clone_rc": clone_rc,
        "clone_stderr": clone_stderr,
        "clone_bad_bytes": clone_bad_bytes,
        "create_competing_dir": create_competing_dir,
    }
    cfg_path = bin_dir / "fake_gh_cfg.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    script = bin_dir / "fake_gh.py"
    script.write_text(
        "import json, os, pathlib, subprocess, sys\n"
        f"cfg = json.loads(pathlib.Path({str(cfg_path)!r}).read_text(encoding='utf-8'))\n"
        "args = sys.argv[1:]\n"
        "with open(cfg['log'], 'a', encoding='utf-8') as fh:\n"
        "    fh.write(json.dumps(args) + '\\n')\n"
        "if args[:2] == ['repo', 'view']:\n"
        "    if cfg['view_stderr']:\n"
        "        sys.stderr.write(cfg['view_stderr'])\n"
        "    sys.exit(cfg['view_rc'])\n"
        "if args[:2] == ['repo', 'clone']:\n"
        "    repo, dst = args[2], args[3]\n"
        "    if cfg['clone_bad_bytes']:\n"
        "        sys.stderr.buffer.write(b'fatal: \\xff\\xfe\\x80\\x81\\n')\n"
        "        sys.stderr.buffer.flush()\n"
        "    elif cfg['clone_stderr']:\n"
        "        sys.stderr.write(cfg['clone_stderr'])\n"
        "    if cfg['create_competing_dir']:\n"
        "        pathlib.Path(cfg['create_competing_dir']).mkdir(parents=True, exist_ok=True)\n"
        "    if cfg['clone_rc'] != 0:\n"
        "        sys.exit(cfg['clone_rc'])\n"
        "    src = cfg['clone_map'].get(repo)\n"
        "    if not src:\n"
        "        sys.stderr.write('unknown repo\\n')\n"
        "        sys.exit(1)\n"
        "    done = subprocess.run(['git', 'clone', src, dst], capture_output=True, text=True)\n"
        "    sys.exit(done.returncode)\n"
        "sys.exit(2)\n",
        encoding="utf-8",
    )
    if os.name == "nt":
        wrapper = bin_dir / "gh.cmd"
        wrapper.write_text(f'@echo off\r\n"{sys.executable}" "{script}" %*\r\n', encoding="utf-8")
    else:
        wrapper = bin_dir / "gh"
        wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        os.chmod(wrapper, 0o755)
    return wrapper


def _read_gh_log(log_file: Path) -> list[list[str]]:
    if not log_file.is_file():
        return []
    return [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines() if line.strip()]


class OverlaySetupTest(unittest.TestCase):

    def test_fresh_setup_cli_enables_hooks_clones_overlay_and_hides_child_secrets(self):
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            _, pub = _make_public_repo(tmp)
            overlay_bare, overlay_head = _make_bare_remote(tmp, "overlay")
            bin_dir = tmp / "bin"
            log_file = tmp / "gh.log"
            secret = "SECRET_URL_TOKEN_999"
            _make_fake_gh(
                bin_dir,
                log_file,
                view_stderr=f"debug https://x:{secret}@example.com/private.git\n",
                clone_map={forge.DEFAULT_OVERLAY_REPO: str(overlay_bare)},
                clone_stderr=f"Cloning https://x:{secret}@example.com/private.git\n",
            )
            env = {**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", "")}
            env.pop("CONCLAVE_OVERLAY_REPO", None)
            done = subprocess.run(
                [sys.executable, "-B", str(ROOT / "forge.py"), "setup", "--root", str(pub)],
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=60,
                creationflags=NO_WINDOW,
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertNotIn(secret, done.stdout + done.stderr)
            self.assertIn("hooks: enabled", done.stdout)
            self.assertIn(f"overlay: cloned {forge.DEFAULT_OVERLAY_REPO} into .private", done.stdout)
            self.assertEqual(_git(pub, "config", "--get", "core.hooksPath").stdout.strip(), "scripts/hooks")
            self.assertTrue((pub / ".private" / ".git").is_dir())
            self.assertEqual(_git(pub / ".private", "rev-parse", "HEAD").stdout.strip(), overlay_head)
            origin = _git(pub / ".private", "remote", "get-url", "origin").stdout.strip()
            self.assertEqual(Path(origin).resolve(), overlay_bare.resolve())

    def test_repo_source_precedence_and_invalid_config_skips_without_invoking_gh(self):
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            _, pub = _make_public_repo(tmp)
            bare_toml, head_toml = _make_bare_remote(tmp, "from-toml")
            bare_env, head_env = _make_bare_remote(tmp, "from-env")
            bin_dir = tmp / "bin"
            log_file = tmp / "gh.log"
            _make_fake_gh(
                bin_dir,
                log_file,
                clone_map={"example-org/from-toml": str(bare_toml), "example-org/from-env": str(bare_env)},
            )
            base_env = {**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", "")}
            base_env.pop("CONCLAVE_OVERLAY_REPO", None)

            # 1. [overlay] repo in .conclave/local.toml
            (pub / ".conclave").mkdir(exist_ok=True)
            (pub / ".conclave" / "local.toml").write_text('[overlay]\nrepo = "example-org/from-toml"\n', encoding="utf-8")
            res_toml = forge.setup_overlay(pub, env=base_env)
            self.assertEqual(res_toml["status"], "cloned")
            self.assertEqual(_git(pub / ".private", "rev-parse", "HEAD").stdout.strip(), head_toml)
            forge._rmtree_force(pub / ".private")

            # 2. CONCLAVE_OVERLAY_REPO overrides [overlay] repo
            env_override = {**base_env, "CONCLAVE_OVERLAY_REPO": "example-org/from-env"}
            res_env = forge.setup_overlay(pub, env=env_override)
            self.assertEqual(res_env["status"], "cloned")
            self.assertEqual(_git(pub / ".private", "rev-parse", "HEAD").stdout.strip(), head_env)
            forge._rmtree_force(pub / ".private")

            # 3. Invalid CONCLAVE_OVERLAY_REPO beside valid local.toml skips without calling gh
            log_file.unlink(missing_ok=True)
            for bad_env in ("--upload-pack=evil", "has space/repo", "owner/..bad", "not-a-slug"):
                res = forge.setup_overlay(pub, env={**base_env, "CONCLAVE_OVERLAY_REPO": bad_env})
                self.assertEqual(res["status"], "skipped")
                self.assertIn("invalid CONCLAVE_OVERLAY_REPO", res["message"])
            self.assertEqual(_read_gh_log(log_file), [])

            # 4. Malformed local.toml / scalar overlay / non-string repo / invalid slug skips without calling gh
            for bad_toml in ("not = [valid toml", 'overlay = "scalar"\n', "[overlay]\nrepo = 123\n",
                             '[overlay]\nrepo = "-bad/flag"\n'):
                (pub / ".conclave" / "local.toml").write_text(bad_toml, encoding="utf-8")
                res = forge.setup_overlay(pub, env=base_env)
                self.assertEqual(res["status"], "skipped")
                self.assertIn(".conclave/local.toml", res["message"])
            self.assertEqual(_read_gh_log(log_file), [])

    def test_missing_signed_out_and_refused_gh_skip_cleanly_with_exit_0(self):
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            _, pub = _make_public_repo(tmp)
            # Missing gh
            res_missing = forge.setup_overlay(pub, env={"PATH": str(tmp / "empty-bin")})
            self.assertEqual(res_missing["status"], "skipped")
            self.assertIn("gh not found", res_missing["message"])
            self.assertFalse((pub / ".private").exists())

            # Refused / signed-out gh (with secret in stderr)
            bin_dir = tmp / "bin"
            log_file = tmp / "gh.log"
            secret = "SECRET_AUTH_ERR_888"
            _make_fake_gh(bin_dir, log_file, view_rc=1, view_stderr=f"HTTP 404 {secret}\n")
            env = {**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", "")}
            env.pop("CONCLAVE_OVERLAY_REPO", None)
            done = subprocess.run(
                [sys.executable, "-B", str(ROOT / "forge.py"), "setup", "--root", str(pub)],
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=60,
                creationflags=NO_WINDOW,
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("overlay: skipped", done.stdout)
            self.assertNotIn(secret, done.stdout + done.stderr)
            self.assertFalse((pub / ".private").exists())

    def test_existing_folder_file_link_competing_dir_and_retry_after_failed_clone(self):
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            _, pub = _make_public_repo(tmp)
            overlay_bare, overlay_head = _make_bare_remote(tmp, "overlay")
            bin_dir = tmp / "bin"
            log_file = tmp / "gh.log"
            _make_fake_gh(bin_dir, log_file, clone_map={forge.DEFAULT_OVERLAY_REPO: str(overlay_bare)})
            env = {**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", "")}
            env.pop("CONCLAVE_OVERLAY_REPO", None)

            # 1. Existing .private directory is untouched and neither settings nor gh are touched.
            (pub / ".private").mkdir()
            sentinel = pub / ".private" / "keep.txt"
            sentinel.write_text("owner-data\n", encoding="utf-8")
            with mock.patch.object(forge, "resolve_overlay_repo", side_effect=AssertionError("must not read settings")):
                res = forge.setup_overlay(pub, env=env)
            self.assertEqual(res["status"], "present")
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "owner-data\n")
            self.assertEqual(_read_gh_log(log_file), [])
            forge._rmtree_force(pub / ".private")

            # 2. Existing .private regular file is untouched.
            (pub / ".private").write_text("not-a-dir\n", encoding="utf-8")
            res_file = forge.setup_overlay(pub, env=env)
            self.assertEqual(res_file["status"], "skipped")
            self.assertEqual((pub / ".private").read_text(encoding="utf-8"), "not-a-dir\n")
            self.assertEqual(_read_gh_log(log_file), [])
            (pub / ".private").unlink()

            # 3. Symlink or Windows junction at .private is never followed or touched.
            outside = tmp / "outside-target"
            outside.mkdir()
            (outside / "marker.txt").write_text("outside\n", encoding="utf-8")
            linked = False
            try:
                os.symlink(outside, pub / ".private", target_is_directory=True)
                linked = True
            except OSError:
                if os.name == "nt":
                    mk = subprocess.run(["cmd", "/c", "mklink", "/J", str(pub / ".private"), str(outside)],
                                        capture_output=True, text=True, creationflags=NO_WINDOW)
                    linked = mk.returncode == 0
            if linked:
                with mock.patch.object(forge, "resolve_overlay_repo", side_effect=AssertionError("must not read settings")):
                    res_link = forge.setup_overlay(pub, env=env)
                self.assertEqual(res_link["status"], "skipped")
                self.assertIn("link", res_link["message"])
                self.assertEqual(_read_gh_log(log_file), [])
                self.assertEqual((outside / "marker.txt").read_text(encoding="utf-8"), "outside\n")
                if os.name == "nt":
                    os.rmdir(pub / ".private")
                else:
                    (pub / ".private").unlink()

            # 4. Linked .conclave/local.toml is never opened and invokes no gh command.
            (pub / ".conclave").mkdir(exist_ok=True)
            linked_target = tmp / "linked-local.toml"
            linked_target.write_text('[overlay]\nrepo = "example-org/from-link"\n', encoding="utf-8")
            toml_link = pub / ".conclave" / "local.toml"
            try:
                os.symlink(linked_target, toml_link)
                toml_linked = True
            except OSError:
                toml_linked = False
            if toml_linked:
                log_file.unlink(missing_ok=True)
                res_tlink = forge.setup_overlay(pub, env=env)
                self.assertEqual(res_tlink["status"], "skipped")
                self.assertIn("link", res_tlink["message"])
                self.assertEqual(_read_gh_log(log_file), [])
                toml_link.unlink()

            # 5. Failed clone (including undecodable diagnostic bytes) cleans up staging and a later retry succeeds.
            _make_fake_gh(bin_dir, log_file, clone_rc=1, clone_bad_bytes=True)
            res_fail = forge.setup_overlay(pub, env=env)
            self.assertEqual(res_fail["status"], "skipped")
            self.assertFalse((pub / ".private").exists())
            self.assertEqual(list((pub / ".git").glob("conclave-overlay-stage-*")), [])
            _make_fake_gh(bin_dir, log_file, clone_map={forge.DEFAULT_OVERLAY_REPO: str(overlay_bare)})
            res_retry = forge.setup_overlay(pub, env=env)
            self.assertEqual(res_retry["status"], "cloned")
            self.assertEqual(_git(pub / ".private", "rev-parse", "HEAD").stdout.strip(), overlay_head)
            forge._rmtree_force(pub / ".private")

            # 6. Competing empty .private directory created right before real _publish_dir_noreplace survives with same inode.
            staging_dir = pub / ".git" / "conclave-overlay-stage-test"
            staging_dir.mkdir(parents=True)
            (staging_dir / "payload.txt").write_text("from-staging\n", encoding="utf-8")
            # Staging under .git/ is invisible to git status in the public worktree even if setup is killed.
            pub_status = _git(pub, "status", "--untracked-files=all", "--porcelain").stdout
            self.assertNotIn("conclave-overlay-stage", pub_status)
            self.assertNotIn("payload.txt", pub_status)
            (pub / ".private").mkdir()
            before_ino = os.lstat(pub / ".private").st_ino
            with self.assertRaises(OSError):
                forge._publish_dir_noreplace(staging_dir, pub / ".private")
            self.assertEqual(os.lstat(pub / ".private").st_ino, before_ino)
            self.assertEqual(list((pub / ".private").iterdir()), [])
            forge._rmtree_force(staging_dir)
            forge._rmtree_force(pub / ".private")

            # 7. mkdtemp ENOSPC after gh repo view succeeds skips overlay cleanly instead of failing setup.
            _make_fake_gh(bin_dir, log_file, clone_map={forge.DEFAULT_OVERLAY_REPO: str(overlay_bare)})
            with mock.patch.object(forge.tempfile, "mkdtemp", side_effect=OSError(28, "No space left on device")):
                res_enospc = forge.setup_repo(pub, env=env)
            self.assertEqual(res_enospc["overlay"]["status"], "skipped")
            self.assertIn("staging directory", res_enospc["overlay"]["message"])
            self.assertEqual(res_enospc["hooks"], "enabled")

            # 8. Competing empty .private directory created during clone survives untouched; staging is cleaned up.
            _make_fake_gh(
                bin_dir,
                log_file,
                clone_map={forge.DEFAULT_OVERLAY_REPO: str(overlay_bare)},
                create_competing_dir=str(pub / ".private"),
            )
            res_compete = forge.setup_overlay(pub, env=env)
            self.assertEqual(res_compete["status"], "present")
            self.assertTrue((pub / ".private").is_dir())
            self.assertEqual(list((pub / ".private").iterdir()), [])
            self.assertEqual(list((pub / ".git").glob("conclave-overlay-stage-*")), [])

    def test_owned_hooks_directory_surfaces_inactive_post_merge_and_apply_kit_never_clones(self):
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            _, pub = _make_public_repo(tmp)
            _git(pub, "config", "core.hooksPath", "custom-hooks")
            res = forge.setup_repo(pub, env={"PATH": str(tmp / "empty-bin")})
            self.assertTrue(res["hooks"].startswith("left:"))
            self.assertIsNotNone(res["post_merge_note"])
            self.assertIn("scripts/hooks/post-merge", res["post_merge_note"])
            self.assertEqual(_git(pub, "config", "--get", "core.hooksPath").stdout.strip(), "custom-hooks")

            # Target project provisioning via apply_kit("todo") never clones an overlay even with env set.
            target = tmp / "target-project"
            target.mkdir()
            _git(target, "init")
            with mock.patch.dict(os.environ, {"CONCLAVE_OVERLAY_REPO": "example-org/private"}), \
                    mock.patch.object(forge, "setup_overlay", side_effect=AssertionError("apply_kit must not clone overlay")):
                forge.apply_kit(target, "todo", agent="all")
            self.assertFalse((target / ".private").exists())

    def test_post_merge_hook_through_real_git_pull_and_all_edge_cases(self):
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            pub_bare, pub = _make_public_repo(tmp)
            overlay_bare, overlay_v1 = _make_bare_remote(tmp, "overlay")
            bin_dir = tmp / "bin"
            log_file = tmp / "gh.log"
            _make_fake_gh(bin_dir, log_file, clone_map={forge.DEFAULT_OVERLAY_REPO: str(overlay_bare)})
            env = {**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", "")}
            env.pop("CONCLAVE_OVERLAY_REPO", None)
            report = forge.setup_repo(pub, env=env)
            self.assertEqual(report["hooks"], "enabled")
            self.assertEqual(report["overlay"]["status"], "cloned")

            # 1. Real git pull on public repo triggers post-merge and fast-forwards behind overlay.
            _push_commit(pub_bare, tmp, "pub-2", "pub.txt", "pub2\n")
            overlay_v2 = _push_commit(overlay_bare, tmp, "ov-2", "ov.txt", "ov2\n")
            pulled = _git(pub, "pull", "--ff-only")
            self.assertEqual(pulled.returncode, 0)
            self.assertIn("post-merge: overlay fast-forwarded", pulled.stdout + pulled.stderr)
            self.assertEqual(_git(pub / ".private", "rev-parse", "HEAD").stdout.strip(), overlay_v2)

            # 2. Up-to-date overlay reports up to date on next public pull.
            _push_commit(pub_bare, tmp, "pub-3", "pub.txt", "pub3\n")
            pulled2 = _git(pub, "pull", "--ff-only")
            self.assertIn("post-merge: overlay up to date", pulled2.stdout + pulled2.stderr)
            self.assertEqual(_git(pub / ".private", "rev-parse", "HEAD").stdout.strip(), overlay_v2)

            # 3. Dirty overlay preserves local edits (even with status.showUntrackedFiles=no) and skips pull.
            overlay_v3 = _push_commit(overlay_bare, tmp, "ov-3", "ov.txt", "ov3\n")
            _git(pub / ".private", "config", "status.showUntrackedFiles", "no")
            (pub / ".private" / "local-edit.txt").write_text("uncommitted\n", encoding="utf-8")
            _push_commit(pub_bare, tmp, "pub-4", "pub.txt", "pub4\n")
            pulled3 = _git(pub, "pull", "--ff-only")
            self.assertIn("post-merge: overlay skipped (local edits present)", pulled3.stdout + pulled3.stderr)
            self.assertEqual(_git(pub / ".private", "rev-parse", "HEAD").stdout.strip(), overlay_v2)
            self.assertEqual((pub / ".private" / "local-edit.txt").read_text(encoding="utf-8"), "uncommitted\n")
            (pub / ".private" / "local-edit.txt").unlink()
            _git(pub / ".private", "config", "--unset", "status.showUntrackedFiles")

            # 4. Diverged overlay prints failure line to stderr without failing public merge.
            (pub / ".private" / "diverge.txt").write_text("local\n", encoding="utf-8")
            _git(pub / ".private", "add", "diverge.txt")
            _git(pub / ".private", "commit", "-m", "local diverge")
            div_head = _git(pub / ".private", "rev-parse", "HEAD").stdout.strip()
            _push_commit(pub_bare, tmp, "pub-5", "pub.txt", "pub5\n")
            pulled4 = _git(pub, "pull", "--ff-only")
            self.assertEqual(pulled4.returncode, 0)
            self.assertIn("post-merge: overlay pull failed", pulled4.stderr)
            self.assertEqual(_git(pub / ".private", "rev-parse", "HEAD").stdout.strip(), div_head)

            # 5. Broken remote with secret in URL prints fixed failure without leaking secret.
            secret = "SECRET_REMOTE_CRED_777"
            _git(pub / ".private", "remote", "set-url", "origin", f"https://u:{secret}@127.0.0.1:1/nowhere.git")
            _push_commit(pub_bare, tmp, "pub-6", "pub.txt", "pub6\n")
            pulled5 = _git(pub, "pull", "--ff-only")
            self.assertEqual(pulled5.returncode, 0)
            self.assertIn("post-merge: overlay pull failed", pulled5.stderr)
            self.assertNotIn(secret, pulled5.stdout + pulled5.stderr)

            # 6. Absent .private stays quiet and exits 0.
            forge._rmtree_force(pub / ".private")
            _push_commit(pub_bare, tmp, "pub-7", "pub.txt", "pub7\n")
            pulled6 = _git(pub, "pull", "--ff-only")
            self.assertEqual(pulled6.returncode, 0)
            self.assertNotIn("post-merge:", pulled6.stdout + pulled6.stderr)

            # 7. Redirected .private/.git file is skipped and target repo stays untouched.
            outside_repo = tmp / "outside-overlay"
            _git(tmp, "clone", str(overlay_bare), str(outside_repo))
            _git(outside_repo, "reset", "--hard", overlay_v1)
            (pub / ".private").mkdir()
            (pub / ".private" / ".git").write_text(f"gitdir: {(outside_repo / '.git').as_posix()}\n", encoding="utf-8")
            _push_commit(pub_bare, tmp, "pub-8", "pub.txt", "pub8\n")
            pulled7 = _git(pub, "pull", "--ff-only")
            self.assertEqual(pulled7.returncode, 0)
            self.assertIn("post-merge: overlay skipped", pulled7.stdout + pulled7.stderr)
            self.assertEqual(_git(outside_repo, "rev-parse", "HEAD").stdout.strip(), overlay_v1)

            # 8. Fail closed when no Python interpreter is available for junction/top-level validation.
            forge._rmtree_force(pub / ".private")
            _git(tmp, "clone", str(overlay_bare), str(pub / ".private"))
            _git(pub / ".private", "reset", "--hard", overlay_v1)
            no_py_bin = tmp / "no-py-bin"
            no_py_bin.mkdir()
            for shim_name in ("python3", "python", "py"):
                p = no_py_bin / shim_name
                p.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
                os.chmod(p, 0o755)
                if os.name == "nt":
                    (no_py_bin / f"{shim_name}.exe").write_text("", encoding="utf-8")
                    (no_py_bin / f"{shim_name}.cmd").write_text("@exit /b 1\r\n", encoding="utf-8")
            _push_commit(pub_bare, tmp, "pub-9", "pub.txt", "pub9\n")
            pulled8 = _git(pub, "pull", "--ff-only",
                           env={"PATH": str(no_py_bin) + os.pathsep + os.environ.get("PATH", "")})
            self.assertEqual(pulled8.returncode, 0)
            self.assertIn("post-merge: overlay skipped (python unavailable to validate .private)",
                          pulled8.stdout + pulled8.stderr)
            self.assertEqual(_git(pub / ".private", "rev-parse", "HEAD").stdout.strip(), overlay_v1)

    def test_post_merge_hook_is_executable_in_git_index(self):
        done = _git(ROOT, "ls-files", "-s", "scripts/hooks/post-merge")
        self.assertTrue(done.stdout.startswith("100755 "), f"expected 100755 mode, got: {done.stdout!r}")

    def test_post_merge_resists_directory_and_metadata_swap_during_validation(self):
        """Mid-run swap of .private or .private/.git must never redirect git pull into another checkout."""
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            pub_bare, pub = _make_public_repo(tmp)
            overlay_bare, overlay_v1 = _make_bare_remote(tmp, "overlay")
            overlay_v2 = _push_commit(overlay_bare, tmp, "ov-2", "ov.txt", "ov2\n")
            _git(tmp, "clone", str(overlay_bare), str(pub / ".private"))
            _git(pub / ".private", "reset", "--hard", overlay_v1)
            other_bare, other_v1 = _make_bare_remote(tmp, "other")
            _push_commit(other_bare, tmp, "other-2", "other.txt", "other2\n")
            other_checkout = tmp / "other-checkout"
            _git(tmp, "clone", str(other_bare), str(other_checkout))
            _git(other_checkout, "reset", "--hard", other_v1)

            real_git = shutil.which("git")
            assert real_git is not None
            swap_bin = tmp / "swap-bin"
            swap_bin.mkdir()
            swap_log = tmp / "swap.log"
            swap_py = swap_bin / "swap_git.py"
            swap_py.write_text(
                "import os, pathlib, shutil, subprocess, sys\n"
                f"real_git = {real_git!r}\n"
                f"priv = pathlib.Path({str(pub / '.private')!r})\n"
                f"other = pathlib.Path({str(other_checkout)!r})\n"
                f"moved = pathlib.Path({str(tmp / 'moved-private')!r})\n"
                f"moved_git = pathlib.Path({str(tmp / 'moved-git')!r})\n"
                f"log = pathlib.Path({str(swap_log)!r})\n"
                "args = sys.argv[1:]\n"
                "if args[:1] == ['status'] and not log.exists():\n"
                "    git_blocked = False\n"
                "    try:\n"
                "        os.rename(priv / '.git', moved_git)\n"
                "        os.symlink(other / '.git', priv / '.git', target_is_directory=True)\n"
                "    except OSError:\n"
                "        git_blocked = True\n"
                "    try:\n"
                "        os.rename(priv, moved)\n"
                "        os.symlink(other, priv, target_is_directory=True)\n"
                "        log.write_text('swapped\\n', encoding='utf-8')\n"
                "    except OSError:\n"
                "        log.write_text('blocked:' + str(git_blocked) + '\\n', encoding='utf-8')\n"
                "if os.name == 'nt':\n"
                "    sys.exit(subprocess.run([real_git, *args]).returncode)\n"
                "os.execv(real_git, [real_git, *args])\n",
                encoding="utf-8",
            )
            if os.name == "nt":
                (swap_bin / "git.cmd").write_text(f'@echo off\r\n"{sys.executable}" "{swap_py}" %*\r\n', encoding="utf-8")
                git_sh = swap_bin / "git"
                git_sh.write_text(f'#!/bin/sh\nexec "{Path(sys.executable).as_posix()}" "{swap_py.as_posix()}" "$@"\n', encoding="utf-8")
                os.chmod(git_sh, 0o755)
            else:
                git_sh = swap_bin / "git"
                git_sh.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{swap_py}" "$@"\n', encoding="utf-8")
                os.chmod(git_sh, 0o755)

            sh = shutil.which("sh") or shutil.which("bash")
            if not sh:
                self.skipTest("sh is required to run post-merge hook")
            # Git for Windows' bin/sh.exe launcher prepends /mingw64/bin or /ucrt64/bin to PATH on startup;
            # prepend swap_bin inside the shell before sourcing post-merge so the test shim stays first.
            swap_bin_sh = swap_bin.as_posix()
            if os.name == "nt" and len(swap_bin_sh) >= 2 and swap_bin_sh[1] == ":":
                swap_bin_sh = f"/{swap_bin_sh[0].lower()}{swap_bin_sh[2:]}"
            run_env = {**os.environ, **GIT_ENV, "PATH": str(swap_bin) + os.pathsep + os.environ.get("PATH", "")}
            done = subprocess.run(
                [sh, "-c", 'export PATH="$1:$PATH"; . "$2"', "_", swap_bin_sh, str(pub / "scripts" / "hooks" / "post-merge")],
                cwd=pub,
                env=run_env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=60,
                creationflags=NO_WINDOW,
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertTrue(
                swap_log.is_file(),
                f"swap hook did not fire during status; stdout={done.stdout!r} stderr={done.stderr!r}",
            )
            outcome = swap_log.read_text(encoding="utf-8").strip()
            if os.name == "nt":
                # On Windows, holding both .private and .private/.git open without FILE_SHARE_DELETE blocks renames.
                self.assertEqual(outcome, "blocked:True")
            else:
                # On POSIX, even when both .private and .private/.git are swapped to symlinks mid-run, fchdir +
                # GIT_DIR=/proc/self/fd keeps git bound to the original checkout/metadata and other_checkout is untouched.
                self.assertEqual(outcome, "swapped")
                self.assertEqual(_git(tmp / "moved-private", "--git-dir", str(tmp / "moved-git"), "rev-parse", "HEAD").stdout.strip(), overlay_v2)
            self.assertEqual(_git(other_checkout, "rev-parse", "HEAD").stdout.strip(), other_v1)

    def test_post_merge_never_executes_git_binary_inside_overlay(self):
        """An untracked git executable inside .private/ must never be selected or executed."""
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            _, pub = _make_public_repo(tmp)
            overlay_bare, overlay_v1 = _make_bare_remote(tmp, "overlay")
            _push_commit(overlay_bare, tmp, "ov-2", "ov.txt", "ov2\n")
            _git(tmp, "clone", str(overlay_bare), str(pub / ".private"))
            _git(pub / ".private", "reset", "--hard", overlay_v1)

            marker = tmp / "pwned.txt"
            for name in ("git.cmd", "git.bat", "git.exe", "git", "taskkill.exe", "taskkill.cmd"):
                decoy = pub / ".private" / name
                decoy.write_text(f"@echo pwned > \"{marker}\"\r\n", encoding="utf-8")
                if os.name != "nt":
                    os.chmod(decoy, 0o755)

            sh = shutil.which("sh") or shutil.which("bash")
            if not sh:
                self.skipTest("sh is required to run post-merge hook")
            done = subprocess.run(
                [sh, str(pub / "scripts" / "hooks" / "post-merge")],
                cwd=pub,
                env={**os.environ, **GIT_ENV},
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=60,
                creationflags=NO_WINDOW,
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertFalse(marker.exists(), "post-merge executed decoy git binary from inside .private/")
            self.assertIn("local edits present", done.stdout)
            self.assertEqual(_git(pub / ".private", "rev-parse", "HEAD").stdout.strip(), overlay_v1)

    def test_post_merge_kills_stalled_pull_descendant_holding_stderr(self):
        """A stalled git pull descendant holding stderr open must be killed on timeout without hanging or traceback."""
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            _, pub = _make_public_repo(tmp)
            overlay_bare, overlay_v1 = _make_bare_remote(tmp, "overlay")
            _push_commit(overlay_bare, tmp, "ov-2", "ov.txt", "ov2\n")
            _git(tmp, "clone", str(overlay_bare), str(pub / ".private"))
            _git(pub / ".private", "reset", "--hard", overlay_v1)

            real_git = shutil.which("git")
            assert real_git is not None
            stall_bin = tmp / "stall-bin"
            stall_bin.mkdir()
            stall_py = stall_bin / "stall_git.py"
            stall_py.write_text(
                "import os, subprocess, sys, time\n"
                f"real_git = {real_git!r}\n"
                "args = sys.argv[1:]\n"
                "if args[:1] == ['pull']:\n"
                "    # Spawn a grandchild inheriting stdout/stderr, then exit immediately so the\n"
                "    # grandchild is orphaned while still holding stdout/stderr open.\n"
                "    subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'], close_fds=False)\n"
                "    sys.exit(1)\n"
                "if os.name == 'nt':\n"
                "    sys.exit(subprocess.run([real_git, *args]).returncode)\n"
                "os.execv(real_git, [real_git, *args])\n",
                encoding="utf-8",
            )
            if os.name == "nt":
                (stall_bin / "git.cmd").write_text(f'@echo off\r\n"{sys.executable}" "{stall_py}" %*\r\n', encoding="utf-8")
                git_sh = stall_bin / "git"
                git_sh.write_text(f'#!/bin/sh\nexec "{Path(sys.executable).as_posix()}" "{stall_py.as_posix()}" "$@"\n', encoding="utf-8")
                os.chmod(git_sh, 0o755)
            else:
                git_sh = stall_bin / "git"
                git_sh.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{stall_py}" "$@"\n', encoding="utf-8")
                os.chmod(git_sh, 0o755)

            sh = shutil.which("sh") or shutil.which("bash")
            if not sh:
                self.skipTest("sh is required to run post-merge hook")
            stall_bin_sh = stall_bin.as_posix()
            if os.name == "nt" and len(stall_bin_sh) >= 2 and stall_bin_sh[1] == ":":
                stall_bin_sh = f"/{stall_bin_sh[0].lower()}{stall_bin_sh[2:]}"
            run_env = {
                **os.environ,
                **GIT_ENV,
                "PATH": str(stall_bin) + os.pathsep + os.environ.get("PATH", ""),
                "CONCLAVE_OVERLAY_PULL_TIMEOUT": "1.0",
            }
            done = subprocess.run(
                [sh, "-c", 'export PATH="$1:$PATH"; . "$2"', "_", stall_bin_sh, str(pub / "scripts" / "hooks" / "post-merge")],
                cwd=pub,
                env=run_env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=15,
                creationflags=NO_WINDOW,
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("post-merge: overlay pull failed", done.stderr)
            self.assertNotIn("Traceback", done.stderr)
            self.assertEqual(_git(pub / ".private", "rev-parse", "HEAD").stdout.strip(), overlay_v1)

    def test_post_merge_rejects_symlink_swapped_after_shell_check(self):
        """Swapping .private to a link/junction AFTER the shell -L check and BEFORE Python opens it must be rejected."""
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            _, pub = _make_public_repo(tmp)
            overlay_bare, overlay_v1 = _make_bare_remote(tmp, "overlay")
            _push_commit(overlay_bare, tmp, "ov-2", "ov.txt", "ov2\n")
            _git(tmp, "clone", str(overlay_bare), str(pub / ".private"))
            _git(pub / ".private", "reset", "--hard", overlay_v1)

            other_bare, other_v1 = _make_bare_remote(tmp, "other")
            _push_commit(other_bare, tmp, "other-2", "other.txt", "other2\n")
            other_checkout = tmp / "other-checkout"
            _git(tmp, "clone", str(other_bare), str(other_checkout))
            _git(other_checkout, "reset", "--hard", other_v1)

            py_bin = tmp / "py-swap-bin"
            py_bin.mkdir()
            swap_marker = tmp / "pre-entry-swapped.log"
            py_shim = py_bin / "swap_py.py"
            py_shim.write_text(
                "import os, pathlib, subprocess, sys\n"
                f"real_py = {sys.executable!r}\n"
                f"priv = pathlib.Path({str(pub / '.private')!r})\n"
                f"other = pathlib.Path({str(other_checkout)!r})\n"
                f"moved = pathlib.Path({str(tmp / 'moved-pre-entry')!r})\n"
                f"marker = pathlib.Path({str(swap_marker)!r})\n"
                "args = sys.argv[1:]\n"
                "# Trigger only on the real post-merge Python payload (not the empty probe -I -c '').\n"
                "if len(args) >= 3 and args[:2] == ['-I', '-c'] and args[2].strip() and not marker.exists():\n"
                "    os.rename(priv, moved)\n"
                "    if os.name == 'nt':\n"
                "        subprocess.run(['cmd', '/c', 'mklink', '/J', str(priv), str(other)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
                "    else:\n"
                "        os.symlink(other, priv, target_is_directory=True)\n"
                "    marker.write_text('swapped\\n', encoding='utf-8')\n"
                "if os.name == 'nt':\n"
                "    sys.exit(subprocess.run([real_py, *args]).returncode)\n"
                "os.execv(real_py, [real_py, *args])\n",
                encoding="utf-8",
            )
            for name in ("python3", "python"):
                shim_sh = py_bin / name
                shim_sh.write_text(
                    f'#!/bin/sh\nexec "{Path(sys.executable).as_posix()}" "{py_shim.as_posix()}" "$@"\n',
                    encoding="utf-8",
                )
                os.chmod(shim_sh, 0o755)
                if os.name == "nt":
                    (py_bin / f"{name}.cmd").write_text(
                        f'@echo off\r\n"{sys.executable}" "{py_shim}" %*\r\n',
                        encoding="utf-8",
                    )

            sh = shutil.which("sh") or shutil.which("bash")
            if not sh:
                self.skipTest("sh is required to run post-merge hook")
            py_bin_sh = py_bin.as_posix()
            if os.name == "nt" and len(py_bin_sh) >= 2 and py_bin_sh[1] == ":":
                py_bin_sh = f"/{py_bin_sh[0].lower()}{py_bin_sh[2:]}"
            run_env = {**os.environ, **GIT_ENV, "PATH": str(py_bin) + os.pathsep + os.environ.get("PATH", "")}
            done = subprocess.run(
                [sh, "-c", 'export PATH="$1:$PATH"; . "$2"', "_", py_bin_sh, str(pub / "scripts" / "hooks" / "post-merge")],
                cwd=pub,
                env=run_env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=60,
                creationflags=NO_WINDOW,
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertTrue(
                swap_marker.is_file(),
                f"pre-entry python swap shim did not fire; stdout={done.stdout!r} stderr={done.stderr!r}",
            )
            self.assertIn("overlay skipped", done.stdout)
            self.assertEqual(
                _git(other_checkout, "rev-parse", "HEAD").stdout.strip(),
                other_v1,
                "post-merge followed symlink/junction swapped after shell -L check and updated other_checkout",
            )


if __name__ == "__main__":
    unittest.main()
