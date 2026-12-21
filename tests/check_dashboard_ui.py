# Copyright (c) 2026 Systems Researcher. See LICENSE.
# SPDX-License-Identifier: MIT
"""Browser self-check for dashboard display fixes (v1.0.3).

Covers merged parallel edges, bidirectional spread, pass-through curving,
undo (hide, restore, drag, tidy, history clear), PNG legend export, footer
and DSM raw counts, and accessibility hints. Stdlib plus optional
Playwright. Run from repo root:

    python tests/check_dashboard_ui.py [dependencies.html]

With no argument the script builds two small fixtures under D:/tmp when it
exists else a temp dir. With an argument it also runs the QSysML leg
against that dashboard path. File URLs only, no network.
"""

import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("SKIP check_dashboard_ui: playwright not installed")
    sys.exit(0)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCR = os.path.join(ROOT, "scripts", "analyze_deps.py")
NF = 0

FXM = ("package Alpha {\nimport Beta::*;\n"
       "part p1 :> Beta::X;\npart p2 :> Beta::Y;\n}\n"
       "package Beta {\npart def X;\npart def Y;\nimport Alpha::*;\n}\n")
FXA = ("package AA {\nimport AB::*;\nalias Z for AB::Thing;\n}\n"
       "package AB {\npart def Thing;\n}\n")
FXW = "".join("package W%d {\nimport Hub::*;\n}\n" % i for i in range(14)) + "package Hub {\npart def H;\n}\n"
FXL = ("package PA {\nimport PB::*;\nimport PC::*;\n}\n"
       "package PB {\nimport PC::*;\npart def Q;\n}\npackage PC {\npart def R;\n}\n")
FXP = ("package PA {\nimport PB::*;\nimport PC::*;\n}\n"
       "package PB {\npart def Q;\n}\npackage PC {\npart def R;\n}\n")


