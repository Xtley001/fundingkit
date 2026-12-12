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
