import hashlib
import tempfile
from pathlib import Path

from fundingkit import datasets

# A release is a manifest.json plus monthly parquet partitions, each pinned by SHA-256.
# `source` is a directory or an https:// release URL; the pin is the manifest's SHA-256.
source = Path("fixtures/datasets")
pin = hashlib.sha256((source / "manifest.json").read_bytes()).hexdigest()
print(pin)

with tempfile.TemporaryDirectory() as cache:
    rows = datasets.load(
        "binance", "BTC",
        start=1796889600001, end=1796947200000,  # [start, end) in UTC epoch ms
        source=source, manifest_sha256=pin, cache=cache,
    )
    for r in rows:
        print(r.symbol, r.timestamp, r.rate, r.interval_ms)
    print(sorted(p.name for p in Path(cache).iterdir()) == sorted([pin, "28becdeea915b0602bf66cd7a3be2b1b1cb683ea80b2e322891abdc9ad0a54dc"]))
