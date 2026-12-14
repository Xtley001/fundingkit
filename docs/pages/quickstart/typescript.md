---
description: Install fundingkit for Node and TypeScript, normalize funding quotes and compute net carry.
---

# TypeScript quickstart

```text
npm install fundingkit         # core math (native addon, WebAssembly fallback)
npm install fundingkit-data    # venue adapters, streams, ccxt bridge
```

From source: `npm ci && npm run build` in `bindings/node`, then the same in `bindings/data`.

```js
--8<-- "docs/examples/ts/quickstart.mjs"
```

Output:

```text
--8<-- "docs/examples/ts/quickstart.mjs.out"
```

Subpath exports: `fundingkit/margin`, `fundingkit/stats`, `fundingkit/backtest`, `fundingkit/pnl`, `fundingkit/schema` (types).

```js
--8<-- "docs/examples/ts/core.mjs"
```

Output:

```text
--8<-- "docs/examples/ts/core.mjs.out"
```

Next: [venue adapters](../data/adapters.md).
