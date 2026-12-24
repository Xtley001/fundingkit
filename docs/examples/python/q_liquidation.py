from fundingkit.margin import HyperliquidMargin

# BTC on Hyperliquid: 40x max leverage up to 150M notional, 20x above (example table).
btc = HyperliquidMargin([0.0, 150_000_000.0], [40.0, 20.0])
mark, qty = 100_000.0, -1.0  # short 1 BTC perp, hedged by 1 BTC held as spot

for equity in (5_000.0, 10_000.0, 25_000.0, 50_000.0):
    price = btc.liquidation_price(mark, qty, equity)
    distance = btc.liquidation_distance(mark, qty, equity)
    print(f"perp equity ${equity:>9,.0f}: liquidation at ${price:,.2f} ({distance:.2%} above mark)")

# The spot leg gains as price rises, but it sits in another account: it does not
# protect the perp until it is moved. Equity needed to survive a 50% rise, 10% buffer:
print("shock +50%, buffer 10% of maintenance")
need = btc.required_perp_equity(mark, qty, 0.50, 0.10)
print(f"equity to survive +50%: ${need:,.2f}; move ${btc.transfer(need, 10_000.0, 90_000.0, 0.0):,.2f} from spot")
