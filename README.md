# venue-volume

Compare exchange and liquidity pool turnover by ordered asset pair and venue. Reverse pairs stay separate. Amounts use integer units of 10^-7.

## Reconcile reversed trades

[Try the interactive demo](https://orbitanchorlab.github.io/.github/#demo/venue-volume) · [Contributor task](https://github.com/OrbitAnchorLab/venue-volume/issues/1)

The two order book fills combine to 9 USD:BANK and 3 XLM. The pool fill remains separate. The table reports integer units of 0.0000001.

Choose **Download JSON** in the demo. From this repository, run the following with the downloaded file in your current directory. This example uses synthetic records and requires only Python 3.11 or newer.

```sh
python3 report.py --merge-reverse < venue-volume-demo.snapshot.json
```

## Install the preview

From a source checkout on Python 3.11 or newer, run these commands in a virtual environment. The installed command has no runtime dependencies beyond Python.

```sh
python -m pip install .
stellar-venue-volume --version
stellar-venue-volume --testnet --save-input testnet.snapshot.json > first.json
stellar-venue-volume < testnet.snapshot.json > replay.json
diff -u first.json replay.json
```

The last command should produce no differences. Use a fresh filename for each capture. The CLI refuses to replace an existing snapshot. A snapshot contains the input to the analysis, including any identifiers in the response. Keep it private when processing customer data.

Use `--mainnet` for read-only access to the public Stellar network. Without a network option the command reads stdin. Snapshots do not record the network, so keep the network name in your filename.

## Combine reversed trading pairs

```sh
stellar-venue-volume --merge-reverse --shares < workflow.json
```

Pair normalization sorts the two full asset identifiers lexicographically. When the order changes, base and counter quantities swap before aggregation. For example, a fill of 1 XLM against 3 USD:B becomes 3 USD:B against 1 XLM. Shares and prices then use the new base. Venue types and different issuers stay separate. This changes the unit of the displayed price for reversed pairs. Use default output to retain the original direction.

## Python integration

```python
import json
from pathlib import Path
from stellar_venue_volume import analyze

snapshot = json.loads(Path("testnet.snapshot.json").read_text())
print(analyze(snapshot))
```

## Try it offline

Use Python 3.11 or newer with the standard library. Run from the repository root. The sample identifiers are synthetic.

```sh
python3 report.py < example.json
```

```json
{
  "XLM/USD:B": {
    "orderbook": {
      "base": 2,
      "counter": 40000000
    }
  }
}
```

## Compute exact execution prices and venue shares

```sh
python3 report.py --shares < workflow.json
```

For XLM/USD:B the order book trades 1 XLM for 3 USD and the pool trades 2 XLM for 4 USD. Their shares of base volume are 1/3 and 2/3. Aggregate price is total counter divided by total base within each venue.

```json
{
  "XLM/USD:B": {
    "liquidity_pool": {
      "base": 20000000,
      "base_share": "2/3",
      "counter": 40000000,
      "counter_per_base": "2"
    },
    "orderbook": {
      "base": 10000000,
      "base_share": "1/3",
      "counter": 30000000,
      "counter_per_base": "3"
    }
  }
}
```

Ratios are exact strings. Undefined ratios are null. The ordered pair determines the denominator. A reversed pair stays separate. These are historical fills within the sample, so they cannot establish a current executable quote.

## Group volume into UTC hours

Use `--hourly` to group fills by `ledger_close_time`. Each key in `hours` is the UTC hour start. Its window is half-open, `[start, start + 1 hour)`. Timestamps are normalized to UTC before flooring, so equivalent timezone offsets share a bucket and a fill exactly on an hour boundary belongs to the new hour. Base and counter amounts across all hourly buckets add up to the corresponding amounts in `total`. With `--shares`, each bucket's venue shares are computed against that bucket's base volume.

```sh
python3 report.py --hourly --shares < hourly.json
```

The fixture is intentionally out of order. The orderbook fill at 01:00Z is in the second bucket, while `01:00+01:00` and `19:00-05:00` are both in the first bucket at 00:00Z.

```json
{
  "hours": {
    "2024-01-01T00:00:00Z": {
      "XLM/USD:B": {
        "liquidity_pool": {
          "base": 20000000,
          "base_share": "2/3",
          "counter": 40000000,
          "counter_per_base": "2"
        },
        "orderbook": {
          "base": 10000000,
          "base_share": "1/3",
          "counter": 30000000,
          "counter_per_base": "3"
        }
      }
    },
    "2024-01-01T01:00:00Z": {
      "XLM/USD:B": {
        "liquidity_pool": {
          "base": 10000000,
          "base_share": "1/4",
          "counter": 40000000,
          "counter_per_base": "4"
        },
        "orderbook": {
          "base": 30000000,
          "base_share": "3/4",
          "counter": 60000000,
          "counter_per_base": "2"
        }
      }
    }
  },
  "total": {
    "XLM/USD:B": {
      "liquidity_pool": {
        "base": 30000000,
        "base_share": "3/7",
        "counter": 80000000,
        "counter_per_base": "8/3"
      },
      "orderbook": {
        "base": 40000000,
        "base_share": "4/7",
        "counter": 90000000,
        "counter_per_base": "9/4"
      }
    }
  }
}
```

Add paired `--coverage-start` and `--coverage-end` bounds to `--hourly` to see which UTC hours in a window have no observed fills. The bounds must be timezone-aware and align to UTC hours after normalization; the start is included and the end excluded. The `coverage` summary counts expected, observed and unobserved hours across all venues and pairs, and lists missing hours as compact contiguous ranges. Totals and hourly buckets are unchanged — the bounds affect coverage only.

```sh
python3 report.py --hourly --coverage-start 2024-01-01T00:00:00Z --coverage-end 2024-01-01T06:00:00Z < hourly.json
```

For `hourly.json` the fills land in the 00:00Z and 01:00Z buckets, so `coverage` reports 6 expected hours, 2 observed, 4 unobserved, and one range `[2024-01-01T02:00:00Z, 2024-01-01T06:00:00Z)`. An unobserved hour only means no fill in the supplied sample fell in it: a quiet market and an incomplete export can both produce unobserved hours, so it is not proof that nothing traded.

## Break down liquidity-pool volume by pool

Use `--by-pool` to include a `pools` section alongside the existing venue `total`. Pool IDs are read from either `base_liquidity_pool_id` or `counter_liquidity_pool_id`. A missing ID is reported under `unknown`, and contradictory nonempty IDs are rejected. Each pool reports integer base/counter units and fill count. Orderbook fills remain only in the venue total. `--merge-reverse` swaps amounts for the pool breakdown while preserving the pool ID.

```sh
python3 report.py --by-pool --merge-reverse < pools.json
```

This synthetic input includes two known pools, a missing-ID pool, a repeated trade ID, a reverse fill and an orderbook fill. Pool amounts reconcile to the `liquidity_pool` total while the orderbook stays separate.

```json
{
  "pools": {
    "USD:B/XLM": {
      "POOL1": {"base": 70000000, "counter": 30000000, "fills": 2},
      "POOL2": {"base": 50000000, "counter": 10000000, "fills": 1},
      "unknown": {"base": 60000000, "counter": 20000000, "fills": 1}
    }
  },
  "total": {
    "USD:B/XLM": {
      "liquidity_pool": {"base": 180000000, "counter": 60000000},
      "orderbook": {"base": 80000000, "counter": 50000000}
    }
  }
}
```

You can combine both views. The `hours` section groups venues by UTC hour
and `pools` reports each pool across the whole sample. Both views use the
same deduplicated trades. For example, the two pool fills in `hourly.json`
lack IDs, so they appear together under `unknown` with a fill count of 2.

```sh
python3 report.py --hourly --by-pool --shares --merge-reverse < hourly.json
```

## Read Stellar Testnet

```sh
python3 report.py --testnet --pages 2
```

[Inspect the raw Horizon response](https://horizon-testnet.stellar.org/trades?order=desc&limit=100). The offline command expects the same JSON structure. Save the raw response to replay an observation later. Report output has a different structure.

Live reads default to one page. Use `--pages N` with either network for 1 to 20 pages, each containing up to 100 rows. The last paging token selects the next page. An empty page stops the scan. Pages can change during collection. Identical records sharing a `id` count once. Conflicting copies cause an error. Rows without this field count individually. Input amounts are nonnegative decimal strings with up to seven fractional digits. Integer amounts in the output use units of 0.0000001 of the corresponding asset.

The CLI writes JSON to stdout. Input and network errors return status 1 with a diagnostic on stderr. Invalid command options return status 2. The tool reads public data and never needs a wallet or signing key.

## Development

Run `python3 -m unittest -v` for the offline suite. See [contributing](CONTRIBUTING.md) for a project idea and how to report an unexpected result.

Licensed under [Apache-2.0](LICENSE).
