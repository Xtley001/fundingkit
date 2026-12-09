"""Parity runner: one case set, every runtime, identical answers.

For each case set (the golden fixture plus seeded random cases) this runs the
Rust core, the Python wheel, the Node addon and the WASM build, then checks:

1. golden:  every runtime matches the hand-derived expected values (rel 1e-12)
2. oracle:  every runtime is within 2 ulp of the exact Decimal/Fraction oracle
3. parity:  all runtimes return bit-identical results and identical error codes

usage: python tools/parity/run.py [--runtimes rust,python,node,wasm] [--random N] [--seed S]
Run it with the Python that has `fundingkit` and `fundingkit_oracle` installed.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import subprocess
import struct
import sys
import tempfile
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "oracle"))
from fundingkit_oracle import OracleError, interval_ms, nearest_float, to_interval  # noqa: E402

GOLDEN = ROOT / "fixtures/golden/to_interval.json"
UNITS = ["ms", "s", "m", "h", "d", "w"]


def command(runtime: str, cases: Path) -> list[str]:
    node = os.environ.get("NODE", "node")
    adapter_js = str(ROOT / "tools/parity/js_adapter.mjs")
    if runtime == "rust":
        return ["cargo", "run", "--quiet", "--release", "-p", "fundingkit-parity", "--", str(cases)]
    if runtime == "python":
        return [sys.executable, str(ROOT / "tools/parity/python_adapter.py"), str(cases)]
    if runtime in ("node", "wasm"):
        return [node, adapter_js, runtime, str(cases)]
    raise SystemExit(f"unknown runtime {runtime}")


def run(runtime: str, cases: Path) -> dict:
    proc = subprocess.run(command(runtime, cases), cwd=ROOT, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"[{runtime}] adapter failed:\n{proc.stderr}")
    return json.loads(proc.stdout)


def num(v):
    return float(v) if isinstance(v, str) else v


def random_cases(n: int, seed: int) -> list[dict]:
    rng = random.Random(seed)

    def interval():
        r = rng.random()
        if r < 0.4:
            return f"{rng.randint(1, 720)}{rng.choice(['m', 'h'])}"
        if r < 0.6:
            return f"{rng.randint(1, 10**6)}{rng.choice(UNITS)}"
        if r < 0.9:
            return rng.randint(1, 2**53 - 1)
        return rng.choice([1, 1000, 3_600_000, 28_800_000, 2**53 - 1])

    def value():
        r = rng.random()
        if r < 0.5:
            return rng.uniform(-0.01, 0.01)
        if r < 0.8:
            return rng.uniform(-1e6, 1e6)
        if r < 0.95:
            return math.copysign(10 ** rng.uniform(-300, 300), rng.random() - 0.5)
        return rng.choice([0.0, -0.0, 5e-324, -5e-324, 2.2250738585072014e-308, 1.7976931348623157e308])

    return [
        {"id": f"rand-{i}", "rate": {"value": value(), "interval": interval()}, "target": interval()}
        for i in range(n)
    ]


def ulp_distance(a: float, b: float) -> int:
    def key(x: float) -> int:
        i = int.from_bytes(struct.pack(">d", x), "big", signed=True)
        return -(i & 0x7FFF_FFFF_FFFF_FFFF) if i < 0 else i

    return abs(key(a) - key(b))


def check(cases: list[dict], results: dict[str, dict], golden: bool) -> list[str]:
    errors: list[str] = []
    runtimes = list(results)
    for c in cases:
        cid = c["id"]
        outs = {rt: results[rt].get(cid) for rt in runtimes}
        # 3. parity: identical everywhere (compare parsed bits, not text)
        if any(o is None for o in outs.values()):
            errors.append(f"MISSING {cid}: {outs}")
            continue
        canon = {
            (o["error"],) if "error" in o else (struct.pack(">d", float(o["value"])), o["intervalMs"])
            for o in outs.values()
        }
        if len(canon) != 1:
            errors.append(f"PARITY {cid}: {outs}")
            continue
        out = outs[runtimes[0]]
        # 2. oracle
        try:
            exact = to_interval(num(c["rate"]["value"]), c["rate"]["interval"], c["target"])
            near = nearest_float(exact)
            oracle_err = None
        except OracleError as e:
            oracle_err, exact, near = e.code, None, None
        if oracle_err is not None:
            if out.get("error") != oracle_err:
                errors.append(f"ORACLE {cid}: oracle says {oracle_err}, runtimes say {out}")
        elif "error" in out:
            errors.append(f"ORACLE {cid}: oracle says {near!r}, runtimes say {out}")
        else:
            if out["intervalMs"] != interval_ms(c["target"]):
                errors.append(f"ORACLE {cid}: incorrect target interval {out}")
            got = float(out["value"])
            if ulp_distance(got, near) > 2 and not (got == 0 and near == 0):
                errors.append(f"ORACLE {cid}: got {got!r}, exact {float(exact)!r} ({ulp_distance(got, near)} ulp)")
        # 1. golden
        if golden:
            expect = c["expect"]
            if "error" in expect:
                if out.get("error") != expect["error"]:
                    errors.append(f"GOLDEN {cid}: expected error {expect['error']}, got {out}")
            elif "error" in out:
                errors.append(f"GOLDEN {cid}: expected {expect}, got {out}")
            else:
                want, got = Fraction(Decimal(expect["value"])), Fraction(float(out["value"]))
                if abs(got - want) > abs(want) * Fraction(1, 10**12):
                    errors.append(f"GOLDEN {cid}: expected {expect['value']}, got {out['value']}")
                if out["intervalMs"] != expect["intervalMs"]:
                    errors.append(f"GOLDEN {cid}: expected intervalMs {expect['intervalMs']}, got {out['intervalMs']}")
    return errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runtimes", default="rust,python,node,wasm")
    ap.add_argument("--random", type=int, default=5000)
    ap.add_argument("--seed", type=int, default=20261209)
    args = ap.parse_args()
    runtimes = args.runtimes.split(",")

    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    sets = [("golden", golden["cases"], True), ("random", random_cases(args.random, args.seed), False)]
    failed = False
    with tempfile.TemporaryDirectory() as tmp:
        for name, cases, is_golden in sets:
            path = Path(tmp) / f"{name}.json"
            path.write_text(json.dumps({"cases": cases}), encoding="utf-8")
            results = {rt: run(rt, path) for rt in runtimes}
            errors = check(cases, results, is_golden)
            print(f"{name}: {len(cases)} cases x {len(runtimes)} runtimes ({', '.join(runtimes)}): "
                  f"{'OK' if not errors else f'{len(errors)} FAILURES'}")
            for e in errors[:50]:
                print("  " + e)
            failed |= bool(errors)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
