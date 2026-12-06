#!/usr/bin/env python3
"""Deploy a project's own WordPress theme, plugin, or MU-plugin to the pinned site with SHA-256 read-back.

Installed by the Conclave-SDK WordPress kit. Every remote call goes through `scripts/lib/site_ssh.py` with the site
pin in `.conclave/wordpress-site.json`. Live writes require `--yes`, refuse native Windows, incomplete or non-SSH pins,
multisite installations, and relocated WordPress content/plugin/theme directories before touching any remote file.
Staging, locking, and backups live under `$HOME/.conclave-deploy/` (mode 0700), outside web-served directories.

    python3 scripts/deploy-code.py --kind theme|plugin|mu-plugin --slug <slug> --source <path> --dry-run
    python3 scripts/deploy-code.py --kind theme|plugin|mu-plugin --slug <slug> --source <path> --yes
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import stat
import subprocess
import sys
import tarfile

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import site_ssh
import wp_site

ROOT = Path(__file__).resolve().parents[1]
KINDS = {
    "theme": "wp-content/themes",
    "plugin": "wp-content/plugins",
    "mu-plugin": "wp-content/mu-plugins",
}
SLUG_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")
HEX64 = re.compile(r"\A[0-9a-f]{64}\Z")
REMOTE_TIMEOUT = 120
STAGE_DIR_NAME = ".conclave-deploy"
WINDOWS = (
    "the pinned SSH hands its password to sshpass, which native Windows has not: run "
    "python3 scripts/deploy-code.py from WSL or Linux (use --dry-run on Windows to preview)"
)
_FILE_ATTRIBUTE_REPARSE_POINT = 0x400

_REMOTE_ERRORS = {
    "parent": "remote parent directory is missing or not a directory",
    "wp-content": "remote wp-content directory is missing or is a symbolic link",
    "symlink": "remote path is an unexpected symbolic link",
    "type": "remote target has an incompatible file type",
    "missing": "remote target is missing",
    "directory": "remote target is a directory",
    "no-sha256": "remote host lacks sha256sum and shasum",
    "stage-symlink": "remote staging root is a symbolic link",
    "exchange": "remote host does not support atomic directory exchange (renameat2)",
}

_RENAME_EXCHANGE_PY = (
    "import ctypes, os, platform, sys; "
    "a, b = os.fsencode(sys.argv[1]), os.fsencode(sys.argv[2]); "
    "libc = ctypes.CDLL('libc.so.6', use_errno=True); "
    "fn = getattr(libc, 'renameat2', None); "
    "m = platform.machine().lower(); "
    "nr = {'x86_64': 316, 'amd64': 316, 'aarch64': 276, 'arm64': 276}.get(m); "
    "rc = fn(-100, a, -100, b, 2) if fn is not None else (libc.syscall(nr, -100, a, -100, b, 2) if nr else -1); "
    "sys.exit(0 if rc == 0 else 1)"
)

WP_LAYOUT_PROBE = (
    "$wc_raw = defined( 'WP_CONTENT_DIR' ) ? WP_CONTENT_DIR : ''; "
    "$wc = ( '' !== $wc_raw && false !== realpath( $wc_raw ) ) ? realpath( $wc_raw ) : $wc_raw; "
    "$pl_raw = defined( 'WP_PLUGIN_DIR' ) ? WP_PLUGIN_DIR : ''; "
    "$pl = ( '' !== $pl_raw && false !== realpath( $pl_raw ) ) ? realpath( $pl_raw ) : $pl_raw; "
    "$mu_raw = defined( 'WPMU_PLUGIN_DIR' ) ? WPMU_PLUGIN_DIR : ''; "
    "$mu = ( '' !== $mu_raw && false !== realpath( $mu_raw ) ) ? realpath( $mu_raw ) : $mu_raw; "
    "$th_raw = function_exists( 'get_theme_root' ) ? (string) get_theme_root() : ''; "
    "$th = ( '' !== $th_raw && false !== realpath( $th_raw ) ) ? realpath( $th_raw ) : $th_raw; "
    "echo 'CONCLAVE_DEPLOY_LAYOUT:' . json_encode( array( "
    "'multisite' => function_exists( 'is_multisite' ) && is_multisite(), "
    "'wp_content' => rtrim( str_replace( '\\\\', '/', (string) $wc ), '/' ), "
    "'plugin' => rtrim( str_replace( '\\\\', '/', (string) $pl ), '/' ), "
    "'mu-plugin' => rtrim( str_replace( '\\\\', '/', (string) $mu ), '/' ), "
    "'theme' => rtrim( str_replace( '\\\\', '/', (string) $th ), '/' ) "
    ") );"
)


def native_windows() -> bool:
    """True on Windows outside WSL, where the pinned SSH cannot run."""
    return os.name == "nt"


class Refusal(Exception):
    """A failure explained in a single fixed sentence without leaking remote output or secrets."""

    def __init__(self, message: str, code: int = 1):
        super().__init__(message)
        self.code = code


def _say(stream, text: str) -> None:
    print("deploy-code: " + text, file=stream)


def _fixed_remote_error(tag: str, fallback: str) -> str:
    return _REMOTE_ERRORS.get(tag, fallback)


def _is_link_or_reparse(path: Path) -> bool:
    """True when `path` is a symlink or a Windows reparse point (junction)."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & _FILE_ATTRIBUTE_REPARSE_POINT)


