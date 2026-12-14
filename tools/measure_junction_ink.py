#!/usr/bin/env python3
"""Official probe: which stroke narrows where strokes meet, and by how much.

What this probe is for
----------------------
The grotesque renderer narrows a stroke where it reaches a junction by
``roles.junction.taper`` over ``roles.junction.taper_extent`` stems
(``render/grotesque.py``, ``TAPERED_JUNCTIONS``): at a tee or a branch only
the stroke that ENDS at the node, at a crossing every member, the strokes
that pass straight through included (``SYMMETRIC_JUNCTIONS``).  The only
population reading behind the taper is ``font_junction_over_naive_ratio``, a
window against a naive model at the n, m, h and u joints, which does not
separate one stroke from another.  This probe reads, on the reference faces,
each stroke's own width as it approaches a junction, separately for the
stroke that ends at a node (the ATTACHING stroke of a tee or branch), the
stroke that runs through such a node (the THROUGH stroke), and both strokes
of a crossing.

Pre-registration (written 2026-12-04, before the population was read)
----------------------------------------------------------------------
The hypothesis: **a stroke that passes through a crossing keeps its plain
width through the node.**  The reading that decides it is each crossing
stroke's LEAST WIDTH RATIO (METHOD, "the readings"): the least of its width
over its own plain run, on either side of the node, from 0.1 to 1.5 stems
past the other stroke's edge.  The same statistic read on a stroke that meets
nothing -- the l's and the I's stem, two windows either side of the middle --
is the CONTROL: what the least-of-a-window statistic reads on a plain run.
Per style class, with N the class median of the control less the class
median of the crossing stroke's least width ratio:

* N at most 0.03 on both strokes of a crossing, in the grotesque and
  humanist classes: the crossing's strokes HOLD their width.  The renderer
  stops narrowing a crossing's members; the tee and branch relief stays.
* N at least 0.06 on a stroke: that stroke NARROWS measurably.  The renderer
  narrows that stroke, and binds the magnitude to the row that measured it
  rather than to a constant.
* N between the two: inconclusive; nothing in the drawing changes.

The thresholds are set against what this reader recovers from our own
builds (renderer ``grotesque``, seed 7, ``neutral-grotesque``), whose
narrowing is known: at ``junction.taper`` 0 every crossing stroke reads
0.99-1.00 and the control 1.00; at the shipped 0.15 the crossing strokes read
0.908 (the 4's stem) to 0.968 (the x's rising diagonal), N 0.03-0.09; at 0.30,
0.829-0.934.  N 0.03 is the shallowest narrowing the shipped taper draws at a
crossing (the x's); 0.06 is the middle of its range.

What the reader cannot read is said, not guessed: a site whose ridge does not
meet at the expected node with the expected topology (METHOD, "the node") is
absent from that face's row, and the sidecar counts those faces per site.

Amended 2026-12-04, after the first population run (METHOD, "amendment"):
the crossing angle at every crossing, and section b's junction density at
the 4's crossing.  Neither changes a reading the first run landed.

Amended again 2026-12-05 (METHOD, "second amendment"): the angle and
section b's junction density at the T's, E's, F's and H's tees.
No reading either earlier run landed changes.

Amended a third time 2026-12-06 (METHOD, "third amendment"): section b's
junction density at the x's and the X's crossing.  No reading an earlier
run landed changes.

Amended a fourth time 2026-12-06 (METHOD, "fourth amendment"): section b's
junction density where the R's leg leaves its bowl.  No reading an earlier
run landed changes.

Amended a fifth time 2026-12-06 (METHOD, "fifth amendment"): section b's
junction density where the B's two bowls part at the waist.  No reading an
earlier run landed changes.

Amended a sixth time 2026-12-13 (METHOD, "sixth amendment"): where the R's
leg leaves its bowl -- the ridge meeting the fourth amendment locates, over
the ink width and over the cap height, and how far from the stem's
centreline the leg's own line roots, in capital stems -- with a census of
what the leg leaves (the stem, the bowl's join to it, or the bowl's return)
and a control on our own builds.  No reading an earlier run landed changes.

    python tools/measure_junction_ink.py --check   # reproduction guard
    python tools/measure_junction_ink.py           # -> junction_ink.json
    python tools/measure_junction_ink.py --ours    # our five shipped builds
    python tools/measure_junction_ink.py --root    # sixth amendment: by class
                                                   # and subclass, and our builds

The rows reach ``verdicts.json`` through ``tools/regenerate_evidence.py``.
"""
from __future__ import annotations

import math
import os
import sys
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import probe                                          # noqa: E402
import measure_wide as mw                             # noqa: E402
from phene_type.evaluate.ridge import Glyph, Outline  # noqa: E402  the one ridge reader

#: two arms leaving a node are one stroke passing through it when their
#: directions are antiparallel within this many degrees (the ridge reader's
#: own THROUGH_DEG)
THROUGH_DEG = 30.0
#: an arm's direction and a stroke's line are fitted to the ridge between
#: these many stems from the meeting
FIT_FROM, FIT_TO = 0.6, 2.0
#: meetings of the ridge closer than this many stems are one node (a crossing
#: thins to two three-way meetings a short branch apart)
CLUSTER_STEMS = 0.75
#: a site's node is the clustered meeting nearest its anchor, within this many
#: stems of it
ANCHOR_STEMS = 2.5
#: chords are read every STEP stems of arc out to REACH stems from the node
STEP, REACH = 0.05, 3.0
#: the window the least width is read over, in stems past the other
#: stroke's edge, and the offsets the profile is reported at
WINDOW = (0.1, 1.5)
OFFSETS = (0.1, 0.25, 0.5, 0.75, 1.0, 1.5)
#: the plain run: chords from PLAIN_FROM stems past the node's edge to the
#: arm's usable end, the last PLAIN_SPAN stems of it at most
PLAIN_FROM, PLAIN_SPAN = 0.75, 1.0
#: an arm's usable reach stops this many stems short of a free end, and where
#: a chord reads more than MERGED times the running plain (it has run into
#: a third stroke)
END_CLEAR, MERGED = 0.3, 1.6
#: where the profile returns within this share of the plain run: the extent
EXTENT_WITHIN = 0.01

#: ``(row prefix, character, expected topology, anchor in the ink box)``.
#: ``cross``: two strokes pass through one node.  ``tee``: one stroke passes
#: through and one ends at the node.  The anchor is a fraction of the ink box,
#: (0, 0) its bottom left.
SITES: Tuple[Tuple[str, str, str, Tuple[float, float]], ...] = (
    ("t_cross", "t", "cross", (0.4, 0.72)),
    ("f_cross", "f", "cross", (0.4, 0.68)),
    ("four_cross", "4", "cross", (0.7, 0.3)),
    ("plus_cross", "+", "cross", (0.5, 0.5)),
    ("x_cross", "x", "cross", (0.5, 0.5)),
    ("X_cross", "X", "cross", (0.5, 0.5)),
    ("T_tee", "T", "tee", (0.5, 1.0)),
    ("E_tee", "E", "tee", (0.0, 0.5)),
    ("F_tee", "F", "tee", (0.0, 0.45)),
    ("H_tee_left", "H", "tee", (0.0, 0.5)),
    ("H_tee_right", "H", "tee", (1.0, 0.5)),
    ("h_branch", "h", "tee", (0.15, 0.6)),
    ("k_branch", "k", "tee", (0.1, 0.3)),
    ("K_branch", "K", "tee", (0.1, 0.4)),
    ("R_leg", "R", "tee", (0.45, 0.45)),
)

#: the sites section b's junction density is read at, ``(row prefix,
#: character, read with the glyph's own stem)``: the 4's crossing in
#: lowercase stems, as measure_junction_sites reads the plus (amendment
#: 2026-12-04); the tees of two straight strokes standing square in the
#: glyph's own stem, as the evaluator reads them (second amendment,
#: 2026-12-05); the x's and the X's oblique crossings in the glyph's own
#: stem (third amendment, 2026-12-06)
DENSITY_SITES: Tuple[Tuple[str, str, bool], ...] = (
    ("four_cross", "4", False),
    ("T_tee", "T", True),
    ("E_tee", "E", True),
    ("F_tee", "F", True),
    ("H_tee_left", "H", True),
    ("H_tee_right", "H", True),
    ("x_cross", "x", True),
    ("X_cross", "X", True),
)
#: the density sites at a crossing, whose angle row SITES already lands
_CROSS_DENSITY = frozenset(prefix for prefix, _ch, expect, _a in SITES if expect == "cross")

#: the R's leg root (fourth amendment, 2026-12-06): the row, and the anchor
#: the ridge meeting is sought nearest to (the R_leg site's own)
R_ROOT = "R_leg_root_density_ratio"
R_ROOT_ANCHOR = (0.45, 0.45)

#: where the R's leg leaves its bowl (sixth amendment, 2026-12-13): the ridge
#: meeting R_ROOT is read at, over the ink width and over the cap height, and
#: where the leg's own line roots, from the stem's centreline in capital stems
R_ROOT_H = "R_leg_root_h_over_ink_width"
R_ROOT_V = "R_leg_root_v_over_cap_height"
R_ROOT_GAP = "R_leg_root_gap_over_cap_stem"
#: the leg is the meeting's one arm running down (its direction's y under
#: -LEG_DOWN) and to the right (its x over LEG_RIGHT); the bowl's return is an
#: arm running left within RETURN_DEG of level
LEG_DOWN, LEG_RIGHT, RETURN_DEG = 0.3, 0.15, 30.0
#: the stem is the leftmost ink run at STEM_AT of the meeting's height, read
#: where it is narrower than STEM_ALONE capital stems (the stem alone)
STEM_AT, STEM_ALONE = 0.5, 1.6
#: the census: the leg's line roots on the STEM where it stands at or inside
#: the stem's right edge, on the JOIN of the bowl to the stem within
#: JOIN_STEMS of it, and on the bowl's RETURN further out
JOIN_STEMS = 1.0

#: the B's waist fork (fifth amendment, 2026-12-06): the row
B_FORK = "B_waist_fork_density_ratio"

#: the control: a stem that meets nothing over its middle
CONTROLS: Tuple[Tuple[str, str], ...] = (("l_stem", "l"), ("I_stem", "I"))


# ---------------------------------------------------------------------------
# the ink along a line
# ---------------------------------------------------------------------------

