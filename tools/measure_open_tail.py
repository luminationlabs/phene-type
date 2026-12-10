#!/usr/bin/env python3
"""Official probe: where the e's and the c's lower terminal ends, and how.

What this probe is for
----------------------
The e's lower terminal is cut from the quadrant that runs from the bowl's
bottom to its right extreme at the bar's height (``resolver/curves.py``,
``continuation_extreme``), stopped where the aperture is as open as the
genome says.  Over the slab faces that stroke runs further and flatter than
the quadrant can carry it: the tail reaches the right limit low and cut, and
ours stops short, still turning up.  The landed rows cannot say by how much.
``e_terminal_reach_over_ink_width`` and ``e_terminal_height_over_x_height``
(``measure_wide.py``) read the RIGHTMOST of the two points the aperture's
throat runs between, and on half the slab faces that point is the corner
under the bar, not the tail (the height row reads 0.21-0.23 on three slab
faces and 0.46-0.50 on the other three).  The c's lower terminal is the same
kind of end on a bowl with no bar.  This probe reads the tail itself.

What is measured, per face, on the e and on the c
-------------------------------------------------
* ``<g>_tail_tip_reach_over_ink_width`` -- the tail's rightmost ink, from the
  ink box's left over its width, sought from the ink bottom up to the
  throat's LOWER point (the lower of the two points the aperture probe,
  ``measure_refs.FontProfile.aperture``, returns).
* ``<g>_tail_tip_v_over_x_height`` -- the height of that rightmost ink over
  the face's x-height.
* ``<g>_tail_end_direction_deg`` -- the direction the tail arrives at its
  end, degrees above the horizontal (90 is a stroke arriving upright): the
  tangent of the tail's OUTER edge at the tip, from a quadratic in arc length
  fitted to that edge over 0.1-1.0 lowercase stems behind the tip.
* ``e_tail_cut_plane_deg`` -- the direction of the face that cuts the e's
  tail, from the horizontal, folded into 0..90: the orientation tensor of
  every outline segment within one stem of the tip whose outward normal
  faces along the tail's end direction by more than cos 60 degrees, weighted
  by its length times that facing.  The c's is measured the same way as
  ``c_tail_cut_plane_deg`` and NOT landed: the c's cut plane is a landed row
  already, ``c_lower_cut_plane_deg`` (``measure_aperture_terminal.py``),
  and the two are reported side by side.

Pre-registration
----------------
``METHOD`` was written, and the control rule run on our own builds, before
the population was read.  ``EXPECTED`` holds the first run's aggregates, the
reproduction guard's table.

    python tools/measure_open_tail.py --controls  # the control rule, our builds
    python tools/measure_open_tail.py --check     # reproduction guard
    python tools/measure_open_tail.py             # -> open_tail.json
"""

from __future__ import annotations

import math
import os
import sys
import tempfile
from typing import Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np                                    # noqa: E402

import probe                                          # noqa: E402
import analyze_wide                                   # noqa: E402
import measure_wide as mw                             # noqa: E402

ROOT, WIDE = probe.ROOT, probe.WIDE

GLYPHS: Tuple[str, ...] = ("e", "c")

#: the throat band's scan, the arc step, the rail window, the face radius
TIP_LINES = 120          # scanlines from the ink bottom to the throat point
STEP = 0.02              # lowercase stems, the outline's resampling step
RAIL = (0.10, 1.00)      # lowercase stems of outer edge behind the tip
FACE_RADIUS = 1.00       # lowercase stems around the tip
FACE_FACING = 0.50       # cos 60: how squarely a face segment faces the end
SENSE = 0.50             # lowercase stems: which way along the outline is back
#: the control rule's tolerances (degrees)
DIRECTION_TOL = 5.0
PLANE_TOL = 2.5

#: the two control builds, which resolve these ends differently by design:
#: the grotesque cuts both horizontal (`auto`), the humanist square to the
#: stroke plus 14 degrees.
OURS_BUILDS: Tuple[Tuple[str, str, str], ...] = (
    ("grotesque", "grotesque",
     os.path.join(ROOT, "genomes", "shipped", "neutral-grotesque.yaml")),
    ("humanist", "grotesque",
     os.path.join(ROOT, "genomes", "shipped", "humanist.yaml")),
)

