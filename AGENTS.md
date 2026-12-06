# Crypto Lab engineering instructions

Preserve all 13 pages and their 64 tabs, and the premium light/violet UI with dark mode. Windows desktop is primary; Android/Acode is optional. Start from the latest Git revision, inspect the implementation, and avoid regressions. See README, HANDOVER, and REQUIREMENTS for architecture and scope.

- No fabricated real market data, forecasts or performance. Synthetic fixtures are acceptable only in tests and must not enter real records.
- Support pretrained, custom-trained and hybrid models; keep training, inference and evaluation separate. Persist model artifacts and version metadata. Do not train on normal prediction requests.
- Use completed candles and exact target timestamps. Keep forecast records immutable; prevent look-ahead and overlapping-label leakage. Preserve actual retrieval time and distinguish historical as-of availability.
- Use out-of-sample baselines and prospective performance; do not claim profitable investment signals without evidence. No real-money trading. No automatic training or model downloads by default.
- Keep workloads bounded and optional heavy dependencies isolated. Never commit secrets, databases, weights, virtual environments or personal portfolio data.
- Run Python and JS tests, report unverified integrations honestly, update README, CHANGELOG and HANDOVER. Prefer feature branches and reviewed pull requests when collaborating. Do not overwrite newer changes from other agents.

- CI is a release gate: inspect GitHub Actions logs for the exact PR head SHA; do not merge failed, cancelled, pending or unverified required checks. Run the actual test entrypoints, not rewritten subsets, and fix failures before merging. Preserve full assertions and test both Ubuntu and Windows; do not disable tests to make CI green.

- For frontend changes, read the installed `.agents/skills/vercel-react-best-practices/SKILL.md` and relevant rules; adapt framework-independent recommendations to the existing vanilla JS frontend. Use timestamped feature branches (`type/description-YYYYMMDD-HHmm`, Malaysia time).
