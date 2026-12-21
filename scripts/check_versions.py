# Copyright (c) 2026 Systems Researcher. See LICENSE.
# SPDX-License-Identifier: MIT
"""Check release version consistency across manifests, docs, and code.

Standard library only. Run from repo root:

    python scripts/check_versions.py
"""

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def expected_version():
    text = (ROOT / "RELEASE-INFO.txt").read_text(encoding="utf-8")
    m = re.search(r"^Version:\s*(\S+)\s*$", text, re.M)
    if not m:
        raise SystemExit("RELEASE-INFO.txt missing Version:")
    return m.group(1)


def main():
    v = expected_version()
    fails = []

    def expect_regex(rel, pattern, label):
        path = ROOT / rel
        text = path.read_text(encoding="utf-8")
        hits = re.findall(pattern, text, re.M)
        if not hits:
            fails.append(f"{rel}: missing {label}")
            return
        for got in hits:
            if got != v:
                fails.append(f"{rel}: {label} is {got}, expected {v}")

    def expect_json(rel, key):
        data = json.loads((ROOT / rel).read_text(encoding="utf-8"))
        got = data.get(key)
        if got != v:
            fails.append(f"{rel}: {key} is {got!r}, expected {v!r}")

    # Manifests and structured sources
    expect_json(".claude-plugin/plugin.json", "version")
    expect_json("gemini-extension.json", "version")
    expect_regex("CITATION.cff", r"^version:\s*(\S+)\s*$", "version")
    expect_regex("RELEASE-INFO.txt", r"^Tag:\s*v(\S+)\s*$", "Tag")
    expect_regex("scripts/analyze_deps.py", r'^TOOL_VERSION\s*=\s*"([^"]+)"', "TOOL_VERSION")
    expect_regex("docs/index.html", r'"softwareVersion"\s*:\s*"([^"]+)"', "softwareVersion")

    # Changelog top entry
    cl = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    m_cl = re.search(r"^## \[([^\]]+)\]", cl, re.M)
    if not m_cl or m_cl.group(1) != v:
        got = m_cl.group(1) if m_cl else "missing"
        fails.append(f"CHANGELOG.md: top entry is {got}, expected {v}")

    # README version strings (badge, install prompt, support line)
    expect_regex("README.md", r"version-(\d+\.\d+\.\d+)-informational", "badge version")
    expect_regex("README.md", r"Install sysmlv2-dependency-visualizer v(\d+\.\d+\.\d+)", "install version")
    expect_regex("README.md", r"current version (\d+\.\d+\.\d+)", "support line version")

    if fails:
        print("version check FAILED:")
        for f in fails:
            print("  - " + f)
        return 1
    print(f"versions ok: {v} across 8 files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