METHOD: Dict[str, str] = {
    "conventions": (
        "measure_wide.WideProfile over the bound 72-face text population: "
        "the glyph's flattened outline (64 steps per curve, overlaps removed "
        "where the profile removes them), its exact ink box, the face's "
        "x-height (WideProfile.xh, the x's ink top) and lowercase stem "
        "(WideProfile.lc_stem, the median leftmost run of n h l i at half "
        "the x-height).  A glyph the face does not draw, or whose aperture "
        "probe finds no throat, is absent from that row's n.  Readings are "
        "rounded to six decimals."),
    "the tip": (
        "The throat is measure_refs.FontProfile.aperture's: the shortest "
        "segment between two outline points far apart along the outer "
        "contour whose midpoint is outside the ink.  Its LOWER point lies "
        "on the tail.  On 121 scanlines from the ink bottom to that point's "
        "height the rightmost ink is taken; the tip is that point.  Reach is "
        "its x from the ink box's left over the ink width; height is its y "
        "over the x-height."),
    "the end direction": (
        "The outline nearest the tip is resampled every 0.02 stems.  The "
        "sense along it that goes back down the tail is the one whose point "
        "0.5 stems away stands lower.  A quadratic in arc length is fitted "
        "to x and to y of that outer edge over 0.10-1.00 stems behind the "
        "tip; the direction is its tangent at the tip, pointing out of the "
        "glyph, in degrees above the horizontal.  On a curve the outer edge "
        "and the centreline share a direction at a common normal, which is "
        "why the edge stands in for the stroke."),
    "the cut plane": (
        "Every outline segment whose midpoint lies within 1.0 stem of the "
        "tip is weighted by its length times the component of its OUTWARD "
        "normal along the end direction, if that component exceeds 0.5 (the "
        "face faces the stroke's end within 60 degrees; the tail's own edges "
        "run along it and weigh nothing).  The orientation tensor of what "
        "remains gives the face's direction, folded into 0..90 from the "
        "horizontal, the way measure_aperture_terminal.py states "
        "c_lower_cut_plane_deg: 0 a horizontal face, 90 an upright one, "
        "90 minus the end direction a face square to the stroke."),
    "the control rule": (
        "Fixed before the population was read.  A direction or plane row "
        "LANDS only if the probe recovers, on both control builds "
        "(neutral-grotesque and humanist, renderer grotesque, seed 7), what "
        "their resolved terminal states: the direction within 5 degrees of "
        "the terminal's direction_deg, the plane within 2.5 degrees of its "
        "shear reference (horizontal 0, vertical 90, perpendicular the "
        "direction turned 90) plus its shear angle, folded the same way.  "
        "The reach and height rows read the ink box and need no control."),
    "the rows": (
        "Landed: e_tail_tip_reach_over_ink_width, e_tail_tip_v_over_x_height, "
        "e_tail_end_direction_deg, e_tail_cut_plane_deg, "
        "c_tail_tip_reach_over_ink_width, c_tail_tip_v_over_x_height and "
        "c_tail_end_direction_deg.  c_tail_cut_plane_deg is measured and "
        "held back: c_lower_cut_plane_deg is the c's landed cut plane.  "
        "Verdicts are tools/analyze_wide.py::analyse run unmodified at "
        "grain='class'."),
}

HELD_BACK = {"c_tail_cut_plane_deg": "c_lower_cut_plane_deg"}

EVERY_ROW: Tuple[str, ...] = tuple(
    f"{g}_{q}" for g in GLYPHS
    for q in ("tail_tip_reach_over_ink_width", "tail_tip_v_over_x_height",
              "tail_end_direction_deg", "tail_cut_plane_deg"))

LANDED: Tuple[str, ...] = tuple(m for m in EVERY_ROW if m not in HELD_BACK)


def _domain_entry(measure: str) -> Dict[str, object]:
    glyph = measure.split("_")[0]
    if measure.endswith("reach_over_ink_width"):
        typing = {"axis": "h", "domain": "h-position",
                  "reference": "own ink width",
                  "note": (f"{glyph}: the lower terminal's rightmost ink, "
                           f"sought from the ink bottom to the throat's lower "
                           f"point, from the ink box's left over its width")}
    elif measure.endswith("v_over_x_height"):
        typing = {"axis": "v", "domain": "v-position", "reference": "x-height",
                  "note": (f"{glyph}: the height of the lower terminal's "
                           f"rightmost ink over the face's x-height")}
    elif measure.endswith("direction_deg"):
        typing = {"axis": "none", "domain": "angle",
                  "reference": "degrees (no denominator)",
                  "note": (f"{glyph}: the direction the lower terminal "
                           f"arrives at its tip, degrees above the "
                           f"horizontal, from its outer edge's tangent there")}
    else:
        typing = {"axis": "none", "domain": "angle",
                  "reference": "degrees (no denominator)",
                  "note": (f"{glyph}: the face cutting the lower terminal, "
                           f"from the horizontal, folded into 0..90; 90 "
                           f"minus the end direction is a face square to "
                           f"the stroke")}
    return {"cross_subject": False, "space": "ink", "subject": glyph, **typing}


