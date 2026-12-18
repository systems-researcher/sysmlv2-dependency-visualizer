[package]
name = "sysmlv2_dependency_visualizer"
edition = "v0.13.3"
version = "0.1.0"

[dependencies]
ael = { path = ".gen/ael" }
packs = { path = ".gen/packs" }

[ael]
# Repository-relative globs excluded from source indexing.
ignore = ["assets/*.min.js", "examples/**", "docs/assets/**", "tests/fixtures/**"]
