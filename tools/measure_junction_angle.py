#!/usr/bin/env python3
"""The ``junction-angle`` rows: WHERE ROUND a ring a branch leaves it.

The method was pre-registered and nothing here departs from it.

Ten ledger seeds sat on six meetings, each spelled ``on(<ring>, near: {h:, v:})``
-- a two-number ORDERING HINT projected onto a host curve.  All ten were refused
because the number the corpus stated was not a quantity any outline states.  The
quantity an outline DOES state is the one the hint hid: **where round the host
ring the branch leaves it**.  This probe reads that, on 72 faces, at six sites.

THE QUANTITY
------------
Degrees counter-clockwise from the host ring's own RIGHT EXTREME, measured in
the ring's **normalised frame** -- the ring's centreline bounding box mapped to
the unit square, origin at its centre::

    u = (x - cx)/ax,  v = (y - cy)/ay,  theta = atan2(v, u) mod 360

Normalised, and that is load-bearing: the description frame is anisotropic and
the description-to-font-unit map is affine per axis, so normalised box
coordinates are invariant under exactly that class of map.  One declared number
therefore means the same place on a ring of any proportion, at any upm, in
either frame -- which is what lets this probe's reading and the resolver's
``meets: around:`` be the same number and not merely two numbers about one
place.

WHAT IS INHERITED, NOT RE-INVENTED
----------------------------------
* geometry: ``measure_settling.SettlingProfile.cg()`` (overlap-simplified),
  through ``measure_probe_batch.ProbeProfile``;
* the ring locator: ``measure_seed_queue._ring_run_beside_counter``'s own rule
  -- *the ink run bounding a counter, found by the WHITE GAP the counter's
  mid-height falls in, never by the counter's bounding box* -- and its
  separability guard (``MERGE_FACTOR`` x the face's own stem);
* the centreline recovery: ``ledger-offsets``' ONE rule, *the midpoint of an ink
  run is that stroke's centreline*;
* the binocular-g test: ``measure_seed_queue._single_storey_g``;
* the verdict rule is ``analyze_wide.analyse``'s, unchanged.

No face is named in this file, in ``METHOD``, or in any aggregate it publishes.
Per-face readings are reference measurements and go to the gitignored
``refdata/wide/junction-angle.json``.

    python tools/measure_junction_angle.py --verify   # the per-role table
    python tools/measure_junction_angle.py --check    # reproduction guard
    python tools/measure_junction_angle.py            # -> junction-angle.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.  This is ORDER entry 20.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple
import math
import os

import numpy as np

import probe as probe_base                                     # noqa: E402
import measure_settling as ms                                  # noqa: E402
import measure_seed_queue as msq                               # noqa: E402
import measure_ledger_offsets as mlo                           # noqa: E402
from measure_probe_batch import ProbeProfile                   # noqa: E402
from measure_shape_quality import _flatten, _runs              # noqa: E402
from measure_settling import inner_boxes                       # noqa: E402

ROOT, WIDE, REFDATA = probe_base.ROOT, probe_base.WIDE, probe_base.REFDATA
bound_population = probe_base.bound_population

#: The batch stamp every row this tool lands carries.
BATCH = "junction-angle"

# -- pre-registered, and not tuned after the run ---------------------------
#: A run this many times its own local baseline is not one stroke: the branch
#: has joined.  Fixed before the probe was written.
DEPARTURE_FACTOR = 1.35
#: The half-width of the arc, opposite each sample, whose median extent is that
#: sample's baseline.  A ring is near enough symmetric that the stroke opposite
#: a point is the same stroke, and reading the baseline there self-normalises
#: for contrast.
BASELINE_ARC = 30.0
#: Samples per axis of the walk; the ring is walked twice (by column for its
#: top and bottom arcs, by row for its left and right), so the angular step is
#: finest where a ring turns fastest.
WALK_SAMPLES = 320
#: A merged interval wider than this is not one branch.
MAX_MERGE_DEG = 90.0
#: Inherited, pre-registered elsewhere, not tuned here.
MERGE_FACTOR = mlo.MERGE_FACTOR                  # 2.5 -- one stroke, or not
BINOCULAR_EYE_FLOOR = ms.BINOCULAR_EYE_FLOOR     # 0.25

#: The control's tolerance, in degrees.
CONTROL_TOL = 2.0

#: Our own builds, for the control.  Read from the BUILT OUTLINE by the same
#: locator the population faces get -- never from the resolver, which would
#: make the control a restatement of the declaration.
OURS_BUILDS: Tuple[Tuple[str, str, str], ...] = (
    ("neutral-grotesque", "grotesque",
     os.path.join(ROOT, "genomes", "shipped", "neutral-grotesque.yaml")),
    ("humanist", "grotesque",
     os.path.join(ROOT, "genomes", "shipped", "humanist.yaml")),
    ("test-double-storey", "grotesque",
     os.path.join(ROOT, "genomes", "shipped", "test-double-storey.yaml")),
    ("test-single-storey", "grotesque",
     os.path.join(ROOT, "genomes", "shipped", "test-single-storey.yaml")),
)
OURS_SEED = 7

#: ``(key, char, glyph, frame, host, join, sector, from_side)``
#:
#: ``host`` selects the ring among the glyph's closed counters: ``only`` is the
#: single largest, ``eye``/``loop`` are a binocular g's two.
#: ``join`` is the corpus's own word for the meeting and decides which end of
#: the merged interval the departure is: ``normal`` -> its midpoint,
#: ``tangential`` -> its near edge.
#: ``sector`` is the arc of the ring the branch may leave from, in the
#: normalised frame; it exists to tell two branches of one ring apart (g's eye
#: carries both the ear and the link) and is a fact about the letter.
#: ``from_side`` is the angle a tangential walk starts from.
SITES: Tuple[Tuple[str, str, str, str, str, str, Tuple[float, float],
                   float], ...] = (
    ("Q_tail_joint",   "Q", "Q",   "cap", "only", "normal",      (250.0, 350.0), 250.0),
    ("g_ear_root",     "g", "g",   "xh",  "eye",  "normal",      (0.0, 90.0),    0.0),
    ("g_link_top",     "g", "g",   "xh",  "eye",  "normal",      (190.0, 290.0), 190.0),
    ("g_link_foot",    "g", "g",   "xh",  "loop", "normal",      (90.0, 190.0),  90.0),
    ("six_joint",      "6", "six", "cap", "only", "tangential",  (110.0, 230.0), 230.0),
    ("nine_joint",     "9", "nine", "cap", "only", "tangential", (290.0, 50.0),  50.0),
)

#: The ledger row each site's measure settles, and the measure's own name.
MEASURE: Dict[str, str] = {key: f"{key}_ink_merge_ring_angle_deg"
                           for key, *_ in SITES}
SETTLES: Dict[str, str] = {
    "Q_tail_joint_ink_merge_ring_angle_deg": "Q_tail_joint_angle",
    "g_ear_root_ink_merge_ring_angle_deg": "g_ear_root_angle",
    "g_link_top_ink_merge_ring_angle_deg": "g_link_top_angle",
    "g_link_foot_ink_merge_ring_angle_deg": "g_link_foot_angle",
    "six_joint_ink_merge_ring_angle_deg": "six_joint_angle",
    "nine_joint_ink_merge_ring_angle_deg": "nine_joint_angle",
}

_RING = ("the host ring's own normalised frame -- its centreline bounding box "
         "mapped to the unit square -- read counter-clockwise from that ring's "
         "right extreme.  ")


def _d(subject: str, note: str) -> Dict[str, object]:
    """One measure's domain sidecar entry."""
    return {"axis": "angle", "domain": "centreline", "kind": "ring-angle",
            "reference": "the host ring's right extreme",
            "subject": subject, "note": _RING + note}


