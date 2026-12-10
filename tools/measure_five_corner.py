#!/usr/bin/env python3
"""Official probe: five's RENDERED shoulder corner.

five's shoulder corner is placed by ``observed(five_shoulder_spring)``, a
ledger row whose own ``degenerate:`` note calls it *"ONE approximate reading
(~0.60), recorded over the three together because the source separates none"*.
That row is a **skeleton** coordinate -- a node's ``v:`` -- while the corner
the eye reads is **ink**.  This module measures the rendered corner
like-for-like across the replication set, the 72-face bound population and our
own build, so the two can be compared.

What "the corner" is, geometrically
-----------------------------------
five's drop travels DOWN and the bowl leaves it travelling RIGHT: a LEFT turn.
The bowl then turns right all the way round, so the sense of the turn reverses
at the shoulder, and that reversal is why there is a corner there at all.  On a
left turn the OUTER side is the drop's own LEFT edge, so the outer corner --
the sharp point at the bottom-left of the drop, the one the eye reads -- sits
about half a stroke width BELOW the skeleton node, and the inner corner (the
drop's right edge meeting the bowl's upper edge) sits about half a stroke width
ABOVE it.  The two bracket the centreline, and their midpoint is the ink
domain's own estimate of where the skeleton shoulder is.

Three quantities, two landed
----------------------------
``five_corner_v_over_ink_height``
    the OUTER corner: the one the eye reads, as a number.
``five_shoulder_centre_v_over_ink_height``
    the midpoint of the two corners: the shoulder's centreline height, which is
    the quantity a skeleton node's ``v:`` must state.
``five_corner_inner_v_over_height`` (diagnostic, NOT landed)
    the INNER corner.  It is exactly ``2 x centre - outer``, i.e. linearly
    dependent on the two rows above, and the standing rule (see
    ``measure_shape_quality.py`` on U's mirror defect) is not to land a row a
    landed row already states.  It is reported beside them because the
    replication set reads **0.58-0.63** there, which is the neighbourhood of
    the corpus's own 0.60.

``--check`` asserts this code reproduces every published number on both sides
of the pipeline: the replication set and our own corpus built
``--renderer grotesque --seed 7``.

Two populations, deliberately distinguished:

* the **replication set** -- the subset the selection rule chooses out of the
  population, one representative per style class, addressed by ROLE and
  resolved at run time (``tools/replication.py``), plus our own shipped
  corpus.  ``--check`` is about this set only.
* the **bound population** -- the 72-face bound text-face population, which is
  the population ``verdicts.json`` states and ``phene-type evidence`` binds.
  Every landed row is over that population.

    python tools/measure_five_corner.py --check    # reproduction guard
    python tools/measure_five_corner.py            # -> five-corner.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.
"""
from __future__ import annotations

import os
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

import probe                                                   # noqa: E402
from measure_settling import SettlingProfile                   # noqa: E402
from measure_shape_quality import (                            # noqa: E402
    OURS_GENOME, OURS_RENDERER, OURS_SEED, _flatten, _runs, build_ours)

ROOT, WIDE = probe.ROOT, probe.WIDE

