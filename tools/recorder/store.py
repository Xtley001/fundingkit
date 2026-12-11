"""Durable monthly JSONL. Keep the SQLite index and partitions together."""
import json
import math
import os
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


class Store:
    def __init__(self, root, venue):
        self.path = Path(root) / venue
        self.path.mkdir(parents=True, exist_ok=True)
        self.venue = venue
        self.db = sqlite3.connect(self.path / "index.sqlite", timeout=60, isolation_level=None)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS events (
                symbol TEXT, ts INTEGER, predicted INTEGER,
                PRIMARY KEY(symbol, predicted, ts)
            ) WITHOUT ROWID;
            CREATE TABLE IF NOT EXISTS partitions (month TEXT PRIMARY KEY, length INTEGER);
        """)
        # Also recover tails when all the next cycle's observations are duplicates.
        self.db.execute("BEGIN IMMEDIATE")
        try:
            for path in self.path.glob("*.jsonl"):
                self.recover(path)
        finally:
            self.db.commit()

    def recover(self, path):
        result = self.db.execute("SELECT length FROM partitions WHERE month=?", (path.stem,)).fetchone()
        size = result[0] if result else 0
        if path.stat().st_size < size:
            raise OSError(f"partition shorter than committed offset: {path}")
        if path.stat().st_size > size:
            with path.open("rb+") as out:
                out.truncate(size)

    def last(self, symbol):
        return self.db.execute("SELECT MAX(ts) FROM events WHERE symbol=? AND predicted=0",
                               (symbol,)).fetchone()[0]

    def append(self, rows):
        batches = defaultdict(list)
        for row in rows:
            if row["venue"] != self.venue or row["intervalMs"] <= 0 or not math.isfinite(row["rate"]):
                raise ValueError(f"invalid row: {row}")
            month = datetime.fromtimestamp(row["timestamp"] / 1000, timezone.utc).strftime("%Y-%m")
            batches[month].append(row)
        added = 0
        for month, batch in batches.items():
            self.db.execute("BEGIN IMMEDIATE")
            try:
                path = self.path / (month + ".jsonl")
                path.touch(exist_ok=True)
                self.recover(path)
                with path.open("ab") as out:
                    for row in batch:
                        new = self.db.execute("INSERT OR IGNORE INTO events VALUES(?,?,?)",
                                              (row["symbol"], row["timestamp"], row["predicted"]))
                        if new.rowcount:
                            out.write((json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n").encode())
                            added += 1
                    out.flush()
                    os.fsync(out.fileno())
                    self.db.execute("INSERT OR REPLACE INTO partitions VALUES(?,?)", (month, out.tell()))
                self.db.commit()
            except BaseException:
                self.db.rollback()
                raise
        return added