DOMAINS: Dict[str, Dict[str, object]] = {
    "Q_tail_joint_ink_merge_ring_angle_deg": _d(
        "Q", "where round the bowl Q's tail leaves it"),
    "g_ear_root_ink_merge_ring_angle_deg": _d(
        "g", "where round the EYE a binocular g's ear leaves it"),
    "g_link_top_ink_merge_ring_angle_deg": _d(
        "g", "where round the EYE a binocular g's link leaves it"),
    "g_link_foot_ink_merge_ring_angle_deg": _d(
        "g", "where round the LOOP a binocular g's link meets it"),
    "six_joint_ink_merge_ring_angle_deg": _d(
        "six", "where round the loop six's arc peels away from it; the join is "
        "tangential and the reading is the merged interval's near edge"),
    "nine_joint_ink_merge_ring_angle_deg": _d(
        "nine", "where round the loop nine's arc peels away from it; the "
        "tangential reading, six's turned"),
}

METHOD = (
    "Per face and per site: the host ring is located by its closed COUNTER "
    "(measure_seed_queue's own locator, indexed off the white gap the "
    "counter's mid-height falls in and never off the counter's bounding box); "
    "its CENTRELINE box is the midpoints of the four runs bounding that "
    "counter, at the counter's own mid-column and mid-height, with a side "
    "whose run is not one stroke imputed from the counter's edge plus the "
    "ring's median clean half-width and censused as such.  The ring is then "
    "walked by angle in its normalised frame, by column for its top and bottom "
    "arcs and by row for its left and right, and at each sample the bounding "
    "run's extent is compared with the median extent opposite it.  The MERGED "
    "INTERVAL is the contiguous stretch inside the site's own sector over "
    "which that ratio exceeds 1.35.  The departure is the interval's midpoint "
    "where the corpus calls the join normal and its near edge where the corpus "
    "calls it tangential; the other reading is published beside it.  Every "
    "guard is a CENSUS KIND and a reading, never a silent skip.  No face is "
    "named in any aggregate."
)