#: the drop's own band: high enough to be clear of the shoulder, low enough to
#: be clear of the bar's underside on every face of the bound population.
BAND: Tuple[float, float] = (0.70, 0.80)
BAND_N = 21
#: a departure of this much of the ink width means the edge has stopped being
#: the drop's.  The same 0.02-of-a-width idea as wave 5's U springing probe,
#: opened to 0.05 because the drop's edges leave into a corner and not a curve.
DEPART_TOL = 0.05
#: the scan's coarse step and the floor it gives up at, then bisection.
SCAN_STEP = 0.002
SCAN_FLOOR = 0.20
BISECT = 20
#: guards -- a face whose 5 is not built as "a drop the bowl leaves" is skipped
#: rather than reported wrong.
MAX_DROP_WIDTH = 0.40          # of the ink width, inside BAND
MAX_FIT_RESIDUAL = 0.010       # of the ink width, inside BAND
CORNER_RANGE = (0.25, 0.70)    # of the ink height

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry comes from SettlingProfile.cg() (always "
        "overlap-simplified, measure_settling.py's module docstring explains "
        "why).  The glyph's frame is the union of its CONTOURS' bounding "
        "boxes, as in every wave-5 probe, and every quantity is a within-glyph "
        "ratio over that box: `v` is the fraction of the glyph's own INK "
        "height.  Our own geometry is the built font's outlines, flattened at "
        "64 steps per cubic, always `--renderer grotesque --seed 7`."),
    "the drop": (
        "At each scanline the DROP is the FIRST ink run -- the leftmost -- "
        "because below the bar and above the bowl's aperture the leftmost ink "
        "of a 5 is its drop and nothing else.  The drop's two edges are that "
        "run's left and right ends.  Over the reference band v 0.70..0.80 (21 "
        "scanlines) each edge is fitted by least squares with a straight line, "
        "which is what the drop is and which absorbs its lean (the 5's drop "
        "leans right going up in every reference; five_drop_slope states it)."),
    "five_corner_v_over_ink_height": (
        "Scanning DOWN from v 0.70 in steps of 0.002, the OUTER corner is the "
        "lowest v at which the drop's LEFT edge is still within 0.05 of the "
        "ink width of its own fitted line, contiguously from the band; the "
        "bracketing pair is then bisected 20 times.  Below that height the "
        "leftmost ink is no longer the drop -- five's counter is open to the "
        "left, so the reading jumps clear across the glyph -- and the corner "
        "is exactly where it stops being the drop.  This is the sharp point at "
        "the bottom-left of the drop: the corner the eye reads, and the "
        "quantity the ledger's row is about."),
    "five_corner_inner_v_over_height": (
        "The same scan on the drop's RIGHT edge: the lowest v at which it is "
        "still the drop's, i.e. where the drop's right edge runs into the "
        "bowl's upper edge.  DIAGNOSTIC, not landed -- it is 2 x centre minus "
        "outer, so a landed row would restate two landed rows."),
    "five_shoulder_centre_v_over_ink_height": (
        "The midpoint of the outer and inner corners.  The two corners sit "
        "about half a stroke width either side of the skeleton's shoulder "
        "node (outer BELOW, because the drop-to-bowl turn is a left turn and "
        "the drop's left edge is its outer side), so their midpoint is the ink "
        "domain's estimate of the centreline height a node's `v:` must state.  "
        "Cross-checked against `outer + perpendicular half-width` (the drop's "
        "run width inside the band, turned perpendicular by its own fitted "
        "lean): the two agree to within 0.013 on every role of the "
        "replication set, and both are reported."),
    "guards": (
        "A face is SKIPPED, not guessed at, unless inside the band the drop's "
        "run is narrower than 0.40 of the ink width, its LEFT edge's fitted "
        "line has max residual under 0.010 of the ink width (the drop really "
        "is straight there), and the outer corner lands inside v 0.25..0.70.  "
        "The inner corner additionally needs the RIGHT edge to pass the same "
        "residual bar -- a serif or a flag inside the band bends it -- so "
        "`five_shoulder_centre_v_over_ink_height` has the smaller n and "
        "`five_corner_v_over_ink_height`, the quantity the ledger's row is "
        "about, keeps every face whose drop is a drop.  n is reported; the "
        "minimum-n bar "
        "(analyze_wide.MIN_N_ABS / MIN_N_FRAC) decides whether a row is landed "
        "at all."),
}

#: Expected readings, four significant places.  The reference columns are the
#: REPLICATION SET's ROLES -- which face each role resolves to is the selection
#: rule's answer, recomputed from the population at run time
#: (``tools/replication.py``) -- and they are FIXED: they move only if this
#: code or that answer moves.  The ``ours`` column is a LIVE reproduction guard
#: on our own build and moves when five's geometry moves; the ``diagnosis``
#: value kept beside it is what the same guard read before the shoulder was
#: re-placed, because deleting the number a guard was written against destroys
#: what it guards.
EXPECTED: Dict[str, Dict[str, float]] = {
    "outer": {"grotesque-representative": 0.5074,
              "humanist-representative": 0.5288,
              "geometric-representative": 0.5121,
              "serif-representative": 0.5150,
              "ours": 0.4863},                       # diagnosis: 0.5342
    "inner": {"grotesque-representative": 0.6013,
              "humanist-representative": 0.6266,
              "geometric-representative": 0.6060,
              "serif-representative": 0.5804,
              "ours": 0.6274},                       # diagnosis: 0.6767
    "centre": {"grotesque-representative": 0.5543,
               "humanist-representative": 0.5777,
               "geometric-representative": 0.5590,
               "serif-representative": 0.5477,
               "ours": 0.5568},                      # diagnosis: 0.6055
    "centre_perp": {"grotesque-representative": 0.5667,
                    "humanist-representative": 0.5806,
                    "geometric-representative": 0.5691,
                    "serif-representative": 0.5574,
                    "ours": 0.5511}                  # diagnosis: 0.5990
}

#: the rows this probe lands in the bound artifact, in artifact order.
NEW_ROWS: Tuple[str, ...] = (
    "five_corner_v_over_ink_height",
    "five_shoulder_centre_v_over_ink_height",
)

