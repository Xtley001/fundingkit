"""Serial keep-alive HTTP client. A venue shares one request budget across all its endpoints."""
import http.client
import json
import random
import time
from urllib.parse import urlencode, urlsplit

# Alternate hosts are tried in order after a connection failure (api.bybit.com is
# blocked on some networks; api.bytick.com is Bybit's documented alternate).
HOSTS = {
    "hyperliquid": (["https://api.hyperliquid.xyz"], 1.05),
    "binance": (["https://fapi.binance.com"], 0.65),
    "bybit": (["https://api.bybit.com", "https://api.bytick.com"], 0.25),
    "okx": (["https://www.okx.com"], 0.55),
    "dydx": (["https://indexer.dydx.trade"], 0.25),
}


class Throttled(OSError):
    """HTTP 408/429/5xx or a venue rate-limit code: retry the same host after a pause."""


class Client:
    def __init__(self, venue, timeout):
        self.bases, self.delay = HOSTS[venue]
        self.base = self.bases[0]
        self.timeout = timeout
        self.last = 0
        self.connections = {}

    def close(self):
        for connection in self.connections.values():
            connection.close()

    def __call__(self, path, body=None, **params):
        parts = urlsplit(path if path.startswith("https://") else self.base + path)
        target = parts.path + (("?" + urlencode(params)) if params else "")
        connection = self.connections.get(parts.netloc)
        if connection is None:
            connection = self.connections[parts.netloc] = http.client.HTTPSConnection(parts.netloc, timeout=self.timeout)
        payload = json.dumps(body).encode() if body is not None else None
        headers = {"User-Agent": "fundingkit/0.1", "Content-Type": "application/json"}
        for attempt in range(4):
            time.sleep(max(0, self.last + self.delay - time.monotonic()))
            self.last = time.monotonic()
            pause = 0
            try:
                connection.request("POST" if payload is not None else "GET", target, payload, headers)
                response = connection.getresponse()
                data = response.read()
                if response.status in (408, 429, 500, 502, 503, 504):
                    retry = response.getheader("Retry-After", "0")
                    pause = int(retry) if retry.isdigit() else 0
                    raise Throttled(f"HTTP {response.status}")
                if response.status != 200:
                    raise ValueError(f"{parts.netloc}{target}: HTTP {response.status}")
                result = json.loads(data)
                if isinstance(result, dict):
                    code = str(result.get("retCode", result.get("code", 0)))
                    if code in ("10006", "50011", "-1003"):
                        raise Throttled(f"{parts.netloc}: rate limit {code}")
                    if code != "0":
                        raise ValueError(f"{parts.netloc}{target}: API {code}: {result.get('msg',result.get('retMsg'))}")
                return result
            except (OSError, http.client.HTTPException) as exc:
                connection.close()
                if attempt == 3:
                    raise
                if not isinstance(exc, Throttled) and not path.startswith("https://") and len(self.bases) > 1:
                    # Network-level failure on a relative path: move to the next host.
                    self.base = self.bases[(self.bases.index(self.base) + 1) % len(self.bases)]
                    parts = urlsplit(self.base + path)
                    connection = self.connections.get(parts.netloc)
                    if connection is None:
                        connection = self.connections[parts.netloc] = http.client.HTTPSConnection(
                            parts.netloc, timeout=self.timeout)
                time.sleep(max(pause, 2**attempt + random.uniform(0, 1)))