# ==========================================================================
# the ring, its normalised frame, and the walk
# ==========================================================================

def _counters(p, glyph, host: str):
    """The host ring's COUNTER box, or ``(None, kind)`` naming the census kind."""
    g = p.cg(glyph)
    if g is None:
        return None, None, "no-glyph"
    boxes = inner_boxes(g)
    if not boxes:
        return None, None, "open-loop"
    if host == "only":
        return g, max(boxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1])), None
    single = msq._single_storey_g(p)
    if single is None or single:
        return None, None, "single-storey-g"
    eyes = [b for b in boxes if b[1] > BINOCULAR_EYE_FLOOR * p.xh
            and b[3] > 0.70 * p.xh]
    loops = [b for b in boxes if b not in eyes]
    wanted = eyes if host == "eye" else loops
    if not wanted:
        return None, None, "open-loop"
    return g, max(wanted, key=lambda b: (b[2] - b[0]) * (b[3] - b[1])), None


def _gap_runs(runs, at: float):
    """``(below, above)``: the two runs bounding the white gap containing ``at``."""
    for i in range(len(runs) - 1):
        if runs[i][1] <= at <= runs[i + 1][0]:
            return runs[i], runs[i + 1]
    return None, None


def _ring_frame(g, box, stem: Optional[float]):
    """``(centre, half, imputed)`` -- the ring's own normalised frame.

    The four sides are the midpoints of the four runs bounding the counter, at
    the counter's own mid-column and mid-height: the crest rule says the
    counter's apex and the ring's apex stand at the same column, so those four
    midpoints ARE the ring's centreline extremes.  A side whose run is not one
    stroke (the branch has merged into it there) is imputed from the counter's
    own edge plus the ring's median clean half-width, and counted.
    """
    cl, cb, cr, ct = box
    xm, ym = 0.5 * (cl + cr), 0.5 * (cb + ct)
    sides: Dict[str, Optional[float]] = {}
    halves: List[float] = []
    below, above = _gap_runs(g.v_runs(xm), ym)
    for name, run in (("bottom", below), ("top", above)):
        if run is None:
            sides[name] = None
            continue
        extent = run[1] - run[0]
        if stem and extent > MERGE_FACTOR * stem:
            sides[name] = None
            continue
        sides[name] = 0.5 * (run[0] + run[1])
        halves.append(0.5 * extent)
    left, right = _gap_runs(g.h_runs(ym), xm)
    for name, run in (("left", left), ("right", right)):
        if run is None:
            sides[name] = None
            continue
        extent = run[1] - run[0]
        if stem and extent > MERGE_FACTOR * stem:
            sides[name] = None
            continue
        sides[name] = 0.5 * (run[0] + run[1])
        halves.append(0.5 * extent)
    if not halves:
        return None, None, None
    half_width = float(np.median(halves))
    imputed = 0
    for name, edge, sign in (("left", cl, -1.0), ("right", cr, 1.0),
                             ("bottom", cb, -1.0), ("top", ct, 1.0)):
        if sides[name] is None:
            sides[name] = edge + sign * half_width
            imputed += 1
    centre = (0.5 * (sides["left"] + sides["right"]),
              0.5 * (sides["bottom"] + sides["top"]))
    half = (0.5 * (sides["right"] - sides["left"]),
            0.5 * (sides["top"] - sides["bottom"]))
    if half[0] <= 0.0 or half[1] <= 0.0:
        return None, None, None
    return centre, half, imputed