class Ink:
    """A glyph's flattened contours, answering the ink run along any line by
    the nonzero winding rule (the shape a rasteriser fills)."""

    def __init__(self, polys: Sequence[Sequence[Tuple[float, float]]]):
        a, b = [], []
        for poly in polys:
            pts = np.asarray(poly, dtype=float)
            if len(pts) < 3:
                continue
            a.append(pts)
            b.append(np.roll(pts, -1, axis=0))
        self.a = np.concatenate(a) if a else np.zeros((0, 2))
        self.b = np.concatenate(b) if b else np.zeros((0, 2))

    def chord(self, p, n) -> Optional[Tuple[float, float]]:
        """The ink run along the line through ``p`` in direction ``n``,
        ``(lo, hi)`` in units along ``n`` from ``p``, that holds ``p``; or
        ``None`` where ``p`` is off the ink."""
        p = np.asarray(p, dtype=float)
        n = np.asarray(n, dtype=float)
        m = np.array([-n[1], n[0]])
        va = (self.a - p) @ m
        vb = (self.b - p) @ m
        hit = ((va <= 0) & (0 < vb)) | ((vb <= 0) & (0 < va))
        if not hit.any():
            return None
        ua = (self.a[hit] - p) @ n
        ub = (self.b[hit] - p) @ n
        t = va[hit] / (va[hit] - vb[hit])
        u = ua + t * (ub - ua)
        w = np.where(vb[hit] > va[hit], 1, -1)
        order = np.argsort(u, kind="stable")
        u, w = u[order], w[order]
        wind = np.cumsum(w)
        before = wind - w
        starts = u[(before == 0) & (wind != 0)]
        ends = u[(before != 0) & (wind == 0)]
        for lo, hi in zip(starts, ends):
            if lo <= 0.0 <= hi:
                return float(lo), float(hi)
        return None


# ---------------------------------------------------------------------------
# the node and its strokes
# ---------------------------------------------------------------------------

def _fit(pts: np.ndarray):
    centre = pts.mean(axis=0)
    _u, _s, vt = np.linalg.svd(pts - centre, full_matrices=False)
    return centre, vt[0]


def _arc(pts: np.ndarray) -> np.ndarray:
    if len(pts) < 2:
        return np.zeros(len(pts))
    return np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])


def _clusters(g: Glyph) -> List[Dict]:
    """The ridge's meetings, those within CLUSTER_STEMS of each other taken as
    one node, each with the branches that leave it (a branch joining two
    meetings of one node is inside it and leaves nothing)."""
    r = g.r
    live = {b["a"] for b in r.branches} | {b["b"] for b in r.branches}
    meets = [i for i in sorted(live) if r.nodes[i]["kind"] == "meet"]
    pos = {i: np.mean([r.font(p) for p in r.nodes[i]["px"]], axis=0) for i in meets}
    groups: List[List[int]] = []
    for i in meets:
        joined = [grp for grp in groups
                  if any(np.hypot(*(pos[i] - pos[j])) < CLUSTER_STEMS * g.stem for j in grp)]
        merged = [i] + [j for grp in joined for j in grp]
        groups = [grp for grp in groups if grp not in joined] + [merged]
    out = []
    for grp in groups:
        members = set(grp)
        arms = []
        for bi, b in enumerate(r.branches):
            ina, inb = b["a"] in members, b["b"] in members
            if ina and inb:
                # a loop back into the node (the 4's counter) leaves it twice
                if r.length(b["path"]) > 2.0 * CLUSTER_STEMS * g.stem * r.s:
                    arms.extend([(bi, True), (bi, False)])
                continue
            if ina:
                arms.append((bi, True))
            elif inb:
                arms.append((bi, False))
        out.append({"pos": np.mean([pos[i] for i in grp], axis=0), "arms": arms})
    return out


def _arm_points(g: Glyph, bi: int, forward: bool, centre: np.ndarray) -> np.ndarray:
    """The arm's ridge in font units, from the node outward, to its next bend
    (carried through a meeting a stroke passes straight through), with the
    ridge's own reach into the node replaced by the node's centre."""
    path = g._arm_from_node(bi, forward)
    pts = g.r.font_path(path)
    return np.vstack([centre[None, :], pts]) if len(pts) else pts


def _direction(pts: np.ndarray, stem: float) -> Optional[Tuple[np.ndarray, np.ndarray]]:
    arc = _arc(pts)
    top = min(FIT_TO * stem, arc[-1] - 0.2 * stem) if len(arc) else 0.0
    sel = pts[(arc >= FIT_FROM * stem) & (arc <= top)]
    if len(sel) < 4:
        return None
    centre, d = _fit(sel)
    if d @ (sel[-1] - sel[0]) < 0:
        d = -d
    return centre, d


def _intersect(p1, d1, p2, d2):
    m = np.array([d1, -d2]).T
    try:
        t = np.linalg.solve(m, p2 - p1)
    except np.linalg.LinAlgError:
        return None
    return p1 + t[0] * d1


def _angle(d1, d2) -> float:
    return math.degrees(math.acos(max(-1.0, min(1.0, float(d1 @ d2)))))


def strokes_at(g: Glyph, cluster: Dict) -> Optional[Dict]:
    """The node's strokes: arms leaving it paired into strokes that pass
    through (antiparallel within THROUGH_DEG), the rest strokes that end
    there.  ``None`` where an arm's direction cannot be fitted."""
    centre = cluster["pos"]
    arms = []
    for bi, forward in cluster["arms"]:
        pts = _arm_points(g, bi, forward, centre)
        fit = _direction(pts, g.stem) if len(pts) else None
        if fit is None:
            return None
        arms.append({"pts": pts, "line": fit, "dir": fit[1]})
    pairs = sorted(((_angle(arms[i]["dir"], arms[j]["dir"]), i, j)
                    for i in range(len(arms)) for j in range(i + 1, len(arms))),
                   reverse=True)
    used, through = set(), []
    for angle, i, j in pairs:
        if angle < 180.0 - THROUGH_DEG:
            break
        if i in used or j in used:
            continue
        used |= {i, j}
        through.append((i, j))
    ending = [i for i in range(len(arms)) if i not in used]
    return {"arms": arms, "through": through, "ending": ending}


def _stroke_line(arms: List[Dict], idx: Sequence[int], stem: float):
    """One line fitted to the ridge of every arm of a stroke, FIT_FROM to
    FIT_TO stems from the node, pointing along the first arm."""
    sel = []
    for i in idx:
        pts = arms[i]["pts"]
        arc = _arc(pts)
        top = min(FIT_TO * stem, arc[-1] - 0.2 * stem)
        sel.append(pts[(arc >= FIT_FROM * stem) & (arc <= top)])
    sel = np.vstack(sel)
    centre, d = _fit(sel)
    if d @ arms[idx[0]]["dir"] < 0:
        d = -d
    return centre, d


# ---------------------------------------------------------------------------
# the width profile
# ---------------------------------------------------------------------------

def _seg_dist(a, b, p, d, ray: bool) -> float:
    """Least distance from segment ``a``-``b`` to the line through ``p`` in
    direction ``d`` -- or, for a stroke that ends at the node, the ray from
    ``p`` along ``d``."""
    na, nb = (a - p), (b - p)
    sa = float(d[0] * na[1] - d[1] * na[0])
    sb = float(d[0] * nb[1] - d[1] * nb[0])
    if sa * sb <= 0:
        cross = a + (sa / (sa - sb) if sa != sb else 0.0) * (b - a)
        if not ray or float((cross - p) @ d) >= 0.0:
            return 0.0
    if not ray:
        return min(abs(sa), abs(sb))
    best = math.inf
    for f in np.linspace(0.0, 1.0, 17):
        q = a + f * (b - a) - p
        t = float(q @ d)
        best = min(best, float(np.hypot(*q)) if t < 0 else abs(float(d[0] * q[1] - d[1] * q[0])))
    return best


def profile(ink: Ink, arm: Dict, node: np.ndarray, line, others, stem: float,
            plain_guess: float, stops: Sequence[np.ndarray]) -> List[Tuple[float, float]]:
    """``[(distance from the node in stems, width in font units)]`` along one
    arm: a chord square to the stroke every STEP stems out to REACH, centred
    on the arm's ridge where the ridge is clear of the node and on the
    stroke's line inside that, kept only where it does not reach another
    stroke's centreline within that stroke's half width."""
    centre, d = line
    pts = arm["pts"]
    arc = _arc(pts)
    # the ridge's distance from the node, along the stroke
    along = (pts - node) @ d
    far = float(arc[-1])
    out = []
    running = plain_guess
    for i in range(int(REACH / STEP) + 1):
        dist = i * STEP * stem
        # the ridge carries the chord where it stands clear of the node by a
        # stem; inside that the stroke's own line does
        if dist >= 1.0 * stem:
            # the first ridge point that far along: a curved arm that comes
            # back (the h's arch down its far stem) is not read twice
            past = np.nonzero(along >= dist)[0]
            if not len(past):
                break
            j = int(past[0])
            lo = max(0, j - 6)
            hi = min(len(pts), j + 7)
            if hi - lo < 4:
                break
            c0, t = _fit(pts[lo:hi])
            if t @ d < 0:
                t = -t
            point = pts[j]
            if arc[j] > far - END_CLEAR * stem and arm.get("free_end"):
                break
        else:
            point = node + dist * d
            t = d
        n = np.array([-t[1], t[0]])
        run = ink.chord(point, n)
        if run is None:
            continue
        a = point + run[0] * n
        b = point + run[1] * n
        if any(_seg_dist(a, b, p2, d2, ray) <= half for p2, d2, half, ray in others):
            continue
        if any(min(np.hypot(*(a - s)), np.hypot(*(b - s))) < 0.25 * stem
               or np.hypot(*(point - s)) < 0.5 * stem for s in stops):
            continue
        width = run[1] - run[0]
        if dist > 1.5 * stem and width > MERGED * running:
            break
        if dist > 1.5 * stem:
            running = 0.8 * running + 0.2 * width
        out.append((dist / stem, width))
    return out


