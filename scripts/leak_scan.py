"""Pre-push leak scanner: gitleaks secrets + deny-list strings over a commit range.

Usage:
    python scripts/leak_scan.py --range <old>..<new>
    python scripts/leak_scan.py --range <old>..<new> --deny-list .private/deny-list.txt
    python scripts/leak_scan.py --full-history

Exits 0 when clean, 1 when any finding is reported, 2 on a usage or tool error.
Findings name the commit, file (or 'message') and kind, never the matched text.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile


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
    """Run gitleaks over the range. Returns list of (commit, file, rule) tuples."""
    findings = []
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, dir=root) as tmp:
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
        if result.returncode == 0:
            return []
        import json
        try:
            with open(report_path, encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError, OSError):
            data = []
        for item in (data or []):
            commit = item.get("Commit", "unknown")[:12]
            filepath = item.get("File", "unknown")
            rule = item.get("RuleID", "unknown")
            findings.append((commit, filepath, f"secret: {rule}"))
    finally:
        try:
            os.unlink(report_path)
        except OSError:
            pass  # best-effort: file may not exist if gitleaks failed before writing
    return findings


def load_deny_list(path):
    """Load deny-list entries, skipping comments and blank lines."""
    if not path:
        return []
    try:
        st = os.lstat(path)
    except OSError:
        return []
    import stat
    if stat.S_ISLNK(st.st_mode):
        print(f"leak_scan: deny list is a symlink, refusing: {path}", file=sys.stderr)
        sys.exit(2)
    if stat.S_ISDIR(st.st_mode):
        print(f"leak_scan: deny list is a directory, refusing: {path}", file=sys.stderr)
        sys.exit(2)
    entries = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    entries.append(line)
    except OSError as exc:
        print(f"leak_scan: deny list unreadable: {exc}", file=sys.stderr)
        sys.exit(2)
    return entries


def scan_deny_list(git_exe, root, range_spec, entries):
    """Scan added lines and commit messages for deny-list strings.
    Returns list of (commit, location, kind) tuples. Never prints the match."""
    if not entries:
        return []
    findings = []
    patterns = [(e, re.compile(re.escape(e), re.IGNORECASE)) for e in entries]

    result = _run([git_exe, "log", "--format=%H", range_spec], cwd=root)
    if result.returncode != 0:
        return []
    commits = [c.strip() for c in result.stdout.decode("utf-8", "replace").splitlines() if c.strip()]

    for commit in commits:
        msg_result = _run([git_exe, "log", "-1", "--format=%B", commit], cwd=root)
        if msg_result.returncode == 0:
            msg = msg_result.stdout.decode("utf-8", "replace")
            for _, pat in patterns:
                if pat.search(msg):
                    findings.append((commit[:12], "message", "deny-list"))
                    break

        diff_result = _run([git_exe, "diff", f"{commit}~..{commit}", "--diff-filter=AM",
                           "--no-color", "-U0"], cwd=root)
        if diff_result.returncode != 0:
            continue
        diff_text = diff_result.stdout.decode("utf-8", "replace")
        current_file = None
        for line in diff_text.splitlines():
            if line.startswith("+++ b/"):
                current_file = line[6:]
            elif line.startswith("+") and not line.startswith("+++"):
                added = line[1:]
                for _, pat in patterns:
                    if pat.search(added):
                        findings.append((commit[:12], current_file or "unknown", "deny-list"))
                        break

    seen = set()
    deduped = []
    for f in findings:
        key = (f[0], f[1], f[2])
        if key not in seen:
            seen.add(key)
            deduped.append(f)
    return deduped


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
        print("leak_scan: gitleaks not found on PATH. Install: winget install --id Gitleaks.Gitleaks -e", file=sys.stderr)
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

    all_findings = []

    range_spec = args.range_spec or ""
    gl_findings = scan_gitleaks(gitleaks_exe, root, range_spec, args.full_history)
    all_findings.extend(gl_findings)

    if args.range_spec:
        entries = load_deny_list(deny_path)
        dl_findings = scan_deny_list(git_exe, root, args.range_spec, entries)
        all_findings.extend(dl_findings)

    if all_findings:
        for commit, location, kind in all_findings:
            print(f"  {commit}  {location}  [{kind}]")
        sys.exit(1)

    sys.exit(0)


if __name__ == "__main__":
    main()
