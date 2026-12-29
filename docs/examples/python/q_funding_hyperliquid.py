import fundingkit as fk

# Hyperliquid settlement terms: interval, interest per 8h, floor and cap per interval.
# Floor and cap here are example values; read each symbol's effective terms from the venue.
terms = fk.FundingTerms("1h", 0.0001, -0.005, 0.005, multiplier=1.0, damper=0.0005)
pct = lambda x: f"{x * 100:g}%"
print(f"inputs: interest {pct(0.0001)} per 8h, clamp band ±{pct(0.0005)}, example cap ±{pct(0.005)} per 1h")
venue = fk.venues.hyperliquid

# P is the interval's averaged premium index, as the venue publishes it.
for premium in (0.0, 0.0003, -0.0012, 0.02):
    rate = venue.funding_rate(premium, terms)
    hourly = fk.to_interval(rate, "1h")
    pay = rate.value * 10_000
    print(f"P={premium:+.4%}  rate={rate.value:+.6%} per {rate.interval}  per 1h={hourly.value:+.6%}  "
          f"short $10,000 receives ${pay:+.4f} per settlement")