def decode_png(path):
    """Minimal PNG reader (8-bit RGB or RGBA, non-interlaced) for the strip check."""
    import struct
    import zlib
    data = open(path, "rb").read()
    assert data[:8] == bytes([137, 80, 78, 71, 13, 10, 26, 10]), "not a PNG"
    pos, idat, w, h, ct = 8, b"", 0, 0, 2
    while pos < len(data):
        n, typ = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if typ == b"IHDR":
            w, h, depth, ct, _c, _f, il = struct.unpack(">IIBBBBB", body)
            assert depth == 8 and il == 0 and ct in (2, 6), "unsupported PNG"
        elif typ == b"IDAT":
            idat += body
        pos += 12 + n
    bpp = 3 if ct == 2 else 4
    raw = zlib.decompress(idat)
    stride = w * bpp
    rows, prev, off = [], bytearray(stride), 0
    for _ in range(h):
        ft = raw[off]
        cur = bytearray(raw[off + 1:off + 1 + stride])
        off += 1 + stride
        for i in range(stride):
            a = cur[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if ft == 1:
                cur[i] = (cur[i] + a) & 255
            elif ft == 2:
                cur[i] = (cur[i] + b) & 255
            elif ft == 3:
                cur[i] = (cur[i] + (a + b) // 2) & 255
            elif ft == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                cur[i] = (cur[i] + pr) & 255
        rows.append([tuple(cur[x * bpp:x * bpp + 3]) for x in range(w)])
        prev = cur
    return w, h, rows


def count_legend_entries(rows, w, top, sc):
    """Count legend entries in the strip below row `top`: ink runs split by wide gaps."""
    bg = (11, 43, 71)

    def ink(px):
        return (abs(px[0] - bg[0]) > 16 or abs(px[1] - bg[1]) > 16
                or abs(px[2] - bg[2]) > 16)

    strip = rows[top:]
    band, bands = [], []
    for r in strip:
        if any(ink(px) for px in r):
            band.append(r)
        elif band:
            bands.append(band)
            band = []
    if band:
        bands.append(band)
    thresh = max(6, int(12 * sc))
    total = 0
    for b in bands:
        cols = [any(ink(r[x]) for r in b) for x in range(w)]
        runs, gap, started = 0, 0, False
        for c in cols:
            if c:
                if not started or gap >= thresh:
                    runs += 1
                started, gap = True, 0
            else:
                gap += 1
        total += runs
    return total


def entry_text_px(rows, w, top, sc, rgb):
    """Per legend entry (ink run split by wide gaps), pixels within 10 of the key text colour."""
    bg = (11, 43, 71)

    def ink(px):
        return (abs(px[0] - bg[0]) > 16 or abs(px[1] - bg[1]) > 16
                or abs(px[2] - bg[2]) > 16)

    def txt(px):
        return all(abs(px[i] - rgb[i]) < 10 for i in range(3))

    out, band = [], []
    strip = rows[top:] + [[bg] * w]
    import hashlib
    thresh = max(6, int(12 * sc))
    for r in strip:
        if any(ink(px) for px in r):
            band.append(r)
        elif band:
            gap, start = 0, False
            ents = []
            for x in range(w):
                if any(ink(rr[x]) for rr in band):
                    if not start or gap >= thresh:
                        ents.append({"txt": 0, "x0": x, "x1": x, "h": hashlib.md5()})
                    start, gap = True, 0
                    e = ents[-1]
                    e["x1"] = x
                    e["txt"] += sum(1 for rr in band if txt(rr[x]))
                    e["h"].update(repr([rr[x] for rr in band]).encode())
                else:
                    gap += 1
            for e in ents:
                out.append({"txt": e["txt"], "w": e["x1"] - e["x0"] + 1,
                            "h": e["h"].hexdigest()})
            band = []
    return out

def sampled_hits(pg, src, tgt, box_id, pad=8):
    """Count points of the DRAWN path of edge src to tgt inside box_id grown by pad.

    Reads rscratch.allpts (what Cytoscape strokes): [sx, sy, (cx, cy, x, y)...] quadratics.
    """
    return js(pg, "const e = cy.edges('[source=\"%s\"][target=\"%s\"]')[0];"
                  " if (!e) return -1;"
                  " const q = e._private.rscratch.allpts;"
                  " if (!q || q.length < 4) return -1;"
                  " const bb = cy.getElementById('%s').boundingBox();"
                  " let n = 0;"
                  " const hit = function (X, Y) { return X > bb.x1 - %d"
                  " && X < bb.x2 + %d && Y > bb.y1 - %d && Y < bb.y2 + %d; };"
                  " if (q.length < 6) {"
                  " for (let k = 1; k < 200; k++) { const s = k / 200;"
                  " if (hit(q[0] + (q[2] - q[0]) * s, q[1] + (q[3] - q[1]) * s)) n++; }"
                  " return n; }"
                  " for (let i = 0; i + 5 < q.length; i += 4) {"
                  " for (let k = 1; k < 200; k++) {"
                  " const s = k / 200, u = 1 - s;"
                  " if (hit(u * u * q[i] + 2 * u * s * q[i + 2] + s * s * q[i + 4],"
                  " u * u * q[i + 1] + 2 * u * s * q[i + 3] + s * s * q[i + 5])) n++; } }"
                  " return n;" % (src, tgt, box_id, pad, pad, pad, pad))

def legend_report(rows, w, top, sc, text_rgb):
    """Strict legend facts for the strip below row `top`.

    Returns (bands, last_ink_col, text_px): band count, right-most inked column,
    count of pixels within 28 of the key text colour (labels drawn in the background fail).
    """
    bg = (11, 43, 71)
    strip = rows[top:]
    bands, inband, last, text_px = 0, False, -1, 0
    for r in strip:
        row_ink = False
        for x, px in enumerate(r):
            if (abs(px[0] - bg[0]) > 16 or abs(px[1] - bg[1]) > 16
                    or abs(px[2] - bg[2]) > 16):
                row_ink = True
                last = max(last, x)
                if (abs(px[0] - text_rgb[0]) < 28 and abs(px[1] - text_rgb[1]) < 28
                        and abs(px[2] - text_rgb[2]) < 28):
                    text_px += 1
        if row_ink and not inband:
            bands += 1
        inband = row_ink
    return bands, last, text_px

def save_rows_png(path, rows):
    """Write rows of (r, g, b) as a PNG with the stdlib, for the strip crop evidence."""
    import zlib
    h, w = len(rows), len(rows[0])
    raw = b"".join(bytes([0]) + bytes(c for px in r for c in px[:3]) for r in rows)
    def ch(tag, d):
        return (struct.pack(">I", len(d)) + tag + d
                + struct.pack(">I", zlib.crc32(tag + d) & 0xffffffff))
    with open(path, "wb") as fh:
        fh.write(bytes([137, 80, 78, 71, 13, 10, 26, 10]) + ch(b"IHDR",
                 struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                 + ch(b"IDAT", zlib.compress(raw)) + ch(b"IEND", b""))

def strict_legend(pg, rows, fw, fh, bare, tag, crop):
    """Exact strip geometry, text-coloured labels and a right-edge margin (REQ-30)."""
    sc = bare["sc"]
    rgb = js(pg, "const m = getComputedStyle(document.querySelector('.key'))"
                 ".color.match(/[0-9]+/g); return m.slice(0, 3).map(Number);")
    r = lambda v: int(v + 0.5)
    bands, last, text_px = legend_report(rows, fw, bare["h"], sc, tuple(rgb))
    fs = max(9, r(11 * sc))
    want_h = r(56 * sc) + (bands - 1) * max(r(28 * sc), fs + 8)
    check(fh - bare["h"] == want_h and bands >= 1,
          "png %s: strip height %d equals %d for %d row(s)"
          % (tag, fh - bare["h"], want_h, bands))
    check(0 <= last < fw - r(10 * sc),
          "png %s: last legend ink column %d keeps margin inside width %d"
          % (tag, last, fw))
    check(text_px >= 400 * sc,
          "png %s: %d label pixels drawn in the key text colour" % (tag, text_px))
    ents = entry_text_px(rows, fw, bare["h"], sc, tuple(rgb))
    per = [e["txt"] for e in ents]
    check(len(per) == 10 and min(per or [0]) >= 60 * sc,
          "png %s: every one of 10 entries carries its own label ink (min %d of %s)"
          % (tag, min(per or [0]), per))
    check(len(set(e["h"] for e in ents)) == len(ents) == 10,
          "png %s: the 10 legend entries are pairwise distinct (no duplicate stands in)" % tag)
    want = js(pg, "const sc = %s, f = Math.max(9, Math.round(11 * sc));"
                  " const c = document.createElement('canvas').getContext('2d');"
                  " c.font = f + 'px ui-monospace, Consolas, monospace';"
                  " return Array.from(document.querySelectorAll('.key span'))"
                  ".map(function (s) { return Math.round(22 * sc) + Math.round(8 * sc)"
                  " + c.measureText(s.textContent.trim()).width; });" % repr(sc))
    got = [e["w"] for e in ents]
    print("info: legend entry widths measured %s expected %s"
          % (got, [round(v) for v in want]))
    check(len(got) == len(want) and all(abs(g - v) <= max(4 * sc, 0.04 * v)
                                        for g, v in zip(got, want)),
          "png %s: each entry spans its full DOM width (labels not clipped)" % tag)
    wid = js(pg, "const sc = %s, f = Math.max(9, Math.round(11 * sc));"
                 " const c = document.createElement('canvas').getContext('2d');"
                 " c.font = f + 'px ui-monospace, Consolas, monospace';"
                 " let m = 0;"
                 " document.querySelectorAll('.key span').forEach(function (s) {"
                 " m = Math.max(m, Math.round(22 * sc) + Math.round(8 * sc)"
                 " + c.measureText(s.textContent.trim()).width); });"
                 " return Math.ceil(m + 2 * Math.round(10 * sc));" % repr(sc))
    check(fw == max(bare["w"], wid),
          "png %s: export width %d equals max(graph %d, widest entry %d)"
          % (tag, fw, bare["w"], wid))
    save_rows_png(crop, rows[bare["h"]:])

def drag_node(pg, nid, dx, dy):
    """Real mouse drag of one node by (dx, dy) screen pixels."""
    d = js(pg, "const rp = cy.getElementById('%s').renderedPosition();"
               " const rc = document.getElementById('cy').getBoundingClientRect();"
               " return {x: rc.left + rp.x, y: rc.top + rp.y};" % nid)
    pg.mouse.move(d["x"], d["y"])
    pg.mouse.down()
    pg.mouse.move(d["x"] + dx, d["y"] + dy, steps=6)
    pg.mouse.up()
    pg.wait_for_timeout(300)

def check(cond, label):
    global NF
    if cond:
        print("ok: " + label)
    else:
        NF += 1
        print("FAIL: " + label)


def build(src_text, name, work):
    src = os.path.join(work, name + "-src")
    out = os.path.join(work, name + "-out")
    os.makedirs(src)
    with open(os.path.join(src, "m.sysml"), "w", encoding="utf-8",
              newline="\n") as fh:
        fh.write(src_text)
    r = subprocess.run([sys.executable, SCR, src, "--out", out],
                       capture_output=True, text=True)
    assert r.returncode == 0, "analyze failed: " + r.stderr
    return os.path.join(out, "dependencies.html")


def page_errors(pg, bad):
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text)
          if m.type == "error" else None)
    pg.on("request", lambda r: bad.append(r.url)
          if not r.url.startswith(("file:", "data:")) else None)
    return errs


def load(p, url):
    pg = p.chromium.launch().new_page(viewport={"width": 1400,
                                                 "height": 900})
    bad = []
    errs = page_errors(pg, bad)
    pg.goto("file:///" + url.replace("\\", "/").lstrip("/"))
    pg.wait_for_timeout(1200)
    return pg, errs, bad


def js(pg, expr):
    return pg.evaluate("() => { " + expr + " }")


def click_node(pg, pid):
    pt = js(pg, "const n = cy.getElementById('" + pid + "');"
                " const rp = n.renderedPosition();"
                " return {x: rp.x, y: rp.y};")
    box = pg.locator("#cy").bounding_box()
    pg.mouse.move(box["x"] + pt["x"], box["y"] + pt["y"])
    pg.wait_for_timeout(100)
    pg.mouse.click(box["x"] + pt["x"], box["y"] + pt["y"])
    pg.wait_for_timeout(200)


QSYSML = sys.argv[1] if len(sys.argv) > 1 else None
if os.path.isdir("D:/tmp"):
    work = "D:/tmp/v103-ui-test"
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
else:
    work = tempfile.mkdtemp(prefix="v103-ui-test-")

with sync_playwright() as p:
    br = p.chromium.launch()

    # --- fixture M: merge, spread, cycle ---
    m_url = build(FXM, "fxm", work)
    with open(os.path.join(work, "fxm-out",
                           "dependencies.json"), encoding="utf-8") as fh:
        medges = json.load(fh)["edges"]
    mrows = [e for e in medges if e["source"] == "pkg:Alpha"
             and e["target"] == "pkg:Beta"]
    check(sorted((e["kind"], e.get("count")) for e in mrows)
          == [("import", 1), ("reference", 2)],
          "fixture M precondition: import 1 plus reference 2 rows")
    pg = br.new_page(viewport={"width": 1400, "height": 900})
    bad = []
    errs = page_errors(pg, bad)
    pg.goto("file:///" + m_url.replace("\\", "/").lstrip("/"))
    pg.wait_for_timeout(1200)
    check(errs == [], "fixture M loads with zero console errors")
    g = js(pg, "const es = cy.edges('[source=\"pkg:Alpha\"]"
               "[target=\"pkg:Beta\"]');"
               "return {n: es.length, kind: es.length ? es[0].data('kind') : null,"
               " count: es.length ? es[0].data('count') : null,"
               " label: es.length ? es[0].data('label') : null,"
               " ls: es.length ? es[0].pstyle('line-style').value : null,"
               " rev: cy.edges('[source=\"pkg:Beta\"][target=\"pkg:Alpha\"]').length,"
               " step: cy.edges()[0].pstyle('control-point-step-size').value,"
               " foot: document.getElementById('s-edges').textContent,"
               " raw: DATA.levels[curLevel].edges.length,"
               " undo: !!document.getElementById('undo'),"
               " dis: document.getElementById('undo')"
               " ? document.getElementById('undo').disabled : null };")
    check(g["n"] == 1, "merge: one Cytoscape edge per ordered pair")
    check(g["kind"] == "import+reference",
          "merge: joined kind import+reference")
    check(g["count"] == 3, "merge: summed count 3")
    check(g["label"] == "import+reference (3)",
          "merge: on-edge label import+reference (3)")
    check(g["ls"] == "dashed", "merge: mixed edge dashed")
    check(g["rev"] == 1, "merge: reverse pair stays its own edge")
    check(g["step"] == 80, "spread: control-point-step-size 80")
    spread = js(pg, "const a = cy.edges('[source=\"pkg:Alpha\"]"
                    "[target=\"pkg:Beta\"]')[0].midpoint();"
                    "const b = cy.edges('[source=\"pkg:Beta\"]"
                    "[target=\"pkg:Alpha\"]')[0].midpoint();"
                    "return Math.hypot(a.x - b.x, a.y - b.y);")
    pg.screenshot(path=os.path.join(work, "fxm-spread.png"))
    check(spread > 10, "spread: bidirectional midpoints over 10 units apart")
    pure = js(pg, "return cy.edges('[source=\"pkg:Beta\"]"
                  "[target=\"pkg:Alpha\"]')[0].pstyle('line-style').value;")
    check(pure == "solid", "style: pure import stays solid")
    cyc = js(pg, "const e = cy.edges('[source=\"pkg:Alpha\"]"
                 "[target=\"pkg:Beta\"]')[0];"
                 "return {cls: e.hasClass('cycle'),"
                 " w: e.pstyle('width').value};")
    check(cyc["cls"] and cyc["w"] == 2.5,
          "style: Alpha Beta cycle edge red width 2.5")
    check(g["undo"] and g["dis"],
          "undo: button#undo present and disabled on load")
    aria = js(pg, "const b = document.getElementById('undo');"
                  " let rule = false;"
                  " try {"
                  " for (const s of document.styleSheets)"
                  " for (const r of s.cssRules)"
                  " if (r.selectorText"
                  " && r.selectorText.indexOf('button:focus-visible') >= 0"
                  " && (r.style.outlineStyle"
                  " || String(r.cssText).indexOf('outline') >= 0)) rule = true;"
                  " } catch (e) {}"
                  " return {aria: b ? b.getAttribute('aria-label') : null,"
                  " rule: rule};")
    check(bool(aria["aria"]) and aria["rule"],
          "a11y: undo has accessible label and visible focus")
    hint = js(pg, "const h = document.querySelector('#toolbar .hint');"
                    " return h ? h.textContent : '';")
    check("Undo" in hint and "Ctrl+Z" in hint,
          "a11y: hint mentions Undo and Ctrl+Z")
    check(g["foot"] == str(g["raw"]),
          "stats: footer Edges equals raw DATA edge rows")
    dsm = js(pg, "document.getElementById('tab2btn').click();"
                 " return document.querySelectorAll("
                 " '#dsm td.hit, #dsm td.backward').length;")
    check(dsm >= 2, "dsm: fixture M cells hit without console errors")
    dsm_title = js(pg, "const tds = Array.from("
                       " document.querySelectorAll('#dsm td'));"
                       " const hit = tds.filter(function (td) {"
                       " return (td.title || '').indexOf('count 2') >= 0; });"
                       " return hit.length;")
    check(dsm_title >= 1, "dsm: merged cell title keeps raw count 2")
    pg.evaluate("document.getElementById('tab1btn').click()")
    pg.wait_for_timeout(300)

    # undo hide / restore / keyboard guard
    click_node(pg, "pkg:Beta")
    pg.evaluate("document.getElementById('hide').click()")
    st = js(pg, "const u = document.getElementById('undo');"
                " return {vis: cy.getElementById('pkg:Beta').length,"
                " btn: document.getElementById('restore').textContent,"
                " dis: u ? u.disabled : true,"
                " foot: document.getElementById('s-edges').textContent};")
    check(st["vis"] == 0 and st["btn"] == "Restore hidden (1)"
          and not st["dis"], "undo: hide Beta updates footer count")
    pg.keyboard.press("Control+z")
    st2 = js(pg, "return {vis: cy.getElementById('pkg:Beta').length,"
                 " foot: document.getElementById('s-edges').textContent,"
                 " hist: (typeof hist === 'undefined'"
                 " ? 0 : hist.length)};")
    check(st2["vis"] == 1 and st2["foot"] == g["foot"],
          "undo: Ctrl+Z restores Beta and footer stats")
    click_node(pg, "pkg:Beta")
    pg.evaluate("document.getElementById('hide').click()")
    pg.evaluate("document.getElementById('q').focus()")
    pg.keyboard.press("Control+z")
    guard = js(pg, "return cy.getElementById('pkg:Beta').length;")
    check(guard == 0, "undo: Ctrl+Z ignored while typing in search")
    pg.evaluate("document.getElementById('q').blur();")
    pg.keyboard.press("Control+z")
    check(js(pg, "return cy.getElementById('pkg:Beta').length;") == 1,
          "undo: Ctrl+Z on body restores Beta")

    # two hides undo one step at a time in reverse
    click_node(pg, "pkg:Alpha")
    pg.evaluate("document.getElementById('hide').click()")
    pg.wait_for_timeout(400)
    click_node(pg, "pkg:Beta")
    pg.wait_for_timeout(400)
    pg.evaluate("document.getElementById('hide').click()")
    pg.wait_for_timeout(400)
    diag = js(pg, "return {a: cy.getElementById('pkg:Alpha').length,"
                 " b: cy.getElementById('pkg:Beta').length,"
                 " h: hist.length,"
                 " hidden: Object.keys(hidden)};")
    check(diag["h"] == 2, "undo: two hides push two entries")
    pg.keyboard.press("Control+z")
    pg.wait_for_timeout(300)
    seq = js(pg, "return {a: cy.getElementById('pkg:Alpha').length,"
                 " b: cy.getElementById('pkg:Beta').length};")
    check(seq == {"a": 0, "b": 1},
          "undo: sequential hides undo one step in reverse")
    pg.keyboard.press("Control+z")
    pg.wait_for_timeout(300)
    check(js(pg, "return cy.nodes().length;") == 2,
          "undo: second undo restores Alpha")
    # restore-hidden round trip
    click_node(pg, "pkg:Beta")
    pg.evaluate("document.getElementById('hide').click()")
    pg.wait_for_timeout(300)
    pg.evaluate("document.getElementById('restore').click()")
    pg.wait_for_timeout(300)
    check(js(pg, "return cy.nodes().length;") == 2,
          "undo: restore hidden brings both back")
    pg.keyboard.press("Control+z")
    pg.wait_for_timeout(300)
    check(js(pg, "return {n: cy.nodes().length,"
                 " b: cy.getElementById('pkg:Beta').length};")
          == {"n": 1, "b": 0},
          "undo: undo of restore re-hides prior set")
    while js(pg, "return (typeof hist === 'undefined')"
                    " ? 0 : hist.length;") > 0:
        pg.keyboard.press("Control+z")
    check(js(pg, "const u = document.getElementById('undo');"
                 " return u ? u.disabled : true;"),
          "undo: history drains to disabled button")

    # drag then tidy, each one undo entry
    drag = js(pg, "const n = cy.getElementById('pkg:Alpha');"
                  " if (!n.length) return {rx: 700, ry: 450};"
                  " const p0 = {x: n.position('x'), y: n.position('y')};"
                  " const rp = n.renderedPosition();"
                  " const rc = document.getElementById('cy')"
                  " .getBoundingClientRect();"
                  " window.__p0 = p0;"
                  " return {rx: rc.left + rp.x, ry: rc.top + rp.y};")
    pg.mouse.move(drag["rx"], drag["ry"])
    pg.mouse.down()
    pg.mouse.move(drag["rx"] + 60, drag["ry"] + 40, steps=5)
    pg.mouse.up()
    pg.wait_for_timeout(300)
    moved = js(pg, "const n = cy.getElementById('pkg:Alpha');"
                   " const d = Math.hypot(n.position('x') - window.__p0.x,"
                   " n.position('y') - window.__p0.y);"
                   " return {d: d,"
                   " hist: (typeof hist === 'undefined' ? 0 : hist.length)};")
    check(moved["d"] > 5, "drag: node Alpha moves over 5 model units")
    pg.keyboard.press("Control+z")
    back = js(pg, "const n = cy.getElementById('pkg:Alpha');"
                  " if (!n.length) return 999;"
                  " return Math.hypot(n.position('x') - window.__p0.x,"
                  " n.position('y') - window.__p0.y);")
    check(back <= 2, "undo: drag restores position within 2 units")
    pg.evaluate("document.getElementById('tidy').click()")
    pg.wait_for_timeout(500)
    pg.keyboard.press("Control+z")
    tidy = js(pg, "return {n: cy.nodes().length,"
                  " errs: window.__errs ? window.__errs.length : 0};")
    check(tidy["n"] == 2, "undo: tidy restores all node positions")
    # non-vacuous tidy undo: drag first so Tidy has something to move
    d2 = js(pg, "const n = cy.getElementById('pkg:Alpha');"
                " const rp = n.renderedPosition();"
                " const rc = document.getElementById('cy').getBoundingClientRect();"
                " return {rx: rc.left + rp.x, ry: rc.top + rp.y};")
    pg.mouse.move(d2["rx"], d2["ry"])
    pg.mouse.down()
    pg.mouse.move(d2["rx"] + 80, d2["ry"] + 60, steps=5)
    pg.mouse.up()
    pg.wait_for_timeout(300)
    pos1 = js(pg, "const n = cy.getElementById('pkg:Alpha');"
                  " return {x: n.position('x'), y: n.position('y')};")
    pg.evaluate("document.getElementById('tidy').click()")
    pg.wait_for_timeout(500)
    pos2 = js(pg, "const n = cy.getElementById('pkg:Alpha');"
                  " return {x: n.position('x'), y: n.position('y')};")
    check(abs(pos2["x"] - pos1["x"]) + abs(pos2["y"] - pos1["y"]) > 5,
          "tidy: layout moves the dragged node")
    pg.keyboard.press("Control+z")
    pos3 = js(pg, "const n = cy.getElementById('pkg:Alpha');"
                  " return {x: n.position('x'), y: n.position('y')};")
    check(abs(pos3["x"] - pos1["x"]) + abs(pos3["y"] - pos1["y"]) <= 2,
          "undo: tidy undo restores exact pre-tidy positions")
    # history clear on level switch
    click_node(pg, "pkg:Alpha")
    pg.evaluate("document.getElementById('hide').click()")
    pg.evaluate("document.getElementById('lvl').value = 'file';"
                " document.getElementById('lvl')"
                " .dispatchEvent(new Event('change'));")
    pg.wait_for_timeout(300)
    coh = js(pg, "const ids = cy.nodes().map(function (n)"
                 " { return n.id(); });"
                 " const u = document.getElementById('undo');"
                 " return {dis: u ? u.disabled : true,"
                 " hist: (typeof hist === 'undefined' ? 0 : hist.length),"
                 " ok: ids.every(function (id)"
                 " { return id.indexOf('file:') === 0; })};")
    check(coh["dis"] and coh["hist"] == 0 and coh["ok"],
          "coherence: level switch clears undo, graph stays file level")
    check(errs == [], "undo legs leave zero console errors")
    check(bad == [], "no non-file network requests on fixture M")
    single = js(pg, "document.getElementById('lvl').value = 'package';"
                    " document.getElementById('lvl')"
                    " .dispatchEvent(new Event('change'));"
                    " return (typeof hist === 'undefined' ? 0 : hist.length);")
    check(single == 0, "coherence: switching back leaves history empty")

    # history cap 50
    cap = js(pg, "if (typeof pushHist === 'undefined') return -1;"
                 " for (let i = 0; i < 55; i++) { pushHist({t:'pos', pos:{}}); }"
                 " return hist.length;")
    check(cap == 50, "undo: history capped at 50 entries") if cap >= 0 else check(False, "undo: history capped at 50 entries")

    # PNG legend leg on fixture M
    pg.evaluate("document.getElementById('lvl').value = 'package';"
                " document.getElementById('lvl')"
                " .dispatchEvent(new Event('change'));")
    pg.wait_for_timeout(300)
    with pg.expect_download() as dl:
        pg.evaluate("document.getElementById('png').click()")
    dlv = dl.value
    dlv.save_as(os.path.join(work, "fxm-down.png"))
    png = js(pg, "return cy.png({full: true, scale: 1,"
                 " bg: '#0b2b47'}).length;")
    check(png > 1000, "png: bare graph data URI non-empty")
    bare = js(pg, "const bb = cy.nodes().boundingBox();"
                  " const sc = Math.max(0.5, Math.min(2,"
                  " 6000 / Math.max(bb.w, bb.h, 1)));"
                  " const img = new Image();"
                  " return new Promise(function (res) {"
                  " img.onload = function () {"
                  " res({w: img.width, h: img.height, sc: sc}); };"
                  " img.src = cy.png({full: true, scale: sc,"
                  " bg: '#0b2b47'}); });")
    fw, fh, rows = decode_png(os.path.join(work, "fxm-down.png"))
    check(fw >= bare["w"], "png: export is at least as wide as the graph")
    check(fh > bare["h"], "png: export height grows by legend strip")
    n_ent = count_legend_entries(rows, fw, bare["h"], bare["sc"])
    check(n_ent == 10, "png: all 10 legend entries present at %d px (found %d)"
          % (fw, n_ent))
    strict_legend(pg, rows, fw, fh, bare, "narrow", os.path.join(work, "fxm-strip.png"))
    leg = js(pg, "return {key: document.querySelectorAll('.key span').length,"
                 " mixed: document.querySelector('.key u.mxd') !== null,"
                 " css: (function () {"
                 " const s = Array.from(document.scripts)"
                 " .map(function (x) { return x.textContent; }).join('\\n');"
                 " const i = s.indexOf('getComputedStyle');"
                 " return i >= 0 && s.indexOf('getComputedStyle', i + 1) < 0"
                 " ? 1 : 0; })()};")
    check(leg["key"] >= 10 and leg["mixed"],
          "png: footer key gains mixed entry")
    pg.screenshot(path=os.path.join(work, "fxm-png.png"))
    pg.close()

    # --- fixture W: graph wider than the widest legend entry ---
    w_url = build(FXW, "fxw", work)
    pg = br.new_page(viewport={"width": 1400, "height": 900})
    pg.goto("file:///" + w_url.replace("\\", "/").lstrip("/"))
    pg.wait_for_timeout(1200)
    pg.evaluate("document.getElementById('lvl').value = 'package';"
                " document.getElementById('lvl')"
                " .dispatchEvent(new Event('change'));")
    pg.wait_for_timeout(300)
    bw = js(pg, "const bb = cy.nodes().boundingBox();"
                " const sc = Math.max(0.5, Math.min(2,"
                " 6000 / Math.max(bb.w, bb.h, 1)));"
                " const img = new Image();"
                " return new Promise(function (res) {"
                " img.onload = function () {"
                " res({w: img.width, h: img.height, sc: sc}); };"
                " img.src = cy.png({full: true, scale: sc,"
                " bg: '#0b2b47'}); });")
    with pg.expect_download() as dl:
        pg.evaluate("document.getElementById('png').click()")
    dl.value.save_as(os.path.join(work, "fxw-down.png"))
    ww, wh, wrows = decode_png(os.path.join(work, "fxw-down.png"))
    check(bw["w"] > 330, "png fxw: graph %d px is wider than the widest legend entry" % bw["w"])
    check(count_legend_entries(wrows, ww, bw["h"], bw["sc"]) == 10,
          "png fxw: all 10 legend entries present")
    strict_legend(pg, wrows, ww, wh, bw, "fxw", os.path.join(work, "fxw-strip.png"))
    allpos = "return Object.fromEntries(cy.nodes().map(function (n) { return [n.id(), n.position()]; }));"
    for nid, dx, dy in (("pkg:W3", 90, 70), ("pkg:W6", -60, 90), ("pkg:W9", 40, 120)):
        drag_node(pg, nid, dx, dy)
    before = js(pg, allpos)
    pg.evaluate("document.getElementById('tidy').click()")
    pg.wait_for_timeout(600)
    moved = js(pg, allpos)
    check(sum(1 for k in before if abs(moved[k]["x"] - before[k]["x"])
              + abs(moved[k]["y"] - before[k]["y"]) > 5) >= 3,
          "tidy on 15 nodes moves several nodes")
    pg.keyboard.press("Control+z")
    pg.wait_for_timeout(300)
    after = js(pg, allpos)
    worst = max(abs(after[k]["x"] - before[k]["x"]) + abs(after[k]["y"] - before[k]["y"])
                for k in before)
    check(worst <= 2, "undo: tidy undo restores every node (worst offset %.1f)" % worst)
    p0 = js(pg, "return cy.getElementById('pkg:W3').position();")
    click_node(pg, "pkg:W5")
    pg.evaluate("document.getElementById('hide').click()")
    pg.wait_for_timeout(500)
    pg.keyboard.press("Control+z")
    pg.wait_for_timeout(500)
    p2 = js(pg, "return cy.getElementById('pkg:W3').position();")
    check(abs(p2["x"] - p0["x"]) + abs(p2["y"] - p0["y"]) <= 2,
          "undo: hide then undo keeps a dragged node where it was (%.0f,%.0f)" % (p2["x"], p2["y"]))
    click_node(pg, "pkg:W5")
    pg.evaluate("document.getElementById('hide').click()")
    pg.wait_for_timeout(400)
    pg.evaluate("document.getElementById('restore').click()")
    pg.wait_for_timeout(500)
    pg.keyboard.press("Control+z")
    pg.wait_for_timeout(500)
    pg.keyboard.press("Control+z")
    pg.wait_for_timeout(500)
    p3 = js(pg, "return cy.getElementById('pkg:W3').position();")
    check(abs(p3["x"] - p0["x"]) + abs(p3["y"] - p0["y"]) <= 2,
          "undo: restore then two undos bring a dragged node back to where it was")
    pg.close()

    # --- fixture L: curves exist at load and after Tidy (layoutstop) ---
    l_url = build(FXL, "fxl", work)
    pg = br.new_page(viewport={"width": 1400, "height": 900})
    pg.goto("file:///" + l_url.replace(chr(92), "/").lstrip("/"))
    pg.wait_for_timeout(1200)
    isc = ("return cy.edges('[source=" + chr(34) + "pkg:PA" + chr(34) + "][target=" + chr(34)
           + "pkg:PC" + chr(34) + "]')[0].hasClass('passthrough');")
    check(js(pg, isc) and sampled_hits(pg, "pkg:PA", "pkg:PC", "pkg:PB") == 0,
          "layout: PA PC edge is curved clear of PB at load")
    pg.evaluate("document.getElementById('tidy').click()")
    pg.wait_for_timeout(800)
    check(js(pg, isc) and sampled_hits(pg, "pkg:PA", "pkg:PC", "pkg:PB") == 0,
          "layout: PA PC edge is curved clear of PB after Tidy")
    pg.close()

    # --- fixture P: pass-through curve ---
    p_url = build(FXP, "fxp", work)
    pg = br.new_page(viewport={"width": 1400, "height": 900})
    bad = []
    errs = page_errors(pg, bad)
    pg.goto("file:///" + p_url.replace("\\", "/").lstrip("/"))
    pg.wait_for_timeout(1200)
    check(errs == [], "fixture P loads with zero console errors")
    pt = js(pg, "cy.getElementById('pkg:PA').position({x: 0, y: 0});"
                " cy.getElementById('pkg:PB').position({x: 150, y: 0});"
                " cy.getElementById('pkg:PC').position({x: 300, y: 0});"
                " cy.getElementById('pkg:PC').emit('dragfree');"
                " const e = cy.edges('[source=\"pkg:PA\"]"
                "[target=\"pkg:PC\"]')[0];"
                " const d = cy.edges('[source=\"pkg:PA\"]"
                "[target=\"pkg:PB\"]')[0];"
                " return {cls: e.hasClass('passthrough'),"
                " cs: e.pstyle('curve-style').value,"
                " mid: e.midpoint(),"
                " pb: cy.getElementById('pkg:PB').position(),"
                " dcls: d.hasClass('passthrough')};")
    clear = abs(pt["mid"]["y"] - pt["pb"]["y"])
    check(pt["cls"] and pt["cs"] == "unbundled-bezier"
          and not pt["dcls"] and clear > 8,
          "pass-through: PA PC curves clear of PB box")
    check(sampled_hits(pg, "pkg:PA", "pkg:PC", "pkg:PB") == 0,
          "pass-through: sampled path stays 8 units clear of PB box")
    mv = js(pg, "cy.getElementById('pkg:PB').position({x: 150, y: 200});"
                " cy.getElementById('pkg:PC').emit('dragfree');"
                " return cy.edges('[source=\"pkg:PA\"][target=\"pkg:PC\"]')"
                "[0].hasClass('passthrough');")
    check(not mv, "pass-through: class removed once PB leaves segment")
    js(pg, "cy.getElementById('pkg:PB').position({x: 150, y: 0});"
           " cy.getElementById('pkg:PC').emit('dragfree');")
    pg.wait_for_timeout(200)
    drag_node(pg, "pkg:PB", 0, 220)
    off = js(pg, "return cy.edges('[source=\"pkg:PA\"][target=\"pkg:PC\"]')[0]"
                 ".hasClass('passthrough');")
    pg.keyboard.press("Control+z")
    pg.wait_for_timeout(300)
    on = js(pg, "return cy.edges('[source=\"pkg:PA\"][target=\"pkg:PC\"]')[0]"
                ".hasClass('passthrough');")
    check(not off and on and sampled_hits(pg, "pkg:PA", "pkg:PC", "pkg:PB") == 0,
          "pass-through: undo of a drag reapplies the curve (off=%s on=%s)" % (off, on))
    check(errs == [], "pass-through leg leaves zero console errors")
    check(bad == [], "no non-file network requests on fixture P")
    pg.close()

    # --- optional QSysML leg on regenerated dashboard ---
    if QSYSML and os.path.exists(QSYSML):
        pg = br.new_page(viewport={"width": 1600, "height": 1000})
        bad = []
        errs = page_errors(pg, bad)
        pg.goto("file:///" + os.path.abspath(QSYSML)
                .replace("\\", "/").lstrip("/"))
        pg.wait_for_timeout(1500)
        q = js(pg, "return {err0: 0,"
                   " flat: (function () {"
                   " const g = document.getElementById('grp');"
                   " if (g.checked) { g.checked = false;"
                   " g.dispatchEvent(new Event('change')); }"
                   " return true; })()};")
        check(q["flat"] and js(pg, "return !document.getElementById('grp').checked"
                                   " && cy.nodes(':parent').length === 0;"),
              "qsysml: flat mode selected (no compound nodes)")
        pg.wait_for_timeout(800)
        qg = js(pg, "const es = cy.edges('[source=\"pkg:Utility\"]"
                    "[target=\"pkg:QStates\"]');"
                    " const e = es.length ? es[0] : null;"
                    " const bb = e ? cy.getElementById('pkg:Operators')"
                    " .boundingBox() : null;"
                    " const mid = e ? e.midpoint() : null;"
                    " const inside = e && bb && mid"
                    " ? (mid.x > bb.x1 && mid.x < bb.x2"
                    " && mid.y > bb.y1 && mid.y < bb.y2) : true;"
                    " return {n: es.length,"
                    " kind: e ? e.data('kind') : null,"
                    " cls: e ? e.hasClass('passthrough') : false,"
                    " cs: e ? e.pstyle('curve-style').value : null,"
                    " inside: inside};")
        if qg["n"] == 0:
            print("skip: model has no pkg:Utility to pkg:QStates edge (headline overlap checks)")
        else:
            check(qg["n"] == 1 and qg["kind"] == "reference",
                  "qsysml: Utility QStates single reference edge")
            check(qg["cls"] and qg["cs"] == "unbundled-bezier"
                  and not qg["inside"],
                  "qsysml: Utility QStates curves clear of Operators box")
            check(sampled_hits(pg, "pkg:Utility", "pkg:QStates", "pkg:Operators") == 0,
                  "qsysml: sampled Utility QStates path stays 8 units clear of Operators")
        seq = js(pg, "cy.getElementById('pkg:Operators').emit('tap');"
                     " document.getElementById('hide').click();"
                     " document.getElementById('undo').click();"
                     " document.getElementById('restore').click();"
                     " document.getElementById('undo').click();"
                     " const n = cy.getElementById('pkg:Operators');"
                     " const rp = n.renderedPosition();"
                     " window.__qr = {x: rp.x, y: rp.y};"
                     " return cy.nodes().length;")
        check(seq > 0, "qsysml: hide undo restore undo sequence runs")
        pg.mouse.move(pg.evaluate("window.__qr.x"),
                      pg.evaluate("window.__qr.y"))
        pg.mouse.down()
        pg.mouse.move(pg.evaluate("window.__qr.x") + 60,
                      pg.evaluate("window.__qr.y") + 30, steps=5)
        pg.mouse.up()
        pg.wait_for_timeout(300)
        pg.keyboard.press("Control+z")
        pg.evaluate("document.getElementById('tidy').click()")
        pg.wait_for_timeout(500)
        pg.evaluate("document.getElementById('undo').click()")
        pg.evaluate("document.getElementById('lvl').value = 'file';"
                    " document.getElementById('lvl')"
                    " .dispatchEvent(new Event('change'));")
        pg.wait_for_timeout(300)
        pg.evaluate("document.getElementById('tab2btn').click()")
        pg.wait_for_timeout(300)
        pg.evaluate("document.getElementById('tab1btn').click()")
        pg.wait_for_timeout(300)
        with pg.expect_download() as dl:
            pg.evaluate("document.getElementById('png').click()")
        dl.value.save_as(os.path.join(work, "qsysml-down.png"))
        check(errs == [], "qsysml: zero console errors across full sequence")
        check(bad == [], "qsysml: no non-file network requests")
        check("var DATA = " in open(QSYSML, encoding="utf-8").read()
              and '"backward"' in open(QSYSML, encoding="utf-8").read(),
              "qsysml: contract anchors var DATA and backward present")
        pg.screenshot(path=os.path.join(work, "qsysml-graph.png"))
        pg.evaluate("document.getElementById('tab2btn').click()")
        pg.wait_for_timeout(300)
        check(pg.evaluate("document.querySelectorAll('#dsm td').length;")
              > 0, "qsysml: DSM tab renders cells")
        pg.close()
        # fresh page: whole-graph crossing counts and the wide PNG legend
        pg2 = br.new_page(viewport={"width": 1400, "height": 900},
                          accept_downloads=True)
        pg2.goto("file:///" + QSYSML.replace("\\", "/").lstrip("/"))
        pg2.wait_for_timeout(1500)
        crossjs = ("() => { const boxes = []; cy.nodes(':childless').forEach(function (n) {"
                   " const b = n.boundingBox(); boxes.push({id: n.id(), x1: b.x1, y1: b.y1,"
                   " x2: b.x2, y2: b.y2, anc: n.ancestors().map(function (q) { return q.id(); })}); });"
                   " let still = 0, total = 0; cy.edges().forEach(function (e) {"
                   " const a = e.source(), b = e.target(); if (a.id() === b.id()) return; total++;"
                   " const x0 = a.position('x'), y0 = a.position('y'), x2 = b.position('x'), y2 = b.position('y');"
                   " const d = (!window.__d0 && e.hasClass('passthrough')) ? e.pstyle('control-point-distances').value[0] : 0;"
                   " const len = Math.hypot(x2 - x0, y2 - y0) || 1;"
                   " const cx = (x0 + x2) / 2 - (y2 - y0) / len * d, cy1 = (y0 + y2) / 2 + (x2 - x0) / len * d;"
                   " let hit = false; boxes.forEach(function (bx) {"
                   " if (hit || bx.id === a.id() || bx.id === b.id() || bx.anc.indexOf(a.id()) >= 0"
                   " || bx.anc.indexOf(b.id()) >= 0) return;"
                   " for (let k = 1; k < 200; k++) { const s = k / 200, u = 1 - s;"
                   " const X = u * u * x0 + 2 * u * s * cx + s * s * x2, Y = u * u * y0 + 2 * u * s * cy1 + s * s * y2;"
                   " if (X > bx.x1 && X < bx.x2 && Y > bx.y1 && Y < bx.y2) { hit = true; break; } } });"
                   " if (hit) still++; }); return {still: still, total: total}; }")
        pg2.evaluate("document.getElementById('grp').click()")
        pg2.wait_for_timeout(1500)
        cf = pg2.evaluate(crossjs)
        pg2.evaluate("window.__d0 = 1"); cf0 = pg2.evaluate(crossjs); pg2.evaluate("window.__d0 = 0")
        print("info: flat crossings straight %d curved %d" % (cf0["still"], cf["still"]))
        check(cf["still"] <= max(3, 0.6 * cf0["still"]),
              "qsysml flat: %d of %d edges still cross a node after curving (%d straight)"
              % (cf["still"], cf["total"], cf0["still"]))
        pg2.evaluate("document.getElementById('grp').click()")
        pg2.wait_for_timeout(1500)
        cg = pg2.evaluate(crossjs)
        pg2.evaluate("window.__d0 = 1"); cg0 = pg2.evaluate(crossjs); pg2.evaluate("window.__d0 = 0")
        print("info: grouped crossings straight %d curved %d" % (cg0["still"], cg["still"]))
        check(cg["still"] <= max(3, 0.6 * cg0["still"]),
              "qsysml grouped: %d of %d edges still cross a node after curving (%d straight)"
              % (cg["still"], cg["total"], cg0["still"]))
        if qg["n"] == 1:
            check(sampled_hits(pg2, "pkg:Utility", "pkg:QStates", "pkg:Operators") == 0,
                  "qsysml grouped: drawn Utility QStates path stays 8 units clear of Operators")
        bare2 = js(pg2, "const bb = cy.nodes().boundingBox();"
                        " const sc = Math.max(0.5, Math.min(2,"
                        " 6000 / Math.max(bb.w, bb.h, 1)));"
                        " const img = new Image();"
                        " return new Promise(function (res) {"
                        " img.onload = function () {"
                        " res({w: img.width, h: img.height, sc: sc}); };"
                        " img.src = cy.png({full: true, scale: sc,"
                        " bg: '#0b2b47'}); });")
        with pg2.expect_download() as dl2:
            pg2.evaluate("document.getElementById('png').click()")
        wide_path = os.path.join(work, "qsysml-wide.png")
        dl2.value.save_as(wide_path)
        try:
            from PIL import Image
            im = Image.open(wide_path).convert("RGB")
            wd, ht = im.size
            strip_h = ht - bare2["h"]
            check(wd >= bare2["w"] and strip_h > 0,
                  "png wide: strip of %d px below a %d x %d graph" % (strip_h, bare2["w"], bare2["h"]))
            px = im.crop((0, bare2["h"], wd, ht)).load()
            rows = [[px[x, y] for x in range(wd)] for y in range(strip_h)]
            n_w = count_legend_entries(rows, wd, 0, bare2["sc"])
            check(n_w == 10, "png wide: all 10 legend entries at %d px (found %d)" % (wd, n_w))
            wide_rows = [[im.getpixel((x, y)) for x in range(wd)] for y in range(ht)]
            strict_legend(pg2, wide_rows, wd, ht, bare2, "wide", os.path.join(work, "qsysml-strip.png"))
        except ImportError:
            print("skip: wide PNG legend count needs Pillow")
        pg2.close()
    else:
        print("skip: QSysML leg (no dashboard path given)")

    # --- fixture A: alias on a merged edge, Ctrl+Shift+Z, DSM refresh after undo ---
    a_url = build(FXA, "fxa", work)
    pg = br.new_page(viewport={"width": 1400, "height": 900})
    bad = []
    errs = page_errors(pg, bad)
    pg.goto("file:///" + a_url.replace("\\", "/").lstrip("/"))
    pg.wait_for_timeout(1200)
    al = js(pg, "const e = cy.edges('[source=\"pkg:AA\"][target=\"pkg:AB\"]')[0];"
                " return {n: cy.edges().length, kind: e.data('kind'),"
                " ls: e.pstyle('line-style').value};")
    check(al["n"] == 1 and "alias" in al["kind"] and al["ls"] == "dotted",
          "merged edge containing alias keeps dotted style (%s, %s)"
          % (al["kind"], al["ls"]))
    js(pg, "cy.getElementById('pkg:AB').emit('tap');"
           " document.getElementById('hide').click();")
    pg.wait_for_timeout(300)
    h1 = js(pg, "return hist.length;")
    pg.keyboard.press("Control+Shift+z")
    pg.wait_for_timeout(200)
    check(js(pg, "return hist.length;") == h1 and h1 == 1,
          "Ctrl+Shift+Z does not undo")
    js(pg, "document.getElementById('tab2btn').click();")
    pg.wait_for_timeout(300)
    cols_hidden = js(pg, "return document.querySelectorAll('#dsm td').length;")
    pg.keyboard.press("Control+z")
    pg.wait_for_timeout(300)
    cols_back = js(pg, "return document.querySelectorAll('#dsm td').length;")
    check(cols_back > cols_hidden,
          "DSM rebuilds after undo while its tab is visible (%d to %d cells)"
          % (cols_hidden, cols_back))
    check(errs == [], "fixture A zero console errors")
    pg.close()

    br.close()

print("NF=%d" % NF)
sys.exit(1 if NF else 0)