def _walk(g, box, centre, half) -> List[Tuple[float, float]]:
    """``(angle, extent)`` all round the ring, in its normalised frame.

    **Each sample is measured ACROSS the stroke, never along it.**  A column
    scan cuts a horizontal stroke square and a slanting one obliquely, so a
    vertical run is kept only where the ring is running horizontally -- its top
    and bottom arcs, ``|v| >= |u|`` in the normalised frame -- and a horizontal
    run only on its left and right flanks.  Mixing the two families gives one
    angle two extents that differ four-fold where the scan runs nearly along
    the stroke, and it is the run ACROSS that says whether this is one stroke
    or two.
    """
    cl, cb, cr, ct = box
    xm, ym = 0.5 * (cl + cr), 0.5 * (cb + ct)
    out: List[Tuple[float, float]] = []
    for index in range(WALK_SAMPLES):
        x = cl + (cr - cl) * (index + 0.5) / WALK_SAMPLES
        below, above = _gap_runs(g.v_runs(x), ym)
        for run in (below, above):
            if run is None:
                continue
            y = 0.5 * (run[0] + run[1])
            u = (x - centre[0]) / half[0]
            v = (y - centre[1]) / half[1]
            if abs(v) < abs(u):
                continue                  # a flank: the row scan owns it
            out.append((_angle(centre, half, x, y), run[1] - run[0]))
    for index in range(WALK_SAMPLES):
        y = cb + (ct - cb) * (index + 0.5) / WALK_SAMPLES
        left, right = _gap_runs(g.h_runs(y), xm)
        for run in (left, right):
            if run is None:
                continue
            x = 0.5 * (run[0] + run[1])
            u = (x - centre[0]) / half[0]
            v = (y - centre[1]) / half[1]
            if abs(u) <= abs(v):
                continue                  # an arc: the column scan owns it
            out.append((_angle(centre, half, x, y), run[1] - run[0]))
    out.sort()
    return out


def _angle(centre, half, x: float, y: float) -> float:
    return math.degrees(math.atan2((y - centre[1]) / half[1],
                                   (x - centre[0]) / half[0])) % 360.0


def _in_sector(angle: float, sector: Tuple[float, float]) -> bool:
    lo, hi = sector
    if lo <= hi:
        return lo <= angle <= hi
    return angle >= lo or angle <= hi        # a sector across 0 degrees


