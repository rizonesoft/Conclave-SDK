#!/usr/bin/env python3
"""A read-only census of every review chain a repository keeps: per chain, the passes the reviewer returned, the
findings that held the stamp in each pass and the reconciliations spent, with a section's kept chains (`-chain<k>.md`,
`.revoked-<date>.md` and `.superseded-<date>.md`) folded into one section total beside its live chain. It reads the
findings files under the folder `layout.receipts` in `todo/plan.json` names (`docs/reviews` by default) with the
dispatcher's own reader, and the levels that hold a stamp from the repository's pin (`[schedule] blocking`; absent,
every level does). It never writes inside a scanned repository.

    python3 scripts/review-census.py                         this repository, a table
    python3 scripts/review-census.py --repo <path> [--repo <path> ...] [--json] [--top N]

Exit 0 when every repository and findings file was read, 2 when one could not be: each refusal is printed on standard
error (and listed under `refused` in JSON) and every readable row is still reported.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import os
import re
import subprocess
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[1]
PIN = Path(".conclave") / "reviewers.toml"
SEVERITIES = ("P1", "P2", "P3")
# D06-T03-s1.md (the live chain), D06-T03-s1-chain2.md (a kept chain), D06-T03-s1.revoked-2026-11-22.md (the chain
# of a stamp that was revoked) and D02-T02-s7.superseded-2026-11-12.md (a chain a later one replaced).
# Windows folds the case, so the match does too.
FINDINGS_NAME = re.compile(r"^D(\d{2})-T(\d{2})-s([1-9]\d*)"
                           r"(?:-chain([1-9]\d*)|\.(revoked|superseded)-(\d{4}-\d{2}-\d{2}))?\.md$", re.IGNORECASE)
# A finding is a list item, heading or bold-led paragraph whose lead names its severity, in the many shapes reviewers
# write: `1. **P2 · plan · ...`, `**P2 | Adversarial ...`, `- P1: ...`, `### P3 ...`, `3. **open, P1, repeated gap
# 3.**`, `3. **Gap 3, open, P1.**`, `7. **missing-in-scope, P2**`, and a table row `| P2 | Integration | ...`. The
# lead is the bold run when the item opens with one, else its first LEAD_CHARS characters. A lead whose last word on
# the gap is `closed` reports it shut, and the reply's own `HIGHEST:`, `RECURRING:` and `LENS` lines are not findings.
ITEM = re.compile(r"^[ ]{0,3}(?:#{1,6}[ \t]+)?(?P<marker>(?:\d{1,3}[.)]|[-*+])[ \t]+|\|[ \t]*)?(?P<bold>\*\*|__)?"
                  r"(?P<rest>.*)$")
SEVERITY = re.compile(r"(?<![A-Za-z0-9])P([123])(?![A-Za-z0-9])")
CLOSED = re.compile(r"\bclosed\b", re.IGNORECASE)
REOPENED = re.compile(r"\b(?:open|reopened|new|regression)\b", re.IGNORECASE)
NOT_FINDING = re.compile(r"^(?:HIGHEST|RECURRING|LENS|OVERALL|COMPLETION|RECONCILIATION|PLAN)\b", re.IGNORECASE)
LEAD_CHARS = 48
KINDS = ("plan", "round", "completion", "reconciliation")


def _load_beside(name):
    """scripts/<name>.py from this file's own folder, by path, as the dispatcher loads its neighbours."""
    path = Path(__file__).resolve().with_name(f"{name}.py")
    spec = importlib.util.spec_from_file_location(name.replace("-", "_") + "_for_census", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# A census writes nothing, not even a bytecode cache beside the command it runs from.
sys.dont_write_bytecode = True
dispatch = _load_beside("review-dispatch")
review_layout = dispatch.review_layout


def pin_levels(text):
    """The severities that hold a stamp in a pin's text: `[schedule] blocking`, or every level when it sets none."""
    data = tomllib.loads(text)
    schedule = data.get("schedule", {})
    levels = schedule.get("blocking", list(SEVERITIES)) if isinstance(schedule, dict) else list(SEVERITIES)
    if not (isinstance(levels, list) and levels and all(level in SEVERITIES for level in levels)):
        raise ValueError(f"{PIN.as_posix()}: [schedule] blocking is not a list of {', '.join(SEVERITIES)}")
    return levels


def blocking_levels(repo):
    """The blocking levels of `repo`'s working pin, every level when it has none. A pin that cannot be read is a
    refusal, not a guess."""
    path = Path(repo) / PIN
    if not path.is_file():
        return list(SEVERITIES)
    try:
        return pin_levels(path.read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(f"unreadable {PIN.as_posix()}: {exc}") from None


def committed_levels(repo, sha, cache):
    """The blocking levels of the pin committed at `sha` in `repo`, or None when git cannot show a readable one. A
    three-pass chain runs under the pin committed at its plan review's candidate, so that pin, not today's, says which
    of its findings held the stamp. Reads only: `git show` with optional locks off."""
    if sha not in cache:
        cache[sha] = None
        try:
            shown = subprocess.run(["git", "-C", str(repo), "show", f"{sha}:{PIN.as_posix()}"], capture_output=True,
                                   timeout=30, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
            if shown.returncode == 0:
                cache[sha] = pin_levels(shown.stdout.decode("utf-8"))
        except (OSError, subprocess.SubprocessError, UnicodeDecodeError, tomllib.TOMLDecodeError, ValueError):
            pass
    return cache[sha]

def finding_severity(line):
    """The severity a line opens a finding with (`P1`, `P2`, `P3`), or None when it opens none."""
    item = ITEM.match(line)
    if not item or not (item.group("marker") or item.group("bold")):
        return None
    rest = item.group("rest")
    if NOT_FINDING.match(rest.strip()):
        return None
    if item.group("bold"):
        end = rest.find(item.group("bold"))
        lead = rest[:end] if end >= 0 else rest[:LEAD_CHARS]
    else:
        lead = rest[:LEAD_CHARS]
    found = list(SEVERITY.finditer(lead))
    closed = list(CLOSED.finditer(lead))
    # `Gap 1, closed.` and `closed, P2:` shut a gap; `closed in code. P2 regression gap.` shuts one and opens another.
    if not found or (closed and not REOPENED.search(lead, closed[-1].end())):
        return None
    return f"P{found[-1].group(1)}"


def findings_count(review, levels):
    """How many findings in one review carry a severity in `levels`."""
    return sum(1 for line in (review or "").splitlines() if finding_severity(line) in levels)


def returned(kind, entry):
    """Whether a recorded pass is a review the reviewer returned, by the dispatcher's own predicates."""
    if kind == "round":
        return dispatch.returned_review(entry)
    return dispatch.returned_one_pass(entry, kind)


def passes(found, levels):
    """Every recorded pass of one findings file in file order, each with its kind, whether it returned, its
    `HIGHEST:` line and the count of its findings that hold the stamp."""
    keyed = {"plan": "plans", "round": "rounds", "completion": "completions", "reconciliation": "reconciliations"}
    rows = []
    for kind in KINDS:
        for entry in found[keyed[kind]]:
            back = returned(kind, entry)
            rows.append({"kind": kind, "line": entry["line"], "returned": back, "candidate": entry.get("candidate"),
                         "highest": dispatch.declared_highest(entry.get("review")) if back else None,
                         "blocking": findings_count(entry.get("review"), levels) if back else 0})
    rows.sort(key=lambda row: row["line"])
    return rows


def chain_row(repo, path, receipts_root, levels, cache):
    """One findings file as a census row, or a row naming it unreadable. Its findings are counted under the pin
    committed at its plan review's candidate (`blocking_source: plan-candidate`), or under the working pin's `levels`
    when there is no such review or git cannot show that pin (`current`)."""
    match = FINDINGS_NAME.match(path.name)
    ref = f"D{match.group(1)} T{match.group(2)} §{int(match.group(3))}"
    if match.group(4):
        chain = f"chain{match.group(4)}"
    else:
        chain = f"{match.group(5).lower()}-{match.group(6)}" if match.group(5) else "live"
    row = {"ref": ref, "chain": chain, "file": path.relative_to(receipts_root).as_posix()}
    try:
        found = dispatch.read_findings(path.read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, ValueError, RuntimeError) as exc:
        found, row["unreadable"] = None, str(exc)
    if found is None:
        row.setdefault("unreadable", "not as review-dispatch.py records it")
        return row
    plan = next((e for e in found["plans"] if returned("plan", e) and e.get("candidate")), None)
    held = committed_levels(repo, plan["candidate"], cache) if plan else None
    row["blocking"], row["blocking_source"] = (held, "plan-candidate") if held else (levels, "current")
    rows = passes(found, row["blocking"])
    back = [r for r in rows if r["returned"]]
    row.update({"passes": len(back), "attempts": len(rows),
                "reconciliations": sum(1 for r in back if r["kind"] == "reconciliation"),
                "blocking_per_pass": [r["blocking"] for r in back],
                "highest_per_pass": [r["highest"] for r in back],
                "pass_kinds": [r["kind"] for r in back]})
    return row


def census(repo):
    """The census of one repository: its findings folder, its working pin's blocking levels, one row per chain, one
    total per section with kept chains, and the summary. A repository with no findings folder has no chains."""
    repo = Path(repo).resolve()
    receipts = review_layout.receipts_folder(repo)
    levels = blocking_levels(repo)
    folder = repo / receipts
    files = sorted(p for p in folder.rglob("*.md") if FINDINGS_NAME.match(p.name) and p.is_file()) \
        if folder.is_dir() and not review_layout.linked(repo, receipts) else []
    cache = {}
    chains = [chain_row(repo, p, folder, levels, cache) for p in files]
    sections = {}
    for row in chains:
        sections.setdefault(row["ref"], []).append(row)
    totals = []
    for ref, rows in sorted(sections.items(), key=lambda item: ref_order(item[0])):
        readable = [r for r in rows if "unreadable" not in r]
        if len(rows) > 1:
            totals.append({"ref": ref, "chains": [r["chain"] for r in rows],
                           "passes": sum(r["passes"] for r in readable),
                           "reconciliations": sum(r["reconciliations"] for r in readable)})
    readable = [r for r in chains if "unreadable" not in r]
    summary = {"chains": len(chains), "unreadable": len(chains) - len(readable),
               "passes": sum(r["passes"] for r in readable),
               "reconciliations": sum(r["reconciliations"] for r in readable),
               "chains_with_5_or_more_reconciliations": sum(1 for r in readable if r["reconciliations"] >= 5)}
    return {"repo": str(repo), "receipts": receipts, "blocking": levels, "summary": summary, "chains": chains,
            "sections": totals}


def longest(result, top):
    """The `top` chains with the most reconciliations, ties broken by section number (`§2` before `§10`) and chain
    so the cut is stable."""
    readable = [r for r in result["chains"] if "unreadable" not in r]
    return sorted(readable, key=lambda r: (-r["reconciliations"], ref_order(r["ref"]), r["chain"]))[:top]


def ref_order(ref):
    """`D02 T01 §10` as (2, 1, 10), so sections sort by number rather than by text."""
    return tuple(int(n) for n in re.findall(r"\d+", ref))

def table(result, top):
    """One repository's census as text: the summary, then the `top` longest chains, then each section's total."""
    s = result["summary"]
    out = [f"{result['repo']} ({result['receipts']}, blocking {', '.join(result['blocking'])})",
           f"  chains {s['chains']}, passes {s['passes']}, reconciliations {s['reconciliations']}, "
           f"chains with 5 or more reconciliations {s['chains_with_5_or_more_reconciliations']}, "
           f"unreadable {s['unreadable']}"]
    for r in longest(result, top):
        per = " ".join(str(n) for n in r["blocking_per_pass"])
        out.append(f"  {r['ref']:<13} {r['chain']:<20} passes {r['passes']:>3}  reconciliations "
                   f"{r['reconciliations']:>3}  blocking per pass: {per}")
    for r in result["chains"]:
        if "unreadable" in r:
            out.append(f"  {r['ref']:<13} {r['chain']:<20} unreadable: {r['unreadable']}")
    for t in result["sections"]:
        out.append(f"  {t['ref']:<13} section total ({', '.join(t['chains'])}): passes {t['passes']}, "
                   f"reconciliations {t['reconciliations']}")
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Census every review chain a repository keeps.")
    parser.add_argument("--repo", action="append", help="a repository to read (repeatable; this one by default)")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    parser.add_argument("--top", type=int, default=10, help="the longest chains the table lists (default 10)")
    args = parser.parse_args(argv)
    results, refused = [], []
    for repo in args.repo or [str(ROOT)]:
        if not Path(repo).is_dir():
            refused.append({"repo": repo, "refused": "not a folder"})
            continue
        try:
            result = census(repo)
        except (review_layout.LayoutError, ValueError, OSError, tomllib.TOMLDecodeError) as exc:
            refused.append({"repo": repo, "refused": str(exc)})
            continue
        results.append(result)
        # A findings file that cannot be read leaves the census incomplete: its row stays, and the run says so.
        refused += [{"repo": repo, "refused": f"unreadable findings file {r['file']}: {r['unreadable']}"}
                    for r in result["chains"] if "unreadable" in r]
    if args.json:
        print(json.dumps({"repos": results, "refused": refused}, indent=2, ensure_ascii=False))
    else:
        print("\n\n".join(table(r, args.top) for r in results))
        for r in refused:
            print(f"refused: {r['repo']}: {r['refused']}", file=sys.stderr)
    return 2 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