def _validate_slug(kind: str, slug: str) -> str:
    if kind not in KINDS:
        raise Refusal(f"unsupported kind {kind!r}; expected theme, plugin, or mu-plugin", 2)
    if not slug or not SLUG_RE.fullmatch(slug) or ".." in slug:
        raise Refusal(f"unsafe slug {slug!r}: use letters, digits, dots, underscores, or hyphens without '..'", 2)
    if kind == "mu-plugin" and not slug.endswith(".php"):
        raise Refusal("mu-plugin slug must be a top-level .php file name (for example my-helper.php)", 2)
    return slug


def _load_pin(root: Path = ROOT) -> dict:
    pin_path = root / ".conclave" / "wordpress-site.json"
    try:
        pin = wp_site.load(pin_path)
    except OSError:
        raise Refusal("the site pin .conclave/wordpress-site.json cannot be read", 2) from None
    except ValueError as error:
        raise Refusal(f"the site pin is invalid: {error}", 2) from None
    if not wp_site.ssh_enabled(pin):
        raise Refusal("deploy-code needs SSH (ssh.ssh_host is null in .conclave/wordpress-site.json)", 2)
    missing = wp_site.unset(
        pin,
        "url",
        "ssh.item",
        "ssh.ssh_host",
        "ssh.sftp_host",
        "ssh.port",
        "ssh.username",
        "ssh.wp_path",
    )
    if missing:
        raise Refusal("not set in .conclave/wordpress-site.json yet: " + ", ".join(missing), 2)
    return pin


def _resolve_contained_source(source_arg: str, root: Path = ROOT) -> Path:
    """Verify `source_arg` stays inside `root` and has no symlink or Windows junction along any component."""
    if not source_arg or "\x00" in source_arg:
        raise Refusal("source path is empty or invalid", 2)
    root_real = root.resolve(strict=True)
    raw = Path(source_arg)
    if raw.is_absolute():
        try:
            rel_parts = raw.relative_to(root_real).parts
        except ValueError:
            try:
                rel_parts = raw.relative_to(root).parts
            except ValueError:
                raise Refusal("source path must stay inside the project root", 2) from None
    else:
        if ".." in raw.parts:
            raise Refusal("source path must not traverse outside the project root", 2)
        rel_parts = raw.parts

    cur = root_real
    for part in rel_parts:
        if part in ("", "."):
            continue
        if part == "..":
            raise Refusal("source path must not traverse outside the project root", 2)
        cur = cur / part
        if _is_link_or_reparse(cur):
            raise Refusal(f"refusing symbolic link or junction in source path: {cur.relative_to(root_real).as_posix()}", 2)
    if not cur.exists():
        raise Refusal(f"source path does not exist: {source_arg}", 2)
    resolved = cur.resolve(strict=True)
    if not resolved.is_relative_to(root_real):
        raise Refusal("source path resolves outside the project root", 2)
    return cur


def _read_regular_bytes(path: Path) -> bytes:
    """Read a regular file without following symlinks or blocking on FIFOs, verifying S_ISREG via fstat."""
    if _is_link_or_reparse(path):
        raise Refusal(f"refusing symbolic link or junction: {path.name}", 2)
    flags = (
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
        | getattr(os, "O_BINARY", 0)
    )
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise Refusal(f"could not read source file {path.name}: {exc.strerror or type(exc).__name__}", 2) from None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise Refusal(f"refusing non-regular source file: {path.name}", 2)
        chunks: list[bytes] = []
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def collect_manifest(kind: str, slug: str, source_arg: str, root: Path = ROOT) -> dict[str, tuple[bytes, str]]:
    """Validate `--source` for `--kind` and read all file bytes + SHA-256 digests into memory once.
    Returns `{rel_posix: (raw_bytes, sha256_hex)}` sorted by relative path."""
    source = _resolve_contained_source(source_arg, root=root)
    if kind == "mu-plugin":
        if source.is_dir():
            raise Refusal(
                "mu-plugin source must be a single .php file (WordPress only auto-loads top-level files in mu-plugins)",
                2,
            )
        if source.suffix.lower() != ".php":
            raise Refusal("mu-plugin source must be a .php file", 2)
        data = _read_regular_bytes(source)
        return {slug: (data, hashlib.sha256(data).hexdigest())}

    if not source.is_dir():
        raise Refusal(f"{kind} source must be a directory", 2)

    def _on_walk_error(exc: OSError) -> None:
        raise Refusal(f"unreadable source directory: {exc.filename or source_arg}", 2)

    files: dict[str, tuple[bytes, str]] = {}
    for dirpath, dirnames, filenames in os.walk(source, topdown=True, followlinks=False, onerror=_on_walk_error):
        cur_dir = Path(dirpath)
        dirnames.sort()
        filenames.sort()
        if not dirnames and not filenames:
            rel_empty = cur_dir.relative_to(source).as_posix()
            if rel_empty == ".":
                raise Refusal(f"{kind} source directory is empty", 2)
            raise Refusal(f"refusing empty directory in source tree: {rel_empty}", 2)
        for dname in dirnames:
            dpath = cur_dir / dname
            if _is_link_or_reparse(dpath):
                rel = dpath.relative_to(source).as_posix()
                raise Refusal(f"refusing symbolic link or junction in source tree: {rel}", 2)
        for fname in filenames:
            fpath = cur_dir / fname
            rel = fpath.relative_to(source).as_posix()
            if _is_link_or_reparse(fpath):
                raise Refusal(f"refusing symbolic link or junction in source tree: {rel}", 2)
            parts = rel.split("/")
            if any(p in ("", ".", "..") or "\n" in p or "\r" in p for p in parts):
                raise Refusal(f"refusing unsafe relative filename in source tree: {rel!r}", 2)
            data = _read_regular_bytes(fpath)
            files[rel] = (data, hashlib.sha256(data).hexdigest())

    if not files:
        raise Refusal(f"{kind} source directory is empty", 2)
    if kind == "theme" and "style.css" not in files:
        raise Refusal("theme source directory must contain a top-level style.css", 2)
    if kind == "plugin" and not any(rel.lower().endswith(".php") for rel in files):
        raise Refusal("plugin source directory must contain at least one .php file", 2)
    return dict(sorted(files.items()))


