import fundingkit as fk

# normalize: a quoted number plus its unit and interval becomes a Rate.
print(fk.normalize(0.01, "percent", "8h"))
print(fk.normalize(1.25, "bps", "1h"))
print(fk.normalize(0.0001, "decimal", "4h"))

# Interval: strings ("1h", "8h", "30m", "1d") or whole milliseconds.
r = fk.Rate(0.0001, "8h")
print(r.value, r.interval, r.interval_ms)
print(fk.Rate(0.0001, 3_600_000).interval)

# to_interval is linear: per-8h 0.01% is per-1h 0.00125%.
print(fk.to_interval(r, "1h"))
print(fk.to_interval(r, "1d"))

# annualize: the method is always explicit.
print(fk.annualize(r, "simple"))
print(fk.annualize(r, "compound"))
print(fk.deannualize(0.1095, "simple", "8h"))
print(fk.annualize_history([fk.Rate(0.0001, "8h"), fk.Rate(0.0003, "8h")], "simple"))

# Bad input is an error, never a silent default.
try:
    fk.Rate(0.0001, "0h")
except fk.FundingkitError as e:
    print("FundingkitError:", e)
