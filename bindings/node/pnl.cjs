const { pnlJson } = require('./index.js');

// JSON in, JSON out through the Rust core; field names are camelCase in every runtime.
const call = (fn, input) => JSON.parse(pnlJson(fn, JSON.stringify(input)));

const attribute = (position) => call('attribute', position);
const attributeLedger = (ledger) => call('attribute_ledger', ledger);
const equityCurve = (initial, start, flows) => call('equity_curve', { initial, start, flows });
const metrics = (curve, periodsPerYear) => call('metrics', { curve, periodsPerYear });
const sharpe = (curve, periodsPerYear) => metrics(curve, periodsPerYear).sharpe;
const cagr = (curve) => metrics(curve, 1).cagr;
const maxDrawdown = (curve) => metrics(curve, 1).maxDrawdown;

module.exports = { attribute, attributeLedger, equityCurve, metrics, sharpe, cagr, maxDrawdown, pnlJson };
