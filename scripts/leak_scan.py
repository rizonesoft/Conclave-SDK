"""Pre-push leak scanner: gitleaks secrets + deny-list strings over commit ranges.

Usage:
    python scripts/leak_scan.py --range <old>..<new>
    python scripts/leak_scan.py --range <old>..<new> --deny-list .private/deny-list.txt
    python scripts/leak_scan.py --full-history
    python scripts/leak_scan.py --pre-push <remote_name> <remote_url>
    python scripts/leak_scan.py --install-hook

Exits 0 when clean, 1 when any finding is reported or gitleaks is missing/too old,
2 on a usage, policy, IO, or scan error.
Findings name the commit, opaque location (file#N or message), and kind, never the
matched text, raw filename, raw ref name, or deny-list entry.
"""
import argparse
import json
import math
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib
from urllib.parse import urlparse

MINIMUM_GITLEAKS_VERSION = (8, 19, 0)
MINIMUM_GITLEAKS_MAJOR = 8
TRUSTED_GITLEAKS_CONFIG = "[extend]\nuseDefault = true\n"

_GIT_OCTAL_RE = re.compile(rb"\\([0-3][0-7]{2})")
_GIT_SIMPLE_ESCAPES = {ord("n"): b"\n", ord("t"): b"\t", ord("\\"): b"\\", ord('"'): b'"'}
_OVERLAY_SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*$")
_GIT_ENV_STRIP = (
    "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR", "GIT_PREFIX",
    "GIT_SUPER_PREFIX",
)


def _git_unquote(name):
    """Decode Git's C-style quoted filename to a str."""
    def _replace_octal(m):
        return bytes([int(m.group(1), 8)])
    raw = name.encode("utf-8")
    raw = _GIT_OCTAL_RE.sub(_replace_octal, raw)
    out = bytearray()
    i = 0
    while i < len(raw):
        if raw[i] == ord("\\") and i + 1 < len(raw) and raw[i + 1] in _GIT_SIMPLE_ESCAPES:
            out.extend(_GIT_SIMPLE_ESCAPES[raw[i + 1]])
            i += 2
        else:
            out.append(raw[i])
            i += 1
    return out.decode("utf-8", "replace")


def _clean_git_env(env=None):
    """Copy env with repository-local Git variables removed and replacement refs disabled."""
    cleaned = dict(os.environ if env is None else env)
    for key in _GIT_ENV_STRIP:
        cleaned.pop(key, None)
    cleaned["GIT_NO_REPLACE_OBJECTS"] = "1"
    return cleaned


