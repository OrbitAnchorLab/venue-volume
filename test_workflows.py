import json
import subprocess
import sys
import unittest
from pathlib import Path

import report


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(Path("example.json").read_text())
        self.rows = self.data.get("_embedded", {}).get("records", [])

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "report.py", *args],
            check=False,
            input=json.dumps(self.data),
            text=True,
            capture_output=True,
        )

    def test_invalid_input_writes_no_report(self):
        self.data = {}
        result = self.cli()
        self.assertEqual(result.returncode, 1)
        self.assertFalse(result.stdout)
        self.assertNotIn("Traceback", result.stderr)

    def test_cursor_escaping_and_empty_page(self):
        calls = []

        def fetch(url):
            calls.append(url)
            return {
                "_embedded": {
                    "records": [{"paging_token": "a&b"}] if len(calls) == 1 else []
                }
            }

        result = report.fetch_pages(3, fetch)
        self.assertEqual(len(report.records(result)), 1)
        self.assertEqual(calls, [report.URL, report.URL + "&cursor=a%26b"])

    def test_stalled_cursor(self):
        with self.assertRaisesRegex(ValueError, "stalled"):
            report.fetch_pages(
                3, lambda url: {"_embedded": {"records": [{"paging_token": "a"}]}}
            )

    def test_offline_pagination_rejected(self):
        self.assertEqual(self.cli("--pages", "2").returncode, 2)

    def test_duplicate_and_conflicting_identity(self):
        row = self.rows[0]
        row["id"] = "same"
        expected = report.analyze(self.data)
        self.rows.append(row.copy())
        self.assertEqual(report.analyze(self.data), expected)
        self.rows[-1]["other"] = True
        with self.assertRaisesRegex(ValueError, "conflicting"):
            report.analyze(self.data)

    def test_amount_precision(self):
        self.assertEqual(report.units("922337203685.4775807"), 2**63 - 1)
        for value in (
            "922337203685.4775808",
            "0.00000001",
            "-1",
            "Infinity",
            "1e3",
            0.2,
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                report.units(value)

    def test_venue_shares(self):
        self.rows[1].update(trade_type="liquidity_pool", base_amount="0.0000002")
        venues = json.loads(self.cli("--shares").stdout)["XLM/USD:B"]
        self.assertEqual(venues["orderbook"]["base_share"], "1/3")
        self.assertEqual(venues["liquidity_pool"]["counter_per_base"], "10000000")

    def test_zero_quantity(self):
        for row in self.rows:
            row["base_amount"] = "0"
        venue = report.summarize(report.analyze(self.data))["XLM/USD:B"]["orderbook"]
        self.assertIsNone(venue["base_share"])
        self.assertIsNone(venue["counter_per_base"])

    def test_pool_breakdown_reconciles_after_reverse_merge(self):
        self.data = json.loads(Path("pools.json").read_text())
        result = self.cli("--by-pool", "--merge-reverse")
        self.assertEqual(result.returncode, 0, result.stderr)
        report_data = json.loads(result.stdout)
        pair = "USD:B/XLM"
        self.assertEqual(
            report_data["pools"][pair],
            {
                "POOL1": {"base": 70_000_000, "counter": 30_000_000, "fills": 2},
                "POOL2": {"base": 50_000_000, "counter": 10_000_000, "fills": 1},
                "unknown": {"base": 60_000_000, "counter": 20_000_000, "fills": 1},
            },
        )
        pool_total = report_data["total"][pair]["liquidity_pool"]
        self.assertEqual(
            pool_total["base"],
            sum(pool["base"] for pool in report_data["pools"][pair].values()),
        )
        self.assertEqual(
            pool_total["counter"],
            sum(pool["counter"] for pool in report_data["pools"][pair].values()),
        )
        self.assertEqual(report_data["total"][pair]["orderbook"]["base"], 80_000_000)
        self.assertEqual(
            report_data["total"][pair]["orderbook"]["counter"], 50_000_000
        )

    def test_conflicting_pool_ids_rejected(self):
        self.data = json.loads(Path("pools.json").read_text())
        self.rows = self.data["_embedded"]["records"]
        self.rows[0]["counter_liquidity_pool_id"] = "POOL2"
        self.rows[1]["counter_liquidity_pool_id"] = "POOL2"
        result = self.cli("--by-pool")
        self.assertEqual(result.returncode, 1)
        self.assertFalse(result.stdout)
        self.assertIn("conflicting liquidity pool ids", result.stderr)
