---
name: sysmlv2-dependency-visualizer
description: >
  Visualise dependencies of any SysML v2 model or file set. Scans a
  directory of .sysml and .kerml files and writes JSON, Mermaid, DOT, and a
  single-file offline interactive HTML dashboard (graph plus DSM)
  in one command. Use for "SysML v2 dependencies", "package dependency graph",
  "import cycles". Python 3 stdlib only, everything bundled, zero network
  at run or view time.
---

# SysML v2 dependency visualizer

## When to use

Use when the user needs a dependency map of any SysML v2 (`.sysml` / `.kerml`) model, library, or loose file set (nothing project-specific is assumed): package and file graphs, cycles, unresolved targets, Mermaid and DOT text, and an offline HTML dashboard with graph and DSM views.

## Prerequisites

Python 3 on PATH (developed on 3.14, CI runs 3.9 and 3.12). No packages to install. A folder of `.sysml` or `.kerml` files, and an output folder outside it. Install into an agent with `python install.py` (see `README.md`).

## One command

Everything needed ships in this folder (`scripts/`, `templates/`, `assets/`). Install by copying or cloning the whole folder into a skills root, for example `~/.zcode/skills/sysmlv2-dependency-visualizer`. Paths resolve from the script location, so it runs from any working directory. On Windows use `python` (or `py -3`); on Linux and macOS use `python3`.

```text
python <skill_dir>/scripts/analyze_deps.py <any_sysml_model_dir> --out <output_dir> --open
```

`<any_sysml_model_dir>` holds `.sysml` or `.kerml` files at any depth. `--out` must sit outside it. Then open `<output_dir>/dependencies.html`.

Sample run (QSysML at commit `f8ec12b1`, one verification example only):

```text
python scripts/analyze_deps.py <path_to_qsysml_clone> --out examples/qsysml-output
```

## Flags

