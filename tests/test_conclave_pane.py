"""The Conclave mod's reader works in any project's folder, and takes the plan's place as the mod's own check does."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "mods/conclave/conclave-pane.py"


class PaneReader(unittest.TestCase):
    def test_the_plan_is_read_where_the_project_keeps_it(self):
        for named, plan in [
            ('{"layout": {"plan": "docs/plan.md"}}', "docs/plan.md"),
            ('{"layout": {"plan": null}}', "todo/implementation-plan.md"),
            ('{"layout": null}', "todo/implementation-plan.md"),
            ("[]", "todo/implementation-plan.md"),
            (None, "todo/implementation-plan.md"),
        ]:
            with self.subTest(named=named), tempfile.TemporaryDirectory() as folder:
                project = Path(folder)
                (project / "todo").mkdir()
                (project / "docs").mkdir()
                if named is not None:
                    (project / "todo/plan.json").write_text(named, encoding="utf-8")
                (project / plan).write_text("| [x] | one |\n| [ ] | two |\n", encoding="utf-8")
                ran = subprocess.run([sys.executable, str(SCRIPT)], cwd=project, capture_output=True, text=True,
                                     timeout=30)
                self.assertEqual(ran.returncode, 0, ran.stderr)
                shown = json.loads(ran.stdout)
                self.assertEqual((shown["plan"]["verified"], shown["plan"]["total"], shown["errors"]), (1, 2, []))


if __name__ == "__main__":
    unittest.main()
