"""Compatibility entry point for source checkouts."""

from stellar_venue_volume import (
    URL,
    analyze,
    fetch,
    fetch_pages,
    main,
    records,
    summarize,
    unique,
    units,
)

__all__ = [
    "URL",
    "analyze",
    "fetch",
    "fetch_pages",
    "main",
    "records",
    "summarize",
    "unique",
    "units",
]
if __name__ == "__main__":
    raise SystemExit(main())
