# Crypto Lab v1.2 — expanded desktop research platform
Local-first research application. All 13 pages and 63 tabs have rendering paths and functional views. This is an experimental research release, not a validated trading system. No real-money trading. Windows/Linux desktop is the full deployment target; Android/Acode is an optional compatibility profile, not a constraint on the desktop feature set.


## Quick start — Windows PowerShell (copy and paste)

Install Python 3.11 or 3.12 first. Run these commands from the project folder that contains `app.py` and `requirements.txt`. If the repository root does not contain those files, restore or extract the complete application before proceeding.

### First run (install and launch)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

### Subsequent runs (launch only)

```powershell
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 in your browser. Keep the terminal open. Stop the server with Ctrl+C. These commands do not require virtual environment activation or a PowerShell execution-policy change.

### Optional full desktop ML setup

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-desktop-ml.txt
```

Run this only after creating the virtual environment. Foundation models have separate optional dependencies; do not install all runtimes indiscriminately.


## Upgrade from v1.0/v1.1
1. Stop the server. Back up the entire `data/` directory, including local models. Keep `.venv/` and `data/`.
2. Extract this archive and copy the source files into the existing `crypto-lab-v1` directory. The schema migration adds tables, indexes, triggers and defaults; existing candles, models, forecasts and settings are preserved. Old custom model feature definitions remain compatible.
3. Start the server and refresh the browser. No new mandatory dependency for existing v1.1 installations. Install optional profiles for new models or resource monitoring as required.
4. Model and provider compatibility must be verified on the actual device. Do not copy an old virtual environment between platforms.

## Windows desktop
Install Python 3.11 or 3.12. Open PowerShell in the extracted project folder containing `start-windows.ps1` and run:

```powershell
powershell -ExecutionPolicy Bypass -File .\start-windows.ps1
```

