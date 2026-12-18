# Copyright (c) 2026 Systems Researcher. See LICENSE.
# SPDX-License-Identifier: MIT
"""Scan a SysML v2 source tree and compute file/package dependencies.

Usage: python scripts/analyze_deps.py <target_dir> [--out DIR] [--level ...]
See SKILL.md for the full contract. Standard library only.
"""

import argparse
import bisect
import datetime
import heapq
import json
import os
import re
import shutil
import sys
import tempfile
import webbrowser
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render

TOOL_VERSION = "1.0.2"
TOOL_NAME = "sysmlv2-dependency-visualizer"

# 97 top-level package names from SysML-v2-Pilot-Implementation (local checkout, path omitted):
# sysml.library, commit 17dc029bf70daeaeccd77eb8f9c5b9ee530a8f43, 2026-09-23.
# One-off census (not shipped): line-anchored `package X {` or `package X;`.
# Runtime never reads the library.
STDLIB_PACKAGES = frozenset([
    "Actions", "Allocations", "AnalysisCases", "AnalysisTooling",
    "Attributes", "Base", "BaseFunctions", "BooleanFunctions",
    "Calculations", "Cases", "CausationConnections", "CauseAndEffect",
    "Clocks", "CollectionFunctions", "Collections", "ComplexFunctions",
    "Connections", "Constraints", "ControlFunctions", "ControlPerformances",
    "Core", "DataFunctions", "DerivationConnections",
    "FeatureReferencingPerformances", "Flows", "ISQ", "ISQAcoustics",
    "ISQAtomicNuclear", "ISQBase", "ISQCharacteristicNumbers",
    "ISQChemistryMolecular", "ISQCondensedMatter", "ISQElectromagnetism",
    "ISQInformation", "ISQLight", "ISQMechanics", "ISQSpaceTime",
    "ISQThermodynamics", "ImageMetadata", "IntegerFunctions", "Interfaces",
    "Items", "KerML", "Kernel", "Links", "MeasurementRefCalculations",
    "MeasurementReferences", "Metadata", "Metaobjects", "ModelingMetadata",
    "NaturalFunctions", "NumericalFunctions", "Objects", "Observation",
    "OccurrenceFunctions", "Occurrences", "ParametersOfInterestMetadata",
    "Parts", "Performances", "Ports", "Quantities", "QuantityCalculations",
    "RationalFunctions", "RealFunctions", "RequirementDerivation",
    "Requirements", "RiskMetadata", "Root", "SI", "SIPrefixes",
    "SampledFunctions", "ScalarFunctions", "ScalarValues",
    "SequenceFunctions", "ShapeItems", "SpatialFrames", "SpatialItems",
    "StandardViewDefinitions", "StatePerformances",
    "StateSpaceRepresentation", "States", "StringFunctions", "SysML",
    "Systems", "TensorCalculations", "Time", "TradeStudies", "Transfers",
    "TransitionPerformances", "TrigFunctions", "Triggers", "UseCases",
    "VectorCalculations", "VectorFunctions", "VectorValues",
    "VerificationCases", "Views",
])

SCAN_EXTS = (".sysml", ".kerml")
OUTPUT_NAMES = ("dependencies.json", "dependencies.mmd", "dependencies.md",
                "dependencies.dot", "dependencies.html")
SKIP_DIRS = frozenset({"build", "dist", "target", "out", "node_modules", "__pycache__", "venv", ".venv"})

_NAME = (r"(?:[A-Za-z_][A-Za-z0-9_]*|'[^'\\\n]*(?:\\.[^'\\\n]*)*')")
_QNAME = _NAME + r"(?:::" + _NAME + r")*"
_PKG_RE = re.compile(
    r"\b(library\s+)?package\s*(?:<[^<>]*>\s*)?(" + _NAME + r")\s*([;{])")
_IMPORT_RE = re.compile(
    r"\b(private|public|protected)?\s*import\s+(all\s+)?(" + _QNAME
    + r")(::\*::\*\*|::\*\*|::\*)?(\s*\[[^;{]*\])?\s*([;{])")
_IMPORT_KW_RE = re.compile(r"(?<![\w'])import\b(?!')")
_ALIAS_RE = re.compile(
    r"\balias\s*(?:<[^<>]*>\s*)?(" + _NAME + r")\s+(?:for\s+)?("
    + _QNAME + r")\s*[;{]")
_REF_RE = re.compile(
    r"(?<!\w)(?<!::)(?:\$::)?(" + _NAME + r"(?:::" + _NAME + r")*)"
    r"(?:::(\*\*|\*))?")
_FEATURE_RE = re.compile(
    r"\b(?:abstract\s+)?(part|action|item|attribute|port|connection|state|"
    r"calc|viewpoint|view|requirement|use\s+case|case|analysis|"
    r"verification|interface|flow|transition|concern|individual|"
    r"occurrence|metadata|enum|datatype|constraint)(?:\s+def)?\s+(" + _NAME + r")")


