<!-- Copyright (c) 2026 Systems Researcher. See LICENSE. -->

# Changelog

All notable changes to sysmlv2-dependency-visualizer are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
uses [Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-18

First public release: one command turns any folder of SysML v2 files into a dependency graph, matrix and cycle report, fully offline.

### Added
- `scripts/analyze_deps.py` scans `.sysml` and `.kerml` files, parses `package`, `library package` and nested packages, every `import` form (`private`, `public`, `protected`, `all`, `::*`, `::**`), aliases and qualified references.
- Fan-in, fan-out, unresolved and external standard-library targets, and cycles at package and file level (Tarjan strongly connected components).
- Outputs: `dependencies.json`, Mermaid (`.mmd`, `.md`), Graphviz DOT with clusters, and a single-file offline HTML dashboard with a Cytoscape graph tab and a dependency structure matrix tab.
- Flags `--out`, `--level`, `--exclude-stdlib`, `--format` and `--open`.
- Agent skill packaging: `SKILL.md`, `install.py` with `--agent` support for Claude Code, OpenClaw, Copilot CLI, Codex CLI, Gemini CLI and Cursor.
- Blueprint-style dashboard with a drawing title block, kind-aware node styling and a matrix with sticky headers and crosshair highlight.

### Notes
- Python 3 standard library only. No network access at run or view time. Vendored Cytoscape and dagre are inlined into the HTML output.
- Verified on QSysML (35 files, 51 packages, 113 edges, 2 cycles) and on the SysML v2 Pilot Implementation repository (581 files, 1036 nodes). Evidence in `examples/qsysml-output/`.
- Known limits: a regex lexer reads the files, so name resolution is package level only. A top-level package declared in several files resolves as unresolved and cycles through it go unreported. See `SKILL.md`.
