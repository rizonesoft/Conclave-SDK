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
    "import ctypes, errno, os, platform, sys; "
    "a, b = os.fsencode(sys.argv[1]), os.fsencode(sys.argv[2]); "
    "libc = ctypes.CDLL('libc.so.6', use_errno=True); "
    "fn = getattr(libc, 'renameat2', None); "
    "m = platform.machine().lower(); "
    "nr = {'x86_64': 316, 'amd64': 316, 'aarch64': 276, 'arm64': 276}.get(m); "
    "rc = fn(-100, a, -100, b, 2) if fn is not None else (libc.syscall(nr, -100, a, -100, b, 2) if nr else -1); "
    "err = ctypes.get_errno() if rc != 0 else 0; "
    "sys.exit(0 if rc == 0 else (18 if err == errno.EXDEV else 1))"
)
_REPLACE_PY = (
    "import errno, os, sys\n"
    "try:\n"
    "    os.replace(sys.argv[1], sys.argv[2])\n"
    "except OSError as e:\n"
    "    sys.exit(18 if e.errno == errno.EXDEV else 1)\n"
)
_STAT_ID_PY = (
    "import os, stat, sys; "
    "st = os.lstat(sys.argv[1]); "
    "print(f'{st.st_dev}:{st.st_ino}:{stat.S_IMODE(st.st_mode):o}')"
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


def _acquire_lock(pin: dict, stage_root: str, kind: str, slug: str, owner: str = "") -> str:
    lock_dir = f"{stage_root}/lock-{kind}-{slug}.d"
    qroot = shlex.quote(stage_root)
    qlock = shlex.quote(lock_dir)
    mark = f" && mkdir {shlex.quote(lock_dir + '/' + owner)}" if owner else ""
    cmd = (
        f"umask 077 && "
        f"if [ -L {qroot} ]; then echo ERR:stage-symlink; exit 1; fi; "
        f"if [ -e {qroot} ] && [ ! -d {qroot} ]; then echo ERR:type; exit 1; fi; "
        f"mkdir -p {qroot} && chmod 0700 {qroot} && mkdir {qlock}{mark} && echo LOCKED"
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


def _checked_dir_copy(src: str, dst: str, tmp_tar: str, final_mode: str) -> str:
    """Copy directory `src` into new directory `dst` via a two-step tar archive so both producer and extractor exit codes are checked."""
    qsrc = shlex.quote(src)
    qdst = shlex.quote(dst)
    qtar = shlex.quote(tmp_tar)
    return (
        f"umask 077 && rm -rf {qdst} {qtar} && mkdir -m 0700 {qdst} && "
        f"tar -cf {qtar} -C {qsrc} . && "
        f"(cd {qdst} && umask 022 && tar -xf {qtar}) && "
        f"rm -f {qtar} && chmod {final_mode} {qdst}"
    )


def _build_publish_command(
    stage_path: str,
    swap_path: str,
    live_path: str,
    backup_tmp: str,
    backup_path: str,
    tmp_tar: str,
    is_single_file: bool,
    orig_mode: str | None = None,
    pub_pid_path: str | None = None,
) -> str:
    """Build a remote publish command that tries direct atomic rename/renameat2 from private `$HOME/.conclave-deploy` first.

    On same-mount hosts, zero staging files are ever created inside the served WordPress tree. Only when the kernel
    returns `EXDEV` (exit code 18, covering both separate filesystems and Linux bind mounts) does publication copy
    `stage_path` to a private sibling beside `live_path` and atomically `os.replace` / `renameat2(RENAME_EXCHANGE)` it.
    Backups are written to `backup_tmp` and promoted atomically to `backup_path` only after full copy succeeds.
    """
    qstage = shlex.quote(stage_path)
    qswap = shlex.quote(swap_path)
    qlive = shlex.quote(live_path)
    qbtmp = shlex.quote(backup_tmp)
    qbackup = shlex.quote(backup_path)
    qtar = shlex.quote(tmp_tar)
    qexchange = shlex.quote(_RENAME_EXCHANGE_PY)
    qreplace = shlex.quote(_REPLACE_PY)
    restore_dir_mode = orig_mode if (orig_mode and orig_mode.isdigit()) else "0755"
    pid_prefix = ""
    if pub_pid_path:
        qpid = shlex.quote(pub_pid_path)
        pid_prefix = f"printf '%s\\n' \"$$\" > {qpid}; trap 'rm -f {qpid}' EXIT; "

    if is_single_file:
        return (
            f"{pid_prefix}"
            f"if [ -e {qlive} ]; then "
            f"  if cp -p {qlive} {qbtmp} && python3 -c {qreplace} {qbtmp} {qbackup}; then "
            f"    echo BACKED_UP; "
            f"  else "
            f"    rm -f {qbtmp}; echo ERR:backup; exit 1; "
            f"  fi; "
            f"fi; "
            f"python3 -c {qreplace} {qstage} {qlive}; rc=$?; "
            f"if [ $rc -eq 0 ]; then "
            f"  echo PUBLISHED; "
            f"elif [ $rc -eq 18 ]; then "
            f"  umask 077 && cp -p {qstage} {qswap} && chmod 0644 {qswap} && "
            f"  python3 -c {qreplace} {qswap} {qlive} && echo PUBLISHED || "
            f"  {{ rm -f {qswap}; echo ERR:publish; exit 1; }}; "
            f"else "
            f"  echo ERR:publish; exit 1; "
            f"fi"
        )

    prep_swap = _checked_dir_copy(stage_path, swap_path, tmp_tar, "0755")
    copy_backup = _checked_dir_copy(swap_path, backup_tmp, tmp_tar, "0700")
    return (
        f"{pid_prefix}"
        f"if [ -e {qlive} ]; then "
        f"  python3 -c {qexchange} {qstage} {qlive}; rc=$?; "
        f"  if [ $rc -eq 0 ]; then "
        f"    if python3 -c {qreplace} {qstage} {qbackup}; then "
        f"      echo BACKED_UP; echo PUBLISHED; "
        f"    else "
        f"      if python3 -c {qexchange} {qstage} {qlive}; then echo RESTORED; else echo ERR:restore; fi; "
        f"      echo ERR:backup; exit 1; "
        f"    fi; "
        f"  elif [ $rc -eq 18 ]; then "
        f"    ({prep_swap}) || {{ rm -rf {qswap} {qtar}; echo ERR:publish; exit 1; }}; "
        f"    if python3 -c {qexchange} {qswap} {qlive}; then "
        f"      chmod 0700 {qswap}; "
        f"      if ({copy_backup}) && python3 -c {qreplace} {qbtmp} {qbackup}; then "
        f"        rm -rf {qswap}; echo BACKED_UP; echo PUBLISHED; "
        f"      else "
        f"        rm -rf {qbtmp} {qtar}; chmod {restore_dir_mode} {qswap}; "
        f"        if python3 -c {qexchange} {qswap} {qlive}; then rm -rf {qswap}; echo RESTORED; "
        f"        else echo ERR:restore; fi; "
        f"        echo ERR:backup; exit 1; "
        f"      fi; "
        f"    else "
        f"      rm -rf {qswap}; echo ERR:exchange; exit 1; "
        f"    fi; "
        f"  else "
        f"    echo ERR:exchange; exit 1; "
        f"  fi; "
        f"else "
        f"  python3 -c {qreplace} {qstage} {qlive}; rc=$?; "
        f"  if [ $rc -eq 0 ]; then "
        f"    echo PUBLISHED; "
        f"  elif [ $rc -eq 18 ]; then "
        f"    ({prep_swap}) && python3 -c {qreplace} {qswap} {qlive} && echo PUBLISHED || "
        f"    {{ rm -rf {qswap} {qtar}; echo ERR:publish; exit 1; }}; "
        f"  else "
        f"    echo ERR:publish; exit 1; "
        f"  fi; "
        f"fi"
    )


def _rollback_live(
    pin: dict,
    live_path: str,
    backup_path: str,
    rb_swap: str,
    tmp_tar: str,
    is_single_file: bool,
    had_backup: bool,
    orig_mode: str | None = None,
) -> bool:
    """Atomically restore complete `backup_path` onto `live_path` preserving `orig_mode`, or remove new `live_path`."""
    qlive = shlex.quote(live_path)
    qbackup = shlex.quote(backup_path)
    qrb = shlex.quote(rb_swap)
    qexchange = shlex.quote(_RENAME_EXCHANGE_PY)
    qreplace = shlex.quote(_REPLACE_PY)
    restore_dir_mode = orig_mode if (orig_mode and orig_mode.isdigit()) else "0755"
    if not had_backup:
        rb_cmd = f"rm -rf {qlive} && [ ! -e {qlive} ] && echo ROLLED_BACK"
    elif is_single_file:
        rb_cmd = (
            f"python3 -c {qreplace} {qbackup} {qlive}; rc=$?; "
            f"if [ $rc -eq 0 ]; then echo ROLLED_BACK; "
            f"elif [ $rc -eq 18 ]; then "
            f"  umask 077 && cp -p {qbackup} {qrb} && python3 -c {qreplace} {qrb} {qlive} && rm -f {qbackup} && echo ROLLED_BACK; "
            f"else exit 1; fi"
        )
    else:
        prep_rb = _checked_dir_copy(backup_path, rb_swap, tmp_tar, restore_dir_mode)
        rb_cmd = (
            f"if [ -e {qlive} ]; then "
            f"  python3 -c {qexchange} {qbackup} {qlive}; rc=$?; "
            f"  if [ $rc -eq 0 ]; then rm -rf {qbackup} && echo ROLLED_BACK; "
            f"  elif [ $rc -eq 18 ]; then "
            f"    ({prep_rb}) && python3 -c {qexchange} {qrb} {qlive} && rm -rf {qrb} {qbackup} && echo ROLLED_BACK; "
            f"  else exit 1; fi; "
            f"else "
            f"  python3 -c {qreplace} {qbackup} {qlive}; rc=$?; "
            f"  if [ $rc -eq 0 ]; then echo ROLLED_BACK; "
            f"  elif [ $rc -eq 18 ]; then "
            f"    ({prep_rb}) && python3 -c {qreplace} {qrb} {qlive} && rm -rf {qbackup} && echo ROLLED_BACK; "
            f"  else exit 1; fi; "
            f"fi"
        )
    try:
        rb = site_ssh.run("ssh", [rb_cmd], timeout=REMOTE_TIMEOUT, pin=pin)
        return rb.returncode == 0 and _last_line(rb.stdout) == "ROLLED_BACK"
    except (OSError, subprocess.SubprocessError):
        return False


def _recover_ambiguous_publish(
    pin: dict,
    stage_path: str,
    swap_path: str,
    rb_swap: str,
    live_path: str,
    backup_path: str,
    tmp_tar: str,
    is_single_file: bool,
    pre_existed: bool,
    orig_dev_ino: str | None,
    orig_mode: str | None,
    swap_lines: list[str],
    pub_pid_path: str | None = None,
) -> tuple[str, bool]:
    """Determine actual remote state using pre-publish inode identity (`orig_dev_ino`) and recover before reporting.

    Because `os.replace` and `renameat2(RENAME_EXCHANGE)` move inodes atomically, comparing the current `dev:ino`
    of `live_path`, `stage_path`, and `swap_path` against `orig_dev_ino` distinguishes pre-swap interruption from
    post-swap interruption with zero hash ambiguity. Returns `(message, preserve_recovery_paths)`.
    """
    if "ERR:exchange" in swap_lines and "BACKED_UP" not in swap_lines:
        return _fixed_remote_error("exchange", "atomic directory exchange failed"), False
    qbackup = shlex.quote(backup_path)
    qlive = shlex.quote(live_path)
    qstage = shlex.quote(stage_path)
    qswap = shlex.quote(swap_path)
    qstat = shlex.quote(_STAT_ID_PY)
    qexchange = shlex.quote(_RENAME_EXCHANGE_PY)
    restore_dir_mode = orig_mode if (orig_mode and orig_mode.isdigit()) else "0755"
    quiesce = ""
    if pub_pid_path:
        qpid = shlex.quote(pub_pid_path)
        quiesce = (
            f"if [ -f {qpid} ]; then "
            f"  pid=$(cat {qpid} 2>/dev/null); "
            f"  if [ -n \"$pid\" ] && kill -0 \"$pid\" 2>/dev/null; then "
            f"    kill -TERM \"$pid\" 2>/dev/null; sleep 1; "
            f"    if kill -0 \"$pid\" 2>/dev/null; then kill -KILL \"$pid\" 2>/dev/null; sleep 1; fi; "
            f"    if kill -0 \"$pid\" 2>/dev/null; then echo PUB_ALIVE; exit 0; fi; "
            f"  fi; "
            f"  rm -f {qpid}; "
            f"fi; "
        )
    probe_cmd = (
        f"{quiesce}"
        f"if [ -e {qbackup} ]; then echo HAS_BACKUP; else echo NO_BACKUP; fi; "
        f"if [ -e {qlive} ]; then printf 'LIVE_ID:%s\\n' \"$(python3 -c {qstat} {qlive})\"; else echo NO_LIVE; fi; "
        f"if [ -e {qstage} ]; then printf 'STAGE_ID:%s\\n' \"$(python3 -c {qstat} {qstage})\"; else echo NO_STAGE; fi; "
        f"if [ -e {qswap} ]; then printf 'SWAP_ID:%s\\n' \"$(python3 -c {qstat} {qswap})\"; else echo NO_SWAP; fi"
    )
    try:
        probe = site_ssh.run("ssh", [probe_cmd], timeout=REMOTE_TIMEOUT, pin=pin)
    except (OSError, subprocess.SubprocessError):
        return f"publish outcome uncertain (could not verify live state at {live_path})", True
    probe_lines = [line.strip() for line in (probe.stdout or "").splitlines() if line.strip()]
    if "PUB_ALIVE" in probe_lines:
        return f"publish outcome uncertain (remote publisher still active for {live_path})", True
    if probe.returncode != 0 or not any(line in ("HAS_BACKUP", "NO_BACKUP") for line in probe_lines):
        return f"publish outcome uncertain (could not verify live state at {live_path})", True

    def _dev_ino(prefix: str) -> str | None:
        for line in probe_lines:
            if line.startswith(prefix):
                parts = line[len(prefix):].split(":")
                if len(parts) >= 2 and parts[0] and parts[1]:
                    return f"{parts[0]}:{parts[1]}"
        return None

    has_backup = "HAS_BACKUP" in probe_lines
    live_id = _dev_ino("LIVE_ID:")
    stage_id = _dev_ino("STAGE_ID:")
    swap_id = _dev_ino("SWAP_ID:")

    # 1. If the original live inode is STILL at live_path, the replace/exchange NEVER occurred!
    #    Safe to clean incoming staging/swap (even if partially extracted) without touching live_path.
    if pre_existed and orig_dev_ino and live_id == orig_dev_ino:
        if has_backup:
            try:
                site_ssh.run("ssh", [f"rm -rf {qbackup}"], timeout=REMOTE_TIMEOUT, pin=pin)
            except (OSError, subprocess.SubprocessError):
                pass
        return "failed to publish staged release (previous release inode verified untouched)", False

    # 2. First install: remove any unverified live path.
    if not pre_existed:
        if live_id is not None:
            if _rollback_live(pin, live_path, backup_path, rb_swap, tmp_tar, is_single_file, False, orig_mode):
                return "failed to publish new release (unverified live path removed)", False
            return f"publish outcome uncertain; could not remove unverified live path at {live_path}", True
        return "failed to publish new release (live path absent)", False

    # 3. Complete backup exists (promoted atomically from backup_tmp only after full copy): restore with orig_mode.
    if has_backup:
        if _rollback_live(pin, live_path, backup_path, rb_swap, tmp_tar, is_single_file, True, orig_mode):
            return "publish failed or acknowledgement lost; rolled back to previous release", False
        return f"publish failed and rollback could not be verified (backup at {backup_path})", True

    # 4. Existing directory update interrupted between renameat2 and backup promotion:
    #    restore ONLY the path whose inode matches orig_dev_ino (never an incoming partial tree!).
    if not is_single_file and orig_dev_ino and live_id is not None:
        if stage_id == orig_dev_ino:
            unswap_cmd = f"python3 -c {qexchange} {qstage} {qlive} && rm -rf {qstage} && echo ROLLED_BACK"
            try:
                unswap = site_ssh.run("ssh", [unswap_cmd], timeout=REMOTE_TIMEOUT, pin=pin)
                if unswap.returncode == 0 and _last_line(unswap.stdout) == "ROLLED_BACK":
                    return "publish interrupted after exchange; rolled back to previous release", False
            except (OSError, subprocess.SubprocessError):
                pass
            return f"publish interrupted after exchange and rollback failed (previous release at {stage_path})", True
        if swap_id == orig_dev_ino:
            unswap_cmd = (
                f"chmod {restore_dir_mode} {qswap} && python3 -c {qexchange} {qswap} {qlive} && "
                f"rm -rf {qswap} && echo ROLLED_BACK"
            )
            try:
                unswap = site_ssh.run("ssh", [unswap_cmd], timeout=REMOTE_TIMEOUT, pin=pin)
                if unswap.returncode == 0 and _last_line(unswap.stdout) == "ROLLED_BACK":
                    return "publish interrupted after exchange; rolled back to previous release", False
            except (OSError, subprocess.SubprocessError):
                pass
            return f"publish interrupted after exchange and rollback failed (previous release at {swap_path})", True

    return f"publish outcome uncertain; verify live release at {live_path}", True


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
    backup_tmp = f"{stage_root}/backup-{slug}-{token}.tmp"
    backup_path = f"{stage_root}/backup-{slug}-{token}"
    tmp_tar = f"{stage_root}/copy-{slug}-{token}.tar"
    swap_path = f"{parent_dir}/.conclave-swap-{token}.tmp" if is_single_file else f"{parent_dir}/.conclave-swap-{token}"
    rb_swap = f"{parent_dir}/.conclave-rb-{token}.tmp" if is_single_file else f"{parent_dir}/.conclave-rb-{token}"
    expected_hashes = {rel: sha for rel, (_, sha) in manifest.items()}

    lock_dir = _acquire_lock(pin, stage_root, kind, slug)
    pub_pid_path = f"{lock_dir}/publish.pid"
    had_backup = False
    primary_failed = False
    preserve_recovery_paths = False
    try:
        # 1. Verify wp-content and parent directory, and record existing live inode + mode before any write.
        qcontent = shlex.quote(wp_content)
        qparent = shlex.quote(parent_dir)
        qlive = shlex.quote(live_path)
        qstat = shlex.quote(_STAT_ID_PY)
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
            f"if [ -e {qlive} ]; then printf 'OK:EXISTS:%s\\n' \"$(python3 -c {qstat} {qlive})\"; else echo OK:NEW; fi"
        )
        done = site_ssh.run("ssh", [precheck], timeout=REMOTE_TIMEOUT, pin=pin)
        last = _last_line(done.stdout)
        orig_dev_ino: str | None = None
        orig_mode: str | None = None
        if done.returncode == 0 and last == "OK:NEW":
            pre_existed = False
        elif done.returncode == 0 and last.startswith("OK:EXISTS:"):
            parts = last[len("OK:EXISTS:"):].split(":")
            if len(parts) != 3 or not all(parts):
                raise Refusal("remote destination check failed", 1)
            pre_existed = True
            orig_dev_ino = f"{parts[0]}:{parts[1]}"
            orig_mode = parts[2]
        else:
            tag = last[4:] if last.startswith("ERR:") else ""
            raise Refusal(_fixed_remote_error(tag, "remote destination check failed"), 1)

        # 2. Upload the full release in ONE SSH call into private staging outside web-served directories.
        _upload_manifest(pin, stage_path, is_single_file, manifest)

        # 3. Verify staged hashes before touching live.
        staged_hashes = _hash_remote_tree(pin, stage_path, is_single_file)
        if is_single_file:
            staged_hashes = {slug: next(iter(staged_hashes.values()))}
        _verify_hashes(expected_hashes, staged_hashes, "staged")

        # 4. Atomically publish into live (direct private rename/renameat2 first, EXDEV sibling fallback).
        swap_cmd = _build_publish_command(
            stage_path, swap_path, live_path, backup_tmp, backup_path, tmp_tar, is_single_file, orig_mode, pub_pid_path
        )
        try:
            swap = site_ssh.run("ssh", [swap_cmd], timeout=REMOTE_TIMEOUT, pin=pin)
        except BaseException:
            msg, preserve_recovery_paths = _recover_ambiguous_publish(
                pin, stage_path, swap_path, rb_swap, live_path, backup_path, tmp_tar,
                is_single_file, pre_existed, orig_dev_ino, orig_mode, [], pub_pid_path,
            )
            raise Refusal(msg, 1) from None
        swap_lines = [line.strip() for line in (swap.stdout or "").splitlines() if line.strip()]
        had_backup = "BACKED_UP" in swap_lines
        if swap.returncode != 0 or "PUBLISHED" not in swap_lines:
            msg, preserve_recovery_paths = _recover_ambiguous_publish(
                pin, stage_path, swap_path, rb_swap, live_path, backup_path, tmp_tar,
                is_single_file, pre_existed, orig_dev_ino, orig_mode, swap_lines, pub_pid_path,
            )
            raise Refusal(msg, 1)

        # 5. Independent read-back verification on the final live path; ANY exception triggers mode-preserving rollback.
        try:
            live_hashes = _hash_remote_tree(pin, live_path, is_single_file)
            _verify_hashes(expected_hashes, live_hashes, "read-back")
        except BaseException as verify_err:
            rb_ok = _rollback_live(pin, live_path, backup_path, rb_swap, tmp_tar, is_single_file, had_backup, orig_mode)
            if not rb_ok:
                preserve_recovery_paths = True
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
        cleanup_paths = [backup_tmp, tmp_tar, rb_swap]
        if not preserve_recovery_paths:
            cleanup_paths.extend([stage_path, swap_path, pub_pid_path])
        try:
            cleanup_done = site_ssh.run(
                "ssh",
                ["rm -rf " + " ".join(shlex.quote(p) for p in cleanup_paths)],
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


def tree_digest(manifest: dict[str, tuple[bytes, str]]) -> str:
    """Hash the complete, byte-sorted GNU sha256sum inventory, relative to the plugin root."""
    if any(any(c in name for c in "\\\n\r") for name in manifest):
        raise Refusal("unsupported inventory name", 2)
    lines = "".join(f"{manifest[name][1]}  ./{name}\n" for name in sorted(manifest))
    return hashlib.sha256(lines.encode()).hexdigest()


def deploy_native(pin: dict, slug: str, manifest: dict[str, tuple[bytes, str]], previous: str, out) -> int:
    """Stage privately, then rename on the destination mount. Keep both releases privately."""
    if previous != "absent" and not HEX64.fullmatch(previous):
        raise Refusal("expected absent or the previous plugin inventory SHA-256", 2)
    expected = tree_digest(manifest)
    wp, content, parent = _verify_remote_layout(pin, "plugin")
    root = f"{_remote_home(pin)}/{STAGE_DIR_NAME}"
    if _paths_overlap(root, wp):
        raise Refusal("staging overlaps served content", 1)
    live = f"{parent}/{slug}"
    token = secrets.token_hex(8)
    stage = f"{root}/release-{slug}-{token}"
    sibling = f"{parent}/.conclave-{token}"

    def run(script):
        return site_ssh.run("ssh", ["bash -c " + shlex.quote(script)], timeout=REMOTE_TIMEOUT, pin=pin)

    lock = _acquire_lock(pin, root, "plugin", slug, token)
    marker = shlex.quote(f"{lock}/{token}")
    # Recheck the entire previous tree in the publishing shell, then verify both sides of the rename.
    check = (
        f"set -eo pipefail; export LC_ALL=C; exec 8<{shlex.quote(lock)}; flock -w 60 8; test -d {marker}; "
        "digest() ( test ! -L \"$1\" || exit 1; if test ! -e \"$1\"; then echo absent; return; fi; "
        "cd \"$1\" || exit 1; bad=$(find . ! -type d ! -type f -print -quit) || exit 1; test -z \"$bad\" || exit 1; "
        "find . -type f -print0 | sort -z | xargs -0 -r sha256sum | sha256sum | awk '{print $1}' || exit 1; ); "
        f"test ! -L {shlex.quote(content)}; test ! -L {shlex.quote(parent)}; "
        f"live={shlex.quote(live)}; source={shlex.quote(stage)}; dir={shlex.quote(sibling)}; "
        'stage="$dir/tree"; test ! -L "$dir"; '
    )

    def pair(before, after):
        return f'a=$(digest "$live"); b=$(digest "$stage"); test "$a" = {before}; test "$b" = {after}; '

    def matches(first, second):
        result = run(check + pair(first, second) + "echo MATCH")
        return result.returncode == 0 and _last_line(result.stdout) == "MATCH"

    move = 'mv --no-copy -T ' + ("--no-clobber" if previous == "absent" else "--exchange")
    try:
        print(f"private={stage} swap={sibling} previous={previous} intended={expected}", file=out, flush=True)
        if not matches(previous, "absent"):
            raise Refusal("unexpected plugin or staging tree", 1)
        _upload_manifest(pin, stage, False, manifest)
        _verify_hashes({k: v[1] for k, v in manifest.items()}, _hash_remote_tree(pin, stage, False), "staged")
        # Bind mounts may report identical devices yet reject rename with EXDEV.
        prepare = 'mkdir -m 0700 "$dir"; cp -R "$source" "$stage"; chmod 0755 "$stage"; '
        if previous != "absent":
            prepare += 'cp -R "$live" "$source.previous"; test "$(digest "$source.previous")" = ' + previous + '; '
        try:
            run(check + pair(previous, "absent") + prepare + pair(previous, expected) + move + ' "$stage" "$live"')
        except (TimeoutError, subprocess.TimeoutExpired, OSError):
            pass  # A lost acknowledgement is resolved by inspecting both trees, never by repeating the move.
        if not matches(expected, previous):
            if previous != "absent":
                # A writer may have changed the old release in the instant before exchange.
                # Restore that exact displaced tree only while both sides still identify this exchange.
                recover = (
                    'a=$(digest "$live"); b=$(digest "$stage"); '
                    f'if test "$a" = {expected} && test "$b" != absent && test "$b" != {expected} && test "$b" != {previous}; then '
                    'test "$(digest "$live")" = "$a"; test "$(digest "$stage")" = "$b"; '
                    'mv --no-copy -T --exchange "$live" "$stage"; '
                    'test "$(digest "$live")" = "$b"; test "$(digest "$stage")" = "$a"; fi'
                )
                run(check + recover)
            raise Refusal(f"publish unconfirmed, inspect {stage}, {sibling} and {live}", 1)
        try:
            _verify_hashes({k: v[1] for k, v in manifest.items()}, _hash_remote_tree(pin, live, False), "read-back")
        except BaseException:
            run(check + pair(expected, previous) + move + ' "$live" "$stage"')
            if not matches(previous, expected):
                raise Refusal(f"rollback unconfirmed, inspect {sibling} and {live}", 1) from None
            run(check + pair(previous, expected) + 'rm -rf -- "$stage" && rmdir "$dir"')
            raise
        cleanup = 'rmdir "$dir"' if previous == "absent" else 'rm -rf -- "$stage" && rmdir "$dir"'
        result = run(check + pair(expected, previous) + cleanup)
        if result.returncode:
            raise Refusal(f"published, inspect recovery directory {sibling}", 1)
        print(f"verified {slug} files={len(manifest)} sha256={expected}", file=out)
        return 0
    finally:
        # Never unlink an inode still held by a disconnected publisher.
        quoted = shlex.quote(lock)
        try:
            released = run(f"exec 8<{quoted} && flock -n 8 && rmdir {marker} && rmdir {quoted}")
        except (TimeoutError, subprocess.TimeoutExpired, OSError):
            released = None
        if not released or released.returncode:
            raise Refusal(f"inspect deployment lock {lock}", 1)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Deploy a WordPress theme, plugin, or MU-plugin to the pinned site with SHA-256 read-back."
    )
    parser.add_argument("--kind", required=True, choices=tuple(KINDS), help="Target WordPress code type")
    parser.add_argument("--slug", required=True, help="Target theme/plugin directory slug or MU-plugin .php filename")
    parser.add_argument("--source", required=True, help="Local file (mu-plugin) or directory (theme/plugin) inside the repo")
    parser.add_argument("--native-from", help="GNU mv plugin deployment from absent or the previous inventory SHA-256")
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
        if args.native_from is not None:
            if args.kind != "plugin" or (args.native_from != "absent" and not HEX64.fullmatch(args.native_from)):
                raise Refusal("--native-from needs a plugin and absent or a previous SHA-256", 2)
            print(f"inventory={tree_digest(manifest)}", file=out)
        if args.dry_run:
            print(f"dry-run: site={pin['url']} destination={dest_rel} files={len(manifest)}", file=out)
            for rel, (data, sha) in manifest.items():
                print(f"  {rel} ({len(data)} bytes, sha256={sha})", file=out)
            return 0
        if not args.yes:
            raise Refusal("live deploy requires --yes (run with --dry-run to preview planned transfers)", 2)
        if args.native_from is not None:
            return deploy_native(pin, slug, manifest, args.native_from, out)
        return deploy_live(pin, args.kind, slug, manifest, out)
    except Refusal as error:
        _say(err, str(error))
        return error.code


if __name__ == "__main__":
    raise SystemExit(main())
