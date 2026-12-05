"""Pre-push leak scanner: gitleaks secrets + deny-list strings over a commit range.

Usage:
    python scripts/leak_scan.py --range <old>..<new>
    python scripts/leak_scan.py --range <old>..<new> --deny-list .private/deny-list.txt
    python scripts/leak_scan.py --full-history

Exits 0 when clean, 1 when any finding is reported, 2 on a usage or tool error.
Findings name the commit, file index and kind, never the matched text or deny-list
entry. File paths in output are replaced with a numeric index so a private string
embedded in a path is never printed.
"""
import argparse
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile

MINIMUM_GITLEAKS_MAJOR = 8

_GIT_OCTAL_RE = re.compile(rb"\\([0-3][0-7]{2})")
_GIT_SIMPLE_ESCAPES = {ord("n"): b"\n", ord("t"): b"\t", ord("\\"): b"\\", ord('"'): b'"'}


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


def _find_git():
    """Locate git strictly from PATH, never from CWD."""
    exts = [""]
    if os.name == "nt":
        exts = [e for e in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(os.pathsep) if e]
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        entry = entry.strip().strip('"')
        if not entry or entry == "." or not os.path.isabs(entry):
            continue
        for ext in exts:
            cand = os.path.join(entry, "git" + ext)
            if os.path.isfile(cand) and (os.name == "nt" or os.access(cand, os.X_OK)):
                return cand
    return None


def _find_gitleaks():
    """Locate gitleaks on PATH."""
    return shutil.which("gitleaks")


def _check_gitleaks_version(gitleaks_exe):
    """Verify gitleaks is at least major version 8. Returns True if OK."""
    result = _run([gitleaks_exe, "version"])
    if result.returncode != 0:
        return False
    version_str = result.stdout.decode("utf-8", "replace").strip()
    match = re.match(r"v?(\d+)", version_str)
    if not match:
        return False
    return int(match.group(1)) >= MINIMUM_GITLEAKS_MAJOR


def _run(cmd, cwd=None, timeout=300):
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        return subprocess.run(
            cmd, cwd=cwd, capture_output=True, timeout=timeout,
            creationflags=no_window,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 124, b"", b"timeout\n")
    except FileNotFoundError:
        return subprocess.CompletedProcess(cmd, 127, b"", b"not found\n")


def scan_gitleaks(gitleaks_exe, root, range_spec, full_history=False):
    """Run gitleaks over the range. Returns (findings, error).
    findings: list of (commit, file, rule) tuples.
    error: None on success, or a string describing the failure."""
    findings = []
    real_root = os.path.realpath(root)
    tmp_dir = tempfile.gettempdir()
    if os.path.realpath(tmp_dir).startswith(real_root + os.sep) or os.path.realpath(tmp_dir) == real_root:
        return [], "temp directory is inside the worktree; set TMPDIR outside it"
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as tmp:
        report_path = tmp.name
    try:
        cmd = [gitleaks_exe, "git", "--redact", "--report-format", "json",
               "--report-path", report_path]
        if full_history:
            cmd.extend(["--log-opts", "--all"])
        else:
            cmd.extend(["--log-opts", range_spec])
        if os.path.isfile(os.path.join(root, ".gitleaksignore")):
            cmd.extend(["--gitleaks-ignore-path", os.path.join(root, ".gitleaksignore")])
        result = _run(cmd, cwd=root, timeout=600)
        if result.returncode == 124:
            return [], "gitleaks timed out"
        if result.returncode == 0:
            return [], None
        import json
        try:
            with open(report_path, encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError, OSError):
            if result.returncode != 0:
                return [], f"gitleaks exited {result.returncode} but report unreadable"
            data = []
        if not isinstance(data, list):
            return [], "gitleaks report is not a JSON array"
        for item in data:
            commit = item.get("Commit", "unknown")[:12]
            filepath = item.get("File", "unknown")
            rule = item.get("RuleID", "unknown")
            findings.append((commit, filepath, f"secret: {rule}"))
        if not findings and result.returncode != 0:
            return [], f"gitleaks exited {result.returncode} with no findings in report"
        return findings, None
    finally:
        try:
            os.unlink(report_path)
        except OSError:
            pass  # best-effort: file may not exist if gitleaks failed before writing


def load_deny_list(path):
    """Load deny-list entries, skipping comments and blank lines.
    Returns (entries, error). error is None on success, 'absent' if the file
    does not exist, or a string on refusal/failure."""
    if not path:
        return [], "absent"
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return [], "absent"
    except PermissionError:
        return [], f"deny list unreadable (permission denied): {path}"
    except OSError as exc:
        return [], f"deny list inspection failed: {exc}"
    if stat.S_ISLNK(st.st_mode):
        return [], f"deny list is a symlink, refusing: {path}"
    if stat.S_ISDIR(st.st_mode):
        return [], f"deny list is a directory, refusing: {path}"
    if not stat.S_ISREG(st.st_mode):
        return [], f"deny list is not a regular file, refusing: {path}"
    entries = []
    try:
        flags = os.O_RDONLY
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        fd = os.open(path, flags)
        try:
            raw = os.read(fd, st.st_size + 1)
        finally:
            os.close(fd)
        text = raw.decode("utf-8")
        for line in re.split(r"\r\n|\n|\r", text):
            line = line.strip()
            if line and not line.startswith("#"):
                entries.append(line)
    except (OSError, UnicodeDecodeError) as exc:
        return [], f"deny list unreadable: {exc}"
    return entries, None


def _is_root_commit(git_exe, root, commit):
    """Check if a commit is a root (has no parent)."""
    result = _run([git_exe, "rev-parse", "--verify", f"{commit}^"], cwd=root)
    return result.returncode != 0


