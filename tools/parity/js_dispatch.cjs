// Runs one shared case through a JS build (Node addon or WASM); same output
// shape as tools/parity/src/dispatch.rs: { field: "<repr>" | null } or { error }.
"use strict";

const number = (v) => (typeof v === "string" ? Number(v) : v);
const repr = (x) => (Object.is(x, -0) ? "-0.0" : String(x));

module.exports = function dispatch(lib) {
  const rate = (r) => new lib.Rate(number(r.value), r.interval);
  const rateOut = (r) => ({ value: repr(r.value), intervalMs: r.intervalMs });
  const calls = {
    to_interval: (a) => rateOut(lib.toInterval(rate(a.rate), a.target)),
    normalize: (a) => rateOut(lib.normalize(number(a.value), a.unit, a.interval)),
    annualize: (a) => ({ value: repr(lib.annualize(rate(a.rate), a.method)) }),
    deannualize: (a) => rateOut(lib.deannualize(number(a.annual), a.method, a.interval)),
    annualize_history: (a) => ({ value: repr(lib.annualizeHistory(a.rates.map(rate), a.method)) }),
    round_trip_cost: (a) => ({
      value: repr(lib.roundTripCost(a.legs.map((l) => ({ maker: number(l.maker), taker: number(l.taker) })), number(a.makerFraction))),
    }),
    walk_book: (a) => {
      const f = lib.walkBook(a.levels.map(([p, s]) => [number(p), number(s)]), a.side, number(a.qty));
      return { avgPrice: repr(f.avgPrice), worstPrice: repr(f.worstPrice), slippage: repr(f.slippage) };
    },
    breakeven_hours: (a) => {
      const h = lib.breakevenHours(rate(a.rate), number(a.cost));
      return { value: h == null ? null : repr(h) };
    },
    net_carry: (a) => {
      const c = lib.netCarry(rate(a.rate), a.hold, number(a.cost), number(a.notional));
      return { gross: repr(c.gross), fees: repr(c.fees), net: repr(c.net), apr: repr(c.apr) };
    },
    spread: (a) => rateOut(lib.spread(rate(a.short), rate(a.long))),
  };
  const flatten = (v, prefix = "", out = {}) => {
    const key = (k) => (prefix ? `${prefix}.${k}` : String(k));
    if (v === null) out[prefix] = null;
    else if (Array.isArray(v)) v.forEach((x, i) => flatten(x, key(i), out));
    else if (typeof v === "string") out[prefix] = "str:" + v;
    else if (typeof v === "object") for (const [k, x] of Object.entries(v)) flatten(x, key(k), out);
    else out[prefix] = repr(v);
    return out;
  };
  for (const name of ["attribute", "attribute_ledger", "equity_curve", "metrics"])
    calls[`pnl_${name}`] = (a) => flatten(JSON.parse(lib.pnlJson(name, JSON.stringify(a))));
  for (const name of ["implied_rate", "convert_rate", "curve"])
    calls[`carry_${name}`] = (a) => flatten(JSON.parse(lib.carryJson(name, JSON.stringify(a))));
  return function run(fn, args) {
    if (!calls[fn]) throw new Error(`unknown function ${fn}`);
    try {
      return calls[fn](args);
    } catch (e) {
      const m = /^([a-z_]+): /.exec(String(e?.message ?? e));
      return { error: m ? m[1] : `unrecognized: ${e}` };
    }
  };
};
