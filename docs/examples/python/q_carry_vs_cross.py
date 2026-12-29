import fundingkit as fk

notional, hold = 10_000, "7d"

# Cash-and-carry: short the Hyperliquid perp, buy the same coin spot.
perp_rate = fk.normalize(0.0030, "percent", "1h")
carry_cost = fk.round_trip_cost([fk.Fees(1.5, 4.5), fk.Fees(4.0, 7.0)], 0.0)
carry = fk.net_carry(perp_rate, hold, carry_cost, notional)

# Cross-exchange: short the Hyperliquid perp, long a Binance perp paying 0.0100% per 8h.
long_rate = fk.normalize(0.0100, "percent", "8h")
spread = fk.spread(perp_rate, long_rate)
cross_cost = fk.round_trip_cost([fk.Fees(1.5, 4.5), fk.Fees(2.0, 5.0)], 0.0)
cross = fk.net_carry(spread, hold, cross_cost, notional)

for name, rate, cost, c in (("cash-and-carry", perp_rate, carry_cost, carry), ("cross-exchange", spread, cross_cost, cross)):
    print(f"{name:15} earns {fk.to_interval(rate, '1h').value:.6%}/h, round trip {cost:.4%}, "
          f"7d net ${c.net:.2f} on ${notional:,}, APR {c.apr:.2%}, break-even {fk.breakeven_hours(rate, cost):.1f} h")
