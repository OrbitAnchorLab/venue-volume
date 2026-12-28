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

    def test_hourly_utc_boundaries_shares_and_total_reconciliation(self):
        self.data = json.loads(Path("hourly.json").read_text())
        result = self.cli("--hourly", "--shares")
        self.assertEqual(result.returncode, 0, result.stderr)
        report_data = json.loads(result.stdout)
        hours = report_data["hours"]
        self.assertEqual(
            list(hours), ["2024-01-01T00:00:00Z", "2024-01-01T01:00:00Z"]
        )
        self.assertEqual(
            hours["2024-01-01T00:00:00Z"]["XLM/USD:B"]["orderbook"]["base_share"],
            "1/3",
        )
        self.assertEqual(
            hours["2024-01-01T00:00:00Z"]["XLM/USD:B"]["liquidity_pool"][
                "base_share"
            ],
            "2/3",
        )
        self.assertEqual(
            hours["2024-01-01T01:00:00Z"]["XLM/USD:B"]["orderbook"]["base_share"],
            "3/4",
        )
        self.assertEqual(
            hours["2024-01-01T01:00:00Z"]["XLM/USD:B"]["liquidity_pool"][
                "base_share"
            ],
            "1/4",
        )

        for pair, venues in report_data["total"].items():
            for venue, totals in venues.items():
                for side in ("base", "counter"):
                    self.assertEqual(
                        totals[side],
                        sum(
                            bucket[pair][venue][side]
                            for bucket in hours.values()
                        ),
                    )
