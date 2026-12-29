from fundingkit import Rate
from fundingkit import stats

# Contiguous hourly observations, oldest first.
history = [Rate(v, "1h") for v in (0.00010, 0.00012, 0.00008, 0.00011, 0.00015, 0.00014)]

print(stats.ema(history, 3))
print(stats.persistence(history, Rate(0.0001, "1h")))  # trailing hours at or above
print(stats.regime(Rate(0.00015, "1h"), Rate(0.00005, "1h")))
print(round(stats.sharpe(history), 6))
print(stats.drawdown([100.0, 120.0, 90.0, 130.0]))
