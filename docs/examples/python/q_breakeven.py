import fundingkit as fk

# Short perp + long spot on Hyperliquid, tier-0 fees in basis points (maker, taker).
legs = [fk.Fees(1.5, 4.5), fk.Fees(4.0, 7.0)]
rate = fk.Rate(0.0000125, "1h")  # 0.01% per 8h, the interest baseline

print(f"funding {rate.value:.6%} per hour")
for maker_fraction in (0.0, 0.5, 1.0):
    cost = fk.round_trip_cost(legs, maker_fraction)
    hours = fk.breakeven_hours(rate, cost)
    print(f"maker share {maker_fraction:.0%}: round trip {cost:.4%}, break-even {hours:.1f} h ({hours / 24:.1f} days)")

# At 0.05% per 8h (five times the baseline), all taker.
fast = fk.to_interval(fk.normalize(0.05, "percent", "8h"), "1h")
print(f"at 0.05% per 8h: break-even {fk.breakeven_hours(fast, fk.round_trip_cost(legs, 0.0)):.1f} h")
print("at a negative rate:", fk.breakeven_hours(fk.Rate(-0.00001, "1h"), 0.0023))
