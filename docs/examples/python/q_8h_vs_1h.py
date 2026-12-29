import fundingkit as fk

# Binance shows 0.0100% (per 8h). Hyperliquid shows 0.0015% (per hour).
binance = fk.normalize(0.0100, "percent", "8h")
hyperliquid = fk.normalize(0.0015, "percent", "1h")

print("displayed: Binance 0.0100% (per 8h), Hyperliquid 0.0015% (per 1h)")
for name, rate in (("Binance", binance), ("Hyperliquid", hyperliquid)):
    per_hour = fk.to_interval(rate, "1h").value
    per_8h = fk.to_interval(rate, "8h").value
    print(f"{name:12} per 1h {per_hour:.6%}  per 8h {per_8h:.4%}  APR {fk.annualize(rate, 'simple'):.2%}")

# Shorting the higher-paying perp and longing the other earns the spread.
print(f"spread per 1h {fk.spread(hyperliquid, binance).value:.6%}")