def build_shadow(text):
    """Blank comments and strings, keep newlines and offsets."""
    out = list(text)
    n = len(text)
    i = 0
    while i < n:
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            for k in range(i, j):
                if out[k] != "\n":
                    out[k] = " "
            i = j
        elif text.startswith("//*", i):
            j = text.find("*/", i + 3)
            j = n if j < 0 else j + 2
            for k in range(i, j):
                if out[k] != "\n":
                    out[k] = " "
            i = j
        elif text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            for k in range(i, j):
                out[k] = " "
            i = j
        elif text[i] == '"':
            j = i + 1
            while j < n:
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == '"':
                    j += 1
                    break
                if text[j] == "\n":
                    break
                j += 1
            for k in range(i, min(j, n)):
                if out[k] != "\n":
                    out[k] = " "
            i = j
        elif text[i] == "'":
            j = i + 1
            closed = False
            while j < n:
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == "'":
                    j += 1
                    closed = True
                    break
                if text[j] == "\n":
                    break
                j += 1
            i = j if closed else i + 1
        else:
            i += 1
    return "".join(out)


def clean_name(token):
    if token.startswith("'"):
        return re.sub(r"\\(.)", r"\1", token[1:-1])
    return token


def split_qname(qname):
    """Split qualified name; return (segments, wildcard)."""
    wildcard = "none"
    if qname.endswith("::*::**"):
        wildcard, qname = "recursive", qname[:-7]
    elif qname.endswith("::**"):
        wildcard, qname = "recursive", qname[:-4]
    elif qname.endswith("::*"):
        wildcard, qname = "member", qname[:-3]
    parts = [clean_name(p) for p in qname.split("::")]
    return [p for p in parts if p != ""], wildcard


def line_of(offsets, pos):
    return bisect.bisect_right(offsets, pos)

def scan_text(text, rel):
    """Scan one file's text; return (packages, imports, aliases, refs, warns)."""
    warns = []
    offsets = [m.start() for m in re.finditer(r"^", text, re.M)]
    shadow = build_shadow(text)
    excluded = []
    raw_pkgs = []
    for m in _PKG_RE.finditer(shadow):
        lib = bool(m.group(1))
        name = clean_name(m.group(2))
        delim = m.group(3)
        ln = line_of(offsets, m.start())
        excluded.append((m.start(), m.end()))
        if delim == ";":
            raw_pkgs.append({"name": name, "library": lib, "body": False,
                             "line": ln, "open": m.start(),
                             "close": m.start()})
        else:
            raw_pkgs.append({"name": name, "library": lib, "body": True,
                             "line": ln, "open": m.end() - 1, "close": -1})
    depth = 0
    open_stack = []
    unclosed = []
    for p in raw_pkgs:
        if p["body"]:
            unclosed.append(p)
    for idx, ch in enumerate(shadow):
        if ch == "{":
            depth += 1
            open_stack.append(idx)
            for p in unclosed:
                if p["open"] == idx:
                    p["depth"] = depth
        elif ch == "}":
            if open_stack:
                open_stack.pop()
                for p in unclosed:
                    if p.get("depth") == depth and p["close"] < 0:
                        p["close"] = idx
            else:
                warns.append({"file": rel,
                              "message": "unbalanced closing brace"})
            depth = max(0, depth - 1)
    for p in raw_pkgs:
        if p["body"] and p["close"] < 0:
            p["close"] = len(shadow)
            warns.append({"file": rel, "message":
                          "package '%s' line %d missing closing brace; "
                          "treated as end of file" % (p["name"], p["line"])})
    chain = []
    for p in raw_pkgs:
        while chain and chain[-1]["close"] <= p["open"]:
            chain.pop()
        if p["body"]:
            qualif = "::".join([c["name"] for c in chain] + [p["name"]])
            p["qualified_name"] = qualif
            chain.append(p)
        else:
            prefix = "::".join([c["name"] for c in chain])
            p["qualified_name"] = (prefix + "::" + p["name"]
                                   if prefix else p["name"])
    packages = []
    for p in raw_pkgs:
       packages.append({"qualified_name": p["qualified_name"],
                         "name": p["name"],
                         "open": p["open"], "close": p["close"],
                         "parent": ("::".join(
                             p["qualified_name"].split("::")[:-1]) or None),
                         "file": rel, "line": p["line"],
                         "library": p["library"], "body": p["body"]})
    features = set()
    for m in _FEATURE_RE.finditer(shadow):
        features.add(clean_name(m.group(2)))
    imports = []
    for m in _IMPORT_RE.finditer(shadow):
        vis = m.group(1) if m.group(1) else "unspecified"
        allkw = bool(m.group(2) and m.group(2).strip())
        tgt = m.group(3) + (m.group(4) or "")
        filt = m.group(5)
        segs, wild = split_qname(tgt)
        if filt:
            warns.append({"file": rel, "message":
                          "filter package not evaluated: %s" % tgt})
            if wild == "none":
                wild = "member"
        elif allkw and wild == "none":
            wild = "member"
        end = m.end()
        if m.group(6) == "{":
            depth, k = 1, end
            while k < len(shadow) and depth:
                depth += (shadow[k] == "{") - (shadow[k] == "}")
                k += 1
            end = k
        excluded.append((m.start(), end))
        imports.append({"target": tgt, "segments": segs, "wildcard": wild,
                        "visibility": vis, "all": allkw,
                        "line": line_of(offsets, m.start()),
                        "offset": m.start()})
    for m in _IMPORT_KW_RE.finditer(shadow):
        if not any(a <= m.start() < b for (a, b) in excluded):
            warns.append({"file": rel, "message":
                          "line %d: import form not recognised, no edge "
                          "recorded" % line_of(offsets, m.start())})
    aliases = []
    for m in _ALIAS_RE.finditer(shadow):
        aname = clean_name(m.group(1))
        tgt = m.group(2)
        segs, _w = split_qname(tgt)
        ln = line_of(offsets, m.start())
        excluded.append((m.start(), m.end()))
        enc = None
        for p in raw_pkgs:
            if (p["body"] and p["open"] < m.start() < p["close"]):
                enc = p["qualified_name"]
        aliases.append({"name": aname, "target": tgt, "segments": segs,
                        "line": ln, "enclosing": enc, "offset": m.start()})
    amap = {}
    for a in aliases:
        amap.setdefault(a["name"], a["target"])
    refs = []
    excluded_sorted = sorted(excluded)
    for m in _REF_RE.finditer(shadow):
        pos = m.start()
        skip = False
        for (a, b) in excluded_sorted:
            if a <= pos < b:
                skip = True
                break
            if a > pos:
                break
        if skip:
            continue
        full = m.group(1)
        wild = "recursive" if m.group(2) == "**" else (
            "member" if m.group(2) == "*" else "none")
        if wild == "none" and "::" not in full:
            continue
        tgt = full
        segs, _w = split_qname(tgt)
        if not segs:
            continue
        ln = line_of(offsets, pos)
        enc = None
        for p in raw_pkgs:
            if p["body"] and p["open"] < pos < p["close"]:
                enc = p["qualified_name"]
        refs.append({"target": tgt, "segments": segs, "wildcard": wild,
                     "line": ln, "enclosing": enc, "offset": pos,
                     "alias_sub": False})
    resolved_refs = []
    for r in refs:
        r2 = dict(r)
        head0 = r["segments"][0]
        if head0 in amap:
            tsegs, _w0 = split_qname(amap[head0])
            if tsegs and tsegs[0] != head0:
                r2["target_resolved_segments"] = tsegs + r["segments"][1:]
                r2["alias_sub"] = True
        resolved_refs.append(r2)
    return packages, imports, aliases, resolved_refs, warns, features

