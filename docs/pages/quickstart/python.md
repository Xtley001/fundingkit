---
description: Install fundingkit for Python, normalize venue funding quotes and compute net carry.
---

# Python quickstart

```text
pip install fundingkit          # core math
pip install "fundingkit[data]"  # plus venue adapters (websockets)
pip install "fundingkit[datasets]"  # plus pinned datasets (pyarrow)
```

From source: `maturin develop --release --manifest-path bindings/python/Cargo.toml` in a virtual environment.

```python
--8<-- "docs/examples/python/quickstart.py"
```

Output:

```text
--8<-- "docs/examples/python/quickstart.py.out"
```

Errors raise `fundingkit.FundingkitError` (a `ValueError`), whose message starts with a stable code such as `invalid_interval`.

Next: [rates and intervals](../core.md), [carry and break-even](../carry.md), [venue adapters](../data/adapters.md).
