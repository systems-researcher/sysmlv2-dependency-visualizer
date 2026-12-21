<!-- Copyright (c) 2026 Systems Researcher. See LICENSE. -->

# SysML v2 dependency visualizer

![licence MIT](https://img.shields.io/badge/licence-MIT-blue)
![version 1.0.3](https://img.shields.io/badge/version-1.0.3-informational)
![skills 1](https://img.shields.io/badge/skills-1-informational)
![tested with Claude Code](https://img.shields.io/badge/tested%20with-Claude%20Code-orange)

Offline SysML v2 dependency analyser and visualiser agent skill for Claude Code, Codex, Gemini CLI, Copilot CLI and Cursor. One command writes a package graph, dependency matrix and cycle report.

[Landing page](https://systems-researcher.github.io/sysmlv2-dependency-visualizer/) | [Usage guide](docs/skill-usage.md) | [Changelog](CHANGELOG.md)

## What it is

Point one command at any folder of `.sysml` and `.kerml` files. It reads packages and every `import` form, then writes `dependencies.json`, Mermaid, Graphviz DOT and a single-file HTML dashboard with an interactive graph and a dependency structure matrix. It is for model authors and reviewers who need to see which packages depend on which, and where the cycles are. In the dashboard you can hide packages, tidy the layout, undo with Ctrl+Z and export a PNG that carries the key. Several edges between one pair of packages draw as one labelled edge such as `import+reference (3)`.

Python 3 standard library only. No network access when it runs or when you open the dashboard.

```mermaid
flowchart LR
  A[".sysml / .kerml files"] --> B["analyze_deps.py<br/>parse, resolve, Tarjan"]
  B --> C["dependencies.json"]
  C --> D["render.py"]
  D --> E["dependencies.html<br/>graph + DSM"]
  D --> F["dependencies.mmd / .md"]
  D --> G["dependencies.dot"]
```

## Install with your AI agent

Paste this into your coding agent (Claude Code, Codex, Gemini CLI, Copilot CLI or Cursor):

```text
Install sysmlv2-dependency-visualizer v1.0.3 from https://github.com/systems-researcher/sysmlv2-dependency-visualizer.
1. Read README.md and docs/skill-usage.md in that repository first.
2. Check prerequisites: Python 3 is on PATH (use python on Windows, python3 elsewhere).
3. Clone the repository and run: python install.py   (add --agent codex, gemini, copilot, openclaw, or cursor for other hosts)
4. Verify: run python install.py --dry-run and confirm the target path, then run the analyser on any folder with a .sysml file and check that dependencies.html is written.
5. Tell me the licence (MIT) and where the skill was installed.
```

## Prerequisites

- Python 3 (developed on 3.14, CI runs 3.9 and 3.12). On Windows use `python` or `py -3`. On Linux and macOS use `python3`.
- A browser to open the dashboard. Any modern one works, offline.

## Install

```text
git clone https://github.com/systems-researcher/sysmlv2-dependency-visualizer.git
cd sysmlv2-dependency-visualizer
python install.py
```

`install.py` copies the skill to a namespaced folder, `~/.claude/skills/systems-researcher/sysmlv2-dependency-visualizer`, honouring `$CLAUDE_CONFIG_DIR`. Add `--dry-run` to preview. Flat-install fallback: `python install.py --flat` copies to `~/.claude/skills/sysmlv2-dependency-visualizer` for hosts that do not scan nested folders. As a Claude Code plugin: `/plugin marketplace add systems-researcher/sysmlv2-dependency-visualizer`.

## Use with other agents

`python install.py --agent <name>` supports `claude` (default), `openclaw`, `copilot`, `codex`, `gemini` and `cursor`. `--agent all` covers the user-global agents. `--list-agents` shows targets. Paths and limits per agent are in [docs/other-agents.md](docs/other-agents.md).

## Usage

No install is needed to run the script directly. From the repository root:

```text
python scripts/analyze_deps.py <model_dir> --out <output_dir> --open
```

| Flag | Default | Effect |
|---|---|---|
| `--out DIR` | `dependency-output` | Output folder. Must sit outside the model folder. |
| `--level file\|package` | `package` | Granularity of the rendered graphs. |
| `--exclude-stdlib` | off | Drop standard-library nodes from every output. |
| `--format all\|mermaid\|html\|dot` | `all` | Limit the rendered outputs. |
| `--open` | off | Open the dashboard when done. |

Open `<output_dir>/dependencies.html`. Walk-throughs, outputs and recovery steps are in the [usage guide](docs/skill-usage.md).

## Verified

Run on QSysML (35 files, 51 packages, 113 edges, 2 package cycles) with the committed result in `examples/qsysml-output/`, including offline browser evidence. Checks: `python tests/check_parser.py`, `python tests/check_agree_mutations.py`, `python -I -X utf8 scripts/check_stdlib_only.py`, `python scripts/check_outputs_agree.py examples/qsysml-output`, and `python tests/check_dashboard_ui.py` (needs Playwright, skips without it).

## Known limits

A regex lexer reads the files, so this is not a full SysML v2 grammar parser and name resolution is package level only. A package declared in several files (copies of a library, or a package split over files) is treated as one package, so a file-level view shows edges to every copy. Full list in [SKILL.md](SKILL.md).

## Licence

MIT. See [LICENSE](LICENSE). The licence is free for any use. To ask a licensing question or request different terms, use [the licence enquiry page](https://github.com/systems-researcher/sysmlv2-dependency-visualizer/issues/new?title=Licence+enquiry). Third-party notices are in [NOTICE](NOTICE).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md).

## Support

Questions and bugs: [open an issue](https://github.com/systems-researcher/sysmlv2-dependency-visualizer/issues). Security reports: see [SECURITY.md](SECURITY.md). Version history: [CHANGELOG.md](CHANGELOG.md), current version 1.0.3.
