#!/usr/bin/env bash
# Copyright (c) 2026 Systems Researcher. See LICENSE.
# SPDX-License-Identifier: MIT
# Idempotent platform configuration (RR-B-21/23) via the gh CLI. The standard
# requires platform state to be applied by a checked-in script, not clicked.
set -euo pipefail

OWNER="systems-researcher"
REPO="sysmlv2-dependency-visualizer"
DESCRIPTION="Offline SysML v2 dependency analyser and visualiser agent skill for Claude Code, Codex, Gemini CLI, Copilot CLI and Cursor. One command writes a package graph, dependency matrix and cycle report."
# EDIT: set once Pages exists (RR-B-20); leave empty to skip
HOMEPAGE="https://systems-researcher.github.io/sysmlv2-dependency-visualizer/"
# EDIT: >=6 topics — product class + platform(s) + 2-4 domain tags (RR-B-21)
TOPICS=(agent-skill claude-code openai-codex gemini-cli github-copilot cursor openclaw sysml sysml-v2 dependency-analysis mbse)
# EDIT: the CI check name required before merge (RR-B-23)
CI_CHECK="gate"
BRANCH="$(gh api "repos/$OWNER/$REPO" --jq .default_branch)"

gh repo edit "$OWNER/$REPO" --description "$DESCRIPTION"
[ -n "$HOMEPAGE" ] && gh repo edit "$OWNER/$REPO" --homepage "$HOMEPAGE"
for t in "${TOPICS[@]}"; do gh repo edit "$OWNER/$REPO" --add-topic "$t"; done

# Branch protection: PR + green CI, no force-push/deletion; solo-maintainer
# shape (enforce_admins off, 0 required approvals) per RR-B-23.
gh api -X PUT "repos/$OWNER/$REPO/branches/$BRANCH/protection" \
  --input - <<JSON
{
  "required_status_checks": {"strict": true, "contexts": ["$CI_CHECK"]},
  "enforce_admins": false,
  "required_pull_request_reviews": {"required_approving_review_count": 0},
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false
}
JSON

echo "verify:"
gh repo view "$OWNER/$REPO" --json description,homepageUrl,repositoryTopics
gh api "repos/$OWNER/$REPO/branches/$BRANCH/protection" --jq \
  '{checks: .required_status_checks.contexts, force: .allow_force_pushes.enabled, del: .allow_deletions.enabled}'