def _is_link_or_reparse(path):
    """True when path is a symlink or a Windows NTFS reparse point (junction); never follows target."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return bool(attrs & reparse)


def _has_redirected_ancestor(path, stop_at=None):
    """True if path or any existing ancestor component down from stop_at is a symlink or reparse point."""
    cur = os.path.abspath(path)
    stop_norm = os.path.normcase(os.path.abspath(stop_at)) if stop_at else None
    seen = set()
    while cur and cur not in seen:
        seen.add(cur)
        if _is_link_or_reparse(cur):
            return True
        if stop_norm and os.path.normcase(cur) == stop_norm:
            break
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return False


def _find_on_path(name):
    """Locate an executable strictly from absolute PATH entries, never from CWD or relative entries."""
    exts = [""]
    if os.name == "nt":
        exts = [e for e in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(os.pathsep) if e]
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        entry = entry.strip().strip('"')
        if not entry or entry == "." or not os.path.isabs(entry):
            continue
        for ext in exts:
            cand = os.path.join(entry, name + ext)
            if os.path.isfile(cand) and (os.name == "nt" or os.access(cand, os.X_OK)):
                return cand
    return None


def _find_git():
    """Locate git strictly from absolute PATH entries, never from CWD."""
    return _find_on_path("git")


def _find_gitleaks():
    """Locate gitleaks strictly from absolute PATH entries, never from CWD."""
    return _find_on_path("gitleaks")


def _parse_gitleaks_version(version_str):
    """Parse a gitleaks version string into (major, minor, patch), or None."""
    match = re.match(r"v?(\d+)\.(\d+)(?:\.(\d+))?", version_str.strip())
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3) or 0))


def _check_gitleaks_version(gitleaks_exe):
    """Verify gitleaks is at least MINIMUM_GITLEAKS_VERSION. Returns True if OK."""
    result = _run([gitleaks_exe, "version"])
    if result.returncode != 0:
        return False
    version_str = result.stdout.decode("utf-8", "replace").strip()
    parsed = _parse_gitleaks_version(version_str)
    if parsed is None:
        return False
    return parsed >= MINIMUM_GITLEAKS_VERSION


def _run(cmd, cwd=None, timeout=300, env=None, stdin_bytes=None):
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        return subprocess.run(
            cmd, cwd=cwd, capture_output=True, timeout=timeout,
            env=env, input=stdin_bytes, creationflags=no_window,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 124, b"", b"timeout\n")
    except FileNotFoundError:
        return subprocess.CompletedProcess(cmd, 127, b"", b"not found\n")
    except OSError:
        return subprocess.CompletedProcess(cmd, 126, b"", b"os error\n")


def _is_path_inside_root(candidate, root):
    """True when candidate resolves to root itself or any descendant beneath root (volume-root safe)."""
    real_root = os.path.normcase(os.path.realpath(root))
    real_cand = os.path.normcase(os.path.realpath(candidate))
    try:
        return os.path.commonpath([real_root, real_cand]) == real_root
    except ValueError:
        return False


def _check_tmpdir_outside_repo(root):
    """Return an error string if tempfile.gettempdir() resolves inside root, else None."""
    if _is_path_inside_root(tempfile.gettempdir(), root):
        return "temp directory is inside the worktree; set TMPDIR outside it"
    return None


def _read_baseline_ignore(git_exe, root, ignore_file=None):
    """Read trusted .gitleaksignore content from an explicit file or refs/remotes/origin/main.

    Returns (text, error). Legitimate absence returns ("", None); read failures return (None, reason).
    """
    if ignore_file is not None:
        if _has_redirected_ancestor(ignore_file):
            return None, "ignore file or ancestor is a link, refusing"
        if _is_path_inside_root(ignore_file, root):
            return None, "explicit ignore file inside checkout, refusing"
        try:
            st = os.lstat(ignore_file)
        except FileNotFoundError:
            return None, "explicit ignore file not found"
        except OSError:
            return None, "explicit ignore file inspection failed"
        if not stat.S_ISREG(st.st_mode):
            return None, "explicit ignore file is not a regular file"
        try:
            with open(ignore_file, "r", encoding="utf-8") as f:
                return f.read(), None
        except (OSError, UnicodeDecodeError):
            return None, "explicit ignore file unreadable"

    if not git_exe:
        return "", None

    env = _clean_git_env()
    ref_check = _run(
        [git_exe, "rev-parse", "--verify", "--quiet", "refs/remotes/origin/main"],
        cwd=root, env=env,
    )
    if ref_check.returncode == 1:
        return "", None
    if ref_check.returncode != 0:
        return None, "baseline ref check failed"

    tree_check = _run(
        [git_exe, "ls-tree", "refs/remotes/origin/main", "--", ".gitleaksignore"],
        cwd=root, env=env,
    )
    if tree_check.returncode != 0:
        return None, "baseline .gitleaksignore lookup failed"
    if not tree_check.stdout.strip():
        return "", None

    blob = _run(
        [git_exe, "cat-file", "-p", "refs/remotes/origin/main:.gitleaksignore"],
        cwd=root, env=env,
    )
    if blob.returncode != 0:
        return None, "baseline .gitleaksignore read failed"
    return blob.stdout.decode("utf-8", "replace"), None


def _create_trusted_gitleaks_dir(root, baseline_ignore):
    """Create a temp directory outside root holding trusted config.toml and gitleaksignore.

    Returns (tmp_dir, cfg_path, ign_path, error).
    """
    tmp_err = _check_tmpdir_outside_repo(root)
    if tmp_err:
        return None, None, None, tmp_err
    try:
        tmp_dir = tempfile.mkdtemp(prefix="leak-scan-")
    except OSError:
        return None, None, None, "temp directory creation failed"
    cfg_path = os.path.join(tmp_dir, "config.toml")
    ign_path = os.path.join(tmp_dir, "gitleaksignore")
    try:
        with open(cfg_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(TRUSTED_GITLEAKS_CONFIG)
        with open(ign_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(baseline_ignore)
    except OSError:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return None, None, None, "failed writing trusted gitleaks config"
    return tmp_dir, cfg_path, ign_path, None


def _cleanup_temp_dir(tmp_dir):
    """Remove tmp_dir cleanly, returning an error string on failure without raising."""
    if not tmp_dir:
        return None
    try:
        shutil.rmtree(tmp_dir)
    except OSError:
        return "temp directory cleanup failed"
    return None


def _parse_gitleaks_report(report_path, returncode):
    """Read and validate a gitleaks JSON report. Returns (items, error)."""
    try:
        with open(report_path, encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, FileNotFoundError, OSError):
        return [], f"gitleaks exited {returncode} but report unreadable"
    if not isinstance(data, list):
        return [], "gitleaks report is not a JSON array"
    return data, None


def _run_gitleaks_stdin(gitleaks_exe, cfg_path, ign_path, report_path, payload_bytes, cwd):
    """Run gitleaks stdin with trusted config and ignore file. Returns (items, error)."""
    if not payload_bytes:
        return [], None
    cmd = [
        gitleaks_exe, "stdin",
        "--config", cfg_path,
        "--gitleaks-ignore-path", ign_path,
        "--ignore-gitleaks-allow",
        "--redact",
        "--no-banner",
        "--report-format", "json",
        "--report-path", report_path,
    ]
    result = _run(cmd, cwd=cwd, timeout=300, stdin_bytes=payload_bytes)
    if result.returncode == 124:
        return [], "gitleaks stdin timed out"
    if result.returncode == 0:
        return [], None
    items, err = _parse_gitleaks_report(report_path, result.returncode)
    if err:
        return [], err
    if not items and result.returncode != 0:
        return [], f"gitleaks stdin exited {result.returncode} with no findings in report"
    return items, None


def scan_gitleaks(gitleaks_exe, root, range_spec, full_history=False, git_exe=None, ignore_file=None):
    """Run gitleaks git over the range with trusted config and baseline ignore.

    Returns (findings, error). findings is a list of (commit, file, kind) tuples.
    """
    if git_exe is None:
        git_exe = _find_git()
    baseline_ignore, ign_err = _read_baseline_ignore(git_exe, root, ignore_file=ignore_file)
    if ign_err:
        return [], ign_err

    tmp_dir, cfg_path, ign_path, tmp_err = _create_trusted_gitleaks_dir(root, baseline_ignore)
    if tmp_err:
        return [], tmp_err

    report_path = os.path.join(tmp_dir, "report.json")
    findings = []
    scan_err = None
    try:
        try:
            with open(report_path, "w", encoding="utf-8") as f:
                f.write("[]")
        except OSError:
            scan_err = "failed creating gitleaks report file"
            return [], scan_err

        git_dir = root
        if git_exe:
            gd_res = _run([git_exe, "rev-parse", "--absolute-git-dir"], cwd=root, env=_clean_git_env())
            if gd_res.returncode == 0 and gd_res.stdout.strip():
                git_dir = gd_res.stdout.decode("utf-8", "replace").strip()

        cmd = [
            gitleaks_exe, "git",
            "--config", cfg_path,
            "--gitleaks-ignore-path", ign_path,
            "--ignore-gitleaks-allow",
            "--redact",
            "--no-banner",
            "--report-format", "json",
            "--report-path", report_path,
        ]
        if full_history:
            cmd.extend(["--log-opts", "--all"])
        else:
            cmd.extend(["--log-opts", range_spec])
        cmd.append(git_dir)

        result = _run(cmd, cwd=tmp_dir, env=_clean_git_env(), timeout=600)
        if result.returncode == 124:
            scan_err = "gitleaks timed out"
        elif result.returncode != 0:
            items, err = _parse_gitleaks_report(report_path, result.returncode)
            if err:
                scan_err = err
            elif not items:
                scan_err = f"gitleaks exited {result.returncode} with no findings in report"
            else:
                for item in items:
                    commit = item.get("Commit", "unknown")[:12]
                    filepath = item.get("File", "unknown")
                    rule = item.get("RuleID", "unknown")
                    findings.append((commit, filepath, f"secret: {rule}"))
    finally:
        cleanup_err = _cleanup_temp_dir(tmp_dir)
        if cleanup_err and not scan_err:
            scan_err = cleanup_err

    return findings, scan_err


def _enumerate_commits(git_exe, root, range_spec):
    """Return (commits, error) for range_spec."""
    result = _run([git_exe, "rev-list", range_spec], cwd=root, env=_clean_git_env())
    if result.returncode != 0:
        return [], f"git rev-list failed (exit {result.returncode})"
    commits = [c.strip() for c in result.stdout.decode("utf-8", "replace").splitlines() if c.strip()]
    return commits, None


def _commit_dest_files(git_exe, root, commit):
    """Return ([(status, path), ...], error) for outgoing AMCRT files of commit."""
    res = _run(
        [git_exe, "diff-tree", "-m", "--root", "-r", "--no-commit-id",
         "--name-status", "-z", "--diff-filter=AMCRT", commit],
        cwd=root, env=_clean_git_env(),
    )
    if res.returncode != 0:
        return [], "file enumeration failed"
    raw = res.stdout
    tokens = [t.decode("utf-8", "replace") for t in raw.split(b"\x00") if t]
    out = []
    seen = set()
    i = 0
    while i < len(tokens):
        status = tokens[i]
        code = status[:1]
        if code in ("R", "C"):
            if i + 2 < len(tokens):
                dest = tokens[i + 2]
                if (code, dest) not in seen:
                    seen.add((code, dest))
                    out.append((code, dest))
                i += 3
            else:
                break
        else:
            if i + 1 < len(tokens):
                dest = tokens[i + 1]
                if (code, dest) not in seen:
                    seen.add((code, dest))
                    out.append((code, dest))
                i += 2
            else:
                break
    return out, None


def _files_with_nondefault_diff(git_exe, root, paths):
    """Return set of paths whose git diff attribute is unset (binary) or a custom driver."""
    if not paths:
        return set()
    res = _run(
        [git_exe, "check-attr", "-z", "diff", "--stdin"],
        cwd=root, env=_clean_git_env(),
        stdin_bytes=b"\x00".join(p.encode("utf-8") for p in paths) + b"\x00",
    )
    if res.returncode != 0:
        return set(paths)  # conservative: scan all on attr check failure
    parts = res.stdout.split(b"\x00")
    flagged = set()
    i = 0
    while i + 2 < len(parts):
        path = parts[i].decode("utf-8", "replace")
        val = parts[i + 2].decode("utf-8", "replace")
        if val not in ("unspecified", "set"):
            flagged.add(path)
        i += 3
    return flagged


def _extract_added_lines_by_file(git_exe, root, commit, pathspecs=None):
    """Run git diff-tree with --text --no-textconv --no-ext-diff and return ({path: [added_lines]}, error)."""
    cmd = [
        git_exe,
        "-c", "diff.mnemonicPrefix=false",
        "-c", "diff.noprefix=false",
        "diff-tree", "-m", "--root",
        "--diff-filter=AMCRT",
        "--no-color", "--no-textconv", "--no-ext-diff", "--text",
        "-p", "-U0", commit,
    ]
    if pathspecs:
        cmd.append("--")
        cmd.extend(pathspecs)
    res = _run(cmd, cwd=root, env=_clean_git_env())
    if res.returncode != 0:
        return {}, "diff failed"
    diff_text = res.stdout.decode("utf-8", "replace")
    by_file = {}
    current_file = None
    in_hunk = False
    for line in diff_text.split("\n"):
        if line.startswith("diff --git "):
            in_hunk = False
        elif not in_hunk and (line.startswith("+++ b/") or line.startswith('+++ "b/')):
            if line.startswith("+++ b/"):
                current_file = line[6:]
            else:
                current_file = _git_unquote(line[7:].rstrip('"'))
        elif not in_hunk and line.startswith("+++ /dev/null"):
            current_file = None
        elif line.startswith("@@"):
            in_hunk = True
        elif in_hunk and line.startswith("+"):
            key = current_file or "unknown"
            by_file.setdefault(key, []).append(line[1:])
    return by_file, None


def _looks_high_entropy_token(value):
    """True when value has the length, mixed character classes, and Shannon entropy of an opaque token."""
    if len(value) < 24:
        return False
    if any(ch in value for ch in ("/", "\\", " ", "\t")):
        return False
    if not (any(c.isdigit() for c in value) and any(c.isalpha() for c in value)):
        return False
    if re.search(r"\d{4}-\d{2}-\d{2}", value):
        return False
    counts = {}
    for ch in value:
        counts[ch] = counts.get(ch, 0) + 1
    n = len(value)
    entropy = -sum((cnt / n) * math.log2(cnt / n) for cnt in counts.values())
    return entropy >= 3.8


_COMMIT_MARKER = "\x1e__CONCLAVE_COMMIT__"
_COMMIT_HEADER_RE = re.compile(r"^\n?" + re.escape(_COMMIT_MARKER) + r"([0-9a-f]{40}|[0-9a-f]{64})$")
_STDIN_BATCH_MAX_BYTES = 512 * 1024
_STDIN_OVERLAP_CHARS = 256


def _iter_bounded_slices(text, max_bytes=_STDIN_BATCH_MAX_BYTES, overlap=_STDIN_OVERLAP_CHARS):
    """Yield slices of text whose UTF-8 encoding is at most max_bytes, preserving overlap across splits."""
    if len(text.encode("utf-8", "replace")) <= max_bytes:
        yield text
        return
    # Conservative character stride (UTF-8 is at most 4 bytes/char, ASCII is 1 byte/char)
    max_chars = max(overlap + 1, max_bytes // 4)
    start = 0
    n = len(text)
    while start < n:
        end = min(n, start + max_chars)
        yield text[start:end]
        if end >= n:
            break
        start = end - overlap


_STDIN_VERIFY_MAX_BYTES = 4096
_STDIN_VERIFY_MAX_RETRIES = 16


def _flush_stdin_batch(gitleaks_exe, cfg_path, ign_path, report_path, chunk_lines, chunk_meta, tmp_dir):
    """Run _run_gitleaks_stdin on a single bounded batch, returning ([(meta_item, rule), ...], error)."""
    if not chunk_lines:
        return [], None
    phys_lines = []
    phys_meta = []
    for line, m_item in zip(chunk_lines, chunk_meta):
        sub = line.split("\n")
        phys_lines.extend(sub)
        phys_meta.extend([m_item] * len(sub))
    payload = ("\n".join(phys_lines) + "\n").encode("utf-8", "replace")
    items, err = _run_gitleaks_stdin(
        gitleaks_exe, cfg_path, ign_path, report_path, payload, tmp_dir,
    )
    if err:
        return [], err
    out = []
    verified_spans = {}
    empty_ign = None
    retries_used = 0
    can_split = len(phys_lines) > 1 and len(payload) > _STDIN_VERIFY_MAX_BYTES
    for item in items:
        rule = item.get("RuleID", "unknown")
        start_no = int(item.get("StartLine", 1))
        end_no = int(item.get("EndLine", start_no))
        pos = max(0, min(len(phys_meta) - 1, start_no - 1))
        end_pos = max(pos, min(len(phys_meta) - 1, end_no - 1))
        if can_split:
            span_payload = ("\n".join(phys_lines[pos:end_pos + 1]) + "\n").encode("utf-8", "replace")
            if len(span_payload) <= _STDIN_VERIFY_MAX_BYTES:
                # gitleaks stdin reads fixed-size byte chunks (10 KiB+) and can split a line mid-token,
                # dropping trailing stopwords; re-check short intact spans standalone with an empty
                # ignore file (the batch already applied ign_path at original line coordinates).
                # Spans larger than _STDIN_VERIFY_MAX_BYTES or beyond the retry budget fail closed.
                span_key = (pos, end_pos)
                if span_key not in verified_spans and retries_used < _STDIN_VERIFY_MAX_RETRIES:
                    if empty_ign is None:
                        empty_ign = os.path.join(tmp_dir, ".gitleaksignore-verify")
                        try:
                            with open(empty_ign, "wb"):
                                pass
                        except OSError:
                            return [], "failed creating empty verify ignore file"
                    retries_used += 1
                    v_items, v_err = _run_gitleaks_stdin(
                        gitleaks_exe, cfg_path, empty_ign, report_path, span_payload, tmp_dir,
                    )
                    if v_err:
                        return [], v_err
                    verified_spans[span_key] = {vi.get("RuleID", "unknown") for vi in v_items}
                if span_key in verified_spans and rule not in verified_spans[span_key]:
                    continue
        out.append((phys_meta[pos], rule))
    return out, None


def _run_gitleaks_stdin_batched(gitleaks_exe, cfg_path, ign_path, report_path, lines, meta, tmp_dir):
    """Run _run_gitleaks_stdin in strictly bounded byte chunks, returning ([(meta_item, rule), ...], errors)."""
    results = []
    errors = []
    chunk_lines = []
    chunk_meta = []
    chunk_bytes = 0
    for line, meta_item in zip(lines, meta):
        for piece in _iter_bounded_slices(line, max_bytes=_STDIN_BATCH_MAX_BYTES):
            piece_len = len(piece.encode("utf-8", "replace")) + 1
            if chunk_lines and chunk_bytes + piece_len > _STDIN_BATCH_MAX_BYTES:
                hits, err = _flush_stdin_batch(
                    gitleaks_exe, cfg_path, ign_path, report_path, chunk_lines, chunk_meta, tmp_dir,
                )
                if err:
                    errors.append(err)
                else:
                    results.extend(hits)
                chunk_lines.clear()
                chunk_meta.clear()
                chunk_bytes = 0
            chunk_lines.append(piece)
            chunk_meta.append(meta_item)
            chunk_bytes += piece_len
    if chunk_lines:
        hits, err = _flush_stdin_batch(
            gitleaks_exe, cfg_path, ign_path, report_path, chunk_lines, chunk_meta, tmp_dir,
        )
        if err:
            errors.append(err)
        else:
            results.extend(hits)
    return results, errors


def _bulk_commit_messages(git_exe, root, range_spec, env):
    """Return ({commit: message_text}, error) for all commits in range_spec."""
    res = _run(
        [git_exe, "log", "-z", f"--format={_COMMIT_MARKER}%H%n%B", range_spec],
        cwd=root, env=env,
    )
    if res.returncode != 0:
        return {}, "message read failed"
    messages = {}
    for rec in res.stdout.split(b"\x00"):
        if not rec:
            continue
        text = rec.decode("utf-8", "replace")
        first_nl = text.find("\n")
        if first_nl < 0:
            header, body = text, ""
        else:
            header, body = text[:first_nl], text[first_nl + 1:]
        m = _COMMIT_HEADER_RE.match(header)
        if m:
            messages[m.group(1)] = body
    return messages, None


def _bulk_merge_commits(git_exe, root, range_spec, env):
    """Return (set_of_merge_commits, error) for range_spec."""
    res = _run([git_exe, "rev-list", "--parents", range_spec], cwd=root, env=env)
    if res.returncode != 0:
        return set(), "parent lookup failed"
    merges = set()
    for line in res.stdout.decode("utf-8", "replace").splitlines():
        parts = line.strip().split()
        if len(parts) > 2:
            merges.add(parts[0])
    return merges, None


def _bulk_dest_files(git_exe, root, range_spec, env):
    """Return ({commit: [(code, path), ...]}, error) for outgoing AMCRT files in range_spec."""
    res = _run(
        [git_exe, "log", "-m", "--root", "--name-status", "-z",
         "--diff-filter=AMCRT", f"--format={_COMMIT_MARKER}%H", range_spec],
        cwd=root, env=env,
    )
    if res.returncode != 0:
        return {}, "file enumeration failed"
    tokens = res.stdout.split(b"\x00")
    by_commit = {}
    seen_per_commit = {}
    cur = None
    i = 0
    n = len(tokens)
    while i < n:
        tok = tokens[i].decode("utf-8", "replace")
        if not tok:
            i += 1
            continue
        m = _COMMIT_HEADER_RE.match(tok)
        if m:
            cur = m.group(1)
            by_commit.setdefault(cur, [])
            seen_per_commit.setdefault(cur, set())
            i += 1
            continue
        if cur is None:
            i += 1
            continue
        status = tok.lstrip("\r\n")
        if not status:
            i += 1
            continue
        code = status[:1]
        if code in ("R", "C"):
            if i + 2 < n:
                dest = tokens[i + 2].decode("utf-8", "replace")
                if dest and (code, dest) not in seen_per_commit[cur]:
                    seen_per_commit[cur].add((code, dest))
                    by_commit[cur].append((code, dest))
                i += 3
            else:
                i += 1
        elif code in ("A", "M", "T"):
            if i + 1 < n:
                dest = tokens[i + 1].decode("utf-8", "replace")
                if dest and (code, dest) not in seen_per_commit[cur]:
                    seen_per_commit[cur].add((code, dest))
                    by_commit[cur].append((code, dest))
                i += 2
            else:
                i += 1
        else:
            i += 1
    return by_commit, None


def _bulk_binary_files(git_exe, root, range_spec, env):
    """Return ({commit: set_of_binary_paths}, error) from git log --numstat -z."""
    res = _run(
        [git_exe, "log", "-m", "--root", "--numstat", "-z",
         f"--format={_COMMIT_MARKER}%H", range_spec],
        cwd=root, env=env,
    )
    if res.returncode != 0:
        return None, "numstat lookup failed"
    tokens = res.stdout.split(b"\x00")
    by_commit = {}
    cur = None
    i = 0
    n = len(tokens)
    while i < n:
        tok = tokens[i].decode("utf-8", "replace")
        if not tok:
            i += 1
            continue
        m = _COMMIT_HEADER_RE.match(tok)
        if m:
            cur = m.group(1)
            by_commit.setdefault(cur, set())
            i += 1
            continue
        if cur is None:
            i += 1
            continue
        entry = tok.lstrip("\r\n")
        parts = entry.split("\t", 2)
        if len(parts) == 3:
            ins, dels, fpath = parts
            if fpath == "":
                # Rename/copy in --numstat -z: empty path followed by old_path, new_path
                dest = tokens[i + 2].decode("utf-8", "replace") if i + 2 < n else ""
                if ins == "-" and dels == "-" and dest:
                    by_commit[cur].add(dest)
                i += 3
                continue
            if ins == "-" and dels == "-":
                by_commit[cur].add(fpath)
        i += 1
    return by_commit, None


def scan_gitleaks_extras(gitleaks_exe, git_exe, root, range_spec, ignore_file=None):
    """Run gitleaks stdin over commit messages, destination filenames, merge diffs,
    type-changed files, and binary/custom-diff-driver files in range_spec.

    Returns (findings, error).
    """
    baseline_ignore, ign_err = _read_baseline_ignore(git_exe, root, ignore_file=ignore_file)
    if ign_err:
        return [], ign_err

    commits, enum_err = _enumerate_commits(git_exe, root, range_spec)
    if enum_err:
        return [], enum_err
    if not commits:
        return [], None

    tmp_dir, cfg_path, ign_path, tmp_err = _create_trusted_gitleaks_dir(root, baseline_ignore)
    if tmp_err:
        return [], tmp_err

    report_path = os.path.join(tmp_dir, "stdin-report.json")
    findings = []
    errors = []
    env = _clean_git_env()

    try:
        # 1. Batched commit message secret scan
        messages, msg_err = _bulk_commit_messages(git_exe, root, range_spec, env)
        if msg_err:
            errors.append(msg_err)
        else:
            msg_lines = []
            msg_meta = []
            for commit in commits:
                body = messages.get(commit, "")
                if not body:
                    continue
                short = commit[:12]
                for ln in body.splitlines():
                    msg_lines.append(ln)
                    msg_meta.append(short)
            if msg_lines:
                hits, b_errs = _run_gitleaks_stdin_batched(
                    gitleaks_exe, cfg_path, ign_path, report_path, msg_lines, msg_meta, tmp_dir,
                )
                errors.extend(b_errs)
                for short, rule in hits:
                    findings.append((short, "message", f"secret: {rule}"))

        # 2. Batched outgoing destination filenames secret scan (covers empty files & pure renames)
        dest_by_commit, f_err = _bulk_dest_files(git_exe, root, range_spec, env)
        if f_err:
            errors.append(f_err)
        else:
            path_lines = []
            path_meta = []
            all_unique_paths = set()
            for commit in commits:
                short = commit[:12]
                file_entries = dest_by_commit.get(commit, [])
                unique_paths = list(dict.fromkeys(p for _, p in file_entries))
                all_unique_paths.update(unique_paths)
                for p in unique_paths:
                    cands = [(p, False)]
                    for seg in re.split(r"[/\\]", p):
                        if not seg:
                            continue
                        stem, ext = os.path.splitext(seg)
                        has_alpha_ext = bool(re.fullmatch(r"\.[A-Za-z]{1,5}", ext))
                        for piece, wrap_ok in ((seg, not has_alpha_ext), (stem, True)):
                            if piece and not any(c == piece for c, _ in cands):
                                cands.append((piece, wrap_ok))
                            for m in re.finditer(r"[-_]", piece):
                                tail = piece[m.end():]
                                if len(tail) >= 16 and not any(c == tail for c, _ in cands):
                                    cands.append((tail, wrap_ok))
                    for c, wrap_ok in cands:
                        path_lines.append(c)
                        path_meta.append((short, p))
                        if wrap_ok and _looks_high_entropy_token(c):
                            path_lines.append(f'api_key = "{c}"')
                            path_meta.append((short, p))
            if path_lines:
                hits, b_errs = _run_gitleaks_stdin_batched(
                    gitleaks_exe, cfg_path, ign_path, report_path, path_lines, path_meta, tmp_dir,
                )
                errors.extend(b_errs)
                for (short, fpath), rule in hits:
                    findings.append((short, fpath, f"secret: {rule}"))

            # 3. Merge resolutions, type changes (T), and binary/custom-diff-driver files
            merge_commits, m_err = _bulk_merge_commits(git_exe, root, range_spec, env)
            if m_err:
                errors.append(m_err)
            else:
                nondefault_diff_all = _files_with_nondefault_diff(git_exe, root, sorted(all_unique_paths))
                binary_by_commit, _b_err = _bulk_binary_files(git_exe, root, range_spec, env)
                batch_lines = []
                batch_meta = []
                batch_bytes = 0

                def _flush_extra():
                    nonlocal batch_bytes
                    if not batch_lines:
                        return
                    hits, err = _flush_stdin_batch(
                        gitleaks_exe, cfg_path, ign_path, report_path, batch_lines, batch_meta, tmp_dir,
                    )
                    if err:
                        errors.append(err)
                    else:
                        for (sh, fp), rule in hits:
                            findings.append((sh, fp, f"secret: {rule}"))
                    batch_lines.clear()
                    batch_meta.clear()
                    batch_bytes = 0

                for commit in commits:
                    short = commit[:12]
                    file_entries = dest_by_commit.get(commit, [])
                    unique_paths = list(dict.fromkeys(p for _, p in file_entries))
                    if not unique_paths:
                        continue
                    is_merge = commit in merge_commits
                    type_changed = {p for code, p in file_entries if code == "T"}
                    nondefault_diff = {p for p in unique_paths if p in nondefault_diff_all}
                    if binary_by_commit is None:
                        git_binary = set(unique_paths)
                    else:
                        git_binary = binary_by_commit.get(commit, set())
                    target_files = unique_paths if is_merge else sorted(type_changed | nondefault_diff | git_binary)
                    if not target_files:
                        continue
                    by_file, d_err = _extract_added_lines_by_file(
                        git_exe, root, commit, pathspecs=None if is_merge else target_files,
                    )
                    if d_err:
                        errors.append(f"commit {short}: {d_err}")
                    else:
                        for fpath, lines in by_file.items():
                            if not lines:
                                continue
                            # Replace NUL bytes with newlines and stream bounded chunks so peak memory stays O(512 KiB)
                            for ln in lines:
                                for piece in ln.split("\x00"):
                                    if not piece:
                                        continue
                                    for bounded in _iter_bounded_slices(piece, max_bytes=_STDIN_BATCH_MAX_BYTES):
                                        b_len = len(bounded.encode("utf-8", "replace")) + 1
                                        if batch_lines and batch_bytes + b_len > _STDIN_BATCH_MAX_BYTES:
                                            _flush_extra()
                                        batch_lines.append(bounded)
                                        batch_meta.append((short, fpath))
                                        batch_bytes += b_len
                _flush_extra()
    finally:
        cleanup_err = _cleanup_temp_dir(tmp_dir)
        if cleanup_err:
            errors.append(cleanup_err)

    return _dedupe_findings(findings), ("; ".join(errors) if errors else None)


def _read_fd_all(fd):
    """Read all bytes from an open file descriptor."""
    chunks = []
    while True:
        chunk = os.read(fd, 65536)
        if not chunk:
            break
        chunks.append(chunk)
    return b"".join(chunks)


def load_deny_list(path, root=None):
    """Load deny-list entries atomically via open-then-fstat with stability verification.

    Rejects symlinks, Windows junctions/reparse points (on the file or any ancestor),
    directories, non-regular files, invalid UTF-8, and sustained in-place edits.
    Decodes as utf-8-sig so a Windows UTF-8 BOM is stripped cleanly.
    Returns (entries, error). error is None on success, 'absent' if the file does not
    exist, or a diagnostic string on refusal/failure.
    """
    if not path:
        return [], "absent"

    if _has_redirected_ancestor(path, stop_at=root):
        return [], "deny list or ancestor is a symlink/reparse point, refusing"

    flags = (
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_BINARY", 0)
        | getattr(os, "O_NONBLOCK", 0)
    )
    for attempt in range(2):
        try:
            fd = os.open(path, flags)
        except FileNotFoundError:
            return [], "absent"
        except PermissionError:
            if os.path.isdir(path):
                return [], "deny list is a directory, refusing"
            return [], "deny list unreadable (permission denied)"
        except OSError as exc:
            # ELOOP on POSIX when O_NOFOLLOW rejects a symlink; EISDIR on directory
            return [], f"deny list open refused ({exc.strerror or 'os error'})"

        try:
            st1 = os.fstat(fd)
            if stat.S_ISDIR(st1.st_mode):
                return [], "deny list is a directory, refusing"
            if not stat.S_ISREG(st1.st_mode):
                return [], "deny list is not a regular file, refusing"
            raw = _read_fd_all(fd)
            st2 = os.fstat(fd)
        except OSError:
            return [], "deny list read failed"
        finally:
            os.close(fd)

        if (st1.st_size, st1.st_mtime_ns) == (st2.st_size, st2.st_mtime_ns) and len(raw) == st2.st_size:
            break
        if attempt == 1:
            return [], "deny list modified during read"

    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return [], "deny list unreadable (invalid UTF-8)"

    entries = []
    for line in re.split(r"\r\n|\n|\r", text):
        line = line.strip()
        if line and not line.startswith("#"):
            entries.append(line)
    return entries, None


def load_overlay_deny_list(root, explicit_path=None):
    """Load the effective deny list for a repository checkout.

    When explicit_path is provided (--deny-list), it must exist as an ordinary regular
    non-empty UTF-8 file with non-redirected ancestors all the way to the filesystem root;
    missing, empty, comments-only, redirected, or unreadable explicit lists fail closed.
    When explicit_path is None, inspect .private/ under root:
    - If .private is absent (public clone), return ([], None).
    - If .private is present, it and every ancestor up to the filesystem root must be
      ordinary non-redirected directories holding a valid, non-empty regular UTF-8
      deny-list.txt; missing, empty, comments-only, symlinked/junctioned, or unreadable
      overlay deny lists fail closed with a redacted configuration error.
    """
    if explicit_path is not None:
        entries, err = load_deny_list(explicit_path, root=None)
        if err == "absent":
            return [], "explicit deny list is missing, refusing"
        if err:
            return [], err
        if not entries:
            return [], "explicit deny list has no active entries, refusing"
        return entries, None

    overlay_dir = os.path.join(root, ".private")
    if _has_redirected_ancestor(overlay_dir, stop_at=None):
        return [], "overlay directory or ancestor is a symlink/reparse point, refusing"
    try:
        st = os.lstat(overlay_dir)
    except FileNotFoundError:
        return [], None
    except OSError:
        return [], "overlay directory unreadable, refusing"
    if not stat.S_ISDIR(st.st_mode):
        return [], "overlay path is not a directory, refusing"

    deny_path = os.path.join(overlay_dir, "deny-list.txt")
    entries, err = load_deny_list(deny_path, root=None)
    if err == "absent":
        return [], "overlay present but deny list is missing, refusing"
    if err:
        return [], err
    if not entries:
        return [], "overlay deny list has no active entries, refusing"
    return entries, None


def _dedupe_findings(findings):
    """Deduplicate (commit, location, kind) tuples preserving order."""
    seen = set()
    out = []
    for f in findings:
        if f not in seen:
            seen.add(f)
            out.append(f)
    return out


def scan_deny_list(git_exe, root, range_spec, entries):
    """Scan added lines, destination filenames, and commit messages for deny-list strings.

    Returns (findings, error). Never prints the match.
    """
    if not entries:
        return [], None
    patterns = [re.compile(re.escape(e), re.IGNORECASE) for e in entries]

    commits, enum_err = _enumerate_commits(git_exe, root, range_spec)
    if enum_err:
        return [], enum_err

    findings = []
    incomplete = False
    env = _clean_git_env()

    for commit in commits:
        short = commit[:12]

        # 1. Commit message
        msg_result = _run([git_exe, "log", "-1", "--format=%B", commit], cwd=root, env=env)
        if msg_result.returncode != 0:
            incomplete = True
            continue
        msg = msg_result.stdout.decode("utf-8", "replace")
        for pat in patterns:
            if pat.search(msg):
                findings.append((short, "message", "deny-list"))
                break

        # 2. Outgoing destination filenames (covers empty files & pure renames)
        file_entries, f_err = _commit_dest_files(git_exe, root, commit)
        if f_err:
            incomplete = True
        else:
            for _, dest in file_entries:
                for pat in patterns:
                    if pat.search(dest):
                        findings.append((short, dest, "deny-list"))
                        break

        # 3. Added lines (independent of .gitattributes binary/diff drivers, includes merges & type changes)
        by_file, d_err = _extract_added_lines_by_file(git_exe, root, commit)
        if d_err:
            incomplete = True
            continue
        for fpath, lines in by_file.items():
            for added in lines:
                for pat in patterns:
                    if pat.search(added):
                        findings.append((short, fpath, "deny-list"))
                        break

    error = "some commits could not be fully scanned" if incomplete else None
    return _dedupe_findings(findings), error


def _normalize_remote_identity(url):
    """Normalize a Git remote URL or local path to a canonical tuple for identity comparison.

    Returns ("host", host_lower, path_norm) or ("local", "", realpath_norm), or None.
    """
    if not url or not isinstance(url, str):
        return None
    raw = url.strip()
    if not raw:
        return None

    # SCP-like syntax: git@host:owner/repo.git
    scp = re.match(r"^(?:[^@:/\\]+@)?([A-Za-z0-9.-]+):([^/\\].*)$", raw)
    if scp and not (len(scp.group(1)) == 1 and os.name == "nt"):
        host = scp.group(1).lower()
        path = scp.group(2).strip("/")
        if path.endswith(".git"):
            path = path[:-4]
        return ("host", host, path.lower())

    parsed = urlparse(raw)
    if parsed.scheme in ("http", "https", "ssh", "git"):
        host = (parsed.hostname or "").lower()
        if not host:
            return None
        path = parsed.path.strip("/")
        if path.endswith(".git"):
            path = path[:-4]
        return ("host", host, path.lower())

    if parsed.scheme == "file":
        local_path = parsed.path
        if os.name == "nt" and local_path.startswith("/") and len(local_path) > 2 and local_path[2] == ":":
            local_path = local_path[1:]
        norm = os.path.normcase(os.path.realpath(local_path)).rstrip("/\\")
        if norm.endswith(".git"):
            norm = norm[:-4]
        return ("local", "", norm)

    # Plain local filesystem path
    norm = os.path.normcase(os.path.realpath(raw)).rstrip("/\\")
    if norm.endswith(".git"):
        norm = norm[:-4]
    return ("local", "", norm)


def _resolve_trusted_overlay_identity(root, env=None):
    """Resolve trusted overlay identity from owner settings only (never hard-coded in tracked code).

    Checks CONCLAVE_OVERLAY_URL, CONCLAVE_OVERLAY_REPO, then .conclave/local.toml [overlay] url/repo.
    Returns canonical identity tuple or None when unresolved.
    """
    source_env = os.environ if env is None else env
    env_url = source_env.get("CONCLAVE_OVERLAY_URL", "").strip()
    if env_url:
        return _normalize_remote_identity(env_url)
    env_repo = source_env.get("CONCLAVE_OVERLAY_REPO", "").strip()
    if env_repo:
        if _OVERLAY_SLUG_RE.fullmatch(env_repo):
            return ("host", "github.com", env_repo.lower())
        return _normalize_remote_identity(env_repo)

    local_toml = os.path.join(root, ".conclave", "local.toml")
    if _has_redirected_ancestor(local_toml, stop_at=root):
        return None
    try:
        st = os.lstat(local_toml)
        if not stat.S_ISREG(st.st_mode):
            return None
        with open(local_toml, "rb") as f:
            data = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError):
        return None
    overlay = data.get("overlay")
    if not isinstance(overlay, dict):
        return None
    val_url = overlay.get("url")
    if isinstance(val_url, str) and val_url.strip():
        return _normalize_remote_identity(val_url.strip())
    val_repo = overlay.get("repo")
    if isinstance(val_repo, str) and val_repo.strip():
        s = val_repo.strip()
        if _OVERLAY_SLUG_RE.fullmatch(s):
            return ("host", "github.com", s.lower())
        return _normalize_remote_identity(s)
    return None


def _check_overlay_push(git_exe, root, remote_url, env=None):
    """Check whether this push targets a verified private overlay, refusing unsafe links.

    Returns (is_exempt, error). If .private or .private/.git (or an ancestor) is a symlink
    or Windows reparse point/junction, returns (False, error) so the push is refused exit 2.
    """
    private_dir = os.path.join(root, ".private")
    private_git = os.path.join(private_dir, ".git")
    if _has_redirected_ancestor(private_dir, stop_at=root) or _has_redirected_ancestor(private_git, stop_at=root):
        return False, "unsafe .private or .private/.git symlink/reparse point, refusing"
    if not os.path.isdir(private_dir) or not os.path.isdir(private_git):
        return False, None

    trusted_id = _resolve_trusted_overlay_identity(root, env=env)
    if trusted_id is None:
        return False, None

    clean_env = _clean_git_env(env)
    priv_res = _run([git_exe, "-C", private_dir, "config", "--get", "remote.origin.url"], env=clean_env)
    if priv_res.returncode != 0:
        return False, None
    priv_url = priv_res.stdout.decode("utf-8", "replace").strip()
    if not priv_url:
        return False, None

    pub_res = _run([git_exe, "-C", root, "config", "--get", "remote.origin.url"], env=clean_env)
    pub_url = pub_res.stdout.decode("utf-8", "replace").strip() if pub_res.returncode == 0 else ""

    norm_remote = _normalize_remote_identity(remote_url)
    norm_priv = _normalize_remote_identity(priv_url)
    norm_pub = _normalize_remote_identity(pub_url) if pub_url else None

    if not norm_remote or not norm_priv:
        return False, None
    if norm_remote != norm_priv:
        return False, None
    if norm_remote != trusted_id:
        return False, None
    if norm_pub is not None and norm_remote == norm_pub:
        return False, None
    return True, None


def _is_verified_overlay_push(git_exe, root, remote_url, env=None):
    """Return True only when pushing to a verified, non-linked private overlay matching trusted settings."""
    exempt, err = _check_overlay_push(git_exe, root, remote_url, env=env)
    return exempt and err is None


def _format_findings(findings):
    """Format findings with opaque file#N or message locations so no filename or secret leaks."""
    file_map = {}
    file_counter = 0
    lines = []
    for commit, location, kind in findings:
        if location in ("message", "unknown"):
            safe = location
        else:
            if location not in file_map:
                file_map[location] = f"file#{file_counter}"
                file_counter += 1
            safe = file_map[location]
        safe_commit = commit.replace("\n", "?").replace("\r", "?").replace("\x1b", "?")
        safe_kind = kind.replace("\n", "?").replace("\r", "?").replace("\x1b", "?")
        lines.append(f"  {safe_commit}  {safe}  [{safe_kind}]")
    return lines


