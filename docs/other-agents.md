<!-- Copyright (c) 2026 Systems Researcher. See LICENSE. -->

# Use with other agents

`python install.py --agent <name>` installs the same skill for each host. `--agent all` installs every user-global agent (Cursor is project-local and is left out). `--dry-run` shows the target without writing.

| Agent | `--agent` | Target and format |
|---|---|---|
| Claude Code | `claude` (default) | `~/.claude/skills/systems-researcher/sysmlv2-dependency-visualizer/SKILL.md`, native. Honours `$CLAUDE_CONFIG_DIR`. |
| OpenClaw | `openclaw` | `~/.openclaw/skills/systems-researcher/...`, native. |
| GitHub Copilot CLI | `copilot` | `~/.copilot/skills/systems-researcher/...`, native. |
| OpenAI Codex CLI | `codex` | `~/.agents/skills/systems-researcher/...`, native `SKILL.md` folder. |
| Gemini CLI | `gemini` | `~/.gemini/extensions/systems-researcher-sysmlv2-dependency-visualizer/` with `gemini-extension.json` and `GEMINI.md` built from `SKILL.md`. |
| Cursor | `cursor` | `./.cursor/rules/sysmlv2-dependency-visualizer.mdc` in the current project, with the tool bundle in `./.cursor/sysmlv2-dependency-visualizer/`. |

Limits: the Gemini and Cursor targets are generated transforms, so rerun `install.py` after an update. Cursor rules apply to the project you run the installer in. Use `--flat` to drop the `systems-researcher` namespace folder on the native agents, and `--ns NAME` to choose another namespace.
