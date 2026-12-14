---
description: Turn ccxt funding-rate responses into unit-safe fundingkit records, for any venue ccxt supports.
---

# ccxt bridge

`from_ccxt(exchange)` (Python) and `fromCcxt(exchange)` (`fundingkit-data`) wrap a ccxt exchange object. They expose the same `current_rates` and `history` calls as the [venue adapters](adapters.md) and return the same records.

ccxt reports `fundingRate` without always saying per which interval. The bridge uses the market's interval when ccxt provides it. Otherwise it infers the interval from the spacing of settled history, the same way the adapters do. ccxt is a peer dependency and is not installed with fundingkit.

```python
--8<-- "docs/examples/python/ccxt_bridge.py"
```

Output:

```text
--8<-- "docs/examples/python/ccxt_bridge.py.out"
```

The recording is a real `ccxt.binanceusdm()` session (ccxt 4.5.97) in `fixtures/ccxt/`.