def read_arm(prof: List[Tuple[float, float]]) -> Optional[Dict]:
    """The plain run and the profile past the other stroke's edge, which is
    where the first chord clear of every other stroke stands."""
    if not prof:
        return None
    edge = prof[0][0]
    ds = np.array([p[0] for p in prof])
    ws = np.array([p[1] for p in prof])
    reach = ds.max()
    lo = max(edge + PLAIN_FROM, reach - PLAIN_SPAN)
    sel = ws[(ds >= lo) & (ds <= reach)]
    if reach - edge < PLAIN_FROM + 0.25 or len(sel) < 4:
        return {"ds": ds, "ws": ws, "plain": None, "edge": edge}
    return {"ds": ds, "ws": ws, "plain": float(np.median(sel)), "edge": edge}


def summarise(arms: List[Dict], plain: float) -> Dict[str, float]:
    """A stroke's readings over its arms against its plain run."""
    out: Dict[str, float] = {}
    least = None
    at: Dict[float, List[float]] = {o: [] for o in OFFSETS}
    extents = []
    for a in arms:
        e = a["ds"] - a["edge"]
        r = a["ws"] / plain
        win = (e >= WINDOW[0]) & (e <= WINDOW[1])
        if win.sum() >= 4:
            m = float(r[win].min())
            least = m if least is None else min(least, m)
        for o in OFFSETS:
            hit = np.nonzero(np.abs(e - o) <= 0.5 * STEP + 1e-9)[0]
            if len(hit):
                at[o].append(float(r[hit[0]]))
        inside = (e >= WINDOW[0]) & (e <= WINDOW[1])
        if inside.sum() >= 4:
            ok = np.abs(r - 1.0) <= EXTENT_WITHIN
            back = None
            for k in range(len(e)):
                if e[k] < WINDOW[0] or e[k] > WINDOW[1]:
                    continue
                if ok[k:][(e[k:] <= WINDOW[1])].all():
                    back = float(e[k])
                    break
            if back is not None:
                extents.append(back)
    if least is not None:
        out["least"] = least
    for o, vals in at.items():
        if vals:
            out[f"at_{o}"] = float(np.mean(vals))
    if extents:
        out["extent"] = float(max(extents))
    return out


def _name(prefix: str, d: np.ndarray, kind: str) -> str:
    """A stroke's role at its node: at a crossing the upright one is the
    ``stem`` and the level one the ``bar``, or of two diagonals the one
    falling to the right ``down`` and the other ``up``; at a tee the one
    passing through is ``through`` and the one ending ``attaching``."""
    if kind != "cross":
        return kind
    if prefix in ("x_cross", "X_cross"):
        return "down" if d[0] * d[1] < 0 else "up"
    return "stem" if abs(d[1]) > abs(d[0]) else "bar"


def read_site(gg, stem: float, contours, prefix: str, expect: str,
              anchor: Tuple[float, float], g: Optional[Glyph] = None
              ) -> Tuple[Optional[Dict[str, Dict]], str]:
    """``({stroke role: readings}, '')`` at one site, or ``(None, why)``."""
    x0, y0, x1, y1 = gg.bounds
    if g is None:
        g = Glyph(gg, stem)
    point = np.array((x0 + anchor[0] * (x1 - x0), y0 + anchor[1] * (y1 - y0)))
    clusters = _clusters(g)
    if not clusters:
        return None, "no meeting"
    best = min(clusters, key=lambda c: float(np.hypot(*(c["pos"] - point))))
    if np.hypot(*(best["pos"] - point)) > ANCHOR_STEMS * stem:
        return None, "no meeting near the anchor"
    found = strokes_at(g, best)
    if found is None:
        return None, "an arm too short to fit"
    arms, through, ending = found["arms"], found["through"], found["ending"]
    if expect == "cross" and not (len(through) == 2 and not ending):
        return None, f"topology {len(through)} through / {len(ending)} ending, not a crossing"
    if expect == "tee" and not (len(through) == 1 and len(ending) == 1):
        return None, f"topology {len(through)} through / {len(ending)} ending, not a tee"
    # each stroke's line; the node where the lines cross
    groups = [list(p) for p in through] + [[i] for i in ending]
    lines = [_stroke_line(arms, grp, stem) for grp in groups]
    node = _intersect(lines[0][0], lines[0][1], lines[1][0], lines[1][1])
    if node is None or np.hypot(*(node - best["pos"])) > 1.0 * stem:
        return None, "the strokes' lines do not cross at the meeting"
    # the arm's far end: free (an end node of the ridge) or not
    for grp in groups:
        for i in grp:
            pts = arms[i]["pts"]
            arms[i]["free_end"] = any(np.hypot(*(pts[-1] - e)) < 1.0 * stem for e in g.end_pts)
    ink = Ink(contours)
    stops = [c["pos"] for c in clusters if c is not best]
    rays = [len(grp) == 1 for grp in groups]

    def others_of(k, halves):
        return [(lines[j][0] if not rays[j] else node, lines[j][1], halves[j], rays[j])
                for j in range(len(groups)) if j != k]

    def arms_of(k, halves, plain_guess):
        reads = []
        for i in groups[k]:
            d = lines[k][1] if i == groups[k][0] else -lines[k][1]
            if rays[k]:
                d = arms[i]["dir"] if arms[i]["dir"] @ d > 0 else d
            prof = profile(ink, arms[i], node, (node, d), others_of(k, halves), stem,
                           plain_guess, stops)
            a = read_arm(prof)
            if a is not None:
                reads.append(a)
        return reads

    # first pass: every stroke's plain width, the others' half widths a
    # half stem; second: the same with the measured widths
    halves = [0.5 * stem] * len(groups)
    plains: List[Optional[float]] = []
    for k in range(len(groups)):
        vals = [a["plain"] for a in arms_of(k, halves, stem) if a["plain"]]
        plains.append(float(np.median(vals)) if vals else None)
    halves = [0.5 * (p if p else stem) for p in plains]
    out: Dict[str, Dict] = {}
    missing: Dict[str, str] = {}
    roles = []
    for k, grp in enumerate(groups):
        role = "through" if (expect == "tee" and len(grp) == 2) else (
            "attaching" if expect == "tee" else _name(prefix, lines[k][1], "cross"))
        roles.append(role)
        reads = arms_of(k, halves, plains[k] or stem)
        vals = [a["plain"] for a in reads if a["plain"]]
        if not vals:
            missing[role] = "no plain run within reach"
            continue
        plain = float(np.median(vals))
        out[role] = {"plain": plain / stem, **summarise(reads, plain),
                     "profiles": [(a["ds"] - a["edge"], a["ws"] / plain) for a in reads]}
    if len(set(roles)) != len(roles):
        return None, "two strokes of the same role"
    for role, why in missing.items():
        out[role] = {"missing": why}
    # the crossing angle: between the two strokes' fitted lines, 0-90 degrees
    out["_angle"] = math.degrees(math.acos(min(1.0, abs(float(lines[0][1] @ lines[1][1])))))
    out["_node"] = (float(node[0]), float(node[1]))
    return out, ""


def read_control(gg, stem: float, contours) -> Optional[float]:
    """The control: the least width ratio of a plain stem over two windows
    of the probe's own length either side of its middle height, against the
    stem's median over its middle half; the stem is the ink run holding the
    ink box's widest-run column at mid-height."""
    x0, y0, x1, y1 = gg.bounds
    ink = Ink(contours)
    h = y1 - y0
    mid = 0.5 * (y0 + y1)
    runs = gg.h_runs(mid)
    if not runs:
        return None
    a, b = max(runs, key=lambda r: r[1] - r[0])
    cx = 0.5 * (a + b)
    span = WINDOW[1] - WINDOW[0]
    ys = np.arange(y0 + 0.25 * h, y1 - 0.25 * h, STEP * stem)
    ws = []
    for y in ys:
        run = ink.chord((cx, y), (1.0, 0.0))
        if run is None:
            return None
        ws.append(run[1] - run[0])
    ws = np.array(ws)
    plain = float(np.median(ws))
    if plain <= 0 or len(ws) < 8:
        return None
    n = int(round(span / STEP))
    centre = len(ws) // 2
    lo = ws[max(0, centre - n): centre]
    hi = ws[centre: centre + n]
    if len(lo) < 4 or len(hi) < 4:
        return None
    return float(min(lo.min(), hi.min()) / plain)


# ---------------------------------------------------------------------------
# the rows
# ---------------------------------------------------------------------------

def _roles(prefix: str, expect: str) -> Tuple[str, ...]:
    if expect == "tee":
        return ("through", "attaching")
    if prefix in ("x_cross", "X_cross"):
        return ("down", "up")
    return ("stem", "bar")


