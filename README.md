# Crypto Lab v1.7 — dashboard and research platform

## Dashboard
The compact dashboard uses a 12 × 7 logical grid, with five default widgets and a maximum of six visible widgets. Select Customize or Settings → Dashboard Widgets → Edit dashboard layout to add, remove, move and resize widgets. Each widget has three fixed size presets. Invalid positions and overlaps are rejected. Expand a widget for detailed content. Layouts are stored per browser; older unbounded layouts are replaced by the compact defaults. The overview canvas is viewport-bound; the editor and expanded detail can scroll independently.

The Execution monitor displays the current model operation, elapsed time, stage and optional asset/model details. Configure all widget visibility/order and monitor refresh interval under Settings → Dashboard Widgets. Preferences are per browser; current and last operation telemetry is process-local and resets on server restart. Progress is indeterminate unless a real measurement exists.

The default Dashboard / Market Overview displays actual provider and local database records. Use Customize to hide or reorder widgets; preferences persist per browser. Refresh dashboard requests current provider snapshots and cached watchlist comparisons. Missing exact 24-hour marks remain unavailable. The AI Outlook tab remains available. Forecasts and paper portfolio are experimental; no real-money trading.
Local-first research application. All 13 pages and 63 tabs have rendering paths and functional views. This is an experimental research release, not a validated trading system. No real-money trading. Windows/Linux desktop is the full deployment target; Android/Acode is an optional compatibility profile, not a constraint on the desktop feature set.

## Quick start — Windows PowerShell
Run from the directory containing `app.py` and `requirements.txt`.

