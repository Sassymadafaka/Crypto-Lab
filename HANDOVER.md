# Development handover — v1.5

Windows desktop primary. All 13 pages and 63 tabs preserved. Read README, REQUIREMENTS, ARCHITECTURE and CHANGELOG. GitHub is source of truth; verify actual source blob hashes.

## Implemented and tested
- v1.4 chart fixes, persistent bulk history jobs, conditional retraining, model runtime checks, historical provider research and OHLC execution.
- Temperature scaling on genuine non-overlapping matured risk outcomes; chronological holdout; explicit activation affects future forecasts only; calibrated opportunity risk gate requires its own matured evidence.
- Attested point-in-time derivatives/on-chain records and separate training feeds. Automatic historical provider imports remain research-only.
- Spread/participation impact scenario assumptions using prior completed turnover and explicit capital.
- Telegram test and opt-in bounded delivery queue; env-only secrets; restore disables delivery.
- 49 backend tests, 63 DOM-stub render paths and Chromium navigation/chart checks through in-process FastAPI fixture transport.

## Remaining verification and research
- Actual optional foundation checkpoints and fine-tuning, provider schemas, native Windows/Android, Ollama and Telegram live delivery are not verified. DNS failed for Coinbase, Coin Metrics, Hugging Face and Telegram in development environment.
- Run real-market model comparisons and collect prospective outcomes. No validated profitable model exists.
- Automated source-verified vintage acquisition, dataset versioning, tick/order-book execution, cost-matched benchmarks for impact scenarios, additional remote channels and calibration quality studies are remaining improvements. Attested timestamps are not independently verified. No real-money trade execution.

- v1.12.1: shared chart refinements and installed Vercel skill guidance. Verify actual chart sizing/hover at multiple widget dimensions in a browser; CI is a mandatory gate.