def _arc_delta(a: float, b: float) -> float:
    """Signed shortest arc from ``a`` to ``b``, in degrees."""
    return (b - a + 180.0) % 360.0 - 180.0


def _baseline(walk: List[Tuple[float, float]], angle: float) -> Optional[float]:
    opposite = (angle + 180.0) % 360.0
    near = [extent for theta, extent in walk
            if abs(_arc_delta(opposite, theta)) <= BASELINE_ARC]
    return float(np.median(near)) if near else None


def _merged_interval(walk, sector, from_side: float):
    """The branch's merged interval in ``sector``, as ``(near, far)`` degrees.

    Contiguity is in the WALK's own order round the ring, started at
    ``from_side`` so that "near" means the end the branch's far end is not on.
    Where more than one stretch clears the factor, the WIDEST is the branch and
    the others are the sampling's own noise; a stretch wider than
    :data:`MAX_MERGE_DEG` is not one branch at all.
    """
    inside = [(theta, extent) for theta, extent in walk
              if _in_sector(theta, sector)]
    if not inside:
        return None, "no-branch"
    # Walk AWAY from `from_side`, in the direction of decreasing angle: the
    # branch's own body lies at lower angles than its departure at both
    # tangential sites, so the first hot sample met coming down from the clean
    # end of the sector is the point at which the branch actually reaches the
    # host, and not the point at which the two merely come within a stroke of
    # each other further along.
    inside.sort(key=lambda item: (from_side - item[0]) % 360.0)
    flags: List[Tuple[float, bool]] = []
    for theta, extent in inside:
        base = _baseline(walk, theta)
        flags.append((theta, base is not None and extent > DEPARTURE_FACTOR * base))
    runs: List[List[float]] = []
    current: List[float] = []
    for theta, hot in flags:
        if hot:
            current.append(theta)
        elif current:
            runs.append(current)
            current = []
    if current:
        runs.append(current)
    if not runs:
        return None, "no-branch"
    widest = max(runs, key=lambda run: abs(_arc_delta(run[0], run[-1])))
    if len(widest) < 2:
        return None, "merge-implausible"
    width = abs(_arc_delta(widest[0], widest[-1]))
    if width > MAX_MERGE_DEG:
        return None, "merge-implausible"
    return (widest[0], widest[-1]), None


def probe_site(p, site) -> Tuple[Optional[float], Optional[float], Optional[str],
                                 int]:
    """``(reading, alternative, census kind, imputed sides)`` for one site."""
    key, char, glyph, _frame, host, join, sector, from_side = site
    g, box, kind = _counters(p, char, host)
    if kind is not None:
        return None, None, kind, 0
    # The separability guard is *the face's own stem*, and a capital's ring is
    # a capital's stroke: `cap_stem` where the face has one, the lowercase stem
    # where it does not (`measure_wide` computes both, and the fallback is its
    # own, at `o` vs `O`).
    stem = (getattr(p, "cap_stem", None) or p.lc_stem) if glyph in ("Q",) \
        else p.lc_stem
    frame = _ring_frame(g, box, stem)
    if frame[0] is None:
        return None, None, "open-loop", 0
    centre, half, imputed = frame
    walk = _walk(g, box, centre, half)
    interval, kind = _merged_interval(walk, sector, from_side)
    if kind is not None:
        return None, None, kind, imputed
    near, far = interval
    midpoint = (near + 0.5 * _arc_delta(near, far)) % 360.0
    if join == "tangential":
        return near, midpoint, None, imputed
    return midpoint, near, None, imputed


def measure_face(p) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for site in SITES:
        key = site[0]
        try:
            reading, alt, kind, imputed = probe_site(p, site)
        except Exception as exc:                              # noqa: BLE001
            p.failures.append(f"{key}: {type(exc).__name__}: {exc}")
            continue
        if kind is not None:
            continue
        if reading is None or not np.isfinite(reading):
            continue
        out[MEASURE[key]] = float(reading)
        if alt is not None and np.isfinite(alt):
            out[f"{MEASURE[key]}_alt"] = float(alt)
        if imputed:
            out[f"{MEASURE[key]}_imputed"] = float(imputed)
    return out


