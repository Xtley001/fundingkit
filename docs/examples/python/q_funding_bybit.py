import fundingkit as fk

# Bybit settlement terms: interval, interest per 8h, floor and cap per interval.
# Floor and cap here are example values; read each symbol's effective terms from the venue.
terms = fk.FundingTerms("8h", 0.0001, -0.00333, 0.00333)
pct = lambda x: f"{x * 100:g}%"
print(f"inputs: interest {pct(0.0001)} per 8h, clamp band ±{pct(0.0005)}, example cap ±{pct(0.00333)} per 8h")
venue = fk.venues.bybit

# P is the interval's averaged premium index, as the venue publishes it.
for premium in (0.0, 0.0003, -0.0012, 0.02):
    rate = venue.funding_rate(premium, terms)
    hourly = fk.to_interval(rate, "1h")
    pay = rate.value * 10_000
    print(f"P={premium:+.4%}  rate={rate.value:+.6%} per {rate.interval}  per 1h={hourly.value:+.6%}  "
          f"short $10,000 receives ${pay:+.4f} per settlement")
