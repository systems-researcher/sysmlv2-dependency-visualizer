# Copyright (c) 2026 Systems Researcher. See LICENSE.
# SPDX-License-Identifier: MIT
"""Fail if shipped code imports anything outside the stdlib. Stdlib only."""

import ast
import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGETS = sorted(glob.glob(os.path.join(ROOT, "scripts", "*.py"))
                 + glob.glob(os.path.join(ROOT, "tests", "*.py")))


def main():
    # ponytail: sys.stdlib_module_names is 3.10+; on 3.9 skip, the 3.12 CI job runs this check.
    if not hasattr(sys, "stdlib_module_names"):
        print("skipped: needs Python 3.10+")
        return 0
    allowed = set(sys.stdlib_module_names) | {"render", "analyze_deps", "install"}
    bad = []
    for path in TARGETS:
        # ponytail: the optional browser test may import playwright and Pillow (it skips those legs when absent); runtime scripts may not.
        extra = {"playwright", "PIL"} if os.path.basename(path) == "check_dashboard_ui.py" else set()
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.name.split(".")[0] not in allowed | extra:
                        bad.append("%s: %s" % (path, a.name))
            elif isinstance(node, ast.ImportFrom):
                if node.module and node.module.split(".")[0] not in allowed | extra:
                    bad.append("%s: %s" % (path, node.module))
    if bad:
        for b in bad:
            print("non-stdlib import: " + b)
        return 1
    print("stdlib-only ok: %d files" % len(TARGETS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
