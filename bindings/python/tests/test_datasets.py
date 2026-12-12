import hashlib
import runpy
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from fundingkit import datasets

FIX = Path(__file__).resolve().parents[3] / "fixtures/datasets"


def test_partition_and_manifest_checksums(tmp_path: Path):
    source = tmp_path / "release"
    shutil.copytree(FIX, source)
    pin = hashlib.sha256((FIX / "manifest.json").read_bytes()).hexdigest()

    def load():
        return datasets.load(
            "binance",
            "BTC",
            source=source,
            manifest_sha256=pin,
            cache=tmp_path / "cache",
            start=1796889600001,
            end=1796947200000,
        )

    rows = load()
    assert [(r.timestamp, r.rate) for r in rows] == [(1796889600001, 3.093e-5), (1796918400001, -1.01e-6)]
    path = source / "binance/2026-12.parquet"
    part = bytearray(path.read_bytes())
    part[10] ^= 1
    path.write_bytes(part)
    with pytest.raises(ValueError, match="SHA-256"):
        load()
    (source / "manifest.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="SHA-256"):
        load()


def test_release_url_is_verified_and_cached(tmp_path: Path):
    import functools
    import threading
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    # Flat release assets, as tools/recorder/manifest.py --release-dir stages them.
    release = tmp_path / "release"
    release.mkdir()
    generate: Callable[[Path, Path], str] = runpy.run_path(str(FIX.parents[1] / "tools/recorder/manifest.py"))[
        "generate"
    ]
    pin = generate(FIX, release)
    served: list[str] = []

    class Handler(SimpleHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            served.append(self.path)

    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(release)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/"
        cache = tmp_path / "cache"

        def load(**window: int) -> list[datasets.FundingRate]:
            return datasets.load("binance", "BTC", source=url, manifest_sha256=pin, cache=cache, **window)

        rows = load(start=1796889600001, end=1796947200000)
        assert [(r.timestamp, r.rate) for r in rows] == [(1796889600001, 3.093e-5), (1796918400001, -1.01e-6)]
        assert sorted(served) == ["/binance-2026-12.parquet", "/manifest.json"]
        shutil.rmtree(release)  # the second load must come from the verified cache alone
        again = load(start=1796889600001, end=1796947200000)
        assert again == rows and len(served) == 2
        cached = tmp_path / "cache" / hashlib.sha256((FIX / "binance/2026-12.parquet").read_bytes()).hexdigest()
        cached.write_bytes(cached.read_bytes()[:-1])  # a corrupted cache entry is rejected, not used
        with pytest.raises(ValueError, match="SHA-256"):
            load()
    finally:
        server.shutdown()
