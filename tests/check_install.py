# Copyright (c) 2026 Systems Researcher. See LICENSE.
# SPDX-License-Identifier: MIT
"""Self-check for install.py host planning, dry-run, and transforms.

Standard library only. Run from repo root:

    python tests/check_install.py
"""

import json
import os
import pathlib
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import install as inst

NF = 0


def check(cond, label):
    global NF
    if cond:
        print("ok: " + label)
    else:
        NF += 1
        print("FAIL: " + label)


def main():
    ns = "systems-researcher"
    with tempfile.TemporaryDirectory() as tmp:
        fake_home = pathlib.Path(tmp) / "home"
        fake_cwd = pathlib.Path(tmp) / "project"
        fake_home.mkdir()
        fake_cwd.mkdir()

        orig_home = inst.HOME
        orig_env = os.environ.pop("CLAUDE_CONFIG_DIR", None)
        orig_cwd = pathlib.Path.cwd()
        try:
            inst.HOME = fake_home
            os.chdir(fake_cwd)

            # Namespaced native plans
            for ag in ("claude", "openclaw", "copilot", "codex"):
                dest, note = inst.plan(ag, ns, flat=False)
                check(ns in dest.parts and dest.name == inst.SKILL,
                      f"plan {ag} namespaced: {dest}")
                check("native" in note, f"plan {ag} note")

            # Flat native plans
            dest_flat, _ = inst.plan("claude", ns, flat=True)
            check(ns not in dest_flat.parts and dest_flat.name == inst.SKILL,
                  "plan claude flat omits namespace")

            # CLAUDE_CONFIG_DIR override
            custom_cc = fake_home / "custom-claude"
            os.environ["CLAUDE_CONFIG_DIR"] = str(custom_cc)
            dest_cc, _ = inst.plan("claude", ns, flat=False)
            check(str(dest_cc).startswith(str(custom_cc)),
                  "plan claude honors CLAUDE_CONFIG_DIR")
            os.environ.pop("CLAUDE_CONFIG_DIR", None)

            # Transform plans
            dest_gem, note_gem = inst.plan("gemini", ns, flat=False)
            check(dest_gem.name == f"{ns}-{inst.SKILL}" and "Gemini" in note_gem,
                  "plan gemini extension path")
            dest_cur, note_cur = inst.plan("cursor", ns, flat=False)
            check(dest_cur == fake_cwd / ".cursor" / inst.SKILL and "Cursor" in note_cur,
                  "plan cursor project-local path")

            # Dry-run writes nothing
            inst.install("claude", ns, flat=False, dry=True)
            inst.install("gemini", ns, flat=False, dry=True)
            inst.install("cursor", ns, flat=False, dry=True)
            check(not any(fake_home.iterdir()), "dry-run writes nothing to HOME")
            check(not any(fake_cwd.iterdir()), "dry-run writes nothing to cwd")

            # Native install copies payload including SKILL.md
            inst.install("codex", ns, flat=False, dry=False)
            codex_dest, _ = inst.plan("codex", ns, flat=False)
            check((codex_dest / "SKILL.md").is_file()
                  and (codex_dest / "scripts" / "analyze_deps.py").is_file(),
                  "native install copies SKILL.md and scripts")

            # Gemini transform writes GEMINI.md and matching version
            inst.install("gemini", ns, flat=False, dry=False)
            gem_meta = json.loads((dest_gem / "gemini-extension.json").read_text(encoding="utf-8"))
            check((dest_gem / "GEMINI.md").is_file()
                  and not (dest_gem / "SKILL.md").exists(),
                  "gemini transform replaces SKILL.md with GEMINI.md")
            check(gem_meta["version"] == inst.version(),
                  "gemini extension version matches RELEASE-INFO.txt")

            # Cursor transform writes rules/*.mdc
            inst.install("cursor", ns, flat=False, dry=False)
            mdc = fake_cwd / ".cursor" / "rules" / f"{inst.SKILL}.mdc"
            check(mdc.is_file() and not (dest_cur / "SKILL.md").exists(),
                  "cursor transform writes .mdc rule and skips SKILL.md")

            # CLI exit codes
            check(inst.main(["--list-agents"]) == 0, "main --list-agents exits 0")
            check(inst.main(["--agent", "unknown-host"]) == 2, "main unknown agent exits 2")
        finally:
            os.chdir(orig_cwd)
            inst.HOME = orig_home
            if orig_env is not None:
                os.environ["CLAUDE_CONFIG_DIR"] = orig_env

    print(f"install-check: {NF} failed")
    return 1 if NF else 0


if __name__ == "__main__":
    sys.exit(main())
