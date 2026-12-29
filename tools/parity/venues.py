"""Venue settlement parity: Rust, Python, Node and WASM bit-identical and within 1e-12 of the exact oracle.

Build the bindings first (same steps as tools/parity/run.py), then run with the Python
that has fundingkit installed: python tools/parity/venues.py
"""
import json
import random
import struct
import subprocess
import os
import sys
import tempfile
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "oracle"))
from fundingkit_oracle.venues import average, settle

NAMES = ("hyperliquid", "binance", "bybit", "okx", "dydx")


def cases():
    rng = random.Random(20261211)
    data = []
    for path in sorted((ROOT / "fixtures/golden/venues").glob("*.json")):
        for case in json.loads(path.read_bytes()):
            data.append((case, Fraction(case["expected"]), Fraction(case["tolerance"])))
    for i in range(5000):
        venue = NAMES[i % 5]
        hours = 1 if venue in ("hyperliquid", "dydx") else rng.choice([1, 2, 4, 8])
        interval = hours * 3600000
        samples = [str(rng.uniform(-0.01, 0.01)) for _ in range(rng.randrange(1, 16))]
        cadence = 5000 if venue in NAMES[:2] else 60000
        now = rng.randrange(interval + 1)
        predicted = bool(rng.getrandbits(1))
        interest = str(rng.uniform(-0.0002, 0.0002))
        lo, hi = str(-rng.uniform(0, 0.005)), str(rng.uniform(0, 0.005))
        mult = str(rng.uniform(0, 10)) if venue == "hyperliquid" else "1"
        arg = dict(venue=venue, samples=samples, now=now, interval=interval, predict=predicted,
                   interest=interest, floor=lo, cap=hi, multiplier=mult)
        observed = samples[:1+now//cadence]
        weighted = venue in ("bybit", "okx") or (venue == "binance" and hours != 1)
        p = average(observed, weighted) if predicted else Fraction(samples[0])
        if predicted and venue == "dydx":
            p = Fraction(int(sum(round(Fraction(x) * 1000000) for x in observed) / len(observed)), 1000000)
        data.append((arg, settle(venue, p, interest, interval, lo, hi, mult), Fraction(1, 10**12)))
    return data


def main():
    data = cases()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "cases.json"
        path.write_text(json.dumps([a for a, _, _ in data]))
        packed = os.environ.get("FUNDINGKIT_PACKED_MODULES")
        native = Path(packed) / "fundingkit" if packed else ROOT / "bindings/node"
        wasm = Path(packed) / "fundingkit-wasm" if packed else ROOT / "bindings/wasm/pkg"
        js = str(ROOT/"tools/parity/venues_adapter.cjs")
        py = str(ROOT/"tools/parity/venues_adapter.py")
        cmds = [
            ["cargo","run","--quiet","-p","fundingkit-parity","--bin","venue_probe","--",str(path)],
            [sys.executable,py,str(path)],
            ["node",js,str(native/"index.js"),str(path)],
            ["node",js,str(wasm/"fundingkit_wasm.js"),str(path)],
        ]
        for i, cmd in enumerate(cmds):
            results = json.loads(subprocess.check_output(cmd, cwd=ROOT))
            if i == 0:
                baseline = results
            assert results == baseline and len(results) == len(data), f"runtime {i} parity mismatch"
            for (arg, exact, tol), result in zip(data, results):
                bits, ms = result.split("/")
                value, = struct.unpack(">d", bytes.fromhex(bits))
                assert int(ms) == arg["interval"] and abs(Fraction(value) - exact) <= tol, (arg,value,exact)
        print(f"{len(data)-5000} recorded and 5000 random cases bit-identical across all four runtimes")


if __name__ == "__main__":
    main()
