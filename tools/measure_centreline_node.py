#!/usr/bin/env python3
"""Where two CENTRELINES cross at a join.

Six ledger seeds spell a ``meets: around:`` -- ``Q``'s tail root, ``g``'s
ear root and its link's top and foot, and ``6``'s and ``9``'s joints -- and
the resolver places each of them ON the host ring's constructed CENTRELINE,
at the declared angle in the ring's normalised frame.  So the quantity a
population probe has to state is the angle at which the BRANCH's centreline
crosses the HOST's, and nothing about ink.

The ink-boundary probe (``tools/measure_junction_angle.py``) reads where the
host's ink stops being one stroke, and misses the declared node by 3.3-32
degrees against a 2.0-degree control.  This module answers that with the
MEDIAL AXIS rather than the ink boundary: the glyph's ink is thinned to a
one-pixel skeleton, which is the centreline the corpus speaks in.

**RESULT: REFUSED AT THE CONTROL.  This module lands no row and is not in
``tools/probe.py``'s ``PROBES``.**  Both designs below were pre-registered
and then run against the four shipped genomes, whose declared node this probe
must reproduce to 2.0 degrees before any population face is touched
(:data:`CONTROL_TOL`).  Neither came within it at any site on any genome;
:data:`CONTROL` is the table, and the six ledger rows carry the numbers in
their own ``refused:``.  The module is kept because a refusal leaves the
record as the evidence for the next design, and because the two readings are
reproducible: ``--control`` re-measures them and ``--check`` asserts they are
what is recorded here.

    python tools/measure_centreline_node.py            # the control table
    python tools/measure_centreline_node.py --check    # against CONTROL

WHAT THE TWO DESIGNS READ
-------------------------
``branch``  the BRANCH POINT of the medial axis nearest the host ring, read
            as a ring angle.  It is where the axis forks, which is not where
            the centrelines cross: the fork stands off along the bisector by
            about half a stroke over ``tan(theta/2)``, so it is close at a
            square join and far at a shallow one.  The control shows exactly
            that shape -- about 5 degrees at ``Q`` and ``g``, 35 to 39 at
            ``6`` and ``9``.
``cross``   the second design, which extends the branch's OWN axis, sampled
            clear of the merge, until it meets the host ring's centreline --
            the ring's radius profile ``R(theta)``, fitted from the skeleton
            OUTSIDE the branch's sector so the branch cannot contaminate it.
            That is the crossing itself rather than a proxy for it, and it is
            better at three sites and worse at ``g``'s link top; at ``6`` and
            ``9`` the branch's axis never meets the profile at all, which is
            the tangential join saying it has no crossing to state.

Neither is tuned: every constant below was fixed before the first reading and
none was moved after one.  No face is named here or in anything this prints.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple
import math

import numpy as np

import probe as probe_base                                     # noqa: E402
import measure_junction_angle as mja                           # noqa: E402
from measure_probe_batch import ProbeProfile                   # noqa: E402
from measure_shape_quality import _flatten, _runs              # noqa: E402

ROOT = probe_base.ROOT

# -- pre-registered, and not moved after a reading --------------------------
#: Scanlines across the glyph's own bounding box; the pixel is square, so this
#: also fixes the column count.  A lowercase stem is about 40 pixels wide at
#: this resolution, which is where a thinning is stable.
RASTER_ROWS = 512
#: Spurs shorter than this many of the host ring's own stroke widths are the
#: rasterisation's noise and not a limb.  Endpoint erosion removes them; it
#: shortens every limb by the same amount and moves no interior fork.
PRUNE_STROKES = 0.6
#: Harmonics of the ring's radius profile ``R(theta)`` in its normalised
#: frame.  An ellipse is the second, a superellipse adds the fourth, and four
#: is past both without being free enough to follow a branch.
HARMONICS = 4
#: The window on the branch's own limb the axis is fitted over, in ring stroke
#: widths from the fork: far enough out to be clear of the merge, near enough
#: in that the limb has not yet turned.
NEAR_STROKES, FAR_STROKES = 0.75, 2.5
#: A fork this far off the ring's own radius is not this join's fork.
R_LO, R_HI = 0.55, 1.8
#: How far the branch's axis is walked, in ring stroke widths, looking for the
#: crossing.  Generous on purpose: a shallow join's crossing is far away, and
#: "no crossing" has to mean there is none rather than that the walk was short.
WALK_STROKES = (-6.0, 8.0)

#: **The bar, fixed before the run.**  On our own built outline -- where the
#: declared node is known exactly, because the resolver put it there -- the
#: population locator must reproduce that angle to this many degrees at every
#: site on every shipped genome.  A miss stops the probe before any population
#: face is measured, with the numbers recorded.
CONTROL_TOL = 2.0

#: The ring angle each site's node is DECLARED at, from the ledger seed the
#: site's ``meets: around:`` reads.  This is what the control compares to.
DECLARED: Dict[str, float] = {
    "Q_tail_joint": 301.1358,
    "g_ear_root": 48.1975,
    "g_link_top": 241.8777,
    "g_link_foot": 132.4495,
    "six_joint": 172.1967,
    "nine_joint": 355.944,
}

#: The ledger seed each site would have settled had the control passed.
SETTLES: Dict[str, str] = {
    "Q_tail_joint": "Q_tail_joint_angle",
    "g_ear_root": "g_ear_root_angle",
    "g_link_top": "g_link_top_angle",
    "g_link_foot": "g_link_foot_angle",
    "six_joint": "six_joint_angle",
    "nine_joint": "nine_joint_angle",
}

#: The sites, the hosts and the sectors are the ink-boundary probe's,
#: unchanged and deliberately so: only the LOCATOR is new, so the two probes'
#: numbers are about one place.
SITES = mja.SITES

METHOD = (
    "Per face and per site: the host ring is located by its closed COUNTER "
    "and its centreline box by the midpoints of the four runs bounding that "
    "counter (measure_junction_angle's own locator, unchanged), giving the "
    "ring's NORMALISED FRAME -- its centreline box mapped to the unit square, "
    "angles counter-clockwise from its right extreme.  The glyph's ink is then "
    "rasterised from its own scanline runs at 512 rows on a square pixel, "
    "thinned to a one-pixel medial axis by Zhang-Suen, and spurs shorter than "
    "0.6 of the ring's own stroke width are removed by endpoint erosion.  The "
    "ring's radius profile R(theta) is a four-harmonic least-squares fit to "
    "the axis's own radii OUTSIDE the site's sector, so the branch cannot "
    "shape the host.  Two readings come out of that axis.  BRANCH: the fork of "
    "the axis inside the sector whose radius is nearest R(theta), read as its "
    "ring angle.  CROSS: the branch's own limb -- the limb at the fork whose "
    "radii depart furthest from R(theta) -- fitted to a line over the window "
    "0.75 to 2.5 ring stroke widths out from the fork, walked from -6 to +8 "
    "stroke widths, and read where its radius crosses R(theta).  Every guard "
    "is a census kind and a reading, never a silent skip.  No face is named in "
    "any aggregate."
)


# ==========================================================================
# the medial axis
# ==========================================================================

def raster(g, rows: int = RASTER_ROWS):
    """``(mask, x0, y0, step)`` -- the glyph's ink on a square-pixel grid.

    Built from the glyph's own scanline runs, which is the one ink primitive
    every probe here shares, so the raster is the same ink the ink-domain
    probes read and not a second rendering of the outline.
    """
    x0, y0, x1, y1 = g.bounds
    pad = 0.02 * max(x1 - x0, y1 - y0)
    x0, y0, x1, y1 = x0 - pad, y0 - pad, x1 + pad, y1 + pad
    step = (y1 - y0) / rows
    cols = max(4, int(math.ceil((x1 - x0) / step)))
    mask = np.zeros((rows, cols), bool)
    for j in range(rows):
        y = y0 + (j + 0.5) * step
        for a, b in g.h_runs(y):
            lo = int(math.ceil((a - x0) / step - 0.5))
            hi = int(math.floor((b - x0) / step - 0.5))
            if hi >= lo:
                mask[j, max(0, lo):min(cols, hi + 1)] = True
    return mask, x0, y0, step


def _neighbours(m: np.ndarray) -> List[np.ndarray]:
    """The eight neighbours of every cell, in Zhang-Suen's P2..P9 order."""
    p = np.zeros((m.shape[0] + 2, m.shape[1] + 2), np.uint8)
    p[1:-1, 1:-1] = m
    return [p[0:-2, 1:-1], p[0:-2, 2:], p[1:-1, 2:], p[2:, 2:],
            p[2:, 1:-1], p[2:, 0:-2], p[1:-1, 0:-2], p[0:-2, 0:-2]]


