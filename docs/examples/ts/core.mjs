import { Rate, annualize, breakevenHours, roundTripCost, toInterval } from 'fundingkit'
import { HyperliquidMargin } from 'fundingkit/margin'
import { ema, regime } from 'fundingkit/stats'

const rate = new Rate(0.0001, '8h')
console.log(rate.intervalMs, toInterval(rate, '1h').value, annualize(rate, 'simple'))

// Fees are basis points per side; makerFraction is the share of fills resting as maker.
const cost = roundTripCost([{ maker: 1.5, taker: 4.5 }, { maker: 4, taker: 7 }], 0)
console.log(cost, breakevenHours(new Rate(0.0001, '1h'), cost))

const m = new HyperliquidMargin([0, 150_000_000], [40, 20])
console.log(m.maintenance(100_000), m.liquidationDistance(100_000, -1, 10_000))

const history = [0.0001, 0.00012, 0.00008, 0.00011].map(v => ({ value: v, interval: '1h' }))
console.log(ema(history, 3).value, regime(new Rate(0.00015, '1h'), new Rate(0.00005, '1h')))

try { new Rate(0.0001, '0h') } catch (e) { console.log(e.message) }
