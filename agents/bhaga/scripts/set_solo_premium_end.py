#!/usr/bin/env python3
"""Switch the solo-shift premium off from a date, ahead of time (or back on).

Writes `solo_shift_end_date` in `bhaga.store_config`: punches on or after it earn no premium
(exclusive; `clear` removes it). The nightly materialize and the console read it, so no deploy
is involved (user-preferences #29). The superseded value is kept in the row's notes (#31).

    python3 -m agents.bhaga.scripts.set_solo_premium_end 2027-01-04
    python3 -m agents.bhaga.scripts.set_solo_premium_end clear --store houston
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sys

from core.store_config import get_config, set_config

KEY = "solo_shift_end_date"
STORES = ("palmetto", "houston")


def apply_end_date(store: str, value: str, by: str) -> tuple[str, str]:
    """Set (or clear) the end date for one store; returns (previous, new)."""
    new = "" if value == "clear" else dt.date.fromisoformat(value).isoformat()
    previous = (get_config(store, KEY) or "").strip()
    set_config(
        store, KEY, new, updated_by=by,
        notes=f"was {previous or 'open-ended'} before {dt.datetime.now(dt.timezone.utc):%Y-%m-%dT%H:%MZ} ({by})",
    )
    print(f"[solo_premium] BREADCRUMB end_date store={store} {previous or 'open-ended'} -> {new or 'open-ended'} by={by}")
    return previous, new


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("value", help="YYYY-MM-DD (first day with no premium) or 'clear'")
    ap.add_argument("--store", choices=STORES, help="one store (default: all)")
    ap.add_argument("--by", default="prod-ops")
    a = ap.parse_args(argv)
    os.environ.setdefault("BHAGA_DATASTORE", "bigquery")
    for store in ([a.store] if a.store else STORES):
        apply_end_date(store, a.value, a.by)
    return 0


if __name__ == "__main__":
    sys.exit(main())
