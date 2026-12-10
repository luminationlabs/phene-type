#!/usr/bin/env python3
"""Render a glyph with a wide-corpus probe drawn on top, for eyeballing.

A number is only trustworthy once you have seen where it came from.  This tool
re-runs one probe from ``tools/measure_wide.py`` on one font and draws, over the
glyph's own outline:

* the ink box (grey), the baseline / x-height / cap-height lines (blue),
* every scanline the probe actually used (faint),
* the feature the probe located (red), with its value printed.

Output goes to ``refdata/wide/debug/<font>-<probe>.png``.

``--all`` renders every probe on the **replication set** — one face per style
class, chosen by ``phene_type.evaluate.subsets`` and addressed by role.  A
serif and a sans are exactly what the class medoids give you, and they are
given by a rule rather than by taste.

``--font`` renders one face you name yourself, by its manifest label.  It has
no default: a face is only ever looked at here because a reader asked to look
at it, and this file names none.

    python tools/debug_wide_overlay.py --all
    python tools/debug_wide_overlay.py --font <manifest label> --probe M_vertex
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from measure_wide import (  # noqa: E402
    WideProfile, ink_left, ink_right, tallest_v_run, fit_slope, track_run,
    load_corpus,
    WIDE, ROOT,
)

W = 900
MAX_H = 940
PAD = 60


class Canvas:
    """Font-unit -> pixel mapping with y flipped, sized to one glyph."""

    def __init__(self, bounds, upem):
        x0, y0, x1, y1 = bounds
        # always include the baseline and a little headroom
        y0 = min(y0, 0.0)
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1
        w, h = (x1 - x0), (y1 - y0)
        self.s = (W - 2 * PAD) / w
        if h * self.s + 2 * PAD > MAX_H:
            self.s = (MAX_H - 2 * PAD) / h
        self.w = int(w * self.s) + 2 * PAD
        self.h = int(h * self.s) + 2 * PAD
        self.img = Image.new("RGB", (self.w, self.h), "white")
        self.d = ImageDraw.Draw(self.img)

    def p(self, x, y):
        return (PAD + (x - self.x0) * self.s,
                self.h - PAD - (y - self.y0) * self.s)

    def poly(self, contour, fill=(232, 232, 236), outline=(90, 90, 100)):
        self.d.polygon([self.p(*pt) for pt in contour], fill=fill,
                       outline=outline)

    def hline(self, y, color, width=1, label=None):
        self.d.line([self.p(self.x0, y), self.p(self.x1, y)], fill=color,
                    width=width)
        if label:
            self.d.text((6, self.p(self.x0, y)[1] - 12), label, fill=color)

    def vline(self, x, color, width=1):
        self.d.line([self.p(x, self.y0), self.p(x, self.y1)], fill=color,
                    width=width)

    def seg(self, a, b, color, width=3):
        self.d.line([self.p(*a), self.p(*b)], fill=color, width=width)

    def dot(self, x, y, color, r=5):
        px, py = self.p(x, y)
        self.d.ellipse([px - r, py - r, px + r, py + r], fill=color)

    def caption(self, lines):
        for i, t in enumerate(lines):
            self.d.text((10, 8 + 14 * i), t, fill=(20, 20, 20))


def base(wp: WideProfile, ch: str):
    g = wp.g(ch)
    if g is None:
        raise SystemExit(f"{wp.label}: no glyph {ch!r}")
    c = Canvas(g.bounds, wp.upem)
    for contour in g.contours:
        c.poly(contour)
    c.hline(0.0, (40, 90, 200), 2, "baseline")
    c.hline(wp.xh, (40, 90, 200), 1, "x-height")
    c.hline(wp.cap, (40, 90, 200), 1, "cap")
    return g, c


RED = (210, 30, 40)
FAINT = (170, 200, 230)
GREEN = (20, 140, 70)


# --------------------------------------------------------------------------
# probes
# --------------------------------------------------------------------------

def probe_M_vertex(wp: WideProfile):
    g, c = base(wp, "M")
    x0, y0, x1, y1 = g.bounds
    cxg = (x0 + x1) / 2.0
    y_start = 0.62 * wp.cap
    gaps = g.gaps_at(y_start)
    if gaps:
        cur = min(gaps, key=lambda r: abs((r[0] + r[1]) / 2 - cxg))
        best_y, best_wd, best_gap = y_start, cur[1] - cur[0], cur
        x_c = (cur[0] + cur[1]) / 2.0
        for i in range(1, 401):
            y = y_start * (1.0 - i / 400)
            nxt, ov_best = None, 0.0
            for cand in g.gaps_at(y):
                ov = min(cand[1], cur[1]) - max(cand[0], cur[0])
                if ov > ov_best:
                    ov_best, nxt = ov, cand
            if nxt is None:
                best_y, best_wd, best_gap = y, 0.0, (x_c, x_c)
                break
            cur = nxt
            if i % 12 == 0:
                c.seg((cur[0], y), (cur[1], y), FAINT, 2)
            if cur[1] - cur[0] < best_wd:
                best_y, best_wd, best_gap = y, cur[1] - cur[0], cur
        c.hline(best_y, (255, 170, 80), 1, "diagonals meet")
        # stage 2: the merged wedge, tracked to its bottom
        x_mid = (best_gap[0] + best_gap[1]) / 2.0
        y_probe = best_y - 0.005 * wp.cap
        seed = None
        for r in g.h_runs(y_probe):
            if r[0] - 1e-6 <= x_mid <= r[1] + 1e-6:
                seed = r
                break
        if seed is not None:
            trace = track_run(g, "h", y_probe, -0.03 * wp.cap, seed,
                              steps=300, merge_guard=2.5)
            for j, (y, r) in enumerate(trace):
                if j % 10 == 0:
                    c.seg((r[0], y), (r[1], y), GREEN, 1)
            y_end, r_end = trace[-1]
            c.seg((r_end[0], y_end), (r_end[1], y_end), RED, 5)
            c.hline(y_end, RED, 1, "vertex")
    d = wp.m_M()
    c.caption([f"{wp.label} ({wp.klass})  M vertex probe",
               "faint = the tracked V-counter white; orange = where it closes",
               "(the diagonals meet); green = the merged wedge tracked down;",
               "red = its bottom, which is the vertex",
               f"M_diagonals_meet_over_cap_height = {d.get('M_diagonals_meet_over_cap_height', float('nan')):.4f}",
               f"M_vertex_over_cap_height = {d.get('M_vertex_over_cap_height', float('nan')):+.4f}"])
    return c, "M_vertex"


def probe_A_apex(wp: WideProfile):
    g, c = base(wp, "A")
    x0, y0, x1, y1 = g.bounds
    y = y1 - 0.02 * wp.cap
    c.hline(y, (150, 150, 150), 1, "apex - 2% cap")
    for a, b in g.h_runs(y):
        c.seg((a, y), (b, y), RED, 6)
    d = wp.m_A()
    c.caption([f"{wp.label} ({wp.klass})  A apex flat probe",
               "red = total ink on the scanline 2% of cap below the apex",
               f"A_apex_flat_over_ink_width = {d.get('A_apex_flat_over_ink_width', float('nan')):.4f}",
               f"A_apex_flat_over_cap_stem = {d.get('A_apex_flat_over_cap_stem', float('nan')):.3f}"])
    return c, "A_apex"


def probe_K_knee(wp: WideProfile):
    g, c = base(wp, "K")
    x0, y0, x1, y1 = g.bounds
    w = x1 - x0
    ref = wp.cap
    stem_r = g.h_runs(ref * 0.78)[0][1]
    c.vline(stem_r, (255, 170, 80))

    def interior(x):
        return [t for t in g.v_runs(x)
                if t[0] > 0.06 * ref and t[1] < 0.94 * ref
                and t[1] - t[0] > 0.02 * ref]

    for i in range(301):
        x = x0 + 0.02 * w + (x1 - x0 - 0.02 * w) * i / 300
        runs = interior(x)
        if len(runs) >= 2:
            gaps = [(runs[j][1], runs[j + 1][0]) for j in range(len(runs) - 1)]
            gap = min(gaps, key=lambda t: abs((t[0] + t[1]) / 2 - 0.45 * ref))
            c.seg((x, gap[0]), (x, gap[1]), RED, 5)
            c.dot(x, (gap[0] + gap[1]) / 2, RED, 7)
            break
        if len(runs) == 1 and i % 8 == 0:
            c.seg((x, runs[0][0]), (x, runs[0][1]), FAINT, 2)
    d = wp.m_K()
    c.caption([f"{wp.label} ({wp.klass})  K knee probe",
               "orange = the stem's right edge; faint = the merged arm+leg",
               "wedge (interior runs only); red = the first cut where it is",
               "two runs, and the notch between them",
               f"K_joint_height_over_body_height = {d.get('K_joint_height_over_body_height', float('nan')):.4f}",
               f"K_joint_ink_trap_over_ink_width = {d.get('K_joint_ink_trap_over_ink_width', float('nan')):.4f}",
               f"arm {d.get('K_arm_angle_deg', float('nan')):.1f} deg / "
               f"leg {d.get('K_leg_angle_deg', float('nan')):.1f} deg"])
    return c, "K_knee"


def probe_seven_bow(wp: WideProfile):
    g, c = base(wp, "7")
    x0, y0, x1, y1 = g.bounds
    h = y1 - y0
    pts = []
    for i in range(61):
        y = y0 + h * (0.06 + 0.72 * i / 60)
        r = g.h_runs(y)
        if len(r) != 1:
            continue
        pts.append(((r[0][0] + r[0][1]) / 2, y))
    for px, py in pts:
        c.dot(px, py, GREEN, 2)
    if len(pts) >= 2:
        c.seg(pts[0], pts[-1], (255, 170, 80), 2)
        (ax, ay), (bx, by) = pts[0], pts[-1]
        L = math.hypot(bx - ax, by - ay)
        dev = [((bx - ax) * (py - ay) - (by - ay) * (px - ax)) / L
               for px, py in pts]
        i = max(range(len(dev)), key=lambda k: abs(dev[k]))
        c.dot(*pts[i], RED, 7)
    d = wp.m_seven()
    c.caption([f"{wp.label} ({wp.klass})  7 diagonal bow probe",
               "green = tracked centreline; orange = the chord;",
               "red = the point of maximum deviation",
               f"seven_bow_over_chord = {d.get('seven_bow_over_chord', float('nan')):+.4f}",
               f"angle = {d.get('seven_diagonal_angle_deg', float('nan')):.1f} deg"])
    return c, "seven_bow"


def probe_e_terminal(wp: WideProfile):
    g, c = base(wp, "e")
    x0, y0, x1, y1 = g.bounds
    a = wp.fp.aperture("e")
    if a.get("p1") and a.get("p2"):
        c.seg(a["p1"], a["p2"], (255, 170, 80), 3)
        p = max([a["p1"], a["p2"]], key=lambda q: q[0])
        c.dot(*p, RED, 7)
        c.vline(p[0], RED)
    cxg = (x0 + x1) / 2
    c.vline(cxg, FAINT)
    for r in g.v_runs(cxg):
        c.seg((cxg, r[0]), (cxg, r[1]), (120, 170, 120), 3)
    d = wp.m_e()
    b = wp.m_bars()
    c.caption([f"{wp.label} ({wp.klass})  e terminal + bar probe",
               "orange = the aperture throat; red = its right-hand point;",
               "green = ink runs on the centre cut (the middle one is the bar)",
               f"e_terminal_reach_over_ink_width = {d.get('e_terminal_reach_over_ink_width', float('nan')):.4f}",
               f"e_bar_centre_over_x_height = {b.get('e_bar_centre_over_x_height', float('nan')):.4f}"])
    return c, "e_terminal"


def probe_U_springing(wp: WideProfile):
    g, c = base(wp, "U")
    x0, y0, x1, y1 = g.bounds
    w, h = x1 - x0, y1 - y0
    widths = []
    for i in range(161):
        y = y0 + h * (0.02 + 0.94 * i / 160)
        r = g.h_runs(y)
        if len(r) >= 2:
            widths.append((y, r[-1][0] - r[0][1], r))
    if widths:
        i_max = max(range(len(widths)), key=lambda j: widths[j][1])
        wmax = widths[i_max][1]
        y, v, r = widths[i_max]
        c.seg((r[0][1], y), (r[-1][0], y), (255, 170, 80), 4)
        c.hline(y, (255, 170, 80), 1, "widest counter")
        spring = None
        for j in range(i_max, -1, -1):
            c.seg((widths[j][2][0][1], widths[j][0]),
                  (widths[j][2][-1][0], widths[j][0]), FAINT, 1)
            if widths[j][1] < 0.98 * wmax:
                spring = widths[j]
                break
        if spring:
            y, v, r = spring
            c.seg((r[0][1], y), (r[-1][0], y), RED, 4)
            c.hline(y, RED, 1, "springing")
    d = wp.m_U()
    c.caption([f"{wp.label} ({wp.klass})  U springing + mirror probe",
               "orange = the widest counter scanline; faint = the walk down",
               "from it; red = where the counter has narrowed 2%",
               f"U_springing_over_ink_height = {d.get('U_springing_over_ink_height', float('nan')):.4f}",
               f"U_counter_widest_over_ink_height = {d.get('U_counter_widest_over_ink_height', float('nan')):.4f}",
               f"U_mirror_symmetry_defect = {d.get('U_mirror_symmetry_defect', float('nan')):.4f}"])
    return c, "U_springing"


def probe_S_symmetry(wp: WideProfile):
    """Draw the glyph and its own 180-degree rotation, and shade the mismatch."""
    g, c = base(wp, "S")
    x0, y0, x1, y1 = g.bounds
    N = 160
    for i in range(N):
        y = y0 + (y1 - y0) * (i + 0.5) / N
        a = g.h_runs(y)
        b = [(x0 + x1 - r[1], x0 + x1 - r[0])
             for r in reversed(g.h_runs(y0 + y1 - y))]
        # every stretch of the rotated copy that the glyph does not cover
        for lo, hi in b:
            cuts = [(max(lo, s0), min(hi, s1)) for s0, s1 in a]
            cuts = sorted([t for t in cuts if t[1] > t[0]])
            pos = lo
            for s0, s1 in cuts:
                if s0 > pos:
                    c.seg((pos, y), (s0, y), RED, 2)
                pos = max(pos, s1)
            if pos < hi:
                c.seg((pos, y), (hi, y), RED, 2)
    c.dot((x0 + x1) / 2, (y0 + y1) / 2, GREEN, 7)
    d = wp.m_S_symmetry()
    c.caption([f"{wp.label} ({wp.klass})  S point-symmetry probe",
               "red = where the glyph's own 180-degree rotation about the",
               "ink-box centre (green) is NOT covered by the glyph;",
               "the reported defect is 1 - IoU of the two",
               f"S_point_symmetry_defect = {d.get('S_point_symmetry_defect', float('nan')):.4f}",
               f"S_mirror_symmetry_defect = {d.get('S_mirror_symmetry_defect', float('nan')):.4f}"])
    return c, "S_symmetry"


def probe_lc_stem(wp: WideProfile):
    g, c = base(wp, "n")
    y = wp.xh * 0.50
    c.hline(y, (150, 150, 150), 1, "0.50 x-height")
    r = g.h_runs(y)
    if r:
        c.seg((r[0][0], y), (r[0][1], y), RED, 6)
    c.caption([f"{wp.label} ({wp.klass})  lowercase stem probe",
               "red = the leftmost ink run at mid x-height — mid-stroke,",
               "clear of any serif bracket at the baseline or the x-line",
               f"lc_stem = {wp.lc_stem:.1f} units = "
               f"{wp.pm(wp.lc_stem):.1f} per-mille of em"])
    return c, "lc_stem"


PROBES = {
    "M_vertex": probe_M_vertex,
    "A_apex": probe_A_apex,
    "K_knee": probe_K_knee,
    "seven_bow": probe_seven_bow,
    "e_terminal": probe_e_terminal,
    "U_springing": probe_U_springing,
    "S_symmetry": probe_S_symmetry,
    "lc_stem": probe_lc_stem,
}

def spot_checks():
    """``[(label, probe)]`` — every probe on every role of the replication set.

    The old list named sixteen faces, two per probe, picked because they were
    "the sans and the serif most likely to break it".  That intent is a rule
    once the replication set exists: it is one medoid per style class, so it
    already contains a serif and three kinds of sans, and which faces those
    are is the selection rule's answer rather than anyone's hunch.  Every
    probe is drawn on every role, because a probe that only ever gets looked
    at on the class somebody expected it to fail on is the probe that surprises
    you later.
    """
    import replication

    return [(role, probe) for role, _p, _k, _f in replication.roles()
            for probe in PROBES]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--font", default=None,
                    help="one face by its manifest label; no default, and "
                         "this file names none")
    ap.add_argument("--probe")
    ap.add_argument("--all", action="store_true",
                    help="every probe on every role of the replication set")
    args = ap.parse_args(argv)

    corpus = {label: (klass, path, fam) for label, klass, path, fam in load_corpus()}
    # ...and the replication set, whose members are addressed by ROLE and whose
    # files the rule resolves; a role is not a corpus label, so it is added
    # here rather than looked up above.
    import replication
    for role, path, klass, family in replication.roles():
        corpus.setdefault(role, (klass, path, family))
    out_dir = os.path.join(WIDE, "debug")
    os.makedirs(out_dir, exist_ok=True)

    if args.all:
        jobs = spot_checks()
    elif not args.font or not args.probe:
        ap.error("give --all, or both --font and --probe")
    else:
        jobs = [(args.font, args.probe)]
    cache = {}
    for font, probe in jobs:
        if font not in corpus:
            print(f"skip {font}: not in corpus")
            continue
        if font not in cache:
            klass, path, fam = corpus[font]
            cache[font] = WideProfile(path, font, klass, fam)
        try:
            c, name = PROBES[probe](cache[font])
        except Exception as exc:
            print(f"FAIL {font}/{probe}: {exc}")
            continue
        p = os.path.join(out_dir, f"{font}-{name}.png")
        c.img.save(p)
        print(f"wrote {os.path.relpath(p, ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
