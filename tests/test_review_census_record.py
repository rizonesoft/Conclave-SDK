"""The SDK's own review record read by scripts/review-census.py: every findings file is readable and in every pass
the worst finding the census counts is the one the reviewer's own HIGHEST line declares. A change to how the census
reads a finding's severity or state that misreads any recorded pass fails here (D00 T05 §1)."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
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


if __name__ == "__main__":
    unittest.main()