First installation (copy and paste):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Subsequent launches:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. Stop with Ctrl+C. Run a single server process (no multiple workers). Optional desktop ML packages:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-desktop-ml.txt
```

## Core testing workflow
1. Markets > Price Chart: refresh, switch asset/interval, choose line/candlestick, change visible range, move older/newer and inspect candle OHLC values. The portal loads up to 1,500 stored candles. Missing intervals are visible. The latest metric is the latest stored completed close, not a tick quote.
2. Data Centre > Historical Data: start a bulk job (up to 60,000 completed periods); dates are UTC and end-exclusive. Existing complete windows are skipped. Pause between requests, resume failed/paused jobs, retry incomplete coverage. A restarted server marks active jobs paused. Requests can include earlier candles in the final batch; progress counts only records within the chosen range. Provider limitations and empty ranges remain visible.
3. Data Centre > Data Quality: repair a bounded number of internal missing intervals. Missing data is never fabricated.
4. Model Lab > Model Registry: verify a registered model runtime, or evaluate up to 20 historical non-overlapping windows after its training cutoff. Dry-run results are stored separately from live forecasts. Foundation pretraining coverage is unknown; results are not prospective evidence.
5. Model Lab > Model Comparison: optionally enable one-shot conditional retraining for a deployed custom model. Requires at least 30 completed non-overlapping prospective forecasts, recent normalized MAE at least as high as the no-change baseline, fresh candles and a retry cooldown. The newly saved challenger is not deployed by this policy. Review and deploy it manually. Live monitoring must be enabled. Existing promotion policies remain separate.
6. Predictions > Forecast Calibration: compare Brier score with the historical prior and inspect class reliability bins. Small bins are descriptive only. See the v1.5 workflow for optional recalibration.
7. Markets > Derivatives / On-chain: import historical Kraken analytics or Coin Metrics metrics, then load saved observations. Historical results are research-only because revision and exact publication times are unverified. They are not backdated into training snapshots. Coverage is provider-dependent; request smaller ranges when pagination is incomplete.
8. Intelligence > Market News: refresh actual news and optionally classify retrieved titles using a running local Ollama runtime at 127.0.0.1:11434 and an installed model. Only title/domain text is sent locally. Explicitly confirm each analysis; no classification is used as a trading signal.
9. Backtesting > Strategy Testing: use a saved custom model with post-cutoff candles. Configure optional capital allocation, stop loss and take profit, fees and slippage. OHLC gaps fill at the open; double-hit bars conservatively assume stop first. Intrabar exits are represented by the containing bar close. No real orders. Optional spread/impact scenarios are not observed order book execution.

## v1.5 testing workflow

1. Predictions > Forecast Calibration: select a financial model with at least 100 non-overlapping, prospectively issued and matured risk labels. Fit temperature scaling on the first 70%; assess the last 30% by log loss and Brier score. Enable only a candidate improving both (Brier non-worse). Raw probabilities remain in new forecast records; historical forecasts are unchanged. A newly calibrated model needs its own 30 matured non-overlapping risk forecasts beating the prior before its risk probabilities can pass the opportunity gate. Repeated use of the same holdout can overfit; this is not proof of live reliability.
2. Data Centre > Data Providers or Markets > On-chain: import a JSON array of original, source-attested as-of data with `feed`, `asset`, `observed`, `available` (Unix UTC seconds), `source` (HTTPS evidence URL), and `values`. `derivatives_pit` takes mark price, index price, open interest and funding rate; `onchain_pit` takes active addresses and transaction count. Only submit data whose original availability is documented. The server validates shape and ordering, stores retrieval time separately, never overwrites the same vintage, and does not verify the source itself. Use the distinct attested feature names when training new models; normal provider imports remain research-only. Historical training may change if additional genuine vintages are imported; record dataset snapshots for reproducible research.
3. Backtesting > Strategy Testing: optionally enter full spread in basis points, square-root impact coefficient in basis points, and initial USD capital. Scenario cost = fixed slippage + half spread + impact coefficient × sqrt(order notional / prior completed candle USD turnover). Orders exceeding prior turnover are skipped when impact enabled. Exit uses the same estimate. Buy-and-hold uses only fixed fees/slippage; not a cost-matched comparator when spread/impact is enabled. These are assumptions, not measured tick execution.
4. Settings > Notifications: configure a Telegram bot you control and destination chat. Start a conversation with the bot or add it to your chosen chat. Set the following in PowerShell before launching (replace placeholders locally; never commit the token):

```powershell
$env:CRYPTOLAB_TELEGRAM_TOKEN = 'YOUR_BOT_TOKEN'
$env:CRYPTOLAB_TELEGRAM_CHAT_ID = 'YOUR_NUMERIC_CHAT_ID'
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Send a test message from Settings, then explicitly enable Telegram and live monitoring. Price and research alert identifiers from the last 24 hours can be queued. Failed sends retry up to three times with at least five minutes between attempts; a timeout can cause duplicate delivery. Interrupted sends remain in the uncertain `sending` state. Delivery status is available in the portal. No credentials are stored in the database or echoed by the API. Backup restore disables remote delivery. Do not share your token in chat or commit it to Git.

## v1.5 validation and remaining limitations
49 Python tests and 63 DOM-stub tab checks passed, including chart gap/precision/flat-price checks. Chromium navigation and chart interactions passed with fixtures through an in-process FastAPI transport. No actual external provider request, pretrained checkpoint execution, Ollama inference, Telegram message, native Windows/Android installation or real-market model benchmark has been validated in the development environment. DNS resolution for external providers was unavailable. Attested historical features are not automatic verified provider vintage feeds; market execution estimates are scenarios, not tick-level microstructure; email and other delivery channels are not implemented. No model is proven profitable. Run actual runtime checks and research on downloaded market data before relying on any outputs.

