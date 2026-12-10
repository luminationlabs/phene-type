#!/usr/bin/env python3
"""Draw each settling probe on the glyph it measured, for eyeballing.

Same discipline and the same canvas as ``tools/debug_wide_overlay.py``: a
number is only trustworthy once you have seen where it came from.  Every
settling probe gets an overlay on every face of the **replication set** — one
medoid per style class, chosen by ``phene_type.evaluate.subsets`` and
addressed by role.

The set is a rule rather than a hand-written table of faces: a grotesque, a
geometric or humanist, and a serif — a serif being what breaks a probe tuned
on sans — always present by construction rather than chosen probe by probe.

A probe that cannot run on a face is **not** necessarily a fault: a face with
a single-storey ``g`` has no binocular eye to measure.  The exit status
therefore asks the question that is actually about the code — was every probe
drawn successfully on at least one role — and prints every failure by name so
a reader can tell the two apart.

    python tools/debug_settling_overlay.py --all
    python tools/debug_settling_overlay.py --font <manifest label> \
        --probe binocular_g

Output: ``refdata/wide/debug/<font>-<probe>.png``.
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from debug_wide_overlay import Canvas, RED, FAINT, GREEN  # noqa: E402
from measure_wide import load_corpus, ink_left, ink_right, WIDE, ROOT  # noqa: E402
from measure_settling import (  # noqa: E402
    SettlingProfile, inner_boxes, aligned_transform, rotate_180,
    BINOCULAR_EYE_FLOOR,
)

BLUE = (40, 90, 200)
ORANGE = (230, 130, 20)
PURPLE = (140, 60, 180)


def base(wp: SettlingProfile, ch: str):
    """Canvas with the *simplified* outline — the geometry the probes read."""
    g = wp.cg(ch)
    if g is None:
        raise SystemExit(f"{wp.label}: no glyph {ch!r}")
    c = Canvas(g.bounds, wp.upem)
    for contour in g.contours:
        c.poly(contour)
    c.hline(0.0, BLUE, 2, "baseline")
    c.hline(wp.xh, BLUE, 1, "x-height")
    c.hline(wp.cap, BLUE, 1, "cap")
    return g, c


def _box(c, b, colour, width=2):
    x0, y0, x1, y1 = b
    c.seg((x0, y0), (x1, y0), colour, width)
    c.seg((x1, y0), (x1, y1), colour, width)
    c.seg((x1, y1), (x0, y1), colour, width)
    c.seg((x0, y1), (x0, y0), colour, width)


# --------------------------------------------------------------------------

def probe_bowl_attach(wp: SettlingProfile, ch: str = "b"):
    g, c = base(wp, ch)
    x0, y0, x1, y1 = g.bounds
    w = x1 - x0
    side = "right" if ch in ("a", "d", "q") else "left"
    box = wp.counter_box(ch)
    _box(c, box, GREEN, 2)
    band = wp.stem_flat_band(ch, side, box)
    lines = [f"{wp.label} ({wp.klass})  {ch} bowl counter / attachment / crown",
             "green = the bowl counter's bounding box (a contour bbox, exact)"]
    if band:
        lo, hi, stem_x = band
        c.seg((stem_x, lo), (stem_x, hi), RED, 6)
        c.dot(stem_x, lo, RED)
        c.dot(stem_x, hi, RED)
        ref = wp.ref_for(ch)
        lines += ["red = the span over which the counter's stem-side boundary",
                  "      IS the straight stem edge (the attachment band)",
                  f"      v {lo / ref:.3f} .. {hi / ref:.3f} of "
                  f"{'x-height' if ch.islower() else 'cap'}"]
        crown = wp.crown_centre(ch, restrict=("right" if side == "left"
                                              else "left"),
                                stem_x=stem_x, ceiling=1.15 * wp.xh)
        if crown is not None:
            cx = x0 + crown * w
            c.vline(cx, ORANGE, 3)
            lines += ["orange = the bowl crown: the centre of the topmost ink",
                      "      band, stem side excluded, runs above 1.15 x-height",
                      f"      excluded.  h {crown:.3f} of the ink width "
                      f"(offset {crown - 0.5:+.3f} from centre)"]
    c.caption(lines)
    return c, f"bowl_attach_{ch}"


def probe_pr_bowl(wp: SettlingProfile, ch: str = "P"):
    pick = "upper" if ch == "B" else "largest"
    g, c = base(wp, ch)
    x0, y0, x1, y1 = g.bounds
    h = y1 - y0
    box = wp.counter_box(ch, pick)
    lines = [f"{wp.label} ({wp.klass})  {ch} bowl-widest (the B3b probe)"]
    if box is None:
        lines.append("no closed counter: this face's bowl does not meet the stem")
    else:
        _box(c, box, GREEN, 2)
        c.hline(box[1], PURPLE, 3, "band starts at the counter floor")
        hit = wp.bowl_widest(ch, box[1], y1)
        for i in range(0, 41):
            y = box[1] + (y1 - box[1]) * i / 40
            v = ink_right(g, y)
            if v is not None:
                c.dot(v, y, FAINT, 2)
        if hit:
            wy, wx = hit
            c.seg((x0, wy), (wx, wy), RED, 5)
            c.dot(wx, wy, RED)
            lines += [
                "green = the bowl counter; purple = the band's floor (exactly",
                "        the counter floor: a margin below it walks B's search",
                "        into B's wider LOWER bowl)",
                "faint = the right edge sampled through the band",
                f"red = the widest right reach: v {(wy - y0) / h:.3f} of the "
                f"ink height, h {(wx - x0) / (x1 - x0):.3f} of the width"]
    c.caption(lines)
    return c, f"pr_bowl_{ch}"


def probe_mirror(wp: SettlingProfile, dst: str = "d"):
    kind = {"d": "mirror-h", "p": "mirror-v", "q": "rotate180"}[dst]
    gd = wp.cg(dst)
    gb = wp.cg("b")
    c = Canvas(gd.bounds, wp.upem)
    for contour in gd.contours:
        c.poly(contour)
    c.hline(0.0, BLUE, 2, "baseline")
    c.hline(wp.xh, BLUE, 1, "x-height")
    img = aligned_transform(gb, gd, kind, wp.xh)
    ylo, yhi = 0.02 * wp.xh, 0.98 * wp.xh
    for i in range(160):
        y = ylo + (yhi - ylo) * (i + 0.5) / 160
        for a, b in img.h_runs(y):
            c.seg((a, y), (b, y), (250, 180, 180), 2)
        for a, b in gd.h_runs(y):
            mid = (a + b) / 2
            c.dot(mid, y, GREEN, 2)
        for a, b in img.h_runs(y):
            c.dot((a + b) / 2, y, RED, 2)
    from measure_settling import ink_defect, skeleton_defect
    d = ink_defect(img, gd, ylo, yhi)
    s = skeleton_defect(img, gd, ylo, yhi, wp.lc_stem)
    c.caption([f"{wp.label} ({wp.klass})  b --{kind}--> {dst}",
               f"grey outline = the real {dst}; pink = b under {kind},",
               "aligned ink-left to ink-left over the x-height band",
               "green dots = the real letter's run midpoints (its skeleton)",
               "red dots = b's, transformed",
               f"ink defect 1-IoU = {d:.4f}; skeleton rms = "
               f"{s['rms']:.4f} stems; run-count mismatch = "
               f"{s['mismatch']:.3f} of scanlines"])
    return c, f"mirror_b_{dst}"


def probe_skeleton_symmetry(wp: SettlingProfile, ch: str = "s"):
    g, c = base(wp, ch)
    x0, y0, x1, y1 = g.bounds
    rot = rotate_180(g)
    lo, hi = y0 + 0.02 * (y1 - y0), y1 - 0.02 * (y1 - y0)
    for i in range(140):
        y = lo + (hi - lo) * (i + 0.5) / 140
        for a, b in g.h_runs(y):
            c.dot((a + b) / 2, y, GREEN, 2)
        for a, b in rot.h_runs(y):
            c.dot((a + b) / 2, y, RED, 2)
    from measure_settling import skeleton_defect
    s = skeleton_defect(rot, g, lo, hi, wp.ref_for(ch))
    c.caption([f"{wp.label} ({wp.klass})  {ch} point symmetry, CENTRELINE domain",
               "green = the glyph's run midpoints; red = the same after a",
               "180-degree rotation about the ink-box centre",
               "where the two clouds separate is where the skeleton is not",
               "point-symmetric; the published *_point_symmetry_defect is an",
               "ink-AREA residual and is a different claim",
               f"skeleton rms = {s['rms']:.4f} of "
               f"{'x-height' if ch.islower() else 'cap'}; run-count mismatch "
               f"= {s['mismatch']:.3f}"])
    return c, f"skeleton_{ch}"


def probe_binocular_g(wp: SettlingProfile):
    g, c = base(wp, "g")
    x0, y0, x1, y1 = g.bounds
    w = x1 - x0
    eye = None
    for b in inner_boxes(g):
        if b[1] > BINOCULAR_EYE_FLOOR * wp.xh and b[3] > 0.70 * wp.xh:
            if eye is None or b[3] > eye[3]:
                eye = b
    lines = [f"{wp.label} ({wp.klass})  g: single- or two-storey?"]
    if eye is None:
        lines += ["no counter has its floor above 0.25 x-height:",
                  "this g is single-storey"]
        for b in inner_boxes(g):
            _box(c, b, GREEN, 2)
        c.caption(lines)
        return c, "binocular_g"
    _box(c, eye, GREEN, 2)
    d = wp.m_binocular_g()
    if "g_counter_right_over_ink_width" in d:
        cl = x0 + d["g_counter_left_over_ink_width"] * w
        cr = x0 + d["g_counter_right_over_ink_width"] * w
        cb = d["g_counter_bottom_over_x_height"] * wp.xh
        ct = d["g_counter_top_over_x_height"] * wp.xh
        _box(c, (cl, cb, cr, ct), RED, 2)
        ir = x0 + d["g_counter_ink_right_over_ink_width"] * w
        ib = d["g_counter_ink_bottom_over_x_height"] * wp.xh
        it = d["g_counter_ink_top_over_x_height"] * wp.xh
        il = x0 + d["g_counter_ink_left_over_ink_width"] * w
        _box(c, (il, ib, ir, it), ORANGE, 1)
        if "g_link_waist_v_over_x_height" in d:
            wy = d["g_link_waist_v_over_x_height"] * wp.xh
            c.hline(wy, PURPLE, 3, "link waist")
        if "g_ear_end_h_over_ink_width" in d:
            c.dot(x0 + d["g_ear_end_h_over_ink_width"] * w,
                  d["g_ear_end_v_over_x_height"] * wp.xh, PURPLE, 6)
        lines += [
            "green = the eye's COUNTER box (exact, a contour bbox)",
            "orange = the eye ring's INK box (counter grown by the local",
            "         stroke thickness)",
            "red = the eye ring's CENTRELINE box (grown by HALF of it) —",
            "      the domain V2 §8.8's interior `right`/`bottom` seeds live in",
            f"      right {d['g_counter_right_over_ink_width']:.3f} (seed 0.85), "
            f"bottom {d['g_counter_bottom_over_x_height']:.3f} (seed 0.40)",
            "purple line = the narrowest ink between eye and loop (the link);",
            "purple dot = the ear's furthest-right ink"]
    else:
        lines.append("eye found but the ring could not be bracketed")
    c.caption(lines)
    return c, "binocular_g"


def probe_stem_inset(wp: SettlingProfile):
    g, c = base(wp, "a")
    x0, y0, x1, y1 = g.bounds
    w = x1 - x0
    st = wp.stem_edges("a", 0.35, "right")
    c.hline(wp.xh * 0.35, (150, 150, 150), 1, "0.35 x-height")
    if st:
        c.seg((st[0], st[2]), (st[1], st[2]), RED, 6)
        c.vline(st[1], RED, 2)
        c.vline(x1, ORANGE, 2)
        c.caption([f"{wp.label} ({wp.klass})  a stem inset (the spur reach)",
                   "red = the RIGHTMOST run at 0.35 x-height (below the bowl's",
                   "      attachment, above the spur) — the stem",
                   "orange = the glyph's rightmost ink",
                   f"inset = {(x1 - st[1]) / w:.3f} of the ink width; the "
                   f"corpus authors a/double's stem at h 0.85, i.e. 0.150"])
    return c, "stem_inset"


def probe_tails(wp: SettlingProfile, ch: str = "t"):
    g, c = base(wp, ch)
    x0, y0, x1, y1 = g.bounds
    w = x1 - x0
    frac = 0.50 if ch == "l" else 0.55
    foot = 0.04 if ch == "l" else 0.05
    st = wp.stem_edges(ch, frac, "left" if ch == "l" else "widest")
    d = wp._tail(ch, frac, foot)
    c.hline(wp.xh * frac, (150, 150, 150), 1, "stem cut")
    c.hline(wp.xh * foot, (150, 150, 150), 1, "foot band")
    lines = [f"{wp.label} ({wp.klass})  {ch} tail (the device question)"]
    if st and d:
        c.seg((st[0], st[2]), (st[1], st[2]), RED, 6)
        r = g.h_runs(wp.xh * foot)
        far = r[-1][1]
        c.seg((st[1], wp.xh * foot), (far, wp.xh * foot), ORANGE, 5)
        lines += ["red = the stem run; orange = the reach from the stem's",
                  "      right edge to the foot's rightmost ink",
                  f"reach = {d['reach_over_lc_stem']:.3f} lowercase stems"]
        if "terminal_over_x_height" in d:
            c.hline(d["terminal_over_x_height"] * wp.xh, GREEN, 3, "terminal")
            lines.append(f"green = how high the tail climbs back: "
                         f"{d['terminal_over_x_height']:.3f} x-height")
        else:
            lines.append("no returning stroke inside the foot column: this "
                         "foot is not a tail")
    c.caption(lines)
    return c, f"tail_{ch}"


def probe_digit_terminal(wp: SettlingProfile, ch: str = "3"):
    key = {"3": "three", "5": "five", "9": "nine"}[ch]
    g, c = base(wp, ch)
    x0, y0, x1, y1 = g.bounds
    w, h = x1 - x0, y1 - y0
    c.vline(x0 + 0.40 * w, (150, 150, 150), 1)
    c.hline(y0 + 0.45 * h, (150, 150, 150), 1)
    d = wp._lower_left_terminal(ch)
    lines = [f"{wp.label} ({wp.klass})  {key} lower-left free terminal"]
    if d:
        yt = y0 + d["v_over_ink_height"] * h
        c.hline(yt, RED, 3, "terminal: ink stops here")
        lines += ["grey = the search window: the left 40% of the width, below",
                  "       0.45 of the ink height",
                  "red = where the free stroke's ink STOPS going up — the",
                  "      construction the digit corpus headers state",
                  f"      v {d['v_over_ink_height']:.3f} of the ink height"]
        if "shear_h_over_ink_width" in d:
            cx = x0 + d["shear_h_over_ink_width"] * w
            c.dot(cx, yt - 0.02 * h, GREEN, 6)
            lines.append(f"green = the terminal cut's centre, h "
                         f"{d['shear_h_over_ink_width']:.3f} (registry seed 0.10)")
    else:
        lines.append("no free terminal found in the window")
    c.caption(lines)
    return c, f"digit_terminal_{key}"


def probe_optical_centre(wp: SettlingProfile):
    g, c = base(wp, "B")
    x0, y0, x1, y1 = g.bounds
    h = y1 - y0
    best = None
    for i in range(61):
        y = y0 + h * (0.35 + 0.30 * i / 60)
        r = ink_right(g, y)
        if r is None:
            continue
        c.dot(r, y, FAINT, 2)
        if best is None or r < best[1]:
            best = (y, r)
    lines = [f"{wp.label} ({wp.klass})  B waist vs H bar (optical centre)"]
    if best:
        c.hline(best[0], RED, 3, "B waist")
        lines += ["faint = B's right edge through the middle 30%",
                  "red = the waist: where it comes furthest in",
                  f"      v {best[0] / wp.cap:.3f} of cap"]
    bars = wp.m_bars()
    hb = bars.get("H_bar_centre_over_cap_height")
    if hb is not None:
        c.hline(hb * wp.cap, GREEN, 3, "H bar centre")
        lines += [f"green = H's bar CENTRELINE height, {hb:.3f} of cap",
                  f"difference = {best[0] / wp.cap - hb:+.3f} of cap",
                  "(the waist is an ink extremum, the bar centre a run",
                  " midpoint: domains.json records the mixture)"]
    c.caption(lines)
    return c, "optical_centre"


def probe_j_tail(wp: SettlingProfile, ch: str = "j"):
    g, c = base(wp, ch)
    x0, y0, x1, y1 = g.bounds
    w = x1 - x0
    d = wp.m_j_y_tails()
    dsc = abs(wp.desc)
    for i in range(80):
        y = y0 + (0.0 - y0) * i / 80
        v = ink_left(g, y)
        if v is not None:
            c.dot(v, y, FAINT, 2)
    lines = [f"{wp.label} ({wp.klass})  {ch} descending tail"]
    key = f"{ch}_tail_terminal_over_descender"
    if key in d:
        c.hline(d[key] * dsc, RED, 3, "tail terminal")
        lines += ["faint = the leftmost ink walking up from the ink bottom",
                  "red = where it jumps right by 5% of the width: the tail",
                  "      letting go of the left side",
                  f"      {d[key]:.3f} of the face's descender"]
    else:
        lines.append("the leftmost ink never jumps: this tail does not hook")
    lines.append(f"depth = {d.get(ch + '_depth_over_descender', float('nan')):.3f}"
                 " of the face's descender")
    c.caption(lines)
    return c, f"tail_{ch}"


PROBES = {
    "bowl_attach_b": lambda wp: probe_bowl_attach(wp, "b"),
    "bowl_attach_a": lambda wp: probe_bowl_attach(wp, "a"),
    "bowl_attach_d": lambda wp: probe_bowl_attach(wp, "d"),
    "pr_bowl_P": lambda wp: probe_pr_bowl(wp, "P"),
    "pr_bowl_R": lambda wp: probe_pr_bowl(wp, "R"),
    "pr_bowl_B": lambda wp: probe_pr_bowl(wp, "B"),
    "mirror_b_d": lambda wp: probe_mirror(wp, "d"),
    "mirror_b_p": lambda wp: probe_mirror(wp, "p"),
    "mirror_b_q": lambda wp: probe_mirror(wp, "q"),
    "skeleton_s": lambda wp: probe_skeleton_symmetry(wp, "s"),
    "skeleton_S": lambda wp: probe_skeleton_symmetry(wp, "S"),
    "binocular_g": probe_binocular_g,
    "stem_inset": probe_stem_inset,
    "tail_t": lambda wp: probe_tails(wp, "t"),
    "tail_l": lambda wp: probe_tails(wp, "l"),
    "digit_terminal_three": lambda wp: probe_digit_terminal(wp, "3"),
    "digit_terminal_five": lambda wp: probe_digit_terminal(wp, "5"),
    "digit_terminal_nine": lambda wp: probe_digit_terminal(wp, "9"),
    "optical_centre": probe_optical_centre,
    "tail_j": lambda wp: probe_j_tail(wp, "j"),
    "tail_y": lambda wp: probe_j_tail(wp, "y"),
}

def jobs_for_replication_set():
    """``[(role, probe)]`` — every probe on every role of the replication set.

    This replaced a table that named three faces per probe.  The set is one
    medoid per style class, so the serif the old table went looking for is
    always in it, and *which* faces stand for the classes is the selection
    rule's answer rather than a choice made here.
    """
    import replication

    return [(role, probe) for role, _p, _k, _f in replication.roles()
            for probe in PROBES]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--font", default=None,
                    help="one face by its manifest label, or one role of the "
                         "replication set; no default, and this file names "
                         "no face")
    ap.add_argument("--probe")
    ap.add_argument("--all", action="store_true", default=True,
                    help="every probe on every role of the replication set")
    args = ap.parse_args(argv)

    corpus = {label: (klass, path, fam)
              for label, klass, path, fam in load_corpus()}
    # A role is not a corpus label — the rule resolves it to a file — so the
    # replication set is added to the lookup rather than found in it.
    import replication
    for role, path, klass, family in replication.roles():
        corpus.setdefault(role, (klass, path, family))
    out_dir = os.path.join(WIDE, "debug")
    os.makedirs(out_dir, exist_ok=True)

    if args.font and args.probe:
        jobs = [(args.font, args.probe)]
    else:
        jobs = jobs_for_replication_set()
        if not jobs:
            print("no replication set on this machine (fetch the population "
                  "and regenerate the embedding with tools/style_space.py)")
            return 1

    cache = {}
    n_ok = n_bad = 0
    drawn: dict = {}
    for font, probe in jobs:
        drawn.setdefault(probe, False)
        if font not in corpus:
            print(f"skip {font}: not in corpus")
            continue
        if font not in cache:
            klass, path, fam = corpus[font]
            cache[font] = SettlingProfile(path, font, klass, fam)
        try:
            c, name = PROBES[probe](cache[font])
        except Exception as exc:
            print(f"FAIL {font}/{probe}: {type(exc).__name__}: {exc}")
            n_bad += 1
            continue
        p = os.path.join(out_dir, f"{font}-{name}.png")
        c.img.save(p)
        drawn[probe] = True
        n_ok += 1
    # A probe that failed on SOME faces may simply not apply to them (no
    # binocular eye on a single-storey g).  A probe that could not be drawn on
    # ANY face of the replication set is the one that says something about the
    # code, so that is what the exit status reports.
    never = sorted(p for p, ok in drawn.items() if not ok)
    print(f"wrote {n_ok} overlays to {os.path.relpath(out_dir, ROOT)}"
          + (f" ({n_bad} probe/face combinations did not run)" if n_bad else ""))
    if never:
        print("NOT DRAWN ON ANY FACE: " + ", ".join(never))
    return 1 if never else 0


if __name__ == "__main__":
    raise SystemExit(main())