LANDED: Tuple[str, ...] = tuple(
    f"{prefix}_{role}_least_width_ratio"
    for prefix, _ch, expect, _a in SITES for role in _roles(prefix, expect)
) + tuple(
    f"{prefix}_{role}_edge_width_ratio"
    for prefix, _ch, expect, _a in SITES if expect == "cross"
    for role in _roles(prefix, expect)
) + tuple(f"{prefix}_least_width_ratio" for prefix, _ch in CONTROLS) + tuple(
    f"{prefix}_angle_deg" for prefix, _ch, expect, _a in SITES if expect == "cross"
) + ("four_cross_density_ratio",) + tuple(
    f"{prefix}_{reading}" for prefix, _ch, _own in DENSITY_SITES
    if prefix not in _CROSS_DENSITY for reading in ("angle_deg", "density_ratio")
) + tuple(f"{prefix}_density_ratio" for prefix, _ch, _own in DENSITY_SITES
          if prefix in _CROSS_DENSITY and prefix != "four_cross") + (R_ROOT, B_FORK) + (
    R_ROOT_H, R_ROOT_V, R_ROOT_GAP)

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry is measure_wide.WideProfile's: the ink box from "
        "the ORIGINAL outline, the filled shape the nonzero-winding one every "
        "other instrument reads.  A face that does not draw the character, "
        "draws it empty, or states no stem is absent from that character's "
        "rows.  The stem is section b's 'the glyph's own stem': the lowercase "
        "stem for a lowercase letter, the capital stem for everything else."),
    "the node": (
        "phene_type.evaluate.ridge: the glyph thinned to its ridge at 600 "
        "pixels on the long side and read as a graph.  Meetings within 0.75 "
        "stems are one node; the site's node is the one nearest its anchor "
        "(a fixed point of the ink box, SITES) within 2.5 stems.  Each branch "
        "leaving the node is an ARM, followed to its next bend and through "
        "any meeting a stroke passes straight through; its direction is a "
        "line fitted to its ridge 0.6 to 2.0 stems out.  Two arms "
        "antiparallel within 30 degrees are one stroke passing THROUGH the "
        "node; an arm left over is a stroke ENDING there.  A crossing is two "
        "through strokes and nothing ending; a tee one through stroke and one "
        "ending.  A node of any other topology, an arm too short to fit, or "
        "stroke lines that cross more than a stem from the meeting, is not "
        "read, and the face is absent from that site's rows.  The node itself "
        "is where the two strokes' fitted lines cross.  The n's and m's "
        "arches are not sites: the stem's stub above the arch is shorter "
        "than the ridge's spur rule, so the ridge carries no meeting there "
        "(the h's stem runs on to the ascender and carries one).  A stroke "
        "with no plain run within reach (the t's and f's bars, whose arms "
        "end within a stem past the stem's edge) is absent from its row and "
        "the other stroke of its node is still read."),
    "the chord": (
        "a stroke's width at a point is the ink run, by the nonzero rule, "
        "along the line square to the stroke through it, the run holding the "
        "point.  Within a stem of the node the point is on the stroke's line "
        "and the line's direction is the stroke's; beyond, the point is the "
        "arm's ridge and the direction a line fitted to 13 ridge pixels "
        "about it.  Chords are read every 0.05 stems out to 3 stems from the "
        "node.  A chord is dropped where it comes within half the other "
        "stroke's plain width of that stroke's line (it has run into the "
        "other stroke); the arm stops 0.4 stems short of a free end, at "
        "another node of the ridge, and where a chord past 1.5 stems reads "
        "more than 1.6 times the running width (a third stroke)."),
    "the plain run": (
        "each arm's plain width is the median chord from 1 stem past the "
        "other stroke's edge to the arm's usable end, over its last stem at "
        "most; an arm that reaches less than 1.25 stems past the edge has no "
        "plain run of its own.  A stroke's plain width is the median of its "
        "arms'.  The other stroke's EDGE is where a chord square to this "
        "stroke first clears the other's ink, computed from the two lines' "
        "angle and the two plain widths: (h_other + h_self |cos phi|) / "
        "|sin phi| from the node."),
    "the readings": (
        "`<site>_<stroke>_least_width_ratio`: the least chord over the "
        "stroke's plain width, on any of its arms, from 0.1 to 1.5 stems "
        "past the other stroke's edge.  `<site>_<stroke>_edge_width_ratio` "
        "(crossings): the chord 0.1 stems past the edge over the plain "
        "width, the mean of the stroke's arms -- where the renderer's "
        "relief is deepest on the visible ink.  `l_stem_least_width_ratio` "
        "and `I_stem_least_width_ratio`: the CONTROL, the same least-of-a-"
        "window statistic on a stem that meets nothing: the ink run along "
        "horizontal chords through the widest run's middle at mid-height, "
        "every 0.05 stems over the middle half of the ink height, two windows "
        "of 1.4 stems either side of the middle, against the median.  The "
        "sidecar also carries each stroke's ratio at 0.1, 0.25, 0.5, 0.75, 1 "
        "and 1.5 stems past the edge and the EXTENT, the least offset past "
        "which the ratio stays within 0.01 of 1 to 1.5 stems."),
    "amendment (2026-12-04)": (
        "two readings added after the first population run, read with the "
        "same locator and nothing else changed: `<site>_angle_deg` at every "
        "crossing, the angle between the two strokes' fitted lines (0 to 90 "
        "degrees), which separates a square crossing from an oblique one; "
        "and `four_cross_density_ratio`, TEST-PLAN section b's junction "
        "density at the 4's crossing, read as measure_junction_sites reads "
        "the plus's (the evaluator's 1.5-lowercase-stem window centred on "
        "the node, over the same window on the skeleton's ridge at its point "
        "farthest from the glyph's free ends, meetings and crossing whose "
        "window fits the ink box) with the node this probe locates, so that "
        "section b's band for a square crossing can be read off the "
        "population's own square crossings, the plus and the 4."),
    "second amendment (2026-12-05)": (
        "two readings added, read with the same locator and nothing else "
        "changed, at the T's, E's, F's and H's tees: `<site>_angle_deg`, "
        "the angle between the through stroke's fitted line and the ending "
        "stroke's (0 to 90 degrees; the sidecar carries it at every tee); "
        "and `<site>_density_ratio`, section b's junction density read as "
        "the 4's is (the window centred on the node this probe locates, "
        "over the same window at "
        "the skeleton's ridge point farthest from the glyph's free ends, "
        "meetings and the node whose window fits the ink box) but in the "
        "glyph's own stem, the capital stem, as the evaluator reads a "
        "capital.  Where every stroke of a glyph lies on its ink box's edge "
        "(the E and the F in a sans face) no ridge point's window fits the "
        "box and the face is absent from that row.  So that section b's band "
        "for a straight stroke ending square on a straight stroke can be "
        "read off the population's own such tees."),
    "third amendment (2026-12-06)": (
        "one reading added at each of the x's and the X's crossings, read "
        "with the same locator and nothing else changed: "
        "`x_cross_density_ratio` and `X_cross_density_ratio`, section b's "
        "junction density read as the tees' are (the window centred on the "
        "node this probe locates, where the two strokes' fitted lines "
        "cross, over the same window at the skeleton's ridge point farthest "
        "from the glyph's free ends, meetings and the node whose window "
        "fits the ink box) in the glyph's own stem, the lowercase stem for "
        "the x and the capital stem for the X, as the evaluator reads them.  "
        "Written before these rows were landed, with the rule that uses "
        "them; a scratch reading of the same window on 2026-12-06 (the "
        "plan's record of the x's crossing) came first, which is why the "
        "rule is the square crossings' method taken over unchanged rather "
        "than one chosen for these rows: section b's band for a crossing of two straight strokes that do "
        "not cross square is read off these two rows per style class by "
        "the square crossings' method (the lowest mean - 2 sd to the "
        "highest mean + 2 sd over the two rows on the class, clipped to the "
        "class's observed range over both, rounded outward to two places), "
        "its hard cap the band's ceiling, so that the band for an oblique "
        "crossing is the population's own oblique crossings'.  The serif "
        "class is one class in the band, as in the square bands: the "
        "evaluator holds a build to its style class.  The band's scope was "
        "fixed on 2026-12-06 after the rule had been read over every "
        "crossing of two straight strokes off square: that reading reached "
        "the number sign's four crossings, 1.264-1.272 on the five shipped "
        "builds (grotesque floor 1.32, humanist 1.29) and 1.128-1.140 on "
        "the serif drafts (1.26), which no row measures.  A site is held to "
        "the band only where its own row was read through section b's "
        "window -- the x's and the X's crossings "
        "(junctions.OBLIQUE_CROSS_SITES); any other keeps the limits it "
        "had."),
    "fourth amendment (2026-12-06)": (
        "one reading added, `R_leg_root_density_ratio`: section b's "
        "junction density where the R's leg leaves its bowl.  The node is "
        "the ridge meeting nearest the R_leg site's anchor (0.45, 0.45 of "
        "the ink box) within 2.5 stems, whatever its topology: the R_leg "
        "site's own reading asks for a tee, one stroke through and one "
        "ending, which the ridge draws on few faces, because where the leg "
        "leaves the bowl's turn the ridge meets as three ending arms.  The "
        "window is the evaluator's, 1.5 capital stems, centred on that "
        "node.  The reference is section b's for a branch, the same window "
        "on the stroke the limb leaves: centred on the bowl's ridge at its "
        "outer extreme, the ridge point of greatest x among those at least "
        "one stem above the node and one stem below the ink box's top, "
        "with the window inside the ink box vertically and, as the "
        "evaluator's through-stroke window, free to reach past the box "
        "horizontally.  Written before the row was read, with the rule "
        "that uses it; a scratch reading of the same node with the tees' "
        "reference rule on 2026-12-06 (the plan's record of the R's leg "
        "root) came first, which is why the band's method is the square "
        "crossings' taken over unchanged: section b's band for a straight "
        "limb leaving a curved stroke along its length (the curve passes "
        "through the node, the limb ends there) is read off this row per "
        "style class -- mean - 2 sd to mean + 2 sd, clipped to the class's "
        "observed range, rounded outward to two places -- its hard cap the "
        "band's ceiling; a class the row does not reach takes the pooled "
        "band read the same way over the whole row.  The band's scope was "
        "fixed on 2026-12-06 after the rule had been read over every "
        "straight limb ending on a curve passing through: that reading "
        "reached the Q's tail, the e's bar end and the g's ear as well, and "
        "failed demo-contrast's Q.root (1.2357 over the grotesque ceiling "
        "1.22) and the slab draft's Q.root (1.1636) and e.bar.left (1.2169, "
        "both over the serif ceiling 1.15), sites no row measures.  The band "
        "holds the R's leg root only, the site this row was read at "
        "(junctions.CURVE_LIMB_SITES); any other keeps the limits it had."),
    "fifth amendment (2026-12-06)": (
        "one reading added, `B_waist_fork_density_ratio`: section b's "
        "junction density where the B's two bowls part at the waist.  The "
        "NOTCH is measure_wide's B waist: the height in the middle 30% of "
        "the ink box at which the right edge of the ink comes furthest in, "
        "and that right edge.  The node is the ridge meeting (meetings "
        "within 0.75 stems one node) nearest the point one capital stem "
        "inboard of the notch at its height, within 2.5 stems, whatever its "
        "topology: where the bowls part, the ridge of the waist and of the "
        "two bowls meet.  The window is the evaluator's, 1.5 capital stems, "
        "centred on that node.  The reference is section b's for a branch, "
        "the same window on the stroke that passes through the node, the "
        "lower bowl, read as the R's leg root reads its bowl: centred on the "
        "lower bowl's ridge at its outer extreme, the ridge point of greatest "
        "x among those at least one stem below the node and one stem above "
        "the ink box's bottom, the window inside the ink box vertically "
        "(else the face is not read) and free to reach past it horizontally.  "
        "Written before the row was read, with the rule that uses it; a "
        "scratch reading of the same node on 2026-12-06, with the reference "
        "window moved inside the box where it would have crossed it, came "
        "first (serif mean 0.800, sd 0.131, over 34 faces; the slab faces "
        "0.811-1.107), which is why the band's method is the square "
        "crossings' taken over unchanged: section b's band for two curved "
        "strokes that part along a shared run (one ends on the other along "
        "its own direction, the other passes through) is read off this row "
        "per style class -- mean - 2 sd to mean + 2 sd, clipped to the "
        "class's observed range, rounded outward to two places -- its hard "
        "cap the band's ceiling; a class the row does not reach takes the "
        "pooled band read the same way over the whole row.  Our builds' "
        "node is located by the same rule (junctions.TANGENTIAL_FORK_SITES): "
        "the declared node of a tangential fork stands where the shared run "
        "ends on the centreline, short of where the ink parts, so the "
        "evaluator reads the window at the ridge meeting nearest the point "
        "one stem inboard of the notch, the notch being the least far end, "
        "along the shared run, of the ink run through the node within a "
        "window of it, and the reference on the through stroke at its outer "
        "extreme, on its centreline.  The band holds the B's waist only, the site this "
        "row was read at; any other keeps the limits it had."),
    "sixth amendment (2026-12-13)": (
        "three readings added where the R's leg leaves its bowl, at the node "
        "the fourth amendment locates (the ridge meeting nearest the R_leg "
        "site's anchor, 0.45 / 0.45 of the ink box, within 2.5 capital "
        "stems), so that the place and section b's window are one point: "
        "`R_leg_root_h_over_ink_width`, the node's x from the ink box's left "
        "over the ink width; `R_leg_root_v_over_cap_height`, its height over "
        "the cap height (the H's, measure_wide's); and "
        "`R_leg_root_gap_over_cap_stem`, where the leg's own line roots, from "
        "the stem's centreline, in capital stems -- the quantity a "
        "description's `meets: seat: along` states as its gap.  The leg is "
        "the node's one arm whose fitted direction runs down (y under -0.3) "
        "and right (x over 0.15); its line is the arm's ridge fitted 0.6 to "
        "2.0 stems out, as every arm's here.  It roots where that line "
        "crosses the line of the bowl's return, the node's arm running left "
        "within 30 degrees of level, where the node carries one, else where "
        "it crosses the node's own height.  The stem's centreline is the "
        "middle of the leftmost ink run at half the node's height, read only "
        "where that run is narrower than 1.6 capital stems (the stem alone, "
        "the leg clear of it).  A face with no node, no single leg arm or no "
        "stem run so read is absent from the rows that need it.  The census "
        "(the sidecar, not landed): the leg's line roots on the STEM where it "
        "stands at or inside the stem run's right edge, on the bowl's JOIN "
        "to the stem within one capital stem outside it, and on the bowl's "
        "RETURN further out; reported as each class's share.  The control, "
        "set before the population was read: on our own builds (renderer "
        "per genome, seed 7) the gap row reads back the gap the build "
        "states (`cap_roles.junction.limb_gap`, since its binding the same "
        "day `cap_roles.junction.bowl_limb_gap`) within 0.10 stems, at the "
        "shipped value and with the gap moved to 1.5 and 2.5 stems on "
        "neutral-grotesque; a build whose root stands on its bowl's turn "
        "rather than its level return is reported, not counted, since the "
        "gap is read along the host and the row across."),
    "the decision rule": (
        "pre-registered 2026-12-04 before the population was read (module "
        "docstring): per style class, N = median control - median least "
        "width ratio.  N <= 0.03 on both strokes of a crossing in the "
        "grotesque and humanist classes: the strokes hold their width.  "
        "N >= 0.06 on a stroke: it narrows, and the magnitude binds to the "
        "row.  Between: inconclusive, the drawing does not change."),
}

