# Development handover — v1.4

Use the actual source files in this release; do not infer completion from UI labels. Windows desktop is primary. All 13 pages and 63 tabs preserved. See README, REQUIREMENTS, ARCHITECTURE and CHANGELOG.

## Implemented and tested
- Timestamp-aware chart, range and pan controls, exact asset/timeframe response matching, price precision and gap rendering.
- Persistent bulk history jobs, pause/resume, restart recovery and bounded gap repair.
- Explicit evidence-triggered challenger training, one-shot policy, cooldown and no automatic candidate deployment.
- Runtime and historical model checks stored separately from live predictions.
- Historical provider imports for research only, local optional Ollama classification, class reliability bins, backtest allocation/stop/target assumptions.
- 44 backend tests; all 63 DOM-stub rendering checks; actual Chromium interactions with fixture data via in-process FastAPI transport. Direct network navigation was blocked.

## Remaining validation and scope
- Run actual Chronos-2, Timestral and TimesFM checkpoints and optional fine-tuning on supported desktop runtimes. Verify actual third-party API responses and optional dependency versions.
- Collect real candles, macro vintages and prospective forecasts; run real-market research and record results. No validated profitable model exists.
- Historical derivatives/on-chain imports are not point-in-time training data; broader vintage/revision history, actual risk probability recalibration, tick-level impact/spread modelling and richer alert delivery are still research work.
- Test native Windows and optional Android deployment. Full live provider/browser end-to-end is not verified.
- GitHub source synchronization must be verified against actual source blobs, never inferred from documentation-only commits.
