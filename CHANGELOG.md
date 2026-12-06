# Changelog

## v1.12.1
- Refine market chart width, responsive control groups, readout and source labels on dashboard and Markets page.
- Apply installed Vercel skill SVG coordinate precision and shared chart event handling recommendations.

## v1.12
- Apply framework-independent Vercel React best-practice principles: deduplicate in-flight reads, parallelize startup, avoid unchanged navigation rebuilds, render visible dashboard widgets only and cache repeated lookups.
- Refine sidebar icons, typography, tabs, forms, tables, keyboard focus and reduced-motion behavior without new frontend dependencies.

## v1.11
- Isolate malformed data responses to individual panels and widgets.
- Reject stale data requests, avoid repeated dashboard redraws and suppress redraw during active dragging.
- Replace generic operation error alerts with themed notifications and technical details; handle unreadable API responses.

## v1.10
- Expand the configured USD asset catalog from five to twenty cryptocurrencies. Existing watchlists remain unchanged; additional assets are opt-in. Provider-specific coverage varies.
- Fill Market Intelligence with responsive metric tiles and compact USD formatting; retain exact amounts in expanded view.
- Align probability recalibration and attested historical feature controls, theme the JSON textarea, and keep the dashboard layout editor viewport-bound with a collapsible widget library.

## v1.9.3
- Add widgets without selecting a preset using automatic fitting over all permitted integer dimensions. Prefer the largest valid free rectangle without moving existing widgets. Preserve manual size shortcuts, six-widget limit and per-widget dimension rules.

## v1.9.2
- Allow free integer-grid resizing instead of restricting edge/corner gestures to preset sizes. Retain presets as shortcuts, enforce per-widget maximum dimensions, minimum four cells on either axis and at least six on one axis for non-chart widgets; chart minimum 12 × 8. Show current dimensions and maximum in the editor.

## v1.9.1
- Show all widget-specific size presets in the layout editor, including widgets not yet added.
- Move widgets directly with pointer gestures and resize from any edge or corner, snapping to allowed sizes; preview placement and displaced widgets with live grid phantoms.
- Remove directional buttons and drag grips; preserve removal icons, inactive content during editing and six-widget limit.
- Enforce at least one dimension of six grid cells for non-chart widgets.

## v1.9
- Refine dashboard canvas to 24 × 14 with widget-specific aspect ratios and additional size presets; retain six-widget maximum.
- Reflow neighboring widgets when moving or resizing into occupied cells, reject layouts that cannot fit, and migrate previous layouts where space permits.
- Use trash icons, isolate widget interactions during editing, add touch drag handling and adapt compact content to available card space.

## v1.8.1
- Remove native error tooltip duplication and polish the custom technical details tooltip and icon, with viewport positioning and click-to-pin interaction.

## v1.8
- Replace scrolling dashboard with a viewport-bounded 12 × 7 canvas and six-widget maximum.
- Add drag-and-drop placement, fixed size presets, collision detection, keyboard-friendly movement controls, and expanded detail view.
- Persist compact layouts locally; replace legacy unbounded layouts with five default widgets.

## v1.7.1
- Present user-friendly widget errors; expose technical details through an information tooltip. Mask error cells and recent error activity as well.

## v1.7
- Add actual model execution telemetry and a polling dashboard monitor.
- Add Settings → Dashboard Widgets for visibility, ordering, refresh interval and monitor details.
- Preserve existing tabs and add one new settings tab (64 total).

## v1.6
- Add customizable real-data dashboard with market statistics, chart, watchlist, heatmap, forecasts, opportunity screening, evaluation, portfolio, news, calendar, alerts, health and activity.
- Refresh local dashboard state periodically; add responsive cards and shared sidebar/tab/table styling.
- Add dashboard rendering regression checks.
- Rename the Overview workspace page to Dashboard; preserve both existing tabs and their functionality.

## v1.5
- Add chronological temperature scaling with prospective evidence, holdout gate and separate calibrated opportunity evidence.
- Add immutable, user-attested point-in-time derivatives/on-chain records and separate selectable training feeds.
- Add optional Telegram test, opt-in delivery queue and retry status; disable after backup restore.
- Add configurable spread, participation impact and capital scenarios to backtesting.
- Add five backend tests (49 total); preserve 63-tab and browser checks. Live provider/runtime/market verification remains outstanding.

## v1.4
- Fixed timestamp-aware price charts, precision, range/pan controls, OHLC readouts and script cache versioning.
- Added persistent bulk collection, gap repair, one-shot conditional retraining and separate model runtime/historical checks.
- Added prospective risk reliability bins, historical derivatives/on-chain imports and optional local Ollama headline classification.
- Added allocation and stop/target execution assumptions to backtests.
- Added ten regression tests (44 total), chart-specific JS assertions and real Chromium fixture interaction checks for all 63 tabs.
- Live providers, actual pretrained runtimes, Windows/Android execution and market evidence remain unverified.

## v1.3
- Evidence-gated approved and opt-in automatic champion/challenger deployment promotion, audit records, policy status, restore safety.
- Historical ALFRED macro vintage importer with conservative point-in-time availability.
- Reconstructed hourly paper portfolio equity history and missing-data gaps.
- Overdue price/risk forecast recovery fairness fix.
- Added Git handover, ignore rules, desktop CI definition and five regression tests (34 total).

## v1.2
Expanded desktop model library, financial prediction bundle, hybrid forecasts, multi-timeframe context, external intelligence, research experiments, backtesting, paper portfolio, backup and resource controls. 29 tests; optional actual pretrained execution unverified.

## v1.1
Persistent deployment, automatic inference, model outcome metrics, initial Chronos-2 adapter, expanded intelligence and alerts.

## v1.0
Clean-slate application foundation with 13 pages, 63 tabs, SQLite, market candles, saved custom models and timestamp evaluation.
