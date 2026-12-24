# fundingkit-exec

Two-leg funding-carry execution for Hyperliquid (perp short + spot hedge), copied from
Osprey's engine (`packages/engine/src/exec`) so other projects can reuse it.

**This package places real orders** when given a real client. Everything else in
fundingkit is read-only; this is the one opt-in exception.

```ts
import { enterPosition, exitPosition, HyperliquidExchange } from "fundingkit-exec";
import { FakeHyperliquid, checkInvariants } from "fundingkit-exec/testing";
```

## Testing rules

- Execution tests run against `FakeHyperliquid` (a stateful fake venue) and the invariant
  checker. Never mock a venue call to return canned success.
- A known bug is written as an `it.fails` test until it is fixed, so the suite records it.

`npm test` builds `dist/` and runs the vitest suite, including a smoke test that imports
the built package entry points.