def _last_line(stdout: str) -> str:
    lines = [line.strip() for line in (stdout or "").splitlines() if line.strip()]
    return lines[-1] if lines else ""


def _wp_path(pin: dict) -> str:
    (wp_path,) = wp_site.require(pin, "ssh.wp_path")
    return wp_path


def _remote_wp_root(pin: dict) -> str:
    wp_path = _wp_path(pin)
    done = site_ssh.run("ssh", [f"cd {wp_path} && pwd -P"], timeout=REMOTE_TIMEOUT, pin=pin)
    if done.returncode != 0:
        raise Refusal("could not resolve the remote WordPress root directory", 1)
    root = _last_line(done.stdout).replace("\\", "/").rstrip("/")
    if not root or not root.startswith("/"):
        raise Refusal("could not resolve the remote WordPress root directory", 1)
    return root


def _verify_remote_layout(pin: dict, kind: str) -> tuple[str, str, str]:
    """Confirm the remote site is not multisite and both `WP_CONTENT_DIR` and the effective directory for `kind`
    match `ssh.wp_path/wp-content/...`. Returns `(wp_root, wp_content_dir, parent_dir)`."""
    try:
        done = site_ssh.wp([f"--url={pin['url']}", "eval", WP_LAYOUT_PROBE], timeout=REMOTE_TIMEOUT, pin=pin)
    except KeyboardInterrupt:
        raise
    except Exception:
        raise Refusal("could not verify the site's WordPress layout before deploying", 1) from None
    payload = None
    for line in (done.stdout or "").splitlines():
        if line.strip().startswith("CONCLAVE_DEPLOY_LAYOUT:"):
            try:
                payload = json.loads(line.strip()[len("CONCLAVE_DEPLOY_LAYOUT:"):])
            except ValueError:
                payload = None
    if done.returncode != 0 or not isinstance(payload, dict):
        raise Refusal("could not verify the site's WordPress layout before deploying", 1)
    if payload.get("multisite"):
        raise Refusal("multisite installations are not supported by deploy-code", 1)

    wp_root = _remote_wp_root(pin)
    expected_content = f"{wp_root}/wp-content"
    actual_content = str(payload.get("wp_content") or "").replace("\\", "/").rstrip("/")
    if not actual_content or actual_content != expected_content:
        raise Refusal("WordPress WP_CONTENT_DIR is relocated from ssh.wp_path/wp-content; refusing to deploy", 1)

    expected_parent = f"{wp_root}/{KINDS[kind]}"
    actual_parent = str(payload.get(kind) or "").replace("\\", "/").rstrip("/")
    if not actual_parent or actual_parent != expected_parent:
        raise Refusal(f"WordPress {kind} directory is relocated from {KINDS[kind]}; refusing to deploy", 1)
    return wp_root, expected_content, expected_parent


def _remote_home(pin: dict) -> str:
    done = site_ssh.run("ssh", ['cd "$HOME" && pwd -P'], timeout=REMOTE_TIMEOUT, pin=pin)
    if done.returncode != 0:
        raise Refusal("could not resolve the remote home directory for private staging", 1)
    home = _last_line(done.stdout).replace("\\", "/").rstrip("/")
    if not home or not home.startswith("/"):
        raise Refusal("could not resolve the remote home directory for private staging", 1)
    return home


def _paths_overlap(a: str, b: str) -> bool:
    na = a.rstrip("/") + "/"
    nb = b.rstrip("/") + "/"
    return a == b or na.startswith(nb) or nb.startswith(na)