DOMAINS: Dict[str, Dict[str, object]] = {
    "five_corner_v_over_ink_height": {
        "axis": "v", "cross_subject": False, "domain": "v-position",
        "reference": "own ink height", "space": "ink", "subject": "five",
        "note": ("the OUTER corner where the drop's left edge turns into the "
                 "bowl -- the sharp point at the bottom-left of the drop, "
                 "which is the corner the eye reads.  INK, not skeleton: it "
                 "sits about half a stroke width below the shoulder node")},
    "five_shoulder_centre_v_over_ink_height": {
        "axis": "v", "cross_subject": False, "domain": "v-position",
        "reference": "own ink height", "space": "ink", "subject": "five",
        "note": ("the shoulder junction's CENTRELINE height, read as the "
                 "midpoint of the outer and inner corners -- the ink domain's "
                 "estimate of the quantity a skeleton node's `v:` states.  "
                 "five_corner_v_over_ink_height is the outer corner, half a stroke "
                 "width below it")},
}


# --------------------------------------------------------------------------
# the probe
# --------------------------------------------------------------------------

def _box(contours) -> Tuple[float, float, float, float]:
    xs = [p[0] for c in contours for p in c]
    ys = [p[1] for c in contours for p in c]
    return min(xs), max(xs), min(ys), max(ys)


def probe_five_corner(contours, h_runs) -> Dict[str, float]:
    """The outer corner, the inner corner and the centreline between them."""
    x0, x1, y0, y1 = _box(contours)
    width, height = x1 - x0, y1 - y0
    if width <= 0 or height <= 0:
        return {}

    def drop(v: float) -> Tuple[float, float]:
        runs = h_runs(y0 + v * height)
        if not runs:
            return float("nan"), float("nan")
        return (runs[0][0] - x0) / width, (runs[0][1] - x0) / width

    vs = np.linspace(BAND[0], BAND[1], BAND_N)
    left = np.array([drop(v)[0] for v in vs])
    right = np.array([drop(v)[1] for v in vs])
    if not (np.isfinite(left).all() and np.isfinite(right).all()):
        return {}
    if float(np.max(right - left)) > MAX_DROP_WIDTH:
        return {}                                   # not a drop: too wide
    design = np.vstack([vs, np.ones_like(vs)]).T
    fits = {}
    for side, edge in (("left", left), ("right", right)):
        slope, intercept = np.linalg.lstsq(design, edge, rcond=None)[0]
        residual = float(np.max(np.abs(edge - (slope * vs + intercept))))
        fits[side] = (float(slope), float(intercept), residual)
    if fits["left"][2] > MAX_FIT_RESIDUAL:
        return {}                                   # not straight: not a drop

    def departure(side: str, index: int) -> Optional[float]:
        slope, intercept, _ = fits[side]

        def on_drop(v: float) -> bool:
            edge = drop(v)[index]
            return bool(np.isfinite(edge)
                        and abs(edge - (slope * v + intercept)) <= DEPART_TOL)

        lo, last = BAND[0], BAND[0]
        while lo > SCAN_FLOOR:
            lo -= SCAN_STEP
            if not on_drop(lo):
                break
            last = lo
        else:
            return None                             # never leaves: not a 5
        for _ in range(BISECT):
            mid = 0.5 * (lo + last)
            if on_drop(mid):
                last = mid
            else:
                lo = mid
        return float(last)

    outer = departure("left", 0)
    if outer is None or not (CORNER_RANGE[0] < outer < CORNER_RANGE[1]):
        return {}

    aspect = width / height
    lean = fits["left"][0] * aspect                 # dx/dv, isotropic
    out = {"five_corner_v_over_ink_height": outer,
           "five_drop_lean_dx_dv": lean}

    #: the drop's RIGHT edge is a stricter ask -- a serif or a flag inside the
    #: band bends it -- and only the inner corner needs it.  A face whose left
    #: edge is a straight drop still states the OUTER corner, which is the
    #: quantity the eye reads; the centre row simply has the
    #: smaller n, and both are reported.
    if fits["right"][2] > MAX_FIT_RESIDUAL:
        return out
    inner = departure("right", 1)
    if inner is None or not (CORNER_RANGE[0] < inner < CORNER_RANGE[1]):
        return out
    if inner <= outer:
        return out
    thickness = float(np.median(right - left)) * aspect
    half_perp = 0.5 * thickness / float(np.hypot(1.0, lean))
    out.update({
        "five_corner_inner_v_over_height": inner,
        "five_shoulder_centre_v_over_ink_height": 0.5 * (outer + inner),
        "five_shoulder_centre_perp_v_over_height": outer + half_perp,
        "five_drop_thickness_over_height": thickness,
    })
    return out


def measure_face(profile: SettlingProfile) -> Dict[str, float]:
    g = profile.cg("5")
    if g is None:
        return {}
    try:
        return probe_five_corner(g.contours, g.h_runs)
    except Exception:
        return {}


