"""Compare the last strictly pre-settlement venue prediction to its settlement."""
import argparse
import json
import math
from pathlib import Path


def report(rows):
    estimates = {}
    outcomes = {}
    for r in rows:
        t = r["timestamp"]
        if r["predicted"]:
            key = (r["symbol"], r["nextFundingTime"], r["intervalMs"])
            if t < key[1] and (key not in estimates or estimates[key][0] < t):
                estimates[key] = (t, r["rate"])
        else:
            # Match the published scheduled minute despite small block-time delays.
            key = (r["symbol"], t - t % 60000, r["intervalMs"])
            outcomes[key] = r["rate"]
    errors = [estimates[k][1] - outcomes[k] for k in estimates.keys() & outcomes.keys()]
    n = len(errors)
    return {"matched": n, "predictions": len(estimates), "settlements": len(outcomes),
                "bias": sum(errors)/n if n else None, "mae": sum(map(abs, errors))/n if n else None,
                "rmse": math.sqrt(sum(e*e for e in errors)/n) if n else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("dataset"))
    args = parser.parse_args()
    for directory in sorted(args.out.iterdir()):
        if directory.is_dir():
            # Read only the committed prefix while a recorder is appending.
            import sqlite3
            with sqlite3.connect(directory / "index.sqlite") as db:
                db.execute("BEGIN")
                def records(db=db, directory=directory):
                    for month, length in db.execute("SELECT month,length FROM partitions"):
                        with (directory / (month + ".jsonl")).open("rb") as src:
                            while src.tell() < length:
                                yield json.loads(src.readline())
                print(json.dumps({"venue": directory.name, **report(records())}))


if __name__ == "__main__":
    main()
