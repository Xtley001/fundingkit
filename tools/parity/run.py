"""Parity runner: one case set, every runtime, identical answers.

For each case set (every golden fixture plus seeded random cases for every
function) this runs the Rust core, the Python wheel, the Node addon and the
WASM build, then checks:

1. golden:  every runtime matches the hand-derived expected values (rel 1e-12)
2. oracle:  every runtime agrees with the exact Fraction/Decimal oracle:
            to_interval within 2 ulp, the rest within 1e-12 of the error scale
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
import struct
import subprocess
import sys
import tempfile
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "oracle"))
from fundingkit_oracle import OracleError, interval_ms, nearest_float, to_interval
from fundingkit_oracle.core_math import evaluate

GOLDEN_DIR = ROOT / "fixtures/golden"
GOLDEN = GOLDEN_DIR / "to_interval.json"
TOL = Fraction(1, 10**12)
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


def adapter_case(c: dict) -> dict:
    """Legacy to_interval cases keep their arguments at the top level."""
    if "fn" in c:
        return {"id": c["id"], "fn": c["fn"], "args": c["args"]}
    return {"id": c["id"], "fn": "to_interval", "args": {"rate": c["rate"], "target": c["target"]}}


def canonical(o: dict):
    if "error" in o:
        return ("error", o["error"])
    return tuple(sorted(
        (k, v if v is None or isinstance(v, int) or str(v).startswith("str:") else struct.pack(">d", float(v)))
        for k, v in o.items()
    ))


PNL_PARTS = ("funding", "fees", "basis", "pricePerp", "priceHedge", "slippage")


def parts_sum_errors(fn: str, cid: str, out: dict) -> list[str]:
    """Attribution: the float total must be the ordered float sum of its parts, bit for bit."""
    if fn not in ("pnl_attribute", "pnl_attribute_ledger") or "error" in out:
        return []
    prefixes = {k.rsplit(".", 1)[0] + "." for k in out if k.endswith(".total")} or {""}
    errors = []
    for p in sorted(prefixes):
        total = 0.0
        for k in PNL_PARTS:
            total += float(out[p + k])
        if struct.pack(">d", total) != struct.pack(">d", float(out[p + "total"])):
            errors.append(f"PARTS {fn}/{cid}.{p}total: parts sum to {total!r}, total is {out[p + 'total']}")
    return errors


def check_generic(c: dict, outs: dict[str, dict], golden: bool) -> list[str]:
    errors: list[str] = []
    cid, fn = c["id"], c["fn"]
    if len({canonical(o) for o in outs.values()}) != 1:
        return [f"PARITY {fn}/{cid}: {outs}"]
    out = next(iter(outs.values()))
    errors.extend(parts_sum_errors(fn, cid, out))
    try:
        want = evaluate(fn, c["args"])
    except OracleError as e:
        if out.get("error") != e.code:
            errors.append(f"ORACLE {fn}/{cid}: oracle says {e.code}, runtimes say {out}")
        want = None
    if want is not None:
        if "error" in out:
            errors.append(f"ORACLE {fn}/{cid}: oracle has a result, runtimes say {out}")
        else:
            for field, (exact, scale) in want.items():
                g = out.get(field)
                if isinstance(exact, str):
                    if g != "str:" + exact:
                        errors.append(f"ORACLE {fn}/{cid}.{field}: want {exact}, got {g}")
                elif exact is None or field == "intervalMs":
                    if g != exact:
                        errors.append(f"ORACLE {fn}/{cid}.{field}: want {exact}, got {g}")
                elif g is None or abs(Fraction(float(g)) - Fraction(exact)) > TOL * Fraction(scale) + Fraction(1, 10**300):
                    errors.append(f"ORACLE {fn}/{cid}.{field}: got {g}, exact {float(exact)!r}")
    if golden:
        expect = c["expect"]
        if "error" in expect:
            if out.get("error") != expect["error"]:
                errors.append(f"GOLDEN {fn}/{cid}: expected error {expect['error']}, got {out}")
        elif "error" in out:
            errors.append(f"GOLDEN {fn}/{cid}: expected {expect}, got {out}")
        else:
            for field, w in expect.items():
                g = out.get(field)
                if w is None or isinstance(w, int) or str(w).startswith("str:"):
                    ok = g == w
                else:
                    want_f, got_f = Fraction(Decimal(w)), Fraction(float(g)) if g is not None else None
                    ok = got_f is not None and abs(got_f - want_f) <= abs(want_f) * TOL
                if not ok:
                    errors.append(f"GOLDEN {fn}/{cid}.{field}: expected {w}, got {g}")
    return errors


def check(cases: list[dict], results: dict[str, dict], golden: bool) -> list[str]:
    errors: list[str] = []
    runtimes = list(results)
    for c in cases:
        cid = c["id"]
        outs = {rt: results[rt].get(cid) for rt in runtimes}
        if "fn" in c and c["fn"] != "to_interval":
            if any(o is None for o in outs.values()):
                errors.append(f"MISSING {cid}: {outs}")
            else:
                errors.extend(check_generic(c, outs, golden))
            continue
        if "fn" in c:  # generic-form to_interval case
            c = {"id": cid, **c["args"], **({"expect": c["expect"]} if "expect" in c else {})}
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


def random_core_math(n: int, seed: int) -> list[dict]:
    """Seeded valid (and occasionally invalid) inputs for every L2 function."""
    rng = random.Random(seed)
    ivs = ["1m", "5m", "1h", "4h", "8h", "1d", "1w", 1, 1000, 3_600_000]

    def rate(lo=-0.05, hi=0.05):
        return {"value": rng.uniform(lo, hi), "interval": rng.choice(ivs)}

    def method():
        return rng.choice(["simple", "compound"])

    def book(side):
        price, levels = rng.uniform(1, 1e5), []
        for _ in range(rng.randint(1, 25)):
            levels.append([price, rng.uniform(1e-3, 50)])
            price = price * (1 + rng.uniform(1e-5, 1e-2) * (1 if side == "buy" else -1))
        return levels

    def walk():
        side = rng.choice(["buy", "sell"])
        levels = book(side)
        return {"levels": levels, "side": side, "qty": sum(x[1] for x in levels) * rng.uniform(0.001, 0.999)}

    gens = {
        "normalize": lambda: {"value": rng.uniform(-1e4, 1e4), "unit": rng.choice(["decimal", "percent", "bps"]),
                              "interval": rng.choice(ivs)},
        "annualize": lambda: {"rate": rate(), "method": method()},
        "deannualize": lambda: {"annual": rng.uniform(-0.99, 20), "method": method(), "interval": rng.choice(ivs)},
        "annualize_history": lambda: {"rates": [rate(-0.01, 0.01) for _ in range(rng.randint(1, 60))],
                                      "method": method()},
        "round_trip_cost": lambda: {"legs": [{"maker": rng.uniform(-2, 5), "taker": rng.uniform(0, 20)}
                                             for _ in range(rng.randint(1, 4))], "makerFraction": rng.random()},
        "walk_book": walk,
        "breakeven_hours": lambda: {"rate": rate(), "cost": rng.uniform(-0.001, 0.02)},
        "net_carry": lambda: {"rate": rate(), "hold": rng.choice(ivs + ["72h", "30d"]),
                              "cost": rng.uniform(-0.001, 0.02), "notional": rng.uniform(0, 1e7)},
        "spread": lambda: {"short": rate(), "long": rate()},
    }
    cases = []
    for fn, gen in gens.items():
        for i in range(n):
            cases.append({"id": f"rand-{fn}-{i}", "fn": fn, "args": gen()})
    return cases


def random_l6(n: int, seed: int) -> list[dict]:
    """Seeded random hedged positions, backtest-shaped ledgers, flows and equity curves."""
    rng = random.Random(seed)

    def px():
        return rng.choice([rng.uniform(0.01, 10), rng.uniform(10, 1e5)])

    def leg():
        f0, f1 = px(), px() if rng.random() < 0.5 else 0
        f1 = f1 or f0 * rng.uniform(0.7, 1.3)
        out = {"quantity": rng.choice([rng.uniform(-1e3, 1e3), rng.uniform(-5, 5), 0.0]),
               "entryPrice": f0, "exitPrice": f1}
        if rng.random() < 0.7:
            out["entryReference"] = f0 * rng.uniform(0.99, 1.01)
            out["exitReference"] = f1 * rng.uniform(0.99, 1.01)
        return out

    def position():
        perp, hedge = leg(), leg()
        if rng.random() < 0.6:  # a real hedge: opposite sides, similar size
            hedge["quantity"] = -perp["quantity"] * rng.choice([1.0, rng.uniform(0.5, 1.5)])
        if rng.random() < 0.03:
            rng.choice([perp, hedge])["entryPrice"] = rng.choice([0.0, -1.0, "NaN", "Infinity"])
        return {"perp": perp, "hedge": hedge, "funding": rng.uniform(-1e4, 1e4), "fees": rng.uniform(-10, 1e3)}

    def ledger():
        positions = []
        for _ in range(rng.randint(0, 12)):
            q = rng.uniform(1e-3, 50)
            m0, s0 = px(), 0.0
            s0 = m0 * rng.uniform(0.98, 1.02)
            m1, s1 = m0 * rng.uniform(0.7, 1.3), 0.0
            s1 = m1 * rng.uniform(0.98, 1.02)
            funding, fees = rng.uniform(-1e3, 1e3), -rng.uniform(0, 1e3)
            basis = q * ((s1 - s0) - (m1 - m0))
            positions.append({"openedAt": 0, "closedAt": 1, "quantity": q, "entryMark": m0, "entrySpot": s0,
                              "exitMark": m1, "exitSpot": s1, "funding": funding, "fees": fees, "basis": basis,
                              "net": funding + fees + basis, "reason": rng.choice(["threshold", "hold", "end"])})
        return {"positions": positions, "equityCurve": []}

    def flows():
        t, out = rng.randint(0, 10**12), []
        start = t
        for _ in range(rng.randint(0, 30)):
            t += rng.choice([0, rng.randint(1, 10**8)])
            out.append({"timestamp": t, "amount": rng.uniform(-1e4, 1e4)})
        return {"initial": rng.uniform(1e3, 1e7), "start": start, "flows": out}

    def curve():
        t, e, pts = rng.randint(0, 10**12), rng.uniform(1e3, 1e6), []
        step = rng.choice([3_600_000, 28_800_000, 86_400_000])
        for _ in range(rng.randint(1, 60)):
            pts.append({"timestamp": t, "equity": e})
            t += step
            e *= 1 + rng.gauss(0.0005, 0.01)
        return {"curve": pts, "periodsPerYear": rng.choice([8760, 1095, 365])}

    def funding_row():
        return {"venue": rng.choice(["binance", "okx", "bybit"]), "symbol": rng.choice(["BTCUSDT", "ETHUSDT"]),
                "base": "BTC", "quote": "USDT", "rate": rng.uniform(-0.003, 0.003),
                "intervalMs": rng.choice([1, 2, 4, 8]) * 3_600_000, "timestamp": rng.randint(0, 10**12)}

    def future():
        t = rng.randint(0, 10**12)
        spot = px()
        return {"venue": rng.choice(["binance", "okx"]), "symbol": f"BTC-{rng.randint(1, 999)}", "base": "BTC",
                "quote": "USD", "expiry": t + rng.randint(3_600_000, 3 * 365 * 86_400_000),
                "price": spot * rng.uniform(0.8, 1.3), "indexPrice": spot, "timestamp": t,
                "inverse": rng.random() < 0.5}

    bases = ["simple", "compound", "continuous"]

    def quote():
        return {"source": rng.choice(["lending", "borrow", "staking"]), "venue": rng.choice(["aave", "lido"]),
                "asset": "USDC", "rate": rng.uniform(-0.2, 0.6), "compounding": rng.choice(bases),
                "tenorMs": rng.choice([86_400_000, 7 * 86_400_000, rng.randint(3_600_000, 2 * 365 * 86_400_000)]),
                "timestamp": rng.randint(0, 10**12)}

    def curve_input():
        out = {"funding": [funding_row() for _ in range(rng.randint(0, 5))],
               "futures": [future() for _ in range(rng.randint(0, 6))],
               "rates": [quote() for _ in range(rng.randint(0, 4))], "compounding": rng.choice(bases)}
        if out["futures"] and rng.random() < 0.03:
            out["futures"][0]["expiry"] = out["futures"][0]["timestamp"]
        return out

    def implied():
        s = px()
        return {"spot": s, "future": s * rng.uniform(0.5, 2.0),
                "tenorMs": rng.randint(3_600_000, 3 * 365 * 86_400_000), "compounding": rng.choice(bases)}

    gens = {"carry_implied_rate": implied,
            "carry_convert_rate": lambda: {"rate": rng.uniform(-0.9, 3), "from": rng.choice(bases),
                                           "to": rng.choice(bases),
                                           "tenorMs": rng.randint(3_600_000, 10 * 365 * 86_400_000)},
            "carry_curve": curve_input,
            "pnl_attribute": position, "pnl_attribute_ledger": ledger,
            "pnl_equity_curve": flows, "pnl_metrics": curve}
    return [{"id": f"rand-{fn}-{i}", "fn": fn, "args": gen()} for fn, gen in gens.items() for i in range(n)]


def golden_cases() -> list[dict]:
    cases = []
    for path in sorted(GOLDEN_DIR.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        for c in doc["cases"]:
            if doc["function"] == "to_interval":
                cases.append(c)
            else:
                cases.append({**c, "id": f"{doc['function']}/{c['id']}", "fn": doc["function"]})
    return cases


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runtimes", default="rust,python,node,wasm")
    ap.add_argument("--random", type=int, default=5000)
    ap.add_argument("--seed", type=int, default=20261209)
    args = ap.parse_args()
    runtimes = args.runtimes.split(",")

    sets = [
        ("golden", golden_cases(), True),
        ("random", random_cases(args.random, args.seed), False),
        ("random-core-math", random_core_math(max(args.random // 5, 1), args.seed + 1), False),
        ("random-l6", random_l6(max(args.random // 5, 1), args.seed + 2), False),
    ]
    failed = False
    with tempfile.TemporaryDirectory() as tmp:
        for name, cases, is_golden in sets:
            path = Path(tmp) / f"{name}.json"
            path.write_text(json.dumps({"cases": [adapter_case(c) for c in cases]}), encoding="utf-8")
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
