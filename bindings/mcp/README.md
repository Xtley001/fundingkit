# fundingkit-mcp

A read-only Model Context Protocol server for public market data and fundingkit calculations. Start the stdio server from a source checkout with Node 22 or later.

```sh
npm ci --prefix bindings/node
npm run build --prefix bindings/node
npm ci --prefix bindings/data
npm run build --prefix bindings/data
npm ci --prefix bindings/mcp
npm test --prefix bindings/mcp
node bindings/mcp/dist/cli.js
```

Configure your MCP client to launch `node` with the absolute path to `bindings/mcp/dist/cli.js` as its argument. The server needs no exchange credentials.

| Tool | Inputs and result |
| --- | --- |
| `current_rates` | A venue and optional native symbol. Each funding observation includes its interval and simple annual rate. |
| `funding_history` | Venue, symbol and UTC millisecond timestamps. Returns settled rates in the half-open window from start through end, up to 31 days. |
| `carry_curve` | Binance or OKX, base asset, optional perp symbol and supplied lending, borrow or staking quotes. Returns points sorted by tenor on the requested compounding basis. |
| `net_carry` | Rate, interval, holding time, notional and either a decimal round-trip cost or per-leg fees in basis points. Returns gross carry, fees, net carry, APR and break-even hours. |
| `liquidation_distance` | Mark price, signed quantity, account equity and a Hyperliquid maximum leverage or tier table. Returns liquidation price, distance and maintenance margin. |

For embedded use, import `createServer` from `fundingkit-mcp` and connect an MCP transport. Pass an `adapter(venue)` factory to replay recorded market data. Tool successes contain JSON text. Tool failures set `isError`.
