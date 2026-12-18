# Copyright (c) 2026 Systems Researcher. See LICENSE.
# SPDX-License-Identifier: MIT
"""Renderers: select graph slice, write Mermaid, DOT, HTML. Stdlib only."""

import json
import os

TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "..", "templates", "dashboard.html")
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      "..", "assets")


def select_graph(data, level="package", exclude_stdlib=False):
    """Return (nodes, edges, cycle_ids) for level; assert endpoint closure."""
    if level == "file":
        nodes = list(data["file_nodes"])
        edges = [{"source": e["source"], "target": e["target"],
                  "kind": "/".join(e["kinds"]), "count": e["count"]}
                 for e in data["file_edges"]]
        cyc = set()
        for c in data["cycles"]["file"]:
            cyc.update(c["nodes"])
    else:
        nodes = list(data["nodes"])
        edges = [{"source": e["source"], "target": e["target"],
                  "kind": e["kind"], "visibility": e.get("visibility"),
                  "wildcard": e.get("wildcard"), "count": e.get("count", 1)}
                 for e in data["edges"]]
        cyc = set()
        for c in data["cycles"]["package"]:
            cyc.update(c["nodes"])
    by_id = {n["id"] for n in nodes}
    for e in edges:
        assert e["source"] in by_id, "edge source missing: " + e["source"]
        assert e["target"] in by_id, "edge target missing: " + e["target"]
    if exclude_stdlib:
        drop = {n["id"] for n in nodes if n.get("kind") == "external_stdlib"}
        nodes = [n for n in nodes if n["id"] not in drop]
        edges = [e for e in edges
                 if e["source"] not in drop and e["target"] not in drop]
        cyc -= drop
    return nodes, edges, cyc


def _node_ids(nodes):
    return {n["id"]: "n%d" % i for i, n in enumerate(nodes)}