DOMAINS: Dict[str, Dict[str, object]] = {}
for _prefix, _ch, _expect, _a in SITES:
    for _role in _roles(_prefix, _expect):
        DOMAINS[f"{_prefix}_{_role}_least_width_ratio"] = {
            "axis": "none", "cross_subject": False, "domain": "ratio",
            "note": (f"the least width of the {_role} stroke at the {_expect} of "
                     f"{_ch}, square to the stroke, 0.1 to 1.5 stems past the other "
                     "stroke's edge, over the stroke's own plain run"),
            "reference": "the stroke's own plain run", "space": "ink",
            "subject": _ch}
        if _expect == "cross":
            DOMAINS[f"{_prefix}_{_role}_edge_width_ratio"] = {
                "axis": "none", "cross_subject": False, "domain": "ratio",
                "note": (f"the width of the {_role} stroke at the crossing of {_ch}, "
                         "square to the stroke, 0.1 stems past the other stroke's "
                         "edge, over the stroke's own plain run"),
                "reference": "the stroke's own plain run", "space": "ink",
                "subject": _ch}
for _prefix, _ch, _expect, _a in SITES:
    if _expect == "cross":
        DOMAINS[f"{_prefix}_angle_deg"] = {
            "axis": "none", "cross_subject": False, "domain": "angle",
            "note": (f"the angle between the two strokes crossing at the node of {_ch}, "
                     "between their lines fitted to the ridge 0.6 to 2 stems out, "
                     "0 to 90 degrees"),
            "reference": "none", "space": "ink", "subject": _ch}
for _prefix, _ch, _own in DENSITY_SITES:
    if _prefix in _CROSS_DENSITY and _prefix != "four_cross":
        DOMAINS[f"{_prefix}_density_ratio"] = {
            "axis": "none", "cross_subject": False, "domain": "ratio",
            "note": (f"TEST-PLAN section b's junction density at the crossing of {_ch}, "
                     "read on the reference face with the evaluator's own 1.5-stem "
                     "window (the glyph's own stem) centred on the node this probe "
                     "locates, over the same window on the ridge at its point farthest "
                     "from any node"),
            "reference": "the same window on the stroke, farthest from any node",
            "space": "ink", "subject": _ch}
    elif _prefix != "four_cross":
        DOMAINS[f"{_prefix}_angle_deg"] = {
            "axis": "none", "cross_subject": False, "domain": "angle",
            "note": (f"the angle between the stroke ending at the tee of {_ch} and the "
                     "stroke passing through it, between their lines fitted to the "
                     "ridge 0.6 to 2 stems out, 0 to 90 degrees"),
            "reference": "none", "space": "ink", "subject": _ch}
        DOMAINS[f"{_prefix}_density_ratio"] = {
            "axis": "none", "cross_subject": False, "domain": "ratio",
            "note": (f"TEST-PLAN section b's junction density at the tee of {_ch}, read "
                     "on the reference face with the evaluator's own 1.5-stem window "
                     "(the glyph's own stem) centred on the node this probe locates, "
                     "over the same window on the ridge at its point farthest from any "
                     "node"),
            "reference": "the same window on the stroke, farthest from any node",
            "space": "ink", "subject": _ch}
DOMAINS[R_ROOT] = {
    "axis": "none", "cross_subject": False, "domain": "ratio",
    "note": ("TEST-PLAN section b's junction density where the R's leg leaves its "
             "bowl, read on the reference face with the evaluator's own 1.5-stem "
             "window (the capital stem) centred on the ridge meeting nearest the "
             "R_leg site's anchor, over the same window on the bowl's ridge at its "
             "outer extreme"),
    "reference": "the same window on the bowl, at its outer extreme",
    "space": "ink", "subject": "R"}
DOMAINS[R_ROOT_H] = {
    "axis": "h", "cross_subject": False, "domain": "h-position",
    "note": ("where the R's leg leaves its bowl: the ridge meeting nearest the R_leg "
             "site's anchor (the node R_leg_root_density_ratio's window is centred "
             "on), its x from the ink box's left over the ink width"),
    "reference": "own ink width", "space": "ink", "subject": "R"}
DOMAINS[R_ROOT_V] = {
    "axis": "v", "cross_subject": False, "domain": "v-position",
    "note": ("where the R's leg leaves its bowl: the same ridge meeting's height over "
             "the cap height"),
    "reference": "cap height", "space": "ink", "subject": "R"}
DOMAINS[R_ROOT_GAP] = {
    "axis": "h", "cross_subject": False, "domain": "length",
    "note": ("where the R's leg roots: its ridge line, fitted 0.6 to 2 stems out, "
             "crossed with the bowl's return line (else the meeting's height), from "
             "the stem's centreline at half the meeting's height, over the capital "
             "stem"),
    "reference": "the capital stem", "space": "ink", "subject": "R"}
DOMAINS[B_FORK] = {
    "axis": "none", "cross_subject": False, "domain": "ratio",
    "note": ("TEST-PLAN section b's junction density where the B's two bowls part at "
             "the waist, read on the reference face with the evaluator's own 1.5-stem "
             "window (the capital stem) centred on the ridge meeting nearest the point "
             "one stem inboard of the waist's notch, over the same window on the lower "
             "bowl's ridge at its outer extreme"),
    "reference": "the same window on the lower bowl, at its outer extreme",
    "space": "ink", "subject": "B"}
DOMAINS["four_cross_density_ratio"] = {
    "axis": "none", "cross_subject": False, "domain": "ratio",
    "note": ("TEST-PLAN section b's junction density at the crossing of 4, read on "
             "the reference face with the evaluator's own 1.5-stem window centred on "
             "the node this probe locates, over the same window on the ridge at its "
             "point farthest from any node, as measure_junction_sites reads the plus"),
    "reference": "the same window on the stroke, farthest from any node",
    "space": "ink", "subject": "4"}
for _prefix, _ch in CONTROLS:
    DOMAINS[f"{_prefix}_least_width_ratio"] = {
        "axis": "none", "cross_subject": False, "domain": "ratio",
        "note": (f"the control: the least width of the {_ch}'s stem over two "
                 "1.4-stem windows either side of its middle, over the stem's "
                 "median width over its middle half"),
        "reference": "the stem's own median width", "space": "ink",
        "subject": _ch}

