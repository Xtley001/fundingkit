"""Read pinned monthly funding partitions. Source and cache can be shared across releases."""

import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from importlib import import_module
from pathlib import Path
from urllib.request import urlopen

from .schema import FundingRate


def _verified(source: str, asset: str, pin: str, cache: Path) -> Path:
    if not re.fullmatch("[0-9a-f]{64}", pin):
        raise ValueError("invalid SHA-256 pin")
    remote = source.startswith(("https://", "http://"))
    target = cache / pin
    cached = remote and target.exists()
    if cached:
        reader = target.open("rb")
    elif remote:
        reader = urlopen(source.rstrip("/") + "/" + asset, timeout=60)
    else:
        reader = (Path(source) / asset).open("rb")
    h = hashlib.sha256()
    tmp = None
    try:
        with reader, tempfile.NamedTemporaryFile(dir=cache, delete=False) as out:
            tmp = Path(out.name)
            for block in iter(lambda: reader.read(1024 * 1024), b""):
                h.update(block)
                out.write(block)
        if h.hexdigest() != pin:
            raise ValueError(f"SHA-256 mismatch for {asset}")
        os.replace(tmp, target)
        return target
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)


def _month(timestamp: int) -> str:
    return datetime.fromtimestamp(timestamp / 1000, timezone.utc).strftime("%Y-%m")


def load(
    venue: str,
    symbol: str,
    *,
    start: int | None = None,
    end: int | None = None,
    source: str | Path | None = None,
    manifest_sha256: str | None = None,
    cache: str | Path | None = None,
) -> list[FundingRate]:
    """Select a native symbol or base asset in [start, end), UTC epoch milliseconds."""
    pq = import_module("pyarrow.parquet")

    origin = str(source or os.getenv("FUNDINGKIT_DATASET_SOURCE", ""))
    pin = manifest_sha256 or os.getenv("FUNDINGKIT_MANIFEST_SHA256", "")
    if not origin or not pin:
        raise ValueError("supply source and manifest_sha256 for a pinned recorder release")
    directory = Path(cache or os.getenv("FUNDINGKIT_DATASET_CACHE") or Path.home() / ".cache" / "fundingkit")
    directory.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(_verified(origin, "manifest.json", pin, directory).read_bytes())
    if manifest["version"] != 1:
        raise ValueError("unknown dataset manifest version")
    rows: list[FundingRate] = []
    for key, part in manifest["partitions"].items():
        match = re.fullmatch(r"([a-z0-9_-]+)/(\d{4}-(?:0[1-9]|1[0-2]))\.parquet", key)
        if not match or part["asset"] not in (key, key.replace("/", "-")):
            raise ValueError(f"invalid partition path {key}")
        name, month = match.groups()
        if (
            name != venue
            or (start is not None and month < _month(start))
            or (end is not None and month > _month(end - 1))
        ):
            continue
        path = _verified(origin, part["asset"], part["sha256"], directory)
        for batch in pq.ParquetFile(path).iter_batches(batch_size=4096):
            for row in batch.to_pylist():
                if (
                    row["venue"] == venue
                    and symbol in (row["base"], row["symbol"])
                    and (start is None or start <= row["timestamp"])
                    and (end is None or row["timestamp"] < end)
                ):
                    rows.append(FundingRate.from_dict(row))
    return sorted(rows, key=lambda r: (r.timestamp, r.symbol, bool(r.predicted)))
