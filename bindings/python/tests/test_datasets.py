import hashlib
import shutil
from pathlib import Path

import pytest

from fundingkit import datasets

FIX = Path(__file__).resolve().parents[3] / "fixtures/datasets"


def test_partition_and_manifest_checksums(tmp_path):
    source = tmp_path / "release"
    shutil.copytree(FIX, source)
    pin = hashlib.sha256((FIX / "manifest.json").read_bytes()).hexdigest()
    kwargs = dict(source=source, manifest_sha256=pin, cache=tmp_path / "cache", start=1796889600001, end=1796947200000)
    rows = datasets.load("binance", "BTC", **kwargs)
    assert [(r.timestamp, r.rate) for r in rows] == [(1796889600001, 3.093e-5), (1796918400001, -1.01e-6)]
    path = source / "binance/2026-12.parquet"
    part = bytearray(path.read_bytes())
    part[10] ^= 1
    path.write_bytes(part)
    with pytest.raises(ValueError, match="SHA-256"):
        datasets.load("binance", "BTC", **kwargs)
    (source / "manifest.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="SHA-256"):
        datasets.load("binance", "BTC", **kwargs)
