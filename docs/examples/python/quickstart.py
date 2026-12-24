import fundingkit as fk

# Binance quotes 0.01% per 8h settlement; Hyperliquid quotes a decimal per hour.
binance = fk.normalize(0.01, "percent", "8h")
hyperliquid = fk.Rate(0.0000125, "1h")

# Compare like with like: both per hour.
print(fk.to_interval(binance, "1h"))
print(hyperliquid)

# Simple APR of each.
print(round(fk.annualize(binance, "simple"), 6))
print(round(fk.annualize(hyperliquid, "simple"), 6))

# Net carry of $10,000 short perp / long spot for 72h at 0.23% round-trip cost.
carry = fk.net_carry(hyperliquid, "72h", 0.0023, 10_000)
print(carry)
