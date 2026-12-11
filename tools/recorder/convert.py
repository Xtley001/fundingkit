"""Convert committed monthly JSONL prefixes to Parquet. Requires pyarrow."""
import argparse
import json
import os
import sqlite3
import tempfile
from pathlib import Path


def main():
    import pyarrow as pa
    import pyarrow.parquet as pq
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    fields = dict.fromkeys(("venue", "symbol", "base", "quote"), pa.string())
    fields.update(dict.fromkeys(("timestamp", "nextFundingTime", "intervalMs"), pa.int64()))
    fields["predicted"] = pa.bool_()
    fields.update(dict.fromkeys(("rate", "premium", "interestRate", "cap", "floor", "markPrice",
                                 "indexPrice", "openInterestUsd"), pa.float64()))
    schema = pa.schema(list(fields.items()))
    for index in args.dataset.glob("*/index.sqlite"):
        with sqlite3.connect(index) as db:
            parts = list(db.execute("SELECT month,length FROM partitions"))
        dest = args.destination / index.parent.name
        dest.mkdir(parents=True, exist_ok=True)
        for month, size in parts:
            with tempfile.NamedTemporaryFile(dir=dest, delete=False) as tmp:
                name = tmp.name
            try:
                with (index.parent / (month + ".jsonl")).open("rb") as src, pq.ParquetWriter(name, schema) as writer:
                    while src.tell() < size:
                        batch = []
                        while len(batch) < 4096 and src.tell() < size:
                            batch.append(json.loads(src.readline()))
                        writer.write_table(pa.Table.from_pylist(batch, schema=schema))
                os.replace(name, dest / (month + ".parquet"))
            finally:
                Path(name).unlink(missing_ok=True)


if __name__ == "__main__":
    main()
