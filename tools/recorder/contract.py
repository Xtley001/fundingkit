"""Live read-only check. Invoke independently from offline tests."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from adapters import ADAPTERS, Issue
from transport import Client


def check(venue):
    with closing(Client(venue, 25)) as client:
        check_batches(venue, ADAPTERS[venue](client, lambda _: None))


def check_batches(venue, batches):
    seen = set()
    for batch in batches:
        if isinstance(batch, Issue):
            raise RuntimeError(f"{venue} {batch.symbol}: {batch.message}")  # noqa: TRY004 - adapter failure, valid batch type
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
