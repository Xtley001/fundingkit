import fundingkit as fk

# Binance BTCUSDT-style terms: 8h interval, 0.01% interest per 8h, example limits.
terms = fk.FundingTerms("8h", 0.0001, -0.02, 0.02)
start = 0
minute = 60_000

# Premium index samples seen so far in the interval (one per minute, oldest first):
# 3 hours of a premium rising from 0.06% to 0.12%.
samples = [0.0006 + 0.0006 * i / 179 for i in range(180)]
now = start + 180 * minute

print(f"premium samples: {samples[0]:.2%} rising to {samples[-1]:.2%}")
predicted = fk.venues.binance.predict_next(samples, start, now, terms)
print(f"predicted after 3h: {predicted.value:.6%} per {predicted.interval}")

# If the premium then holds at 0.12% for the remaining 5 hours:
full = samples + [0.0012] * 300
settled = fk.venues.binance.predict_next(full, start, start + 480 * minute, terms)
print(f"settles at:         {settled.value:.6%} per {settled.interval}")
print(f"APR at settlement:  {fk.annualize(settled, 'simple'):.2%}")