def resolve_one(rel, decl_map, single_names, features, item, warns=None, lastseg=None):
    """Resolve one import/alias/ref item; return edge dict or None."""
    segs = list(item.get("target_resolved_segments", item["segments"]))
    if not segs:
        return None
    wildcard = item.get("wildcard", "none")
    kind = item.get("kind", "reference")
    orig_target = item.get("target_written", item["target"])
    head = segs[0]
    classification = None
    full = "::".join(segs)
    if len(segs) > 1 and full in decl_map:
        node = "pkg:" + full
    else:
        cands = [c for c in ("::".join(segs[:k])
               for k in range(len(segs), 0, -1)) if c in decl_map]
        top = cands[0] if cands else None
        if top is not None:
            node = "pkg:" + top
            head = top.split("::")[0]
        elif head in single_names and len(single_names[head]) == 1:
            node = "pkg:" + next(iter(single_names[head]))
        elif head in single_names:
            classification = "missing_package"
            node = "unresolved:" + head
            if warns is not None and not any(
                    w.get("file") == rel and w.get("message", "").startswith("ambiguous package name '"+head+"':")
                    for w in warns):
                _qs = sorted(single_names[head])
                _fs = sorted({f for _q in _qs for f in decl_map.get(_q, [])})
                warns.append({"file": rel, "message":
                              "ambiguous package name '%s': declared in files %s (%s); "
                              "treated as unresolved" % (head, ", ".join(_fs), ", ".join(_qs))})
        elif head in STDLIB_PACKAGES:
            classification = "external_stdlib"
            node = "ext:" + head
        elif lastseg is not None and head in lastseg and len(lastseg[head]) == 1:
            node = "pkg:" + lastseg[head][0]
        elif lastseg is not None and head in lastseg:
            classification = "missing_package"
            node = "unresolved:" + head
            if warns is not None and not any(
                    w.get("file") == rel and w.get("message", "").startswith("ambiguous package name '"+head+"':")
                    for w in warns):
                _lq = sorted(lastseg[head])
                _lf = sorted({f for _q in _lq for f in decl_map.get(_q, [])})
                warns.append({"file": rel, "message":
                              "ambiguous package name '%s': declared in files %s (%s); "
                              "treated as unresolved" % (head, ", ".join(_lf), ", ".join(_lq))})
        elif head in features:
            return {"feature_head_only": True,
                    "target": "unresolved:" + head,
                    "classification": "feature_head",
                    "target_raw": orig_target, "source_file": rel,
                    "locations": [{"file": rel, "line": item["line"]}],
                    "kind": kind}
        else:
            classification = "missing_package"
            node = "unresolved:" + head
    src = item.get("enclosing") or "<unpackaged>"
    if node.startswith("pkg:"):
        if node == "pkg:" + src and kind == "reference":
            return None
    edge = {"source": "pkg:" + src, "target": node,
            "target_raw": orig_target, "kind": kind,
            "visibility": item.get("visibility"),
            "wildcard": wildcard, "source_file": rel,
            "target_files": [], "count": 1,
            "locations": [{"file": rel, "line": item["line"]}]}
    if node.startswith("pkg:"):
        edge["target_files"] = sorted(decl_map.get(node[4:], []))
    if classification:
        edge["classification"] = classification
    if node.startswith("ext:"):
        edge["classification"] = "external_stdlib"
    return edge

