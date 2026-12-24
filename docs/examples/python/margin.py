from fundingkit.margin import HyperliquidMargin

# BTC margin table: lower notional bounds and max leverage per tier.
m = HyperliquidMargin([0.0, 150_000_000.0], [40.0, 20.0])

# Maintenance margin is half of initial margin at max leverage.
print(m.maintenance(100_000))

# Short 1 BTC at 100,000 with 10,000 of equity on the perp account.
print(round(m.liquidation_price(100_000, -1.0, 10_000), 4))
print(round(m.liquidation_distance(100_000, -1.0, 10_000), 6))

# Equity the perp leg needs to survive a 30% rise with a 10% buffer.
need = m.required_perp_equity(100_000, -1.0, 0.30, 0.10)
print(round(need, 4))

# How much to move from spot to perp: required, equity, spot cash, withdrawable.
print(round(m.transfer(need, 10_000, 50_000, 0), 4))
