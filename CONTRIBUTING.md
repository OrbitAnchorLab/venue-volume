# Contributing to venue-volume

## Group fills into UTC volume buckets

A single total hides periods when liquidity shifts between venues. Support optional hourly grouping using ledger_close_time.

Define half-open UTC windows. Test exact hour boundaries, equivalent timezone offsets and fills in reverse order. Check that summing buckets reproduces each venue total and compute shares within each bucket.

Check [open issues](https://github.com/OrbitAnchorLab/venue-volume/issues) for current work. Other use cases are welcome.

## Reproduce a problem

Run `python3 report.py --shares < workflow.json` as a reference. Include your Python version, exact command, expected output and a minimal synthetic response. Keep secrets, customer identifiers and transaction histories out of public reports.

## Check your setup

From a fresh checkout, run these commands before changing code. No network connection or Python packages are needed after cloning.

```sh
git clone https://github.com/OrbitAnchorLab/venue-volume.git
cd venue-volume
python3 -m unittest -v
python3 report.py < example.json
```

[Try the demo](https://orbitanchorlab.github.io/.github/#demo/venue-volume) and compare it with the [first example in the README](README.md). See [issue #1](https://github.com/OrbitAnchorLab/venue-volume/issues/1) for the task status and discussion. If you plan to work on it, share your approach there so other contributors can coordinate.

## Submit a change

1. Start from main and create a topic branch.
2. Add a failing example to test_workflows.py. Keep network access out of the test suite.
3. Update `stellar_venue_volume.py` and preserve the default JSON format unless a migration is documented.
4. Run `python3 -m unittest -v` and replay both README examples.
5. Explain the user impact in the pull request and include before and after output.

Live Testnet checks are optional. Record the network, observation time and sample size when describing a live result.
