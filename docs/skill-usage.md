<!-- Copyright (c) 2026 Systems Researcher. See LICENSE. -->

# Using the SysML v2 dependency visualizer

## Prerequisites

Python 3 (developed on 3.14, CI runs 3.9 and 3.12). Nothing else to install. The skill needs a folder of `.sysml` or `.kerml` files and a folder to write results to.

## Invoke it

Ask your agent in plain language, for example: "Map the dependencies in `C:/models/vehicle` and tell me about cycles." The agent loads the skill and runs the one command below. Or run it yourself:

```text
python <skill_dir>/scripts/analyze_deps.py <model_dir> --out <output_dir> --open
```

`<skill_dir>` is the install folder from `python install.py --dry-run`, or the repository root. Paths resolve from the script location, so the working directory does not matter.

```mermaid
flowchart TD
  A[Choose model folder] --> B[Run analyze_deps.py]
  B --> C{Exit code}
  C -->|0| D[Open dependencies.html]
  C -->|2| E[Fix target or --out, rerun]
  D --> F[Read cycles and unresolved targets]
```

## Workflow: find cycles in a model

1. Run the command above on the model folder.
2. Read the last line it prints (files, packages, edges). Open `dependencies.html`.
3. In the Graph tab, cycle members have red borders and red edges. Click one to highlight what it depends on and what depends on it.
4. In the DSM tab, red cells above the diagonal are feedback inside a cycle. Hover a cell to see source, target and kind.
5. For the exact membership, read `cycles` in `dependencies.json`.

## Workflow: share a dependency diagram

1. Run with `--format mermaid` to write `dependencies.md` with a metrics table and a fenced Mermaid graph.
2. Paste it into a README or wiki that renders Mermaid. Very large models (over about 500 edges) overflow Mermaid renderers, so use `--format dot` and Graphviz instead.

## Workflow: focus on your own packages

1. Add `--exclude-stdlib` to remove standard-library nodes from every output.
2. Add `--level file` to see file-to-file dependencies instead of package-to-package.
3. In the dashboard, the Graph tab nests packages under their parents by default for smaller models (untick "grouped" for a flat view).
4. Click a package you do not need, then "Hide selected". "Restore hidden" brings them all back. Hidden packages also leave the matrix and the counts.
5. "Tidy layout" re-runs the layout after you drag nodes. "Undo" (or Ctrl+Z) steps back through hide, restore, drag and tidy. "Export PNG" saves the current graph as an image with the key underneath.

## Outputs

| File | Holds |
|---|---|
| `dependencies.json` | Nodes, edges, cycles, unresolved targets, metrics, warnings. |
| `dependencies.html` | Offline dashboard, graph and matrix. |
| `dependencies.mmd`, `dependencies.md` | Mermaid graph and a metrics table. |
| `dependencies.dot` | Graphviz digraph with clusters. |

## Failure and recovery

| Symptom | Cause and fix |
|---|---|
| Exit code 2, `--out` inside the target | Choose an output folder outside the model folder. |
| Exit code 2, target cannot be listed | Check the path and permissions. |
| Warnings about a directory | A subfolder could not be read. It is skipped and listed under `warnings` in the JSON. |
| `python3` opens the Microsoft Store on Windows | Use `python` or `py -3`. |
| Many `unresolved` targets | The model imports packages that are not in the folder, or its package name is declared under two different parents. See the known limits in `SKILL.md`. |

Defects and ideas go to the [issue tracker](https://github.com/systems-researcher/sysmlv2-dependency-visualizer/issues).