def _crossing_number(m: np.ndarray) -> np.ndarray:
    """0 -> 1 transitions round each cell's neighbourhood.

    One is an endpoint, two an interior point, three or more a fork.  It is
    the count of transitions and not of neighbours because a diagonal pair is
    one limb and would otherwise read as two.
    """
    n = _neighbours(m.astype(np.uint8))
    seq = n + [n[0]]
    return sum(((seq[i] == 0) & (seq[i + 1] == 1)).astype(np.uint8)
               for i in range(8))


def thin(mask: np.ndarray) -> np.ndarray:
    """Zhang-Suen thinning to a one-pixel medial axis."""
    m = mask.astype(np.uint8)
    while True:
        changed = False
        for step in (0, 1):
            n = _neighbours(m)
            p2, p3, p4, p5, p6, p7, p8, p9 = n
            count = sum(n)
            transitions = _crossing_number(m)
            if step == 0:
                first, second = (p2 * p4 * p6) == 0, (p4 * p6 * p8) == 0
            else:
                first, second = (p2 * p4 * p8) == 0, (p2 * p6 * p8) == 0
            kill = ((m == 1) & (count >= 2) & (count <= 6)
                    & (transitions == 1) & first & second)
            if kill.any():
                m[kill] = 0
                changed = True
        if not changed:
            return m.astype(bool)