#: the reproduction guard's table, filled from the first run over the
#: replication set (one medoid per style class, addressed by ROLE)
EXPECTED: Dict[str, Dict[str, float]] = {'B_waist_fork_density_ratio': {'geometric-representative': 1.212787,
                                'grotesque-representative': 1.097696,
                                'humanist-representative': 0.977044,
                                'serif-representative': 0.539957},
 'E_tee_angle_deg': {'geometric-representative': 90.0,
                     'grotesque-representative': 90.0,
                     'humanist-representative': 90.0,
                     'serif-representative': 90.0},
 'E_tee_attaching_least_width_ratio': {'geometric-representative': 1.0,
                                       'grotesque-representative': 1.0,
                                       'humanist-representative': 1.0,
                                       'serif-representative': 1.0},
 'E_tee_through_least_width_ratio': {'geometric-representative': 1.0,
                                     'grotesque-representative': 1.0,
                                     'humanist-representative': 1.0,
                                     'serif-representative': 0.997318},
 'F_tee_angle_deg': {'geometric-representative': 90.0,
                     'grotesque-representative': 90.0,
                     'humanist-representative': 90.0,
                     'serif-representative': 90.0},
 'F_tee_attaching_least_width_ratio': {'geometric-representative': 1.0,
                                       'grotesque-representative': 1.0,
                                       'humanist-representative': 1.0,
                                       'serif-representative': 1.0},
 'F_tee_through_least_width_ratio': {'geometric-representative': 1.0,
                                     'grotesque-representative': 1.0,
                                     'humanist-representative': 1.0,
                                     'serif-representative': 0.997413},
 'H_tee_left_angle_deg': {'geometric-representative': 90.0,
                          'grotesque-representative': 90.0,
                          'humanist-representative': 90.0,
                          'serif-representative': 90.0},
 'H_tee_left_attaching_least_width_ratio': {'geometric-representative': 1.0,
                                            'grotesque-representative': 1.0,
                                            'humanist-representative': 1.0,
                                            'serif-representative': 1.0},
 'H_tee_left_density_ratio': {'geometric-representative': 1.183086,
                              'grotesque-representative': 1.326637,
                              'humanist-representative': 1.542407,
                              'serif-representative': 2.019066},
 'H_tee_left_through_least_width_ratio': {'geometric-representative': 1.0,
                                          'grotesque-representative': 1.0,
                                          'humanist-representative': 1.0,
                                          'serif-representative': 0.997237},
 'H_tee_right_angle_deg': {'geometric-representative': 90.0,
                           'grotesque-representative': 90.0,
                           'humanist-representative': 90.0,
                           'serif-representative': 90.0},
 'H_tee_right_attaching_least_width_ratio': {'geometric-representative': 1.0,
                                             'grotesque-representative': 1.0,
                                             'humanist-representative': 1.0,
                                             'serif-representative': 1.0},
 'H_tee_right_density_ratio': {'geometric-representative': 1.177545,
                               'grotesque-representative': 1.32374,
                               'humanist-representative': 1.54766,
                               'serif-representative': 2.007416},
 'H_tee_right_through_least_width_ratio': {'geometric-representative': 1.0,
                                           'grotesque-representative': 1.0,
                                           'humanist-representative': 1.0,
                                           'serif-representative': 0.997293},
 'I_stem_least_width_ratio': {'geometric-representative': 1.0,
                              'grotesque-representative': 1.0,
                              'humanist-representative': 1.0,
                              'serif-representative': 1.0},
 'K_branch_attaching_least_width_ratio': {'geometric-representative': 0.998197,
                                          'grotesque-representative': 0.847667,
                                          'serif-representative': 0.817791},
 'K_branch_through_least_width_ratio': {'geometric-representative': 1.0,
                                        'grotesque-representative': 0.989803,
                                        'humanist-representative': 1.0,
                                        'serif-representative': 1.0},
 'R_leg_attaching_least_width_ratio': {'geometric-representative': 0.976206,
                                       'serif-representative': 0.635351},
 'R_leg_root_density_ratio': {'geometric-representative': 1.180119,
                              'grotesque-representative': 1.220694,
                              'humanist-representative': 1.093733,
                              'serif-representative': 0.611025},
 'R_leg_root_gap_over_cap_stem': {'geometric-representative': 3.82307,
                                  'grotesque-representative': 2.70102,
                                  'humanist-representative': 1.858156,
                                  'serif-representative': 2.036976},
 'R_leg_root_h_over_ink_width': {'geometric-representative': 0.62008,
                                 'grotesque-representative': 0.60396,
                                 'humanist-representative': 0.470864,
                                 'serif-representative': 0.500327},
 'R_leg_root_v_over_cap_height': {'geometric-representative': 0.435811,
                                  'grotesque-representative': 0.440878,
                                  'humanist-representative': 0.459797,
                                  'serif-representative': 0.494995},
 'R_leg_through_least_width_ratio': {'geometric-representative': 0.922222,
                                     'serif-representative': 0.501299},
 'T_tee_angle_deg': {'geometric-representative': 90.0,
                     'grotesque-representative': 90.0,
                     'humanist-representative': 90.0,
                     'serif-representative': 89.9926},
 'T_tee_attaching_least_width_ratio': {'geometric-representative': 1.0,
                                       'grotesque-representative': 1.0,
                                       'humanist-representative': 1.0,
                                       'serif-representative': 1.0},
 'T_tee_density_ratio': {'geometric-representative': 1.125,
                         'grotesque-representative': 1.09375,
                         'humanist-representative': 1.066872,
                         'serif-representative': 0.884981},
 'T_tee_through_least_width_ratio': {'geometric-representative': 1.0,
                                     'grotesque-representative': 1.0,
                                     'humanist-representative': 1.0,
                                     'serif-representative': 1.0},
 'X_cross_angle_deg': {'geometric-representative': 74.6019,
                       'grotesque-representative': 72.2839,
                       'humanist-representative': 83.5935,
                       'serif-representative': 71.9829},
 'X_cross_density_ratio': {'geometric-representative': 1.378119,
                           'grotesque-representative': 1.378767,
                           'humanist-representative': 1.41536,
                           'serif-representative': 2.295927},
 'X_cross_down_edge_width_ratio': {'geometric-representative': 0.983049,
                                   'grotesque-representative': 0.930342,
                                   'humanist-representative': 0.97365,
                                   'serif-representative': 0.999851},
 'X_cross_down_least_width_ratio': {'geometric-representative': 0.980948,
                                    'grotesque-representative': 0.919687,
                                    'humanist-representative': 0.965193,
                                    'serif-representative': 0.997763},
 'X_cross_up_edge_width_ratio': {'geometric-representative': 0.983242,
                                 'grotesque-representative': 0.927413,
                                 'humanist-representative': 0.997045,
                                 'serif-representative': 0.708879},
 'X_cross_up_least_width_ratio': {'geometric-representative': 0.970719,
                                  'grotesque-representative': 0.927996,
                                  'humanist-representative': 0.969083,
                                  'serif-representative': 0.718925},
 'f_cross_angle_deg': {'geometric-representative': 88.478,
                       'grotesque-representative': 88.5286},
 'f_cross_stem_edge_width_ratio': {'geometric-representative': 0.998836,
                                   'grotesque-representative': 0.990648},
 'f_cross_stem_least_width_ratio': {'geometric-representative': 0.998483,
                                    'grotesque-representative': 0.990321},
 'four_cross_angle_deg': {'geometric-representative': 90.0,
                          'grotesque-representative': 90.0,
                          'humanist-representative': 90.0,
                          'serif-representative': 89.7441},
 'four_cross_bar_edge_width_ratio': {'geometric-representative': 1.0,
                                     'grotesque-representative': 1.0,
                                     'humanist-representative': 1.0,
                                     'serif-representative': 1.0},
 'four_cross_bar_least_width_ratio': {'geometric-representative': 1.0,
                                      'grotesque-representative': 1.0,
                                      'humanist-representative': 1.0,
                                      'serif-representative': 1.0},
 'four_cross_density_ratio': {'geometric-representative': 1.108326,
                              'grotesque-representative': 0.903287,
                              'humanist-representative': 0.987809,
                              'serif-representative': 1.817792},
 'four_cross_stem_edge_width_ratio': {'geometric-representative': 1.0,
                                      'grotesque-representative': 1.002762,
                                      'humanist-representative': 1.0,
                                      'serif-representative': 1.016494},
 'four_cross_stem_least_width_ratio': {'geometric-representative': 1.0,
                                       'grotesque-representative': 1.0,
                                       'humanist-representative': 1.0,
                                       'serif-representative': 1.0},
 'h_branch_attaching_least_width_ratio': {'geometric-representative': 0.756499,
                                          'grotesque-representative': 0.546704,
                                          'humanist-representative': 0.674675,
                                          'serif-representative': 0.318039},
 'h_branch_through_least_width_ratio': {'geometric-representative': 1.0,
                                        'grotesque-representative': 1.0,
                                        'humanist-representative': 1.0,
                                        'serif-representative': 0.977632},
 'k_branch_attaching_least_width_ratio': {'serif-representative': 0.787418},
 'k_branch_through_least_width_ratio': {'geometric-representative': 1.0,
                                        'grotesque-representative': 1.0,
                                        'humanist-representative': 1.0,
                                        'serif-representative': 1.0},
 'l_stem_least_width_ratio': {'geometric-representative': 1.0,
                              'grotesque-representative': 1.0,
                              'humanist-representative': 1.0,
                              'serif-representative': 1.0},
 'plus_cross_angle_deg': {'geometric-representative': 90.0,
                          'grotesque-representative': 90.0,
                          'humanist-representative': 90.0,
                          'serif-representative': 90.0},
 'plus_cross_bar_edge_width_ratio': {'geometric-representative': 1.0,
                                     'grotesque-representative': 1.0,
                                     'humanist-representative': 1.0,
                                     'serif-representative': 1.0},
 'plus_cross_bar_least_width_ratio': {'geometric-representative': 1.0,
                                      'grotesque-representative': 1.0,
                                      'humanist-representative': 1.0,
                                      'serif-representative': 1.0},
 'plus_cross_stem_edge_width_ratio': {'geometric-representative': 1.0,
                                      'grotesque-representative': 1.0,
                                      'humanist-representative': 1.0,
                                      'serif-representative': 1.0},
 'plus_cross_stem_least_width_ratio': {'geometric-representative': 1.0,
                                       'grotesque-representative': 1.0,
                                       'humanist-representative': 1.0,
                                       'serif-representative': 1.0},
 't_cross_angle_deg': {'geometric-representative': 90.0,
                       'grotesque-representative': 90.0,
                       'humanist-representative': 86.9079,
                       'serif-representative': 84.7685},
 't_cross_stem_edge_width_ratio': {'geometric-representative': 1.0,
                                   'grotesque-representative': 1.0,
                                   'humanist-representative': 1.059846,
                                   'serif-representative': 1.05549},
 't_cross_stem_least_width_ratio': {'geometric-representative': 1.0,
                                    'grotesque-representative': 1.0,
                                    'humanist-representative': 0.87879,
                                    'serif-representative': 0.746597},
 'x_cross_angle_deg': {'geometric-representative': 74.2066,
                       'grotesque-representative': 71.9292,
                       'humanist-representative': 82.8869,
                       'serif-representative': 83.8002},
 'x_cross_density_ratio': {'geometric-representative': 1.385126,
                           'grotesque-representative': 1.412085,
                           'humanist-representative': 1.429995,
                           'serif-representative': 2.10614},
 'x_cross_down_edge_width_ratio': {'geometric-representative': 0.92495,
                                   'grotesque-representative': 0.900993,
                                   'humanist-representative': 0.96063,
                                   'serif-representative': 0.983568},
 'x_cross_down_least_width_ratio': {'geometric-representative': 0.925315,
                                    'grotesque-representative': 0.896363,
                                    'humanist-representative': 0.953213,
                                    'serif-representative': 0.981474},
 'x_cross_up_edge_width_ratio': {'geometric-representative': 0.926721,
                                 'grotesque-representative': 0.897151,
                                 'humanist-representative': 0.990895,
                                 'serif-representative': 0.739119},
 'x_cross_up_least_width_ratio': {'geometric-representative': 0.920729,
                                  'grotesque-representative': 0.903178,
                                  'humanist-representative': 0.964131,
                                  'serif-representative': 0.736616}}


