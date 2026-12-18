# Copyright (c) 2026 Systems Researcher. See LICENSE.
# SPDX-License-Identifier: MIT
"""Release gate (RR-B-15): required files, forbidden paths, forbidden
content, headers present. Exits non-zero on any failure.

EDIT the REQUIRED list for the product's profile (the M-profile extras are
included below; delete them for a Base-only repo)."""
import hashlib
import pathlib
import re
import subprocess
import sys

fails: list[str] = []

REQUIRED = [
    # Base (RR-B)
    "LICENSE", "COPYRIGHT", "NOTICE", "README.md", "CHANGELOG.md",
    "RELEASE-INFO.txt", "CITATION.cff", "SECURITY.md", ".gitignore",
    "docs/DISTRIBUTION.md", "docs/index.html", "docs/.nojekyll",
    # Skills-pack profile (RR-S)
    "CONTRIBUTING.md", "CODE_OF_CONDUCT.md", "gemini-extension.json",
    "SKILL.md", "SKILLS.md", "install.py", "install.sh", "install.ps1",
    "docs/skill-usage.md", "docs/other-agents.md",
    ".claude-plugin/marketplace.json", ".claude-plugin/plugin.json",
    ".github/workflows/validate.yml", ".github/ISSUE_TEMPLATE/bug_report.yml",
]
for f in REQUIRED:
    if not pathlib.Path(f).is_file():
        fails.append(f"required file missing: {f}")

# forbidden paths: judge the TRACKED tree (local gitignored dirs are fine)
tracked = subprocess.run(["git", "ls-files"], capture_output=True, text=True,
                         check=True).stdout.splitlines()
FORBIDDEN_PATH_PARTS = ["__pycache__", ".venv", ".worktrees", ".pytest_cache",
                        ".ruff_cache", ".bak"]
for f in tracked:
    if any(part in f for part in FORBIDDEN_PATH_PARTS):
        fails.append(f"forbidden tracked path: {f}")

# RR-B-35 decision: .zcode/ and .superpowers/ never tracked, gitignored.
# RR-B-37 escape guard: internal artifacts stay out of origin/main. Extend these
# from the repo's recorded RR-B-35 keep/drop decisions; for a tree kept as
# history-only, freeze it:  git ls-files <prefix> | (hash the sorted list)  and
# record the sha256 in FROZEN_TREES.
NEVER_TRACK = (".zcode/", ".superpowers/")  # fail if tracked under these
IGNORE_RULES: tuple[str, ...] = ()          # .gitignore rules that must stay
FROZEN_TREES: dict[str, str] = {}           # prefix -> baseline sha256 of sorted ls-files
for f in tracked:
    if f.startswith(NEVER_TRACK):
        fails.append(f"internal artifact tracked (RR-B-37): {f}")
_gi = pathlib.Path(".gitignore")
_gi_text = _gi.read_text(encoding="utf-8") if _gi.is_file() else ""
for rule in NEVER_TRACK + IGNORE_RULES:
    if rule not in _gi_text:
        fails.append(f".gitignore lost the RR-B-37 rule: {rule}")
for prefix, baseline in FROZEN_TREES.items():
    files = sorted(f for f in tracked if f.startswith(prefix))
    if hashlib.sha256("\n".join(files).encode()).hexdigest() != baseline:
        fails.append(
            f"{prefix} tracked set changed (RR-B-37): {len(files)} files vs "
            "frozen baseline; if deliberate, update FROZEN_TREES"
        )

FORBIDDEN_CONTENT = [re.compile(r"BEGIN [A-Z ]*PRIVATE KEY"),
                     re.compile(r"CONFIDENTIAL\s+[-—]\s+Not for external distribution")]
SCAN_GLOBS = ["src/**/*.py", "tests/**/*.py", "docs/**/*.md", "docs/**/*.html",
              "*.md", "*.txt", "*.cff", "*.json", "*.yaml"]
for g in SCAN_GLOBS:
    for path in pathlib.Path(".").glob(g):
        text = path.read_text(encoding="utf-8", errors="ignore")
        for rx in FORBIDDEN_CONTENT:
            if rx.search(text):
                fails.append(f"forbidden content in {path}: {rx.pattern}")

HEADER_SENTINEL = "Copyright (c) 2026 Systems Researcher"
SCAN_GLOBS.append("scripts/*.py")
for g in ["*.py", "src/**/*.py", "tests/**/*.py", "scripts/*.py"]:
    for path in pathlib.Path(".").glob(g):
        if HEADER_SENTINEL not in path.read_text(encoding="utf-8", errors="ignore")[:300]:
            fails.append(f"header missing: {path}")

# Version fan-out consistency across RELEASE-INFO.txt, manifests, README, docs, and code
ver_proc = subprocess.run([sys.executable, "scripts/check_versions.py"],
                          capture_output=True, text=True)
if ver_proc.returncode != 0:
    fails.append((ver_proc.stdout + ver_proc.stderr).strip())

if fails:
    print("RELEASE GATE FAILED:")
    for f in fails:
        print(f"  - {f}")
    sys.exit(1)
print("release gate: PASS")