def resolve_targets(rel, decl_map, pkgs, imports, aliases, refs, features,
                      warns=None):
    """Resolve all items of one file into (graph edges, feature hits)."""
    amap2 = {}
    for _a in aliases:
        amap2.setdefault(_a["name"], _a["target"])
    single = {}
    lastseg = {}
    for _q in decl_map:
        lastseg.setdefault(_q.split("::")[-1], []).append(_q)
    for q in decl_map:
        single.setdefault(q.split("::")[0], {})[q] = True
    raw = []
    feat = []
    for imp in imports:
        item = dict(imp)
        item["kind"] = "import"
        item["target_written"] = item["target"]
        _h0 = item["segments"][0] if item["segments"] else None
        if _h0 in amap2:
            _ts, _ = split_qname(amap2[_h0])
            if _ts and _ts[0] != _h0:
                item["segments"] = _ts + item["segments"][1:]
                item["target"] = "::".join(item["segments"])
        item["enclosing"] = enclosing_of(pkgs, imp["offset"])
        e = resolve_one(rel, decl_map, single, features, item, warns, lastseg)
        if e is not None:
            if e.get("feature_head_only"):
                feat.append(e)
            else:
                raw.append(e)
    for a in aliases:
        item = {"target": a["target"], "segments": a["segments"],
                "wildcard": "none", "kind": "alias", "visibility": None,
                "line": a["line"], "enclosing": a["enclosing"]}
        item["target_written"] = item["target"]
        _ah = item["segments"][0] if item["segments"] else None
        if _ah in amap2 and amap2[_ah] != _ah:
            _as, _ = split_qname(amap2[_ah])
            if _as:
                item["segments"] = _as + item["segments"][1:]
                item["target"] = "::".join(item["segments"])
        e = resolve_one(rel, decl_map, single, features, item, warns, lastseg)
        if e is not None:
            if e.get("feature_head_only"):
                feat.append(e)
            else:
                e["alias_name"] = a["name"]
                raw.append(e)
    for r in refs:
        item = dict(r)
        item["kind"] = "reference"
        e = resolve_one(rel, decl_map, single, features, item, warns, lastseg)
        if e is not None:
            if e.get("feature_head_only"):
                feat.append(e)
            else:
                raw.append(e)
    return raw, feat


def enclosing_of(pkgs, pos):
    best = None
    for p in pkgs:
        if p["body"] and p["open"] < pos < p["close"]:
            if best is None or p["open"] > best["open"]:
                best = p
    return best["qualified_name"] if best else None


def aggregate(raw_edges):
    """Aggregate raw edges by (source, target, kind, visibility, wildcard)."""
    agg = {}
    for e in raw_edges:
        key = (e["source"], e["target"], e["kind"], e["visibility"],
               e["wildcard"])
        if key not in agg:
            agg[key] = dict(e)
            agg[key]["locations"] = list(e["locations"])
        else:
            agg[key]["count"] += 1
            agg[key]["locations"].append(e["locations"][0])
    return sorted(agg.values(),
                  key=lambda d: (str(d["source"]), d["target"], d["kind"]))


def build_adj(edges, nodes):
    adj = {n: set() for n in nodes}
    for e in edges:
        if e["source"] and e["target"] in adj and e["source"] in adj:
            adj[e["source"]].add(e["target"])
    return adj


def tarjan_scc(adj):
    """Iterative Tarjan; return list of SCCs (each sorted node list)."""
    index_of = {}
    low = {}
    on_stack = set()
    stack = []
    result = []
    counter = [0]
    for root in sorted(adj):
        if root in index_of:
            continue
        work = [(root, iter(sorted(adj[root])))]
        index_of[root] = low[root] = counter[0]
        counter[0] += 1
        stack.append(root)
        on_stack.add(root)
        while work:
            node, it = work[-1]
            advanced = False
            for nxt in it:
                if nxt not in index_of:
                    index_of[nxt] = low[nxt] = counter[0]
                    counter[0] += 1
                    stack.append(nxt)
                    on_stack.add(nxt)
                    work.append((nxt, iter(sorted(adj.get(nxt, ())))))
                    advanced = True
                    break
                elif nxt in on_stack:
                    low[node] = min(low[node], index_of[nxt])
            if advanced:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
            if low[node] == index_of[node]:
                comp = []
                while True:
                    w = stack.pop()
                    on_stack.discard(w)
                    comp.append(w)
                    if w == node:
                        break
                result.append(sorted(comp))
    return result


