# Copyright (c) 2026 Systems Researcher. See LICENSE.
# SPDX-License-Identifier: MIT
"""Assert rendered outputs agree with dependencies.json. Stdlib only.

Usage: python scripts/check_outputs_agree.py <output_dir> [--level package|file]
"""

import json
import os
import re
import sys


def gen_ids(nodes):
    return {n["id"]: "n%d" % i for i, n in enumerate(nodes)}


def need(out, name):
    path = os.path.join(out, name)
    if not os.path.exists(path):
        raise AssertionError("required output missing: " + name)
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def parse_metric_table(md):
    vals = {}
    for ln in md.splitlines():
        m = re.match(r"^\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|$", ln)
        if m:
            vals[m.group(1).strip()] = m.group(2).strip()
    return vals


def main(argv):
    out = argv[1] if len(argv) > 1 else "examples/qsysml-output"
    cli_level = None
    for i, a in enumerate(argv):
        if a == "--level" and i + 1 < len(argv):
            cli_level = argv[i + 1]
    with open(os.path.join(out, "dependencies.json"),
              encoding="utf-8") as fh:
        data = json.load(fh)
    level = data["run"].get("level", "package")
    if cli_level is not None and cli_level != level:
        raise AssertionError(
            "level mismatch: --level %s but JSON run.level %s"
            % (cli_level, level))
    fmt = data["run"].get("format", "all")
    sys.path.insert(0, os.path.join(os.path.dirname(
        os.path.abspath(__file__))))
    from render import select_graph
    excl = data["run"].get("exclude_stdlib", False)
    nodes, edges, cyc = select_graph(data, level, excl)
    # Independent recompute straight from JSON, no renderer code (F-48).
    _n = data["file_nodes"] if level == "file" else data["nodes"]
    _e = data["file_edges"] if level == "file" else data["edges"]
    _drop = {n["id"] for n in _n
             if excl and n.get("kind") == "external_stdlib"}
    _ni = sorted(n["id"] for n in _n if n["id"] not in _drop)
    _ei = sorted((e["source"], e["target"]) for e in _e
                 if e["source"] not in _drop and e["target"] not in _drop)
    assert sorted(n["id"] for n in nodes) == _ni, \
        "selected nodes differ from JSON recompute"
    assert sorted((e["source"], e["target"]) for e in edges) == _ei, \
        "selected edges differ from JSON recompute"
    assert sorted((n["id"], n.get("label", n["id"])) for n in nodes) == \
        sorted((n["id"], n.get("label", n["id"])) for n in _n
               if n["id"] not in _drop), \
        "selected labels differ from JSON recompute"
    assert sorted((n["id"], n.get("kind")) for n in nodes) == \
        sorted((n["id"], n.get("kind")) for n in _n
               if n["id"] not in _drop), \
        "selected kinds differ from JSON recompute"
    ids = gen_ids(nodes)
    want_mmd = fmt in ("all", "mermaid")
    for name in ("dependencies.mmd", "dependencies.md"):
        here = os.path.exists(os.path.join(out, name))
        if want_mmd and not here:
            raise AssertionError("required output missing: " + name)
        if not want_mmd and here:
            raise AssertionError("stale output for format %s: %s" % (fmt, name))
    want_dot = fmt in ("all", "dot")
    here = os.path.exists(os.path.join(out, "dependencies.dot"))
    if want_dot and not here:
        raise AssertionError("required output missing: dependencies.dot")
    if not want_dot and here:
        raise AssertionError("stale output for format %s: dependencies.dot"
                             % fmt)
    want_html = fmt in ("all", "html")
    here = os.path.exists(os.path.join(out, "dependencies.html"))
    if want_html and not here:
        raise AssertionError("required output missing: dependencies.html")
    if not want_html and here:
        raise AssertionError("stale output for format %s: dependencies.html"
                             % fmt)
    if want_mmd:
        mmd = need(out, "dependencies.mmd")
        m_edge = re.findall(r"^\s*(n\d+)\s*-->\s*(n\d+)", mmd, re.M)
        exp_edge = sorted((ids[e["source"]], ids[e["target"]]) for e in edges)
        assert sorted(m_edge) == exp_edge, "mmd edge multiset differs"
        assert mmd.splitlines()[0].strip() == "graph LR", \
            "mmd header direction differs"
        m_nodes = re.findall(r'^\s*(n\d+)\["(.*)"\]\s*$', mmd, re.M)
        assert sorted(n for n, _ in m_nodes) == sorted(ids.values()), \
            "mmd node id set differs"
        assert {i: l.replace("&quot;", '"') for i, l in m_nodes} == {
            ids[n["id"]]: n.get("label", n["id"]) for n in nodes}, \
            "mmd id-to-label mapping differs"
        ext_ids = {ids[n["id"]] for n in nodes
                   if n.get("kind") == "external_stdlib"}
        m_ext = re.search(r"^\s*class\s+([\w,]+)\s+external;", mmd, re.M)
        got_ext = set(m_ext.group(1).split(",")) if m_ext else set()
        assert got_ext == ext_ids, "mmd external class set differs"
        if ext_ids:
            assert re.search(r"^\s*classDef\s+external\b", mmd, re.M), \
                "mmd classDef external missing"
        if cyc:
            assert re.search(r"^\s*classDef\s+cycle\b", mmd, re.M), \
                "mmd classDef cycle missing"
        m_cyc = re.search(r"^\s*class\s+([\w,]+)\s+cycle;", mmd, re.M)
        got = set(m_cyc.group(1).split(",")) if m_cyc else set()
        assert got == {ids[i] for i in cyc}, "mmd cycle class set differs"
        md = need(out, "dependencies.md")
        vals = parse_metric_table(md)
        assert vals.get("nodes") == str(len(nodes)), \
            "md metric nodes differs"
        assert vals.get("edges") == str(len(edges)), \
            "md metric edges differs"
        assert vals.get("files scanned") == str(
            data["metrics"]["files_scanned"]), "md metric files differs"
        assert vals.get("packages found") == str(
            data["metrics"]["packages_found"]), "md metric packages differs"
        assert vals.get("unresolved targets") == str(
            data["metrics"]["unresolved_targets"]), "md metric unresolved differs"
        fence = re.findall(r"```mermaid\n(.*?)\n```", md, re.S)
        assert fence, "md mermaid fence missing"
        f_edge = re.findall(r"^\s*(n\d+)\s*-->\s*(n\d+)",
                            fence[0], re.M)
        assert sorted(f_edge) == sorted(m_edge), \
            "md embedded graph differs from mmd"
        f_nodes = re.findall(r'^\s*(n\d+)\["', fence[0], re.M)
        assert sorted(f_nodes) == sorted(ids.values()), \
            "md embedded node set differs from mmd"
        block = md.split("## Cycles", 1)[1] if "## Cycles" in md else ""
        listed = {ln[2:].strip() for ln in block.splitlines()
                  if ln.startswith("- ")}
        named = {n.get("qualified_name", n["id"]) for n in nodes
                 if n["id"] in cyc}
        assert listed == named, "md cycle list differs: %r vs %r" % (
            sorted(listed), sorted(named))
    if want_dot:
        dot = need(out, "dependencies.dot")
        _stripped = []
        _in_str = False
        _esc = False
        for _ch in dot:
            if _in_str:
                if _esc:
                    _esc = False
                elif _ch == "\\":
                    _esc = True
                elif _ch == '"':
                    _in_str = False
                _stripped.append(" ")
            else:
                if _ch == '"':
                    _in_str = True
                    _stripped.append(" ")
                else:
                    _stripped.append(_ch)
        _bare = "".join(_stripped)
        assert _bare.count("{") == _bare.count("}"), "dot brace mismatch"
        assert _bare.rstrip().endswith("}"), "dot missing closing brace"
        _depth = 0
        for _ch in _bare:
            if _ch == "{":
                _depth += 1
            elif _ch == "}":
                _depth -= 1
            assert _depth >= 0, "dot brace order"
        _rl = [ln.strip() for ln in dot.splitlines() if ln.strip()]
        assert any(ln == "rankdir=LR;" for ln in _rl[1:3]), "dot rankdir missing or not LR"

        assert dot.startswith("digraph"), "dot header missing"
        Q = r'"((?:[^"\\]|\\.)*)"'

        def unq(s):
            return re.sub(r'\\(["\\])', r'\1', s)

        stmts = re.findall(r'^\s*' + Q + r'(?:\s*\[(.*)\])?;\s*$', dot, re.M)
        d_nodes = {unq(n) for n, _ in stmts}
        assert d_nodes == {n["id"] for n in nodes}, \
            "dot node set differs: %r vs %r" % (
                sorted(d_nodes), sorted(n["id"] for n in nodes))
        labels = {}
        for n, attrs in stmts:
            m = re.match(r'label=' + Q, attrs)
            if m:
                labels[unq(n)] = unq(m.group(1))
        for n in nodes:
            if level == "package":
                assert n["id"] in labels, "dot label missing for " + n["id"]
            if n["id"] in labels:
                assert labels[n["id"]] == n.get("label", n["id"]), \
                    "dot label differs for " + n["id"]
        attr_of = {unq(n): attrs for n, attrs in stmts}
        for n in nodes:
            if n["id"] in cyc:
                assert "color=red" in attr_of[n["id"]], \
                    "dot cycle style missing for " + n["id"]
        lone_kinds = ("external_stdlib", "unresolved", "unpackaged")
        clusterable = {n["id"] for n in nodes
                       if level == "file" or n.get("kind") not in lone_kinds}
        clusters = re.findall(r"subgraph\s+cluster_\d+\s*\{", dot)
        assert (len(clusters) >= 1) == bool(clusterable), \
            "dot clusters presence differs"
        seen = []
        for m in re.finditer(r"subgraph\s+cluster_\d+\s*\{([^{}]*)\}",
                            dot, re.S):
            inside = {unq(x) for x in re.findall(
                r'^\s*' + Q, m.group(1), re.M)}
            assert inside, "dot cluster empty"
            assert inside <= d_nodes, "dot cluster node outside set"
            seen.extend(inside)
        assert sorted(seen) == sorted(clusterable), \
            "dot cluster membership differs"
        d_edge = [(unq(a), unq(b)) for a, b in re.findall(
            r'^\s*' + Q + r'\s*->\s*' + Q, dot, re.M)]
        exp = sorted((e["source"], e["target"]) for e in edges)
        assert sorted(d_edge) == exp, "dot edge multiset differs"
    if want_html:
        html = need(out, "dependencies.html")
        i = html.find("var DATA = ")
        assert i >= 0, "html payload anchor missing"
        raw = html[i + len("var DATA = "):]
        payload, _ = json.JSONDecoder().raw_decode(raw)
        assert payload["run_level"] == data["run"].get("level"), \
            "html run_level differs"
        assert payload["exclude_stdlib"] == data["run"].get(
            "exclude_stdlib", False), "html exclude_stdlib differs"
        assert set(payload["levels"]) == {"package", "file"}, \
            "html payload levels wrong"
        for lvl in ("package", "file"):
            g = payload["levels"][lvl]
            sn, se, sc = select_graph(data, lvl, False)
            assert {n["id"] for n in g["nodes"]} == \
                {n["id"] for n in sn}, "html %s node set differs" % lvl
            assert sorted((e["source"], e["target"], e["kind"], e["count"])
                          for e in g["edges"]) == \
                sorted((e["source"], e["target"], e["kind"], e["count"])
                       for e in se), \
                "html %s edge multiset differs" % lvl
            keys = ("kind", "label", "scc_id", "in_cycle")
            assert {n["id"]: [n.get(k) for k in keys] for n in g["nodes"]} \
                == {n["id"]: [n.get(k) for k in keys] for n in sn}, \
                "html %s node attributes differ" % lvl
            assert g["dsm_order"] == data["dsm_order"][lvl], \
                "html %s dsm_order differs" % lvl
            assert set(g["cycle_nodes"]) == sc, \
                "html %s cycle set differs" % lvl
            assert sorted(n.get("kind") or "" for n in g["nodes"]) == \
                sorted(n.get("kind") or "" for n in sn), \
                "html %s kind multiset differs" % lvl
            assert sorted(n.get("label", n["id"]) for n in g["nodes"]) == \
                sorted(n.get("label", n["id"]) for n in sn), \
                "html %s label multiset differs" % lvl
            sm = {n["id"]: n.get("scc_id") for n in sn}
            assert g["scc"] == sm, "html %s scc map differs" % lvl
        assert payload["unresolved"] == data["unresolved"], \
            "html unresolved differs"
        assert '"backward"' in raw[_:], "html dsm feedback class missing"
    print("agree ok: %d nodes, %d edges, %d cycle nodes (%s)" % (
        len(nodes), len(edges), len(cyc), level))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
