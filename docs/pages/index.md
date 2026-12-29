---
description: Unit-safe funding-rate and carry math for perpetual futures. One Rust core with Python, Node and WebAssembly bindings, plus venue data adapters.
faq:
  - q: What is fundingkit?
    a: An open-source library for perpetual-futures funding math. Every rate carries the interval it applies to, so an hourly rate cannot be mistaken for an 8-hour one. One Rust core runs in Rust, Python, Node and WebAssembly with bit-identical results.
  - q: Which venues does fundingkit cover?
    a: Hyperliquid, Binance, Bybit, OKX and dYdX, for settlement formulas, current rates, history and streams. Other venues can be read through the ccxt bridge.
  - q: Does fundingkit place orders?
    a: No. The released packages compute and read public data only. They hold no keys and send no orders.
  - q: What license is fundingkit under?
    a: MIT OR Apache-2.0, at your option.
---

# fundingkit

Funding-rate and carry math for perpetual futures, with no unit mistakes.

Venues quote funding differently: per hour or per 8 hours, as a decimal, a percent or basis points. fundingkit turns every quote into a `Rate` that carries its interval. Comparing, annualizing and costing a trade then cannot silently mix units.

- **One core, four runtimes.** Rust, Python (PyO3), Node (napi) and WebAssembly call the same Rust functions. A parity runner checks that results are bit-identical.
- **Pure math, no I/O.** The core has no network, clock or randomness. Data adapters are separate packages.
- **Checked against independent oracles.** Golden fixtures are derived by hand, an exact `Fraction`/`Decimal` oracle checks thousands of random inputs, and property tests run on every function.

## Install

| Runtime | Package | Install |
|---|---|---|
| Python 3.10+ | `fundingkit` (PyPI) | `pip install fundingkit` (extras: `[data]` for adapters, `[datasets]` for pinned datasets) |
| Node 22+ | `fundingkit`, `fundingkit-data` (npm) | `npm install fundingkit fundingkit-data` |
| Rust | `fundingkit` (crates.io) | `cargo add fundingkit` |

!!! note "Not yet published"
    Version 0.1.0 is in release preparation. Until it is published, build from source; see the quickstarts.

## Thirty seconds

```python
--8<-- "docs/examples/python/quickstart.py"
```

Output:

```text
--8<-- "docs/examples/python/quickstart.py.out"
```

Every page on this site is also served as Markdown: replace `.html` with `.md`. For LLM tools, see [llms.txt](https://github.com/Xtley001/fundingkit/blob/main/llms.txt).
