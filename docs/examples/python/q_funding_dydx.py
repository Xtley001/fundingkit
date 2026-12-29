import fundingkit as fk

# dYdX settlement terms: interval, interest per 8h, floor and cap per interval.
# Floor and cap here are example values; read each symbol's effective terms from the venue.
terms = fk.FundingTerms("1h", 0.0, -0.006, 0.006)
pct = lambda x: f"{x * 100:g}%"
print(f"inputs: interest {pct(0.0)} per hour, premium / 8, example cap ±{pct(0.006)} per 1h")
venue = fk.venues.dydx

# P is the interval's averaged premium index, as the venue publishes it.
for premium in (0.0, 0.0003, -0.0012, 0.02):
    rate = venue.funding_rate(premium, terms)
    hourly = fk.to_interval(rate, "1h")
    pay = rate.value * 10_000
    print(f"P={premium:+.4%}  rate={rate.value:+.6%} per {rate.interval}  per 1h={hourly.value:+.6%}  "
          f"short $10,000 receives ${pay:+.4f} per settlement")
