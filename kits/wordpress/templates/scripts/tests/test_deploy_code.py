"""Tests for kits/wordpress/templates/scripts/deploy-code.py using a stateful fake remote filesystem. No network, no vault."""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS_DIR / "lib"))
import site_ssh
import wp_site

_SPEC = importlib.util.spec_from_file_location("deploy_code", SCRIPTS_DIR / "deploy-code.py")
assert _SPEC and _SPEC.loader
deploy_code = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(deploy_code)

ITEM = "abcdefghijklmnopqrstuvwxyz"


def _write_pin(root: Path, **overrides) -> Path:
    pin = {
        "host": "wpcom",
        "site_id": 100000001,
        "url": "https://example.wpcomstaging.com",
        "environment": "production",
        "ssh": {
            "item": ITEM,
            "ssh_host": "ssh.wp.com",
            "sftp_host": "sftp.wp.com",
            "port": "22",
            "username": "example.wordpress.com",
            "wp_path": "/srv/htdocs",
        },
    }
    for k, v in overrides.items():
        if k in pin["ssh"]:
            pin["ssh"][k] = v
        else:
            pin[k] = v
    p = root / ".conclave" / "wordpress-site.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(pin), encoding="utf-8")
    return p


class StatefulFakeRemote:
    """In-process stateful remote filesystem backing mocked `site_ssh.run` and `site_ssh.wp` calls.
    Distinguishes private `$HOME/.conclave-deploy` staging/locks/backups from `/srv/htdocs/wp-content/...` live paths."""

    def __init__(self, base: Path):
        self.base = base
        self.home_virt = "/srv/home"
        self.wp_virt = "/srv/htdocs"
        self.home_fs = base / "remote_home"
        self.wp_fs = base / "remote_wp"
        for sub in ("themes", "plugins", "mu-plugins"):
            (self.wp_fs / "wp-content" / sub).mkdir(parents=True, exist_ok=True)
        self.home_fs.mkdir(parents=True, exist_ok=True)
        self.multisite = False
        self.relocated: dict[str, str] = {}
        self.corrupt_live_after_publish: dict[str, bytes] = {}
        self.delete_live_after_publish: list[str] = []
        self.malform_live_readback = False
        self.fail_publish = False
        self.fail_next_ssh_contains: str | None = None
        self.stage_paths_seen: list[str] = []

    def _map(self, virt: str) -> Path:
        virt = virt.replace("\\", "/")
        if virt == self.home_virt or virt.startswith(self.home_virt + "/"):
            rel = virt[len(self.home_virt):].lstrip("/")
            return self.home_fs / rel if rel else self.home_fs
        if virt == self.wp_virt or virt.startswith(self.wp_virt + "/"):
            rel = virt[len(self.wp_virt):].lstrip("/")
            return self.wp_fs / rel if rel else self.wp_fs
        raise AssertionError(f"unexpected remote path: {virt}")

    def wp(self, arguments, *, input=None, timeout=600, pin=None):
        layout = {
            "multisite": self.multisite,
            "wp_content": f"{self.wp_virt}/wp-content",
            "plugin": self.relocated.get("plugin", f"{self.wp_virt}/wp-content/plugins"),
            "mu-plugin": self.relocated.get("mu-plugin", f"{self.wp_virt}/wp-content/mu-plugins"),
            "theme": self.relocated.get("theme", f"{self.wp_virt}/wp-content/themes"),
        }
        return subprocess.CompletedProcess(arguments, 0, "CONCLAVE_DEPLOY_LAYOUT:" + json.dumps(layout) + "\n", "")

    def run(self, kind, arguments=(), *, input=None, timeout=90, pin=None):
        assert kind == "ssh", f"unexpected transport {kind}"
        cmd = arguments[0]
        if self.fail_next_ssh_contains and self.fail_next_ssh_contains in cmd:
            self.fail_next_ssh_contains = None
            return subprocess.CompletedProcess(arguments, 1, "", "simulated ssh failure")

        # 1. Resolve remote wp root
        if cmd == f"cd {self.wp_virt} && pwd -P":
            return subprocess.CompletedProcess(arguments, 0, self.wp_virt + "\n", "")

        # 2. Resolve remote $HOME
        if cmd == 'printf "%s\\n" "$HOME"':
            return subprocess.CompletedProcess(arguments, 0, self.home_virt + "\n", "")

        # 3. Acquire lock
        m_lock = re.search(r"mkdir -p (\S+) && chmod 0700 \S+ && mkdir (\S+) && echo LOCKED", cmd)
        if m_lock:
            root_p = self._map(shlex.split(m_lock.group(1))[0])
            lock_p = self._map(shlex.split(m_lock.group(2))[0])
            root_p.mkdir(parents=True, exist_ok=True)
            if lock_p.exists():
                return subprocess.CompletedProcess(arguments, 1, "", "mkdir: File exists")
            lock_p.mkdir()
            return subprocess.CompletedProcess(arguments, 0, "LOCKED\n", "")

        # 4. Release lock
        m_rmdir = re.fullmatch(r"rmdir (\S+)", cmd)
        if m_rmdir:
            lock_p = self._map(shlex.split(m_rmdir.group(1))[0])
            if lock_p.is_dir():
                lock_p.rmdir()
                return subprocess.CompletedProcess(arguments, 0, "", "")
            return subprocess.CompletedProcess(arguments, 1, "", "rmdir failed")

        # 5. Precheck
        if "echo ERR:parent" in cmd and "echo ERR:symlink" in cmd:
            tokens = shlex.split(cmd)
            parent_v = tokens[tokens.index("-L") + 1]
            live_v = tokens[tokens.index("-L", tokens.index("-L") + 1) + 1]
            parent_p = self._map(parent_v)
            live_p = self._map(live_v)
            if not parent_p.is_dir():
                return subprocess.CompletedProcess(arguments, 0, "ERR:parent\n", "")
            if live_p.is_symlink():
                return subprocess.CompletedProcess(arguments, 0, "ERR:symlink\n", "")
            return subprocess.CompletedProcess(arguments, 0, "OK\n", "")

        # 6. Create staging dir
        m_stage = re.fullmatch(r"umask 077 && mkdir -p (\S+) && echo READY", cmd)
        if m_stage:
            sv = shlex.split(m_stage.group(1))[0]
            self.stage_paths_seen.append(sv)
            self._map(sv).mkdir(parents=True, exist_ok=True)
            return subprocess.CompletedProcess(arguments, 0, "READY\n", "")

        # 7. Upload file via base64 -d
        m_up = re.search(r"mkdir -p (\S+) && base64 -d > (\S+) && echo UPLOADED", cmd)
        if m_up:
            dest_v = shlex.split(m_up.group(2))[0]
            self.stage_paths_seen.append(dest_v)
            dest_p = self._map(dest_v)
            dest_p.parent.mkdir(parents=True, exist_ok=True)
            dest_p.write_bytes(base64.b64decode(input or ""))
            return subprocess.CompletedProcess(arguments, 0, "UPLOADED\n", "")

        # 8. Hash single file
        if "printf 'HASH:%s\\n'" in cmd:
            target_v = shlex.split(cmd)[3]
            if self.malform_live_readback and target_v.startswith(self.wp_virt):
                return subprocess.CompletedProcess(arguments, 0, "HASH:not-a-valid-sha\n", "")
            target_p = self._map(target_v)
            if not target_p.is_file():
                return subprocess.CompletedProcess(arguments, 0, "ERR:missing\n", "")
            digest = hashlib.sha256(target_p.read_bytes()).hexdigest()
            return subprocess.CompletedProcess(arguments, 0, f"HASH:{digest}\n", "")

        # 9. Hash directory tree
        if "printf 'FILE:%s:%s\\n'" in cmd:
            target_v = shlex.split(cmd)[3]
            if self.malform_live_readback and target_v.startswith(self.wp_virt):
                return subprocess.CompletedProcess(arguments, 0, "FILE:bad-hash:index.php\nDONE\n", "")
            target_p = self._map(target_v)
            if not target_p.is_dir():
                return subprocess.CompletedProcess(arguments, 0, "ERR:missing\n", "")
            lines = []
            for p in sorted(target_p.rglob("*")):
                if p.is_file():
                    rel = p.relative_to(target_p).as_posix()
                    h = hashlib.sha256(p.read_bytes()).hexdigest()
                    lines.append(f"FILE:{h}:{rel}")
            lines.append("DONE")
            return subprocess.CompletedProcess(arguments, 0, "\n".join(lines) + "\n", "")

        # 10. Atomic swap publish
        if "echo BACKED_UP" in cmd and "echo PUBLISHED" in cmd:
            m_mv = re.search(r"mv (\S+) (\S+) && echo BACKED_UP.*?if mv (\S+) (\S+);", cmd)
            assert m_mv, cmd
            live_v = shlex.split(m_mv.group(1))[0]
            backup_v = shlex.split(m_mv.group(2))[0]
            stage_v = shlex.split(m_mv.group(3))[0]
            live_p = self._map(live_v)
            backup_p = self._map(backup_v)
            stage_p = self._map(stage_v)
            out_lines = []
            if live_p.exists():
                shutil.move(str(live_p), str(backup_p))
                out_lines.append("BACKED_UP")
            if self.fail_publish:
                if backup_p.exists():
                    shutil.move(str(backup_p), str(live_p))
                    out_lines.append("RESTORED")
                out_lines.append("ERR:publish")
                return subprocess.CompletedProcess(arguments, 1, "\n".join(out_lines) + "\n", "")
            shutil.move(str(stage_p), str(live_p))
            out_lines.append("PUBLISHED")
            # Optional post-publish live-only corruption/deletion for independent read-back testing
            for rel, bad_bytes in self.corrupt_live_after_publish.items():
                if live_p.is_file():
                    live_p.write_bytes(bad_bytes)
                else:
                    (live_p / rel).write_bytes(bad_bytes)
            for rel in self.delete_live_after_publish:
                p = live_p if live_p.is_file() else (live_p / rel)
                if p.exists():
                    p.unlink()
            return subprocess.CompletedProcess(arguments, 0, "\n".join(out_lines) + "\n", "")

        # 11. Rollback
        if "echo ROLLED_BACK" in cmd:
            m_rb = re.search(r"mv (\S+) (\S+); fi && mv (\S+) (\S+) && rm -rf (\S+)", cmd)
            if m_rb:
                live_p = self._map(shlex.split(m_rb.group(1))[0])
                failed_p = self._map(shlex.split(m_rb.group(2))[0])
                backup_p = self._map(shlex.split(m_rb.group(3))[0])
                if live_p.exists():
                    shutil.move(str(live_p), str(failed_p))
                shutil.move(str(backup_p), str(live_p))
                if failed_p.is_dir():
                    shutil.rmtree(failed_p)
                elif failed_p.exists():
                    failed_p.unlink()
                return subprocess.CompletedProcess(arguments, 0, "ROLLED_BACK\n", "")
            m_rm = re.search(r"rm -rf (\S+) && echo ROLLED_BACK", cmd)
            assert m_rm, cmd
            live_p = self._map(shlex.split(m_rm.group(1))[0])
            if live_p.is_dir():
                shutil.rmtree(live_p)
            elif live_p.exists():
                live_p.unlink()
            return subprocess.CompletedProcess(arguments, 0, "ROLLED_BACK\n", "")

        # 12. Cleanup rm -rf
        m_rmrf = re.fullmatch(r"rm -rf (\S+)", cmd)
        if m_rmrf:
            p = self._map(shlex.split(m_rmrf.group(1))[0])
            if p.is_dir():
                shutil.rmtree(p)
            elif p.exists():
                p.unlink()
            return subprocess.CompletedProcess(arguments, 0, "", "")

        raise AssertionError(f"unhandled fake ssh command: {cmd}")


