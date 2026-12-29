"""Record dated-futures cassettes for the fundingkit.data futures adapter.

usage: python tools/recorder/record_futures.py binance okx

Runs ``fundingkit.data.adapter(venue).futures()`` with a requester that records
every call (path, body, params, response) into
``fixtures/data/<venue>-futures.json.gz`` in the cassette shape the other data
tests use: ``{"host", "time", "calls"}``. Requests go through ``curl`` with
DNS-over-HTTPS because some resolvers here cannot see ``dapi.binance.com``,
and are retried because OKX drops connections intermittently.
"""

from __future__ import annotations

import gzip
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from fundingkit import data

OUT = Path(__file__).resolve().parents[2] / "fixtures/data"


def fetch(url: str) -> Any:
    for attempt in range(8):
        proc = subprocess.run(
            ["curl", "-s", "--max-time", "40", "--doh-url", "https://1.1.1.1/dns-query", url],
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return json.loads(proc.stdout)
        time.sleep(min(30, 2**attempt))
    raise OSError(f"no response from {url}")


def record(venue: str) -> Path:
    host = data.HOSTS[venue][0]
    calls: list[dict[str, Any]] = []

    def request(path: str, body: dict[str, Any] | None = None, **params: Any) -> Any:
        url = path if path.startswith("https://") else f"https://{host}{path}"
        if params:
            url += "?" + urlencode(params)
        response = fetch(url)
        calls.append({"path": path, "body": body, "params": params, "response": response})
        return response

    started = int(time.time() * 1000)
    quotes = data.adapter(venue, request=request).futures()
    path = OUT / f"{venue}-futures.json.gz"
    payload = {"host": host, "time": started, "calls": calls}
    path.write_bytes(gzip.compress(json.dumps(payload, separators=(",", ":")).encode(), mtime=0))
    print(f"{venue}: {len(quotes)} quotes, {len(calls)} calls -> {path.name} ({path.stat().st_size} bytes)")
    return path


if __name__ == "__main__":
    for v in sys.argv[1:] or ["binance", "okx"]:
        record(v)