Keep PowerShell open and visit [http://127.0.0.1:8000/](http://127.0.0.1:8000/) on the same device. The startup script creates the virtual environment and installs the core dependencies on first run. Press Ctrl+C to stop the portal.

For optional desktop ML packages, run this setup command before starting the portal:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Profile FullML
```

`setup-windows.ps1 -Profile Standard` installs only core API/scientific packages. `FullML` adds XGBoost, LightGBM, psutil and tzdata. Optional profiles `Chronos`, `Timestral`, `TimesFM`, `FineTune` add their specific runtime as well. Install one profile at a time as needed; do not automatically download all weights. Git is required for the Timestral source install. Choose the appropriate official PyTorch distribution for CPU/CUDA separately; verify GPU compatibility before selecting CUDA in Resource Management. Optional model runtime versions and package combinations must be checked on the target machine. The setup script does not install CUDA drivers or download checkpoints.

Linux desktop: create a virtual environment, `pip install -r requirements-desktop-ml.txt`, and install optional requirement files only for chosen models. Start with `python -m uvicorn app:app --host 127.0.0.1 --port 8000`.

## Android/Acode (optional)
Preserve the working Alpine/system-site-packages virtual environment from v1.0/v1.1. Use `source .venv/bin/activate` and `python -m uvicorn app:app --host 127.0.0.1 --port 8000`. `requirements-mobile.txt` supports API/dashboard-only installations; use compatible precompiled NumPy, SciPy, scikit-learn, Joblib and threadpoolctl for custom ML. Do not install desktop foundation/GPU/fine-tuning profiles in Acode unless you have established compatibility. Android is not a verified runtime for PyTorch or this release. Ridge and lightweight custom models are preferable on mobile.

## Pages and tabs
| Page | Implemented scope |
|---|---|
| Overview | Actual stored quotes, live global provider request, price chart and latest experimental forecasts |
| Markets | Line/candle charts, technical indicators, derivatives, Coin Metrics on-chain, CoinGecko fundamentals, historical data |
| Opportunities | Evidence-gated research screens, monitoring, signal history, experimental financial risk estimates |
| Predictions | Live and historical records, filtered actual-vs-predicted chart, price error and interval coverage, probability scores, exact-target recovery |
| Intelligence | GDELT news, FRED, sentiment, optional CoinGlass BTC ETF history, manual/official BLS calendar |
| Watchlist | Persistent asset list, price alerts, AI alerts and combined alert history |
| Model Lab | Checkpoint library, custom training, registry and hybrid registration, deployment, paired model comparison and challenger retraining, optional Chronos LoRA, training history |
| R&D Laboratory | Candidate tournaments, feature ablation, training window comparisons, optional final holdout scoring, references |
| Backtesting | Frozen-model strategy, purged walk-forward comparison, trades, risk and buy/hold benchmark |
| Paper Portfolio | Virtual USD cash and positions, manual simulated buys/sells, transaction ledger, marked performance |
| Data Centre | Provider catalogue, snapshot coverage, historical download/end-date repair, live collection, gap counts, storage/export |
| Activity Logs | Categorised data, model, prediction and error events |
| Settings | Theme, session provider credentials, inference schedule, resource limits, foreground browser notifications, backup/restore |
Some tabs implement a bounded first version rather than every envisaged capability. See limitations below.

## Model workflows
**Pretrained:** Model Lab > Model Library. Install the corresponding optional runtime, explicitly download a checkpoint, register it for an asset, candle resolution and horizon. Download manager records the resolved revision and path in SQLite. Inference is offline/cache-only in an isolated subprocess. Checkpoint deletion is limited to app-owned, unreferenced revisions. Existing v1.1 Chronos registrations can use the legacy global cache; those registrations are not pinned and remain CPU-only. To use the new pinned/device workflow, register a downloaded checkpoint. TimesFM 3 weights are restricted by their license to non-commercial, non-production research. No foundation-model checkpoint or weights are bundled. All six published checkpoints passed Linux CPU smoke tests. Fine-tuning is an optional experimental Chronos-2 LoRA worker and passed a one-step Linux CPU smoke test with published weights. Use CPU or CUDA on a supported desktop, not a phone. It creates a separate model registration.

**Custom:** Model Lab > Custom Training. Choose Ridge, Histogram Gradient Boosting, Random Forest, optional XGBoost/LightGBM, or Financial risk + quantiles. Select historical start/cutoff, base interval, horizon in candles, feature profile, optional cross-asset context. At least 120 eligible labels are required; the last 20% is a chronological holdout with a purge gap. A saved model artifact is reused for inference. Financial model additionally trains return regression, 10/50/90% quantile regressors and a first-hit classifier; requires diverse profit/loss examples. Both barriers touched in a single candle without known order are explicitly `ambiguous`. The outcome distribution includes profit, loss, neither, ambiguous; unobserved classes receive numerical floor probabilities, not evidence of impossibility. Quantile crossings are sorted; intervals and probability scores remain experimental. The holdout log loss is compared with smoothed historical class priors. Model selection should not reuse the holdout for repeated tuning.

**Hybrid:** Register two non-hybrid models with the same asset, resolution and horizon, choose fixed weight. Inference runs them sequentially. Hybrid point estimate is weighted; no fabricated combined quantiles or risk probabilities. **Comparison/retraining:** Model Comparison shows non-overlapping paired live samples at matching origins and targets. At least 30 pairs and baseline improvement are required for a preliminary candidate winner. Review flags recent baseline deterioration, and the challenger button trains a new custom registration with a later cutoff using the original feature specification. Manual deployment; no automatic promotion or unattended retraining.

**Prediction:** Model Registry generates one forecast using recent completed candles and saved model (no retraining). Model Deployment enables any chosen registrations. Data Centre > Live Collection plus Settings > Prediction Configuration opt into scheduling; both default off. One model job at a time. Outcome evaluation matches the exact target candle and never replaces missing history with current price. Risk outcomes require the entire consecutive future candle window. On restart, monitor repairs a bounded number of overdue target windows, rate-limited. Historical forecasts are immutable; late jobs missing their target are rejected. The screen uses at least 30 non-overlapping, genuinely evaluated prior forecasts, with outcomes recorded as available before the current issue timestamp. It requires baseline improvement; risk models also require prior-score improvement and profit/loss thresholds. This is a preliminary research screen, not a statistically established buy signal.

## Data and features
Coinbase Exchange USD candles are the consistent price source. Native 1m, 5m, 15m, 1h, 6h, 1d; 4h is aligned aggregation of four complete 1h candles. Historical Data downloads older, latest or user-selected UTC end-date windows (299 native candles per request batch; up to 10 batches per action; 4h aggregation may need four times as many hourly requests). There is no automatic deletion/retention policy or large-scale archive import. Avoid mixing exchanges and quote currencies. Gap counts report missing timestamps inside observed coverage; no synthetic candles. Chart prices are completed candle closes, not real-time trade ticks.

Feature profiles: base OHLCV (8 features); multi-timeframe (up to two higher intervals, using only completed and contiguous 25-candle contexts); optional cross-asset context (BTC or ETH at the base resolution); external or multi-external profiles using explicitly selected retrieved snapshots. Missing/stale features cause the sample to be skipped; no invented imputation. Higher context intervals need historical backfill before training. Features use snapshot retrieval timestamp at or before the completed candle origin, not provider observation date alone. Snapshots fetched after the origin are not used until a later origin. Observed external history accumulates as feeds are collected. FRED vintage archives have a separate backfill workflow below. Historical derivatives, ETF and news backfill remain pending.

Sources: Coinbase Exchange, CoinGecko (optional demo key), Kraken Futures, Alternative.me Fear & Greed, GDELT (bounded recent article list, not total news volume), FRED (key), Coin Metrics Community (asset coverage/licensing varies), CoinGlass Bitcoin ETF history (optional subscription/key), BLS official ICS. User can enter session-only API keys in Settings or set environment `COINGECKO_API_KEY`, `FRED_API_KEY`, `COINGLASS_API_KEY` for startup. Session keys are not written to database or returned in APIs. Clear session keys or restart to remove them. Provider requests are on-demand; opt-in intelligence monitor uses per-feed refresh intervals. External model features include sentiment index, five macro values, futures basis/open interest/funding, network active addresses/transaction count, BTC ETF flow, recent returned news article count, market cap/dominance. Fundamentals and events are display/research only. Provider connectivity, region and account limitations may leave missing records. No claims of complete institutional or on-chain coverage. Optional LLM news classification is not implemented.

### FRED historical vintages

Set the FRED API key under Settings → API Providers. In Data Centre → Data Providers, import up to 366 past vintage dates per request. The importer reconstructs the five macro values from the provider's real-time validity intervals. Since FRED vintage dates provide calendar days without publication times, an imported day's values become eligible at noon UTC on the following day. In Research or Custom Training, select **FRED macro vintages** explicitly. Previously collected macro snapshots continue to use their locally observed availability. FRED archive integration is covered by fixture tests and requires a key for live verification.

## Research and portfolio
R&D compares Ridge, HistGradientBoosting, Random Forest and optional XGBoost/LightGBM using four purged chronological expanding validation folds. Feature ablation compares matched observations and selected feature groups; training-window experiment compares expanding vs rolling 120/240 samples. The final 20% is excluded from selection, including validation labels that overlap the reserved period. Explicit optional final scoring of validation winner recorded once for an exact dataset fingerprint. Similar datasets may share holdout periods: do not repeatedly tune against them. No claim of systematic academic reproduction or statistically proven market edge. Pretrained historical benchmarking is not enabled due possible pretraining contamination; compare live matched outcomes instead.

Backtesting uses frozen custom models only, strictly after training cutoff, complete input and outcome windows, next-candle open simulated fill with optional extra candle delay, target close exit, per-side fees and slippage, non-overlapping long/flat positions, closed and conservative intrabar drawdown, buy/hold comparison, win rate. It assumes theoretical immediate execution at next opening price; not tick-level fills, market impact, or an audited trading simulator. Paper Portfolio uses manually selected virtual quantity at latest completed hourly close; no actual orders, no leverage or shorting. Cash cannot go negative and holdings cannot be oversold, transaction fees are recorded. Starting capital can be changed only before the first trade. Performance includes daily historical equity reconstructed from the virtual trade ledger and exact UTC midnight hourly closes. Days with missing prices for held assets show a gap. Price and research alerts are one-shot and stored. Foreground browser notifications require permission and an open supported browser; no mobile push/email service.

### Live historical benchmark

On 29 November 2026, the benchmark API collected up to 2,990 hourly and 1,196 daily completed Coinbase candles per asset, ending at 00:00 UTC. Ridge, HistGradientBoosting and Random Forest were compared on four purged folds. For each asset, interval and horizon, the validation winner was then scored once on its reserved final segment. All 20 validation winners had higher final MAE than the zero-return baseline. Mean absolute errors below are percentage points of asset return.

| Asset | Horizon | Validation winner | Holdout samples | Model MAE | Zero-return MAE |
| --- | ---: | --- | ---: | ---: | ---: |
| BTC | 6h | Ridge | 592 | 1.0321 | 1.0126 |
| BTC | 24h | Ridge | 589 | 2.2503 | 2.1808 |
| BTC | 1d | Ridge | 235 | 1.4453 | 1.4370 |
| BTC | 7d | Ridge | 233 | 4.6772 | 4.4653 |
| ETH | 6h | Random Forest | 592 | 1.2878 | 1.2293 |
| ETH | 24h | Ridge | 589 | 2.8817 | 2.7827 |
| ETH | 1d | Ridge | 235 | 1.8721 | 1.8655 |
| ETH | 7d | Ridge | 233 | 6.1295 | 5.5502 |
| SOL | 6h | Random Forest | 592 | 1.4167 | 1.3365 |
| SOL | 24h | Random Forest | 589 | 3.0816 | 2.8549 |
| SOL | 1d | Ridge | 235 | 2.1510 | 2.1301 |
| SOL | 7d | Ridge | 233 | 7.3779 | 6.5198 |
| ADA | 6h | Ridge | 592 | 1.4946 | 1.4847 |
| ADA | 24h | Ridge | 589 | 2.8917 | 2.8348 |
| ADA | 1d | Ridge | 235 | 2.6694 | 2.6452 |
| ADA | 7d | Random Forest | 233 | 9.2433 | 8.5829 |
| XRP | 6h | Ridge | 592 | 1.3599 | 1.3397 |
| XRP | 24h | Random Forest | 589 | 2.8699 | 2.6899 |
| XRP | 1d | Ridge | 235 | 2.0740 | 2.0332 |
| XRP | 7d | Random Forest | 233 | 7.5619 | 6.1676 |

## Model promotion trials

In Model Lab → Model Deployment, an enabled incumbent and challenger can opt in to a trial if their asset, candle interval and horizon match. With monitoring and automatic inference enabled, the scheduler evaluates the first 30 matched, non-overlapping outcomes whose origins are at or after trial creation. The challenger stays out of opportunity screening while the trial runs. Its return MAE must beat the zero-return baseline and improve on the incumbent by more than 5%. The scheduler disables the losing assignment and records the result. Cancelling a trial, manually disabling either assignment, or restoring a backup ends automatic evaluation. The trial measures forecast error and does not establish profitability.

## Resource and backup
Default inference scheduling, intelligence monitoring and model downloads are disabled. Threads default 2, configurable up to 16. Model jobs serialized. Optional psutil gives memory, CPU, battery state and guards manual training when unplugged; memory floor optional. Foundation prediction uses a separate process so memory is released on exit. Fine-tuning has higher resource demands. No temperature-sensor-based throttling or hard OS-enforced RAM cap. CPU/GPU inference setting applies to new pinned pretrained models. No real Windows/mobile benchmark yet.

Settings > Backup & Restore creates a consistent SQLite archive with custom Joblib artifacts and fine-tuned model files, excluding checkpoint cache and API credentials. Offline restore **only from your own trusted archive**; serialized model files can execute code when loaded. Stop the application first, then run:
```
python restore.py crypto-lab-backup.zip --confirm-trusted
```
The old data directory is renamed and preserved. The database is validated, unattended collection/inference disabled. Re-download the exact pinned checkpoint revision to reconnect restored registrations, or register new models; legacy unpinned cache references may require manual repair. A backup does not preserve model runtime packages. The data directory can be configured with `CRYPTOLAB_DATA`.

## Tests and limitations
`python -m unittest discover -s tests -v` — 34 backend tests, including controlled training and inference for available classical algorithms and financial bundle, exact evaluation, no future higher-timeframe or snapshot leakage, hybrid orchestration, final holdout, paper accounting, backup/restore, provider error handling and schema upgrade. The automated pretrained tests mock runtime outputs. A separate Linux CPU smoke test downloaded Chronos-2 revision `29ec3766d36d6f73f0696f85560a422f50e8498c` through the model library, ran a six-hour BTC forecast on live Coinbase candles, and verified that all three quantiles were stored in order. A separate one-step LoRA smoke test saved and used a fine-tuned Chronos-2 model on CPU. These checks cover runtime integration. Headless Linux Chromium smoke tests covered portfolio history, delayed-entry backtest submission, promotion enrollment and cancellation, and the FRED missing-key response. `node --check static/app.js`, `node --check static/advanced.js`, `node tests/test_views.js` — all 63 navigation rendering paths checked in a DOM stub, not a full browser. Live Coinbase candles were verified. Linux CPU checkpoint runs also passed for all four Timestral variants and TimesFM 3. Other live APIs, Windows/Android browser rendering, real-world forecasting performance and external historical coverage remain unverified. Additional research on historical feeds, calibration and statistically defensible investment decisions is needed. Do not treat research signals as financial advice.

## References and implementation basis
- https://doi.org/10.1016/j.jfds.2021.03.001 — short-term forecasting candidates
- https://www.sciencedirect.com/science/article/pii/S0378437122002928 — out-of-sample benchmarks
- https://www.sciencedirect.com/science/article/pii/S0275531923000314 — tree ensembles in cryptocurrency research
- https://www.sciencedirect.com/science/article/pii/S0957417423015142 — financial labeling and validation
- https://doi.org/10.1002/for.3165 — econometric vs ML forecasts
- https://github.com/amazon-science/chronos-forecasting — Chronos-2 API and optional fine-tuning
- https://github.com/mistralai/timestral — Timestral API
- https://github.com/google-research/timesfm — TimesFM 3 API and license restrictions
- https://docs.coinmetrics.io/getting-started — community data
- https://docs.coinglass.com/reference/etf-flows-history — optional ETF endpoint
- https://www.bls.gov/schedule/news_release/bls.ics — official calendar