"""Compare exchange and liquidity pool turnover by ordered asset pair and venue."""

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import urlopen

URL = "https://horizon-testnet.stellar.org/trades?order=desc&limit=100"


def units(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{1,12}(?:[.][0-9]{1,7})?", value
    ):
        raise ValueError(
            "expected a nonnegative decimal string with up to seven fractional digits"
        )
    whole, _, fraction = value.partition(".")
    result = int(whole) * 10_000_000 + int(fraction.ljust(7, "0"))
    if result > 2**63 - 1:
        raise ValueError("amount exceeds signed 64-bit range")
    return result


def records(data):
    rows = data["_embedded"]["records"]
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError("expected an array of Horizon records")
    return rows


def fetch_pages(count, fetch, endpoint=URL):
    combined = []
    cursors = set()
    url = endpoint
    for index in range(count):
        batch = records(fetch(url))
        if not batch:
            break
        combined.extend(batch)
        if index + 1 < count:
            cursor = batch[-1]["paging_token"]
            if not cursor or cursor in cursors:
                raise ValueError("missing or stalled Horizon cursor")
            cursors.add(cursor)
            url = endpoint + "&" + urlencode({"cursor": cursor})
    return {"_embedded": {"records": combined}}


def unique(rows):
    seen = {}
    for record in rows:
        key = record.get("id")
        if key is not None:
            if not isinstance(key, str) or not key:
                raise ValueError("invalid id")
            if key in seen:
                if seen[key] != record:
                    raise ValueError(f"conflicting records for {key}")
                continue
            seen[key] = record
        yield record


def asset(row, side):
    if row[side + "_asset_type"] == "native":
        return "XLM"
    return row[side + "_asset_code"] + ":" + row[side + "_asset_issuer"]


def analyze(data):
    rows = records(data)
    totals = {}
    for row in unique(rows):
        pair = asset(row, "base") + "/" + asset(row, "counter")
        venue = totals.setdefault(pair, {}).setdefault(
            row["trade_type"], {"base": 0, "counter": 0}
        )
        for side in venue:
            venue[side] += units(row[side + "_amount"])
    return totals


def utc_hour(value):
    if not isinstance(value, str):
        raise ValueError("expected timezone-aware ledger_close_time")
    timestamp = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        closed = datetime.fromisoformat(timestamp)
    except ValueError as error:
        raise ValueError("invalid ledger_close_time") from error
    if closed.tzinfo is None or closed.utcoffset() is None:
        raise ValueError("ledger_close_time must include a timezone")
    return closed.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def analyze_hourly(data):
    rows = list(unique(records(data)))
    groups = {}
    for row in rows:
        start = utc_hour(row["ledger_close_time"])
        groups.setdefault(start, []).append(row)
    return {
        "total": analyze({"_embedded": {"records": rows}}),
        "hours": {
            start.isoformat().replace("+00:00", "Z"): analyze(
                {"_embedded": {"records": grouped_rows}}
            )
            for start, grouped_rows in sorted(groups.items())
        },
    }


def liquidity_pool_id(row):
    identifiers = []
    for field in ("base_liquidity_pool_id", "counter_liquidity_pool_id"):
        value = row.get(field)
        if value is None or value == "":
            continue
        if not isinstance(value, str) or not value.strip():
            raise ValueError("invalid liquidity pool id")
        identifiers.append(value)
    if len(set(identifiers)) > 1:
        raise ValueError("conflicting liquidity pool ids")
    return identifiers[0] if identifiers else "unknown"


def analyze_pools(data):
    pools = {}
    for row in unique(records(data)):
        if row["trade_type"] != "liquidity_pool":
            continue
        pair = asset(row, "base") + "/" + asset(row, "counter")
        pool_id = liquidity_pool_id(row)
        amounts = pools.setdefault(pair, {}).setdefault(
            pool_id, {"base": 0, "counter": 0, "fills": 0}
        )
        amounts["base"] += units(row["base_amount"])
        amounts["counter"] += units(row["counter_amount"])
        amounts["fills"] += 1
    return pools


