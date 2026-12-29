const { carryJson } = require('./index.js');

// JSON in, JSON out through the Rust core; ACT/365, explicit compounding everywhere.
const call = (name, input) => JSON.parse(carryJson(name, JSON.stringify(input)));

const impliedRate = (spot, future, tenorMs, compounding) =>
  call('implied_rate', { spot, future, tenorMs, compounding }).rate;
const convertRate = (rate, from, to, tenorMs) => call('convert_rate', { rate, from, to, tenorMs }).rate;
const fundingPoint = (quote, compounding) => call('funding_point', { quote, compounding });
const basisPoint = (quote, compounding) => call('basis_point', { quote, compounding });
const ratePoint = (quote, compounding) => call('rate_point', { quote, compounding });
const curve = ({ funding = [], futures = [], rates = [], compounding = 'simple' } = {}) =>
  call('curve', { funding, futures, rates, compounding });

module.exports = { impliedRate, convertRate, fundingPoint, basisPoint, ratePoint, curve, carryJson };
