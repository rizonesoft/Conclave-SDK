"""Conclave pane data: plan progress, review state, run status.

Gathers data from the generated plan, review files, campaign guard
and unattended run state, then prints one JSON object to stdout.
No arguments, no flags. Runs in the project's working directory.
Reads files directly (no subprocess calls) so it finishes in under a second.
"""
import glob
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

_errors = []


def plan_path():
    """Return the generated plan's path from plan.json, or the default."""
    pj = Path("todo/plan.json")
    if pj.exists():
        try:
            data = json.loads(pj.read_text(encoding="utf-8"))
            layout = data.get("layout") if isinstance(data, dict) else None
            named = layout.get("plan") if isinstance(layout, dict) else None
            if isinstance(named, str) and named:  # as isProject in hooks/register.tsx
                return Path(named)
        except (json.JSONDecodeError, OSError) as exc:
            _errors.append(f"plan.json unreadable, using default plan path: {exc}")
    return Path("todo/implementation-plan.md")


def plan_stats():
    """Count [x], [ ], [-] rows in the generated plan file."""
    path = plan_path()
    if not path.exists():
        _errors.append(f"Plan file not found: {path}")
        return None
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        _errors.append(f"Cannot read plan: {exc}")
        return None
    verified = len(re.findall(r"^\| \[x\]", text, re.MULTILINE))
    open_rows = len(re.findall(r"^\| \[ \]", text, re.MULTILINE))
    withdrawn = len(re.findall(r"^\| \[-\]", text, re.MULTILINE))
    total = verified + open_rows + withdrawn
    pct = round((verified + withdrawn) / total * 100) if total else 0
    return {
        "total": total,
        "verified": verified,
        "withdrawn": withdrawn,
        "open": open_rows,
        "percent": pct,
    }


def campaign_guard():
    """Read the campaign guard file for active run info."""
    path = Path("build/claude-campaign-guard.json")
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {
            "active": True,
            "phase": data.get("phase"),
            "session": data.get("session", "")[:12],
            "run_file": data.get("run_file", ""),
            "run_id": data.get("run_id", ""),
            "scope": data.get("scope", "phase"),
        }
    except (json.JSONDecodeError, OSError) as exc:
        _errors.append(f"Cannot read campaign guard: {exc}")
        return None


def current_section_from_run_file(run_file):
    """Read the run file to find the section currently being worked."""
    path = Path(run_file)
    if not path.exists():
        return None
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    sections = re.findall(r"^### (D\d+ T\d+ §\d+):\s*(.+)", text, re.MULTILINE)
    if not sections:
        return None
    last_ref, last_title = sections[-1]
    last_pos = text.rfind(f"### {last_ref}:")
    after = text[last_pos:] if last_pos >= 0 else ""
    stamped = bool(re.search(r"(?:stamped|verified|capped)", after, re.IGNORECASE))
    return {"ref": last_ref, "title": last_title.strip(), "stamped": stamped}


def find_todo_file(ref):
    """Given a ref like 'D00 T05 §10', find and return (file_path, section_num)."""
    match = re.match(r"D(\d+)\s+T(\d+)\s+§(\d+)", ref)
    if not match:
        return None, None
    domain = match.group(1).zfill(2)
    todo_num = match.group(2).zfill(2)
    section_num = int(match.group(3))
    dirs = glob.glob(str(Path("todo") / f"{domain}-*"))
    for d in dirs:
        files = glob.glob(os.path.join(d, f"TODO-{todo_num}-*.md"))
        if files:
            return Path(files[0]), section_num
    return None, None


def section_items(ref):
    """Count checklist items (total and done) for a section."""
    path, section_num = find_todo_file(ref)
    if not path:
        return None
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    heading = re.search(rf"^## {section_num}\.", text, re.MULTILINE)
    if not heading:
        return None
    start = heading.end()
    next_section = re.search(r"^## \d+\.", text[start:], re.MULTILINE)
    body = text[start:start + next_section.start()] if next_section else text[start:]
    total = len(re.findall(r"^- \[[ x]\]", body, re.MULTILINE))
    done = len(re.findall(r"^- \[x\]", body, re.MULTILINE))
    return {"items_total": total, "items_done": done}


