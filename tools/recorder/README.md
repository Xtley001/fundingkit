# Funding dataset recorder

Records funding settlements and live predictions from Hyperliquid (all perp dexes, incl. HIP-3), Binance (USDⓈ-M and COIN-M), Bybit (linear and inverse), OKX and dYdX v4 as schema-v0 rows (PLAN.md B.4). Python 3.10+, standard library only.

```sh
python tools/recorder/record.py                 # one pass over every venue
python tools/recorder/record.py --loop          # keep recording, a pass every 15 minutes
python tools/recorder/record.py --venue okx --venue dydx --cadence 600 --out /data/funding
```

Each pass prints one JSON line per venue (`added`, `issues`, `status`) and one `cycleEnd` line. A symbol that fails (delisted, HTTP 400) is counted under `issues` and skipped; the rest of the venue continues. Exit code 1 after a single pass means at least one venue failed outright.

## Output

```
dataset/<venue>/<YYYY-MM>.jsonl   append-only rows, one JSON object per line
dataset/<venue>/index.sqlite      dedupe index (venue, symbol, predicted, timestamp) + committed byte offsets
```

- **Idempotent:** a row already in the index is never written again, so re-running or overlapping passes is safe.
- **Resumable:** history is fetched from each symbol's last recorded settlement (the first pass backfills 24 hours).
- **Crash-safe:** a partition is fsynced before its committed offset is stored; on start, any bytes after the committed offset (a torn write) are truncated. Keep each `.jsonl` with its `index.sqlite`.
- `predicted: true` rows are the venue's own live estimate for the interval ending at `nextFundingTime`; `predicted: false` rows are realized settlements.

## Tools

```sh
python tools/recorder/drift.py --out dataset             # venue prediction vs realized: bias, MAE, RMSE per venue
python tools/recorder/convert.py dataset dataset-parquet # committed prefixes to monthly Parquet (needs pyarrow)
python tools/recorder/contract.py                        # live shape check of every venue (network; not part of CI tests)
python tools/recorder/capture_goldens.py                 # record the raw responses behind fixtures/golden/venues
python -m pytest tools/recorder/test_recorder.py         # offline tests
```

## Keep it running

**Windows (Task Scheduler)** — starts at logon and restarts on failure:

```powershell
$py = (Resolve-Path .venv\Scripts\python.exe).Path
$repo = (Get-Location).Path
$action = New-ScheduledTaskAction -Execute $py -Argument "-u tools\recorder\record.py --loop --out dataset" -WorkingDirectory $repo
$trigger = New-ScheduledTaskTrigger -AtLogOn
$settings = New-ScheduledTaskSettingsSet -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 5) -ExecutionTimeLimit 0 -StartWhenAvailable
Register-ScheduledTask -TaskName "fundingkit-recorder" -Action $action -Trigger $trigger -Settings $settings
```

**Linux (systemd)** — `/etc/systemd/system/fundingkit-recorder.service`:

```ini
[Unit]
Description=fundingkit funding dataset recorder
After=network-online.target

[Service]
WorkingDirectory=/opt/fundingkit
ExecStart=/usr/bin/python3 -u tools/recorder/record.py --loop --out /var/lib/fundingkit
Restart=always
RestartSec=60

[Install]
WantedBy=multi-user.target
```

`systemctl enable --now fundingkit-recorder`, then `journalctl -u fundingkit-recorder -f` for the per-pass lines.

## Hosts and limits

Requests to one venue are serial with a fixed minimum gap (see `transport.py`); throttling (HTTP 429/5xx, venue rate-limit codes) is retried on the same host with backoff, network failures move to the next listed host (Bybit: `api.bybit.com`, then `api.bytick.com`). A full pass takes tens of minutes on Binance because history is read per symbol; the loop starts the next pass immediately if a pass runs past the cadence.

### Load monthly Parquet partitions

Run `python tools/recorder/manifest.py <parquet-dir>` after conversion. It writes
`manifest.json` and prints its SHA-256. For GitHub Releases, add
`--release-dir <staging-dir>` and upload the staged flat assets together.
Pin the printed digest in the consumer configuration.

Set `FUNDINGKIT_DATASET_SOURCE` to the local directory or release download base URL,
and `FUNDINGKIT_MANIFEST_SHA256` to the digest. `FUNDINGKIT_DATASET_CACHE` overrides
the default cache under `~/.cache/fundingkit`. Python requires `fundingkit[datasets]`.

```python
import fundingkit as fk

rows = fk.datasets.load("binance", "BTCUSDT", start=1796889600001, end=1796947200000)
```

```ts
import { datasets } from "fundingkit";

const rows = await datasets.load("binance", "BTCUSDT", { start: 1796889600001, end: 1796947200000 });
```

Windows include the start and exclude the end in UTC milliseconds. A base such as
`BTC` selects all matching contracts. Both loaders return schema records, including
predictions when present. Pass `source`, `cache`, and `manifest_sha256` (TypeScript
`manifestSha256`) to override the environment for one call.
