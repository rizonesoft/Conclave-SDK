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
CUT = "2026-11-30T16:42:00Z"  # the re-plan of D00 T05 §1: every pass recorded by then was read and checked
spec = importlib.util.spec_from_file_location("review_census_record", ROOT / "scripts" / "review-census.py")
census = importlib.util.module_from_spec(spec)
spec.loader.exec_module(census)


class ReviewRecordCensusTests(unittest.TestCase):
    def test_every_pass_of_the_record_up_to_the_cut_agrees_with_its_highest_line(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = census.main(["--json", "--repo", str(ROOT)])
        data = json.loads(out.getvalue())
        self.assertEqual((code, data["refused"]), (0, []))
        repo = data["repos"][0]
        # The record up to the re-plan of D00 T05 §1 is held to zero; a later pass that disagrees is the census doing
        # its job on a reviewer's reply, reported rather than failed here.
        disagreeing = [(r["file"], n) for r in repo["chains"] for n in r["disagreeing_passes"]
                       if (r["runs_per_pass"][n - 1] or "") <= CUT]
        self.assertEqual(disagreeing, [])
        # One recorded pass names its findings only in a lead-in sentence (Two P2 findings remain in `--rerun`:) and
        # labels none of them: its count is unknown and the census reports it as unlabelled.
        unlabelled = [(r["file"], n) for r in repo["chains"] for n in r["unlabelled_passes"]
                      if (r["runs_per_pass"][n - 1] or "") <= CUT]
        self.assertEqual(unlabelled, [("01-forge/stamp-evidence-red-fix.md", 3)])
        self.assertGreater(sum(1 for r in repo["chains"] for run in r["runs_per_pass"] if (run or "") <= CUT), 900)


    def test_a_state_word_in_a_title_never_changes_a_recorded_finding(self):
        """The class behind every reconciliation of D00 T05 §1: a finding's state read from its title. Every recorded
        finding line with a bold lead keeps its reading when its title starts or ends with a state word, in every
        Markdown form (`closed`, `Closed`, `open`, `new` and `reopened`) and joined by every label mark a title can carry, or the census reports the reading as
        ambiguous: a count that rests on such a wording is never silent."""
        forms = [f.format(w=w) for w in ("closed", "Closed", "open", "new", "reopened")
                 for f in ("{w}", "`{w}`", "_{w}_", "*{w}*", "`{w}: false`")]
        joins = (": ", ", ", "/", " ", "`: ")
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
                edits = [f"{line[:cut]} that the reviewer marked {form}{line[cut:]}" for form in forms]
                title = re.compile(r"[:.] ").search(line, severity.end(), cut) if severity else None
                label_goes_on = title and census.SEGMENT_SPLIT.split(line[title.end():cut])[0].strip(" *_`").lower() in (
                    "closed", "open", "new", "reopened")  # `P2 gap: closed.`: the label ends after the state
                if title and not label_goes_on:  # a title that starts with a state word, right after the label
                    edits += [f"{line[:title.end()]}{form}{join}tickets lose receipts {line[title.end():]}"
                              for form in forms for join in joins]
                if severity and severity.end() <= cut:  # a title joined straight to the severity by a label mark
                    edits += [f"{line[:severity.end()]}{mark}{form}: tickets lose receipts{line[severity.end():]}"
                              for form in forms for mark in (", ", " | ", " / ", " · ")]
                for edited in edits:
                    # A reading may change only where the census says it cannot tell label from title.
                    severity_now, ambiguous = census.read_finding(edited)
                    if severity_now != before and not ambiguous:
                        changed.append((path.name, edited[:110]))
        self.assertGreater(lines, 1000)
        self.assertEqual(changed[:20], [])

if __name__ == "__main__":
    unittest.main()
