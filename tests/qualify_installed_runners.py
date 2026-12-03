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
from tests.test_codex_hook import load


def qualify(repo, variants):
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
    return {**row, "guard_sha256": digest, "stop_and_handover": variants[digest],
            "wiring": lines[-1], "status": "pass" if variants[digest] and code == 0 else "fail"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repos", nargs="+", type=Path)
    variants = {}
    failed = False
    for repo in parser.parse_args().repos:
        try:
            row = qualify(repo.resolve(), variants)
        except (OSError, ValueError, ImportError, subprocess.SubprocessError) as error:
            row = {"repo": str(repo), "status": "fail", "reason": str(error)}
        print(json.dumps(row), flush=True)
        failed |= row["status"] == "fail"
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
