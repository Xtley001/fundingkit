---
description: Predict the next perpetual funding rate from the premium index observed so far in the interval, with fundingkit.
faq:
  - q: Can I predict the next funding rate from the premium index?
    a: Yes, within the current interval. The settlement uses the interval's average premium index, so the samples already observed fix part of the average. With 3 hours of a premium rising from 0.06% to 0.12%, Binance's formula gives 0.050000% per 8h so far; if the premium then holds at 0.12%, the settlement is 0.067178%.
---

# Can I predict the next funding rate from the premium index?

Within an interval, yes. Every venue in fundingkit settles from an average of the premium index over the interval. The samples seen so far fix part of that average. The remaining samples are unknown, and the prediction assumes nothing about them.

`venues.<venue>.predict_next(samples, start_ms, now_ms, terms)` applies the venue's weighting and clamps to the samples observed from `start_ms` until `now_ms`. It uses only observations available by `now_ms`.

```python
--8<-- "docs/examples/python/q_predict.py"
```

Output:

```text
--8<-- "docs/examples/python/q_predict.py.out"
```

The early prediction is 0.050000% per 8h. Binance weights later samples more, so the 5 hours at 0.12% pull the settlement to 0.067178%, an APR of 73.56%. Venues publish their own running estimate, `lastFundingRate` or `fundingRate` in the [adapters](../data/adapters.md)' `current_rates`. It is computed the same way and changes until settlement.

Predicting beyond the current interval means forecasting the premium itself, which no formula does. Treat a predicted rate as known only for the interval in progress.
