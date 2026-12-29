import fundingkit as fk

rate = fk.Rate(0.0001, "1h")  # 1 bp per hour earned by the short perp
cost = fk.round_trip_cost([fk.Fees(1.5, 4.5), fk.Fees(4.0, 7.0)], 0.0)

# Hours until funding pays back the round trip; None means never.
print(round(fk.breakeven_hours(rate, cost), 4))
print(fk.breakeven_hours(fk.Rate(-0.0001, "1h"), cost))

# Net carry over a hold, after the one-off cost.
c = fk.net_carry(rate, "72h", cost, 10_000)
print(round(c.gross, 6), round(c.fees, 6), round(c.net, 6), round(c.apr, 6))

# Perp/perp spread: short the high-funding venue, long the low one.
print(fk.spread(fk.Rate(0.0003, "8h"), fk.Rate(0.00001, "1h")))