DOMAINS: Dict[str, Dict[str, object]] = {m: _domain_entry(m) for m in LANDED}

#: AGGREGATES -- population mean, then the four class means, to six decimals,
#: from the first run (2026-12-05).  No face is named and no per-face reading
#: appears in this file.
EXPECTED: Dict[str, Dict[str, float]] = {
    "e_tail_tip_reach_over_ink_width": {"mean": 0.97521, "sans/grotesque": 0.97711, "sans/humanist": 0.967258, "sans/geometric": 0.959576, "serif": 0.982215},
    "e_tail_tip_v_over_x_height": {"mean": 0.190284, "sans/grotesque": 0.237554, "sans/humanist": 0.118168, "sans/geometric": 0.2175, "serif": 0.188959},
    "e_tail_end_direction_deg": {"mean": 57.114947, "sans/grotesque": 68.886741, "sans/humanist": 42.465191, "sans/geometric": 59.10285, "serif": 56.932852},
    "e_tail_cut_plane_deg": {"mean": 35.220379, "sans/grotesque": 18.560689, "sans/humanist": 58.224569, "sans/geometric": 27.335405, "serif": 36.120094},
    "c_tail_tip_reach_over_ink_width": {"mean": 0.973246, "sans/grotesque": 0.978272, "sans/humanist": 0.891114, "sans/geometric": 0.999048, "serif": 0.994843},
    "c_tail_tip_v_over_x_height": {"mean": 0.216997, "sans/grotesque": 0.267215, "sans/humanist": 0.082725, "sans/geometric": 0.271206, "serif": 0.230237},
    "c_tail_end_direction_deg": {"mean": 58.493251, "sans/grotesque": 73.186183, "sans/humanist": 36.37075, "sans/geometric": 57.424132, "serif": 60.784126},
    "c_tail_cut_plane_deg": {"mean": 32.042656, "sans/grotesque": 12.364216, "sans/humanist": 48.220988, "sans/geometric": 34.859884, "serif": 35.034446},
}


# --------------------------------------------------------------------------
# geometry
# --------------------------------------------------------------------------

def _resample(contour: Sequence[Tuple[float, float]], step: float) -> np.ndarray:
    pts = list(contour) + [contour[0]]
    out = [pts[0]]
    for q in pts[1:]:
        x0, y0 = out[-1]
        d = math.hypot(q[0] - x0, q[1] - y0)
        while d >= step:
            f = step / d
            x0, y0 = x0 + f * (q[0] - x0), y0 + f * (q[1] - y0)
            out.append((x0, y0))
            d = math.hypot(q[0] - x0, q[1] - y0)
    return np.array(out[:-1] if len(out) > 1 else out)


