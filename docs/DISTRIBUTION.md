<!--
Copyright (c) 2026 Systems Researcher. See LICENSE.
-->

# Distribution ledger: sysmlv2-dependency-visualizer

One row per place this product is, or could be, distributed and discovered
(`RR-B-36`, release-repo-standard). Statuses: `submitted` (URL and date, filed by the
maintainer), `in progress`, `deferred`, `deliberate N/A`, `planned`. A non-submitted
row carries the decision and its date so the question stays closed until its
premises change. Revisit at every release. An agent never marks a row `submitted`;
filing is the maintainer's action and this ledger records it.

Last reviewed: 1.0.0 / 2026-12-18

## In-host marketplaces

| Channel | Manifest | Status | Decision / reason | Date |
|---|---|---|---|---|
| Claude Code: this repo as marketplace | `.claude-plugin/` | planned | Live on publish. Install with `/plugin marketplace add systems-researcher/sysmlv2-dependency-visualizer`. | 2026-12-18 |
| Claude Code: anthropics/claude-plugins-official | `.claude-plugin/` | planned | Maintainer submits after the public repo is live. Curated review. | 2026-12-18 |
| Cursor marketplace | none | deliberate N/A | No `.cursor-plugin/` manifest. A single analyser skill does not justify a second host manifest. `python install.py --agent cursor` writes a project rule instead. | 2026-12-18 |
| OpenAI Codex CLI: Plugin Directory | none | deliberate N/A | Codex reads the `SKILL.md` folder natively (`install.py --agent codex`). No plugin manifest shipped. | 2026-12-18 |
| Gemini CLI extensions gallery | none | deferred | `install.py --agent gemini` builds a local extension. Revisit when someone asks for gallery installs. | 2026-12-18 |

## Web directories and catalogues

| Channel | Artifact | Status | Decision / reason | Date |
|---|---|---|---|---|
| Org catalogue | none | deliberate N/A | The systems-researcher account keeps no product catalogue (`RR-B-19`). The landing page and the repo are the listing. | 2026-12-18 |
| GitHub About, topics, Release, Pages | `scripts/configure_repo.sh`, `docs/` | planned | Applied at publish. Description, homepage, six topics, tag `v1.0.0`, published Release, Pages from `main` `/docs`. | 2026-12-18 |
| Community directories and awesome lists | PR or form entry | deferred | Check each list's inclusion bar before submitting. No submission filed. | 2026-12-18 |
| MCP aggregator directories | none | deliberate N/A | Not an MCP server. | 2026-12-18 |
