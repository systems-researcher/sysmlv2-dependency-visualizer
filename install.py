# Copyright (c) 2026 Systems Researcher. See LICENSE.
# SPDX-License-Identifier: MIT
"""Install the sysmlv2-dependency-visualizer skill for an agent host (RR-S-02, RR-S-03, RR-S-15).

    python install.py [--agent claude|openclaw|copilot|codex|gemini|cursor|all]
                      [--ns NAME] [--flat] [--dry-run] [--list-agents]
"""
import argparse
import json
import os
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent
SKILL = "sysmlv2-dependency-visualizer"
PAYLOAD = ["SKILL.md", "LICENSE", "scripts/analyze_deps.py", "scripts/render.py", "templates", "assets"]
HOME = pathlib.Path.home()
NATIVE = {
    "claude": lambda: pathlib.Path(os.environ.get("CLAUDE_CONFIG_DIR", HOME / ".claude")) / "skills",
    "openclaw": lambda: HOME / ".openclaw" / "skills",
    "copilot": lambda: HOME / ".copilot" / "skills",
    "codex": lambda: HOME / ".agents" / "skills",
}
TRANSFORM = ["gemini", "cursor"]
USER_GLOBAL = list(NATIVE) + ["gemini"]


def version():
    for line in (ROOT / "RELEASE-INFO.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("Version:"):
            return line.split(":", 1)[1].strip()
    return "0.0.0"


def body_and_meta():
    text = (ROOT / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    _, fm, body = text.split("---\n", 2)
    desc = " ".join(x.strip() for x in fm.split("description:", 1)[1].lstrip(" >\n").splitlines())
    return desc.strip(), body.lstrip("\n")


def copy_payload(dest, skip=()):
    if dest.exists():
        shutil.rmtree(dest)
    for rel in PAYLOAD:
        if rel in skip:
            continue
        src, dst = ROOT / rel, dest / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(src, dst)


def plan(agent, ns, flat):
    """Return (target_dir, format_note) for one agent."""
    if agent in NATIVE:
        base = NATIVE[agent]()
        return (base / SKILL if flat else base / ns / SKILL), "native SKILL.md folder"
    if agent == "gemini":
        return HOME / ".gemini" / "extensions" / ("%s-%s" % (ns, SKILL)), "Gemini extension (transform)"
    return pathlib.Path.cwd() / ".cursor" / SKILL, "Cursor rule (transform), project-local"


def install(agent, ns, flat, dry):
    dest, note = plan(agent, ns, flat)
    print("%-8s -> %s  [%s]" % (agent, dest, note))
    if dry:
        return
    desc, body = body_and_meta()
    if agent in NATIVE:
        copy_payload(dest)
    elif agent == "gemini":
        copy_payload(dest, skip=("SKILL.md",))
        (dest / "GEMINI.md").write_text(
            "Skill files live beside this file. Run scripts from this directory.\n\n" + body, encoding="utf-8")
        (dest / "gemini-extension.json").write_text(json.dumps(
            {"name": "%s-%s" % (ns, SKILL), "version": version(), "description": desc,
             "contextFileName": "GEMINI.md"}, indent=2) + "\n", encoding="utf-8")
    else:
        copy_payload(dest, skip=("SKILL.md",))
        rules = dest.parent / "rules"
        rules.mkdir(parents=True, exist_ok=True)
        (rules / (SKILL + ".mdc")).write_text(
            "---\ndescription: %s\nalwaysApply: false\n---\nSkill directory: .cursor/%s\n\n%s" % (desc, SKILL, body),
            encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--agent", default="claude", help="claude (default), openclaw, copilot, codex, gemini, cursor, or all")
    ap.add_argument("--ns", default="systems-researcher", help="namespace folder (default systems-researcher)")
    ap.add_argument("--flat", action="store_true", help="skip the namespace folder on native agents")
    ap.add_argument("--dry-run", action="store_true", help="show targets, write nothing")
    ap.add_argument("--list-agents", action="store_true")
    a = ap.parse_args(argv)
    if a.list_agents:
        for ag in list(NATIVE) + TRANSFORM:
            print("%-8s %s" % (ag, plan(ag, a.ns, a.flat)[1]))
        return 0
    if a.agent != "all" and a.agent not in list(NATIVE) + TRANSFORM:
        print("error: unknown agent %r (see --list-agents)" % a.agent, file=sys.stderr)
        return 2
    for ag in (USER_GLOBAL if a.agent == "all" else [a.agent]):
        install(ag, a.ns, a.flat, a.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
