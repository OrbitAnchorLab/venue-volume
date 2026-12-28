# venue-volume

Compare exchange and liquidity pool turnover by ordered asset pair and venue. Reverse pairs stay separate. Amounts use integer units of 10^-7.

## Run

Use Python 3.11 or newer. No installation or keys are needed.

```sh
python3 report.py < example.json
python3 report.py --testnet
python3 -m unittest
```

The live command reads a single response from [trades](https://horizon-testnet.stellar.org/trades?order=desc&limit=100).
For offline analysis pipe a Horizon JSON response into standard input.
Use a single network and avoid overlapping records. No pagination or deduplication is performed.

## Example output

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

## Contributing

Include a minimal synthetic Horizon fixture and a regression test with each behavior change.
Keep tests offline and avoid including private customer data.

Licensed under Apache-2.0.
