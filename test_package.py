import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import stellar_venue_volume as app


class IntegrationTests(unittest.TestCase):
    def run_cli(self, *options):
        output = io.StringIO()
        with (
            patch("sys.argv", ["stellar-venue-volume", *options]),
            patch("sys.stdout", output),
            patch("sys.stderr", io.StringIO()),
            patch("sys.stdin", io.StringIO(Path("example.json").read_text())),
        ):
            code = app.main()
        return code, output.getvalue()

    def test_snapshot_replay_and_no_clobber(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.json"
            code, report = self.run_cli("--save-input", str(path))
            self.assertEqual(code, 0)
            self.assertEqual(
                app.analyze(json.loads(path.read_text())), json.loads(report)
            )
            path.write_text("existing")
            self.assertEqual(self.run_cli("--save-input", str(path)), (1, ""))
            self.assertEqual(path.read_text(), "existing")

    def test_network_is_explicit(self):
        with patch.object(
            app, "fetch", return_value=json.loads(Path("example.json").read_text())
        ) as fetch:
            self.assertEqual(self.run_cli()[0], 0)
            fetch.assert_not_called()
            self.assertEqual(self.run_cli("--mainnet")[0], 0)
            self.assertTrue(
                fetch.call_args.args[0].startswith("https://horizon.stellar.org/")
            )
            self.assertEqual(self.run_cli("--testnet")[0], 0)
            fetch.assert_called_with(app.URL)

    def test_networks_are_exclusive(self):
        with self.assertRaises(SystemExit) as caught:
            self.run_cli("--testnet", "--mainnet")
        self.assertEqual(caught.exception.code, 2)