| Flag | Default | Effect |
|---|---|---|
| `--out DIR` | `dependency-output` | Output directory for the five generated files. Files are written to a staging directory inside `--out` and then replaced with `os.replace`, so a failed run keeps the previous outputs; stale files of formats not requested are removed after the replace. `--out` must sit outside the scanned tree, compared after canonical normalisation (`\\?\` prefix, `\\localhost\C$` admin share and mixed spellings count as the same path); a run pointing inside exits 2 with no files written. |
| `--level file\|package` | `package` | Node granularity of the rendered graphs, and the default view in the dashboard. JSON always holds both levels. |
| `--exclude-stdlib` | off | Omit `external_stdlib` nodes and incident edges from every output. JSON `nodes`, `edges`, `file_nodes`, `file_edges`, `cycles`, and `dsm_order` hold the filtered graph; `run.exclude_stdlib` is true; `metrics` describes the filtered graph; `metrics.full_graph` records pre-filter node, edge, file-edge, and external-package counts. |
| `--format all\|mermaid\|html\|dot` | `all` | Limit rendered outputs written. Stale rendered files from an earlier wider run are deleted, so `--out` never mixes runs. `dependencies.json` is always written. |
| `--open` | off | Open `dependencies.html` in the default browser after a successful run that produced HTML. URL built with `Path.resolve().as_uri()`. Without the flag no browser launches. |

Exit codes: `0` success (warnings allowed), `2` bad arguments, missing target, `--out` inside the target tree (a drive-root target included), or `--out` naming a file or sitting under one. An unexpected `OSError` (for example an unreachable `--out`) also exits `2` with `error: <message>` and no traceback. A browser that fails to launch under `--open` (exception or `False` return) only warns on stderr and still exits `0`. A target root that cannot be listed exits `2` with `error: target '<dir>' cannot be listed` before `--out` is touched. A subdirectory that cannot be listed is skipped, recorded in `warnings` and `metrics.skipped_directories`, and reported on stderr, with exit `0`. A bad file warns and continues; the warning names the file and `dependencies.json` records it.

## Inputs

A directory tree of `.sysml` and `.kerml` files. Other extensions are ignored. Skipped directories: any name starting with `.` (including `.git`), plus exact names `build`, `dist`, `target`, `out`, `node_modules`, `__pycache__`, `venv`, `.venv` (row `skipdirs` in `tests/check_parser.py`). Directory symlinks are not followed (`followlinks=False`); Windows junctions are walked, and a link that revisits a directory already entered, or is a dangling junction, is skipped with a warning; a dangling symlink is skipped without a warning.

## Outputs (under `--out`)

- `dependencies.json`: full data. `nodes` (id, label, qualified_name, kind `package|external_stdlib|unresolved|unpackaged`, parent, file, files, fan_in, fan_out, in_cycle, scc_id, classification), `edges` (source, target, target_raw as written (the first spelling when edges merge several spellings of one package pair; per-location text is not stored), kind `import|reference|alias`, visibility `private|public|protected|unspecified` or null, wildcard `none|member|recursive`, source_file, target_files, count, locations, classification `external_stdlib|missing_package` or absent, alias_name on alias edges only), `file_nodes`, `file_edges` (source, target, `kinds` array of merged edge kinds, count; renderers join `kinds` with `/` into one `kind` string such as `import/reference`), `metrics` (files_scanned, skipped_directories, packages_found, package_declarations, edges, file_edges, unresolved_targets, external_packages, cycles counts, full_graph), `cycles` (package and file entries with nodes, self_loop, scc_id), `unresolved`, `external_packages`, `aliases` (file, line, name, target, enclosing_package), `dsm_order`, `warnings`, `schema_version`, `tool`, `files` (path, packages, unpackaged), `packages` (qualified_name, name, parent, file, line, library, body), and `run` metadata (target base name only, level, flags, tool version, UTC timestamp). All paths are relative POSIX paths. Load with `json.load`. The `unpackaged` node appears only when an edge has an unpackaged source. `metrics.external_packages` counts detected stdlib heads even under `--exclude-stdlib` (row `e2e: filtered external_packages stays detected count`).
- `dependencies.mmd` / `dependencies.md`: Mermaid graph (one edge line per dependency, `classDef cycle` plus class line, `.md` metric rows equal the selected graph counts and the embedded fenced graph equals the `.mmd`). Names containing `<`, `>`, or `&` render as Mermaid markup; HTML and DOT stay exact.
- `dependencies.dot`: Graphviz `digraph`, nodes grouped in `subgraph cluster_*` blocks with node labels exact, cycle nodes carrying red style, every clustered node inside exactly one cluster block.
- `dependencies.html`: single self-contained file. Tab 1 is a Cytoscape graph (pan, zoom, click for upstream and downstream highlight, text search, external stdlib toggle, flat or grouped layout toggle (grouped by default when the model has nested packages and up to 300 nodes), hide the selected package and restore all, tidy layout, undo with a button or Ctrl+Z for hide, restore, drag and tidy, export the view as a PNG with the key drawn under the graph, red cycle edges only inside one shared SCC, a key that shows every edge style including the dashed cycle reference and the merged import+reference edge). Several edges between one ordered pair of packages draw as one labelled edge such as `import+reference (3)`. Tab 2 is a DSM grid where each row (dependent) depends on its column (dependency); suppliers sort first so normal dependencies sit below the diagonal and above-diagonal marks are feedback inside one cycle; hover tooltips name source, target, and kind. A shared level selector drives both tabs, and hidden packages leave both tabs and the title block counts. Works from `file://` with zero network requests.

## Checks

```text
python tests/check_parser.py
python tests/check_agree_mutations.py
python -I -X utf8 scripts/check_stdlib_only.py
python scripts/check_outputs_agree.py examples/qsysml-output
python tests/check_dashboard_ui.py
```

## Troubleshooting

- `python3` fails on this Windows box (Store stub): use `python` or `py -3`.
- Encoding warnings in JSON `warnings`: the file had undecodable bytes, replaced and parsing continued.
- Ambiguous package names warn (`ambiguous package name 'X': declared in files <f1>, <f2> (<q1>, <q2>); treated as unresolved`) and classify as `missing_package` (rows `ambiguous`, `ambiguous2`).
- `filter package [...]` imports: recorded with a per-file warning; the filter itself is not evaluated; the filter may span lines.
- Import forms: `private` / `public` / `protected`, `import all`, `A::*::**` (recorded as a recursive import of `A`), and imports that end in a body `{ ... }` (recorded like the plain form; the body adds no edges). An `import` keyword the parser cannot match gives a `warnings` entry naming file and line and no import edge (the same text can still add a reference edge). `import'A'::*;` with no space before a quoted name is not matched and gives no warning. Mermaid renderers cap diagram size (mmdc defaults stop near 500 edges), so a very large tree needs the HTML or DOT output.
- `expose` is not an import; a qualified name inside it still yields a `reference` edge, including `expose X::*` and `expose X::**`.
- Alias substitution applies to qualified references and one hop on imports and alias targets (`F::S` via `alias F Q::R`; `import F::*` resolves `pkg:Q::R` keeping raw `F::*`; `alias G F` merges into the same edge); `target_raw` keeps the text as written. Bare alias uses without `::` stay out of scope. Alias chains resolve one hop.
- Unique simple names resolve: a single-segment head matching exactly one declared qualified name resolves there (`physicalLayerDefinitions` to `QuantumComputing::physicalLayerDefinitions`). The stdlib allowlist is checked before unqualified nested-name match: a use whose head names a stdlib package resolves `ext:` even when a nested declaration ends in that head.
- Grouped (compound) layout is approximate: dagre ranks edges through a compound parent's first leaf child. Flat is the default; grouped applies to the package level only.
- Graphviz `dot` is not required; DOT output is checked by header, cluster inspection, and a brace-balance and closing-brace invariant.
- Parser limits: package-level matching only, no full name resolution. Dotted feature chains (`a.b`) are not matched as a whole (see Known parser limits for the tail). Internal package-to-self `reference` edges drop; explicit self `import` or `alias` stays so Tarjan records self-loops. A qualified name declared in several files is one package: it resolves to one node, keeps a file edge to every declaring file, and warns once (`package 'X' is declared in N files (...); treated as one package`). Only a simple name shared by different qualified names (`A::Util` and `B::Util`) stays ambiguous and unresolved.

## Known parser limits

The tool is a regex lexer over comment-blanked text. It is not a full SysML v2 grammar parser. These forms are not modelled and give no warning, except the scan and path items at the end of this list:

- Heads declared with `feature`, `class`, `step`, `behavior`, `end`, `function` or `message` count as `missing_package`, not `feature_head` (F-76).
- A dotted chain `a.b::C` matches its tail `b::C` as a standalone reference (F-82).
- A quoted name that spans lines drops its package, and its imports move to `<unpackaged>` (F-82).
- `package <S> { }` and `namespace` bodies are not recorded (F-82).
- A quoted name holding `::` gets a false parent package (F-82).
- An import whose target is a same-file feature is listed under `unresolved` as `feature_head` with no kind, visibility or wildcard (F-77).
- Scan and path behaviours (an unreadable file warns in JSON only, a failed narrow rerun can delete stale outputs, the junction loop guard can blame the real directory, `--out` reached through an in-tree junction is not refused).
