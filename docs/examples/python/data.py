import json
from pathlib import Path

import fundingkit as fk

# A recorded Hyperliquid response (24 hourly BTC settlements) stands in for the network.
# Drop `request=` to call the venue's public API.
tape = json.loads(Path("fixtures/data/hyperliquid.json").read_text())


def request(path, body=None, **params):
    print("request", path, body["type"], body["coin"])
    return tape["history"]


hl = fk.data.adapter("hyperliquid", request=request)
rows = hl.history("BTC", tape["start"], tape["end"])
print(len(rows))
first = rows[0]
print(first.venue, first.symbol, first.rate, first.interval_ms, first.predicted, first.premium)

# Every row converts to a Rate that keeps its interval.
mean = sum(fk.to_interval(fk.Rate(r.rate, r.interval_ms), "1h").value for r in rows) / len(rows)
print(round(fk.annualize(fk.Rate(mean, "1h"), "simple"), 6))