def census_face(p) -> Dict[str, str]:
    """The census kind at each site, for this face: a reading, never a skip."""
    out: Dict[str, str] = {}
    for site in SITES:
        key = site[0]
        try:
            _reading, _alt, kind, imputed = probe_site(p, site)
        except Exception as exc:                              # noqa: BLE001
            out[key] = f"error:{type(exc).__name__}"
            continue
        out[key] = kind or ("read-imputed" if imputed else "read")
    return out


LANDED: Tuple[str, ...] = tuple(MEASURE[key] for key, *_ in SITES)


# ==========================================================================
# our own builds -- the control
# ==========================================================================

class _Shape:
    """One built glyph's outline, answering the queries a face's does.

    ``h_runs`` / ``v_runs`` / ``contours`` / ``bounds`` are the whole of what
    this probe's locator asks of a glyph, which is why the shim is four lines
    and not a second geometry library.
    """

    def __init__(self, polys):
        self.polys = polys
        self.contours = polys
        xs = [p[0] for c in polys for p in c]
        ys = [p[1] for c in polys for p in c]
        self.bounds = (min(xs), min(ys), max(xs), max(ys))

    def h_runs(self, y: float):
        return _runs(self.polys, y, 0)

    def v_runs(self, x: float):
        return _runs(self.polys, x, 1)


class _Built:
    """A built glyph set, presented the way a population face is.

    The control reads our own OUTLINE with the population's locator.  Reading
    the resolver instead would compare the declaration with itself, which is
    not a control at all.
    """

    _NAMES = {"Q": "Q", "g": "g", "6": "six", "9": "nine"}

    def __init__(self, result):
        self._polys = {name: _flatten(result.outlines[name], 64)
                       for name in result.outlines}
        self._shapes = {name: _Shape(polys)
                        for name, polys in self._polys.items()
                        if polys and any(len(c) >= 3 for c in polys)}
        self.failures: List[str] = []
        self.xh = _ink_top(self._polys["x"])
        self.lc_stem = _stem(self._shapes.get("l"), self.xh)
        self.cap_stem = _stem(self._shapes.get("H"), _ink_top(self._polys["H"]))

    def cg(self, char: str):
        return self._shapes.get(self._NAMES.get(char, char))


def _ink_top(polys) -> float:
    return max(point[1] for contour in polys for point in contour)


def _stem(shape, height: float) -> Optional[float]:
    if shape is None or not height:
        return None
    runs = shape.h_runs(0.5 * height)
    return max((run[1] - run[0] for run in runs), default=None)


def build_ours(renderer: str, genome_path: str):
    from pathlib import Path                                    # noqa: PLC0415

    from phene_type.build.driver import build                    # noqa: PLC0415
    from phene_type.schema.loader import load_corpus, load_genome  # noqa: PLC0415

    corpus = load_corpus(Path(os.path.join(ROOT, "corpus")))
    genome = load_genome(Path(genome_path))
    return build(corpus, genome, renderer=renderer, seed=OURS_SEED)


def measure_ours(result) -> Dict[str, float]:
    return measure_face(_Built(result))


# ==========================================================================
# the run
# ==========================================================================