def measure_ours(result) -> Dict[str, float]:
    polys = _flatten(result.outlines["five"], steps=64)
    return probe_five_corner(polys, lambda y: _runs(polys, y, 0))


# --------------------------------------------------------------------------
# the reproduction guard
# --------------------------------------------------------------------------

_SCALAR: Tuple[Tuple[str, str, int], ...] = (
    ("outer", "five_corner_v_over_ink_height", 4),
    ("inner", "five_corner_inner_v_over_height", 4),
    ("centre", "five_shoulder_centre_v_over_ink_height", 4),
    ("centre_perp", "five_shoulder_centre_perp_v_over_height", 4),
)


def percentile_of(value: float, values: Sequence[float]) -> float:
    """The fraction of the population at or below ``value``, as a percent."""
    arr = np.asarray(sorted(values), float)
    return float(100.0 * np.searchsorted(arr, value, side="right") / len(arr))


class FiveCorner(probe.Probe):
    """The corner diagnosis on 5's bowl."""

    module = "measure_five_corner"
    batch = "five-corner"
    out = "five-corner.json"
    landed = NEW_ROWS
    keep = "landed"
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the five-corner diagnosis batch -- five's rendered "
                  "shoulder corner against the skeleton row that places it")
    population_note = (
        probe.REPLICATION_NOTE
        + f", plus our own build (--renderer {OURS_RENDERER} "
          f"--seed {OURS_SEED})")

    measure_face = staticmethod(measure_face)

    def official_run(self, **kw):
        sweep = self.sweep()
        rows, _pop = self.analyse(sweep.measures)
        landed = self.stamp(rows)
        dropped = self.dropped(landed)
        self.report(landed, dropped)

        ours = measure_ours(build_ours())
        refs = {label: measure_face(p)
                for label, p in self.replication_profiles()}

        where: Dict[str, object] = {}
        for measure in ("five_corner_v_over_ink_height",
                        "five_corner_inner_v_over_height",
                        "five_shoulder_centre_v_over_ink_height",
                        "five_shoulder_centre_perp_v_over_height",
                        "five_drop_thickness_over_height",
                        "five_drop_lean_dx_dv"):
            vals = [row[measure] for row in sweep.measures.values()
                    if measure in row]
            if not vals or measure not in ours:
                continue
            arr = np.asarray(vals, float)
            where[measure] = {
                "ours": ours[measure],
                "percentile": percentile_of(ours[measure], vals),
                "n": len(vals),
                "mean": float(arr.mean()), "median": float(np.median(arr)),
                "sd": float(arr.std(ddof=1)),
                "min": float(arr.min()), "max": float(arr.max()),
                "p10": float(np.percentile(arr, 10)),
                "p90": float(np.percentile(arr, 90)),
                "replication_set": {k: refs[k].get(measure) for k in refs},
            }
            entry = where[measure]
            print(f"\n{measure}: ours {entry['ours']:.4f} -> "
                  f"percentile {entry['percentile']:.1f} of {entry['n']} "
                  f"faces (median {entry['median']:.4f}, "
                  f"[{entry['min']:.4f}, {entry['max']:.4f}])")

        return self.header(ours=ours, replication_set=refs,
                           fonts=sweep.measures, rows=landed,
                           dropped_rows=dropped, where_we_sit=where,
                           domains=self.domains)

    def readings(self):
        faces = {label: measure_face(p)
                 for label, p in self.replication_profiles()}
        print(f"replication set: {len(faces)} role(s) "
              f"({', '.join(faces) or 'none on this machine'}) "
              f"+ our own build")
        print(f"  ours: --renderer {OURS_RENDERER} --seed {OURS_SEED}, "
              f"{os.path.relpath(OURS_GENOME, ROOT)}")
        faces["ours"] = measure_ours(build_ours())
        return faces

    def check(self) -> int:
        """Assert this code reproduces every number in ``EXPECTED``."""
        faces = self.readings()
        bad: List[str] = []
        for published, measure, places in _SCALAR:
            for face, expect in EXPECTED[published].items():
                if face not in faces:
                    print(f"  -- {published}/{face}: not on this machine; "
                          f"skipped")
                    continue
                got = faces[face].get(measure)
                got_r = round(got, places) if isinstance(got, float) else got
                if got_r != expect:
                    bad.append(f"{published}/{face}: {got_r!r} != {expect!r}")
                print(f"  [{'OK ' if got_r == expect else 'BAD'}] "
                      f"{published}/{face:40s} {got_r}")
        return self.verdict(bad, sum(len(EXPECTED[p]) for p, *_ in _SCALAR))


PROBE = FiveCorner()
probe.expose(PROBE, globals())

#: the guard's reference columns, by ROLE.  Kept as a module-level name
#: because three probes and their tests have always called it that.
_ref_profiles = PROBE.replication_profiles

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
