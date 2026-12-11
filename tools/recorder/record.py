"""Record funding settlements and predictions from five venues. See README.md. Python 3.10+."""
import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from adapters import ADAPTERS, Issue
from store import Store
from transport import Client


def collect(venue, root, timeout, client=None):
    """One pass over a venue. A per-symbol Issue is reported and skipped; it does not stop the venue."""
    store = Store(root, venue)
    client = client or Client(venue, timeout)
    count, issues = 0, []
    try:
        for batch in ADAPTERS[venue](client, store.last):
            if isinstance(batch, Issue):
                issues.append(f"{batch.symbol}: {batch.message}"[:300])
                continue
            count += store.append(batch)
        result = {"venue": venue, "added": count, "status": "ok", "issues": len(issues)}
    except Exception as exc:  # noqa: BLE001 - reported per symbol/venue, never fatal
        result = {"venue": venue, "added": count, "status": "error", "issues": len(issues), "error": repr(exc)}
    finally:
        store.db.close()
        getattr(client, "close", lambda: None)()
    if issues:
        result["firstIssues"] = issues[:5]
    print(json.dumps(result), flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--loop", action="store_true")
    parser.add_argument("--cadence", type=int, default=900, help="minimum seconds between cycle starts")
    parser.add_argument("--timeout", type=int, default=25)
    parser.add_argument("--out", default="dataset")
    parser.add_argument("--venue", action="append", choices=ADAPTERS)
    args = parser.parse_args()
    if min(args.cadence, args.timeout) <= 0:
        parser.error("cadence and timeout must be positive")
    venues = list(dict.fromkeys(args.venue or ADAPTERS))
    while True:
        start = time.monotonic()
        with ThreadPoolExecutor(max_workers=len(venues)) as pool:
            results = list(pool.map(lambda v: collect(v, args.out, args.timeout), venues))
        ok = all(v["status"] == "ok" for v in results)
        print(json.dumps({"cycleEnd": datetime.now(timezone.utc).isoformat(), "ok": ok,
                          "seconds": round(time.monotonic() - start), "venues": results}), flush=True)
        if not args.loop:
            return int(not ok)
        time.sleep(max(0, args.cadence - (time.monotonic() - start)))


if __name__ == "__main__":
    raise SystemExit(main())