EXPECTED_AGGREGATES: Dict[str, Dict[str, float]] = {
    "Q_tail_joint_ink_merge_ring_angle_deg": {
        "n": 72, "mean": 286.2448, "sd": 16.1160,
        "min": 256.1726, "max": 323.5574},
    "g_link_foot_ink_merge_ring_angle_deg": {
        "n": 43, "mean": 112.1834, "sd": 11.9798,
        "min": 100.6599, "max": 171.6783},
    "g_link_top_ink_merge_ring_angle_deg": {
        "n": 44, "mean": 236.8941, "sd": 7.3659,
        "min": 225.7272, "max": 257.9897},
    "nine_joint_ink_merge_ring_angle_deg": {
        "n": 71, "mean": 327.6981, "sd": 7.9445,
        "min": 314.6734, "max": 350.3296},
    "six_joint_ink_merge_ring_angle_deg": {
        "n": 70, "mean": 147.9133, "sd": 7.7285,
        "min": 134.3623, "max": 166.7369},
}
#: The control: our own builds, read from the
#: BUILT OUTLINE by the population's own locator.
EXPECTED_OURS: Dict[str, Dict[str, float]] = {
    "humanist": {
        "Q_tail_joint_ink_merge_ring_angle_deg": 310.7270,
        "g_ear_root_ink_merge_ring_angle_deg": 43.5932,
        "g_link_foot_ink_merge_ring_angle_deg": 143.6152,
        "g_link_top_ink_merge_ring_angle_deg": 246.3211,
        "nine_joint_ink_merge_ring_angle_deg": 323.2495,
        "six_joint_ink_merge_ring_angle_deg": 143.2686,
    },
    "neutral-grotesque": {
        "Q_tail_joint_ink_merge_ring_angle_deg": 310.2616,
        "nine_joint_ink_merge_ring_angle_deg": 323.4435,
        "six_joint_ink_merge_ring_angle_deg": 143.2407,
    },
    "test-double-storey": {
        "Q_tail_joint_ink_merge_ring_angle_deg": 310.2616,
        "g_ear_root_ink_merge_ring_angle_deg": 40.0262,
        "g_link_foot_ink_merge_ring_angle_deg": 146.3324,
        "g_link_top_ink_merge_ring_angle_deg": 235.6710,
        "nine_joint_ink_merge_ring_angle_deg": 323.4435,
        "six_joint_ink_merge_ring_angle_deg": 143.2407,
    },
    "test-single-storey": {
        "Q_tail_joint_ink_merge_ring_angle_deg": 310.2616,
        "nine_joint_ink_merge_ring_angle_deg": 323.4435,
        "six_joint_ink_merge_ring_angle_deg": 143.2407,
    },
}


def replication_profiles():
    return PROBE.replication_profiles()


def _verify() -> int:
    roles = replication_profiles()
    if not roles:
        print("!! the replication set did not load")
        return 1
    reading: Dict[str, Dict[str, float]] = {}
    for role, profile in roles:
        for k, v in measure_face(profile).items():
            reading.setdefault(k, {})[role] = v
    print(f"replication set: {len(roles)} role(s) "
          f"({', '.join(role for role, _ in roles)})")
    for measure in LANDED:
        got = reading.get(measure, {})
        cells = "  ".join(f"{role.split('-')[0][:4]} {got[role]:8.3f}"
                          if role in got else f"{role.split('-')[0][:4]}    --   "
                          for role, _ in roles)
        print(f"  {measure:34s} {cells}")
    return 0


def check() -> int:
    if not EXPECTED_AGGREGATES:
        print("no pre-registered aggregates recorded yet; run without "
              "--check to produce them")
        return 1
    blob = official_run()
    rows = {r["measure"]: r for r in blob["rows"]}
    bad: List[str] = []
    for measure, want in sorted(EXPECTED_AGGREGATES.items()):
        row = rows.get(measure)
        if row is None:
            bad.append(f"{measure}: did not land this run")
            continue
        for field, expect in sorted(want.items()):
            got = row.get(field)
            if got is None:
                bad.append(f"{measure}/{field}: absent")
            elif field == "n":
                if int(got) != int(expect):
                    bad.append(f"{measure}/n: {got} != {expect}")
            elif abs(float(got) - float(expect)) > 5e-4:
                bad.append(f"{measure}/{field}: {got:.4f} != {expect}")
    ours = blob.get("ours", {})
    for build, want in sorted(EXPECTED_OURS.items()):
        for measure, expect in sorted(want.items()):
            got = ours.get(build, {}).get(measure)
            if got is None:
                bad.append(f"ours/{build}/{measure}: absent")
            elif abs(float(got) - float(expect)) > 5e-4:
                bad.append(f"ours/{build}/{measure}: {got:.4f} != {expect}")
    print(f"reproduction: {len(EXPECTED_AGGREGATES)} row(s) of aggregates, "
          f"{sum(len(v) for v in EXPECTED_OURS.values())} control reading(s)")
    if bad:
        print("\nREPRODUCTION FAILED:")
        for line in bad:
            print("  " + line)
        return 1
    print("reproduction: every aggregate reads what the official run recorded")
    return 0