def _acquire_lock(pin: dict, stage_root: str, kind: str, slug: str) -> str:
    lock_dir = f"{stage_root}/lock-{kind}-{slug}.d"
    qroot = shlex.quote(stage_root)
    qlock = shlex.quote(lock_dir)
    cmd = (
        f"umask 077 && "
        f"if [ -L {qroot} ]; then echo ERR:stage-symlink; exit 1; fi; "
        f"if [ -e {qroot} ] && [ ! -d {qroot} ]; then echo ERR:type; exit 1; fi; "
        f"mkdir -p {qroot} && chmod 0700 {qroot} && mkdir {qlock} && echo LOCKED"
    )
    done = site_ssh.run("ssh", [cmd], timeout=REMOTE_TIMEOUT, pin=pin)
    last = _last_line(done.stdout)
    if last.startswith("ERR:"):
        raise Refusal(_fixed_remote_error(last[4:], "remote private staging root check failed"), 1)
    if done.returncode != 0 or last != "LOCKED":
        raise Refusal(f"another deploy is already in progress for {kind}/{slug} (lock held at {lock_dir})", 1)
    return lock_dir


def _release_lock(pin: dict, lock_dir: str) -> bool:
    try:
        done = site_ssh.run("ssh", [f"rmdir {shlex.quote(lock_dir)}"], timeout=REMOTE_TIMEOUT, pin=pin)
        return done.returncode == 0
    except Exception:
        return False


def _hash_remote_tree(pin: dict, remote_path: str, is_single_file: bool) -> dict[str, str]:
    """Independently read back and SHA-256 hash every regular file at `remote_path` (refusing symlinks)."""
    qpath = shlex.quote(remote_path)
    if is_single_file:
        cmd = (
            f"if [ -L {qpath} ]; then echo ERR:symlink; exit 0; fi; "
            f"if [ -d {qpath} ]; then echo ERR:directory; exit 0; fi; "
            f"if [ ! -f {qpath} ]; then echo ERR:missing; exit 0; fi; "
            f"if command -v sha256sum >/dev/null 2>&1; then h=$(sha256sum {qpath} | awk '{{print $1}}'); "
            f"elif command -v shasum >/dev/null 2>&1; then h=$(shasum -a 256 {qpath} | awk '{{print $1}}'); "
            f"else echo ERR:no-sha256; exit 0; fi; "
            f"printf 'HASH:%s\\n' \"$h\""
        )
        done = site_ssh.run("ssh", [cmd], timeout=REMOTE_TIMEOUT, pin=pin)
        if done.returncode != 0:
            raise Refusal("could not read back the remote file hash", 1)
        last = _last_line(done.stdout)
        if last.startswith("ERR:"):
            raise Refusal(_fixed_remote_error(last[4:], "remote read-back failed"), 1)
        if not last.startswith("HASH:"):
            raise Refusal("remote read-back returned malformed digest output", 1)
        digest = last[5:].strip()
        if not HEX64.fullmatch(digest):
            raise Refusal("remote read-back returned malformed digest output", 1)
        return {Path(remote_path).name: digest}

    cmd = (
        f"if [ -L {qpath} ]; then echo ERR:symlink; exit 0; fi; "
        f"if [ ! -d {qpath} ]; then echo ERR:missing; exit 0; fi; "
        f"cd {qpath} && "
        f"if command -v sha256sum >/dev/null 2>&1; then hcmd='sha256sum'; "
        f"elif command -v shasum >/dev/null 2>&1; then hcmd='shasum -a 256'; "
        f"else echo ERR:no-sha256; exit 0; fi; "
        f"find . -mindepth 1 \\( -type l -printf 'ERR:symlink\\n' -quit \\) -o "
        f"\\( -type f -print \\) | LC_ALL=C sort | while IFS= read -r f; do "
        f"  if [ \"$f\" = 'ERR:symlink' ]; then echo ERR:symlink; exit 0; fi; "
        f"  rel=${{f#./}}; h=$($hcmd \"$f\" | awk '{{print $1}}'); printf 'FILE:%s:%s\\n' \"$h\" \"$rel\"; "
        f"done; echo DONE"
    )
    done = site_ssh.run("ssh", [cmd], timeout=REMOTE_TIMEOUT, pin=pin)
    if done.returncode != 0:
        raise Refusal("could not read back remote directory hashes", 1)
    lines = [line.rstrip("\r\n") for line in (done.stdout or "").splitlines() if line.strip()]
    if not lines or any(line.startswith("ERR:") for line in lines):
        err_tag = next((line[4:] for line in lines if line.startswith("ERR:")), "")
        raise Refusal(_fixed_remote_error(err_tag, "remote read-back failed"), 1)
    if lines[-1] != "DONE":
        raise Refusal("remote read-back output was truncated", 1)
    found: dict[str, str] = {}
    for line in lines[:-1]:
        if not line.startswith("FILE:"):
            raise Refusal("remote read-back returned malformed digest output", 1)
        rest = line[5:]
        digest, sep, rel = rest.partition(":")
        digest = digest.strip()
        if not sep or not HEX64.fullmatch(digest) or not rel:
            raise Refusal("remote read-back returned malformed digest output", 1)
        found[rel] = digest
    return found


def _verify_hashes(expected: dict[str, str], actual: dict[str, str], phase: str) -> None:
    missing = sorted(set(expected) - set(actual))
    extra = sorted(set(actual) - set(expected))
    mismatched = sorted(k for k in (set(expected) & set(actual)) if expected[k] != actual[k])
    if missing or extra or mismatched:
        parts = []
        if missing:
            parts.append(f"missing={','.join(missing[:5])}")
        if extra:
            parts.append(f"extra={','.join(extra[:5])}")
        if mismatched:
            parts.append(f"mismatch={','.join(mismatched[:5])}")
        raise Refusal(f"{phase} hash verification failed ({'; '.join(parts)})", 1)


