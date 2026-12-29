"""Exact equality across Python and TS for every normalized field on the same cassettes."""
import json
import subprocess
from pathlib import Path

from data_probe import SYMBOLS, replay

root = Path(__file__).resolve().parents[2]
driver = """
import {replay,symbols} from './test/replay.mjs'
const result={}
for(const venue of Object.keys(symbols)) result[venue]=await replay(venue)
console.log(JSON.stringify(result))
"""
actual = json.loads(subprocess.check_output(["node", "--input-type=module", "-e", driver], cwd=root/"bindings/data"))
for venue in SYMBOLS:
    expected = replay(venue)
    assert actual[venue] == expected, venue
    print(venue, {kind: len(rows) for kind, rows in expected.items()}, "identical")

# Dated futures: identical quotes from both adapters on the same cassettes.
import gzip

from fundingkit import data as fkdata

futures_driver = """
import {replayFutures} from './test/replay.mjs'
const out={}
for (const venue of ['binance','okx']) out[venue]=await replayFutures(venue)
console.log(JSON.stringify(out))
"""
ts_futures = json.loads(subprocess.check_output(["node", "--input-type=module", "-e", futures_driver],
                                                cwd=root / "bindings/data"))
for venue in ("binance", "okx"):
    tape = json.loads(gzip.decompress((root / f"fixtures/data/{venue}-futures.json.gz").read_bytes()))

    def request(path, body=None, _calls=tape["calls"], **params):
        return next(c["response"] for c in _calls if (c["path"], c["body"], c["params"]) == (path, body, params))

    py = [q.to_dict() for q in fkdata.adapter(venue, request=request).futures()]
    assert ts_futures[venue] == py, venue
    print(venue, "futures", len(py), "quotes identical")