# ---------------------------------------------------------------------------
# one face, and one of our builds
# ---------------------------------------------------------------------------

def _glyph_stem(profile, ch: str) -> Optional[float]:
    if ch.isalpha() and ch.islower():
        return profile.lc_stem
    return profile.cap_stem or None


def read_glyphs(get, stem_of) -> Tuple[Dict[str, object], Dict[str, str]]:
    """Every site and control over one face or build.  ``get(ch)`` gives
    ``(geometry, flattened contours)`` or ``None``; ``stem_of(ch)`` the
    glyph's own stem.  Returns ``(readings, {site: why not read})``."""
    out: Dict[str, object] = {}
    why: Dict[str, str] = {}
    cache: Dict[str, Glyph] = {}
    for prefix, ch, expect, anchor in SITES:
        got = get(ch)
        stem = stem_of(ch)
        if got is None or not stem:
            why[prefix] = "not drawn"
            continue
        gg, contours = got
        if ch not in cache:
            cache[ch] = Glyph(gg, stem)
        try:
            found, reason = read_site(gg, stem, contours, prefix, expect, anchor, cache[ch])
        except (ValueError, np.linalg.LinAlgError) as exc:
            found, reason = None, f"{type(exc).__name__}"
        if found is None:
            why[prefix] = reason
            continue
        out[f"{prefix}_angle_deg"] = round(found["_angle"], 4)
        out[f"_node/{prefix}"] = found["_node"]
        for role, reading in found.items():
            if role.startswith("_"):
                continue
            if "missing" in reading:
                why[f"{prefix}_{role}"] = reading["missing"]
                continue
            if "least" in reading:
                out[f"{prefix}_{role}_least_width_ratio"] = round(reading["least"], 6)
            if expect == "cross" and "at_0.1" in reading:
                out[f"{prefix}_{role}_edge_width_ratio"] = round(reading["at_0.1"], 6)
            for o in OFFSETS:
                if f"at_{o}" in reading:
                    out[f"{prefix}_{role}_at_{o}"] = round(reading[f"at_{o}"], 6)
            if "extent" in reading:
                out[f"{prefix}_{role}_extent"] = round(reading["extent"], 4)
            out[f"{prefix}_{role}_plain_stems"] = round(reading["plain"], 4)
            out[f"_profiles/{prefix}/{role}"] = [
                [[round(float(x), 4) for x in e], [round(float(y), 5) for y in r]]
                for e, r in reading["profiles"]]
    for prefix, ch in CONTROLS:
        got = get(ch)
        stem = stem_of(ch)
        if got is None or not stem:
            continue
        value = read_control(got[0], stem, got[1])
        if value is not None:
            out[f"{prefix}_least_width_ratio"] = round(value, 6)
    return out, why


def measure_face(profile) -> Dict[str, object]:
    """One face's readings: every landed ratio, and (not landed) the profile
    offsets, extents, plain widths and the sites not read with why."""
    def get(ch):
        gg = profile.g(ch)
        if gg is None or gg.bounds is None:
            return None
        x0, y0, x1, y1 = gg.bounds
        if x1 - x0 <= 0 or y1 - y0 <= 0:
            return None
        return gg, gg.contours
    out, why = read_glyphs(get, lambda ch: _glyph_stem(profile, ch))
    for prefix, ch, own in DENSITY_SITES:
        node = out.get(f"_node/{prefix}")
        stem = _glyph_stem(profile, ch) if own else profile.lc_stem
        if node is None or not stem:
            continue
        density = site_density(profile, ch, node, stem)
        if density is not None:
            out[f"{prefix}_density_ratio"] = round(density, 6)
    density = r_root_density(profile)
    if density is not None:
        out[R_ROOT] = round(density, 6)
    density = b_fork_density(profile)
    if density is not None:
        out[B_FORK] = round(density, 6)
    out.update(r_root_place(profile.g("R"), profile.cap_stem, profile.cap))
    for prefix, reason in why.items():
        out[f"{prefix}_not_read"] = reason
    return out


def r_root_density(profile) -> Optional[float]:
    """Section b's junction density where the R's leg leaves its bowl
    (METHOD, "fourth amendment"): the evaluator's window, 1.5 capital stems,
    centred on the ridge meeting nearest the R_leg anchor, over the same
    window on the bowl's ridge at its outer extreme -- the ridge point of
    greatest x at least a stem above the node and a stem below the top --
    which must lie inside the ink box vertically only."""
    import measure_junction_sites as js
    gg = profile.g("R")
    stem = profile.cap_stem
    if gg is None or gg.bounds is None or not stem:
        return None
    x0, y0, x1, y1 = gg.bounds
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return None
    clusters = _clusters(Glyph(gg, stem))
    if not clusters:
        return None
    point = np.array((x0 + R_ROOT_ANCHOR[0] * (x1 - x0), y0 + R_ROOT_ANCHOR[1] * (y1 - y0)))
    best = min(clusters, key=lambda c: float(np.hypot(*(c["pos"] - point))))
    if np.hypot(*(best["pos"] - point)) > ANCHOR_STEMS * stem:
        return None
    node = (float(best["pos"][0]), float(best["pos"][1]))
    side = js.WINDOW_STEMS * stem
    ridge = js._ridge_points(js.skeleton.read(gg)["skeleton"], gg.bounds)
    upper = ridge[(ridge[:, 1] >= node[1] + stem) & (ridge[:, 1] <= y1 - stem)]
    if not len(upper):
        return None
    rx, ry = (float(v) for v in upper[int(np.argmax(upper[:, 0]))])
    if ry - side / 2.0 < y0 or ry + side / 2.0 > y1:
        return None
    den = js._coverage(gg, rx, ry, side)
    if den <= 0.0:
        return None
    return js._coverage(gg, node[0], node[1], side) / den


def r_root_place(gg, stem: float, cap: float) -> Dict[str, object]:
    """Where the R's leg leaves its bowl (METHOD, "sixth amendment"): the
    ridge meeting the fourth amendment's window is centred on, over the ink
    width and the cap height; where the leg's line roots, from the stem's
    centreline in stems; and the census word.  Empty where no node is found."""
    out: Dict[str, object] = {}
    if gg is None or gg.bounds is None or not stem or not cap:
        return out
    x0, y0, x1, y1 = gg.bounds
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return out
    g = Glyph(gg, stem)
    clusters = _clusters(g)
    if not clusters:
        return out
    point = np.array((x0 + R_ROOT_ANCHOR[0] * (x1 - x0), y0 + R_ROOT_ANCHOR[1] * (y1 - y0)))
    best = min(clusters, key=lambda c: float(np.hypot(*(c["pos"] - point))))
    if np.hypot(*(best["pos"] - point)) > ANCHOR_STEMS * stem:
        return out
    node = best["pos"]
    out[R_ROOT_H] = round(float((node[0] - x0) / (x1 - x0)), 6)
    out[R_ROOT_V] = round(float(node[1] / cap), 6)
    legs, returns = [], []
    level = math.cos(math.radians(RETURN_DEG))
    for bi, forward in best["arms"]:
        pts = _arm_points(g, bi, forward, node)
        fit = _direction(pts, stem) if len(pts) else None
        if fit is None:
            continue
        centre, d = fit
        if d[1] < -LEG_DOWN and d[0] > LEG_RIGHT:
            legs.append(fit)
        elif d[0] < -level:
            returns.append(fit)
    if len(legs) != 1:
        out["_R_leg_root_not_read"] = f"{len(legs)} leg arm(s)"
        return out
    centre, d = legs[0]
    root = None
    if len(returns) == 1:
        root = _intersect(centre, d, returns[0][0], returns[0][1])
        out["_R_leg_root_on"] = "return line"
    if root is None:
        t = (node[1] - centre[1]) / d[1]
        root = centre + t * d
        out["_R_leg_root_on"] = "node height"
    out["_R_leg_line_root"] = [round(float(v), 3) for v in root]
    out["_R_leg_line_root_h"] = round(float((root[0] - x0) / (x1 - x0)), 6)
    runs = mw.runs_at(gg, STEM_AT * float(node[1]))
    if not runs or runs[0][1] - runs[0][0] >= STEM_ALONE * stem:
        out["_R_leg_root_not_read"] = "no stem run alone"
        return out
    lo, hi = runs[0]
    out[R_ROOT_GAP] = round(float((root[0] - 0.5 * (lo + hi)) / stem), 6)
    clear = float((root[0] - hi) / stem)
    out["_R_leg_root_clear_stems"] = round(clear, 4)
    out["_R_leg_root_leaves"] = ("stem" if clear <= 0.0 else
                                 "join" if clear <= JOIN_STEMS else "return")
    return out


def b_notch(gg) -> Optional[Tuple[float, float]]:
    """measure_wide's B waist: ``(x, y)`` of the right edge where it comes
    furthest in over the middle 30% of the ink box."""
    x0, y0, x1, y1 = gg.bounds
    h = y1 - y0
    best: Optional[Tuple[float, float]] = None
    for i in range(61):
        y = y0 + h * (0.35 + 0.30 * i / 60)
        r = mw.ink_right(gg, y)
        if r is not None and (best is None or r < best[0]):
            best = (r, y)
    return best


