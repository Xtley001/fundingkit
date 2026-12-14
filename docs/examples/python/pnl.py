from fundingkit import pnl

position = {
    "perp": {"quantity": -1.0, "entryPrice": 100_000.0, "exitPrice": 101_000.0,
             "entryReference": 100_010.0, "exitReference": 100_990.0},
    "hedge": {"quantity": 1.0, "entryPrice": 99_950.0, "exitPrice": 100_960.0},
    "funding": 120.0,
    "fees": 45.0,
}
print(pnl.attribute(position))

curve = pnl.equity_curve(10_000.0, 0, [
    {"timestamp": 86_400_000, "amount": 50.0},
    {"timestamp": 172_800_000, "amount": -20.0},
    {"timestamp": 259_200_000, "amount": 80.0},
])
print(curve)
print(pnl.max_drawdown(curve))
print(pnl.metrics(curve, 365))
