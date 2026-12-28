import json
import subprocess
import sys
import unittest
from pathlib import Path

import stellar_venue_volume as app


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(Path("example.json").read_text())

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "report.py", *args],
            input=json.dumps(self.data),
            text=True,
            capture_output=True,
            check=False,
        )

    def test_reverse(self):
        data = {
            "A/B": {"book": {"base": 1, "counter": 2}},
            "B/A": {"book": {"base": 3, "counter": 4}},
        }
        self.assertEqual(
            app.normalize_pairs(data), {"A/B": {"book": {"base": 5, "counter": 5}}}
        )

    def test_venue_shares(self):
        data = {
            "A/B": {"book": {"base": 1, "counter": 2}},
            "B/A": {"pool": {"base": 3, "counter": 4}},
        }
        report = app.summarize(app.normalize_pairs(data))
        self.assertEqual(report["A/B"]["pool"]["base_share"], "4/5")

    def test_issuer_identity(self):
        item = {"book": {"base": 1, "counter": 2}}
        self.assertEqual(
            len(app.normalize_pairs({"XLM/USD:A": item, "USD:B/XLM": item})), 2
        )

    def test_cli(self):
        result = json.loads(self.cli("--merge-reverse", "--shares").stdout)
        self.assertEqual(
            result["USD:B/XLM"]["orderbook"]["counter_per_base"], "1/20000000"
        )
