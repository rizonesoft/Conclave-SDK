"""The SDK's own review record read by scripts/review-census.py: every findings file is readable and in every pass
the worst finding the census counts is the one the reviewer's own HIGHEST line declares. A change to how the census
reads a finding's severity or state that misreads any recorded pass fails here (D00 T05 §1)."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("review_census_record", ROOT / "scripts" / "review-census.py")
census = importlib.util.module_from_spec(spec)
spec.loader.exec_module(census)


class ReviewRecordCensusTests(unittest.TestCase):
    def test_every_pass_of_the_record_agrees_with_its_highest_line(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = census.main(["--json", "--repo", str(ROOT)])
        data = json.loads(out.getvalue())
        self.assertEqual((code, data["refused"]), (0, []))
        repo = data["repos"][0]
        self.assertGreater(repo["summary"]["passes"], 900)
        disagreeing = [(r["file"], r["disagreeing_passes"]) for r in repo["chains"] if r["disagreeing_passes"]]
        self.assertEqual(disagreeing, [])


    def test_a_state_word_in_a_title_never_changes_a_recorded_finding(self):
        """The class behind reconciliations 1 to 3 of D00 T05 §1: a finding's state read from its title. Every
        recorded finding line with a bold lead keeps its reading when its title gains a state word, at its end or
        as its first word."""
        lines, changed = 0, []
        for path in sorted((ROOT / "docs" / "reviews").rglob("*.md")):
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                item = census.ITEM.match(line)
                if not item or item.group("bold") != "**" or "**" not in item.group("rest"):
                    continue
                before = census.finding_severity(line)
                if before is None and not census.SEVERITY.search(item.group("rest").split("**")[0]):
                    continue
                lines += 1
                cut = line.index("**", line.index("**") + 2)
                severity = census.SEVERITY.search(line, line.index("**"))
                edits = [f"{line[:cut]} that the reviewer marked {word}{line[cut:]}" for word in ("closed", "open", "new")]
                title = re.compile(r"[:.] ").search(line, severity.end(), cut) if severity else None
                label_goes_on = title and census.SEGMENT_SPLIT.split(line[title.end():cut])[0].strip(" *_`").lower() in (
                    "closed", "open", "new", "reopened")  # `P2 gap: closed.`: the label ends after the state
                if title and not label_goes_on:  # a title that starts with a state word, right after the label
                    edits += [f"{line[:title.end()]}{word} tickets lose receipts {line[title.end():]}"
                              for word in ("Closed", "Open")]
                for edited in edits:
                    if census.finding_severity(edited) != before:
                        changed.append((path.name, edited[:100]))
        self.assertGreater(lines, 1000)
        self.assertEqual(changed, [])


if __name__ == "__main__":
    unittest.main()
