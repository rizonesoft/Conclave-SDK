"""The SDK's own review record read by scripts/review-census.py: every findings file is readable, and in every pass
recorded up to the cut the worst finding the census counts is the one the reviewer's own HIGHEST line declares, with
exactly one pass that labels none of its findings. A change to how the census reads a finding's severity or state
that misreads any recorded pass fails here (D00 T05 §1); the label shapes themselves are tested on a fixed fixture in
kits/reviewer/templates/scripts/tests/test_review_census.py."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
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


if __name__ == "__main__":
    unittest.main()