def install_trusted_hook(git_exe, root):
    """Install trusted hooks and leak_scan.py into <git-common-dir>/conclave-hooks/ and set core.hooksPath.

    Anchors the pre-push guard outside the working tree so checking out an untrusted branch
    cannot replace scripts/hooks/pre-push or scripts/leak_scan.py.
    """
    env = _clean_git_env()
    res = _run([git_exe, "rev-parse", "--git-common-dir"], cwd=root, env=env)
    if res.returncode != 0:
        return None, "could not resolve git common dir"
    common = res.stdout.decode("utf-8", "replace").strip()
    common_dir = common if os.path.isabs(common) else os.path.join(root, common)
    if _has_redirected_ancestor(common_dir):
        return None, "git common dir is a link, refusing"

    target_dir = os.path.join(common_dir, "conclave-hooks")
    if _is_link_or_reparse(target_dir):
        return None, "conclave-hooks target is a link, refusing"
    try:
        os.makedirs(target_dir, exist_ok=True)
    except OSError:
        return None, "failed creating conclave-hooks directory"

    script_self = os.path.abspath(__file__)
    hooks_src_dir = os.path.join(root, "scripts", "hooks")
    pre_push_src = os.path.join(hooks_src_dir, "pre-push")
    if _has_redirected_ancestor(pre_push_src, stop_at=root) or not os.path.isfile(pre_push_src):
        return None, "scripts/hooks/pre-push missing or linked, refusing"
    copies = [
        (script_self, os.path.join(target_dir, "leak_scan.py"), False),
        (pre_push_src, os.path.join(target_dir, "pre-push"), True),
    ]
    for hook_name in ("pre-commit", "post-merge"):
        src = os.path.join(hooks_src_dir, hook_name)
        if os.path.isfile(src) and not _has_redirected_ancestor(src, stop_at=root):
            copies.append((src, os.path.join(target_dir, hook_name), True))

    try:
        for src, dst, is_exec in copies:
            with open(src, "rb") as f:
                data = f.read()
            tmp_fd, tmp_path = tempfile.mkstemp(dir=target_dir, prefix=".tmp-")
            try:
                view = memoryview(data)
                written = 0
                try:
                    while written < len(view):
                        n = os.write(tmp_fd, view[written:])
                        if n <= 0:
                            raise OSError("short write")
                        written += n
                    os.fsync(tmp_fd)
                finally:
                    os.close(tmp_fd)
                if is_exec and os.name != "nt":
                    os.chmod(tmp_path, 0o755)
                os.replace(tmp_path, dst)
            except OSError:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
                raise
    except OSError:
        return None, "failed copying trusted hooks"

    cfg = _run([git_exe, "config", "core.hooksPath", target_dir], cwd=root, env=env)
    if cfg.returncode != 0:
        return None, "failed setting core.hooksPath"
    return target_dir, None


