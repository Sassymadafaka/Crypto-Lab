# Vercel-inspired frontend engineering guidance

Source: https://github.com/vercel-labs/agent-skills/blob/main/skills/react-best-practices/SKILL.md (v1.0.0).

Crypto Lab uses vanilla JavaScript, not React. Apply framework-independent rules: parallel independent requests, in-flight GET deduplication, memoize expensive repeated lookups, skip unchanged navigation DOM, render only visible widgets, defer scripts, version local storage and use CSS classes. Do not introduce React/Next.js or React hooks merely to satisfy a framework-specific rule. Preserve dashboard grid, existing workflows, local-first architecture and light/dark themes. Test functional changes and report browser/provider validation gaps.