def prune(axis: np.ndarray, rounds: int) -> np.ndarray:
    """Erode endpoints ``rounds`` times: every shorter spur is gone."""
    m = axis.copy()
    for _ in range(max(0, rounds)):
        ends = m & (_crossing_number(m) <= 1)
        if not ends.any():
            return m
        m &= ~ends
    return m


def _blobs(m: np.ndarray) -> List[List[Tuple[int, int]]]:
    """Eight-connected components of a boolean mask."""
    index = list(zip(*np.nonzero(m)))
    lookup, seen, out = set(index), set(), []
    for seed in index:
        if seed in seen:
            continue
        stack, blob = [seed], []
        seen.add(seed)
        while stack:
            r, c = stack.pop()
            blob.append((r, c))
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    q = (r + dr, c + dc)
                    if q in lookup and q not in seen:
                        seen.add(q)
                        stack.append(q)
        out.append(blob)
    return out


def forks(axis: np.ndarray) -> List[Tuple[float, float]]:
    """Every fork of the axis, as a ``(row, col)`` centroid.

    Adjacent fork pixels are ONE fork: a thinned Y is three or four cells of
    crossing number three, and counting them separately would put three nodes
    within a pixel of each other.
    """
    pixels = axis & (_crossing_number(axis) >= 3)
    return [(float(np.mean([b[0] for b in blob])),
             float(np.mean([b[1] for b in blob])))
            for blob in _blobs(pixels)]


# ==========================================================================
# the ring's own frame, and the two readings in it
# ==========================================================================

def ring_stroke_width(g, box, stem: Optional[float]) -> Optional[float]:
    """The ring's own stroke width: the median of its four clean sides.

    ``measure_junction_angle._ring_frame``'s rule, one line over: a side whose
    run is wider than the separability guard is the branch merged into the
    ring there and is not the ring's width.
    """
    cl, cb, cr, ct = box
    xm, ym = 0.5 * (cl + cr), 0.5 * (cb + ct)
    below, above = mja._gap_runs(g.v_runs(xm), ym)
    left, right = mja._gap_runs(g.h_runs(ym), xm)
    halves = []
    for run in (below, above, left, right):
        if run is None:
            continue
        extent = run[1] - run[0]
        if stem and extent > mja.MERGE_FACTOR * stem:
            continue
        halves.append(0.5 * extent)
    return 2.0 * float(np.median(halves)) if halves else None


