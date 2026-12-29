import fundingkit as fk

# Fees are basis points per side, maker and taker, one Fees per leg.
perp = fk.Fees(1.5, 4.5)  # Hyperliquid tier 0 perps
spot = fk.Fees(4.0, 7.0)  # Hyperliquid tier 0 spot

# Open and close both legs once. maker_fraction: share of fills that rest as maker.
print(fk.round_trip_cost([perp, spot], 0.0))   # all taker
print(fk.round_trip_cost([perp, spot], 0.5))   # half maker
print(fk.round_trip_cost([perp, spot], 1.0))   # all maker

# Walk an order book: average price, worst price and slippage of a market order.
asks = [(100.0, 2.0), (100.5, 3.0), (101.0, 10.0)]
fill = fk.walk_book(asks, "buy", 4.0)
print(fill.avg_price, fill.worst_price, round(fill.slippage, 8))