def b_fork_density(profile) -> Optional[float]:
    """Section b's junction density where the B's bowls part (METHOD, "fifth
    amendment"): the evaluator's window, 1.5 capital stems, centred on the
    ridge meeting nearest the point one stem inboard of the waist's notch,
    over the same window on the lower bowl's ridge at its outer extreme --
    the ridge point of greatest x at least a stem below the node and a stem
    above the bottom -- which must lie inside the ink box vertically only."""
    import measure_junction_sites as js
    gg = profile.g("B")
    stem = profile.cap_stem
    if gg is None or gg.bounds is None or not stem:
        return None
    x0, y0, x1, y1 = gg.bounds
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return None
    notch = b_notch(gg)
    if notch is None:
        return None
    clusters = _clusters(Glyph(gg, stem))
    if not clusters:
        return None
    point = np.array((notch[0] - stem, notch[1]))
    best = min(clusters, key=lambda c: float(np.hypot(*(c["pos"] - point))))
    if np.hypot(*(best["pos"] - point)) > ANCHOR_STEMS * stem:
        return None
    node = (float(best["pos"][0]), float(best["pos"][1]))
    side = js.WINDOW_STEMS * stem
    ridge = js._ridge_points(js.skeleton.read(gg)["skeleton"], gg.bounds)
    lower = ridge[(ridge[:, 1] <= node[1] - stem) & (ridge[:, 1] >= y0 + stem)]
    if not len(lower):
        return None
    rx, ry = (float(v) for v in lower[int(np.argmax(lower[:, 0]))])
    if ry - side / 2.0 < y0 or ry + side / 2.0 > y1:
        return None
    den = js._coverage(gg, rx, ry, side)
    if den <= 0.0:
        return None
    return js._coverage(gg, node[0], node[1], side) / den


def site_density(profile, ch: str, node, stem: float) -> Optional[float]:
    """Section b's junction density at a site, read as
    ``tools/measure_junction_sites.py`` reads the plus's: the evaluator's
    1.5-stem window centred on the node, over the same window on the
    skeleton's ridge at its point farthest from every node the glyph carries
    -- its free ends, its meetings and the site's node -- whose window fits
    the ink box.  The node is this probe's: where the two strokes' fitted
    lines cross.  ``stem`` sizes the window (DENSITY_SITES)."""
    import measure_junction_sites as js
    gg = profile.g(ch)
    if gg is None or not stem:
        return None
    x0, y0, x1, y1 = gg.bounds
    graph = js.skeleton.read(gg)
    to_font = lambda h, v: (x0 + h * (x1 - x0), y0 + v * (y1 - y0))
    nodes = ([to_font(h, v) for h, v in graph["ends"]]
             + [to_font(h, v) for h, v in graph["meetings"]] + [tuple(node)])
    side = js.WINDOW_STEMS * stem
    ref = js._reference(gg, graph["skeleton"], nodes, side)
    if ref is None:
        return None
    den = js._coverage(gg, ref[0], ref[1], side)
    if den <= 0.0:
        return None
    return js._coverage(gg, node[0], node[1], side) / den


#: our own builds, read with the same reader (``--ours``)
OURS: Tuple[str, ...] = ("neutral-grotesque", "humanist", "demo-contrast",
                         "test-single-storey", "test-double-storey")
GLYPH_NAMES = {"4": "four", "+": "plus"}


def measure_build(result) -> Tuple[Dict[str, object], Dict[str, str]]:
    """One of our builds' readings, read on its cleaned outlines."""
    def get(ch):
        name = GLYPH_NAMES.get(ch, ch)
        contours = result.outlines.get(name)
        if not contours:
            return None
        geometry = Outline(contours)
        if geometry.bounds is None:
            return None
        return geometry, geometry.contours

    def stem_of(ch):
        glyph = result.resolved.get(GLYPH_NAMES.get(ch, ch))
        return float(glyph.style.stem_width) if glyph is not None else None
    return read_glyphs(get, stem_of)


def build_ours(genome: str, renderer: str = "grotesque", seed: int = 7, **params):
    from phene_type import api
    corpus = api.load_corpus()
    g = api.load_genome(genome)
    if params:
        g = g.with_params(params)
    names = sorted({GLYPH_NAMES.get(ch, ch) for _p, ch, _e, _a in SITES}
                   | {ch for _p, ch in CONTROLS})
    return api.build(corpus, g, renderer=renderer, seed=seed, epoch=0, glyphs=names)


class JunctionInk(probe.Probe):
    """Each stroke's width as it approaches a junction, by stroke kind."""

    module = "measure_junction_ink"
    batch = "junction-ink"
    out = "junction_ink.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("each stroke's width square to its course as it approaches a "
                  "junction, over its own plain run: the stroke ending at a tee "
                  "or branch, the stroke passing through it, and both strokes "
                  "of a crossing, with a plain stem as the control")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        sites = sum(1 for k in row if k.endswith("_least_width_ratio"))
        print(f"  {klass:15s} {sites} reading(s)", flush=True)


PROBE = JunctionInk()
probe.expose(PROBE, globals())


def _ours_main() -> int:
    for genome in OURS:
        result = build_ours(genome)
        out, why = measure_build(result)
        print(f"{genome}/grotesque seed 7")
        for k in LANDED:
            if k in out:
                print(f"  {k:42s} {out[k]:.4f}")
        for prefix, reason in why.items():
            print(f"  {prefix:42s} not read: {reason}")
    return 0


#: the sixth amendment's control and read-back: (name, renderer, genome)
ROOT_OURS: Tuple[Tuple[str, str, str], ...] = (
    ("neutral-grotesque", "grotesque", "neutral-grotesque"),
    ("humanist", "grotesque", "humanist"),
    ("demo-contrast", "grotesque", "demo-contrast"),
    ("test-single-storey", "grotesque", "test-single-storey"),
    ("test-double-storey", "grotesque", "test-double-storey"),
    ("serif-slab", "serif", "serif-slab"),
    ("serif-transitional", "serif",
     os.path.join(probe.ROOT, "genomes", "draft", "serif-transitional.yaml")),
)
#: the control's moved gaps, on the first of ROOT_OURS
ROOT_CONTROL_GAPS = (1.5, 2.5)
#: the dial the R's leg roots by (the shared limb gap until 2026-12-13)
ROOT_DIAL = "cap_roles.junction.bowl_limb_gap"
ROOT_CONTROL_STEMS = 0.10


def read_root_ours(genome: str, renderer: str, seed: int = 7, **params) -> Dict[str, object]:
    """The sixth amendment's readings off one of our builds, with the gap the
    build states and the leg root's own place (``_stated_*``)."""
    from phene_type import api
    corpus = api.load_corpus()
    g = api.load_genome(genome)
    if params:
        g = g.with_params(params)
    result = api.build(corpus, g, renderer=renderer, seed=seed, epoch=0, glyphs=["R"])
    geometry = Outline(result.outlines["R"])
    glyph = result.resolved["R"]
    stem = float(glyph.style.stem_width)
    out = r_root_place(geometry, stem, float(g.metrics["cap_height"]))
    x0, _y0, x1, _y1 = geometry.bounds
    for junction in glyph.junctions:
        if junction.id == "leg.root":
            out["_stated_root_h"] = round((junction.position[0] - x0) / (x1 - x0), 6)
    out["_stated_gap"] = float(g.cap_roles.get("junction", {}).get(
        ROOT_DIAL.rsplit(".", 1)[1], float("nan")))
    return out


def _root_main() -> int:
    """Each sixth-amendment row by class and by serif subclass, the census,
    and the control and read-back on our own builds."""
    import json
    import statistics
    faces = json.loads(open(os.path.join(probe.WIDE, "faces.json")).read())
    sweep = PROBE.sweep()
    groups: Dict[str, List[Dict[str, object]]] = {}
    for label, row in sweep.measures.items():
        klass = sweep.classes[label]
        groups.setdefault(klass, []).append(row)
        if klass == "serif":
            groups.setdefault(f"serif/{faces.get(label, {}).get('style')}", []).append(row)
    for measure in (R_ROOT_H, R_ROOT_V, R_ROOT_GAP, "_R_leg_line_root_h"):
        print(measure)
        for group, rows in sorted(groups.items()):
            vals = sorted(float(r[measure]) for r in rows if measure in r)
            if vals:
                sd = statistics.stdev(vals) if len(vals) > 1 else 0.0
                print(f"  {group:22s} mean {statistics.mean(vals):.4f} sd {sd:.4f} "
                      f"n {len(vals):2d}  {vals[0]:.3f} to {vals[-1]:.3f}")
    print("what the leg leaves (census)")
    for group, rows in sorted(groups.items()):
        words = [r.get("_R_leg_root_leaves") for r in rows]
        read = [w for w in words if w]
        if read:
            print(f"  {group:22s} n {len(read):2d}  " + "  ".join(
                f"{w} {sum(1 for x in read if x == w) / len(read):.2f}"
                for w in ("stem", "join", "return")))
    print("our builds (seed 7)")
    for name, renderer, genome in ROOT_OURS:
        got = read_root_ours(genome, renderer)
        print(f"  {name:20s} {renderer:9s} " + "  ".join(
            f"{k} {got[k]:.4f}" for k in (R_ROOT_H, R_ROOT_V, R_ROOT_GAP,
                                          "_stated_root_h", "_stated_gap")
            if k in got) + f"  leaves {got.get('_R_leg_root_leaves')}")
    name, renderer, genome = ROOT_OURS[0]
    print(f"control: {name}, the gap moved")
    for gap in ROOT_CONTROL_GAPS:
        got = read_root_ours(genome, renderer, **{ROOT_DIAL: gap})
        miss = float(got.get(R_ROOT_GAP, float("nan"))) - gap
        print(f"  gap {gap:.2f}: reads {got.get(R_ROOT_GAP)}  miss {miss:+.4f} "
              f"({'within' if abs(miss) <= ROOT_CONTROL_STEMS else 'OUTSIDE'} "
              f"{ROOT_CONTROL_STEMS} stems)")
    return 0


if __name__ == "__main__":
    if "--ours" in sys.argv:
        raise SystemExit(_ours_main())
    if "--root" in sys.argv:
        raise SystemExit(_root_main())
    raise SystemExit(PROBE.main())