def ring_profile(theta: np.ndarray, radius: np.ndarray, sector):
    """``R(theta)``: the host ring's radius in its own normalised frame.

    Fitted OUTSIDE the site's sector, which is the whole reason it can be
    trusted inside it -- the branch lives in the sector and nowhere else, so a
    fit that never sees the branch states the host alone.
    """
    keep = np.array([not mja._in_sector(t, sector) for t in theta])
    keep &= (radius > 0.5) & (radius < 1.6)
    if int(keep.sum()) < 8 * HARMONICS:
        return None
    angle = np.radians(theta[keep])
    columns = [np.ones_like(angle)]
    for k in range(1, HARMONICS + 1):
        columns += [np.cos(k * angle), np.sin(k * angle)]
    coefficients, *_ = np.linalg.lstsq(np.vstack(columns).T, radius[keep],
                                       rcond=None)

    def profile(degrees: float) -> float:
        a = math.radians(degrees)
        out = coefficients[0]
        for k in range(1, HARMONICS + 1):
            out += (coefficients[2 * k - 1] * math.cos(k * a)
                    + coefficients[2 * k] * math.sin(k * a))
        return float(out)
    return profile


def probe_site(p, site) -> Tuple[Optional[float], Optional[float],
                                 Optional[str]]:
    """``(branch, cross, census kind)`` for one site on one face."""
    key, char, glyph, _frame, host, _join, sector, _from = site
    g, box, kind = mja._counters(p, char, host)
    if kind is not None:
        return None, None, kind
    stem = (getattr(p, "cap_stem", None) or p.lc_stem) if glyph == "Q" \
        else p.lc_stem
    centre, half, _imputed = mja._ring_frame(g, box, stem)
    if centre is None:
        return None, None, "open-loop"
    width = ring_stroke_width(g, box, stem)
    if not width:
        return None, None, "open-loop"

    mask, x0, y0, step = raster(g)
    axis = prune(thin(mask), max(1, int(round(PRUNE_STROKES * width / step))))

    rows, cols = np.nonzero(axis)
    if rows.size == 0:
        return None, None, "no-axis"
    xs = x0 + (cols + 0.5) * step
    ys = y0 + (rows + 0.5) * step
    us = (xs - centre[0]) / half[0]
    vs = (ys - centre[1]) / half[1]
    radii = np.hypot(us, vs)
    angles = np.degrees(np.arctan2(vs, us)) % 360.0
    profile = ring_profile(angles, radii, sector)
    if profile is None:
        return None, None, "no-ring-profile"

    best = None
    for fr, fc in forks(axis):
        x, y = x0 + (fc + 0.5) * step, y0 + (fr + 0.5) * step
        u, v = (x - centre[0]) / half[0], (y - centre[1]) / half[1]
        radius = math.hypot(u, v)
        angle = math.degrees(math.atan2(v, u)) % 360.0
        if not mja._in_sector(angle, sector) or not (R_LO <= radius <= R_HI):
            continue
        off = abs(radius - profile(angle))
        if best is None or off < best[0]:
            best = (off, fr, fc, angle, x, y)
    if best is None:
        return None, None, "no-fork"
    _off, fr, fc, branch_angle, fx, fy = best

    cross = _crossing(axis, (fr, fc), (fx, fy), x0, y0, step,
                      centre, half, width, profile)
    return branch_angle, cross, None