def read_tail(gg, throat: Dict, xh: float, stem: float
              ) -> Dict[str, float]:
    """The four readings of one glyph's lower terminal (METHOD)."""
    if gg is None or gg.bounds is None or not throat.get("p1") or not stem:
        return {}
    x0, y0, x1, _y1 = gg.bounds
    w = x1 - x0
    if w <= 0:
        return {}
    low = min((throat["p1"], throat["p2"]), key=lambda q: q[1])
    best = (-math.inf, y0)
    for k in range(TIP_LINES + 1):
        y = y0 + (low[1] - y0) * k / TIP_LINES
        right = mw.ink_right(gg, y)
        if right is not None and right > best[0]:
            best = (right, y)
    tx, ty = best
    if not math.isfinite(tx):
        return {}
    out = {"tail_tip_reach_over_ink_width": (tx - x0) / w,
           "tail_tip_v_over_x_height": ty / xh}
    step = STEP * stem
    near = None
    for contour in gg.contours:
        R = _resample(contour, step)
        if len(R) < 8:
            continue
        d = np.hypot(R[:, 0] - tx, R[:, 1] - ty)
        i = int(np.argmin(d))
        if near is None or d[i] < near[0]:
            near = (float(d[i]), R, i)
    if near is None:
        return out
    _d, R, i = near
    n = len(R)
    k = int(round(SENSE * stem / step))
    sense = -1 if R[(i - k) % n][1] < R[(i + k) % n][1] else 1
    js = range(int(round(RAIL[0] * stem / step)),
               int(round(RAIL[1] * stem / step)) + 1)
    rail = np.array([R[(i + sense * j) % n] for j in js])
    arc = np.array([j * step for j in js])
    if len(rail) < 6:
        return out
    qx = np.polyfit(arc, rail[:, 0], 2)
    qy = np.polyfit(arc, rail[:, 1], 2)
    direction = math.degrees(math.atan2(-qy[1], -qx[1]))
    out["tail_end_direction_deg"] = direction
    ux, uy = math.cos(math.radians(direction)), math.sin(math.radians(direction))
    txx = txy = tyy = total = 0.0
    for contour in gg.contours:
        m = len(contour)
        for a in range(m):
            (ax, ay), (bx, by) = contour[a], contour[(a + 1) % m]
            xm, ym = 0.5 * (ax + bx), 0.5 * (ay + by)
            if math.hypot(xm - tx, ym - ty) > FACE_RADIUS * stem:
                continue
            dx, dy = bx - ax, by - ay
            length = math.hypot(dx, dy)
            if length <= 1e-9:
                continue
            dx, dy = dx / length, dy / length
            nx, ny = -dy, dx
            if gg.contains((xm + 0.5 * nx, ym + 0.5 * ny)):
                nx, ny = -nx, -ny
            facing = nx * ux + ny * uy
            if facing <= FACE_FACING:
                continue
            weight = length * facing
            txx += weight * dx * dx
            txy += weight * dx * dy
            tyy += weight * dy * dy
            total += weight
    if total > 0:
        out["tail_cut_plane_deg"] = abs(
            0.5 * math.degrees(math.atan2(2 * txy, txx - tyy)))
    return out


def measure_face(profile: "mw.WideProfile") -> Dict[str, float]:
    """``{'<g>_tail_<quantity>': value}`` for the e and the c."""
    out: Dict[str, float] = {}
    if not profile.xh or not profile.lc_stem:
        return out
    for g in GLYPHS:
        got = read_tail(profile.g(g), profile.ap(g), profile.xh,
                        profile.lc_stem)
        for key, value in got.items():
            out[f"{g}_{key}"] = round(float(value), 6)
    return out


# --------------------------------------------------------------------------
# the control rule
# --------------------------------------------------------------------------

def _fold(angle: float) -> float:
    return abs(((angle + 90.0) % 180.0) - 90.0)


def resolved_ends(result) -> Dict[str, Dict[str, float]]:
    """What each control build's resolver states at the two ends."""
    out: Dict[str, Dict[str, float]] = {}
    for g in GLYPHS:
        glyph = result.resolved[g]
        node = "end"
        term = [t for t in glyph.terminals if t.id == node][0]
        ref = {"horizontal": 0.0, "vertical": 90.0,
               "perpendicular": term.direction_deg + 90.0}[term.shear_reference]
        out[g] = {"tail_end_direction_deg": term.direction_deg,
                  "tail_cut_plane_deg": _fold(ref + term.shear_angle_deg)}
    return out


def controls() -> Dict[str, Dict[str, Dict[str, Optional[float]]]]:
    """``{build: {glyph: {quantity: (read, resolved)}}}``."""
    from pathlib import Path

    from phene_type import api
    from phene_type.schema.loader import load_corpus, load_genome

    corpus = load_corpus(Path(ROOT) / "corpus")
    table: Dict[str, Dict[str, Dict[str, Optional[float]]]] = {}
    for name, renderer, genome in OURS_BUILDS:
        result = api.build(corpus, load_genome(Path(genome)),
                           renderer=renderer, seed=7, epoch=0)
        want = resolved_ends(result)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, f"{name}.otf")
            api.save_font(result.font, path)
            got = measure_face(mw.WideProfile(path, name, "control"))
        table[name] = {g: {q: (got.get(f"{g}_{q}"), want[g][q])
                           for q in want[g]} for g in GLYPHS}
    return table


