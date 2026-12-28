import argparse
import json
import sys
from urllib.request import urlopen

from decimal import Decimal


def units(value):
    scaled = Decimal(value) * 10_000_000
    if scaled < 0 or scaled != int(scaled):
        raise ValueError("invalid Stellar amount")
    return int(scaled)


URL = 'https://horizon-testnet.stellar.org/trades?order=desc&limit=100'


def analyze(data):
    rows = data["_embedded"]["records"]
    def asset(row, side):
        if row[side + '_asset_type'] == 'native':
            return 'XLM'
        return row[side + '_asset_code'] + ':' + row[side + '_asset_issuer']

    totals = {}
    for row in rows:
        pair = asset(row, 'base') + '/' + asset(row, 'counter')
        venue = totals.setdefault(pair, {}).setdefault(row['trade_type'],
                                                        dict(base=0, counter=0))
        for side in venue:
            venue[side] += units(row[side + '_amount'])
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--testnet", action="store_true")
    args = parser.parse_args()
    try:
        if args.testnet:
            with urlopen(URL, timeout=20) as response:
                data = json.load(response)
        else:
            data = json.load(sys.stdin)
        print(json.dumps(analyze(data), indent=2, sort_keys=True))
    except (OSError, KeyError, ValueError, TypeError, ArithmeticError) as error:
        sys.exit(f"Cannot process Horizon data: {error}")