def summarize(totals):
    from fractions import Fraction

    for venues in totals.values():
        total = sum(v["base"] for v in venues.values())
        for amounts in venues.values():
            base = amounts["base"]
            amounts["base_share"] = str(Fraction(base, total)) if total else None
            amounts["counter_per_base"] = (
                str(Fraction(amounts["counter"], base)) if base else None
            )
    return totals


def normalize_pairs(totals):
    normalized = {}
    for pair, venues in totals.items():
        left, right = pair.split("/")
        reverse = left > right
        key = right + "/" + left if reverse else pair
        for venue, values in venues.items():
            target = normalized.setdefault(key, {}).setdefault(
                venue, {"base": 0, "counter": 0}
            )
            target["base"] += values["counter" if reverse else "base"]
            target["counter"] += values["base" if reverse else "counter"]
            if "fills" in values:
                target["fills"] = target.get("fills", 0) + values["fills"]
    return normalized


def volume_report(data, *, hourly=False, by_pool=False, merge_reverse=False, shares=False):
    def venue_stats(totals):
        if merge_reverse:
            totals = normalize_pairs(totals)
        return summarize(totals) if shares else totals

    if not hourly and not by_pool:
        return venue_stats(analyze(data))

    result = analyze_hourly(data) if hourly else {"total": analyze(data)}
    result["total"] = venue_stats(result["total"])
    if hourly:
        result["hours"] = {
            hour: venue_stats(totals) for hour, totals in result["hours"].items()
        }
    if by_pool:
        pools = analyze_pools(data)
        result["pools"] = normalize_pairs(pools) if merge_reverse else pools
    return result


def fetch(url):
    with urlopen(url, timeout=20) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version="%(prog)s 0.2.0")
    parser.add_argument(
        "--save-input", metavar="PATH", help="write replayable input JSON to a new file"
    )
    network = parser.add_mutually_exclusive_group()
    network.add_argument(
        "--mainnet",
        action="store_true",
        help="read public Stellar network data via Horizon",
    )
    network.add_argument(
        "--testnet",
        action="store_true",
        help="read from Stellar Testnet instead of stdin",
    )
    parser.add_argument(
        "--shares",
        action="store_true",
        help="include rational venue shares and aggregate execution prices",
    )
    parser.add_argument(
        "--hourly",
        action="store_true",
        help="group trades into half-open UTC hours using ledger_close_time",
    )
    parser.add_argument(
        "--by-pool",
        action="store_true",
        help="include liquidity-pool totals grouped by pool ID",
    )
    parser.add_argument(
        "--pages",
        type=int,
        default=None,
        help="fetch 1 to 20 Horizon pages of up to 100 records each",
    )
    parser.add_argument(
        "--merge-reverse",
        action="store_true",
        help="normalize reversed pairs before computing venue statistics",
    )
    args = parser.parse_args()

    if args.pages is not None and (
        not (args.testnet or args.mainnet) or not 1 <= args.pages <= 20
    ):
        parser.error("--pages requires --testnet or --mainnet and a value from 1 to 20")
    try:
        endpoint = (
            URL.replace("horizon-testnet.stellar.org", "horizon.stellar.org")
            if args.mainnet
            else URL
        )
        data = (
            fetch_pages(args.pages or 1, fetch, endpoint)
            if args.testnet or args.mainnet
            else json.load(sys.stdin)
        )
        result = volume_report(
            data,
            hourly=args.hourly,
            by_pool=args.by_pool,
            merge_reverse=args.merge_reverse,
            shares=args.shares,
        )
        output = json.dumps(result, indent=2, sort_keys=True)
        if args.save_input:
            with open(args.save_input, "x", encoding="utf-8") as stream:
                json.dump(data, stream)
                stream.write("\n")
        print(output)
        return 0
    except (OSError, KeyError, ValueError, TypeError, ArithmeticError) as error:
        print(f"Cannot process Horizon data: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
