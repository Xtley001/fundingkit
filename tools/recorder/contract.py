"""Live read-only check. Invoke independently from offline tests."""
from concurrent.futures import ThreadPoolExecutor

from adapters import ADAPTERS
from transport import Client


def check(venue):
    seen = set()
    for batch in ADAPTERS[venue](Client(venue, 25), lambda _: None):
        for row in batch:
            assert row["venue"] == venue and row["symbol"] and row["intervalMs"] > 0
            if row["predicted"] and row["nextFundingTime"] <= row["timestamp"]:
                raise ValueError(f"{venue}: stale target")
            seen.add(row["predicted"])
        if seen == {False, True}:
            return
    raise ValueError(f"{venue}: missing prediction or settlement")


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=len(ADAPTERS)) as pool:
        pending = {v: pool.submit(check, v) for v in ADAPTERS}
        failures = []
        for venue, work in pending.items():
            try:
                work.result()
                print(venue, "ok", flush=True)
            except Exception as exc:  # noqa: BLE001 - reported per symbol/venue, never fatal
                failures.append((venue, repr(exc)))
        if failures:
            raise SystemExit(str(failures))