def _build_tar_bytes(manifest: dict[str, tuple[bytes, str]]) -> bytes:
    """Pack validated manifest bytes into an in-memory tar stream with explicit web-readable 0755/0644 modes."""
    buf = io.BytesIO()
    seen_dirs: set[str] = set()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tf:
        for rel, (data, _) in manifest.items():
            parts = rel.split("/")
            for depth in range(1, len(parts)):
                drel = "/".join(parts[:depth])
                if drel not in seen_dirs:
                    seen_dirs.add(drel)
                    dinfo = tarfile.TarInfo(name=drel)
                    dinfo.type = tarfile.DIRTYPE
                    dinfo.mode = 0o755
                    tf.addfile(dinfo)
            finfo = tarfile.TarInfo(name=rel)
            finfo.size = len(data)
            finfo.mode = 0o644
            tf.addfile(finfo, io.BytesIO(data))
    return buf.getvalue()


def _upload_manifest(pin: dict, stage_path: str, is_single_file: bool, manifest: dict[str, tuple[bytes, str]]) -> None:
    """Upload the entire manifest in a single SSH call with explicit web-readable 0755/0644 permissions."""
    qstage = shlex.quote(stage_path)
    if is_single_file:
        data, _ = next(iter(manifest.values()))
        b64 = base64.b64encode(data).decode("ascii") + "\n"
        cmd = f"umask 077 && base64 -d > {qstage} && chmod 0644 {qstage} && echo UPLOADED"
    else:
        tar_bytes = _build_tar_bytes(manifest)
        b64 = base64.b64encode(tar_bytes).decode("ascii") + "\n"
        cmd = (
            f"umask 022 && mkdir -p {qstage} && chmod 0755 {qstage} && "
            f"base64 -d | tar -xf - -C {qstage} && echo UPLOADED"
        )
    done = site_ssh.run("ssh", [cmd], input=b64, timeout=REMOTE_TIMEOUT, pin=pin)
    if done.returncode != 0 or _last_line(done.stdout) != "UPLOADED":
        raise Refusal("failed to upload staged release", 1)


def _build_publish_command(
    stage_root: str,
    parent_dir: str,
    stage_path: str,
    xfs_stage: str,
    live_path: str,
    backup_path: str,
    is_single_file: bool,
) -> str:
    """Build a remote publish command that guarantees same-filesystem atomic replacement.

    When `$HOME/.conclave-deploy` and `parent_dir` share a filesystem, `stage_path` is swapped directly.
    When they are on separate mounts, `stage_path` is copied to a private mode-0600/0700 temp path on the
    live filesystem (`xfs_stage`), promoted to 0644/0755 once complete, then atomically moved or exchanged
    via Linux `renameat2(RENAME_EXCHANGE)` so readers never see a missing slug or partially written file.
    """
    qstage_root = shlex.quote(stage_root)
    qparent = shlex.quote(parent_dir)
    qstage = shlex.quote(stage_path)
    qxfs = shlex.quote(xfs_stage)
    qlive = shlex.quote(live_path)
    qbackup = shlex.quote(backup_path)
    qexchange = shlex.quote(_RENAME_EXCHANGE_PY)

    if is_single_file:
        xfs_prep = (
            f"umask 077 && cp -p {qstage} {qxfs} && chmod 0644 {qxfs} || "
            f"{{ rm -f {qxfs}; echo ERR:publish; exit 1; }}"
        )
        swap_body = (
            f"if [ -e {qlive} ]; then "
            f"  cp -p {qlive} {qbackup} && echo BACKED_UP || {{ rm -f {qxfs}; echo ERR:backup; exit 1; }}; "
            f"fi; "
            f"if mv -f \"$swap_src\" {qlive}; then "
            f"  echo PUBLISHED; "
            f"else "
            f"  rm -f {qxfs}; echo ERR:publish; exit 1; "
            f"fi"
        )
    else:
        xfs_prep = (
            f"umask 077 && mkdir -m 0700 {qxfs} && "
            f"(cd {qstage} && tar -cf - .) | (cd {qxfs} && umask 022 && tar -xf -) && chmod 0755 {qxfs} || "
            f"{{ rm -rf {qxfs}; echo ERR:publish; exit 1; }}"
        )
        swap_body = (
            f"if [ -e {qlive} ]; then "
            f"  if python3 -c {qexchange} \"$swap_src\" {qlive}; then "
            f"    if [ \"$swap_src\" = {qxfs} ]; then chmod 0700 \"$swap_src\"; fi; "
            f"    if mv \"$swap_src\" {qbackup}; then "
            f"      echo BACKED_UP; echo PUBLISHED; "
            f"    else "
            f"      if [ \"$swap_src\" = {qxfs} ]; then chmod 0755 \"$swap_src\"; fi; "
            f"      if python3 -c {qexchange} \"$swap_src\" {qlive}; then rm -rf {qxfs}; echo RESTORED; "
            f"      else echo ERR:restore; fi; "
            f"      echo ERR:backup; exit 1; "
            f"    fi; "
            f"  else "
            f"    rm -rf {qxfs}; echo ERR:exchange; exit 1; "
            f"  fi; "
            f"else "
            f"  if mv \"$swap_src\" {qlive}; then "
            f"    echo PUBLISHED; "
            f"  else "
            f"    rm -rf {qxfs}; echo ERR:publish; exit 1; "
            f"  fi; "
            f"fi"
        )

    return (
        f"d_stage=$(stat -c %d {qstage_root} 2>/dev/null || df -P {qstage_root} | awk 'NR==2{{print $1}}'); "
        f"d_parent=$(stat -c %d {qparent} 2>/dev/null || df -P {qparent} | awk 'NR==2{{print $1}}'); "
        f"if [ -n \"$d_stage\" ] && [ \"$d_stage\" = \"$d_parent\" ]; then "
        f"  swap_src={qstage}; "
        f"else "
        f"  {xfs_prep}; "
        f"  swap_src={qxfs}; "
        f"fi; "
        f"{swap_body}"
    )