def _repo_sha_len(git_exe, root, env):
    """Return (hex_len, error) for the repository's object format (40 for sha1, 64 for sha256)."""
    res = _run([git_exe, "rev-parse", "--show-object-format"], cwd=root, env=env)
    if res.returncode != 0:
        return None, "failed determining repository object format"
    fmt = res.stdout.decode("utf-8", "replace").strip().lower()
    if fmt == "sha1":
        return 40, None
    if fmt == "sha256":
        return 64, None
    return None, f"unsupported repository object format: {fmt}"


def _resolve_push_ranges(git_exe, root, stdin_text):
    """Parse git pre-push stdin lines into (ranges, errors) with redacted ref#N identifiers.

    Validates exact 4-field ASCII-space protocol lines and object-format hex IDs (preserving
    Unicode characters inside ref names). Every newly created destination ref (all-zero remote
    SHA) scans all commits reachable from local_sha so stale local tracking refs on a repointed
    remote can never exclude outgoing ancestry; updates to existing destination refs retain
    remote_sha..local_sha. Identical ranges are deduplicated in order.
    """
    ranges = []
    seen_ranges = set()
    errors = []
    env = _clean_git_env()
    sha_len, fmt_err = _repo_sha_len(git_exe, root, env)
    if fmt_err:
        return [], [fmt_err]
    if not stdin_text:
        return [], []
    zero_sha = "0" * sha_len
    hex_re = re.compile(rf"^[0-9a-f]{{{sha_len}}}$")
    body = stdin_text[:-1] if stdin_text.endswith("\n") else stdin_text
    for ref_idx, raw_line in enumerate(body.split("\n")):
        line = raw_line[:-1] if raw_line.endswith("\r") else raw_line
        ref_label = f"ref#{ref_idx}"
        parts = line.split(" ")
        if len(parts) != 4 or not parts[0] or not parts[2]:
            errors.append(f"malformed pre-push input at {ref_label}")
            continue
        _local_ref, local_sha, _remote_ref, remote_sha = parts
        if not hex_re.match(local_sha) or not hex_re.match(remote_sha):
            errors.append(f"malformed pre-push input at {ref_label}")
            continue
        if local_sha == zero_sha:
            continue
        spec = local_sha if remote_sha == zero_sha else f"{remote_sha}..{local_sha}"
        check = _run([git_exe, "rev-list", "-n", "1", spec], cwd=root, env=env)
        if check.returncode != 0:
            errors.append(f"git rev-list failed for {ref_label} (exit {check.returncode})")
            continue
        if spec not in seen_ranges:
            seen_ranges.add(spec)
            ranges.append(spec)
    return ranges, errors