Run tests:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node tests/test_views.js
```

Optional real browser smoke test (fixture data, no live provider traffic):

```powershell
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe tests/browser_smoke.py
```

## Upgrade from v1.0–v1.3
1. Stop the server. Back up the entire `data/` directory, including local models. Keep `.venv/` and `data/`.
2. Extract this archive and copy the source files into the existing `crypto-lab-v1` directory. The schema migration adds tables, indexes, triggers and defaults; existing candles, models, forecasts and settings are preserved. Old custom model feature definitions remain compatible.
3. Start the server and refresh the browser. No new mandatory dependency for existing v1.3 installations. Install optional profiles for new models or resource monitoring as required.
4. Model and provider compatibility must be verified on the actual device. Do not copy an old virtual environment between platforms.

## Windows desktop
Python 3.11 or 3.12 recommended for the broadest optional model-wheel compatibility. Use PowerShell in the application directory:

```
powershell -ExecutionPolicy Bypass -File .\setup-windows.ps1 -Profile FullML
powershell -ExecutionPolicy Bypass -File .\start-windows.ps1
```
Open http://127.0.0.1:8000. The server binds to loopback and restricts Host headers. It is not a public service and has no multi-user authentication. Do not expose it on the internet.

`setup-windows.ps1 -Profile Standard` installs only core API/scientific packages. `FullML` adds XGBoost, LightGBM, psutil and tzdata. Optional profiles `Chronos`, `Timestral`, `TimesFM`, `FineTune` add their specific runtime as well. Install one profile at a time as needed; do not automatically download all weights. Git is required for the Timestral source install. Choose the appropriate official PyTorch distribution for CPU/CUDA separately; verify GPU compatibility before selecting CUDA in Resource Management. Optional model runtime versions and package combinations must be checked on the target machine. The setup script does not install CUDA drivers or download checkpoints.

Linux desktop: create a virtual environment, `pip install -r requirements-desktop-ml.txt`, and install optional requirement files only for chosen models. Start with `python -m uvicorn app:app --host 127.0.0.1 --port 8000`.

## Android/Acode (optional)
Preserve the working Alpine/system-site-packages virtual environment from v1.0/v1.1. Use `source .venv/bin/activate` and `python -m uvicorn app:app --host 127.0.0.1 --port 8000`. `requirements-mobile.txt` supports API/dashboard-only installations; use compatible precompiled NumPy, SciPy, scikit-learn, Joblib and threadpoolctl for custom ML. Do not install desktop foundation/GPU/fine-tuning profiles in Acode unless you have established compatibility. Android is not a verified runtime for PyTorch or this release. Ridge and lightweight custom models are preferable on mobile.

## Pages and tabs
| Page | Implemented scope |
|---|---|
| Dashboard | Actual stored quotes, live global provider request, price chart and latest experimental forecasts |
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
**Pretrained:** Model Lab > Model Library. Install the corresponding optional runtime, explicitly download a checkpoint, register it for an asset, candle resolution and horizon. Download manager records the resolved revision and path in SQLite. Inference is offline/cache-only in an isolated subprocess. Checkpoint deletion is limited to app-owned, unreferenced revisions. Existing v1.1 Chronos registrations can use the legacy global cache; those registrations are not pinned and remain CPU-only. To use the new pinned/device workflow, register a downloaded checkpoint. TimesFM 3 weights are restricted by their license to non-commercial, non-production research. No foundation-model checkpoint or weights are bundled. No pretrained runtime was actually executed in this development environment; adapters follow published APIs and orchestration is tested with mocked inference. Fine-tuning is an optional experimental Chronos-2 LoRA worker, not verified with real weights; explicitly approve the resource-heavy job. Use CPU or CUDA on a supported desktop, not a phone. It creates a separate model registration.

**Custom:** Model Lab > Custom Training. Choose Ridge, Histogram Gradient Boosting, Random Forest, optional XGBoost/LightGBM, or Financial risk + quantiles. Select historical start/cutoff, base interval, horizon in candles, feature profile, optional cross-asset context. At least 120 eligible labels are required; the last 20% is a chronological holdout with a purge gap. A saved model artifact is reused for inference. Financial model additionally trains return regression, 10/50/90% quantile regressors and a first-hit classifier; requires diverse profit/loss examples. Both barriers touched in a single candle without known order are explicitly `ambiguous`. The outcome distribution includes profit, loss, neither, ambiguous; unobserved classes receive numerical floor probabilities, not evidence of impossibility. Quantile crossings are sorted; intervals and probability scores remain experimental. The holdout log loss is compared with smoothed historical class priors. Model selection should not reuse the holdout for repeated tuning.

**Hybrid:** Register two non-hybrid models with the same asset, resolution and horizon, choose fixed weight. Inference runs them sequentially. Hybrid point estimate is weighted; no fabricated combined quantiles or risk probabilities. **Comparison/retraining:** Model Comparison shows non-overlapping paired live samples at matching origins and targets. At least 30 pairs and baseline improvement are required for a preliminary candidate winner. Review flags recent baseline deterioration, and the challenger button trains a new custom registration with a later cutoff using the original feature specification. Manual deployment remains the default. Optional pair-specific automatic promotion checks the latest 30–60 matched non-overlapping live outcomes, requires lower error than the baseline, >5% relative MAE improvement over the champion and at least 60% paired wins. The price-only policy excludes financial-risk models, is explicitly enabled, and does not retrain models. It preserves model artifacts and old forecasts.

**Prediction:** Model Registry generates one forecast using recent completed candles and saved model (no retraining). Model Deployment enables any chosen registrations. Data Centre > Live Collection plus Settings > Prediction Configuration opt into scheduling; both default off. One model job at a time. Outcome evaluation matches the exact target candle and never replaces missing history with current price. Risk outcomes require the entire consecutive future candle window. On restart, monitor repairs a bounded number of overdue target windows, rate-limited. Historical forecasts are immutable; late jobs missing their target are rejected. The screen uses at least 30 non-overlapping, genuinely evaluated prior forecasts, with outcomes recorded as available before the current issue timestamp. It requires baseline improvement; risk models also require prior-score improvement and profit/loss thresholds. This is a preliminary research screen, not a statistically established buy signal.

## Data and features
Coinbase Exchange USD candles are the consistent price source. Native 1m, 5m, 15m, 1h, 6h, 1d; 4h is aligned aggregation of four complete 1h candles. Historical Data downloads older, latest or user-selected UTC end-date windows (299 native candles per request batch; up to 10 batches per action; 4h aggregation may need four times as many hourly requests). No automatic deletion/retention policy; bounded bulk historical jobs are available. Avoid mixing exchanges and quote currencies. Gap counts report missing timestamps inside observed coverage; no synthetic candles. Chart prices are completed candle closes, not real-time trade ticks. The chart has date/time and price axes, range selection, older/newer navigation, gap-aware segments and OHLC hover/tap readouts.

Feature profiles: base OHLCV (8 features); multi-timeframe (up to two higher intervals, using only completed and contiguous 25-candle contexts); optional cross-asset context (BTC or ETH at the base resolution); external or multi-external profiles using explicitly selected retrieved snapshots. Missing/stale features cause the sample to be skipped; no invented imputation. Higher context intervals need historical backfill before training. Features use snapshot retrieval timestamp at or before the completed candle origin, not provider observation date alone. Snapshots fetched after the origin are not used until a later origin. Real historical external snapshots must accumulate; ALFRED daily vintage import is available under Intelligence > Macroeconomics (up to 14 dates per request, FRED key required). Imported vintages preserve retrieval time and use next-day 12:00 UTC availability, not guessed intraday release timestamps. Broad historical derivatives/ETF/news backfill remains unimplemented.

Sources: Coinbase Exchange, CoinGecko (optional demo key), Kraken Futures, Alternative.me Fear & Greed, GDELT (bounded recent article list, not total news volume), FRED (key), Coin Metrics Community (asset coverage/licensing varies), CoinGlass Bitcoin ETF history (optional subscription/key), BLS official ICS. User can enter session-only API keys in Settings or set environment `COINGECKO_API_KEY`, `FRED_API_KEY`, `COINGLASS_API_KEY` for startup. Session keys are not written to database or returned in APIs. Clear session keys or restart to remove them. Provider requests are on-demand; opt-in intelligence monitor uses per-feed refresh intervals. External model features include sentiment index, five macro values, futures basis/open interest/funding, network active addresses/transaction count, BTC ETF flow, recent returned news article count, market cap/dominance. Fundamentals and events are display/research only. Provider connectivity, region and account limitations may leave missing records. No claims of complete institutional or on-chain coverage. Optional LLM news classification is not implemented.

## Research and portfolio
R&D compares Ridge, HistGradientBoosting, Random Forest and optional XGBoost/LightGBM using four purged chronological expanding validation folds. Feature ablation compares matched observations and selected feature groups; training-window experiment compares expanding vs rolling 120/240 samples. Final 20% excluded from selection, explicit optional final scoring of validation winner recorded once for an exact dataset fingerprint. Similar datasets may share holdout periods: do not repeatedly tune against them. No claim of systematic academic reproduction or statistically proven market edge. Pretrained historical benchmarking is not enabled due possible pretraining contamination; compare live matched outcomes instead.

Backtesting uses frozen custom models only, strictly after training cutoff, complete input and outcome windows, next-candle open simulated fill, target close exit, per-side fees and slippage, non-overlapping long/flat positions, closed and conservative intrabar drawdown, buy/hold comparison, win rate. It assumes theoretical immediate execution at next opening price; not tick-level fills, market impact, or an audited trading simulator. Paper Portfolio uses manually selected virtual quantity at latest completed hourly close; no actual orders, no leverage or shorting. Cash cannot go negative and holdings cannot be oversold, transaction fees are recorded. Starting capital can be changed only before the first trade. Performance includes current marked value, transaction history and a 90-day hourly reconstructed equity curve (API up to 365 days). Exact missing marks remain gaps. Sampled drawdown is not intrabar drawdown. Price and research alerts are one-shot and stored. Foreground browser notifications require permission and an open supported browser; no mobile push/email service.

## Resource and backup
Default inference scheduling, intelligence monitoring and model downloads are disabled. Threads default 2, configurable up to 16. Model jobs serialized. Optional psutil gives memory, CPU, battery state and guards manual training when unplugged; memory floor optional. Foundation prediction uses a separate process so memory is released on exit. Fine-tuning has higher resource demands. No temperature-sensor-based throttling or hard OS-enforced RAM cap. CPU/GPU inference setting applies to new pinned pretrained models. No real Windows/mobile benchmark yet.

Settings > Backup & Restore creates a consistent SQLite archive with custom Joblib artifacts and fine-tuned model files, excluding checkpoint cache and API credentials. Offline restore **only from your own trusted archive**; serialized model files can execute code when loaded. Stop the application first, then run:
```
python restore.py crypto-lab-backup.zip --confirm-trusted
```
The old data directory is renamed and preserved. The database is validated, unattended collection/inference disabled. Re-download the exact pinned checkpoint revision to reconnect restored registrations, or register new models; legacy unpinned cache references may require manual repair. A backup does not preserve model runtime packages. The data directory can be configured with `CRYPTOLAB_DATA`.

## Tests and limitations
`python -m unittest discover -s tests -v` — 34 backend tests, including controlled training and inference for available classical algorithms and financial bundle, exact evaluation, no future higher-timeframe or snapshot leakage, hybrid orchestration, final holdout, paper accounting, backup/restore, provider error handling and schema upgrade. Pretrained tests mock runtime outputs and do not demonstrate actual model accuracy. `node --check static/app.js`, `node --check static/advanced.js`, `node tests/test_views.js` — all 63 navigation rendering paths checked in a DOM stub, not a full browser. The Chromium executable is unavailable in the current sandbox, and Coinbase live requests fail DNS resolution. Live APIs, Windows/Android browser rendering, actual pretrained inference and LoRA training, real-world forecasting performance and external historical coverage remain unverified. Additional research on historical feeds, calibration and statistically defensible investment decisions is needed. Do not treat research signals as financial advice.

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

## v1.3 changes
- Explicit champion/challenger promotion and opt-in per-pair policies; disabled after restore.
- ALFRED as-of vintage importer and point-in-time macro features.
- Hourly historical portfolio equity, missing-data markers and sampled drawdown.
- Overdue outcome repair no longer lets throttled old targets block later ones; risk-only incomplete outcomes are eligible.
- Git-ready documentation, ignore rules and CI definition.
- No mandatory new dependencies. Existing predictive reliability remains unestablished.

### Frontend refinement (v1.12.1)
The dashboard and Markets price chart share responsive controls, full-width plotting, separate candle navigation and readable data-source labels. The installed Vercel React Best Practices skill is used for framework-independent optimization; the frontend remains vanilla JavaScript.
