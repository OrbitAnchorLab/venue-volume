import json
import unittest
from pathlib import Path

from report import analyze


class ReportTest(unittest.TestCase):
    def test_example(self):
        data = json.loads(Path("example.json").read_text())
        self.assertEqual(
            analyze(data),
            {"XLM/USD:B": {"orderbook": {"base": 2, "counter": 40000000}}},
        )

    def test_missing_fields(self):
        with self.assertRaises(KeyError):
            analyze({})