def _crossing(axis, fork_rc, fork_xy, x0, y0, step, centre, half, width,
              profile) -> Optional[float]:
    """Where the branch's own axis meets ``R(theta)``, or ``None``."""
    fx, fy = fork_xy
    cut = axis.copy()
    rr, cc = np.ogrid[:cut.shape[0], :cut.shape[1]]
    radius_px = 0.5 * width / step
    cut &= ~(((rr - fork_rc[0]) ** 2 + (cc - fork_rc[1]) ** 2)
             <= radius_px ** 2)
    limbs = []
    for blob in _blobs(cut):
        if len(blob) < 4:
            continue
        points = sorted(((x0 + (c + 0.5) * step, y0 + (r + 0.5) * step)
                         for r, c in blob),
                        key=lambda q: (q[0] - fx) ** 2 + (q[1] - fy) ** 2)
        head = points[:max(4, len(points) // 3)]
        departure = []
        for x, y in head:
            u, v = (x - centre[0]) / half[0], (y - centre[1]) / half[1]
            angle = math.degrees(math.atan2(v, u)) % 360.0
            departure.append(abs(math.hypot(u, v) - profile(angle)))
        limbs.append((float(np.median(departure)), points))
    if len(limbs) < 2:
        return None
    limbs.sort(key=lambda item: item[0])
    _departure, points = limbs[-1]           # the limb least like the host

    window = [q for q in points
              if NEAR_STROKES * width
              <= math.hypot(q[0] - fx, q[1] - fy) <= FAR_STROKES * width]
    if len(window) < 4:
        return None
    ax = np.array([q[0] for q in window])
    ay = np.array([q[1] for q in window])
    mx, my = float(ax.mean()), float(ay.mean())
    _u, _s, vt = np.linalg.svd(np.vstack([ax - mx, ay - my]).T,
                               full_matrices=False)
    dx, dy = float(vt[0][0]), float(vt[0][1])
    if dx * (fx - mx) + dy * (fy - my) < 0.0:
        dx, dy = -dx, -dy                    # walk towards the host

    previous = None
    for t in np.linspace(WALK_STROKES[0] * width, WALK_STROKES[1] * width,
                         4000):
        x, y = mx + dx * t, my + dy * t
        u, v = (x - centre[0]) / half[0], (y - centre[1]) / half[1]
        angle = math.degrees(math.atan2(v, u)) % 360.0
        gap = math.hypot(u, v) - profile(angle)
        if previous is not None and previous * gap <= 0.0 and previous != gap:
            return angle
        previous = gap
    return None


def measure_face(p) -> Dict[str, float]:
    """One face's readings, ``{measure: value}`` -- the probe contract."""
    out: Dict[str, float] = {}
    for site in SITES:
        key = site[0]
        try:
            branch, cross, kind = probe_site(p, site)
        except Exception as exc:                              # noqa: BLE001
            p.failures.append(f"{key}: {type(exc).__name__}: {exc}")
            continue
        if kind is not None:
            continue
        if branch is not None and np.isfinite(branch):
            out[f"{key}_medial_fork_ring_angle_deg"] = float(branch)
        if cross is not None and np.isfinite(cross):
            out[f"{key}_centreline_cross_ring_angle_deg"] = float(cross)
    return out


# ==========================================================================
# the control -- our own builds, where the declared node is known exactly
# ==========================================================================

class _Built(mja._Built):
    """A built glyph set, presented the way a population face is.

    ``measure_junction_angle``'s shim with ONE correction, which that probe
    never needed: its ``cap_stem`` is the widest run across ``H`` at half its
    height, and that run crosses the crossbar, so it reads the whole letter's
    width.  This probe's separability guard and its prune radius are both in
    stroke widths, so a cap stem six times too wide erases the axis.  The stem
    is read at a quarter height, where only the two stems are in the way, and
    it is the NARROWER of them.
    """

    def __init__(self, result):
        super().__init__(result)
        shape = self._shapes.get("H")
        if shape is not None:
            top = max(point[1] for contour in self._polys["H"]
                      for point in contour)
            runs = shape.h_runs(0.25 * top)
            if runs:
                self.cap_stem = min(run[1] - run[0] for run in runs)


#: **The control, as this locator read it** -- ``{house: {site: (branch,
#: cross)}}``, in degrees round the host ring, with ``None`` where the locator
#: stated nothing.  Every one of these is further than :data:`CONTROL_TOL`
#: from :data:`DECLARED`, which is what refused the locator.
CONTROL: Dict[str, Dict[str, Tuple[Optional[float], Optional[float]]]] = {
    "humanist": {
        "Q_tail_joint": (305.9577, 303.7098),
        "g_ear_root": (37.5370, 45.1050),
        "g_link_top": (238.1966, 225.4733),
        "g_link_foot": (126.5137, 138.0968),
        "six_joint": (137.9715, None),
        "nine_joint": (317.3021, None),
    },
    "neutral-grotesque": {
        "Q_tail_joint": (306.6141, 306.7908),
        "six_joint": (137.5249, None),
        "nine_joint": (318.7990, None),
    },
    "test-double-storey": {
        "Q_tail_joint": (306.6141, 306.7908),
        "g_ear_root": (37.7621, 42.6684),
        "g_link_top": (236.9645, 223.2593),
        "g_link_foot": (126.6674, 135.9213),
        "six_joint": (137.5249, None),
        "nine_joint": (318.7990, None),
    },
    "test-single-storey": {
        "Q_tail_joint": (306.6141, 306.7908),
        "six_joint": (137.5249, None),
        "nine_joint": (318.7990, None),
    },
}


def _delta(got: float, declared: float) -> float:
    return abs((got - declared + 180.0) % 360.0 - 180.0)


def control() -> Dict[str, Dict[str, Tuple[Optional[float],
                                           Optional[float]]]]:
    """Re-measure the control: the four shipped houses, live."""
    out: Dict[str, Dict[str, Tuple[Optional[float], Optional[float]]]] = {}
    for name, renderer, genome in mja.OURS_BUILDS:
        built = _Built(mja.build_ours(renderer, genome))
        per: Dict[str, Tuple[Optional[float], Optional[float]]] = {}
        for site in SITES:
            branch, cross, kind = probe_site(built, site)
            if kind is not None:
                continue
            per[site[0]] = (branch, cross)
        out[name] = per
    return out


def report(live=None) -> int:
    """Print the control table and say whether the bar is met."""
    live = control() if live is None else live
    worst = 0.0
    print(f"the control: our own builds, read by this locator; the bar is "
          f"{CONTROL_TOL} degrees at every site on every genome\n")
    for house in sorted(live):
        print(f"  {house}")
        for site in SITES:
            key = site[0]
            if key not in live[house]:
                print(f"    {key:16s} -- no reading (the genome does not "
                      f"draw this form)")
                continue
            branch, cross = live[house][key]
            declared = DECLARED[key]
            cells = []
            for label, got in (("fork", branch), ("cross", cross)):
                if got is None:
                    cells.append(f"{label} --")
                    continue
                delta = _delta(got, declared)
                worst = max(worst, delta)
                cells.append(f"{label} {got:8.3f} ({delta:+6.2f})")
            print(f"    {key:16s} declared {declared:8.3f}   "
                  + "   ".join(cells))
    print(f"\n  worst miss {worst:.2f} degrees against a bar of "
          f"{CONTROL_TOL}")
    if worst > CONTROL_TOL:
        print("  REFUSED: the locator does not reproduce our own declared "
              "node, so it cannot be trusted to state another face's.  It "
              "stops here and the six rows keep their seeds.")
        return 0
    print("  the bar is met")                      # pragma: no cover
    return 0                                       # pragma: no cover


def check() -> int:
    """Reproduce :data:`CONTROL` from a live run."""
    live = control()
    bad: List[str] = []
    for house, sites in sorted(CONTROL.items()):
        for key, want in sorted(sites.items()):
            got = live.get(house, {}).get(key)
            if got is None:
                bad.append(f"{house}/{key}: no reading this run")
                continue
            for label, a, b in (("fork", got[0], want[0]),
                                ("cross", got[1], want[1])):
                if (a is None) != (b is None):
                    bad.append(f"{house}/{key}/{label}: {a} != {b}")
                elif a is not None and abs(a - b) > 5e-4:
                    bad.append(f"{house}/{key}/{label}: {a:.4f} != {b:.4f}")
    total = sum(len(v) for v in CONTROL.values())
    print(f"reproduction: {total} control site(s) over "
          f"{len(CONTROL)} genome(s)")
    if bad:
        print("\nREPRODUCTION FAILED:")
        for line in bad:
            print("  " + line)
        return 1
    print("reproduction: every control reading is what this module records")
    return 0


class CentrelineNode(probe_base.Probe):
    """Where two centrelines cross at a join.  Refused at the control."""

    module = "measure_centreline_node"
    batch = "centreline-node"
    out = "centreline-node.json"
    #: **Empty, and that is the result.**  The control refused the locator, so
    #: no number of this probe's may enter the population artifact, and it is
    #: absent from ``probe.PROBES`` for the same reason: a module that
    #: lands no row is not part of the artifact's derivation.
    landed = ()
    no_face_names = True
    method = METHOD
    round_note = "the centreline-node locator -- REFUSED at the control"

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return ProbeProfile(path, label, klass, family)

    def official_run(self, **kw):                    # pragma: no cover
        raise SystemExit(
            "this probe lands no row: its locator was refused at the control "
            "(python tools/measure_centreline_node.py), so there is no "
            "official run to make")

    check = staticmethod(check)

    def arguments(self, ap):
        ap.add_argument("--control", action="store_true",
                        help="re-measure the control table (the default)")

    def dispatch(self, args):
        return report() if not args.check else None


PROBE = CentrelineNode()
probe_base.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
