"""Tests for kits/wordpress/templates/scripts/deploy-code.py using a stateful fake remote filesystem
and (on POSIX) real bash execution of the emitted shell commands. No network, no vault."""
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
import stat
import subprocess
import sys
import tarfile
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
        self.uppercase_live_readback = False
        self.timeout_live_readback = False
        self.fail_publish = False
        self.drop_ack_after_publish = False
        self.interrupt_after_exchange_before_backup = False
        self.interrupt_before_exchange_partial_swap = False
        self.publisher_still_alive_on_probe = False
        self.fail_mu_backup_truncated = False
        self.fail_recovery_probe = False
        self.fail_lock_release = False
        self.fail_backup_cleanup = False
        self.stage_symlink = False
        self.noisy_precheck_error = False
        self.stage_paths_seen: list[str] = []
        self.upload_calls = 0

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
            "wp_content": self.relocated.get("wp_content", f"{self.wp_virt}/wp-content"),
            "plugin": self.relocated.get("plugin", f"{self.wp_virt}/wp-content/plugins"),
            "mu-plugin": self.relocated.get("mu-plugin", f"{self.wp_virt}/wp-content/mu-plugins"),
            "theme": self.relocated.get("theme", f"{self.wp_virt}/wp-content/themes"),
        }
        return subprocess.CompletedProcess(arguments, 0, "CONCLAVE_DEPLOY_LAYOUT:" + json.dumps(layout) + "\n", "")

    def run(self, kind, arguments=(), *, input=None, timeout=90, pin=None):
        assert kind == "ssh", f"unexpected transport {kind}"
        cmd = arguments[0]

        # 1. Resolve remote wp root
        if cmd == f"cd {self.wp_virt} && pwd -P":
            return subprocess.CompletedProcess(arguments, 0, self.wp_virt + "\n", "")

        # 2. Resolve remote $HOME
        if cmd == 'cd "$HOME" && pwd -P':
            return subprocess.CompletedProcess(arguments, 0, self.home_virt + "\n", "")

        # 3. Acquire lock
        m_lock = re.search(r"mkdir -p (\S+) && chmod 0700 \S+ && mkdir (\S+) && echo LOCKED", cmd)
        if m_lock:
            if self.stage_symlink:
                return subprocess.CompletedProcess(arguments, 1, "ERR:stage-symlink\n", "")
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
            if self.fail_lock_release:
                return subprocess.CompletedProcess(arguments, 1, "", "rmdir denied")
            lock_p = self._map(shlex.split(m_rmdir.group(1))[0])
            if lock_p.is_dir():
                lock_p.rmdir()
                return subprocess.CompletedProcess(arguments, 0, "", "")
            return subprocess.CompletedProcess(arguments, 1, "", "rmdir failed")

        # 5. Precheck
        if "echo ERR:wp-content" in cmd and "echo ERR:parent" in cmd:
            if self.noisy_precheck_error:
                return subprocess.CompletedProcess(arguments, 1, "SECRET_SERVER_BANNER_DO_NOT_ECHO\n", "")
            m_create = re.search(r"mkdir -m 0755 (\S+)", cmd)
            if m_create:
                self._map(shlex.split(m_create.group(1))[0]).mkdir(parents=True, exist_ok=True)
            tokens = shlex.split(cmd)
            l_indices = [i for i, t in enumerate(tokens) if t == "-L"]
            parent_p = self._map(tokens[l_indices[1] + 1])
            live_p = self._map(tokens[l_indices[2] + 1])
            if not parent_p.is_dir():
                return subprocess.CompletedProcess(arguments, 0, "ERR:parent\n", "")
            if live_p.is_symlink():
                return subprocess.CompletedProcess(arguments, 0, "ERR:symlink\n", "")
            if live_p.exists():
                st = os.lstat(live_p)
                return subprocess.CompletedProcess(
                    arguments, 0, f"OK:EXISTS:{st.st_dev}:{st.st_ino}:{stat.S_IMODE(st.st_mode):o}\n", ""
                )
            return subprocess.CompletedProcess(arguments, 0, "OK:NEW\n", "")

        # 6. Upload single file or tar stream in ONE SSH call
        if "echo UPLOADED" in cmd:
            self.upload_calls += 1
            m_tar = re.search(r"tar -xf - -C (\S+) && echo UPLOADED", cmd)
            if m_tar:
                stage_v = shlex.split(m_tar.group(1))[0]
                self.stage_paths_seen.append(stage_v)
                stage_p = self._map(stage_v)
                stage_p.mkdir(parents=True, exist_ok=True)
                raw_tar = base64.b64decode(input or "")
                with tarfile.open(fileobj=io.BytesIO(raw_tar), mode="r:") as tf:
                    for member in tf.getmembers():
                        dest = stage_p / member.name
                        if member.isdir():
                            dest.mkdir(parents=True, exist_ok=True)
                        else:
                            dest.parent.mkdir(parents=True, exist_ok=True)
                            fobj = tf.extractfile(member)
                            assert fobj is not None
                            dest.write_bytes(fobj.read())
                return subprocess.CompletedProcess(arguments, 0, "UPLOADED\n", "")
            m_single = re.search(r"base64 -d > (\S+) && chmod 0644", cmd)
            assert m_single, cmd
            stage_v = shlex.split(m_single.group(1))[0]
            self.stage_paths_seen.append(stage_v)
            dest_p = self._map(stage_v)
            dest_p.parent.mkdir(parents=True, exist_ok=True)
            dest_p.write_bytes(base64.b64decode(input or ""))
            return subprocess.CompletedProcess(arguments, 0, "UPLOADED\n", "")

        # 7. Hash single file
        if "printf 'HASH:%s\\n'" in cmd:
            target_v = shlex.split(cmd)[3]
            if self.timeout_live_readback and target_v.startswith(self.wp_virt):
                raise subprocess.TimeoutExpired(cmd, timeout)
            if self.malform_live_readback and target_v.startswith(self.wp_virt):
                return subprocess.CompletedProcess(arguments, 0, "HASH:not-a-valid-sha\n", "")
            target_p = self._map(target_v)
            if not target_p.is_file():
                return subprocess.CompletedProcess(arguments, 0, "ERR:missing\n", "")
            digest = hashlib.sha256(target_p.read_bytes()).hexdigest()
            if self.uppercase_live_readback and target_v.startswith(self.wp_virt):
                digest = digest.upper()
            return subprocess.CompletedProcess(arguments, 0, f"HASH:{digest}\n", "")

        # 8. Hash directory tree
        if "printf 'FILE:%s:%s\\n'" in cmd:
            target_v = shlex.split(cmd)[3]
            if self.timeout_live_readback and target_v.startswith(self.wp_virt):
                raise subprocess.TimeoutExpired(cmd, timeout)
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
                    if self.uppercase_live_readback and target_v.startswith(self.wp_virt):
                        h = h.upper()
                    lines.append(f"FILE:{h}:{rel}")
            lines.append("DONE")
            return subprocess.CompletedProcess(arguments, 0, "\n".join(lines) + "\n", "")

        # 9. Publish swap (direct private rename/renameat2 first, EXDEV sibling fallback)
        if "echo PUBLISHED" in cmd and "os.replace" in cmd:
            is_single = "renameat2" not in cmd
            if is_single:
                m_bk = re.search(r"cp -p ([^\s;]+) ([^\s;]+) && python3 -c .*? ([^\s;]+) ([^\s;]+); then", cmd, re.DOTALL)
                m_rep = re.search(r"fi; python3 -c .*? ([^\s;]+) ([^\s;]+); rc=\$\?;", cmd, re.DOTALL)
                assert m_bk and m_rep, cmd
                live_p = self._map(shlex.split(m_bk.group(1))[0])
                btmp_p = self._map(shlex.split(m_bk.group(2))[0])
                backup_p = self._map(shlex.split(m_bk.group(4))[0])
                stage_p = self._map(shlex.split(m_rep.group(1))[0])
                if self.fail_publish:
                    return subprocess.CompletedProcess(arguments, 1, "ERR:publish\n", "")
                if self.fail_mu_backup_truncated and live_p.exists():
                    # Simulate disk-full during cp -p into backup_tmp (never promoted to backup_path!)
                    btmp_p.write_bytes(b"<?php // TRUNCATED")
                    return subprocess.CompletedProcess(arguments, 1, "ERR:backup\n", "")
                out_lines = []
                if live_p.exists():
                    shutil.copy2(str(live_p), str(backup_p))
                    out_lines.append("BACKED_UP")
                    live_p.unlink()
                shutil.move(str(stage_p), str(live_p))
                if self.drop_ack_after_publish:
                    raise subprocess.TimeoutExpired(cmd, timeout)
                out_lines.append("PUBLISHED")
                return subprocess.CompletedProcess(arguments, 0, "\n".join(out_lines) + "\n", "")

            m_prep = re.search(r"mkdir -m 0700 ([^\s;]+) && tar -cf [^\s;]+ -C ([^\s;]+) \.", cmd)
            m_live = re.search(r"if \[ -e ([^\s;]+) \]; then", cmd)
            m_bk = re.search(r"if python3 -c .*? ([^\s;]+) ([^\s;]+); then\s+echo BACKED_UP; echo PUBLISHED;", cmd, re.DOTALL)
            assert m_prep and m_live and m_bk, cmd
            swap_p = self._map(shlex.split(m_prep.group(1))[0])
            stage_p = self._map(shlex.split(m_prep.group(2))[0])
            live_p = self._map(shlex.split(m_live.group(1))[0])
            backup_p = self._map(shlex.split(m_bk.group(2))[0])
            if self.fail_publish:
                return subprocess.CompletedProcess(arguments, 1, "ERR:publish\n", "")
            out_lines = []
            if live_p.exists():
                if self.interrupt_before_exchange_partial_swap:
                    # Simulate interruption while extracting partial incoming files into swap_p BEFORE renameat2!
                    # Healthy live_p keeps its original inode untouched; swap_p has only a partial incoming file.
                    swap_p.mkdir(parents=True, exist_ok=True)
                    (swap_p / "partial-incoming.php").write_bytes(b"<?php // PARTIAL\n")
                    raise subprocess.TimeoutExpired(cmd, timeout)
                if self.interrupt_after_exchange_before_backup:
                    # Simulate renameat2(swap, live) succeeded: old live (orig inode!) is in swap_p, new release is in live_p, NO backup_p!
                    shutil.move(str(live_p), str(swap_p))
                    shutil.copytree(stage_p, live_p)
                    raise subprocess.TimeoutExpired(cmd, timeout)
                shutil.move(str(live_p), str(backup_p))
                shutil.move(str(stage_p), str(live_p))
                out_lines.append("BACKED_UP")
            else:
                shutil.move(str(stage_p), str(live_p))
            if self.drop_ack_after_publish:
                raise subprocess.TimeoutExpired(cmd, timeout)
            out_lines.append("PUBLISHED")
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

        # 9b. Ambiguous publish inode-identity state probe
        if "echo HAS_BACKUP" in cmd and "LIVE_ID:" in cmd:
            if self.fail_recovery_probe:
                raise subprocess.TimeoutExpired(cmd, timeout)
            if self.publisher_still_alive_on_probe:
                return subprocess.CompletedProcess(arguments, 0, "PUB_ALIVE\n", "")
            m_bk = re.search(r"if \[ -e ([^\s;]+) \]; then echo HAS_BACKUP;", cmd)
            m_lv = re.search(r"if \[ -e ([^\s;]+) \]; then printf 'LIVE_ID:", cmd)
            m_st = re.search(r"if \[ -e ([^\s;]+) \]; then printf 'STAGE_ID:", cmd)
            m_sw = re.search(r"if \[ -e ([^\s;]+) \]; then printf 'SWAP_ID:", cmd)
            assert m_bk and m_lv and m_st and m_sw, cmd
            bk_p = self._map(shlex.split(m_bk.group(1))[0])
            lv_p = self._map(shlex.split(m_lv.group(1))[0])
            st_p = self._map(shlex.split(m_st.group(1))[0])
            sw_p = self._map(shlex.split(m_sw.group(1))[0])

            def _id_line(prefix: str, no_lbl: str, p: Path) -> str:
                if not p.exists():
                    return no_lbl
                st = os.lstat(p)
                return f"{prefix}:{st.st_dev}:{st.st_ino}:{stat.S_IMODE(st.st_mode):o}"

            out_lines = [
                "HAS_BACKUP" if bk_p.exists() else "NO_BACKUP",
                _id_line("LIVE_ID", "NO_LIVE", lv_p),
                _id_line("STAGE_ID", "NO_STAGE", st_p),
                _id_line("SWAP_ID", "NO_SWAP", sw_p),
            ]
            return subprocess.CompletedProcess(arguments, 0, "\n".join(out_lines) + "\n", "")

        # 10. Rollback (atomic restore, unswap, or remove new install)
        if "echo ROLLED_BACK" in cmd:
            m_rm = re.search(r"rm -rf (\S+) && \[ ! -e \S+ \] && echo ROLLED_BACK", cmd)
            if m_rm:
                live_p = self._map(shlex.split(m_rm.group(1))[0])
                if live_p.is_dir():
                    shutil.rmtree(live_p)
                elif live_p.exists():
                    live_p.unlink()
                return subprocess.CompletedProcess(arguments, 0, "ROLLED_BACK\n", "")
            m_unswap = re.search(r"(?:chmod [0-7]+ [^\s;]+ && )?python3 -c .*? ([^\s;]+) ([^\s;]+) && rm -rf \1 && echo ROLLED_BACK", cmd)
            if m_unswap:
                swap_p = self._map(shlex.split(m_unswap.group(1))[0])
                live_p = self._map(shlex.split(m_unswap.group(2))[0])
                if live_p.is_dir():
                    shutil.rmtree(live_p)
                shutil.move(str(swap_p), str(live_p))
                return subprocess.CompletedProcess(arguments, 0, "ROLLED_BACK\n", "")
            m_file = re.search(r"^python3 -c .*? ([^\s;]+) ([^\s;]+); rc=\$\?;", cmd, re.DOTALL)
            if m_file:
                backup_p = self._map(shlex.split(m_file.group(1))[0])
                live_p = self._map(shlex.split(m_file.group(2))[0])
                if live_p.exists():
                    live_p.unlink()
                shutil.move(str(backup_p), str(live_p))
                return subprocess.CompletedProcess(arguments, 0, "ROLLED_BACK\n", "")
            m_dir = re.search(r"if \[ -e ([^\s;]+) \]; then\s+python3 -c .*? ([^\s;]+) ([^\s;]+); rc=\$\?;", cmd, re.DOTALL)
            assert m_dir, cmd
            live_p = self._map(shlex.split(m_dir.group(1))[0])
            backup_p = self._map(shlex.split(m_dir.group(2))[0])
            if live_p.is_dir():
                shutil.rmtree(live_p)
            elif live_p.exists():
                live_p.unlink()
            shutil.move(str(backup_p), str(live_p))
            return subprocess.CompletedProcess(arguments, 0, "ROLLED_BACK\n", "")

        # 11. Backup cleanup with CLEANED check
        m_clean = re.search(r"rm -rf (\S+) && \[ ! -e \S+ \] && echo CLEANED", cmd)
        if m_clean:
            if self.fail_backup_cleanup:
                return subprocess.CompletedProcess(arguments, 1, "", "rm failed")
            p = self._map(shlex.split(m_clean.group(1))[0])
            if p.is_dir():
                shutil.rmtree(p)
            elif p.exists():
                p.unlink()
            return subprocess.CompletedProcess(arguments, 0, "CLEANED\n", "")

        # 12. Staging cleanup rm -rf (one or more paths)
        if cmd.startswith("rm -rf "):
            for token in shlex.split(cmd)[2:]:
                p = self._map(token)
                if p.is_dir():
                    shutil.rmtree(p)
                elif p.exists():
                    p.unlink()
            return subprocess.CompletedProcess(arguments, 0, "", "")

        raise AssertionError(f"unhandled fake ssh command: {cmd}")


class DeployCodeTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("bash") and shutil.which("mv") and
                         "--exchange" in subprocess.getoutput("mv --help"), "requires GNU mv exchange")
    def test_native_plugin_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            # A private home and the served volume can have distinct mount points.
            volume = "/dev/shm" if os.access("/dev/shm", os.W_OK | os.X_OK) else tmp
            home = Path(self.enterContext(tempfile.TemporaryDirectory(dir=volume)))
            wp = base / "wp"
            parent = wp / "wp-content/plugins"
            parent.mkdir(parents=True)
            live = parent / "sample"
            old = {"sample.php": (b"old", hashlib.sha256(b"old").hexdigest())}
            new = {"sample.php": (b"new", hashlib.sha256(b"new").hexdigest())}
            import fcntl
            fault = []
            lock = home / deploy_code.STAGE_DIR_NAME / "lock-plugin-sample.d"
            pending = []

            def remote(kind, args, **kwargs):
                cmd = args[0]
                self.assertNotIn("python3", cmd)
                self.assertNotIn("/proc/", cmd)
                if fault == ["edit"] and "mv --no-copy" in cmd:
                    fault.clear()
                    cmd = cmd.replace("mv --no-copy", 'printf other > "$live/sample.php"; mv --no-copy', 1)
                if fault == ["running"] and "mv --no-copy" in cmd:
                    fault.clear()
                    fd = os.open(lock, os.O_RDONLY)
                    fcntl.flock(fd, fcntl.LOCK_EX)
                    pending.append(fd)
                    raise TimeoutError()
                if pending and "echo MATCH" in cmd:
                    raise TimeoutError()
                result = subprocess.run(["bash", "-c", cmd], input=kwargs.get("input"),
                                        env={**os.environ, "HOME": str(home)}, text=True, capture_output=True)
                if fault and "mv --no-copy" in cmd:
                    if fault.pop() == "lost":
                        raise TimeoutError()
                    result = subprocess.CompletedProcess(args, 1, "", "")
                return result

            with mock.patch.object(site_ssh, "run", side_effect=remote), mock.patch.object(
                deploy_code, "_verify_remote_layout", return_value=(str(wp), str(parent.parent), str(parent))
            ):
                def publish(data, previous):
                    return deploy_code.deploy_native({}, "sample", data, previous, io.StringIO())

                self.assertEqual(publish(old, "absent"), 0)
                prior = deploy_code.tree_digest(old)
                with self.assertRaises(deploy_code.Refusal):
                    publish(new, "absent")
                self.assertEqual((live / "sample.php").read_bytes(), b"old")
                with self.subTest("evidence"):
                    broken = mock.Mock()
                    broken.write.side_effect = BrokenPipeError()
                    with self.assertRaises(BrokenPipeError):
                        deploy_code.deploy_native({}, "sample", new, prior, broken)
                    self.assertFalse(lock.exists())
                if lock.exists():
                    shutil.rmtree(lock)
                with self.subTest("disconnected publisher"):
                    fault.append("running")
                    try:
                        with self.assertRaises((TimeoutError, deploy_code.Refusal)):
                            publish(new, prior)
                        self.assertTrue(lock.is_dir())
                        with self.assertRaises(deploy_code.Refusal):
                            publish(new, prior)
                    finally:
                        os.close(pending.pop())
                        if lock.exists():
                            shutil.rmtree(lock)
                with self.subTest("edit at exchange"):
                    fault.append("edit")
                    with self.assertRaises(deploy_code.Refusal):
                        publish(new, prior)
                    self.assertEqual((live / "sample.php").read_bytes(), b"other")
                (live / "sample.php").write_bytes(b"old")
                fault.append("lost")
                self.assertEqual(publish(new, prior), 0)
                self.assertFalse(fault)
                self.assertEqual((live / "sample.php").read_bytes(), b"new")
                with mock.patch.object(deploy_code, "_hash_remote_tree", side_effect=deploy_code._hash_remote_tree) as read:
                    original = read.side_effect

                    def fail_once(pin, path, single):
                        if path == str(live):
                            read.side_effect = original
                            raise deploy_code.Refusal("read-back failure", 1)
                        return original(pin, path, single)

                    read.side_effect = fail_once
                    with self.assertRaises(deploy_code.Refusal):
                        publish(old, deploy_code.tree_digest(new))
                self.assertEqual((live / "sample.php").read_bytes(), b"new")
                (live / "sample.php").write_bytes(b"other")
                with self.assertRaises(deploy_code.Refusal):
                    publish(old, deploy_code.tree_digest(new))
                self.assertEqual((live / "sample.php").read_bytes(), b"other")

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
            src = self._make_plugin(root, {"my-plugin.php": b"<?php // v1\n", "inc/a.php": b"<?php // a\n"})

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

                # 4. Unsafe slugs (including trailing newline) and traversal source refused (exit 2)
                for bad_slug in ("../evil", "a/b", ".hidden", "bad slug", "my-plugin\n"):
                    out, err = io.StringIO(), io.StringIO()
                    rc = deploy_code.main(
                        ["--kind", "plugin", "--slug", bad_slug, "--source", "src/my-plugin", "--dry-run"],
                        root=root, out=out, err=err,
                    )
                    self.assertEqual(rc, 2, repr(bad_slug))

                # 5. Nested empty directory refused (exit 2)
                empty_sub = src / "cache"
                empty_sub.mkdir()
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--dry-run"],
                    root=root, out=out, err=err,
                )
                empty_sub.rmdir()
                self.assertEqual(rc, 2)
                self.assertIn("empty directory", err.getvalue())

                # 6. Incomplete SSH pin (username None) refused offline in --dry-run
                _write_pin(root, username=None)
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--dry-run"],
                    root=root, out=out, err=err,
                )
                self.assertEqual(rc, 2)
                self.assertIn("ssh.username", err.getvalue())

                # 7. Simple site (ssh_host null) and malformed pin refused (exit 2)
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

    def test_local_symlinks_junctions_fifo_and_unreadable_dir_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            _write_pin(root)
            outside = Path(tmp) / "outside"
            outside.mkdir()
            (outside / "secret.php").write_bytes(b"<?php // secret\n")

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

            # Unreadable directory triggers os.walk onerror refusal instead of silent omission
            def _fail_walk(_top, topdown=True, onerror=None, followlinks=False):
                assert onerror is not None
                onerror(PermissionError(13, "Permission denied", str(src / "locked")))
                return iter(())

            with mock.patch.object(os, "walk", side_effect=_fail_walk):
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--dry-run"],
                    root=root, out=out, err=err,
                )
                self.assertEqual(rc, 2)
                self.assertIn("unreadable source directory", err.getvalue())

            # POSIX FIFO does not block source validation
            if os.name != "nt" and hasattr(os, "mkfifo"):
                fifo = src / "pipe.php"
                os.mkfifo(fifo)
                try:
                    out, err = io.StringIO(), io.StringIO()
                    rc = deploy_code.main(
                        ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--dry-run"],
                        root=root, out=out, err=err,
                    )
                    self.assertEqual(rc, 2)
                    self.assertIn("non-regular", err.getvalue())
                finally:
                    fifo.unlink()

    def test_stateful_deploy_single_upload_rollback_timeout_lock_and_layout(self):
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
                # 1. Initial 4-file plugin deploy -> 1 single tar upload call (not 4!)
                self._make_plugin(root, {
                    "my-plugin.php": b"<?php // v1\n",
                    "old.php": b"<?php // remove me\n",
                    "inc/a.php": b"<?php // a\n",
                    "inc/b.php": b"<?php // b\n",
                })
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                self.assertEqual(rc, 0, err.getvalue())
                self.assertEqual(fake.upload_calls, 1)
                live_dir = fake.wp_fs / "wp-content" / "plugins" / "my-plugin"
                self.assertEqual((live_dir / "my-plugin.php").read_bytes(), b"<?php // v1\n")

                # 2. Update v2 removing old.php -> old.php removed from live
                self._make_plugin(root, {"my-plugin.php": b"<?php // v2\n", "new.php": b"<?php // new\n"})
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                self.assertEqual(rc, 0, err.getvalue())
                self.assertFalse((live_dir / "old.php").exists())
                self.assertEqual((live_dir / "new.php").read_bytes(), b"<?php // new\n")

                # 3. Live-only corruption, uppercase digest, and transport TimeoutExpired on final read-back all roll back to v2!
                self._make_plugin(root, {"my-plugin.php": b"<?php // v3\n"})
                fake.corrupt_live_after_publish = {"my-plugin.php": b"<?php // BAD\n"}
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                fake.corrupt_live_after_publish = {}
                self.assertEqual(rc, 1)
                self.assertEqual((live_dir / "my-plugin.php").read_bytes(), b"<?php // v2\n")

                fake.uppercase_live_readback = True
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                fake.uppercase_live_readback = False
                self.assertEqual(rc, 1)
                self.assertEqual((live_dir / "my-plugin.php").read_bytes(), b"<?php // v2\n")

                fake.timeout_live_readback = True
                with self.assertRaises(subprocess.TimeoutExpired):
                    deploy_code.main(
                        ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                        root=root, out=io.StringIO(), err=io.StringIO(),
                    )
                fake.timeout_live_readback = False
                # Rolled back to v2 even on transport TimeoutExpired!
                self.assertEqual((live_dir / "my-plugin.php").read_bytes(), b"<?php // v2\n")

                # 3b. Ambiguous publish outcome: SSH drops AFTER remote swap succeeded -> probes & rolls back to v2!
                fake.drop_ack_after_publish = True
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                fake.drop_ack_after_publish = False
                self.assertEqual(rc, 1)
                self.assertIn("rolled back to previous release", err.getvalue())
                self.assertEqual((live_dir / "my-plugin.php").read_bytes(), b"<?php // v2\n")

                # 3c. Ambiguous publish outcome when SSH stays down during recovery -> reports uncertain (never lies!)
                fake.drop_ack_after_publish = True
                fake.fail_recovery_probe = True
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                fake.drop_ack_after_publish = False
                fake.fail_recovery_probe = False
                self.assertEqual(rc, 1)
                self.assertIn("publish outcome uncertain", err.getvalue())
                self.assertNotIn("previous release preserved", err.getvalue())
                (live_dir / "my-plugin.php").write_bytes(b"<?php // v2\n")
                # 3d-pre. Interrupted BEFORE exchange while partial incoming files sit in swap_path:
                # live_path still has orig_dev_ino, so recovery MUST NOT exchange partial swap into live!
                fake.interrupt_before_exchange_partial_swap = True
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                fake.interrupt_before_exchange_partial_swap = False
                self.assertEqual(rc, 1)
                self.assertIn("previous release inode verified untouched", err.getvalue())
                self.assertEqual((live_dir / "my-plugin.php").read_bytes(), b"<?php // v2\n")
                self.assertFalse((live_dir / "partial-incoming.php").exists())

                # 3d-alive. Remote publisher still active during recovery probe -> reports uncertain & preserves paths!
                fake.interrupt_before_exchange_partial_swap = True
                fake.publisher_still_alive_on_probe = True
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                fake.interrupt_before_exchange_partial_swap = False
                fake.publisher_still_alive_on_probe = False
                self.assertEqual(rc, 1)
                self.assertIn("remote publisher still active", err.getvalue())
                # Clean leftover swap dir from simulated live publisher before next sub-case
                for p in (fake.wp_fs / "wp-content" / "plugins").glob(".conclave-swap-*"):
                    shutil.rmtree(p)

                # 3d. Interrupted directory exchange BEFORE backup exists: recovery checks orig_dev_ino on swap_path and unswaps v2 back!
                fake.interrupt_after_exchange_before_backup = True
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                fake.interrupt_after_exchange_before_backup = False
                self.assertEqual(rc, 1)
                self.assertIn("interrupted after exchange; rolled back to previous release", err.getvalue())
                self.assertEqual((live_dir / "my-plugin.php").read_bytes(), b"<?php // v2\n")

                # 3e. Failed MU-plugin backup leaving truncated backup_tmp NEVER overwrites healthy live file!
                mu_src = root / "guard.php"
                mu_src.write_bytes(b"<?php // healthy mu v1\n")
                out, err = io.StringIO(), io.StringIO()
                self.assertEqual(
                    deploy_code.main(
                        ["--kind", "mu-plugin", "--slug", "guard.php", "--source", "guard.php", "--yes"],
                        root=root, out=out, err=err,
                    ),
                    0,
                    err.getvalue(),
                )
                mu_src.write_bytes(b"<?php // mu v2\n")
                fake.fail_mu_backup_truncated = True
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "mu-plugin", "--slug", "guard.php", "--source", "guard.php", "--yes"],
                    root=root, out=out, err=err,
                )
                fake.fail_mu_backup_truncated = False
                self.assertEqual(rc, 1)
                self.assertEqual(
                    (fake.wp_fs / "wp-content" / "mu-plugins" / "guard.php").read_bytes(),
                    b"<?php // healthy mu v1\n",
                )

                # 3f. Structural assertions: no stat -c %d inference, no mv -f onto live, no unchecked tar pipe
                pub_mu = deploy_code._build_publish_command("/h/s", "/w/.sw", "/w/a.php", "/h/b.tmp", "/h/b", "/h/t.tar", True)
                pub_dir = deploy_code._build_publish_command("/h/s", "/w/.sw", "/w/p", "/h/b.tmp", "/h/b", "/h/t.tar", False)
                self.assertNotIn("stat -c %d", pub_mu)
                self.assertNotIn("mv -f", pub_mu)
                self.assertIn("os.replace", pub_mu)
                self.assertNotIn("stat -c %d", pub_dir)
                self.assertNotIn(" | ", pub_dir)
                self.assertIn("renameat2", pub_dir)

                # Reset live back to v2 for subsequent checks
                (live_dir / "my-plugin.php").write_bytes(b"<?php // v2\n")

                # 4. Relocated WP_CONTENT_DIR refused even when WP_PLUGIN_DIR matches
                fake.relocated["wp_content"] = "/srv/custom-content"
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                fake.relocated.clear()
                self.assertEqual(rc, 1)
                self.assertIn("WP_CONTENT_DIR", err.getvalue())

                # 5. Symlinked staging root and overlapping staging root refused
                fake.stage_symlink = True
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                fake.stage_symlink = False
                self.assertEqual(rc, 1)
                self.assertIn("symbolic link", err.getvalue())

                # 6. Raw remote stdout banner is NEVER echoed on destination failure
                fake.noisy_precheck_error = True
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                fake.noisy_precheck_error = False
                self.assertEqual(rc, 1)
                self.assertNotIn("SECRET_SERVER_BANNER", err.getvalue())

                # 7. Failed lock release returns non-zero (never silent exit 0)
                fake.fail_lock_release = True
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                fake.fail_lock_release = False
                self.assertEqual(rc, 1)
                self.assertIn("failed to release deploy lock", err.getvalue())
                # Clean leftover lock before next test
                shutil.rmtree(fake.home_fs / ".conclave-deploy" / "lock-plugin-my-plugin.d")

                # 8. First MU-plugin deploy creates missing wp-content/mu-plugins directory
                shutil.rmtree(fake.wp_fs / "wp-content" / "mu-plugins")
                mu_file = root / "src" / "first-mu.php"
                mu_file.write_bytes(b"<?php // first mu\n")
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "mu-plugin", "--slug", "first-mu.php", "--source", "src/first-mu.php", "--yes"],
                    root=root, out=out, err=err,
                )
                self.assertEqual(rc, 0, err.getvalue())
                self.assertEqual(
                    (fake.wp_fs / "wp-content" / "mu-plugins" / "first-mu.php").read_bytes(),
                    b"<?php // first mu\n",
                )

    @unittest.skipIf(os.name == "nt" or not shutil.which("bash"), "real bash shell execution requires POSIX bash")
    def test_real_posix_bash_executes_emitted_shell_commands_and_modes(self):
        """Execute the real emitted shell commands through bash -c on a local temp filesystem (no fake parser)."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "repo"
            root.mkdir()
            remote_home = base / "rhome"
            remote_wp = base / "rwp"
            remote_home.mkdir()
            (remote_wp / "wp-content" / "plugins").mkdir(parents=True)
            _write_pin(root, wp_path=remote_wp.as_posix())
            self._make_plugin(root, {"my-plugin.php": b"<?php // real bash v1\n", "sub/a.css": b"body{}\n"})

            env = {**os.environ, "HOME": remote_home.as_posix()}

            def _real_bash_run(kind, arguments=(), *, input=None, timeout=90, pin=None):
                assert kind == "ssh"
                return subprocess.run(
                    ["bash", "-c", arguments[0]],
                    input=input,
                    capture_output=True,
                    text=True,
                    env=env,
                    timeout=timeout,
                )

            def _real_wp(arguments, *, input=None, timeout=600, pin=None):
                layout = {
                    "multisite": False,
                    "wp_content": f"{remote_wp.as_posix()}/wp-content",
                    "plugin": f"{remote_wp.as_posix()}/wp-content/plugins",
                    "mu-plugin": f"{remote_wp.as_posix()}/wp-content/mu-plugins",
                    "theme": f"{remote_wp.as_posix()}/wp-content/themes",
                }
                return subprocess.CompletedProcess(arguments, 0, "CONCLAVE_DEPLOY_LAYOUT:" + json.dumps(layout) + "\n", "")

            with (
                mock.patch.object(deploy_code, "native_windows", return_value=False),
                mock.patch.object(site_ssh, "run", side_effect=_real_bash_run),
                mock.patch.object(site_ssh, "wp", side_effect=_real_wp),
            ):
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                self.assertEqual(rc, 0, err.getvalue())
                live_dir = remote_wp / "wp-content" / "plugins" / "my-plugin"
                self.assertEqual((live_dir / "my-plugin.php").read_bytes(), b"<?php // real bash v1\n")
                # Verify web-readable 0644/0755 permissions on live files and directories
                self.assertEqual(stat.S_IMODE((live_dir / "my-plugin.php").stat().st_mode), 0o644)
                self.assertEqual(stat.S_IMODE((live_dir / "sub").stat().st_mode), 0o755)
                # Verify private 0700 mode on staging root and no leftover lock/staging/backup
                stage_root = remote_home / ".conclave-deploy"
                self.assertEqual(stat.S_IMODE(stage_root.stat().st_mode), 0o700)
                self.assertEqual(list(stage_root.iterdir()), [])

                # Same-FS plugin update v1 -> v2 via direct private renameat2(RENAME_EXCHANGE) (zero temp files in wp-content)
                self._make_plugin(root, {"my-plugin.php": b"<?php // real bash v2\n", "sub/b.css": b"a{}\n"})
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                self.assertEqual(rc, 0, err.getvalue())
                self.assertEqual((live_dir / "my-plugin.php").read_bytes(), b"<?php // real bash v2\n")
                self.assertFalse((live_dir / "sub" / "a.css").exists())
                self.assertEqual(stat.S_IMODE((live_dir / "sub" / "b.css").stat().st_mode), 0o644)
                self.assertEqual(list(stage_root.iterdir()), [])

                # Mode-preserving rollback: restrict live MU-plugin to 0640 and live plugin dir to 0750,
                # corrupt live during read-back, and verify rollback restores exact 0640 / 0750 modes!
                mu_src = root / "mu-helper.php"
                mu_src.write_bytes(b"<?php // mu v1\n")
                out, err = io.StringIO(), io.StringIO()
                self.assertEqual(
                    deploy_code.main(
                        ["--kind", "mu-plugin", "--slug", "mu-helper.php", "--source", "mu-helper.php", "--yes"],
                        root=root, out=out, err=err,
                    ),
                    0,
                    err.getvalue(),
                )
                mu_live = remote_wp / "wp-content" / "mu-plugins" / "mu-helper.php"
                mu_live.chmod(0o640)
                live_dir.chmod(0o750)

                corrupt_once = {"mu": True, "dir": True}

                def _bash_with_readback_corrupt(kind, arguments=(), *, input=None, timeout=90, pin=None):
                    cmd = arguments[0]
                    if corrupt_once["mu"] and "printf 'HASH:%s\\n'" in cmd and mu_live.as_posix() in cmd:
                        corrupt_once["mu"] = False
                        mu_live.write_bytes(b"<?php // CORRUPTED\n")
                    if corrupt_once["dir"] and "printf 'FILE:%s:%s\\n'" in cmd and live_dir.as_posix() in cmd:
                        corrupt_once["dir"] = False
                        (live_dir / "my-plugin.php").write_bytes(b"<?php // CORRUPTED\n")
                    return _real_bash_run(kind, arguments, input=input, timeout=timeout, pin=pin)

                mu_src.write_bytes(b"<?php // mu v2 fail\n")
                with mock.patch.object(site_ssh, "run", side_effect=_bash_with_readback_corrupt):
                    out, err = io.StringIO(), io.StringIO()
                    rc = deploy_code.main(
                        ["--kind", "mu-plugin", "--slug", "mu-helper.php", "--source", "mu-helper.php", "--yes"],
                        root=root, out=out, err=err,
                    )
                    self.assertEqual(rc, 1)
                    self.assertEqual(mu_live.read_bytes(), b"<?php // mu v1\n")
                    self.assertEqual(stat.S_IMODE(mu_live.stat().st_mode), 0o640)

                    self._make_plugin(root, {"my-plugin.php": b"<?php // dir v3 fail\n"})
                    out, err = io.StringIO(), io.StringIO()
                    rc = deploy_code.main(
                        ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                        root=root, out=out, err=err,
                    )
                    self.assertEqual(rc, 1)
                    self.assertEqual((live_dir / "my-plugin.php").read_bytes(), b"<?php // real bash v2\n")
                    self.assertEqual(stat.S_IMODE(live_dir.stat().st_mode), 0o750)

                # Real EXDEV (exit 18) fallback test: python3 wrapper returns exit 18 whenever a rename/renameat2
                # crosses from remote_home into remote_wp, proving the sibling swap_path fallback runs end to end!
                fake_bin = base / "fake-bin"
                fake_bin.mkdir()
                real_py = shutil.which("python3")
                assert real_py is not None
                py_wrapper = fake_bin / "python3"
                py_wrapper.write_text(
                    "#!/usr/bin/env bash\n"
                    f"if [ \"$1\" = \"-c\" ] && [ -n \"$3\" ] && [ -n \"$4\" ]; then\n"
                    f"  case \"$3::$4\" in\n"
                    f"    {shlex.quote(remote_home.as_posix())}*::{shlex.quote(remote_wp.as_posix())}*) exit 18 ;;\n"
                    f"  esac\n"
                    f"fi\n"
                    f"exec {shlex.quote(real_py)} \"$@\"\n",
                    encoding="utf-8",
                )
                py_wrapper.chmod(0o755)
                env["PATH"] = f"{fake_bin.as_posix()}:{env.get('PATH', '')}"

                self._make_plugin(root, {"my-plugin.php": b"<?php // exdev v3\n"})
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "plugin", "--slug", "my-plugin", "--source", "src/my-plugin", "--yes"],
                    root=root, out=out, err=err,
                )
                self.assertEqual(rc, 0, err.getvalue())
                self.assertEqual((live_dir / "my-plugin.php").read_bytes(), b"<?php // exdev v3\n")
                self.assertEqual(stat.S_IMODE(live_dir.stat().st_mode), 0o755)
                self.assertEqual(stat.S_IMODE((live_dir / "my-plugin.php").stat().st_mode), 0o644)
                self.assertEqual([p.name for p in (remote_wp / "wp-content" / "plugins").iterdir()], ["my-plugin"])
                self.assertEqual(list(stage_root.iterdir()), [])

                mu_src.write_bytes(b"<?php // mu v2 exdev\n")
                out, err = io.StringIO(), io.StringIO()
                rc = deploy_code.main(
                    ["--kind", "mu-plugin", "--slug", "mu-helper.php", "--source", "mu-helper.php", "--yes"],
                    root=root, out=out, err=err,
                )
                self.assertEqual(rc, 0, err.getvalue())
                self.assertEqual(mu_live.read_bytes(), b"<?php // mu v2 exdev\n")
                self.assertEqual(stat.S_IMODE(mu_live.stat().st_mode), 0o644)
                self.assertEqual([p.name for p in mu_live.parent.iterdir()], ["mu-helper.php"])
                self.assertEqual(list(stage_root.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