def _rollback_live(
    pin: dict,
    stage_root: str,
    parent_dir: str,
    live_path: str,
    backup_path: str,
    xfs_rb: str,
    is_single_file: bool,
    had_backup: bool,
) -> bool:
    """Atomically restore `backup_path` onto `live_path` (or remove new `live_path` when `had_backup` is False)."""
    qlive = shlex.quote(live_path)
    qbackup = shlex.quote(backup_path)
    if not had_backup:
        rb_cmd = f"rm -rf {qlive} && [ ! -e {qlive} ] && echo ROLLED_BACK"
    else:
        qstage_root = shlex.quote(stage_root)
        qparent = shlex.quote(parent_dir)
        qxfs = shlex.quote(xfs_rb)
        qexchange = shlex.quote(_RENAME_EXCHANGE_PY)
        if is_single_file:
            rb_cmd = (
                f"d_stage=$(stat -c %d {qstage_root} 2>/dev/null || df -P {qstage_root} | awk 'NR==2{{print $1}}'); "
                f"d_parent=$(stat -c %d {qparent} 2>/dev/null || df -P {qparent} | awk 'NR==2{{print $1}}'); "
                f"if [ -n \"$d_stage\" ] && [ \"$d_stage\" = \"$d_parent\" ]; then "
                f"  mv -f {qbackup} {qlive} && echo ROLLED_BACK; "
                f"else "
                f"  umask 077 && cp -p {qbackup} {qxfs} && chmod 0644 {qxfs} && "
                f"  mv -f {qxfs} {qlive} && rm -f {qbackup} && echo ROLLED_BACK; "
                f"fi"
            )
        else:
            rb_cmd = (
                f"d_stage=$(stat -c %d {qstage_root} 2>/dev/null || df -P {qstage_root} | awk 'NR==2{{print $1}}'); "
                f"d_parent=$(stat -c %d {qparent} 2>/dev/null || df -P {qparent} | awk 'NR==2{{print $1}}'); "
                f"if [ -e {qlive} ]; then "
                f"  if [ -n \"$d_stage\" ] && [ \"$d_stage\" = \"$d_parent\" ]; then "
                f"    rb_src={qbackup}; "
                f"  else "
                f"    umask 077 && mkdir -m 0700 {qxfs} && "
                f"    (cd {qbackup} && tar -cf - .) | (cd {qxfs} && umask 022 && tar -xf -) && chmod 0755 {qxfs} && "
                f"    rb_src={qxfs}; "
                f"  fi; "
                f"  python3 -c {qexchange} \"$rb_src\" {qlive} && rm -rf \"$rb_src\" {qbackup} && echo ROLLED_BACK; "
                f"else "
                f"  mv {qbackup} {qlive} && echo ROLLED_BACK; "
                f"fi"
            )
    try:
        rb = site_ssh.run("ssh", [rb_cmd], timeout=REMOTE_TIMEOUT, pin=pin)
        return rb.returncode == 0 and _last_line(rb.stdout) == "ROLLED_BACK"
    except Exception:
        return False


