"""Qualify trusted local SDK installs using disposable fixtures. Pass one or more Git checkout paths."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from tests import test_campaign_guard as cases
from tests.test_codex_hook import load, run_tree


def section_handoff(repo):
    """Drive the installed graph and reviewer parser on a disposable two-section plan."""
    scripts = repo / "scripts"
    sys.path.insert(0, str(scripts / "lib"))
    import todo_graph
    from tests import test_todo_graph as graph_cases

    if Path(todo_graph.__file__).resolve() != scripts / "lib/todo_graph.py":
        raise RuntimeError("fixture did not load the installed graph")
    todo_graph.DISPATCHER = scripts / "review-dispatch.py"
    make_file, make_round = graph_cases.todo_file, graph_cases.envelope

    def dependent_file(rows):
        return make_file([rows[0], (2, "B", 0, "none", "§1")])

    def installed_round(*args, **kwargs):
        # Older receipt formats predate the writer-model line.
        if "Writer model" not in todo_graph.review_dispatch().ROUND_LINE.pattern:
            kwargs["writer_model"] = None
        return make_round(*args, **kwargs)

    fixture = graph_cases.Stamp("test_stamp_writes_receipt_and_validates")
    try:
        with patch.object(graph_cases, "todo_file", dependent_file), patch.object(graph_cases, "envelope", installed_round):
            fixture.setUp()
        rows = todo_graph.graph(fixture.root)
        fixture.assertEqual(todo_graph.disposition(rows["D00 T01 §2"], rows), 4)
        fixture.test_stamp_writes_receipt_and_validates()
        rows = todo_graph.graph(fixture.root)
        fixture.assertEqual(todo_graph.disposition(rows["D00 T01 §1"], rows), 3)
        fixture.assertEqual(todo_graph.disposition(rows["D00 T01 §2"], rows), 0)
    finally:
        fixture.tmp.cleanup()


def qualify(repo, variants, sections):
    hooks = subprocess.check_output(
        ["git", "-C", str(repo), "rev-parse", "--path-format=absolute", "--git-path", "hooks/pre-push"],
        text=True, timeout=15).strip()
    push_hook = Path(hooks)
    manifest = repo / ".codex/hooks.json"
    entries = json.loads(manifest.read_text(encoding="utf-8-sig")).get("hooks", {}).get("Stop", []) if manifest.is_file() else []
    handlers = [handler for entry in entries for handler in entry.get("hooks", [])]
    row = {"repo": str(repo), "pre_push": hooks if push_hook.is_file() and os.access(push_hook, os.X_OK) else None,
           "stop_handlers": len(handlers)}
    if not handlers:
        return {**row, "status": "no project Stop handler"}
    if not any("codex-campaign-hook.py" in handler.get("command", "") for handler in handlers):
        return {**row, "status": "independent Stop handler"}
    source = repo / "scripts/campaign_guard.py"
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if digest not in variants:
        installed = load("installed_campaign_guard", source)
        result = unittest.TestResult()
        with patch.object(cases, "guard", installed), patch.object(cases, "GUARD_PY", source):
            cases.StopHook("test_the_breaker_trips_after_three_blocks_without_progress").run(result)
            cases.Lifecycle("test_acquire_is_exclusive_and_a_handover_is_recorded").run(result)
        variants[digest] = result.wasSuccessful()
    # The current fixture drives the installed hook command and adapter separately in every checkout.
    code, lines = cases.guard._self_test(str(repo), only=".codex/hooks.json")
    files = [repo / "scripts" / path for path in ("todo-graph.py", "lib/todo_graph.py", "review-dispatch.py", "review_pin.py")]
    files += sorted((repo / "scripts/lib").glob("*.py"))
    missing = [str(path.relative_to(repo)) for path in files if not path.is_file()]
    if missing:
        handoff = "missing " + ", ".join(missing)
    else:
        signature = tuple((path.name, hashlib.sha256(path.read_bytes()).hexdigest()) for path in files)
        if signature not in sections:
            child = run_tree([sys.executable, "-B", "-m", "tests.qualify_installed_runners", "--section", str(repo)],
                             cwd=Path(__file__).resolve().parents[1], input=None, timeout=60)
            sections[signature] = "pass" if child.returncode == 0 else (child.stderr.strip().splitlines() or ["fixture failed"])[-1]
        handoff = sections[signature]
    return {**row, "guard_sha256": digest, "stop_and_handover": variants[digest], "section_handoff": handoff,
            "wiring": lines[-1], "status": "pass" if variants[digest] and code == 0 and handoff == "pass" else "fail"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repos", nargs="+", type=Path)
    parser.add_argument("--section", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.section:
        section_handoff(args.repos[0].resolve())
        return 0
    variants, sections = {}, {}
    failed = False
    for repo in args.repos:
        try:
            row = qualify(repo.resolve(), variants, sections)
        except (OSError, ValueError, ImportError, subprocess.SubprocessError) as error:
            row = {"repo": str(repo), "status": "fail", "reason": str(error)}
        print(json.dumps(row), flush=True)
        failed |= row["status"] == "fail"
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
