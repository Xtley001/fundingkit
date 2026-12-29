import json
from pathlib import Path

import fundingkit as fk

# November 2026 BTCUSDT on Binance: 90 settlements, hourly marks, spot candles.
payload = json.loads(Path("fixtures/raw/binance/2026-11/BTCUSDT-replay.json").read_text())
print(sorted(payload["strategy"]))

ledger = fk.backtest(**payload)
(position,) = ledger["positions"]
print(position["reason"], position["quantity"])
print(round(position["funding"], 6), round(position["fees"], 6), round(position["basis"], 6))
print(round(position["net"], 6))
print(len(ledger["equityCurve"]), round(ledger["equityCurve"][-1]["equity"], 6))