def control_passes(table) -> Dict[str, bool]:
    """``{measure: passes}`` for every direction and plane row."""
    out: Dict[str, bool] = {}
    for g in GLYPHS:
        for q, tol in (("tail_end_direction_deg", DIRECTION_TOL),
                       ("tail_cut_plane_deg", PLANE_TOL)):
            ok = True
            for name, *_ in OURS_BUILDS:
                read, want = table[name][g][q]
                if read is None or abs(read - want) > tol:
                    ok = False
            out[f"{g}_{q}"] = ok
    return out


def _print_controls() -> int:
    table = controls()
    verdict = control_passes(table)
    for g in GLYPHS:
        for q in ("tail_end_direction_deg", "tail_cut_plane_deg"):
            cells = "  ".join(
                f"{name}: read {table[name][g][q][0]!s:>9.9} resolved "
                f"{table[name][g][q][1]:7.2f}" for name, *_ in OURS_BUILDS)
            print(f"  {g}_{q:24s} {cells}  "
                  f"{'passes' if verdict[f'{g}_{q}'] else 'FAILS'}")
    return 0 if all(verdict.values()) else 1


# --------------------------------------------------------------------------
# the run
# --------------------------------------------------------------------------

def analyse(measures: Dict[str, Dict[str, float]]) -> List[Dict]:
    rows, _pop = PROBE.analyse(measures, keep=EVERY_ROW, mode="finite")
    rank = {m: i for i, m in enumerate(EVERY_ROW)}
    rows = [r for r in rows if r["measure"] in rank]
    rows.sort(key=lambda r: rank[r["measure"]])
    return rows


def _aggregates(rows: Sequence[Dict]) -> Dict[str, Dict[str, float]]:
    out: Dict[str, Dict[str, float]] = {}
    for r in rows:
        cell = {"mean": round(float(r["mean"]), 6)}
        for klass in analyze_wide.CLASSES:
            entry = r["classes"].get(klass)
            if entry and entry.get("n"):
                cell[klass] = round(float(entry["mean"]), 6)
        out[r["measure"]] = cell
    return out


def _check() -> int:
    sweep = PROBE.sweep()
    got = _aggregates(analyse(sweep.measures))
    bad: List[str] = []
    for measure, want in EXPECTED.items():
        have = got.get(measure)
        if have is None:
            bad.append(f"{measure}: not measured")
            continue
        for key, value in want.items():
            if have.get(key) != value:
                bad.append(f"{measure}.{key}: {have.get(key)!r} != {value!r}")
    if bad:
        print("REPRODUCTION FAILED:")
        for line in bad:
            print("  " + line)
        return 1
    print(f"reproduction: {sum(len(v) for v in EXPECTED.values())} "
          f"pre-registered aggregates reproduced")
    return 0


def _print_expected() -> int:
    sweep = PROBE.sweep()
    print("EXPECTED: Dict[str, Dict[str, float]] = {")
    for measure, cell in _aggregates(analyse(sweep.measures)).items():
        body = ", ".join(f'"{k}": {v!r}' for k, v in cell.items())
        print(f'    "{measure}": {{{body}}},')
    print("}")
    return 0


class OpenTail(probe.Probe):
    """Where the e's and the c's lower terminal ends, and how it is cut."""

    module = "measure_open_tail"
    batch = "open-tail"
    out = "open_tail.json"
    landed = LANDED
    keep = "finite"
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the e's and the c's lower terminal: its tip, the "
                  "direction it arrives in and the face that cuts it")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        """The plainer wide profile: the aperture probe and the ink box."""
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {klass:15s} {len(row):2d} readings", flush=True)

    def official_run(self, **kw):
        sweep = self.sweep()
        rows = analyse(sweep.measures)
        landed = self.stamp([dict(r) for r in rows])
        dropped = self.dropped(landed)
        self.report(landed, dropped)
        for r in rows:
            if r["measure"] in HELD_BACK:
                print(f"  held back: {r['measure']} (the c's landed cut plane "
                      f"is {HELD_BACK[r['measure']]})  mean {r['mean']:.4f}")
        return self.header(fonts=sweep.measures, classes=sweep.classes,
                           rows=landed, dropped_rows=dropped,
                           domains=self.domains_for(landed))

    check = staticmethod(_check)

    def arguments(self, ap):
        ap.add_argument("--print-expected", action="store_true",
                        help="print the aggregate table this code measures")
        ap.add_argument("--controls", action="store_true",
                        help="run the control rule on our two builds")

    def dispatch(self, args):
        if args.print_expected:
            return _print_expected()
        if args.controls:
            return _print_controls()
        return None


PROBE = OpenTail()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
