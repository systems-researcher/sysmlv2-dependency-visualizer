<!-- Copyright (c) 2026 Systems Researcher. See LICENSE. -->

# Changelog

All notable changes to sysmlv2-dependency-visualizer are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
uses [Semantic Versioning](https://semver.org/).

## [1.0.3] - 2026-12-21

Dashboard fixes from issue 1 feedback.

### Added
- Undo button and Ctrl+Z on the Graph tab. Undo reverses hide, restore, node drags and Tidy layout (last 50 steps). History clears when the level, grouped mode or stdlib toggle changes.
- Exported PNG now carries the legend key in a strip below the graph, wrapped to the image width.
- Several edges between one ordered pair of packages draw as one dashed edge labelled with its kinds and count, such as `import+reference (3)`. Opposite directions stay two edges.
- UI test `tests/check_dashboard_ui.py` (Playwright, skips cleanly when Playwright is absent, not run by CI).

### Fixed
- Edges that pass straight through a third package now curve around it. This was the cause of the overlapping Operators and QStates lines on QSysML: the Utility to QStates edge was drawn across the Operators box.
- Parallel edges between the same pair spread wider.
- Edge label style no longer logs one console warning per edge.

## [1.0.2] - 2026-12-18

### Changed
- Mouse wheel and trackpad zoom on the Graph tab is about four times faster per step.

## [1.0.1] - 2026-12-19

Dashboard controls requested in issue 1, a fix for packages declared in several files, and CI that runs the tests.

### Added
- Hide selected package and Restore hidden on the Graph tab. Hidden packages leave the graph, the matrix and the title block counts.
- Export PNG of the current graph, fully offline.
- Tidy layout button that re-runs the layout and refits.
- Key entry for the dashed cycle reference edge, the red-orange dashed line that had no key.
- CI runs the parser tests, the output agreement mutation tests, the standard-library-only scan and the QSysML agreement check on every push and pull request.

### Changed
- The Graph tab opens grouped by package hierarchy when the model has nested packages and up to 300 nodes.
- A package declared in several files (copies of a library, or a package split over files) now resolves to one package node with an edge to every declaring file, so cycles through it are found. One warning per such package lists the files. On the SysML v2 Pilot Implementation repository this raises the package cycles found from 2 to 7.
- The file-level graph fits to the node extents, so it is centred.
- The first graph layout waits for the page to settle, so Tidy layout reproduces it.

### Fixed
- The `output-write-atomic` test row no longer assumes a read-only file blocks replacement on Linux, so `tests/check_parser.py` passes on Linux and Windows.

### Notes
- Planned, not in this release: free-form notes and drawn lines on the diagram, SVG and matrix export.
- A file-level view of a repository holding several copies of one library shows edges to every copy.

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
