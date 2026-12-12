# Hyperliquid margin

Verified 2026-12-12 against mainnet `clearinghouseState` and `meta` responses from https://api.hyperliquid.xyz/info. The raw excerpts retain venue precision and omit account identifiers. The golden cases use the first leverage tier because the recorded positions stay within it. For general use pass the complete margin table from venue metadata.

In Python construct `fundingkit.margin.HyperliquidMargin([0], [3])`. In Node import `HyperliquidMargin` from `fundingkit/margin`. The columns give ascending USD notional floors and maximum leverage. Maintenance accrues on each slice of notional at half the reciprocal of its maximum leverage.

Use the current mark and signed base quantity. For cross positions, pass cross account value minus maintenance on the other positions (total cross maintenance less this position's current maintenance). For isolated positions pass isolated position equity including unrealized P&L. The calculation holds other marks fixed and solves equity at the new mark equal to maintenance in the tier containing the liquidation price. An already breached account returns the current mark. A fully collateralized long with no positive liquidation price returns None. Distance is the adverse move divided by current mark.

For an upside mark shock of 0.10, `required_perp_equity(mark, negative_qty, 0.10, buffer_usd)` adds the short's mark loss, stressed maintenance and requested cash buffer. A strictly positive buffer keeps equity above maintenance. Fund the spot purchase separately at its executable spot price. A wrapped hedge that depegs has no collateral value on the perp leg in this model. Spot gains, unsettled transfers and future funding are unavailable for maintenance. On a cross account reserve other positions' maintenance as well.

`transfer(required, equity, spot_cash, withdrawable)` returns the signed USDC required to reach the requested equity. Positive deposits use free spot USDC. Withdrawals are bounded by venue-reported withdrawable USDC. For isolated positions a deposit must also be allocated to the position. Results assume the transfer completes before the shock.

Sources: [Liquidations](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/liquidations), [Margin tiers](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/margin-tiers).
