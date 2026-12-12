const { backtestJson } = require('./index.js');

function backtest(rows, prices, strategy) {
  return JSON.parse(backtestJson(JSON.stringify({ rows, prices, strategy })));
}

module.exports = { backtest, backtestJson };
