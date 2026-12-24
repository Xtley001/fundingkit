import { Rate, annualize, netCarry, normalize, toInterval } from 'fundingkit'

// Binance quotes 0.01% per 8h settlement; Hyperliquid a decimal per hour.
const binance = normalize(0.01, 'percent', '8h')
const hyperliquid = new Rate(0.0000125, '1h')

const perHour = toInterval(binance, '1h')
console.log(perHour.value, perHour.interval)
console.log(annualize(binance, 'simple').toFixed(6))
console.log(annualize(hyperliquid, 'simple').toFixed(6))

// $10,000 short perp / long spot for 72h at 0.23% round-trip cost.
console.log(netCarry(hyperliquid, '72h', 0.0023, 10_000))