def _recover_ambiguous_publish(
    pin: dict,
    stage_root: str,
    parent_dir: str,
    stage_path: str,
    xfs_stage: str,
    xfs_rb: str,
    live_path: str,
    backup_path: str,
    is_single_file: bool,
    pre_existed: bool,
    expected_hashes: dict[str, str],
    slug: str,
    swap_lines: list[str],
) -> str:
    """Determine actual remote state after an incomplete or failed publish and recover before reporting."""
    if "ERR:exchange" in swap_lines and "BACKED_UP" not in swap_lines:
        return _fixed_remote_error("exchange", "atomic directory exchange failed")
    qbackup = shlex.quote(backup_path)
    qlive = shlex.quote(live_path)
    qstage = shlex.quote(stage_path)
    probe_cmd = (
        f"if [ -e {qbackup} ]; then echo HAS_BACKUP; else echo NO_BACKUP; fi; "
        f"if [ -e {qlive} ]; then echo HAS_LIVE; else echo NO_LIVE; fi; "
        f"if [ -e {qstage} ]; then echo HAS_STAGE; else echo NO_STAGE; fi"
    )
    try:
        probe = site_ssh.run("ssh", [probe_cmd], timeout=REMOTE_TIMEOUT, pin=pin)
    except Exception:
        return f"publish outcome uncertain (could not verify live state at {live_path})"
    probe_lines = {line.strip() for line in (probe.stdout or "").splitlines() if line.strip()}
    if probe.returncode != 0 or not ({"HAS_BACKUP", "NO_BACKUP"} & probe_lines):
        return f"publish outcome uncertain (could not verify live state at {live_path})"

    if "HAS_BACKUP" in probe_lines:
        if _rollback_live(pin, stage_root, parent_dir, live_path, backup_path, xfs_rb, is_single_file, True):
            return "publish failed or acknowledgement lost; rolled back to previous release"
        return f"publish failed and rollback could not be verified (backup at {backup_path})"

    if not pre_existed:
        if "HAS_LIVE" in probe_lines:
            if _rollback_live(pin, stage_root, parent_dir, live_path, backup_path, xfs_rb, is_single_file, False):
                return "failed to publish new release (unverified live path removed)"
            return f"publish outcome uncertain; could not remove unverified live path at {live_path}"
        return "failed to publish new release (live path absent)"

    if "HAS_STAGE" in probe_lines and "HAS_LIVE" in probe_lines:
        try:
            staged_now = _hash_remote_tree(pin, stage_path, is_single_file)
            if is_single_file:
                staged_now = {slug: next(iter(staged_now.values()))}
            if staged_now == expected_hashes:
                return "failed to publish staged release (previous release verified untouched)"
        except (Refusal, OSError, subprocess.SubprocessError):
            return f"publish outcome uncertain; verify live release at {live_path}"
    return f"publish outcome uncertain; verify live release at {live_path}"