def write_mermaid(data, out, level="package", exclude_stdlib=False):
    nodes, edges, cyc = select_graph(data, level, exclude_stdlib)
    ids = _node_ids(nodes)
    lines = ["graph LR"]
    for n in nodes:
        lines.append('    %s["%s"]' % (ids[n["id"]],
                                       n.get("label", n["id"]).replace(
                                           '"', "&quot;")))
    for e in edges:
        lines.append("    %s --> %s" % (ids[e["source"]], ids[e["target"]]))
    if cyc:
        lines.append("    classDef cycle fill:#fdd,stroke:#c00;")
        lines.append("    class %s cycle;" % ",".join(
            ids[i] for i in sorted(cyc) if i in ids))
    std = [ids[n["id"]] for n in nodes
           if n.get("kind") == "external_stdlib" and n["id"] in ids]
    if std:
        lines.append("    classDef external stroke-dasharray:5 5;")
        lines.append("    class %s external;" % ",".join(sorted(std)))
    with open(os.path.join(out, "dependencies.mmd"), "w",
              encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    cyc_names = sorted({n.get("qualified_name", n["id"])
                        for n in nodes if n["id"] in cyc})
    md = ["# Dependencies (%s level)" % level, "",
          "| metric | value |", "|---|---|"]
    md.append("| files scanned | %d |" % data["metrics"]["files_scanned"])
    md.append("| packages found | %d |" % data["metrics"]["packages_found"])
    md.append("| nodes | %d |" % len(nodes))
    md.append("| edges | %d |" % len(edges))
    md.append("| unresolved targets | %d |"
              % data["metrics"]["unresolved_targets"])
    md += ["", "```mermaid"] + lines + ["```", "", "## Cycles"]
    if cyc_names:
        md += ["- %s" % c for c in cyc_names]
    else:
        md.append("None.")
    with open(os.path.join(out, "dependencies.md"), "w",
              encoding="utf-8") as fh:
        fh.write("\n".join(md) + "\n")


def _esc_dot(s):
    """Escape for a quoted DOT string: backslash first, then quote."""
    return s.replace("\\", "\\\\").replace('"', '\\"')


def write_dot(data, out, level="package", exclude_stdlib=False):
    nodes, edges, cyc = select_graph(data, level, exclude_stdlib)
    L = ['digraph dependencies {', '  rankdir=LR;']
    by_id = {n["id"]: n for n in nodes}
    if level == "file":
        groups = {}
        for n in nodes:
            top = (n.get("packages") or ["unpackaged"])[0].split("::")[0]
            groups.setdefault(top, []).append(n["id"])
        for i, (g, ids_) in enumerate(sorted(groups.items())):
            L.append('  subgraph cluster_%d { label="%s";'
                     % (i, _esc_dot(g)))
            for nid in sorted(ids_):
                style = (' [color=red, style=filled, fillcolor="#ffdddd"]'
                         if nid in cyc else "")
                L.append('    "%s"%s;' % (_esc_dot(nid), style))
            L.append("  }")
    else:
        clusters = {}
        lone = []
        for n in nodes:
            if n.get("kind") in ("external_stdlib", "unresolved",
                                 "unpackaged"):
                lone.append(n)
                continue
            f = (n.get("file") or "nofile").replace("/", "_").replace(
                ".", "_").replace("-", "_")
            clusters.setdefault(f or "nofile", []).append(n)
        for i, (cname, ns) in enumerate(sorted(clusters.items())):
            rep = ns[0].get("file") or cname
            L.append('  subgraph cluster_%d { label="%s";'
                     % (i, _esc_dot(rep)))
            for n in sorted(ns, key=lambda d: d["id"]):
                style = (', color=red, style=filled, fillcolor="#ffdddd"'
                         if n["id"] in cyc else "")
                L.append('    "%s" [label="%s"%s];'
                         % (_esc_dot(n["id"]),
                            _esc_dot(n.get("label", n["id"])),
                            style))
            L.append("  }")
        for n in sorted(lone, key=lambda d: d["id"]):
            style = (', color=red, style=filled, fillcolor="#ffdddd"'
                     if n["id"] in cyc else "")
            L.append('  "%s" [label="%s"%s];'
                     % (_esc_dot(n["id"]),
                        _esc_dot(n.get("label", n["id"])), style))
    for e in edges:
        if e["source"] not in by_id or e["target"] not in by_id:
            continue
        L.append('  "%s" -> "%s";' % (_esc_dot(e["source"]),
                                      _esc_dot(e["target"])))
    L.append("}")
    with open(os.path.join(out, "dependencies.dot"), "w",
              encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")


def _load(rel):
    with open(os.path.join(ASSETS, rel), encoding="utf-8") as fh:
        return fh.read()


def write_html(data, out, level="package", exclude_stdlib=False):
    by_level = {}
    for lvl in ("package", "file"):
        nodes, edges, cyc = select_graph(data, lvl, False)
        by_level[lvl] = {"nodes": nodes, "edges": edges,
                         "cycle_nodes": sorted(cyc),
                         "dsm_order": data["dsm_order"][lvl],
                         "scc": {n["id"]: n.get("scc_id") for n in nodes}}
    with open(TEMPLATE, encoding="utf-8") as fh:
        tpl = fh.read()
    assert tpl.count("__CY_JS__") == 1
    assert tpl.count("__DAGRE_JS__") == 1
    assert tpl.count("__DATA_JSON__") == 1
    payload = {"run_level": level, "exclude_stdlib": exclude_stdlib,
               "levels": by_level, "unresolved": data["unresolved"],
               "target": data["run"]["target"],
               "files": data["metrics"]["files_scanned"]}
    js = json.dumps(payload, ensure_ascii=False)
    js = js.replace("</", "<\\/")
    js = js.replace("<!--", "\\u003c!--")
    js = js.replace(" ", "\\u2028").replace(" ", "\\u2029")
    html = tpl.replace("__CY_JS__", _load("cytoscape.min.js"))
    html = html.replace("__DAGRE_JS__", _load("cytoscape-dagre.min.js"))
    html = html.replace("__DATA_JSON__", js)
    assert html.count("</script") == tpl.count("<script")
    with open(os.path.join(out, "dependencies.html"), "w",
              encoding="utf-8") as fh:
        fh.write(html)
