# Copyright (c) 2026 Systems Researcher. See LICENSE.
# SPDX-License-Identifier: MIT
"""Assert-based self-check for parser edge extraction and cycle detection.

Covers: packages (incl. body-less `package X;` and nested qualified
names), import visibilities and wildcards, both alias forms, `//*` block
stripping, braces in comments/strings, reference vs import kinds,
stdlib vs feature_head vs missing_package, three-node cycle plus
self-loop Tarjan, unpackaged marker, broken-file warning.
Standard library only. Run from repo root:

    python tests/check_parser.py
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import analyze_deps as ad

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
NF = 0


def check(cond, label):
    global NF
    if cond:
        print("ok: " + label)
    else:
        NF += 1
        print("FAIL: " + label)


def parse(name):
    path = os.path.join(FIX, name)
    rel = "tests/fixtures/" + name
    with open(path, "rb") as fh:
        raw = fh.read().decode("utf-8-sig")
    return ad.scan_text(raw, rel)


def decl_of(names, rel="f.sysml"):
    return {n: [rel] for n in names}


# --- basic.sysml: packages incl. library, visibilities, wildcards ---
pkgs, imports, aliases, refs, warns, feats = parse("basic.sysml")
names = [p["qualified_name"] for p in pkgs]
check("BasicLib" in names, "basic: package BasicLib found")
check(any(p["qualified_name"] == "StdUser" and p["library"] for p in pkgs),
      "basic: library package StdUser flagged")
check("UsesBasic" in names, "basic: package UsesBasic found")
imps = {(i["target"], i["visibility"], i["wildcard"]) for i in imports}
check(("ScalarValues::*", "private", "member") in imps,
      "basic: private import ScalarValues::* member")
check(("ISQ::**", "public", "recursive") in imps,
      "basic: public import ISQ::** recursive")
check(("SysML", "unspecified", "member") in imps,
      "basic: import all SysML is member wildcard")
check(("BasicLib::Wheel", "private", "none") in imps,
      "basic: private import BasicLib::Wheel single member")

# --- nested.sysml: nesting, body-less, quoted names ---
pkgs, imports, aliases, refs, warns, feats = parse("nested.sysml")
names = [p["qualified_name"] for p in pkgs]
check("Outer::Inner" in names, "nested: Outer::Inner qualified name")
check("Outer::Sibling" in names, "nested: Outer::Sibling qualified name")
check(any(p["qualified_name"] == "TopLevel" and p["body"] is False
          for p in pkgs), "nested: body-less package TopLevel")
check("quoted Name" in names, "nested: quoted 'quoted Name' kept as one name")

# --- alias_import.sysml: alias forms, import all, single name, //* strip ---
pkgs, imports, aliases, refs, warns, feats = parse("alias_import.sysml")
tgts = {(a["name"], a["target"]) for a in aliases}
check(("ShortSignal", "RealSignal") in tgts, "alias: alias X for Y form")
check(("QuickSignal", "RealSignal") in tgts, "alias: alias X Y form")
check(any(i["target"] == "BasicLib" and i["wildcard"] == "member"
          and i["all"] for i in imports),
      "alias: import all BasicLib member wildcard")
check(any(i["target"] == "SingleMember" and i["wildcard"] == "none"
          for i in imports), "alias: single-name import no wildcard")
blob = json.dumps([pkgs, imports, aliases, refs], default=str)
check("FakePkg" not in blob, "alias: //* note block stripped")
check(any(a.get("enclosing") == "AliasLib" for a in aliases),
      "alias: enclosing package recorded")

# --- comments.sysml: braces/keywords in comments and strings ignored ---
pkgs, imports, aliases, refs, warns, feats = parse("comments.sysml")
names = [p["qualified_name"] for p in pkgs]
check(names == ["CommentTest"], "comments: only CommentTest declared")
check(imports == [], "comments: no phantom imports")
check(refs == [], "comments: no phantom references")

# --- refs.sysml: kinds, stdlib, feature head, missing, expose ---
decl = decl_of(["BasicLib", "Outer::Inner", "RefUser"], "refs.sysml")
pkgs, imports, aliases, refs, warns, feats = parse("refs.sysml")
edges, fhits = ad.resolve_targets("refs.sysml", decl, pkgs, imports, aliases, refs, feats)
by_kind = {}
for e in edges:
    by_kind.setdefault(e["kind"], []).append(e)
_FH = {(h["target"], h["classification"]) for h in fhits}
check(any(e["target"] == "pkg:BasicLib" for e in by_kind.get("reference", [])),
      "refs: :> BasicLib::Wheel is reference edge")
check(any(e["target"] == "pkg:Outer::Inner"
          for e in by_kind.get("reference", [])),
      "refs: :>> Outer::Inner::Bolt is reference edge")
check(any(e["target"] == "ext:ComplexFunctions"
          for e in by_kind.get("reference", [])),
      "refs: expression ref ComplexFunctions is external_stdlib")
check(("unresolved:Alice", "feature_head") in _FH, "refs: Alice:: head is feature_head unresolved")
check(not any(e["target"] == "unresolved:Alice" for e in edges), "refs: Alice head not a graph edge")
check(any(e["target"] == "unresolved:MissingPkg"
          and e["classification"] == "missing_package" for e in edges),
      "refs: MissingPkg is missing_package unresolved")
check(any(e["target"] == "pkg:BasicLib" and e["kind"] == "reference"
          for e in edges),
      "refs: expose body still yields qualified reference edge")

# --- cycle.sysml: three-node cycle plus self-loop ---
decl = decl_of(["CycleA", "CycleB", "CycleC"], "cycle.sysml")
pkgs, imports, aliases, refs, warns, feats = parse("cycle.sysml")
edges, _fh = ad.resolve_targets("cycle.sysml", decl, pkgs, imports, aliases, refs, feats)
pkg_edges = [e for e in edges if e["target"].startswith("pkg:")]
adj = ad.build_adj(pkg_edges, {e["target"] for e in pkg_edges})
sccs = ad.tarjan_scc(adj)
check(any(set(s) == {"pkg:CycleA", "pkg:CycleB", "pkg:CycleC"} for s in sccs),
      "cycle: three-node SCC found")
check(any(e["source"] == "pkg:CycleC" and e["target"] == "pkg:CycleC"
          for e in pkg_edges), "cycle: self-loop edge on CycleC kept")
cycles = ad.find_cycles(adj)
check(any(len(c["nodes"]) == 3 for c in cycles),
      "cycle: 3-node entry in cycles list")
check(any(c.get("self_loop") for c in cycles),
      "cycle: self-loop entry in cycles list")

# --- unpackaged.sysml ---
pkgs, imports, aliases, refs, warns, feats = parse("unpackaged.sysml")
check(pkgs == [], "unpackaged: no packages declared")

# --- alias_through.sysml: alias head substitution across segments ---
pkgs, imports, aliases, refs, warns, feats = parse("alias_through.sysml")
decl = decl_of(["Q::R", "P"], "alias_through.sysml")
edges, fhits = ad.resolve_targets("alias_through.sysml", decl, pkgs,
                                   imports, aliases, refs, feats)
check(any(e["source"] == "pkg:P" and e["target"] == "pkg:Q::R"
          and e["kind"] == "reference" for e in edges),
      "alias-through: F::S resolves via alias to pkg:Q::R")
check(not any("unresolved:F" in e["target"] for e in edges),
      "alias-through: no unresolved:F edge")
check(any(e["source"] == "pkg:P" and e["target"] == "pkg:Q::R" and e.get("target_raw") == "F::S" for e in edges),
      "alias-through: target_raw keeps written F::S")
with tempfile.TemporaryDirectory() as _al:
    open(os.path.join(_al, "a.sysml"), "w", encoding="utf-8").write(
        "package P { alias F Q::R; import F::*; alias G F; }" + chr(10) + "package Q { package R { part def S; } }" + chr(10))
    _at = ad.analyze_tree(_al, os.path.join(_al, "o"),
                          level="package", exclude_stdlib=False,
                          formats="mermaid")
    check(any(e["kind"] == "import" and e["target"] == "pkg:Q::R"
              and e["target_raw"] == "F::*" for e in _at["edges"]),
          "alias-import: import F::* resolves Q::R keeps raw")
    check(not any(e["target"] == "unresolved:F" for e in _at["edges"]),
          "alias-import: no unresolved:F")
check(any(e["kind"] == "alias" and e["target"] == "pkg:Q::R" and e.get("count", 1) >= 2 for e in _at["edges"]),
          "alias-alias: alias G F resolves Q::R")

# --- quoted_head.sysml: quoted head reference ---
pkgs, imports, aliases, refs, warns, feats = parse("quoted_head.sysml")
decl = decl_of(["Q uote", "P"], "quoted_head.sysml")
edges, fhits = ad.resolve_targets("quoted_head.sysml", decl, pkgs,
                                  imports, aliases, refs, feats)
check(any(e["target"] == "pkg:Q uote" for e in edges),
      "quoted-head: 'Q uote'::S resolves to pkg:Q uote")
check(len(edges) > 0, "quoted-head: edges non-empty")

# --- ambiguous pair: same simple name in two files ---
with tempfile.TemporaryDirectory() as adir:
    for fn in ("ambiguous_a.sysml", "ambiguous_b.sysml"):
        src = os.path.join(FIX, fn)
        dst = os.path.join(adir, fn)
        shutil.copy(src, dst)
    adata = ad.analyze_tree(adir, os.path.join(adir, "out"),
                            level="package", exclude_stdlib=False,
                            formats="mermaid")
    aw = [w["message"] for w in adata["warnings"]]
    check(any("package 'Util' is declared in 2 files" in m for m in aw),
          "split-package: warning names Util and the file count")
    check(any(e["target"] == "pkg:Util" and len(e["target_files"]) == 2
              for e in adata["edges"])
          and not any(e["target"] == "unresolved:Util" for e in adata["edges"]),
          "split-package: edge resolves to pkg:Util with both files (F-93)")
    with tempfile.TemporaryDirectory() as _sp:
        open(os.path.join(_sp, "a.sysml"), "w", encoding="utf-8").write(
            "package Util { part def A; }" + chr(10))
        open(os.path.join(_sp, "b.sysml"), "w", encoding="utf-8").write(
            "package Util { import App::*; }" + chr(10))
        open(os.path.join(_sp, "c.sysml"), "w", encoding="utf-8").write(
            "package App { import Util::*; }" + chr(10))
        _spd = ad.analyze_tree(_sp, os.path.join(_sp, "o"), level="package",
                               exclude_stdlib=False, formats="mermaid")
        _cn = {n for c in _spd["cycles"]["package"] for n in c["nodes"]}
        check(_cn == {"pkg:Util", "pkg:App"},
              "split-package: cycle through a package declared in two files is found")
    check(adata["metrics"]["packages_found"]
          < adata["metrics"]["package_declarations"],
          "ambiguous: distinct < declarations")
    with tempfile.TemporaryDirectory() as _ab2:
        open(os.path.join(_ab2, "a.sysml"), "w", encoding="utf-8").write(
            "package A { package Util { part def X; } }" + chr(10))
        open(os.path.join(_ab2, "b.sysml"), "w", encoding="utf-8").write(
            "package B { package Util { part def Y; } }" + chr(10))
        open(os.path.join(_ab2, "u.sysml"), "w", encoding="utf-8").write(
            "package U { import Util::*; }" + chr(10))
        _a2 = ad.analyze_tree(_ab2, os.path.join(_ab2, "o"),
                              level="package", exclude_stdlib=False,
                              formats="mermaid")
        _w2 = [w["message"] for w in _a2["warnings"]]
        check(sum(1 for m in _w2 if "ambiguous package name 'Util'" in m) == 1,
              "ambiguous2: exactly 1 warning")
        check(any("a.sysml" in m and "b.sysml" in m and "A::Util" in m and "B::Util" in m for m in _w2),
              "ambiguous2: warning names files and qualified names")
        check(any(e["target"] == "unresolved:Util" for e in _a2["edges"]),
              "ambiguous2: edge targets unresolved:Util")

# --- end-to-end identities over full fixture tree ---
with tempfile.TemporaryDirectory() as tmp:
    data = ad.analyze_tree(FIX, os.path.join(tmp, "o1"), level="package",
                           exclude_stdlib=False, formats="mermaid")
    d2 = ad.analyze_tree(FIX, os.path.join(tmp, "o2"), level="package",
                         exclude_stdlib=True, formats="mermaid")
    import sys as _sys
    _sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
    import render as _render
    nodes, edges2, cyc = _render.select_graph(data, "package", False)
    check(data["metrics"]["edges"] == len(data["edges"]),
          "e2e: metrics.edges == len(edges)")
    ids = {n["id"] for n in data["nodes"]}
    check(all(e["source"] in ids and e["target"] in ids
              for e in data["edges"]),
          "e2e: every edge endpoint in nodes")
    bad = [n for n in data["nodes"]
           if n["fan_out"] != len({e["target"] for e in data["edges"]
                                   if e["source"] == n["id"]})]
    check(not bad, "e2e: fan_out equals distinct targets")
    bad2 = [n for n in data["nodes"]
            if n["fan_in"] != len({e["source"] for e in data["edges"]
                                   if e["target"] == n["id"]})]
    check(not bad2, "e2e: fan_in equals distinct sources")
    bad2f = [n for n in data["file_nodes"]
             if n["fan_in"] != len({e["source"] for e in data["file_edges"]
                                    if e["target"] == n["id"]})]
    check(not bad2f, "e2e: fan_in equals distinct sources (file)")
    check(set(data["dsm_order"]["package"]) == ids,
          "e2e: dsm_order covers all package nodes")
    check(set(data["dsm_order"]["file"])
          == {n["id"] for n in data["file_nodes"]},
          "e2e: dsm_order covers all file nodes")
    de = {(e["source"], e["target"]) for e in data["edges"]}
    pos = {nid: k for k, nid in enumerate(data["dsm_order"]["package"])}
    comp = {}
    for i, c in enumerate(data["cycles"]["package"]):
        if not c.get("self_loop", False):
            for nid in c["nodes"]:
                comp[nid] = i
    viol = [(a, b) for a, b in de
            if comp.get(a, a) != comp.get(b, b) and pos[a] < pos[b]]
    check(not viol, "e2e: cross-SCC edges below diagonal")
    fpos = {nid: k for k, nid in enumerate(data["dsm_order"]["file"])}
    fcomp = {}
    for i, c in enumerate(data["cycles"]["file"]):
        if not c.get("self_loop", False):
            for nid in c["nodes"]:
                fcomp[nid] = i
    fde = {(e["source"], e["target"]) for e in data["file_edges"]}
    fviol = [(a, b) for a, b in fde
             if fcomp.get(a, a) != fcomp.get(b, b) and fpos[a] < fpos[b]]
    check(not fviol, "file-dsm: cross-SCC file edges below diagonal")
    ext1 = [n for n in data["nodes"] if n["kind"] == "external_stdlib"]
    check(len(data["nodes"]) - len(d2["nodes"]) == len(ext1),
          "e2e: exclude-stdlib drops exactly ext nodes")
    check(not any(n["kind"] == "external_stdlib" for n in d2["nodes"]),
          "e2e: no ext nodes after exclude-stdlib")
    inc = sum(1 for e in data["edges"]
              if e["source"] in {n["id"] for n in ext1}
              or e["target"] in {n["id"] for n in ext1})
    check(len(data["edges"]) - len(d2["edges"]) == inc,
          "e2e: exclude-stdlib drops exactly incident edges")
    check(d2["metrics"]["full_graph"]["edges"] == len(data["edges"]),
          "e2e: full_graph records pre-filter edges")
    check(d2["metrics"]["external_packages"] == len(ext1),
          "e2e: filtered external_packages stays detected count")
    check(all(n["label"] == n["path"] for n in data["file_nodes"]),
          "e2e: file labels are rel paths")
    pl_nodes, pl_edges, pl_cyc = _render.select_graph(data, "package", False)
    fl_nodes, fl_edges, fl_cyc = _render.select_graph(data, "file", False)
    check(len(pl_nodes) > 0 and len(fl_nodes) > 0,
          "e2e: both levels non-empty")
    with tempfile.TemporaryDirectory() as _odir:
        _td = os.path.join(_odir, "t")
        os.makedirs(_td)
        open(os.path.join(_td, "a.sysml"), "w", encoding="utf-8").write("package A { }" + chr(10))
        _scr = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "analyze_deps.py")
        _r = subprocess.run([sys.executable, _scr, _td, "--out", os.path.join(_td, "dep-out")], capture_output=True, text=True)
        check(_r.returncode == 2 and "--out must be outside" in _r.stderr,
              "out-inside-target: exit 2 with stderr")
        check(not os.path.exists(os.path.join(_td, "dep-out")),
              "out-inside-target: no files written inside target")
        _cv = subprocess.run(
            [sys.executable, _scr, _td, "--out",
             os.path.join(_td.swapcase(), "dep-out2")],
            capture_output=True, text=True)
        if os.path.exists(_td.swapcase()):
            check(_cv.returncode == 2
                  and not os.path.exists(os.path.join(_td, "dep-out2")),
                  "out-inside-target: case-variant exit 2, nothing written")
        else:
            print("skip: case-variant (case-sensitive filesystem)")
        _jn = os.path.join(_odir, "jn")
        _mk = subprocess.run(["cmd", "/c", "mklink", "/J", _jn, _td],
                             capture_output=True, text=True) \
            if os.name == "nt" else None
        if _mk is not None and _mk.returncode == 0 and os.path.isdir(_jn):
            _jr = subprocess.run(
                [sys.executable, _scr, _td, "--out",
                 os.path.join(_jn, "dep-out3")],
                capture_output=True, text=True)
            check(_jr.returncode == 2
                  and not os.path.exists(os.path.join(_td, "dep-out3")),
                  "out-inside-target: junction-spelled exit 2, nothing written")
            os.rmdir(_jn)
        else:
            print("skip: junction (mklink /J unavailable or failed)")
        _rt = os.path.abspath(os.sep)
        _sub = os.path.join(_rt, "sysml-r5-sub")
        check(ad.out_inside_target(_sub, _rt)
              and ad.out_inside_target(_rt, _rt)
              and ad.out_inside_target(_rt.replace(os.sep, "/") + "x/y", _rt),
              "out-inside-target-root: helper flags out under drive root")
        check(not ad.out_inside_target(_td, os.path.join(_td, "nope"))
              and ad.out_inside_target(os.path.join(_td, "q"), _td),
              "out-inside-target-root: non-root targets unchanged")
        _of = os.path.join(_odir, "afile")
        with open(_of, "w", encoding="utf-8") as _fh:
            _fh.write("keep")
        for _tag, _arg in (("file", _of), ("under-file", os.path.join(_of, "x"))):
            _rf = subprocess.run([sys.executable, _scr, _td, "--out", _arg],
                                 capture_output=True, text=True)
            check(_rf.returncode == 2 and "Traceback" not in _rf.stderr
                  and "error:" in _rf.stderr
                  and "is or sits under a file" in _rf.stderr,
                  "out-is-file: %s exit 2, designed message, no traceback"
                  % _tag)
        with open(_of, encoding="utf-8") as _fh:
            check(_fh.read() == "keep" and os.path.isfile(_of),
                  "out-is-file: file untouched, nothing deleted")
        _eh = subprocess.run(
            [sys.executable, _scr, _td, "--out", "//D$/nope/x"],
            capture_output=True, text=True)
        check(_eh.returncode == 2 and _eh.stderr.startswith("error:")
              and "Traceback" not in _eh.stderr,
              "entry-handler-oserror: unreachable --out exit 2, error:, "
              "no traceback")
        _ob = os.path.join(_odir, "ob")
        _wbo = ad.webbrowser.open
        def _boom(*_a, **_k):
            raise OSError("no browser")
        ad.webbrowser.open = _boom
        try:
            _orc = ad.main([_td, "--out", _ob, "--open"])
        finally:
            ad.webbrowser.open = _wbo
        check(_orc == 0 and os.path.exists(os.path.join(_ob, "dependencies.json"))
              and os.path.exists(os.path.join(_ob, "dependencies.html")),
              "open-failure-warns: raising browser still exit 0, outputs written")
        _m1 = subprocess.run(
            [sys.executable, _scr, os.path.join(_odir, "nope"),
             "--out", os.path.join(_odir, "m1")],
            capture_output=True, text=True)
        check(_m1.returncode == 2 and "nope" in _m1.stderr,
              "cli: missing target exit 2")
        check("scanned" not in _m1.stdout
              and not os.path.exists(os.path.join(_odir, "m1")),
              "cli: missing target no scanned line, no out dir")
        _f1 = subprocess.run(
            [sys.executable, _scr, os.path.join(FIX, "basic.sysml"),
             "--out", os.path.join(_odir, "m2")],
            capture_output=True, text=True)
        check(_f1.returncode == 2 and not os.path.exists(
            os.path.join(_odir, "m2")), "cli: file target exit 2")
        _seed = os.path.join(_odir, "seed")
        os.makedirs(_seed)
        _names = ("dependencies.json", "dependencies.mmd", "dependencies.md",
                  "dependencies.dot", "dependencies.html")
        for _nm in _names:
            with open(os.path.join(_seed, _nm), "wb") as _fh:
                _fh.write(b"SEED-" + _nm.encode())
        for _tgt in (os.path.join(_odir, "nope"), _seed):
            _rs = subprocess.run(
                [sys.executable, _scr, _tgt, "--out", _seed],
                capture_output=True, text=True)
            check(_rs.returncode == 2, "cli: failed run exit 2")
        check(all(open(os.path.join(_seed, _nm), "rb").read()
                  == b"SEED-" + _nm.encode() for _nm in _names)
              and sorted(os.listdir(_seed)) == sorted(_names),
              "cli: failed runs leave seeded out byte-untouched")
    # ---- Round 7: enumeration channel, atomic write, canon_path, passthrough
    import contextlib
    import io
    import stat as _stat
    _scr7 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                         "scripts", "analyze_deps.py")
    _N5 = ("dependencies.json", "dependencies.mmd", "dependencies.md",
           "dependencies.dot", "dependencies.html")

    def _cli7(*args, timeout=None):
        return subprocess.run([sys.executable, _scr7] + list(args),
                              capture_output=True, text=True,
                              timeout=timeout)

    def _seed7(d):
        os.makedirs(d)
        for _n in _N5:
            with open(os.path.join(d, _n), "wb") as _fh:
                _fh.write(b"SEED-" + _n.encode())

    def _same7(d):
        return (sorted(os.listdir(d)) == sorted(_N5) and all(
            open(os.path.join(d, _n), "rb").read() == b"SEED-" + _n.encode()
            for _n in _N5))

    def _deny7(path, on):
        """Deny/restore directory listing for the current user (Windows)."""
        _u = os.environ.get("USERDOMAIN", "") + "\\" + os.environ["USERNAME"]
        _a = ["icacls", path] + (["/deny", _u + ":(OI)(CI)(RD)"] if on
                                 else ["/remove:d", _u])
        return subprocess.run(_a, capture_output=True, text=True).returncode

    def _json7(d):
        with open(os.path.join(d, "dependencies.json"),
                  encoding="utf-8") as _fh:
            return json.load(_fh)

    def _run7(argv):
        """In-process run() with argv; returns (rc, stderr text)."""
        _eb = io.StringIO()
        _sa = sys.argv
        sys.argv = ["analyze_deps.py"] + list(argv)
        try:
            with contextlib.redirect_stderr(_eb), \
                    contextlib.redirect_stdout(io.StringIO()):
                _rc = ad.run()
        finally:
            sys.argv = _sa
        return _rc, _eb.getvalue()

    with tempfile.TemporaryDirectory() as _d7:
        _t7 = os.path.join(_d7, "t")
        os.makedirs(os.path.join(_t7, "ok"))
        os.makedirs(os.path.join(_t7, "sub"))
        for _p, _n in (("a.sysml", "A"), ("ok/c.sysml", "C"),
                       ("sub/b.sysml", "B")):
            with open(os.path.join(_t7, _p), "w", encoding="utf-8") as _fh:
                _fh.write("package %s { }\n" % _n)
        # walk-onerror-deny-root (real ACE on an owned tree, removed in finally)
        _o7 = os.path.join(_d7, "seed-root")
        _seed7(_o7)
        _acl = os.name == "nt" and _deny7(_t7, True) == 0
        try:
            if _acl:
                _r = _cli7(_t7, "--out", _o7)
        finally:
            if _acl:
                _deny7(_t7, False)
        if _acl:
            check(_r.returncode == 2 and _r.stderr.startswith("error:")
                  and "cannot be listed" in _r.stderr
                  and "scanned" not in _r.stdout and _same7(_o7),
                  "walk-onerror-deny-root: exit 2, error:, seeded out untouched")
        else:
            print("skip: walk-onerror-deny-root (icacls unavailable)")
        # walk-onerror-deny-subtree
        _o7b = os.path.join(_d7, "out-sub")
        _sub = os.path.join(_t7, "sub")
        _acl = os.name == "nt" and _deny7(_sub, True) == 0
        try:
            if _acl:
                _r = _cli7(_t7, "--out", _o7b)
        finally:
            if _acl:
                _deny7(_sub, False)
        if _acl:
            _dj = _json7(_o7b)
            check(_r.returncode == 0 and "1 directory could not be listed"
                  in _r.stderr
                  and any(w["file"] == "sub" for w in _dj["warnings"])
                  and _dj["metrics"]["skipped_directories"] == 1
                  and _dj["metrics"]["files_scanned"] == 2,
                  "walk-onerror-deny-subtree: exit 0, console + JSON warning, "
                  "count 1, 2 files scanned")
        else:
            print("skip: walk-onerror-deny-subtree (icacls unavailable)")
        # walk-onerror-stub-root (ACL-free twin)
        _o7c = os.path.join(_d7, "seed-stub")
        _seed7(_o7c)
        _ow = os.walk
        def _bad_walk(top, *_a, onerror=None, **_k):
            if onerror:
                onerror(PermissionError(13, "Access is denied", top))
            return iter(())
        os.walk = _bad_walk
        try:
            _rc, _er = _run7([_t7, "--out", _o7c])
        finally:
            os.walk = _ow
        check(_rc == 2 and _er.startswith("error:") and _same7(_o7c),
              "walk-onerror-stub-root: exit 2, error:, seeded out untouched")
        # junction-dangling and junction-loop
        if os.name == "nt":
            _jt = os.path.join(_d7, "jt")
            os.makedirs(os.path.join(_jt, "real", "deep"))
            with open(os.path.join(_jt, "real", "x.sysml"), "w",
                      encoding="utf-8") as _fh:
                _fh.write("package X { }\n")
            _gone = os.path.join(_d7, "gone")
            os.makedirs(_gone)
            _mj = [subprocess.run(["cmd", "/c", "mklink", "/J", _l, _g],
                                  capture_output=True, text=True).returncode
                   for _l, _g in (
                       (os.path.join(_jt, "dang"), _gone),
                       (os.path.join(_jt, "real", "up"), _jt),
                       (os.path.join(_jt, "real", "deep", "up2"),
                        os.path.join(_jt, "real")))]
            os.rmdir(_gone)
            try:
                if _mj == [0, 0, 0]:
                    _jo = os.path.join(_d7, "jo")
                    try:
                        _r = _cli7(_jt, "--out", _jo, timeout=60)
                    except subprocess.TimeoutExpired:
                        _r = None
                    if _r is None or _r.returncode != 0:
                        check(False, "junction-loop: terminates within 60 s")
                        raise SystemExit(1)
                    _jd = _json7(_jo)
                    _wf = [w["file"] for w in _jd["warnings"]]
                    check(_r.returncode == 0 and "dang" in _wf
                          and any("dangling" in w["message"]
                                  for w in _jd["warnings"]),
                          "junction-dangling: warning names dang, exit 0")
                    check(_r.returncode == 0
                          and _jd["metrics"]["files_scanned"] == 1
                          and any(f.startswith("real/") for f in _wf),
                          "junction-loop: terminates, x.sysml counted once, "
                          "skip warning, exit 0")
                else:
                    print("skip: junction rows (mklink /J failed)")
            finally:
                for _l in (os.path.join(_jt, "real", "deep", "up2"),
                           os.path.join(_jt, "real", "up"),
                           os.path.join(_jt, "dang")):
                    if os.path.lexists(_l):
                        os.rmdir(_l)
        # output-write-atomic: real read-only target, then stubbed replace
        _o7d = os.path.join(_d7, "seed-ro")
        _seed7(_o7d)
        _ro = os.path.join(_o7d, "dependencies.dot")
        # Windows: a read-only file blocks os.replace. POSIX: a read-only
        # directory blocks staging and replace; root ignores modes, so skip (F-94).
        _ro_target = _ro if os.name == "nt" else _o7d
        _ro_on = _stat.S_IREAD if os.name == "nt" else 0o555
        _ro_off = (_stat.S_IWRITE | _stat.S_IREAD) if os.name == "nt" else 0o755
        _ro_skip = os.name != "nt" and hasattr(os, "geteuid") and os.geteuid() == 0
        os.chmod(_ro_target, _ro_on)
        try:
            _r = _cli7(_t7, "--out", _o7d)
        finally:
            os.chmod(_ro_target, _ro_off)
        if _ro_skip:
            print("skip: output-write-atomic read-only row (running as root)")
        else:
          check(_r.returncode == 2 and _r.stderr.startswith("error:")
              and _same7(_o7d),
                "output-write-atomic: read-only first target, exit 2, 5 seeded "
                "outputs byte-identical, zero staging left")
        _o7e = os.path.join(_d7, "seed-rep")
        _seed7(_o7e)
        _or = os.replace
        def _bad_replace(*_a, **_k):
            raise OSError(13, "injected replace failure")
        os.replace = _bad_replace
        try:
            _rc, _er = _run7([_t7, "--out", _o7e])
        finally:
            os.replace = _or
        check(_rc == 2 and _er.startswith("error:") and _same7(_o7e),
              "fsfail-replace: exit 2, seeded out byte-identical, no staging")
        _o7f = os.path.join(_d7, "seed-wr")
        _seed7(_o7f)
        _wd = _render.write_dot
        def _bad_dot(*_a, **_k):
            raise OSError(28, "injected write failure")
        _render.write_dot = _bad_dot
        try:
            _rc, _er = _run7([_t7, "--out", _o7f])
        finally:
            _render.write_dot = _wd
        check(_rc == 2 and _er.startswith("error:") and _same7(_o7f),
              "fsfail-write: exit 2, seeded out byte-identical, no staging")
        _o7g = os.path.join(_d7, "mk")
        _om = os.makedirs
        def _bad_mk(*_a, **_k):
            raise OSError(5, "injected makedirs failure")
        os.makedirs = _bad_mk
        try:
            _rc, _er = _run7([_t7, "--out", _o7g])
        finally:
            os.makedirs = _om
        check(_rc == 2 and _er.startswith("error:")
              and not os.path.exists(_o7g),
              "fsfail-makedirs: exit 2, error:, nothing created")
        _fr = os.path.join(_t7, "a.sysml")
        _bo = ad.open if hasattr(ad, "open") else None
        def _bad_open(f, *_a, **_k):
            if os.path.normcase(str(f)) == os.path.normcase(_fr):
                raise PermissionError(13, "injected read failure", str(f))
            return open(f, *_a, **_k)
        ad.open = _bad_open
        try:
            _fd = ad.analyze_tree(_t7, os.path.join(_d7, "rd"),
                                  level="package", exclude_stdlib=False,
                                  formats="mermaid")
        finally:
            del ad.open
        check(any(w["file"] == "a.sysml" and "cannot read" in w["message"]
                  for w in _fd["warnings"]),
              "fsfail-read: unreadable file warns, run completes")
        # open-false-warns: real webbrowser.open, os.startfile raising
        if os.name == "nt":
            _o7h = os.path.join(_d7, "oh")
            import webbrowser as _wb
            _wb.register_standard_browsers() if hasattr(
                _wb, "register_standard_browsers") else None
            _to, _sf = list(_wb._tryorder), os.startfile
            _wb._tryorder[:] = ["windows-default"]
            def _no_start(*_a, **_k):
                raise OSError("no handler")
            os.startfile = _no_start
            try:
                _rc, _er = _run7([_t7, "--out", _o7h, "--open"])
            finally:
                os.startfile = _sf
                _wb._tryorder[:] = _to
            check(_rc == 0 and "warning: --open failed" in _er
                  and all(os.path.exists(os.path.join(_o7h, _n))
                          for _n in _N5),
                  "open-false-warns: real False return warns, exit 0, 5 outputs")
        # run() passthrough
        _am = ad.main
        for _exc, _nm in ((SystemExit(5), "SystemExit"),
                          (KeyboardInterrupt(), "KeyboardInterrupt")):
            def _raiser(*_a, _e=_exc, **_k):
                raise _e
            ad.main = _raiser
            try:
                try:
                    ad.run()
                    _got = None
                except BaseException as _ex:
                    _got = _ex
            finally:
                ad.main = _am
            check(_got is _exc, "run-passthrough: %s propagates unchanged"
                  % _nm)
        # out-inside-target spellings (canon_path)
        _tt = os.path.join(_d7, "tt")
        os.makedirs(_tt)
        with open(os.path.join(_tt, "a.sysml"), "w", encoding="utf-8") as _fh:
            _fh.write("package A { }\n")
        if os.name == "nt":
            _dp = "\\\\?\\" + os.path.abspath(_tt)
            _ds = os.path.abspath(_tt)
            _adm = "\\\\localhost\\" + _ds[0] + "$" + _ds[2:]
            for _lbl, _tg, _ou in (
                    ("device-prefix", _ds, _dp + "\\o1"),
                    ("admin-share", _ds, _adm + "\\o2"),
                    ("mixed-spelling", _dp, os.path.join(_ds, "o3")),
                    ("mixed-spelling reverse", _ds, _dp + "\\o4"),
                    ("mixed-spelling admin target", _adm,
                     os.path.join(_ds, "o5"))):
                _r = _cli7(_tg, "--out", _ou)
                check(_r.returncode == 2 and not any(
                    os.path.exists(os.path.join(_tt, "o%d" % k))
                    for k in range(1, 6)),
                      "out-inside-target: %s exit 2, nothing written" % _lbl)
        # dot: trailing-backslash name
        _bt = os.path.join(_d7, "bt")
        os.makedirs(_bt)
        with open(os.path.join(_bt, "b.sysml"), "w", encoding="utf-8") as _fh:
            _fh.write("package 'a" + chr(92) * 2 + "' { }\n"
                      "package 'x" + chr(92) * 2 + "ny' { }\n")
        _bo2 = os.path.join(_d7, "bo")
        ad.analyze_tree(_bt, _bo2, level="package", exclude_stdlib=False,
                        formats="all")
        _dt = open(os.path.join(_bo2, "dependencies.dot"),
                   encoding="utf-8").read()
        check('"pkg:a\\\\"' in _dt and 'label="a\\\\"' in _dt
              and subprocess.run([sys.executable, os.path.join(
                  os.path.dirname(_scr7), "check_outputs_agree.py"), _bo2],
                  capture_output=True).returncode == 0,
              "dot: trailing-backslash name escapes, checker accepts own "
              "output")
    with tempfile.TemporaryDirectory() as pdir:
        import shutil as _sh
        _sh.copy(os.path.join(FIX, "parallel.sysml"),
                 os.path.join(pdir, "parallel.sysml"))
        pdata = ad.analyze_tree(pdir, os.path.join(pdir, "o"),
                                level="package", exclude_stdlib=False,
                                formats="mermaid")
        _by = {n["id"]: n for n in pdata["nodes"]}
        check(_by["pkg:A"]["fan_in"] == 1, "parallel: fan_in(pkg:A)==1")
        check(_by["pkg:Consumer"]["fan_out"] == 1,
              "parallel: fan_out(consumer)==1")
        _rows = [e for e in pdata["edges"] if e["source"] == "pkg:Consumer"
                 and e["target"] == "pkg:A"]
        check(len(_rows) == 3, "parallel: aggregated pair rows == 3")
    with tempfile.TemporaryDirectory() as sdir:
        _so = os.path.join(sdir, "o")
        ad.analyze_tree(FIX, _so, level="package",
                        exclude_stdlib=False, formats="all")
        ad.analyze_tree(FIX, _so, level="package",
                        exclude_stdlib=False, formats="html")
        check(set(os.listdir(_so)) == {"dependencies.json",
                                       "dependencies.html"},
              "e2e: stale cleanup leaves only json+html")
    with tempfile.TemporaryDirectory() as hdir:
        _ho = os.path.join(hdir, "o")
        _hd = ad.analyze_tree(FIX, _ho, level="package",
                              exclude_stdlib=False, formats="all")
        _raw = open(os.path.join(_ho, "dependencies.html"),
                     encoding="utf-8").read()
        _i = _raw.find("var DATA = ")
        assert _i >= 0
        _sl = _raw[_i + len("var DATA = "):]
        _pay, _ = json.JSONDecoder().raw_decode(_sl)
        check(_pay["run_level"] == "package", "payload: run_level matches")
        _plen, _ple, _plc = _render.select_graph(_hd, "package", False)
        _flen, _fle, _flc = _render.select_graph(_hd, "file", False)
        check({n["id"] for n in _pay["levels"]["package"]["nodes"]}
              == {n["id"] for n in _plen}, "payload: package node set matches")
        check(sorted((e["source"], e["target"])
                     for e in _pay["levels"]["package"]["edges"])
              == sorted((e["source"], e["target"]) for e in _ple),
              "payload: package edge set matches")
        check({n["id"] for n in _pay["levels"]["file"]["nodes"]}
              == {n["id"] for n in _flen}, "payload: file node set matches")
        _scc = _pay["levels"]["package"]["scc"]
        check(all(isinstance(v, int) for v in _scc.values()),
              "scc: payload scc ids are ints")
        check(_scc.get("pkg:CycleA") == _scc.get("pkg:CycleB")
              == _scc.get("pkg:CycleC"), "scc: cycle trio shares one scc_id")
        _dot = open(os.path.join(_ho, "dependencies.dot"),
                    encoding="utf-8").read()
        _dnodes = set(re.findall(r'^\s*"([^"]+)"(?:\s*\[label=.*?\])?;',
                                 _dot, re.M))
        check(_dnodes == {n["id"] for n in _plen},
              "dot: node id set matches")
        for _ln, _lb in (("pkg:CycleA", "CycleA"), ("pkg:BasicLib", "BasicLib")):
            _m = re.search(r'^\s*"%s"\s*\[label="([^"]*)"'
                           % re.escape(_ln), _dot, re.M)
            check(_m and _m.group(1) == _lb, "dot: label exact " + _ln)
    with tempfile.TemporaryDirectory() as _kdir:
        _decl = ad.scan_text(
            "package K { enum def Shade; requirement def R; "
            "constraint def C; datatype def D; }\n", "k.sysml")
        assert {"Shade", "R", "C", "D"} <= _decl[5], "featkw: keywords indexed"
        _rr = ad.scan_text(
            "package T { part a :> Shade::Dark; part b :> R::X; "
            "part c :> C::Y; part d :> D::Z; }\n", "t.sysml")
        for _qn in ("Shade::Dark", "R::X", "C::Y", "D::Z"):
            _head = _qn.split("::")[0]
            _e2, _f2 = ad.resolve_targets(
                "t.sysml", {"K": ["k.sysml"], "T": ["t.sysml"]},
                [], [], [], [r for r in _rr[3] if r["target"] == _qn],
                {"Shade", "R", "C", "D"})
            check(any(h["target"] == "unresolved:" + _head
                      and h["classification"] == "feature_head"
                      for h in _f2), "featkw: %s is feature_head" % _head)
            check(not any(e["target"] == "unresolved:" + _head
                          for e in _e2), "featkw: %s not a graph edge" % _head)
    with tempfile.TemporaryDirectory() as _ldir:
        os.makedirs(os.path.join(_ldir, "a"))
        os.makedirs(os.path.join(_ldir, "b"))
        open(os.path.join(_ldir, "a", "x.sysml"), "w",
             encoding="utf-8").write("package PA { part p :> PB::Q; }\n")
        open(os.path.join(_ldir, "b", "x.sysml"), "w",
             encoding="utf-8").write("package PB { part def Q; }\n")
        _ld = ad.analyze_tree(_ldir, os.path.join(_ldir, "o"),
                              level="file", exclude_stdlib=False,
                              formats="mermaid")
        check(sorted(n["label"] for n in _ld["file_nodes"])
              == ["a/x.sysml", "b/x.sysml"],
              "file-label-distinct: labels are distinct rel paths")
    with tempfile.TemporaryDirectory() as _sdd:
        for _bn in ("build", "node_modules", "venv", "dist"):
            os.makedirs(os.path.join(_sdd, _bn))
            open(os.path.join(_sdd, _bn, "g.sysml"), "w",
                 encoding="utf-8").write("package G%d { }\n" % len(_bn))
        os.makedirs(os.path.join(_sdd, "build-lib"))
        open(os.path.join(_sdd, "build-lib", "k.sysml"), "w",
             encoding="utf-8").write("package K1 { }\n")
        os.makedirs(os.path.join(_sdd, "Out"))
        open(os.path.join(_sdd, "Out", "o.sysml"), "w",
             encoding="utf-8").write("package K2 { }\n")
        open(os.path.join(_sdd, "top.sysml"), "w",
             encoding="utf-8").write("package Top { }\n")
        _sd = ad.analyze_tree(_sdd, os.path.join(_sdd, "o"),
                              level="package", exclude_stdlib=False,
                              formats="mermaid")
        check(_sd["metrics"]["files_scanned"] == 3,
              "skipdirs: only keepers scanned")

    def _w(root, name, text):
        with open(os.path.join(root, name), "w", encoding="utf-8",
                  newline="\n") as fh:
            fh.write(text + "\n")

    _CHK = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "..", "scripts", "check_outputs_agree.py")

    def _agree(d):
        return subprocess.run([sys.executable, _CHK, d],
                              capture_output=True, text=True)

    with tempfile.TemporaryDirectory() as _ud:
        _w(_ud, "e.sysml", "// nothing")
        _ue = ad.analyze_tree(_ud, os.path.join(_ud, "o"), level="package",
                              exclude_stdlib=False, formats="all")
        check(all(n["id"] != "pkg:<unpackaged>" for n in _ue["nodes"])
              and _ue["nodes"] == [],
              "unpackaged-node-conditional: empty tree has no nodes")
        check(_agree(os.path.join(_ud, "o")).returncode == 0,
              "checker: empty tree output passes")
    with tempfile.TemporaryDirectory() as _ud:
        _w(_ud, "p.sysml", "package P { }")
        _up = ad.analyze_tree(_ud, os.path.join(_ud, "o"), level="package",
                              exclude_stdlib=False, formats="all")
        _txt = json.dumps(_up) + open(os.path.join(_ud, "o",
                                                   "dependencies.mmd"),
                                      encoding="utf-8").read()
        check("pkg:<unpackaged>" not in _txt,
              "unpackaged-node-conditional: packaged tree has no node")
        check(_agree(os.path.join(_ud, "o")).returncode == 0,
              "checker: lone-node output passes")
    with tempfile.TemporaryDirectory() as _ud:
        _w(_ud, "u.sysml", "part def X :> Missing::Y;")
        _uu = ad.analyze_tree(_ud, os.path.join(_ud, "o"), level="package",
                              exclude_stdlib=False, formats="all")
        check(any(n["id"] == "pkg:<unpackaged>" for n in _uu["nodes"]),
              "unpackaged-node-conditional: edge-bearing tree has node")
        check(_agree(os.path.join(_ud, "o")).returncode == 0,
              "checker: unpackaged and unresolved-only output passes")

    with tempfile.TemporaryDirectory() as _ud:
        _w(_ud, "h.sysml", "package '<!--<script ' { part def H; }")
        _w(_ud, "i.sysml", "package 'a\"b' { part def Q; }")
        _w(_ud, "j.sysml", "package I { import '<!--<script '::*; import 'a\"b'::*; }")
        _ho = os.path.join(_ud, "o")
        ad.analyze_tree(_ud, _ho, level="package", exclude_stdlib=False,
                        formats="all")
        _raw = open(os.path.join(_ho, "dependencies.html"),
                    encoding="utf-8").read()
        _i = _raw.find("var DATA = ")
        _sl = _raw[_i + len("var DATA = "):]
        _pay, _end = json.JSONDecoder().raw_decode(_sl)
        _slice = _sl[:_end]
        print("html-escape-roundtrip counts: <!-- %d, </script %d"
              % (_slice.count("<!--"), _slice.count("</script")))
        check(_i >= 0 and _slice.count("<!--") == 0,
              "html-escape-roundtrip: no raw <!-- in payload slice")
        check(_slice.count("</script") == 0,
              "html-escape-roundtrip: no raw </script in payload slice")
        check("<!--<script " in [n["label"] for n in
                                 _pay["levels"]["package"]["nodes"]],
              "html-escape-roundtrip: label round-trips through JSON")
        _rest = _raw.replace(_slice, "")
        check(_rest.count("</script>") == _rest.count("<script") == 3,
              "html-escape-roundtrip: script tags balanced")
        check(_agree(_ho).returncode == 0,
              "checker: quoted-name hostile output passes")

    with tempfile.TemporaryDirectory() as _ud:
        _ao = os.path.join(_ud, "o")
        ad.analyze_tree(FIX, _ao, level="package", exclude_stdlib=False,
                        formats="dot")
        _dt = open(os.path.join(_ao, "dependencies.dot"),
                   encoding="utf-8").read()
        _bare = re.sub(r'"(?:[^"\\]|\\.)*"', "", _dt)
        print("dot braces: open %d close %d"
              % (_bare.count("{"), _bare.count("}")))
        check(_bare.count("{") == _bare.count("}")
              and _bare.rstrip().endswith("}"),
              "dot: brace balance and close")
    with tempfile.TemporaryDirectory() as _ud:
        _fo = os.path.join(_ud, "o")
        ad.analyze_tree(FIX, _fo, level="file", exclude_stdlib=False,
                        formats="all")
        check(_agree(_fo).returncode == 0,
              "dot: file-level checker pass")

    with tempfile.TemporaryDirectory() as _ud:
        _w(_ud, "b.sysml", "package A { package B { part def X; } }")
        _w(_ud, "u.sysml", "package U { part p :> B::X; }")
        _sn = ad.analyze_tree(_ud, os.path.join(_ud, "o"), level="package",
                              exclude_stdlib=False, formats="mermaid")
        check(any(e["source"] == "pkg:U" and e["target"] == "pkg:A::B"
                  for e in _sn["edges"]),
              "simple-name: B::X resolves pkg:A::B")
        check(not any(e["target"] == "unresolved:B" for e in _sn["edges"]),
              "simple-name: zero unresolved:B")
    with tempfile.TemporaryDirectory() as _ud:
        _w(_ud, "a.sysml", "package Utils { package SI { part def Z; } }")
        _w(_ud, "u.sysml", "package U { part p :> SI::m; }")
        _ss = ad.analyze_tree(_ud, os.path.join(_ud, "o"), level="package",
                              exclude_stdlib=False, formats="mermaid")
        check(any(e["target"] == "ext:SI" for e in _ss["edges"])
              and not any(e["target"] == "pkg:Utils::SI"
                          for e in _ss["edges"]),
              "simple-name-stdlib: SI::m resolves ext:SI")
    with tempfile.TemporaryDirectory() as _ud:
        _w(_ud, "a.sysml", "package A { package Parts { part def P; } }")
        _w(_ud, "b.sysml", "package B { package Parts { part def Q; } }")
        _w(_ud, "u.sysml", "package U { part p :> Parts::Part; }")
        _sp = ad.analyze_tree(_ud, os.path.join(_ud, "o"), level="package",
                              exclude_stdlib=False, formats="mermaid")
        check(any(e["target"] == "ext:Parts" for e in _sp["edges"])
              and not any("ambiguous" in w["message"]
                          for w in _sp["warnings"]),
              "simple-name-stdlib: two nested Parts resolve ext:Parts")

    for _order, _imps in (("forward", "import Data::*; import MetaData::*;"),
                          ("reverse", "import MetaData::*; import Data::*;")):
        with tempfile.TemporaryDirectory() as _ud:
            _w(_ud, "a.sysml", "package A { package Data { } "
                               "package MetaData { } }")
            _w(_ud, "b.sysml", "package B { package Data { } "
                               "package MetaData { } }")
            _w(_ud, "u.sysml", "package U { %s }" % _imps)
            _a3 = ad.analyze_tree(_ud, os.path.join(_ud, "o"),
                                  level="package", exclude_stdlib=False,
                                  formats="mermaid")
            _hw = sorted(w["message"].split("'")[1]
                         for w in _a3["warnings"]
                         if w["message"].startswith("ambiguous package name"))
            check(_hw == ["Data", "MetaData"],
                  "ambiguous3: %s order warns both heads once" % _order)

# --- import_forms.sysml (F-73): body, chained wildcard, multi-line filter,
# protected; every form gives an edge or a warning naming file and line ---
pkgs, imports, aliases, refs, warns, feats = parse("import_forms.sysml")
_ii = {(i["target"], i["visibility"], i["wildcard"]) for i in imports}
_rt = {r["target"] for r in refs}
check(("ImpDefs::*", "private", "member") in _ii
      and ("ImpScalars::Integer", "private", "none") in _ii,
      "import-body: body import recorded as import with its own target")
check("ImpScalars::Integer" not in _rt and "ImpAnn::Marker" not in _rt,
      "import-body: body import adds no reference edge")
_ic = [i for i in imports if i["target"] == "ImpNested::*::**"]
check(len(_ic) == 1 and _ic[0]["wildcard"] == "recursive"
      and _ic[0]["segments"] == ["ImpNested"],
      "import-chained-wildcard: A::*::** is recursive on A")
_if = [i for i in imports if i["target"] == "ImpAnn::**"]
check(len(_if) == 1 and _if[0]["wildcard"] == "recursive",
      "import-filter-multiline: filter over lines still records the import")
check(any(w["message"] == "filter package not evaluated: ImpAnn::**"
          for w in warns) and "ImpAnn::Marker" not in _rt,
      "import-filter-multiline: warns, filter text adds no reference")
check(("ImpDefs::*", "protected", "member") in _ii
      and ("ImpScalars::*", "public", "member") in _ii,
      "import-protected: protected and public read back")
_uw = ad.scan_text("package P {\n    import ;\n}\n", "u.sysml")[4]
check([w["message"] for w in _uw if "not recognised" in w["message"]]
      == ["line 2: import form not recognised, no edge recorded"]
      and all(w["file"] == "u.sysml" for w in _uw),
      "import-unrecognised: warning names file and line")
with tempfile.TemporaryDirectory() as _io:
    _id = ad.analyze_tree(FIX, os.path.join(_io, "o"), level="package",
                          exclude_stdlib=False, formats="json")
    _ie = {(e["source"], e["target"], e["kind"], e["visibility"],
            e["wildcard"]) for e in _id["edges"]}
    check(("pkg:ImpChain", "pkg:ImpNested", "import", "private",
           "recursive") in _ie
          and ("pkg:ImpBody", "pkg:ImpScalars", "import", "private",
               "none") in _ie
          and ("pkg:ImpProtected", "pkg:ImpDefs", "import", "protected",
               "member") in _ie
          and not any(e[0] == "pkg:ImpBody" and e[2] == "reference"
                      for e in _ie),
          "import-body: e2e edges carry kind, visibility, wildcard")
_pilot = os.environ.get("PILOT_DIR", "D:/GitHub/SysML-v2-Pilot-Implementation")
_pf = {"sysml/src/validation/01-Parts Tree/1a-Parts Tree.sysml": [27],
       "sysml/src/validation/15-Properties-Values-Expressions/"
       "15_10-Primitive Data Types.sysml": [8, 20, 36, 43],
       "sysml/src/examples/Simple Tests/ImportTest.sysml": [5],
       "kerml/src/examples/Simple Tests/Filtering.kerml": [34]}
if not os.path.isdir(_pilot):
    print("skip: import-pilot-census (no Pilot checkout at %s)" % _pilot)
else:
    for _rel, _lines in _pf.items():
        with open(os.path.join(_pilot, _rel), "rb") as _fh:
            _t = _fh.read().decode("utf-8-sig").replace("\r\n", "\n")
        _r = ad.scan_text(_t, _rel)
        _kw = len(re.findall(r"(?<![\w'])import\b", ad.build_shadow(_t)))
        _silent = [w for w in _r[4] if "not recognised" in w["message"]]
        check(_kw == len(_r[1]) and not _silent
              and set(_lines) <= {i["line"] for i in _r[1]},
              "import-pilot-census: %s lines %s all give an edge"
              % (os.path.basename(_rel), _lines))

# --- ref_forms.sysml (F-75): exact reference edges per form ---
_rd = tempfile.mkdtemp(prefix="rf_")
shutil.copy(os.path.join(FIX, "ref_forms.sysml"), _rd)
with tempfile.TemporaryDirectory() as _ro:
    _rj = ad.analyze_tree(_rd, _ro, level="package", exclude_stdlib=False,
                          formats="json")
shutil.rmtree(_rd, ignore_errors=True)
_re = {}
for _e in _rj["edges"]:
    if _e["kind"] == "reference":
        _re.setdefault(_e["source"], set()).add(
            (_e["target"], _e["wildcard"]))
check(_re.get("pkg:RfNoSpace") == {("pkg:RfLib", "none")},
      "ref-nospace-colon: `:X::Y` gives reference edge to X")
check(_re.get("pkg:RfSingle") == {("pkg:RfOther", "recursive"),
                                  ("pkg:RfLib", "member")},
      "ref-single-segment-wildcard: `expose X::**` and `X::*` give edges")
check(_re.get("pkg:RfGlobal") == {("pkg:RfOther", "none")},
      "ref-global-qualified: `$::X::Y` resolves like `X::Y`")
check(_re.get("pkg:RfTail") == {("pkg:RfLib::Sub", "member")},
      "ref-wildcard-tail: `X::Y::*` targets X::Y, not X")
check(len(_re) == 4 and not _rj["warnings"],
      "ref-forms: no other reference edges, no warnings")

# F-75 Pilot census: 15 occurrences (14 non-self edges) were dropped before
_rp = {"kerml/src/examples/Simple Tests/Scoping.kerml":
       [(35, "Objects::Object")],
       "sysml/src/examples/Simple Tests/MultiplicityTest.sysml":
       [(16, "ScalarValues::Integer")],
       "sysml/src/examples/Simple Tests/ViewTest.sysml": [(35, "P")],
       "sysml/src/examples/Vehicle Example/Annex_A_VehicleViews.sysml":
       [(788, "PartsTree")],
       "sysml/src/examples/Vehicle Example/"
       "SysML v2 Spec Annex A SimpleVehicleModel.sysml":
       [(390, "ActionDefinitions::GenerateTorque"),
        (1446, "ContextDefinitions::MissionContext"),
        (1450, "ContextDefinitions::Road"),
        (1451, "ContextDefinitions::Driver"),
        (1462, "ContextDefinitions::Passenger"), (1575, "PartsTree")],
       "sysml/src/training/42. Views/Views Example.sysml":
       [(12, "vehicle"), (25, "vehicle"), (30, "vehicle")],
       "sysml/src/validation/11-View and Viewpoint/"
       "11b-Safety and Security Feature Views.sysml":
       [(56, "vehicle"), (61, "vehicle")]}
if not os.path.isdir(_pilot):
    print("skip: ref-pilot-census (no Pilot checkout at %s)" % _pilot)
else:
    _seen = 0
    for _rel, _occ in _rp.items():
        with open(os.path.join(_pilot, _rel), "rb") as _fh:
            _t = _fh.read().decode("utf-8-sig").replace("\r\n", "\n")
        _got = {(r["line"], r["target"]) for r in ad.scan_text(_t, _rel)[3]}
        _seen += len(set(_occ) & _got)
        check(set(_occ) <= _got,
              "ref-pilot-census: %s lines %s give a reference"
              % (os.path.basename(_rel), [o[0] for o in _occ]))
    check(_seen == 15, "ref-pilot-census: 15 formerly dropped occurrences "
          "now appear (got %d)" % _seen)


with tempfile.TemporaryDirectory() as tmp:
    data = ad.analyze_tree(FIX, tmp, level="package",
                           exclude_stdlib=False, formats="mermaid")
    check(any(w["file"].endswith("broken.sysml") for w in data["warnings"]),
          "broken: warning names broken.sysml")
    check(os.path.exists(os.path.join(tmp, "dependencies.json")),
          "broken: outputs still written")
    nfx = len([f for f in os.listdir(FIX) if f.endswith(".sysml")])
    check(data["metrics"]["files_scanned"] == nfx,
          "broken: all %d fixtures scanned "
          "(got %d)" % (nfx, data["metrics"]["files_scanned"]))

print("NF=%d" % NF)
sys.exit(1 if NF else 0)
