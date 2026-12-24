"""The Conclave mod's reader works in any project's folder, and takes the plan's place as the mod's own check does."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "mods/conclave/conclave-pane.py"


@pytest.mark.parametrize("named, plan", [
    ('{"layout": {"plan": "docs/plan.md"}}', "docs/plan.md"),
    ('{"layout": {"plan": null}}', "todo/implementation-plan.md"),
    ('{"layout": null}', "todo/implementation-plan.md"),
    ("[]", "todo/implementation-plan.md"),
    (None, "todo/implementation-plan.md"),
])
def test_the_plan_is_read_where_the_project_keeps_it(tmp_path, named, plan):
    (tmp_path / "todo").mkdir()
    (tmp_path / "docs").mkdir()
    if named is not None:
        (tmp_path / "todo/plan.json").write_text(named)
    (tmp_path / plan).write_text("| [x] | one |\n| [ ] | two |\n")
    ran = subprocess.run([sys.executable, str(SCRIPT)], cwd=tmp_path, capture_output=True, text=True, timeout=30)
    assert ran.returncode == 0, ran.stderr
    shown = json.loads(ran.stdout)
    assert (shown["plan"]["verified"], shown["plan"]["total"], shown["errors"]) == (1, 2, [])
