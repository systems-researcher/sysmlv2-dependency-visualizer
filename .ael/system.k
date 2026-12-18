import ael
import ael.impl
import ael.ref

# Intent

ael.Requirement("offline_dependency_graph") {
    title = "Offline SysML v2 dependency graph"
    statement = "Scanning a folder of .sysml and .kerml files produces dependencies.json, Mermaid, DOT, and a self-contained HTML dashboard with graph, DSM, and cycle report without network access."
}

ael.Requirement("multi_host_install") {
    title = "Multi-host skill installation"
    statement = "One Python script installs the skill payload and host-specific metadata for claude, openclaw, copilot, codex, gemini, and cursor."
}

ael.Requirement("consistent_outputs") {
    title = "Cross-output agreement"
    statement = "Rendered HTML, Mermaid, DOT, and Markdown outputs agree with dependencies.json on nodes, edges, metrics, and cycles."
}

ael.Constraint("stdlib_only") {
    title = "Python standard library only"
    category = "platform"
    statement = "Shipped Python scripts and checks import only Python standard library modules plus local analyze_deps and render."
    scope = [ref.component("analyzer"), ref.component("renderer"), ref.component("installer"), ref.component("tooling")]
}

ael.Constraint("output_outside_target") {
    title = "Output directory outside model folder"
    category = "policy"
    statement = "The analyzer refuses to write generated outputs inside the scanned model directory or overwrite an existing file."
    scope = [ref.component("analyzer")]
}

ael.Invariant("edge_endpoint_closure") {
    title = "Edge endpoint closure"
    statement = "Every rendered edge references a source and target node present in the selected node set."
    scope = [ref.component("renderer")]
}

# Architecture

ael.Component("analyzer") {
    title = "SysML v2 dependency analyzer"
    statement = "Parses .sysml and .kerml files with a regex lexer, resolves package and file imports, computes Tarjan SCC cycles and DSM ordering, and writes dependencies.json."
    uses = [ael.Use(ref.component("renderer")) {purpose = "Renders JSON graph into HTML, Mermaid, Markdown, and DOT outputs."}]
}

ael.Component("renderer") {
    title = "Multi-format renderer"
    statement = "Selects package or file graph slices, asserts endpoint closure, and emits offline HTML (with dashboard template and vendored JS), Mermaid, and Graphviz DOT."
    forbids = [ael.Forbid(ref.component("analyzer")) {per = [ref.decision("split_analyzer_and_renderer")]}]
}

ael.Component("installer") {
    title = "Skill installer"
    statement = "Reads RELEASE-INFO.txt and SKILL.md frontmatter and installs the skill payload to target agent hosts."
    forbids = [
        ael.Forbid(ref.component("analyzer")) {reason = "Installer copies payload files without invoking the analyzer."}
        ael.Forbid(ref.component("renderer")) {reason = "Installer copies payload files without invoking the renderer."}
    ]
}

ael.Component("tooling") {
    title = "Release, index, and hygiene checks"
    statement = "Maintains generated SKILLS.md index, file copyright headers, stdlib-only check, output-agreement check, and release gate."
}

# Behavior

ael.Operation(ref.component("analyzer"), "run") {
    title = "Run full analysis pipeline"
    statement = "Validates output path, scans model files, aggregates package/file graphs and cycles, writes dependencies.json, and calls renderer."
    satisfies = [ref.requirement("offline_dependency_graph")]
    calls = [ref.component("renderer").operation("select_graph")]
}

ael.Operation(ref.component("renderer"), "select_graph") {
    title = "Select graph slice"
    statement = "Returns (nodes, edges, cycle_ids) for package or file level with optional stdlib filtering and asserts edge endpoint closure."
    satisfies = [ref.requirement("consistent_outputs")]
    preserves = [ref.invariant("edge_endpoint_closure")]
}

ael.Operation(ref.component("installer"), "plan") {
    title = "Plan host installation"
    statement = "Computes the destination directory and host transform note for one agent target."
    satisfies = [ref.requirement("multi_host_install")]
}

# Reasoning

ael.Decision("stdlib_only_runtime") {
    title = "Zero external Python dependencies"
    statement = "Implement analyzer, renderer, installer, and checks using Python standard library modules only."
    rationale = "Users run the skill offline across Python 3.9+ on Windows, macOS, and Linux without pip installs or network access."
    governs = [ref.component("analyzer"), ref.component("renderer"), ref.component("installer"), ref.component("tooling")]
    motivated_by = [ref.constraint("stdlib_only"), ref.requirement("offline_dependency_graph")]
}

ael.Decision("split_analyzer_and_renderer") {
    title = "Keep renderer independent of analyzer"
    statement = "scripts/render.py consumes the dependencies.json dictionary without importing analyze_deps.py."
    rationale = "Separating parsing from output formatting lets output-agreement checks and future renderers reuse the same JSON schema without circular imports."
    governs = [ref.component("analyzer"), ref.component("renderer")]
    motivated_by = [ref.requirement("consistent_outputs")]
}

ael.Assumption("regex_lexer_sufficient") {
    title = "Regex lexer covers practical SysML v2 models"
    statement = "Package-level dependency analysis does not require a full SysML v2 grammar parser."
    if_broken = "Nested, macro-like, or grammar-ambiguous declarations will miss edges or emit false cycles."
}

# Bindings

impl.Bind(ref.component("analyzer")) {
    owns = [impl.glob("scripts/analyze_deps.py")]
    verified_by = [impl.file("tests/check_parser.py")]
}

impl.Bind(ref.component("renderer")) {
    owns = [impl.glob("scripts/render.py")]
    verified_by = [impl.file("tests/check_agree_mutations.py")]
}

impl.Bind(ref.component("installer")) {
    owns = [impl.glob("install.py")]
    verified_by = [impl.file("tests/check_install.py")]
}

impl.Bind(ref.component("tooling")) {
    owns = [
        impl.glob("scripts/add_headers.py")
        impl.glob("scripts/check_outputs_agree.py")
        impl.glob("scripts/check_release.py")
        impl.glob("scripts/check_stdlib_only.py")
        impl.glob("scripts/check_versions.py")
        impl.glob("scripts/gen_skills_index.py")
    ]
}

impl.Bind(ref.component("analyzer").operation("run")) {
    code = [impl.symbol("run", file="scripts/analyze_deps.py")]
    verified_by = [impl.file("tests/check_parser.py")]
}

impl.Bind(ref.component("renderer").operation("select_graph")) {
    code = [impl.symbol("select_graph", file="scripts/render.py")]
    verified_by = [impl.file("tests/check_agree_mutations.py")]
}

impl.Bind(ref.constraint("stdlib_only")) {
    verified_by = [impl.file("scripts/check_stdlib_only.py")]
}

impl.Bind(ref.invariant("edge_endpoint_closure")) {
    verified_by = [impl.file("tests/check_parser.py"), impl.file("tests/check_agree_mutations.py")]
}

impl.Bind(ref.component("installer").operation("plan")) {
    code = [impl.symbol("plan", file="install.py")]
    verified_by = [impl.file("tests/check_install.py")]
}