def scc_map(adj):
    comp_of = {}
    cyclic = set()
    for i, comp in enumerate(tarjan_scc(adj)):
        for n in comp:
            comp_of[n] = i
        if len(comp) > 1 or (comp and comp[0] in adj.get(comp[0], set())):
            cyclic.update(comp)
    return comp_of, cyclic


def find_cycles(adj):
    sccs = tarjan_scc(adj)
    cycles = []
    for comp in sccs:
        if len(comp) > 1:
            cycles.append({"nodes": comp, "self_loop": False})
        if len(comp) == 1 and comp[0] in adj.get(comp[0], set()):
            cycles.append({"nodes": comp, "self_loop": True})
    for n, tgts in adj.items():
        if n in tgts and not any(c["nodes"] == [n] for c in cycles):
            cycles.append({"nodes": [n], "self_loop": True})
    cycles.sort(key=lambda c: c["nodes"])
    return cycles


def dsm_order(adj):
    """Kahn over SCC condensation, dependencies first, deterministic."""
    sccs = tarjan_scc(adj)
    comp_of = {}
    for i, comp in enumerate(sccs):
        for n in comp:
            comp_of[n] = i
    cadj = {i: set() for i in range(len(sccs))}
    for src, tgts in adj.items():
        for tgt in tgts:
            a, b = comp_of[src], comp_of[tgt]
            if a != b and b not in cadj[a]:
                cadj[a].add(b)
    dependents = {i: set() for i in range(len(sccs))}
    for a, tgts in cadj.items():
        for b in tgts:
            dependents[b].add(a)
    remaining = {a: len(cadj[a]) for a in cadj}
    scc_label = {i: sorted(sccs[i])[0] for i in range(len(sccs))}
    heap = [(scc_label[i], i) for i in range(len(sccs))
            if remaining[i] == 0]
    heapq.heapify(heap)
    comp_order = []
    while heap:
        _, c = heapq.heappop(heap)
        comp_order.append(c)
        for a2 in sorted(dependents[c], key=lambda x: scc_label[x]):
            remaining[a2] -= 1
            if remaining[a2] == 0:
                heapq.heappush(heap, (scc_label[a2], a2))
    order = []
    for c in comp_order:
        order.extend(sorted(sccs[c]))
    return order

_ADMIN_SHARE = re.compile(r"^\\\\localhost\\([A-Za-z])\$(?:\\|$)", re.I)

def _plain_form(p):
    """Strip \\\\?\\ and \\\\?\\UNC\\ prefixes; map \\\\localhost\\X$ to X:."""
    if p.startswith("\\\\?\\UNC\\"):
        p = "\\\\" + p[8:]
    elif p.startswith("\\\\?\\"):
        p = p[4:]
    m = _ADMIN_SHARE.match(p)
    if m:
        p = m.group(1) + ":\\" + p[m.end():]
    return p

def canon_path(p):
    """One canonical spelling for every --out comparison (F-59)."""
    p = _plain_form(os.path.normpath(p))
    return os.path.normcase(_plain_form(os.path.realpath(p)))

def collect_files(target, out_dir, skipped=None):
    """Walk target; return rel paths of .sysml/.kerml files.

    Directories that cannot be listed (denied, dangling link) or that were
    already entered through a junction (loop guard) are appended to
    `skipped` as warning dicts. An unlistable target root raises OSError.
    """
    found = []
    errors = []
    target_abs = os.path.abspath(target)
    out_c = canon_path(out_dir) if out_dir else None
    seen = set()
    loops = []
    for dirpath, dirnames, filenames in os.walk(target_abs,
                                                onerror=errors.append):
        dirnames[:] = sorted(
            d for d in dirnames
            if not d.startswith(".") and d not in SKIP_DIRS)
        # library-entry guard: analyze_tree callers may place out inside target
        try:
            skip = bool(out_c and os.path.commonpath(
                [canon_path(dirpath), out_c]) == out_c)
        except ValueError:
            skip = False
        if skip:
            dirnames[:] = []
            continue
        # junction loops: enter each directory once, by (st_dev, st_ino)
        try:
            st = os.stat(dirpath)
            key = (st.st_dev, st.st_ino)
        except OSError:
            key = (0, 0)
        if key[1] and key in seen:
            loops.append(dirpath)
            dirnames[:] = []
            continue
        seen.add(key)
        for fn in sorted(filenames):
            if fn.lower().endswith(SCAN_EXTS):
                full = os.path.join(dirpath, fn)
                rel = os.path.relpath(full, target_abs).replace(os.sep, "/")
                found.append((full, rel))
    warns = []
    for exc in errors:
        fn = os.path.abspath(getattr(exc, "filename", None) or target_abs)
        if os.path.normcase(fn) == os.path.normcase(target_abs):
            raise OSError("target '%s' cannot be listed: %s" % (
                target, exc.strerror or exc))
        rel = os.path.relpath(fn, target_abs).replace(os.sep, "/")
        why = ("dangling link, target missing"
               if not os.path.exists(fn) and os.path.lexists(fn)
               else "cannot list directory: %s" % (exc.strerror or exc))
        warns.append({"file": rel, "message": why})
    for fn in loops:
        rel = os.path.relpath(fn, target_abs).replace(os.sep, "/")
        warns.append({"file": rel, "message":
                      "directory already visited through a link, skipped"})
    if skipped is not None:
        skipped.extend(sorted(warns, key=lambda w: w["file"]))
    return found

