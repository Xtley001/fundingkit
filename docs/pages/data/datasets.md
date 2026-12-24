---
description: Load pinned monthly funding-rate datasets verified by SHA-256, with a local cache.
---

# Datasets

`fundingkit.datasets.load(venue, symbol, start=, end=, source=, manifest_sha256=, cache=)` reads settled funding rows from a dataset release (Python, extra `datasets`: `pip install "fundingkit[datasets]"`).

- **Release layout.** A `manifest.json` listing monthly partitions `<venue>/<YYYY-MM>.parquet`, each with its SHA-256.
- **Pinning.** You pass the manifest's SHA-256. The manifest is verified against it, then every partition against the manifest. A mismatch raises `ValueError`; nothing unverified is returned.
- **Source.** A local directory or an `https://` release URL. Defaults come from `FUNDINGKIT_DATASET_SOURCE` and `FUNDINGKIT_MANIFEST_SHA256`.
- **Cache.** Verified files are stored by hash in `cache` (default `~/.cache/fundingkit`, or `FUNDINGKIT_DATASET_CACHE`), so a release is downloaded once and shared across versions. A corrupted cache entry fails verification and is fetched again.
- **Selection.** `symbol` matches the native symbol or the base asset. Only partitions overlapping `[start, end)` are read.

```python
--8<-- "docs/examples/python/datasets.py"
```

Output:

```text
--8<-- "docs/examples/python/datasets.py.out"
```