class JunctionAngle(probe_base.Probe):
    """WHERE ROUND a ring host a branch leaves it."""

    module = "measure_junction_angle"
    batch = BATCH
    out = "junction-angle.json"
    landed = LANDED
    keep = "finite"
    order = "landed"
    no_face_names = True
    sort_keys = False
    method = METHOD
    domains = DOMAINS
    round_note = "the junction angles: where round a ring a branch leaves it"
    population_note = probe_base.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return ProbeProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        for key, kind in census_face(face).items():
            self._census[key][kind] = self._census[key].get(kind, 0) + 1

    def official_run(self, **kw):
        self._census = {key: {} for key, *_ in SITES}
        # a face with no reading at all still counts in the census, so the
        # sweep keeps it and the empty row is dropped afterwards
        sweep = self.sweep(banner="measuring the bound population ...",
                           skip_empty=False)
        census = self._census
        measures = {k: v for k, v in sweep.measures.items() if v}
        print(f"  {len(measures)} face(s) with at least one reading")
        for key, *_ in SITES:
            per = census[key]
            print(f"    {key:16s} " + "  ".join(f"{k} {v}"
                                                for k, v in sorted(per.items())))

        rows, _pop = self.analyse(measures)
        rows = self.stamp(rows)
        for row in rows:
            row["settles"] = SETTLES[row["measure"]]
        self.report_missing(rows)
        for row in rows:
            print(f"  {row['measure']:34s} {row['verdict']:10s} "
                  f"n={row['n']:2d} mean={row['mean']:8.3f} "
                  f"sd={row['sd']:7.3f} range={row['range']:7.3f} "
                  f"tol={row['tol']}")

        ours: Dict[str, Dict[str, float]] = {}
        for name, renderer, genome in OURS_BUILDS:
            try:
                ours[name] = {k: v for k, v in measure_ours(
                    build_ours(renderer, genome)).items() if k in LANDED}
            except Exception as exc:                          # noqa: BLE001
                print(f"  !! ours/{name}: {type(exc).__name__}: {exc}")
        print("\nthe control -- our own builds, read by the population's "
              "locator:")
        for name, per in sorted(ours.items()):
            for measure in LANDED:
                if measure in per:
                    print(f"  ours/{name:20s} {measure:34s} "
                          f"{per[measure]:8.3f}")

        return self.header(
            pre_registered={"departure_factor": DEPARTURE_FACTOR,
                            "baseline_arc": BASELINE_ARC,
                            "walk_samples": WALK_SAMPLES,
                            "max_merge_deg": MAX_MERGE_DEG,
                            "merge_factor": MERGE_FACTOR,
                            "binocular_eye_floor": BINOCULAR_EYE_FLOOR,
                            "control_tol": CONTROL_TOL,
                            "sites": {key: {"host": host, "join": join,
                                            "sector": list(sector)}
                                      for key, _c, _g, _f, host, join, sector,
                                      _s in SITES}},
            settles=dict(SETTLES), census=census, ours=ours,
            failures=sweep.failures, fonts=measures, rows=rows,
            domains={m: DOMAINS[m] for m in LANDED})

    check = staticmethod(check)

    def arguments(self, ap):
        ap.add_argument("--verify", action="store_true",
                        help="the per-role replication table")

    def dispatch(self, args):
        return _verify() if args.verify else None


PROBE = JunctionAngle()
probe_base.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
