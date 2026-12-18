# Copyright (c) 2026 Systems Researcher. See LICENSE.
# SPDX-License-Identifier: MIT
"""Mutation tests: killing an output detail must fail the agreement check.

Builds fixture outputs once, copies to tempdirs with one corruption each,
runs check_outputs_agree.py as subprocess. Each mutation must fail with
its own expected message (a failure for another reason counts as bad).
Exit 1 if any mutation passes, fails for the wrong reason, or the
unmutated control fails. Standard library only.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECK = os.path.join(REPO, "scripts", "check_outputs_agree.py")
FIX = os.path.join(REPO, "tests", "fixtures")

CASES = []

def case(name, msg=None):
    def deco(fn):
        CASES.append((name, msg, fn))
        return fn
    return deco

def rd(d, name):
    with open(os.path.join(d, name), encoding="utf-8", newline="") as fh:
        return fh.read()

def wr(d, name, text):
    with open(os.path.join(d, name), "w", encoding="utf-8",
              newline="") as fh:
        fh.write(text)

def html_payload(d, fn):
    """Decode the embedded payload, let fn corrupt it, write it back."""
    s = rd(d, "dependencies.html")
    k = "var DATA = "
    i = s.find(k) + len(k)
    pay, end = json.JSONDecoder().raw_decode(s[i:])
    fn(pay)
    js = json.dumps(pay, ensure_ascii=False)
    js = js.replace("</", "<\\/").replace("<!--", "\\u003c!--")
    wr(d, "dependencies.html", s[:i] + js + s[i + end:])

@case("control")
def _control(d):
    return True

@case("mmd-node-deleted", "mmd node id set differs")
def _mmd_node(d):
    s = rd(d, "dependencies.mmd")
    lines = [ln for ln in s.splitlines()
             if not (ln.startswith("    n0[") or ln.startswith("    n0 "))]
    assert len(lines) < len(s.splitlines())
    wr(d, "dependencies.mmd", "\n".join(lines) + "\n")
    return False

@case("mmd-cycle-class-stripped", "mmd cycle class set differs")
def _mmd_cyc(d):
    s = rd(d, "dependencies.mmd")
    s2 = re.sub(r"^\s*class\s+[\w,]+\s+cycle;.*$", "", s, flags=re.M)
    assert s2 != s
    wr(d, "dependencies.mmd", s2)
    return False

@case("mmd-classdef-removed", "mmd classDef cycle missing")
def _mmd_classdef(d):
    s = rd(d, "dependencies.mmd")
    s2 = "\n".join(ln for ln in s.splitlines()
                   if not ln.strip().startswith("classDef cycle"))
    assert s2 != s
    wr(d, "dependencies.mmd", s2 + "\n")
    return False

@case("mmd-metric-edge-count+1", "md metric edges differs")
def _mmd_metric(d):
    s = rd(d, "dependencies.md")
    s2, n = re.subn(r"(\|\s*edges\s*\|\s*)(\d+)",
                    lambda m: m.group(1) + str(int(m.group(2)) + 1),
                    s, count=1)
    assert n == 1
    wr(d, "dependencies.md", s2)
    return False

@case("mmd-embedded-edge-deleted", "md embedded graph differs")
def _md_embed(d):
    s = rd(d, "dependencies.md")
    i = s.find("```mermaid")
    j = s.find("-->", i)
    assert i >= 0 and j >= 0
    k = s.find("\n", j)
    wr(d, "dependencies.md", s[:j] + s[k:])
    return False

@case("dot-node-deleted", "dot node set differs")
def _dot_node(d):
    s = rd(d, "dependencies.dot")
    lines = [ln for ln in s.splitlines()
             if not re.match(r'^\s*"pkg:CycleA"', ln)]
    assert len(lines) < len(s.splitlines())
    wr(d, "dependencies.dot", "\n".join(lines) + "\n")
    return False

@case("dot-label-attr-renamed", "dot label differs")
def _dot_label_attr(d):
    s = rd(d, "dependencies.dot")
    assert '[label="CycleB"' in s
    wr(d, "dependencies.dot", s.replace('[label="CycleB"',
                                        '[label="ZZZQ"', 1))
    return False

@case("dot-cycle-style-removed", "dot cycle style missing")
def _dot_style(d):
    s = rd(d, "dependencies.dot")
    assert "color=red" in s
    wr(d, "dependencies.dot", s.replace("color=red", "color=blue"))
    return False

@case("dot-cluster-emptied", "dot node set differs")
def _dot_cluster(d):
    s = rd(d, "dependencies.dot")
    m = re.search(r"(subgraph\s+cluster_\d+\s*\{)([^{}]*)\}", s, re.S)
    assert m and '"' in m.group(2)
    inner = re.sub(r'^\s*"[^"]+".*?;\s*$', "", m.group(2), flags=re.M)
    assert inner != m.group(2)
    wr(d, "dependencies.dot", s[:m.start(2)] + inner + s[m.end(2):])
    return False

@case("html-edge-deleted", "edge multiset differs")
def _html_edge(d):
    def f(p):
        assert p["levels"]["package"]["edges"]
        del p["levels"]["package"]["edges"][0]
    html_payload(d, f)
    return False

@case("html-run_level-flipped", "html run_level differs")
def _html_level(d):
    def f(p):
        assert p["run_level"] == "package"
        p["run_level"] = "file"
    html_payload(d, f)
    return False

@case("html-kind-renamed", "node attributes differ")
def _html_kind(d):
    def f(p):
        p["levels"]["package"]["nodes"][0]["kind"] = "zzz"
    html_payload(d, f)
    return False

@case("html-scc-corrupted", "scc map differs")
def _html_scc(d):
    def f(p):
        assert "pkg:CycleA" in p["levels"]["package"]["scc"]
        p["levels"]["package"]["scc"]["pkg:CycleA"] = 9999
    html_payload(d, f)
    return False

@case("html-label-renamed", "node attributes differ")
def _html_label(d):
    def f(p):
        hit = [n for n in p["levels"]["package"]["nodes"]
               if n["label"] == "CycleA"]
        assert hit
        hit[0]["label"] = "ZZZQ"
    html_payload(d, f)
    return False

@case("dot-close-brace-removed", "dot brace mismatch")
def _dot_close(d):
    s = rd(d, "dependencies.dot")
    t = s.rstrip()
    assert t.endswith("}")
    wr(d, "dependencies.dot", t[:-1] + "\n")
    return False

@case("dot-label-attr-dropped", "dot label missing")
def _dot_label_drop(d):
    s = rd(d, "dependencies.dot")
    s2, n = re.subn(r'\[label="CycleB"(?:, )?', "[", s, count=1)
    assert n == 1
    s2 = s2.replace("[]", "").replace("[;", ";")
    wr(d, "dependencies.dot", s2)
    return False

@case("dot-node-out-of-cluster", "dot cluster membership differs")
def _dot_out(d):
    s = rd(d, "dependencies.dot")
    for m in re.finditer(r"subgraph\s+cluster_\d+\s*\{([^{}]*)\}", s, re.S):
        nodes = [ln for ln in m.group(1).splitlines()
                 if ln.strip().startswith('"')]
        if len(nodes) >= 2:
            ln = nodes[0]
            s2 = s.replace(ln + "\n", "", 1).replace(ln + "\r\n", "", 1)
            s2 = s2.rstrip()
            assert s2.endswith("}")
            s2 = s2[:-1] + ln.lstrip() + "\n}\n"
            wr(d, "dependencies.dot", s2)
            return False
    raise AssertionError("no cluster with two nodes")

@case("html-in_cycle-flipped", "node attributes differ")
def _html_incycle(d):
    def f(p):
        n = p["levels"]["package"]["nodes"][0]
        n["in_cycle"] = not n["in_cycle"]
    html_payload(d, f)
    return False

@case("html-edge-kind-renamed", "edge multiset differs")
def _html_ekind(d):
    def f(p):
        p["levels"]["package"]["edges"][0]["kind"] = "zzz"
    html_payload(d, f)
    return False

@case("html-edge-count-changed", "edge multiset differs")
def _html_ecount(d):
    def f(p):
        p["levels"]["package"]["edges"][0]["count"] += 7
    html_payload(d, f)
    return False

@case("mmd-external-style-removed", "mmd external class set differs")
def _mmd_ext(d):
    s = rd(d, "dependencies.mmd")
    s2 = re.sub(r"^\s*class\s+[\w,]+\s+external;.*$", "", s, flags=re.M)
    assert s2 != s
    wr(d, "dependencies.mmd", s2)
    return False

@case("md-embedded-node-deleted", "md embedded node set differs")
def _md_node(d):
    s = rd(d, "dependencies.md")
    i = s.find("```mermaid")
    m = re.compile(r'^    n\d+\["[^\n]*\n', re.M).search(s, i)
    assert m
    wr(d, "dependencies.md", s[:m.start()] + s[m.end():])
    return False

@case("html-unresolved-dropped", "html unresolved differs")
def _html_unres(d):
    def f(p):
        assert p["unresolved"]
        p["unresolved"].pop()
    html_payload(d, f)
    return False

@case("mmd-header-direction", "mmd header direction differs")
def _mmd_head(d):
    s = rd(d, "dependencies.mmd")
    assert s.startswith("graph LR")
    wr(d, "dependencies.mmd", "graph TD" + s[len("graph LR"):])
    return False

@case("dot-rankdir-removed", "dot rankdir missing")
def _dot_rank(d):
    s = rd(d, "dependencies.dot")
    s2 = re.sub(r"^\s*rankdir=LR;\s*\n", "", s, flags=re.M)
    assert s2 != s
    wr(d, "dependencies.dot", s2)
    return False

@case("html-dsm-feedback-disabled", "dsm feedback class missing")
def _html_dsm(d):
    s = rd(d, "dependencies.html")
    assert '"backward"' in s
    wr(d, "dependencies.html", s.replace('"backward"', '"bwd"'))
    return False

@case("mmd-labels-swapped", "mmd id-to-label mapping differs")
def _mmd_swap(d):
    s = rd(d, "dependencies.mmd")
    m = re.findall(r'^(\s*n\d+\[")(.*)("\]\s*)$', s, re.M)
    pair = [(a, b) for i, a in enumerate(m) for b in m[i + 1:]
            if a[1] != b[1]]
    assert pair
    a, b = pair[0]
    s2 = s.replace(a[0] + a[1] + a[2], "\x00" + a[0] + b[1] + a[2], 1)
    s2 = s2.replace(b[0] + b[1] + b[2], b[0] + a[1] + b[2], 1)
    s2 = s2.replace("\x00", "")
    assert s2 != s
    wr(d, "dependencies.mmd", s2)
    return False

@case("dot-rankdir-flipped", "dot rankdir missing or not LR")
def _dot_rank_flip(d):
    s = rd(d, "dependencies.dot")
    assert "rankdir=LR;" in s
    wr(d, "dependencies.dot", s.replace("rankdir=LR;", "rankdir=TB;", 1))
    return False

def select_graph_sandbox(base):
    """F-48: checker must catch a select_graph that drops unresolved nodes
    under exclude_stdlib. Returns (ok, detail)."""
    sys.path.insert(0, os.path.join(REPO, "scripts"))
    import analyze_deps as ad
    out = os.path.join(base, "excl")
    ad.analyze_tree(FIX, out, level="package", exclude_stdlib=True,
                    formats="all")
    sb = os.path.join(base, "sandbox")
    shutil.copytree(os.path.join(REPO, "scripts"), sb,
                    ignore=shutil.ignore_patterns("__pycache__"))
    src = rd(sb, "render.py")
    old = 'n.get("kind") == "external_stdlib"}'
    assert old in src
    wr(sb, "render.py", src.replace(
        old, 'n.get("kind") in ("external_stdlib", "unresolved")}', 1))
    ctl = subprocess.run([sys.executable, CHECK, out],
                         capture_output=True, text=True)
    bad = subprocess.run([sys.executable,
                          os.path.join(sb, "check_outputs_agree.py"), out],
                         capture_output=True, text=True)
    err = bad.stderr.strip().splitlines()[-1] if bad.stderr else ""
    ok = (ctl.returncode == 0 and bad.returncode != 0
          and "selected nodes differ" in err)
    return ok, "control rc=%d sandbox rc=%d %s" % (
        ctl.returncode, bad.returncode, err[:100])

SANDBOX_GEN = '''
import sys
sys.path.insert(0, sys.argv[1])
import analyze_deps as ad
ad.analyze_tree(sys.argv[2], sys.argv[3], level="package",
                exclude_stdlib=False, formats="all")
'''

def shared_render_sandbox(base, name, mutate):
    """F-55: renderer and checker share a patched select_graph; JSON stays
    untouched. Checker must still fail on the recompute from JSON."""
    root = os.path.join(base, name + "-sb")
    sb = os.path.join(root, "scripts")
    shutil.copytree(os.path.join(REPO, "scripts"), sb,
                    ignore=shutil.ignore_patterns("__pycache__"))
    for _d in ("templates", "assets"):
        shutil.copytree(os.path.join(REPO, _d), os.path.join(root, _d))
    src = rd(sb, "render.py")
    eol = "\r\n" if "\r\n" in src else "\n"
    old = "    return nodes, edges, cyc"
    assert src.count(old) == 1
    wr(sb, "render.py", src.replace(
        old, mutate.replace("\n", eol) + old, 1))
    out = os.path.join(base, name + "-out")
    subprocess.run([sys.executable, "-c", SANDBOX_GEN, sb, FIX, out],
                   check=True, capture_output=True)
    ctl = subprocess.run([sys.executable, CHECK, out],
                         capture_output=True, text=True)
    bad = subprocess.run([sys.executable,
                          os.path.join(sb, "check_outputs_agree.py"), out],
                         capture_output=True, text=True)
    err = bad.stderr.strip().splitlines()[-1] if bad.stderr else ""
    return ctl.returncode, bad.returncode, err

def label_kind_sandboxes(base):
    rows = []
    for name, mutate, want in (
        ("shared-relabel",
         '    nodes = [dict(n, label=n["label"] + "X") if n["id"] == '
         '"pkg:CycleA" else n for n in nodes]\n', "labels differ"),
        ("shared-kind-flip",
         '    nodes = [dict(n, kind="external_stdlib") if n["id"] == '
         '"pkg:CycleA" else n for n in nodes]\n', "kinds differ")):
        c, b, err = shared_render_sandbox(base, name, mutate)
        rows.append((name, b != 0 and want in err,
                     "control rc=%d sandbox rc=%d %s" % (c, b, err[:100])))
    return rows

def build(out):
    sys.path.insert(0, os.path.join(REPO, "scripts"))
    import analyze_deps as ad
    ad.analyze_tree(FIX, out, level="package",
                    exclude_stdlib=False, formats="all")

def main():
    with tempfile.TemporaryDirectory() as base:
        build(os.path.join(base, "src"))
        fails = 0
        for name, msg, fn in CASES:
            d = os.path.join(base, name)
            shutil.copytree(os.path.join(base, "src"), d)
            expect_pass = fn(d)
            r = subprocess.run([sys.executable, CHECK, d],
                               capture_output=True, text=True)
            ok = (r.returncode == 0)
            err = r.stderr.strip().splitlines()[-1] if r.stderr else ""
            good = ok if expect_pass else (not ok and msg in err)
            print("%s: checker %s (want %s) %s" % (
                name, "pass" if ok else "fail",
                "pass" if expect_pass else "fail",
                "" if good else "BAD " + err[:140]))
            if not good:
                fails += 1
        _ok, _why = select_graph_sandbox(base)
        print("select-graph-drops-unresolved: checker fail (want fail) %s"
              % ("" if _ok else "BAD " + _why))
        if not _ok:
            fails += 1
        _lk = label_kind_sandboxes(base)
        for _n, _ok, _why in _lk:
            print("%s: checker fail (want fail) %s"
                  % (_n, "" if _ok else "BAD " + _why))
            if not _ok:
                fails += 1
        print("mutations: %d bad of %d" % (fails, len(CASES) + 1 + len(_lk)))
        return 1 if fails else 0

if __name__ == "__main__":
    sys.exit(main())