def _print_gitleaks_install_help():
    min_ver = ".".join(str(x) for x in MINIMUM_GITLEAKS_VERSION)
    print(f"leak_scan: gitleaks {min_ver}+ not found on PATH", file=sys.stderr)
    print("  Install: winget install --id Gitleaks.Gitleaks -e (Windows)", file=sys.stderr)
    print("  Install: brew install gitleaks (macOS/Linux)", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description="Pre-push leak scanner")
    parser.add_argument("--range", dest="range_spec", help="Commit range (old..new)")
    parser.add_argument("--full-history", action="store_true", help="Scan the entire history")
    parser.add_argument("--pre-push", nargs=2, metavar=("REMOTE_NAME", "REMOTE_URL"),
                        help="Git pre-push hook mode reading ref updates from stdin")
    parser.add_argument("--install-hook", action="store_true",
                        help="Install trusted hooks and scanner into <git-common-dir>/conclave-hooks")
    parser.add_argument("--deny-list", dest="deny_list",
                        help="Path to deny-list file (default: .private/deny-list.txt)")
    parser.add_argument("--no-deny-list", action="store_true",
                        help="Skip the overlay deny-list pass (for CI scanning public history)")
    parser.add_argument("--ignore-file", dest="ignore_file", default=None,
                        help="Explicit trusted .gitleaksignore path")
    parser.add_argument("--root", default=None, help="Repository root (default: git rev-parse)")
    args = parser.parse_args()

    if not any((args.range_spec, args.full_history, args.pre_push, args.install_hook)):
        parser.error("one of --range, --full-history, --pre-push, or --install-hook is required")
    if args.no_deny_list and not args.full_history:
        parser.error("--no-deny-list is only permitted with --full-history")

    git_exe = _find_git()
    if not git_exe:
        print("leak_scan: git not found on PATH", file=sys.stderr)
        sys.exit(2)

    root = args.root
    if not root:
        result = _run([git_exe, "rev-parse", "--show-toplevel"], env=_clean_git_env())
        if result.returncode != 0:
            print("leak_scan: not in a git repository", file=sys.stderr)
            sys.exit(2)
        root = result.stdout.decode("utf-8", "replace").strip()

    if args.install_hook:
        installed_dir, inst_err = install_trusted_hook(git_exe, root)
        if inst_err:
            print(f"leak_scan: {inst_err}", file=sys.stderr)
            sys.exit(2)
        print(f"installed trusted hooks in {installed_dir}")
        sys.exit(0)

    if args.pre_push:
        remote_name, remote_url = args.pre_push
        exempt, ov_err = _check_overlay_push(git_exe, root, remote_url)
        if ov_err:
            print(f"leak_scan: {ov_err}", file=sys.stderr)
            sys.exit(2)
        if exempt:
            sys.exit(0)

    gitleaks_exe = _find_gitleaks()
    if not gitleaks_exe:
        _print_gitleaks_install_help()
        sys.exit(1)

    if not _check_gitleaks_version(gitleaks_exe):
        min_ver = ".".join(str(x) for x in MINIMUM_GITLEAKS_VERSION)
        print(f"leak_scan: gitleaks {min_ver} or later required", file=sys.stderr)
        print("  Install: winget install --id Gitleaks.Gitleaks -e (Windows)", file=sys.stderr)
        print("  Install: brew install gitleaks (macOS/Linux)", file=sys.stderr)
        sys.exit(1)

    ignore_file = args.ignore_file or os.environ.get("CONCLAVE_TRUSTED_GITLEAKS_IGNORE") or None
    errors = []
    all_findings = []
    entries = []

    if not args.no_deny_list and (args.range_spec or args.pre_push or args.full_history):
        entries, dl_error = load_overlay_deny_list(root, explicit_path=args.deny_list)
        if dl_error:
            print(f"leak_scan: {dl_error}", file=sys.stderr)
            sys.exit(2)

    if args.full_history:
        gl_findings, gl_error = scan_gitleaks(
            gitleaks_exe, root, "", full_history=True, git_exe=git_exe, ignore_file=ignore_file,
        )
        all_findings.extend(gl_findings)
        if gl_error:
            errors.append(f"gitleaks: {gl_error}")

        ex_findings, ex_error = scan_gitleaks_extras(
            gitleaks_exe, git_exe, root, "--all", ignore_file=ignore_file,
        )
        all_findings.extend(ex_findings)
        if ex_error:
            errors.append(f"gitleaks-extras: {ex_error}")

        if not args.no_deny_list:
            dl_findings, dl_scan_error = scan_deny_list(git_exe, root, "--all", entries)
            all_findings.extend(dl_findings)
            if dl_scan_error:
                errors.append(f"deny-list scan: {dl_scan_error}")
    else:
        if args.pre_push:
            stdin_text = sys.stdin.read()
            ranges, ref_errors = _resolve_push_ranges(git_exe, root, stdin_text)
            errors.extend(ref_errors)
        else:
            ranges = [args.range_spec]

        for rspec in ranges:
            gl_findings, gl_error = scan_gitleaks(
                gitleaks_exe, root, rspec, full_history=False, git_exe=git_exe, ignore_file=ignore_file,
            )
            all_findings.extend(gl_findings)
            if gl_error:
                errors.append(f"gitleaks: {gl_error}")

            ex_findings, ex_error = scan_gitleaks_extras(
                gitleaks_exe, git_exe, root, rspec, ignore_file=ignore_file,
            )
            all_findings.extend(ex_findings)
            if ex_error:
                errors.append(f"gitleaks-extras: {ex_error}")

            if not args.no_deny_list:
                dl_findings, dl_scan_error = scan_deny_list(git_exe, root, rspec, entries)
                all_findings.extend(dl_findings)
                if dl_scan_error:
                    errors.append(f"deny-list scan: {dl_scan_error}")

    if errors:
        for e in errors:
            print(f"leak_scan: scan incomplete: {e}", file=sys.stderr)
        sys.exit(2)

    all_findings = _dedupe_findings(all_findings)
    if all_findings:
        for line in _format_findings(all_findings):
            print(line)
        sys.exit(1)

    sys.exit(0)


if __name__ == "__main__":
    main()