class DeployCodeTests(unittest.TestCase):
    def _make_plugin(self, root: Path, files: dict[str, bytes]) -> Path:
        src = root / "src" / "my-plugin"
        if src.exists():
            shutil.rmtree(src)
        for rel, content in files.items():
            p = src / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(content)
        return src

    def test_dry_run_and_precondition_refusals_never_touch_vault_or_ssh(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_pin(root)
            self._make_plugin(root, {"my-plugin.php": b"<?php // v1\n", "inc/a.php": b"<?php // a\n"})

            boom = AssertionError("must not touch vault or transport")
            with (
                mock.patch.object(site_ssh, "run", side_effect=boom),
                mock.patch.object(site_ssh, "wp", side_effect=boom),
                mock.patch.object(wp_site, "vault_fields", side_effect=boom),
            ):
                # 1. --dry-run and --dry-run --yes work offline on any OS
                for extra in (["--dry-run"], ["--dry-run", "--yes"]):
                    out, err = io.StringIO(), io.StringIO()
                    rc = deploy_code.main(
                        ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", *extra],
                        root=root, out=out, err=err,
                    )
                    self.assertEqual(rc, 0, err.getvalue())
                    self.assertIn("https://example.wpcomstaging.com", out.getvalue())
                    self.assertIn("wp-content/plugins/my-plugin", out.getvalue())
                    self.assertIn("my-plugin.php", out.getvalue())
                    self.assertIn("inc/a.php", out.getvalue())

                # 2. Missing --yes refused (exit 2)
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin"],
                    root=root, out=out, err=err,
                )
                self.assertEqual(rc, 2)
                self.assertIn("--yes", err.getvalue())

                # 3. Native Windows live write refused (exit 2)
                with mock.patch.object(deploy_code, "native_windows", return_value=True):
                    out, err = io.StringIO(), io.StringIO()
                    rc = deploy_code.main(
                        ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                        root=root, out=out, err=err,
                    )
                    self.assertEqual(rc, 2)
                    self.assertIn("WSL or Linux", err.getvalue())

                # 4. Unsafe slugs and traversal source refused (exit 2)
                for bad_slug in ("../evil", "a/b", ".hidden", "bad slug"):
                    out, err = io.StringIO(), io.StringIO()
                    rc = deploy_code.main(
                        ["--kind", "plugin", "--slug", bad_slug, "--source", "src/my-plugin", "--dry-run"],
                        root=root, out=out, err=err,
                    )
                    self.assertEqual(rc, 2, bad_slug)

                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "../outside", "--dry-run"],
                    root=root, out=out, err=err,
                )
                self.assertEqual(rc, 2)

                # 5. MU-plugin directory rejected (must be single .php file) and non-.php slug rejected
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "mu-plugin", "--slug", "my-mu.php", "--source", "src/my-plugin", "--dry-run"],
                    root=root, out=out, err=err,
                )
                self.assertEqual(rc, 2)
                self.assertIn("single .php file", err.getvalue())

                # 6. Simple site (ssh_host null) and malformed pin refused (exit 2)
                _write_pin(root, ssh_host=None)
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--dry-run"],
                    root=root, out=out, err=err,
                )
                self.assertEqual(rc, 2)
                self.assertIn("SSH", err.getvalue())

                (root / ".conclave" / "wordpress-site.json").write_text("{broken", encoding="utf-8")
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--dry-run"],
                    root=root, out=out, err=err,
                )
                self.assertEqual(rc, 2)

    def test_local_symlinks_and_windows_junctions_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            _write_pin(root)
            outside = Path(tmp) / "outside"
            outside.mkdir()
            (outside / "secret.php").write_bytes(b"<?php // secret\n")

            # Source directory containing a Windows junction or POSIX symlink
            src = self._make_plugin(root, {"my-plugin.php": b"<?php // ok\n"})
            linked_sub = src / "linked-dir"
            if os.name == "nt":
                subprocess.run(
                    ["cmd", "/c", "mklink", "/J", str(linked_sub), str(outside)],
                    check=True, capture_output=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            else:
                os.symlink(outside, linked_sub)
            out, err = io.StringIO(), io.StringIO()
            rc = deploy_code.main(
                ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--dry-run"],
                root=root, out=out, err=err,
            )
            self.assertEqual(rc, 2)
            self.assertIn("link or junction", err.getvalue())
            if os.name == "nt":
                os.rmdir(linked_sub)
            else:
                linked_sub.unlink()

            # Source-root link / junction
            link_root = root / "src" / "linked-root"
            if os.name == "nt":
                subprocess.run(
                    ["cmd", "/c", "mklink", "/J", str(link_root), str(src)],
                    check=True, capture_output=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            else:
                os.symlink(src, link_root)
            out, err = io.StringIO(), io.StringIO()
            rc = deploy_code.main(
                ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/linked-root", "--dry-run"],
                root=root, out=out, err=err,
            )
            self.assertEqual(rc, 2)
            self.assertIn("link or junction", err.getvalue())
            if os.name == "nt":
                os.rmdir(link_root)
            else:
                link_root.unlink()

            # File symlink (POSIX)
            if os.name != "nt":
                os.symlink(outside / "secret.php", src / "link.php")
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--dry-run"],
                    root=root, out=out, err=err,
                )
                self.assertEqual(rc, 2)
                self.assertIn("link or junction", err.getvalue())

    def test_stateful_deploy_update_removed_file_rollback_lock_and_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            _write_pin(root)
            fake = StatefulFakeRemote(Path(tmp) / "remote")

            with (
                mock.patch.object(deploy_code, "native_windows", return_value=False),
                mock.patch.object(site_ssh, "run", side_effect=fake.run),
                mock.patch.object(site_ssh, "wp", side_effect=fake.wp),
            ):
                # 1. Initial plugin deploy v1 (2 files)
                self._make_plugin(root, {"my-plugin.php": b"<?php // v1\n", "old.php": b"<?php // remove me\n"})
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                self.assertEqual(rc, 0, err.getvalue())
                self.assertIn("read-back verified", out.getvalue())
                live_dir = fake.wp_fs / "wp-content" / "plugins" / "my-plugin"
                self.assertEqual((live_dir / "my-plugin.php").read_bytes(), b"<?php // v1\n")
                self.assertEqual((live_dir / "old.php").read_bytes(), b"<?php // remove me\n")
                # Staging stayed strictly under remote $HOME/.conclave-deploy, never inside wp-content
                self.assertTrue(fake.stage_paths_seen)
                for sp in fake.stage_paths_seen:
                    self.assertTrue(sp.startswith("/srv/home/.conclave-deploy/"), sp)

                # 2. Update v2 removing old.php -> old.php must be gone from live!
                self._make_plugin(root, {"my-plugin.php": b"<?php // v2\n", "new.php": b"<?php // new\n"})
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                self.assertEqual(rc, 0, err.getvalue())
                self.assertEqual((live_dir / "my-plugin.php").read_bytes(), b"<?php // v2\n")
                self.assertEqual((live_dir / "new.php").read_bytes(), b"<?php // new\n")
                self.assertFalse((live_dir / "old.php").exists())

                # 3. Corrupt ONLY the published live copy after staging -> independent read-back fails AND rolls back to v2!
                self._make_plugin(root, {"my-plugin.php": b"<?php // v3\n"})
                fake.corrupt_live_after_publish = {"my-plugin.php": b"<?php // CORRUPTED\n"}
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                fake.corrupt_live_after_publish = {}
                self.assertEqual(rc, 1)
                self.assertIn("read-back hash verification failed", err.getvalue())
                # Live tree rolled back cleanly to v2!
                self.assertEqual((live_dir / "my-plugin.php").read_bytes(), b"<?php // v2\n")
                self.assertEqual((live_dir / "new.php").read_bytes(), b"<?php // new\n")

                # 4. Missing file on live read-back -> fails and rolls back to v2
                fake.delete_live_after_publish = ["my-plugin.php"]
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                fake.delete_live_after_publish = []
                self.assertEqual(rc, 1)
                self.assertEqual((live_dir / "my-plugin.php").read_bytes(), b"<?php // v2\n")

                # 5. Malformed digest output on live read-back -> fails and rolls back to v2
                fake.malform_live_readback = True
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                fake.malform_live_readback = False
                self.assertEqual(rc, 1)
                self.assertIn("malformed digest", err.getvalue())
                self.assertEqual((live_dir / "my-plugin.php").read_bytes(), b"<?php // v2\n")

                # 6. Failed publish -> fails and preserves v2 live
                fake.fail_publish = True
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                fake.fail_publish = False
                self.assertEqual(rc, 1)
                self.assertEqual((live_dir / "my-plugin.php").read_bytes(), b"<?php // v2\n")

                # 7. Overlapping lock held -> refuses without touching live
                lock_dir = fake.home_fs / ".conclave-deploy" / "lock-plugin-my-plugin.d"
                lock_dir.mkdir(parents=True, exist_ok=True)
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                lock_dir.rmdir()
                self.assertEqual(rc, 1)
                self.assertIn("already in progress", err.getvalue())
                self.assertEqual((live_dir / "my-plugin.php").read_bytes(), b"<?php // v2\n")

                # 8. Relocated WP_PLUGIN_DIR and multisite refused before any write
                fake.relocated["plugin"] = "/srv/custom-plugins"
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                fake.relocated.clear()
                self.assertEqual(rc, 1)
                self.assertIn("does not match", err.getvalue())

                fake.multisite = True
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                fake.multisite = False
                self.assertEqual(rc, 1)
                self.assertIn("multisite", err.getvalue())

                # 9. Theme deploy (requires style.css) and single-file MU-plugin deploy
                theme_dir = root / "src" / "my-theme"
                theme_dir.mkdir(parents=True)
                (theme_dir / "style.css").write_bytes(b"/* Theme Name: Demo */\n")
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "theme", "--slug", "my-theme", "--source", "src/my-theme", "--yes"],
                    root=root, out=out, err=err,
                )
                self.assertEqual(rc, 0, err.getvalue())
                self.assertEqual(
                    (fake.wp_fs / "wp-content" / "themes" / "my-theme" / "style.css").read_bytes(),
                    b"/* Theme Name: Demo */\n",
                )

                mu_file = root / "src" / "custom-mu.php"
                mu_file.write_bytes(b"<?php // mu v1\n")
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "mu-plugin", "--slug", "custom-mu.php", "--source", "src/custom-mu.php", "--yes"],
                    root=root, out=out, err=err,
                )
                self.assertEqual(rc, 0, err.getvalue())
                self.assertEqual(
                    (fake.wp_fs / "wp-content" / "mu-plugins" / "custom-mu.php").read_bytes(),
                    b"<?php // mu v1\n",
                )


if __name__ == "__main__":
    unittest.main()