def receipts_dir():
    """Return the receipts directory from plan.json layout, or the default."""
    pj = Path("todo/plan.json")
    if pj.exists():
        try:
            data = json.loads(pj.read_text(encoding="utf-8"))
            layout = data.get("layout", {})
            if isinstance(layout, dict) and "receipts" in layout:
                return Path(layout["receipts"])
        except (json.JSONDecodeError, OSError) as exc:
            _errors.append(f"plan.json unreadable, using default receipts dir: {exc}")
    return Path("docs/reviews")


def review_state(ref):
    """Read the findings file for a section: rounds, findings by severity, spirals."""
    match = re.match(r"D(\d+)\s+T(\d+)\s+§(\d+)", ref)
    if not match:
        return None
    d, t, s = match.group(1), match.group(2), match.group(3)
    rdir = receipts_dir()
    slug = f"D{d.zfill(2)}-T{t.zfill(2)}-s{s}"
    candidates = list(rdir.rglob(f"{slug}.md"))
    if not candidates:
        candidates = list(rdir.rglob(f"{slug.lower()}.md"))
    if not candidates:
        return None
    try:
        text = candidates[0].read_text(encoding="utf-8")
    except OSError:
        return None
    # Count rounds (## Round N headings)
    rounds = re.findall(r"^## Round (\d+)", text, re.MULTILINE)
    rounds_spent = len(rounds)
    # Collect verdicts from round headers (## Round N: ... -> verdict in the round body)
    verdicts = []
    for rm in re.finditer(r"^## Round \d+.*?\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL):
        body = rm.group(1)
        v = re.search(r"(?:verdict|outcome|result)[:\s]+(\S+)", body, re.IGNORECASE)
        if v:
            verdicts.append(v.group(1).strip(".,"))
    # Plan review and completion
    has_plan = bool(re.search(r"^## Plan review", text, re.MULTILINE))
    has_completion = bool(re.search(r"^## Completion", text, re.MULTILINE))
    # Findings by severity: count P1/P2/P3 in finding lines
    p1 = len(re.findall(r"\bP1\b", text))
    p2 = len(re.findall(r"\bP2\b", text))
    p3 = len(re.findall(r"\bP3\b", text))
    # Spiral detection: RECURRING markers and finding class reopenings
    recurring = re.findall(r"RECURRING:\s*(.+)", text)
    redesigns = re.findall(r"^## Redesign:\s*(\S+)", text, re.MULTILINE)
    spiral = None
    if recurring:
        spiral = f"Recurring finding: {recurring[0].strip()}"
    elif redesigns:
        spiral = f"Class {redesigns[0]} triggered redesign"
    # Round cap from the pin
    round_cap = None
    pin_path = Path(".conclave/reviewers.toml")
    if pin_path.exists():
        try:
            pin_text = pin_path.read_text(encoding="utf-8")
            cap_match = re.search(r"pass_cap\s*=\s*(\d+)", pin_text)
            if cap_match:
                round_cap = int(cap_match.group(1))
        except OSError as exc:
            _errors.append(f"Cannot read reviewer pin: {exc}")
    return {
        "ref": ref,
        "rounds_spent": rounds_spent,
        "round_cap": round_cap,
        "has_plan_review": has_plan,
        "has_completion": has_completion,
        "findings": {"P1": p1, "P2": p2, "P3": p3},
        "verdicts": verdicts,
        "last_verdict": verdicts[-1] if verdicts else None,
        "spiral": spiral,
        "file": str(candidates[0]),
    }


def unattended_run():
    """Check if an unattended run is active."""
    path = Path("build/unattended-run.json")
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {
            "active": True,
            "writer": data.get("writer", "unknown"),
            "writer_model": data.get("writer_model", ""),
            "started": data.get("started", ""),
        }
    except (json.JSONDecodeError, OSError) as exc:
        _errors.append(f"Cannot read unattended run: {exc}")
        return None


def main():
    _errors.clear()
    stats = plan_stats()

    guard = campaign_guard()
    section = None
    review = None

    if guard and guard.get("run_file"):
        sec = current_section_from_run_file(guard["run_file"])
        if sec and not sec["stamped"]:
            section = sec
            items = section_items(sec["ref"])
            if items:
                section.update(items)
            review = review_state(sec["ref"])

    unattended = unattended_run()

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    output = {
        "plan": stats,
        "run": guard,
        "section": section,
        "review": review,
        "unattended": unattended,
        "checked": now,
        "errors": list(_errors),
    }
    json.dump(output, sys.stdout, indent=None)


if __name__ == "__main__":
    main()
