import fundingkit as fk

# A rate of 0.01% paid every 8 hours.
rate = fk.normalize(0.01, "percent", "8h")

print(f"input: {rate.value:.2%} per {rate.interval}")
apr = fk.annualize(rate, "simple")    # what venues display: rate x periods per year
apy = fk.annualize(rate, "compound")  # if each payment were reinvested
print(f"APR {apr:.4%}  APY {apy:.4%}")

# The same funding quoted hourly gives the same APR but a slightly higher APY.
hourly = fk.to_interval(rate, "1h")
print(f"per hour {hourly.value:.6%}  APR {fk.annualize(hourly, 'simple'):.4%}  APY {fk.annualize(hourly, 'compound'):.4%}")

# And back: what per-8h rate is a 20% APR?
print(f"20% APR = {fk.deannualize(0.20, 'simple', '8h').value:.6%} per 8h")