def analyze_tree(target, out, level="package", exclude_stdlib=False,
                 formats="all"):
    """Run full analysis; write outputs; return data dict."""
    dir_skips = []
    files = collect_files(target, out, dir_skips)
    file_pkgs = {}
    file_warns = {}
    file_feat = {}
    file_items = {}
    decl_map = {}
    for full, rel in files:
        try:
            with open(full, "rb") as fh:
                raw = fh.read()
        except OSError as exc:
            file_pkgs[rel] = []
            file_warns[rel] = [{"file": rel,
                                "message": "cannot read: %s" % exc}]
            file_feat[rel] = set()
            file_items[rel] = ([], [], [], [])
            continue
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("utf-8", errors="replace")
            file_warns[rel] = [{"file": rel, "message":
                                "decoding errors replaced with U+FFFD"}]
        else:
            file_warns[rel] = []
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        pkgs, imports, aliases, refs, warns, feats = scan_text(text, rel)
        file_warns[rel].extend(warns)
        file_pkgs[rel] = pkgs
        file_feat[rel] = feats
        file_items[rel] = (pkgs, imports, aliases, refs)
        for p in pkgs:
            decl_map.setdefault(p["qualified_name"], []).append(rel)
    for q in decl_map:
        decl_map[q] = sorted(set(decl_map[q]))
    # A qualified name declared in several files is one package (copies of a
    # library, or a package split over files). Warn once per name, in the
    # first declaring file, so the reader can see which files were merged.
    for q in sorted(decl_map):
        if len(decl_map[q]) > 1:
            file_warns[decl_map[q][0]].append({"file": decl_map[q][0], "message":
                "package '%s' is declared in %d files (%s); treated as one package"
                % (q, len(decl_map[q]), ", ".join(decl_map[q]))})
    raw_edges = []
    feat_hits = []
    for full, rel in files:
        pkgs, imports, aliases, refs = file_items[rel]
        re_, fh_ = resolve_targets(rel, decl_map, pkgs, imports,
                                   aliases, refs, file_feat[rel],
                                   file_warns[rel])
        raw_edges.extend(re_)
        feat_hits.extend(fh_)
    edges = aggregate(raw_edges)
    # first-class endpoint universe: every endpoint is a node
    node_ids = set()
    for q in decl_map:
        node_ids.add("pkg:" + q)
    for e in edges:
        if e["source"]:
            node_ids.add(e["source"])
        node_ids.add(e["target"])
    if any(e["source"] == "pkg:<unpackaged>" for e in edges):
        node_ids.add("pkg:<unpackaged>")
    # stdlib filter happens here, once, before metrics/cycles/DSM
    full_nodes = len(node_ids)
    full_edge_n = len(edges)
    ext_seen = set()
    for e in raw_edges:
        if e["target"].startswith("ext:"):
            ext_seen.add(e["target"][4:])
    if exclude_stdlib:
        drop = {n for n in node_ids if n.startswith("ext:")}
        edges = [e for e in edges
                 if e["source"] not in drop and e["target"] not in drop]
        node_ids -= drop
    pkg_adj = build_adj(edges, node_ids)
    comp_of, _ = scc_map(pkg_adj)
    pkg_cycles = find_cycles(pkg_adj)
    unresolved = {}
    for e in raw_edges:
        if e["target"].startswith("unresolved:"):
            head = e["target"].split(":", 1)[1]
            cls = e.get("classification", "missing_package")
            key = (head, cls)
            if key not in unresolved:
                unresolved[key] = {"target": head, "head": head,
                                   "classification": cls, "count": 0,
                                   "referenced_from": []}
            unresolved[key]["count"] += 1
            unresolved[key]["referenced_from"].append(e["locations"][0])
    for h in feat_hits:
        head = h["target"].split(":", 1)[1]
        key = (head, "feature_head")
        if key not in unresolved:
            unresolved[key] = {"target": head, "head": head,
                               "classification": "feature_head", "count": 0,
                               "referenced_from": []}
        unresolved[key]["count"] += 1
        unresolved[key]["referenced_from"].append(h["locations"][0])
    file_ids = {"file:" + rel for _, rel in files}
    file_raw = []
    for e in raw_edges:
        if not e["target"].startswith("pkg:"):
            continue
        src_file = e["source_file"]
        for tf in decl_map.get(e["target"][4:], []):
            if tf == src_file:
                continue
            file_raw.append((src_file, tf, e["kind"]))
    file_agg = {}
    for a, b, k in file_raw:
        key = ("file:" + a, "file:" + b)
        if key not in file_agg:
            file_agg[key] = {"source": key[0], "target": key[1],
                             "kinds": [], "count": 0}
        if k not in file_agg[key]["kinds"]:
            file_agg[key]["kinds"].append(k)
        file_agg[key]["count"] += 1
    file_edges = sorted(file_agg.values(),
                        key=lambda d: (d["source"], d["target"]))
    for fe in file_edges:
        fe["kinds"] = sorted(fe["kinds"])
    full_file_edges = len(file_edges)
    file_adj = {f: set() for f in file_ids}
    for fe in file_edges:
        file_adj[fe["source"]].add(fe["target"])
    file_cycles = find_cycles(file_adj)
    fcomp_of, _ = scc_map(file_adj)
    nodes = []
    for pid in sorted(node_ids):
        if pid == "pkg:<unpackaged>":
            nodes.append({"id": pid, "label": "<unpackaged>",
                          "qualified_name": "<unpackaged>",
                          "kind": "unpackaged", "parent": None, "file": None,
                          "files": [], "fan_in": 0, "fan_out": 0,
                          "in_cycle": False, "scc_id": comp_of.get(pid, -1),
                          "classification": None})
            continue
        q = pid[4:] if pid.startswith("pkg:") else pid.split(":", 1)[1]
        if pid.startswith("pkg:") and q in decl_map:
            decl = decl_map[q]
            kind = "package"
            parent = ("pkg:" + "::".join(q.split("::")[:-1])
                      if len(q.split("::")) > 1 else None)
            entry = {"id": pid, "label": q.split("::")[-1],
                     "qualified_name": q, "kind": kind, "parent": parent,
                     "file": decl[0], "files": decl,
                     "fan_in": 0, "fan_out": 0, "in_cycle": False,
                     "scc_id": comp_of.get(pid, -1), "classification": None}
        elif pid.startswith("ext:"):
            entry = {"id": pid, "label": q, "qualified_name": q,
                     "kind": "external_stdlib", "parent": None, "file": None,
                     "files": [], "fan_in": 0, "fan_out": 0, "in_cycle": False,
                     "scc_id": comp_of.get(pid, -1),
                     "classification": "external_stdlib"}
        else:
            entry = {"id": pid, "label": q.split("::")[-1],
                     "qualified_name": q, "kind": "unresolved",
                     "parent": None, "file": None, "files": [],
                     "fan_in": 0, "fan_out": 0, "in_cycle": False,
                     "scc_id": comp_of.get(pid, -1),
                     "classification": "missing_package"}
        nodes.append(entry)
    by_id = {n["id"]: n for n in nodes}
    for c in pkg_cycles:
        for nid in c["nodes"]:
            by_id[nid]["in_cycle"] = True
    for c in pkg_cycles:
        c["scc_id"] = comp_of.get(c["nodes"][0], -1)
    revadj = {}
    for e in edges:
        revadj.setdefault(e["target"], set()).add(e["source"])
    for n in nodes:
        n["fan_in"] = len(revadj.get(n["id"], set()))
        n["fan_out"] = len(pkg_adj.get(n["id"], set()))
    file_nodes = []
    fincyc = set()
    for c in file_cycles:
        fincyc.update(c["nodes"])
    for c in file_cycles:
        c["scc_id"] = fcomp_of.get(c["nodes"][0], -1)
    for full, rel in files:
        fid = "file:" + rel
        pkgs_here = [p["qualified_name"] for p in file_pkgs[rel]]
        unpacked = len(pkgs_here) == 0
        file_nodes.append({"id": fid, "label": rel,
                           "path": rel, "packages": sorted(pkgs_here),
                           "unpackaged": unpacked,
                           "fan_in": len({fe["source"] for fe in file_edges
                                           if fe["target"] == fid}),
                           "fan_out": len(file_adj.get(fid, set())),
                           "in_cycle": fid in fincyc,
                           "scc_id": fcomp_of.get(fid, -1)})
    ext_pkgs = sorted(ext_seen)
    metrics = {"files_scanned": len(files),
               "skipped_directories": len(dir_skips),
               "packages_found": len(decl_map),
               "package_declarations": sum(len(file_pkgs[r])
                                           for _, r in files),
               "edges": len(edges), "file_edges": len(file_edges),
               "unresolved_targets": len(unresolved),
               "external_packages": len(ext_pkgs),
               "cycles_package_level": len(pkg_cycles),
               "cycles_file_level": len(file_cycles),
               "full_graph": {"nodes": full_nodes, "edges": full_edge_n,
                               "file_edges": full_file_edges,
                               "external_packages": len(ext_seen)}}
    timestamp = datetime.datetime.now(
        datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    data = {"schema_version": 1,
            "tool": {"name": TOOL_NAME, "version": TOOL_VERSION},
            "run": {"timestamp_utc": timestamp,
                    "target": os.path.basename(os.path.abspath(target)),
                    "level": level, "exclude_stdlib": exclude_stdlib,
                    "format": formats},
            "warnings": dir_skips + [w for _, rel in files
                                     for w in file_warns[rel]],
            "files": [{"path": rel,
                       "packages": sorted(
                           p["qualified_name"] for p in file_pkgs[rel]),
                       "unpackaged": len(file_pkgs[rel]) == 0}
                      for _, rel in files],
            "packages": [{"qualified_name": p["qualified_name"],
                          "name": p["name"], "parent": p["parent"],
                          "file": p["file"], "line": p["line"],
                          "library": p["library"], "body": p["body"]}
                         for _, rel in files for p in file_pkgs[rel]],
            "nodes": nodes, "edges": edges, "file_nodes": file_nodes,
            "file_edges": file_edges, "metrics": metrics,
            "cycles": {"package": pkg_cycles, "file": file_cycles},
            "unresolved": sorted(unresolved.values(),
                                 key=lambda d: (-d["count"], d["target"])),
            "external_packages": ext_pkgs,
            "aliases": [{"file": rel, "line": a["line"], "name": a["name"],
                         "target": a["target"],
                         "enclosing_package": a["enclosing"]}
                        for _, rel in files
                        for a in file_items[rel][2]],
            "dsm_order": {"package": dsm_order(pkg_adj),
                          "file": dsm_order(file_adj)}}
    os.makedirs(out, exist_ok=True)
    # Write into a staging dir inside out, then os.replace each file, so a
    # failed run never deletes previous outputs (F-63).
    stage = tempfile.mkdtemp(suffix=".tmp", dir=out)
    try:
        with open(os.path.join(stage, "dependencies.json"), "w",
                  encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        fmt = formats
        if fmt in ("all", "mermaid"):
            render.write_mermaid(data, stage, level, exclude_stdlib)
        if fmt in ("all", "html"):
            render.write_html(data, stage, level, exclude_stdlib)
        if fmt in ("all", "dot"):
            render.write_dot(data, stage, level, exclude_stdlib)
        made = set(os.listdir(stage))
        for name in sorted(made):
            os.replace(os.path.join(stage, name), os.path.join(out, name))
        for name in OUTPUT_NAMES:  # stale files of formats not requested
            if name not in made:
                try:
                    os.remove(os.path.join(out, name))
                except FileNotFoundError:
                    pass
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return data



def out_inside_target(out, target):
    """True when out equals or lies under target (root targets included)."""
    o = canon_path(out)
    t = canon_path(target)
    try:
        return os.path.commonpath([o, t]) == t
    except ValueError:  # different drives
        return False

def out_blocked_by_file(out):
    """True when out, or its nearest existing ancestor, is not a directory."""
    p = _plain_form(os.path.realpath(out))
    while not os.path.lexists(p):
        parent = os.path.dirname(p)
        if parent == p:
            return False
        p = parent
    return not os.path.isdir(p)

def main(argv=None):
    ap = argparse.ArgumentParser(description="Scan SysML v2 deps.")
    ap.add_argument("target_dir")
    ap.add_argument("--out", default="dependency-output")
    ap.add_argument("--level", default="package",
                    choices=["package", "file"])
    ap.add_argument("--exclude-stdlib", action="store_true")
    ap.add_argument("--format", default="all",
                    choices=["all", "mermaid", "html", "dot"])
    ap.add_argument("--open", action="store_true")
    args = ap.parse_args(argv)
    if not os.path.isdir(args.target_dir):
        print("error: target '%s' missing or not a directory"
              % args.target_dir, file=sys.stderr)
        return 2
    if out_inside_target(args.out, args.target_dir):
        print("error: --out must be outside the target tree", file=sys.stderr)
        return 2
    if out_blocked_by_file(args.out):
        print("error: --out '%s' is or sits under a file, not a directory"
              % args.out, file=sys.stderr)
        return 2
    data = analyze_tree(args.target_dir, args.out, level=args.level,
                        exclude_stdlib=args.exclude_stdlib,
                        formats=args.format)
    n_skip = data["metrics"]["skipped_directories"]
    if n_skip:
        print("warning: %d director%s could not be listed; see warnings in "
              "dependencies.json" % (n_skip, "y" if n_skip == 1 else "ies"),
              file=sys.stderr)
    print("scanned %d files, %d packages, %d edges" % (
        data["metrics"]["files_scanned"],
        data["metrics"]["packages_found"], data["metrics"]["edges"]))
    if args.open:
        html = os.path.join(args.out, "dependencies.html")
        if os.path.exists(html) and args.format in ("all", "html"):
            try:
                opened = webbrowser.open(Path(html).resolve().as_uri())
            except Exception as exc:  # outputs are already valid
                print("warning: --open failed: %s" % exc, file=sys.stderr)
            else:
                if not opened:
                    print("warning: --open failed: no browser accepted the "
                          "page", file=sys.stderr)
        else:
            print("warning: no HTML written, --open ignored",
                  file=sys.stderr)
    return 0


def run():
    """Entry point: unexpected OSError exits 2 with `error:`, no traceback."""
    try:
        return main()
    except OSError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(run())

