# APEX Quant

Local research and manual paper simulation. **No candidate approved.** No live order route. No background trading. This release is incomplete for autonomous operation.

## Open the installed desk

Start Docker Desktop, then run the following from the project root in PowerShell. The current installation already has a private .env file. Do not regenerate or share it.

```powershell
docker compose --profile monitor up --build -d --wait
docker compose --profile monitor ps
```

Open [the desk](http://127.0.0.1:8042). In the local .env file copy only the value after APEX_VIEW= for read access. Use APEX_ADMIN only for running studies or operating the internal ledger. Lock clears the browser session. Select **Backtest lab** for charts and stress tests. **Portfolio** reads actual internal simulations only. A fresh ledger has no performance history. [Grafana](http://127.0.0.1:3042) uses admin and GRAFANA_PASSWORD. Use Explore with the Apex data source, queries `up`, `apex_killed` and `apex_calls_total`. Prometheus evaluates local rules. No notifications are sent. Stop services with `docker compose --profile monitor stop`. Keep the database volume.

## Fresh checkout

Windows x64, Docker Desktop Linux containers, uv, Python 3.12 and Node 22. Use adequate disk space for scientific wheels. Run the initialization block only once.

```powershell
uv venv --python 3.12
uv pip sync requirements.txt
.venv/Scripts/python bootstrap.py
```

Set APEX_CAPITAL in .env before creating the ledger to override USD 100000. Existing balances persist. Never reuse passwords across installations. Rebuild after source changes. Compose uses the separately pinned Linux lock. To omit monitoring use `docker compose up --build -d --wait`.

## Reproduce the development study

Review [provider scope](docs/providers.md) before downloading. The two public archive commands request January 2020 through December 2023 only. The midnight UTC close at the start of January 1, 2024 completes December 31. Preserve .local/versions, .local/raw and .local/runs. Raw files and operational records are excluded from Git. Use only trusted local files. Do not place holdout data in this workspace.

```powershell
foreach ($symbol in 'BTCUSDT','ETHUSDT') {
  .venv/Scripts/python -m apex.data $symbol
  .venv/Scripts/python -m apex.study $symbol trend
  .venv/Scripts/python -m apex.study $symbol reversion
}
.venv/Scripts/python reconcile.py
.venv/Scripts/python -m apex.report development
.venv/Scripts/python -m apex.learning .local/BTCUSDT.parquet
```

The report generator replaces docs/results.md with the latest completed run per pair. The desk shows up to 100 recent run records including earlier development builds. Match IDs to the report. Raw file bytes determine the checksum, so different Parquet writers can produce different IDs. ML uses the host Git checkout. A separate optional `--freq 1h` ingestion writes hourly Parquet. The dashboard study protocol is daily only. Do not apply daily defaults unchanged to hourly research.

The [Alpaca historical bars](https://docs.alpaca.markets/us/reference/stockbars) integration in apex/equities.py requests unadjusted IEX data with paper account credentials supplied to the host process only. Call download_etf with SPY, QQQ or IWM, inclusive date strings and independently verified split and dividend columns indexed by every XNYS close in UTC. Use one and zero respectively on verified no-action days. Verify publication timing before generating signals. Feed raw bars to execution with crypto=False and annualization=252. Exclude unverified events. Never supply live credentials.

## Paper operations

Only the internal ledger is connected to the desk. See [execution and emergency recovery](docs/engine.md). A trusted operator may POST a completed observation to /api/paper using Bearer authentication with the admin token. Supply UTC timestamp, symbol BTC/USD or ETH/USD, open, high, low, close, volume and optionally target as a portfolio fraction up to 0.10. One instrument per database. Use consistent verified intervals and no older than five minutes. Acknowledging an observation does not imply an order filled. A pending intent requires another valid bar. A missing target leaves holdings unchanged except for any prior order due. Verify state via GET /api/state. API inputs are operator-supplied and cannot independently establish market provenance.

**Stop paper trading** posts /api/kill. This latches the internal ledger, cancels waiting orders and permits validated zero targets. It does not liquidate immediately. If unavailable, stop the desk container, block feed clients and verify ledger state before restarting. External Alpaca paper requires separate direct reconciliation and cancellation. No auto-reset.

Run `docker compose exec -T desk python -m apex.report paper` after a session to write trailing 1-day and 7-day summaries under .local/reports. Missing marks give null returns. No unattended schedule or extended validation is active. Before a three-to-six-month observation period require the [readiness checks](docs/readiness.md).

## Backup and restore

Stop desk writers. Keep an access-controlled backup of .local and .env separately. Use a unique dump filename. Avoid binary PowerShell pipelines on older Windows.

```powershell
docker compose stop desk
docker compose exec -T db pg_dump -U apex -Fc -f /tmp/ledger.dump apex
docker compose cp db:/tmp/ledger.dump .local/ledger.dump
docker compose start desk
```

To rehearse restoration, copy the dump into /tmp on an isolated PostgreSQL 17 instance, create an empty recovery database, run `pg_restore -U apex --no-owner --no-acl -d recovery /tmp/ledger.dump` there and rerun infra/001.sql with APP_PASSWORD on that database. Reconcile balances, latest event IDs, pending orders, kill status and broker records before any cutover. Never overwrite the active volume as a restore test.

## Tests

```powershell
.venv/Scripts/python -m pytest -q --capture=sys --cov=apex
.venv/Scripts/python inventory.py
$env:APEX_VIEW=((Get-Content .env | Where-Object { $_ -like 'APEX_VIEW=*' }) -split '=')[1]
Set-Location web
npm.cmd ci --ignore-scripts
npm.cmd run build
npm.cmd exec -- playwright install chromium --only-shell
npm.cmd test
```

Browser test requires a running desk with at least one completed research run. Windows native libraries may conflict with pytest file-descriptor capture. The standalone PostgreSQL recovery test requires a disposable server with database creation privileges. The ordinary desk role intentionally lacks them.

## Evidence

[Architecture and phases](docs/architecture.md) · [Hypotheses](docs/hypotheses.md) · [Results](docs/results.md) · [Classifiers](docs/learning.md) · [Security](docs/security.md) · [Attribution](docs/third-party.md) · [SBOM](docs/sbom.json)