def deploy_live(pin: dict, kind: str, slug: str, manifest: dict[str, tuple[bytes, str]], out) -> int:
    """Stage under private `$HOME/.conclave-deploy`, verify staged hashes, swap into live, and verify live read-back."""
    if native_windows():
        raise Refusal(WINDOWS, 2)

    wp_root, wp_content, parent_dir = _verify_remote_layout(pin, kind)
    stage_root = f"{_remote_home(pin)}/{STAGE_DIR_NAME}"
    if _paths_overlap(stage_root, wp_root) or _paths_overlap(stage_root, wp_content):
        raise Refusal("private staging directory overlaps the served WordPress tree; refusing to deploy", 1)

    is_single_file = kind == "mu-plugin"
    live_path = f"{parent_dir}/{slug}"
    token = secrets.token_hex(8)
    stage_path = f"{stage_root}/stage-{slug}-{token}"
    backup_path = f"{stage_root}/backup-{slug}-{token}"
    xfs_stage = f"{parent_dir}/.conclave-swap-{token}.tmp" if is_single_file else f"{parent_dir}/.conclave-swap-{token}"
    xfs_rb = f"{parent_dir}/.conclave-rb-{token}.tmp" if is_single_file else f"{parent_dir}/.conclave-rb-{token}"
    expected_hashes = {rel: sha for rel, (_, sha) in manifest.items()}

    lock_dir = _acquire_lock(pin, stage_root, kind, slug)
    had_backup = False
    published = False
    primary_failed = False
    try:
        # 1. Verify wp-content and parent directory (creating optional wp-content/mu-plugins on first MU deploy).
        qcontent = shlex.quote(wp_content)
        qparent = shlex.quote(parent_dir)
        qlive = shlex.quote(live_path)
        type_guard = f"[ ! -d {qlive} ]" if is_single_file else f"[ ! -f {qlive} ]"
        create_mu = (
            f"if [ ! -e {qparent} ]; then mkdir -m 0755 {qparent} || {{ echo ERR:parent; exit 0; }}; fi; "
            if is_single_file
            else ""
        )
        precheck = (
            f"if [ -L {qcontent} ] || [ ! -d {qcontent} ]; then echo ERR:wp-content; exit 0; fi; "
            f"{create_mu}"
            f"if [ -L {qparent} ] || [ ! -d {qparent} ]; then echo ERR:parent; exit 0; fi; "
            f"if [ -L {qlive} ]; then echo ERR:symlink; exit 0; fi; "
            f"if [ -e {qlive} ] && ! {type_guard}; then echo ERR:type; exit 0; fi; "
            f"if [ -e {qlive} ]; then echo OK:EXISTS; else echo OK:NEW; fi"
        )
        done = site_ssh.run("ssh", [precheck], timeout=REMOTE_TIMEOUT, pin=pin)
        last = _last_line(done.stdout)
        if done.returncode != 0 or last not in ("OK:EXISTS", "OK:NEW"):
            tag = last[4:] if last.startswith("ERR:") else ""
            raise Refusal(_fixed_remote_error(tag, "remote destination check failed"), 1)
        pre_existed = last == "OK:EXISTS"

        # 2. Upload the full release in ONE SSH call into private staging outside web-served directories.
        _upload_manifest(pin, stage_path, is_single_file, manifest)

        # 3. Verify staged hashes before touching live.
        staged_hashes = _hash_remote_tree(pin, stage_path, is_single_file)
        if is_single_file:
            staged_hashes = {slug: next(iter(staged_hashes.values()))}
        _verify_hashes(expected_hashes, staged_hashes, "staged")

        # 4. Atomically publish into live (same-FS rename / Linux renameat2 RENAME_EXCHANGE, cross-mount safe).
        swap_cmd = _build_publish_command(
            stage_root, parent_dir, stage_path, xfs_stage, live_path, backup_path, is_single_file
        )
        try:
            swap = site_ssh.run("ssh", [swap_cmd], timeout=REMOTE_TIMEOUT, pin=pin)
        except BaseException:
            msg = _recover_ambiguous_publish(
                pin, stage_root, parent_dir, stage_path, xfs_stage, xfs_rb,
                live_path, backup_path, is_single_file, pre_existed, expected_hashes, slug, [],
            )
            raise Refusal(msg, 1) from None
        swap_lines = [line.strip() for line in (swap.stdout or "").splitlines() if line.strip()]
        had_backup = "BACKED_UP" in swap_lines
        if swap.returncode != 0 or "PUBLISHED" not in swap_lines:
            msg = _recover_ambiguous_publish(
                pin, stage_root, parent_dir, stage_path, xfs_stage, xfs_rb,
                live_path, backup_path, is_single_file, pre_existed, expected_hashes, slug, swap_lines,
            )
            raise Refusal(msg, 1)
        published = True

        # 5. Independent read-back verification on the final live path; ANY exception triggers rollback.
        try:
            live_hashes = _hash_remote_tree(pin, live_path, is_single_file)
            _verify_hashes(expected_hashes, live_hashes, "read-back")
        except BaseException as verify_err:
            rb_ok = _rollback_live(
                pin, stage_root, parent_dir, live_path, backup_path, xfs_rb, is_single_file, had_backup
            )
            if isinstance(verify_err, Refusal):
                if not rb_ok:
                    raise Refusal(f"{verify_err}; rollback also failed (backup at {backup_path})", 1) from None
                raise
            if not rb_ok:
                raise Refusal(f"final read-back interrupted and rollback failed (backup at {backup_path})", 1) from None
            raise

        # 6. Verified: remove private backup now that live read-back matched byte for byte.
        qbackup = shlex.quote(backup_path)
        if had_backup:
            rm_bk = site_ssh.run("ssh", [f"rm -rf {qbackup} && [ ! -e {qbackup} ] && echo CLEANED"],
                                 timeout=REMOTE_TIMEOUT, pin=pin)
            if rm_bk.returncode != 0 or _last_line(rm_bk.stdout) != "CLEANED":
                raise Refusal(f"deployed release verified, but failed to remove backup at {backup_path}", 1)

        print(f"deployed: {kind}/{slug} -> {KINDS[kind]}/{slug} ({len(manifest)} file(s), read-back verified)", file=out)
        return 0
    except BaseException:
        primary_failed = True
        raise
    finally:
        cleanup_ok = False
        try:
            cleanup_done = site_ssh.run(
                "ssh",
                [f"rm -rf {shlex.quote(stage_path)} {shlex.quote(xfs_stage)} {shlex.quote(xfs_rb)}"],
                timeout=REMOTE_TIMEOUT,
                pin=pin,
            )
            cleanup_ok = cleanup_done.returncode == 0
        except (OSError, subprocess.SubprocessError):
            cleanup_ok = False
        lock_released = _release_lock(pin, lock_dir)
        if not primary_failed:
            if not cleanup_ok:
                raise Refusal(f"deployed release verified, but failed to clean staging path {stage_path}", 1)
            if not lock_released:
                raise Refusal(f"deployed release verified, but failed to release deploy lock at {lock_dir}", 1)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Deploy a WordPress theme, plugin, or MU-plugin to the pinned site with SHA-256 read-back."
    )
    parser.add_argument("--kind", required=True, choices=tuple(KINDS), help="Target WordPress code type")
    parser.add_argument("--slug", required=True, help="Target theme/plugin directory slug or MU-plugin .php filename")
    parser.add_argument("--source", required=True, help="Local file (mu-plugin) or directory (theme/plugin) inside the repo")
    parser.add_argument("--dry-run", action="store_true", help="Validate pin and local files and print planned transfers without SSH")
    parser.add_argument("--yes", action="store_true", help="Confirm live upload to the pinned WordPress site")
    return parser


def main(argv: list[str] | None = None, *, root: Path = ROOT, out=None, err=None) -> int:
    out = out if out is not None else sys.stdout
    err = err if err is not None else sys.stderr
    args = build_parser().parse_args(argv)
    try:
        slug = _validate_slug(args.kind, args.slug)
        pin = _load_pin(root=root)
        manifest = collect_manifest(args.kind, slug, args.source, root=root)
        dest_rel = f"{KINDS[args.kind]}/{slug}"
        if args.dry_run:
            print(f"dry-run: site={pin['url']} destination={dest_rel} files={len(manifest)}", file=out)
            for rel, (data, sha) in manifest.items():
                print(f"  {rel} ({len(data)} bytes, sha256={sha})", file=out)
            return 0
        if not args.yes:
            raise Refusal("live deploy requires --yes (run with --dry-run to preview planned transfers)", 2)
        return deploy_live(pin, args.kind, slug, manifest, out)
    except Refusal as error:
        _say(err, str(error))
        return error.code


if __name__ == "__main__":
    raise SystemExit(main())