def scan_deny_list(git_exe, root, range_spec, entries):
    """Scan added lines and commit messages for deny-list strings.
    Returns (findings, error). Never prints the match."""
    if not entries:
        return [], None
    findings = []
    patterns = [re.compile(re.escape(e), re.IGNORECASE) for e in entries]

    result = _run([git_exe, "log", "--format=%H", range_spec], cwd=root)
    if result.returncode != 0:
        return [], f"git log failed (exit {result.returncode})"
    commits = [c.strip() for c in result.stdout.decode("utf-8", "replace").splitlines() if c.strip()]

    for commit in commits:
        msg_result = _run([git_exe, "log", "-1", "--format=%B", commit], cwd=root)
        if msg_result.returncode != 0:
            findings.append((commit[:12], "message-error", "scan-incomplete"))
            continue
        msg = msg_result.stdout.decode("utf-8", "replace")
        for pat in patterns:
            if pat.search(msg):
                findings.append((commit[:12], "message", "deny-list"))
                break

        if _is_root_commit(git_exe, root, commit):
            diff_cmd = [git_exe, "diff-tree", "--root", "--diff-filter=AMCR",
                        "--no-color", "-p", "-U0", commit]
        else:
            diff_cmd = [git_exe, "diff", f"{commit}~..{commit}", "--diff-filter=AMCR",
                        "--no-color", "-U0"]
        diff_result = _run(diff_cmd, cwd=root)
        if diff_result.returncode != 0:
            findings.append((commit[:12], "diff-error", "scan-incomplete"))
            continue
        diff_text = diff_result.stdout.decode("utf-8", "replace")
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
                added = line[1:]
                for pat in patterns:
                    if pat.search(added):
                        findings.append((commit[:12], current_file or "unknown", "deny-list"))
                        break

    seen = set()
    deduped = []
    incomplete = False
    for f in findings:
        key = (f[0], f[1], f[2])
        if key not in seen:
            seen.add(key)
            if f[2] == "scan-incomplete":
                incomplete = True
            else:
                deduped.append(f)
    error = "some commits could not be fully scanned" if incomplete else None
    return deduped, error


def _path_contains_entry(path, entries):
    """Check if a file path contains any deny-list entry (case-insensitive)."""
    lower = path.lower()
    return any(e.lower() in lower for e in entries)


def main():
    parser = argparse.ArgumentParser(description="Pre-push leak scanner")
    parser.add_argument("--range", dest="range_spec",
                        help="Commit range (old..new)")
    parser.add_argument("--full-history", action="store_true",
                        help="Scan the entire history")
    parser.add_argument("--deny-list", dest="deny_list",
                        help="Path to deny-list file (default: .private/deny-list.txt)")
    parser.add_argument("--root", default=None,
                        help="Repository root (default: git rev-parse)")
    args = parser.parse_args()

    if not args.range_spec and not args.full_history:
        parser.error("either --range or --full-history is required")

    git_exe = _find_git()
    if not git_exe:
        print("leak_scan: git not found on PATH", file=sys.stderr)
        sys.exit(2)

    gitleaks_exe = _find_gitleaks()
    if not gitleaks_exe:
        print("leak_scan: gitleaks not found on PATH", file=sys.stderr)
        print("  Install: winget install --id Gitleaks.Gitleaks -e (Windows)", file=sys.stderr)
        print("  Install: brew install gitleaks (macOS/Linux)", file=sys.stderr)
        sys.exit(1)

    if not _check_gitleaks_version(gitleaks_exe):
        print(f"leak_scan: gitleaks {MINIMUM_GITLEAKS_MAJOR}.x or later required", file=sys.stderr)
        sys.exit(1)

    root = args.root
    if not root:
        result = _run([git_exe, "rev-parse", "--show-toplevel"])
        if result.returncode != 0:
            print("leak_scan: not in a git repository", file=sys.stderr)
            sys.exit(2)
        root = result.stdout.decode("utf-8", "replace").strip()

    deny_path = args.deny_list
    if deny_path is None:
        deny_path = os.path.join(root, ".private", "deny-list.txt")

    errors = []
    all_findings = []
    entries = []

    if args.range_spec:
        entries, dl_error = load_deny_list(deny_path)
        if dl_error and dl_error != "absent":
            print(f"leak_scan: {dl_error}", file=sys.stderr)
            sys.exit(2)

    range_spec = args.range_spec or ""
    gl_findings, gl_error = scan_gitleaks(gitleaks_exe, root, range_spec, args.full_history)
    all_findings.extend(gl_findings)
    if gl_error:
        errors.append(f"gitleaks: {gl_error}")

    if args.range_spec:
        dl_findings, dl_scan_error = scan_deny_list(git_exe, root, args.range_spec, entries)
        all_findings.extend(dl_findings)
        if dl_scan_error:
            errors.append(f"deny-list scan: {dl_scan_error}")

    if errors:
        for e in errors:
            print(f"leak_scan: scan incomplete: {e}", file=sys.stderr)
        sys.exit(2)

    if all_findings:
        file_map = {}
        file_counter = [0]
        for commit, location, kind in all_findings:
            if location in ("message", "unknown"):
                safe = location
            elif _path_contains_entry(location, entries):
                if location not in file_map:
                    file_map[location] = f"file#{file_counter[0]}"
                    file_counter[0] += 1
                safe = file_map[location]
            else:
                safe = location
            safe = safe.replace("\n", "?").replace("\r", "?").replace("\x1b", "?")
            print(f"  {commit}  {safe}  [{kind}]")
        sys.exit(1)

    sys.exit(0)


if __name__ == "__main__":
    main()
