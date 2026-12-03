#!/usr/bin/env python3
"""Official probe: section b's junction density where only TWO strokes meet.

What this probe is for
----------------------
TEST-PLAN section b reads, at every junction of a built glyph, the ink
coverage of a square window 1.5 of the glyph's own stems on a side centred on
the junction, over the same window on a plain run of stroke, and holds the
ratio to a band per junction kind.  Where three or more strokes meet the
plain run is the through-stroke and the band (branch, tee) was read on the
population's n m h u (``tools/measure_refs.py``).  Where only TWO strokes
meet -- a joint, a tangent, a vertex, an apex -- neither is the
through-stroke: the evaluator takes the LONGER, and the bands were never
read with a repeatable method (the joint/tangent floor is the lowest of six
readings on three early faces, its ceiling copied from the branch band, the
vertex/apex band and the hard cap rationale only).  Where a full-weight stem
meets a stroke the contrast axis has thinned and the thin one is the longer,
the longer-stroke reading rises although the meeting carries no extra ink.

This probe reads section b's window at two-stroke meetings on the 72 faces,
with the reference taken under every candidate rule on the same face, so the
rule is chosen from the data and the bands for joint, tangent, vertex and
apex are the population's own, set by a rule stated here first.

The instrument is the ridge (``tools/skeleton.py``'s thinning, at twice its
resolution), read as a graph; a site is located on it without a description
-- the corner where two straight runs meet, where their fitted centrelines
cross; the point where a straight stem's ridge leaves its line -- and it was
validated on our own builds' outlines against the junctions the resolver
declares before the population was read (METHOD, "the validation").

Pre-registration
----------------
``METHOD`` is the pre-registration document, written and committed before
the population run; ``LANDED`` names every row, ``DOMAINS`` types them and
``EXPECTED`` is the reproduction guard's table over the replication set (one
medoid per style class, addressed by ROLE and never by face name), filled
from the first run of this code over that set.

    python tools/measure_two_stroke_junctions.py --check   # reproduction guard
    python tools/measure_two_stroke_junctions.py           # -> two_stroke_junctions.json

The rows reach ``verdicts.json`` through ``tools/regenerate_evidence.py``.
"""
from __future__ import annotations

import math
import os
import sys
from typing import Dict, List, Optional, Tuple

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import probe                                          # noqa: E402
import measure_wide as mw                             # noqa: E402
import skeleton                                       # noqa: E402
from measure_asterisk import WINDOW_STEMS            # noqa: E402  section b's own window

#: scanlines across one window: the asterisk reader's 64 leave up to 0.007
#: of coverage at a window crossed by a horizontal edge (half a line of
#: 1.5 stems / 64), which is the size of the differences this probe reads
WINDOW_LINES = 256

_NEIGHBOURS = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))

#: a free-end branch is a spur of the thinning, not a stroke, when it is
#: shorter than SPUR_SHORT inscribed radii of the ink at its meeting (a
#: square corner's spur reaches 0.41 r, a serif's stub about one r), or when
#: it narrows to a point -- the radius at its free end under SPUR_TIP of the
#: meeting's -- within SPUR_LONG radii (a tip of opening angle a reaches
#: r (1 / sin(a / 2) - 1) past the meeting, 2.9 r at 30 degrees)
SPUR_SHORT, SPUR_TIP, SPUR_LONG = 1.5, 0.5, 4.0
#: a corner: the ridge's direction over this many stems either side of a point
#: turns by more than CORNER_DEG
CORNER_SPAN_STEMS = 0.75
CORNER_DEG = 50.0
#: an arm's line is fitted to its ridge between these many stems from the site
FIT_FROM_STEMS, FIT_TO_STEMS = 0.5, 2.0
#: the least span of ridge a line may be fitted to
FIT_MIN_STEMS = 0.3
#: two arms closer than this in direction do not make a corner, and two that
#: meet at less than it are not read: the site's error from a unit's offset of
#: either ridge grows as 1 / sin(angle)
MIN_CORNER_DEG = 25.0
#: an arm is curved, and its tangent at the corner is read off a parabola,
#: when the parabola's sag exceeds this share of the fitted span
CURVED_SAG = 0.01
#: a turn: where the ridge leaves the stem's line by this many stems
TURN_DEVIATION_STEMS = 0.05
#: a meeting is passed straight through by the arm whose direction continues
#: within this many degrees
THROUGH_DEG = 30.0
#: an arm is straight when its ridge stands off its chord by less than this
#: share of the chord
STRAIGHT_SAG = 0.04

RULES = ("longer", "heavier", "straight", "mean")

#: sites whose rows land but which the validation on our own builds does not
#: support, kept out of the bands and the rule (METHOD, "the validation's
#: result")
EXCLUDED = ("seven_corner",)

#: the raster's long side, in pixels: twice tools/skeleton.py's, because a
#: corner's window moves by about 0.005 of coverage per font unit and the
#: site is wanted to a unit (two pixels at 300 on a capital)
STEPS = 600


# ---------------------------------------------------------------------------
# the ridge as a graph
# ---------------------------------------------------------------------------

class Ridge:
    """One glyph's thinned ridge: pixels, nodes, branches, in font units."""

    def __init__(self, gg, stem: float, size: int = STEPS):
        self.gg = gg
        x0, y0, x1, y1 = gg.bounds
        w, h = x1 - x0, y1 - y0
        self.s = (size - 8) / max(w, h)
        self.img = skeleton.raster(gg, size)
        self.skel = skeleton.thin(self.img)
        self.H, self.W = self.skel.shape
        self.stem_px = stem * self.s
        self._build()

    # -- coordinates ------------------------------------------------------
    def font(self, rc) -> Tuple[float, float]:
        x0, y0, _x1, _y1 = self.gg.bounds
        r, c = rc
        # skeleton.raster inks column c for x in [x0 + (c - 4) / s, ...) by
        # truncation, so a run's middle column stands half a pixel left of
        # the run's middle: c - 3 undoes it; row r is the scanline itself
        return (x0 + (c - 3.0) / self.s, y0 + (self.H - 4 - r) / self.s)

    def font_path(self, path) -> np.ndarray:
        return np.array([self.font(p) for p in path], dtype=float)

    # -- graph ------------------------------------------------------------
    def _around(self, p):
        r, c = p
        out = []
        for dr, dc in _NEIGHBOURS:
            q = (r + dr, c + dc)
            if 0 <= q[0] < self.H and 0 <= q[1] < self.W and self.skel[q]:
                out.append(q)
        return out

    def _build(self) -> None:
        """Nodes and branches.  A meeting is its crossing-3 pixels and every
        ridge pixel touching them (so a staircase beside a meeting is not read
        as a second branch); an end is its crossing-1 pixel.  With the nodes
        taken out, every remaining eight-connected piece of ridge is one
        branch, ordered from the node it touches first by its distance along
        the ridge."""
        p = self.skel.astype(np.uint8)
        cross = np.zeros_like(p)
        cross[1:-1, 1:-1] = skeleton._crossing(p)
        ends = [tuple(int(v) for v in q) for q in np.argwhere((p == 1) & (cross == 1))]
        meets = [tuple(int(v) for v in q) for q in np.argwhere((p == 1) & (cross >= 3))]
        label: Dict[Tuple[int, int], int] = {}
        nodes: List[Dict] = []
        for q in meets:
            near = [label[a] for a in self._around(q) if a in label]
            near += [i for i, n in enumerate(nodes)
                     if any(abs(q[0] - a[0]) <= 2 and abs(q[1] - a[1]) <= 2 for a in n["px"])]
            if near:
                i = near[0]
                nodes[i]["px"].append(q)
                label[q] = i
            else:
                label[q] = len(nodes)
                nodes.append({"kind": "meet", "px": [q]})
        for i, n in enumerate(list(nodes)):
            for q in list(n["px"]):
                for a in self._around(q):
                    if a not in label:
                        label[a] = i
                        n["px"].append(a)
        for q in ends:
            if q in label:
                continue
            label[q] = len(nodes)
            nodes.append({"kind": "end", "px": [q]})
        self.nodes = nodes
        self.label = label
        rest = {tuple(int(v) for v in q) for q in np.argwhere(p == 1)} - set(label)
        branches: List[Dict] = []
        while rest:
            seed = rest.pop()
            comp = {seed}
            stack = [seed]
            while stack:
                q = stack.pop()
                for a in self._around(q):
                    if a in rest:
                        rest.discard(a)
                        comp.add(a)
                        stack.append(a)
            touch = []
            for q in comp:
                for a in self._around(q):
                    if a in label:
                        touch.append((label[a], q, a))
            ids = sorted({t[0] for t in touch})
            if not ids:
                continue                       # a closed ring with no node
            first = min((t for t in touch if t[0] == ids[0]), key=lambda t: t[1])
            # order the piece by ridge distance from the pixel touching node a
            dist = {first[1]: 0}
            queue = [first[1]]
            for q in queue:
                for a in self._around(q):
                    if a in comp and a not in dist:
                        dist[a] = dist[q] + 1
                        queue.append(a)
            order = sorted(comp, key=lambda q: (dist.get(q, 1 << 30), q))
            last = order[-1]
            ends_b = [t for t in touch if t[1] == last and t[0] != first[0]] or \
                [t for t in touch if t[1] == last] or \
                [max(touch, key=lambda t: dist.get(t[1], 0))]
            b_node, _q, b_px = ends_b[0]
            branches.append({"a": first[0], "b": b_node,
                             "path": [first[2]] + order + [b_px]})
        # two nodes touching directly (a meeting beside an end) make a branch
        # of no length; nothing measures on it, so it is left out
        self.branches = branches
        self._prune()

    @staticmethod
    def length(path) -> float:
        return float(sum(math.dist(a, b) for a, b in zip(path, path[1:])))

    def degree(self, i: int) -> int:
        return sum((b["a"] == i) + (b["b"] == i) for b in self.branches)

    def radius(self, pixels) -> float:
        """The ink's inscribed radius at a node, in pixels: the distance from
        the node's pixels to the nearest edge pixel, the largest of them."""
        if not len(self._edge):
            return 0.0
        best = 0.0
        for r, c in pixels:
            d = np.min(np.hypot(self._edge[:, 0] - r, self._edge[:, 1] - c))
            best = max(best, float(d))
        return best

    def _prune(self) -> None:
        """Remove short free-end spurs; dissolve meetings left with two branches."""
        inside = self.img
        edge = np.zeros_like(inside)
        edge[1:-1, 1:-1] = inside[1:-1, 1:-1] & ~(inside[:-2, 1:-1] & inside[2:, 1:-1]
                                                  & inside[1:-1, :-2] & inside[1:-1, 2:])
        self._edge = np.argwhere(edge).astype(float)
        changed = True
        while changed:
            changed = False
            for b in list(self.branches):
                ka, kb = self.nodes[b["a"]]["kind"], self.nodes[b["b"]]["kind"]
                if b["a"] == b["b"]:
                    continue
                end, meet = (b["a"], b["b"]) if ka == "end" else (b["b"], b["a"])
                if self.nodes[end]["kind"] != "end" or self.nodes[meet]["kind"] != "meet":
                    continue
                if self.degree(meet) < 3:
                    continue
                length = self.length(b["path"])
                r_meet = self.radius(self.nodes[meet]["px"])
                r_end = self.radius(self.nodes[end]["px"])
                if not (length < SPUR_SHORT * r_meet
                        or (r_end < SPUR_TIP * r_meet and length < SPUR_LONG * r_meet)):
                    continue
                self.branches.remove(b)
                self.nodes[end]["kind"] = "gone"
                changed = True
            for i, n in enumerate(self.nodes):
                if n["kind"] != "meet":
                    continue
                touching = [b for b in self.branches if i in (b["a"], b["b"])]
                if len(touching) == 2 and touching[0] is not touching[1] \
                        and not (touching[0]["a"] == touching[0]["b"]):
                    one, two = touching
                    p1 = one["path"] if one["b"] == i else one["path"][::-1]
                    p2 = two["path"] if two["a"] == i else two["path"][::-1]
                    a = one["a"] if one["b"] == i else one["b"]
                    b2 = two["b"] if two["a"] == i else two["a"]
                    self.branches.remove(one)
                    self.branches.remove(two)
                    self.branches.append({"a": a, "b": b2, "path": p1 + p2[1:]})
                    n["kind"] = "gone"
                    changed = True
                elif len(touching) == 1 and touching[0]["a"] != touching[0]["b"]:
                    n["kind"] = "end"
                    changed = True

    # -- corners ----------------------------------------------------------
    def corners(self, path) -> List[int]:
        """Indices on ``path`` where the ridge turns by more than CORNER_DEG."""
        pts = np.array(path, dtype=float)
        if len(pts) < 3:
            return []
        arc = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])
        span = CORNER_SPAN_STEMS * self.stem_px
        turn = np.zeros(len(pts))
        for i in range(len(pts)):
            if arc[i] < span * 0.67 or arc[-1] - arc[i] < span * 0.67:
                continue
            j = int(np.searchsorted(arc, arc[i] - span))
            k = int(np.searchsorted(arc, arc[i] + span))
            k = min(k, len(pts) - 1)
            a = pts[i] - pts[j]
            b = pts[k] - pts[i]
            na, nb = np.hypot(*a), np.hypot(*b)
            if na == 0 or nb == 0:
                continue
            turn[i] = math.degrees(math.acos(max(-1.0, min(1.0, float(a @ b) / (na * nb)))))
        out = []
        i = 0
        while i < len(pts):
            if turn[i] > CORNER_DEG:
                j = i
                while j + 1 < len(pts) and turn[j + 1] > CORNER_DEG:
                    j += 1
                out.append(int(i + np.argmax(turn[i:j + 1])))
                i = j + 1
            else:
                i += 1
        # a rounded or cut corner reads as two bends close together: one corner
        merged: List[List[int]] = []
        for k in out:
            if merged and arc[k] - arc[merged[-1][-1]] < self.stem_px:
                merged[-1].append(k)
            else:
                merged.append([k])
        return [int(np.searchsorted(arc, 0.5 * (arc[g[0]] + arc[g[-1]]))) for g in merged]


# ---------------------------------------------------------------------------
# the sites
# ---------------------------------------------------------------------------

#: ``(row prefix, character, kind, how, where)``.  ``how`` is ``corner`` (two
#: straight-ish arms meeting at an angle: the site is where their fitted
#: centrelines cross, the ridge's corner nearest ``where`` located first) or
#: ``turn`` (a straight stem running smoothly into a curve: ``where`` is
#: ``(dir, hx, vy)``, the stem's far node being the node nearest that point of
#: the ink box with a branch leaving it ``dir``, and the site is where the
#: ridge along that branch leaves the stem's line).
#: A fourth member ``"tail"`` asks that the curve run on to a free end with no
#: bend (the single-storey g's tail, not the double-storey's link).
#: ``where`` points are fractions of the ink box, (0, 0) its bottom left.
SITES: Tuple[Tuple[str, str, str, str, tuple], ...] = (
    # joints: a straight stroke's end meets another's end at a corner
    ("L_heel", "L", "joint", "corner", (0.0, 0.0)),
    ("E_top", "E", "joint", "corner", (0.0, 1.0)),
    ("E_heel", "E", "joint", "corner", (0.0, 0.0)),
    ("F_top", "F", "joint", "corner", (0.0, 1.0)),
    ("bracketleft_top", "[", "joint", "corner", (0.0, 1.0)),
    ("bracketleft_heel", "[", "joint", "corner", (0.0, 0.0)),
    ("bracketright_top", "]", "joint", "corner", (1.0, 1.0)),
    ("bracketright_heel", "]", "joint", "corner", (1.0, 0.0)),
    ("seven_corner", "7", "joint", "corner", (1.0, 1.0)),
    ("five_corner", "5", "joint", "corner", (0.0, 1.0)),
    ("one_top", "1", "joint", "corner", (1.0, 1.0)),
    ("Z_top", "Z", "joint", "corner", (1.0, 1.0)),
    ("Z_heel", "Z", "joint", "corner", (0.0, 0.0)),
    ("z_top", "z", "joint", "corner", (1.0, 1.0)),
    ("z_heel", "z", "joint", "corner", (0.0, 0.0)),
    ("N_top", "N", "joint", "corner", (0.0, 1.0)),
    ("N_foot", "N", "joint", "corner", (1.0, 0.0)),
    # third amendment (2026-12-02): corners the builds' evaluator reads
    ("two_heel", "2", "joint", "corner", (0.0, 0.0)),
    ("four_bar_left", "4", "joint", "corner", (0.0, 0.3)),
    ("four_stem_top", "4", "joint", "corner", (0.7, 1.0)),
    ("five_shoulder", "5", "joint", "corner", (0.15, 0.55)),
    ("G_spur", "G", "joint", "corner", (0.95, 0.45)),
    ("a_stem_top", "a", "joint", "turn", ("up", 0.85, 0.5)),
    # tangents: a straight stem runs smoothly into a curve
    ("U_spring_left", "U", "tangent", "turn", ("down", 0.0, 1.0)),
    ("U_spring_right", "U", "tangent", "turn", ("down", 1.0, 1.0)),
    ("J_turn", "J", "tangent", "turn", ("down", 1.0, 1.0)),
    ("j_turn", "j", "tangent", "turn", ("down", 1.0, 0.7)),
    ("t_turn", "t", "tangent", "turn", ("down", 0.5, 0.7)),
    ("f_turn", "f", "tangent", "turn", ("up", 0.5, 0.5)),
    ("g_turn", "g", "tangent", "turn", ("down", 1.0, 0.4, "tail")),
    # third amendment: a stroke running on where its description changes
    # segment (a curve running on into a curve)
    ("question_tail_top", "?", "tangent", "extreme", (1.0, 0.75)),
    ("ampersand_crown", "&", "tangent", "extreme", (0.4, 1.0)),
    # vertices and apexes: two diagonals meet at a point
    ("v_vertex", "v", "vertex", "corner", (0.5, 0.0)),
    ("V_vertex", "V", "vertex", "corner", (0.5, 0.0)),
    ("w_vertex_left", "w", "vertex", "corner", (0.25, 0.0)),
    ("w_vertex_right", "w", "vertex", "corner", (0.75, 0.0)),
    ("W_vertex_left", "W", "vertex", "corner", (0.25, 0.0)),
    ("W_vertex_right", "W", "vertex", "corner", (0.75, 0.0)),
    ("M_vertex", "M", "vertex", "corner", (0.5, 0.0)),
    ("less_vertex", "<", "vertex", "corner", (0.0, 0.5)),
    ("greater_vertex", ">", "vertex", "corner", (1.0, 0.5)),
    ("A_apex", "A", "apex", "corner", (0.5, 1.0)),
    ("w_apex", "w", "apex", "corner", (0.5, 1.0)),
    ("W_apex", "W", "apex", "corner", (0.5, 1.0)),
    ("asciicircum_apex", "^", "apex", "corner", (0.5, 1.0)),
)


def _glyph_stem(profile, ch: str) -> Optional[float]:
    """Section b's 'the glyph's own stem': lowercase letters the lowercase
    stem, everything else (capitals, figures, marks) the capital stem."""
    if ch.isalpha() and ch.islower():
        return profile.lc_stem
    return profile.cap_stem or None


def _overshoot(profile) -> float:
    """How far the face's o reaches under the baseline (section b's band)."""
    gg = profile.g("o")
    if gg is None or gg.bounds is None:
        return 0.0
    return max(0.0, -float(gg.bounds[1]))


def _coverage(gg, centre, side: float, band: Tuple[float, float]) -> float:
    """Section b's band-normalised window coverage, read on 64 scanlines."""
    cx, cy = centre
    x0, x1 = cx - side / 2.0, cx + side / 2.0
    y0, y1 = cy - side / 2.0, cy + side / 2.0
    total = 0.0
    for i in range(WINDOW_LINES):
        y = y0 + side * (i + 0.5) / WINDOW_LINES
        total += sum(max(0.0, min(hi, x1) - max(lo, x0)) for lo, hi in gg.h_runs(y))
    mean = total / (side * WINDOW_LINES)
    inside = (min(y1, band[1]) - max(y0, band[0])) / side
    return mean / min(max(inside, 1e-6), 1.0)


def _fit_line(pts: np.ndarray):
    """``(point, unit direction)`` of the principal axis of ``pts``."""
    centre = pts.mean(axis=0)
    _u, _s, vt = np.linalg.svd(pts - centre, full_matrices=False)
    return centre, vt[0]


def _arc(path) -> np.ndarray:
    pts = np.array(path, dtype=float)
    if len(pts) < 2:
        return np.zeros(len(pts))
    return np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])


def _intersect(p1, d1, p2, d2):
    m = np.array([d1, -d2]).T
    try:
        t = np.linalg.solve(m, p2 - p1)
    except np.linalg.LinAlgError:
        return None
    return p1 + t[0] * d1


def _tangent_at(centre, d, pts, near):
    """``(point, direction)`` of the parabola fitted to ``pts`` in the frame
    of the line (``centre``, ``d``), at the abscissa of ``near``.  A parabola
    whose sag over the fitted span is under CURVED_SAG stems' worth of the
    span is taken as the line itself."""
    normal = np.array([-d[1], d[0]])
    u = (pts - centre) @ d
    v = (pts - centre) @ normal
    if len(u) < 6 or np.ptp(u) <= 0:
        return centre, d
    c2, c1, c0 = np.polyfit(u, v, 2)
    span = float(np.ptp(u))
    if abs(c2) * span * span / 4.0 < CURVED_SAG * span:
        return centre, d
    un = float((np.asarray(near) - centre) @ d)
    point = centre + un * d + (c0 + c1 * un + c2 * un * un) * normal
    tangent = d + (c1 + 2.0 * c2 * un) * normal
    return point, tangent / np.hypot(*tangent)


class Glyph:
    """One character's ridge, its nodes in font units, and its arms."""

    def __init__(self, gg, stem: float):
        self.gg = gg
        self.stem = stem
        self.r = Ridge(gg, stem)
        r = self.r
        # corners on every branch, as (branch index, path index)
        self.corner_at = {i: r.corners(b["path"]) for i, b in enumerate(r.branches)}
        live = {b["a"] for b in r.branches} | {b["b"] for b in r.branches}
        self.meet_pts = [np.mean([r.font(p) for p in r.nodes[i]["px"]], axis=0)
                         for i in sorted(live) if r.nodes[i]["kind"] == "meet"]
        self.end_pts = [self._extended_end(i) for i in sorted(live)
                        if r.nodes[i]["kind"] == "end"]
        self.corner_pts = [np.array(r.font(r.branches[i]["path"][k]))
                           for i, ks in self.corner_at.items() for k in ks]
        self.sites: List[np.ndarray] = []

    def _extended_end(self, i: int) -> np.ndarray:
        """A free end carried along its ridge to the ink's edge (the stroke's
        own end, where a centreline terminal stands)."""
        r = self.r
        px = r.nodes[i]["px"][0]
        branch = next((b for b in r.branches if i in (b["a"], b["b"])), None)
        end = np.array(r.font(px))
        if branch is None:
            return end
        path = branch["path"] if branch["a"] == i else branch["path"][::-1]
        arc = _arc(path)
        k = int(np.searchsorted(arc, 0.5 * r.stem_px))
        k = min(max(k, 1), len(path) - 1)
        back = np.array(r.font(path[k]))
        d = end - back
        n = np.hypot(*d)
        if n == 0:
            return end
        d = d / n
        step = 0.5 / r.s
        point = end.copy()
        for _ in range(int(self.stem / step) + 1):
            nxt = point + d * step
            row = int(round(r.H - 4 - (nxt[1] - self.gg.bounds[1]) * r.s))
            col = int(round((nxt[0] - self.gg.bounds[0]) * r.s + 3.0))
            if not (0 <= row < r.H and 0 <= col < r.W) or not r.img[row, col]:
                break
            point = nxt
        return point

    def nodes(self) -> List[np.ndarray]:
        return self.end_pts + self.meet_pts + self.corner_pts + self.sites

    # -- arms -------------------------------------------------------------
    def arm(self, bi: int, k: int, forward: bool) -> List[Tuple[int, int]]:
        """Ridge pixels from index ``k`` of branch ``bi`` toward one of its
        ends, stopping at the next corner, then carried straight through any
        meeting it reaches (THROUGH_DEG), each further branch cut at its own
        first corner."""
        r = self.r
        b = r.branches[bi]
        path = b["path"]
        cs = self.corner_at[bi]
        if forward:
            nxt = [c for c in cs if c > k]
            stop = nxt[0] if nxt else len(path) - 1
            out = path[k:stop + 1]
            node = None if nxt else b["b"]
        else:
            nxt = [c for c in cs if c < k]
            stop = nxt[-1] if nxt else 0
            out = path[stop:k + 1][::-1]
            node = None if nxt else b["a"]
        return self._through(out, node, {bi})

    def _direction(self, path, from_start: bool) -> Optional[np.ndarray]:
        """The ridge's direction over 0.25-1.25 stems from one end, pointing
        away from that end, in font orientation."""
        pts = self.r.font_path(path if from_start else path[::-1])
        arc = _arc([tuple(p) for p in pts])
        lo, hi = 0.25 * self.stem, 1.25 * self.stem
        sel = pts[(arc >= lo) & (arc <= hi)]
        if len(sel) < 4:
            return None
        _c, d = _fit_line(sel)
        if d @ (sel[-1] - sel[0]) < 0:
            d = -d
        return d

    def _through(self, out, node, used) -> List[Tuple[int, int]]:
        r = self.r
        while node is not None and r.nodes[node]["kind"] == "meet":
            arriving = self._direction(out, from_start=False)
            if arriving is None:
                break
            arriving = -arriving              # pointing INTO the meeting
            best = None
            for bi, b in enumerate(r.branches):
                if bi in used or node not in (b["a"], b["b"]):
                    continue
                forward = b["a"] == node
                path = b["path"] if forward else b["path"][::-1]
                leaving = self._direction(path, from_start=True)
                if leaving is None:
                    continue
                angle = math.degrees(math.acos(max(-1.0, min(1.0, float(arriving @ leaving)))))
                if best is None or angle < best[0]:
                    best = (angle, bi, forward)
            if best is None or best[0] > THROUGH_DEG:
                break
            _a, bi, forward = best
            used.add(bi)
            b = r.branches[bi]
            cs = self.corner_at[bi]
            if forward:
                stop = cs[0] if cs else len(b["path"]) - 1
                piece = b["path"][:stop + 1]
                node = None if cs else b["b"]
            else:
                stop = cs[-1] if cs else 0
                piece = b["path"][stop:][::-1]
                node = None if cs else b["a"]
            out = out + piece[1:]
        return out

    def cut(self, arm, sites) -> list:
        """The arm up to the first other site of the glyph it passes (within
        a quarter stem): a site is a node, and a stroke ends at its nodes."""
        if not sites or len(arm) < 3:
            return arm
        pts = self.r.font_path(arm)
        stop = len(arm)
        for s in sites:
            d = np.hypot(pts[:, 0] - s[0], pts[:, 1] - s[1])
            k = int(np.argmin(d))
            if k > 0 and d[k] < 0.25 * self.stem:
                stop = min(stop, k + 1)
        return arm[:stop]

    def straight(self, arm) -> bool:
        pts = self.r.font_path(arm)
        if len(pts) < 3:
            return True
        chord = pts[-1] - pts[0]
        n = np.hypot(*chord)
        if n == 0:
            return False
        normal = np.array([-chord[1], chord[0]]) / n
        sag = np.max(np.abs((pts - pts[0]) @ normal))
        return bool(sag / n < STRAIGHT_SAG)

    def arm_length(self, arm) -> float:
        pts = self.r.font_path(arm)
        length = float(np.sum(np.hypot(*np.diff(pts, axis=0).T))) if len(pts) > 1 else 0.0
        # a free end is the stroke's end only at the ink's edge
        for e in self.end_pts:
            if np.hypot(*(pts[-1] - e)) < self.stem:
                length += float(np.hypot(*(pts[-1] - e)))
                break
        return length

    def reference(self, arm, site) -> Optional[np.ndarray]:
        """The arm's point farthest from every node of the glyph."""
        pts = self.r.font_path(arm)
        nodes = self.nodes() + [np.asarray(site)]
        best = None
        for p in pts:
            clear = min(float(np.hypot(*(p - n))) for n in nodes)
            if best is None or clear > best[0]:
                best = (clear, p)
        return None if best is None else best[1]

    # -- locating ---------------------------------------------------------
    def nearest(self, point) -> Optional[Tuple[int, int]]:
        best = None
        for bi, b in enumerate(self.r.branches):
            pts = self.r.font_path(b["path"])
            d = np.hypot(pts[:, 0] - point[0], pts[:, 1] - point[1])
            k = int(np.argmin(d))
            if best is None or d[k] < best[0]:
                best = (float(d[k]), bi, k)
        return None if best is None else (best[1], best[2])

    def _corner_lines(self, a1, a2, angle):
        """A line fitted to each arm's ridge, pointing away from the corner.

        With no ``angle`` the fit runs FIT_FROM to FIT_TO stems out; with the
        corner's angle it starts a half-stem over tan(angle / 2) out, plus a
        quarter stem, and runs a stem and a half."""
        lines = []
        for arm in (a1, a2):
            pts = self.r.font_path(arm)
            arc = _arc([tuple(p) for p in pts])
            top = arc[-1] - 0.15 * self.stem
            if angle is None:
                lo = FIT_FROM_STEMS * self.stem
                hi = min(FIT_TO_STEMS * self.stem, top)
            else:
                half = math.radians(max(angle, MIN_CORNER_DEG)) / 2.0
                lo = (0.5 / math.tan(half) + 0.25) * self.stem
                hi = min(lo + 1.5 * self.stem, top)
                if hi - lo < FIT_MIN_STEMS * self.stem:
                    lo = max(FIT_FROM_STEMS * self.stem, hi - FIT_MIN_STEMS * self.stem)
            if hi - lo < FIT_MIN_STEMS * self.stem:
                return None
            sel = pts[(arc >= lo) & (arc <= hi)]
            if len(sel) < 4:
                return None
            centre, d = _fit_line(sel)
            if d @ (sel[-1] - sel[0]) < 0:
                d = -d
            lines.append((centre, d, sel))
        return lines

    def _spur_corners(self):
        """Meetings that are corners carrying a spur: three branches, one of
        them a free end shorter than SPUR_LONG inscribed radii (the ridge's
        reach into a cut or blunt corner the pruning kept).  Yields
        ``(position, spur branch, (branch, forward), (branch, forward))``."""
        r = self.r
        for i, n in enumerate(r.nodes):
            if n["kind"] != "meet":
                continue
            touching = [bi for bi, b in enumerate(r.branches) if i in (b["a"], b["b"])]
            if len(touching) != 3:
                continue
            radius = r.radius(n["px"])
            spurs = []
            for bi in touching:
                b = r.branches[bi]
                other = b["b"] if b["a"] == i else b["a"]
                if r.nodes[other]["kind"] == "end" and r.length(b["path"]) < SPUR_LONG * radius:
                    spurs.append(bi)
            if len(spurs) != 1:
                continue
            arms = [(bi, r.branches[bi]["a"] == i) for bi in touching if bi != spurs[0]]
            yield (np.mean([r.font(p) for p in n["px"]], axis=0), spurs[0], arms[0], arms[1])

    def _arm_from_node(self, bi: int, forward: bool) -> List[Tuple[int, int]]:
        b = self.r.branches[bi]
        k = 0 if forward else len(b["path"]) - 1
        return self.arm(bi, k, forward)

    def locate_corner(self, where):
        x0, y0, x1, y1 = self.gg.bounds
        anchor = (x0 + where[0] * (x1 - x0), y0 + where[1] * (y1 - y0))
        hit = self.nearest(anchor)
        if hit is None:
            return None
        bi, k = hit
        path = self.r.branches[bi]["path"]
        here = np.array(self.r.font(path[k]))
        # candidates: a bend on the branch nearest the anchor, or a meeting
        # carrying a spur within reach of it
        best = None
        for c in self.corner_at[bi]:
            dist = float(np.hypot(*(np.array(self.r.font(path[c])) - here)))
            if best is None or dist < best[0]:
                best = (dist, "bend", c)
        for pos, spur, arm1, arm2 in self._spur_corners():
            dist = float(np.hypot(*(pos - here)))
            if best is None or dist < best[0]:
                best = (dist, "spur", (arm1, arm2))
        if best is None or best[0] > 1.5 * self.stem:
            return None
        if best[1] == "bend":
            a1 = self.arm(bi, best[2], forward=False)
            a2 = self.arm(bi, best[2], forward=True)
        else:
            (b1, f1), (b2, f2) = best[2]
            a1 = self._arm_from_node(b1, f1)
            a2 = self._arm_from_node(b2, f2)
        lines = self._corner_lines(a1, a2, None)
        if lines is None:
            return None
        angle = math.degrees(math.acos(max(-1.0, min(1.0, float(lines[0][1] @ lines[1][1])))))
        # the ridge bends off the centrelines within about a half-stem over
        # tan(half the angle) of the corner: fit beyond that
        lines = self._corner_lines(a1, a2, angle) or lines
        (p1, d1, s1), (p2, d2, s2) = lines
        angle = math.degrees(math.acos(max(-1.0, min(1.0, float(d1 @ d2)))))
        if angle > 180.0 - MIN_CORNER_DEG or angle < MIN_CORNER_DEG:
            return None
        site = _intersect(p1, d1, p2, d2)
        if site is None:
            return None
        # a curved arm (the 7's leg): its tangent where it reaches the corner,
        # from a parabola fitted in the line's own frame, replaces the chord
        for _round in range(3):
            t1 = _tangent_at(p1, d1, s1, site)
            t2 = _tangent_at(p2, d2, s2, site)
            nxt = _intersect(t1[0], t1[1], t2[0], t2[1])
            if nxt is None:
                break
            site = nxt
        bisector = d1 + d2
        self.last_corner = (bisector / np.hypot(*bisector), angle)
        return site, a1, a2

    def locate_extreme(self, where):
        """A site on a smooth run: the ridge point nearest ``where``'s point
        of the ink box (the ampersand's crown, the question mark's tail top),
        the arms the ridge on either side to the next bend or node."""
        x0, y0, x1, y1 = self.gg.bounds
        anchor = (x0 + where[0] * (x1 - x0), y0 + where[1] * (y1 - y0))
        hit = self.nearest(anchor)
        if hit is None:
            return None
        bi, k = hit
        path = self.r.branches[bi]["path"]
        if k < 2 or k > len(path) - 3:
            return None
        site = np.array(self.r.font(path[k]))
        return site, self.arm(bi, k, forward=False), self.arm(bi, k, forward=True)

    def locate_turn(self, where):
        """The stem's far node is the node (an end or a meeting) nearest the
        ``where`` point that has a branch leaving it in ``where``'s direction
        (within 45 degrees of plumb); nodes are tried nearest first until one
        yields a turn."""
        r = self.r
        x0, y0, x1, y1 = self.gg.bounds
        want = -1.0 if where[0] == "down" else 1.0
        anchor = np.array((x0 + where[1] * (x1 - x0), y0 + where[2] * (y1 - y0)))
        live = {b["a"] for b in r.branches} | {b["b"] for b in r.branches}
        cands = [i for i in live if r.nodes[i]["kind"] in ("end", "meet")]

        def pos(i):
            return np.mean([r.font(p) for p in r.nodes[i]["px"]], axis=0)
        # every way a stem may begin: a node's branch, or either side of a bend
        starts = []
        for node in cands:
            for bi, b in enumerate(r.branches):
                if node in (b["a"], b["b"]) and b["a"] != b["b"]:
                    starts.append((float(np.hypot(*(pos(node) - anchor))), bi, b["a"] == node, 0))
        for bi, bends in self.corner_at.items():
            path = r.branches[bi]["path"]
            for c in bends:
                dist = float(np.hypot(*(np.array(r.font(path[c])) - anchor)))
                starts.append((dist, bi, True, c))
                starts.append((dist, bi, False, len(path) - 1 - c))
        for _dist, bi, forward, start in sorted(starts, key=lambda t: t[0]):
            b = r.branches[bi]
            path = (b["path"] if forward else b["path"][::-1])[start:]
            d = self._direction(path, from_start=True)
            if d is None or want * d[1] < math.cos(math.radians(45.0)):
                continue
            hit = self._turn_on(bi, forward, start, tail=len(where) > 3)
            if hit is not None:
                return hit
        return None

    def _turn_on(self, bi: int, forward: bool, start: int = 0, tail: bool = False):
        """The turn along branch ``bi`` (oriented ``forward`` or not), its stem
        beginning at oriented index ``start`` (0, or a bend), before the
        branch's next bend: where the ridge leaves the line fitted to the
        stem's first 0.25-1.0 stems (refitted once up to half a stem short of
        that departure) by TURN_DEVIATION_STEMS."""
        r = self.r
        b = r.branches[bi]
        full = b["path"] if forward else b["path"][::-1]
        n = len(full)
        bends = sorted(c if forward else n - 1 - c for c in self.corner_at[bi])
        nxt = [c for c in bends if c > start]
        stop = nxt[0] if nxt else n - 1
        path = full[start:stop + 1]
        if len(path) < 4:
            return None
        if tail:
            # the curve must be a tail: run on to a free end with no bend
            far = b["b"] if forward else b["a"]
            if nxt or r.nodes[far]["kind"] != "end":
                return None
        pts = r.font_path(path)
        arc = _arc([tuple(p) for p in pts])
        lo, hi = 0.25 * self.stem, 1.0 * self.stem
        dev_limit = TURN_DEVIATION_STEMS * self.stem
        depart = None
        for _round in range(2):
            sel = pts[(arc >= lo) & (arc <= hi)]
            if len(sel) < 4:
                return None
            centre, d = _fit_line(sel)
            normal = np.array([-d[1], d[0]])
            dev = np.abs((pts - centre) @ normal)
            beyond = np.nonzero((arc > hi) & (dev > dev_limit))[0]
            if not len(beyond):
                return None
            depart = int(beyond[0])
            hi = max(lo + FIT_MIN_STEMS * self.stem, arc[depart] - 0.5 * self.stem)
        k = depart
        site = centre + ((pts[k] - centre) @ d) * d
        if start == 0:
            stem_arm = self._through(path[:k + 1][::-1], b["a"] if forward else b["b"], {bi})
        else:
            stem_arm = path[:k + 1][::-1]
        curve_arm = path[k:]
        return site, stem_arm, curve_arm

def read_glyph(profile, ch: str, specs, band_over: float) -> Dict[str, Dict]:
    """Every listed site of one character: where, and its readings."""
    gg = profile.g(ch)
    stem = _glyph_stem(profile, ch)
    if gg is None or gg.bounds is None or not stem:
        return {}
    x0, y0, x1, y1 = gg.bounds
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return {}
    g = Glyph(gg, stem)
    found = {}
    off_ink: List[str] = []
    projected: Dict[str, float] = {}
    for prefix, _ch, kind, how, where in specs:
        hit = {"corner": g.locate_corner, "turn": g.locate_turn,
               "extreme": g.locate_extreme}[how](where)
        if hit is None:
            continue
        site = np.asarray(hit[0], dtype=float)
        if not gg.contains((float(site[0]), float(site[1]))):
            # second amendment 2026-12-02 (METHOD): a corner whose tip is cut
            # short of the centrelines' crossing is read where the crossing,
            # carried along the bisector into the opening, first meets the
            # ink; a crossing farther from the ink than the inner crotch (half
            # a stem over sin(angle / 2)) is a locator failure, not located
            moved = None
            if how == "corner":
                bisector, angle = g.last_corner
                limit = 0.5 * stem / math.sin(math.radians(angle) / 2.0)
                t = 0.0
                while t <= limit:
                    p = site + t * bisector
                    if gg.contains((float(p[0]), float(p[1]))):
                        moved = (p, t)
                        break
                    t += 0.5
            if moved is None:
                off_ink.append(prefix)
                continue
            projected[prefix] = moved[1] / stem
            hit = (moved[0], hit[1], hit[2])
        found[prefix] = (kind, hit)
        g.sites.append(np.asarray(hit[0]))
    side = WINDOW_STEMS * stem
    band = (y0 - band_over, y1)
    out = {}
    for prefix, (kind, (site, a1, a2)) in found.items():
        window = _coverage(gg, site, side, band)
        arms = []
        others = [np.asarray(h[0]) for p2, (_k, h) in found.items() if p2 != prefix]
        for arm in (a1, a2):
            arm = g.cut(arm, others)
            ref = g.reference(arm, site)
            if ref is None:
                break
            arms.append({"length": g.arm_length(arm), "straight": g.straight(arm),
                         "point": [float(ref[0]), float(ref[1])],
                         "coverage": _coverage(gg, ref, side, band)})
        if len(arms) != 2 or min(a["coverage"] for a in arms) <= 0:
            continue
        out[prefix] = {"kind": kind, "site": [float(site[0]), float(site[1])],
                       "window": window, "arms": arms,
                       "projected": projected.get(prefix, 0.0)}
    for prefix in off_ink:
        out[prefix] = {"off_ink": True}
    return out


def ratios(reading: Dict) -> Dict[str, float]:
    """The site's ratio under each candidate reference rule."""
    w = reading["window"]
    a, b = reading["arms"]
    out = {}
    longer = a if a["length"] >= b["length"] else b
    out["longer"] = w / longer["coverage"]
    out["heavier"] = w / max(a["coverage"], b["coverage"])
    out["mean"] = w / (0.5 * (a["coverage"] + b["coverage"]))
    straight = [x for x in (a, b) if x["straight"]]
    out["straight"] = w / (straight[0] if len(straight) == 1 else longer)["coverage"]
    return out


def read_face(profile) -> Dict[str, Dict]:
    """Every site the face yields, ``{prefix: reading}``."""
    over = _overshoot(profile)
    by_char: Dict[str, list] = {}
    for spec in SITES:
        by_char.setdefault(spec[1], []).append(spec)
    out: Dict[str, Dict] = {}
    for ch, specs in by_char.items():
        out.update(read_glyph(profile, ch, specs, over))
    return out


# ---------------------------------------------------------------------------
# the pre-registration
# ---------------------------------------------------------------------------

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry is measure_wide.WideProfile's: the ink box from "
        "the ORIGINAL outline, the filled shape the nonzero-winding one every "
        "other instrument reads.  A face that does not draw the character, "
        "draws it empty, or states no stem is absent from that character's "
        "rows.  The stem is section b's 'the glyph's own stem': the lowercase "
        "stem for a lowercase letter, the capital stem for everything else "
        "(capitals, figures, marks), as the resolver gives our own glyphs."),
    "the ridge": (
        "tools/skeleton.py's raster and Zhang-Suen thinning at 600 pixels on "
        "the long side (twice the shared instrument's: a corner's window "
        "moves by about 0.005 of coverage per font unit), pixel centres "
        "converted to font units with the raster's own truncation undone.  "
        "Read as a graph: a meeting is its crossing-number-3 pixels and every "
        "ridge pixel touching them; an end its crossing-number-1 pixel; every "
        "remaining eight-connected piece of ridge one branch.  A free-end "
        "branch is a SPUR of the thinning and is removed when it is shorter "
        "than 1.5 inscribed radii of the ink at its meeting, or narrows to a "
        "point (the radius at its end under half the meeting's) within 4 "
        "radii; a meeting left with two branches is dissolved into one.  A "
        "BEND is a point where the ridge's direction over 0.75 stems either "
        "side turns by more than 50 degrees, bends within a stem of one "
        "another being one (a rounded or cut corner)."),
    "the sites": (
        "Named by structure, each with the character it is read on (SITES): "
        "JOINTS, a straight stroke's end meeting another's at a corner -- the "
        "L's and E's heel, the E's and F's top, the square brackets' four "
        "corners, the 7's and 5's top corners, the 1's top, the Z's and z's "
        "two corners, the N's top and foot; TANGENTS, a straight stem running "
        "smoothly into a curve -- the U's two springs, the J's, j's, t's, "
        "f's and single-storey g's turns; VERTICES, two diagonals meeting at "
        "a point below or to the side -- v, V, the w's and W's two lower "
        "points, the M's middle, the angle brackets; APEXES, at a point above "
        "-- A, the w's and W's middle, the circumflex.  The M's top corners "
        "were dropped before the run: their arms meet at under 25 degrees "
        "and the locator does not find them on our own builds."),
    "locating a corner": (
        "The ridge pixel nearest the site's point of the ink box (SITES: the "
        "heel of an L is its box's bottom left, a v's vertex its bottom "
        "middle) picks a branch; the site's corner is the bend on that branch "
        "nearest that pixel, or a meeting carrying a spur (three branches, "
        "one a free end shorter than 4 radii: the thinning's reach into a "
        "cut corner) if one is nearer; none within 1.5 stems and the face is "
        "absent from the site's rows.  Each arm runs from the corner along "
        "its ridge to the next bend or node, carried straight through a "
        "meeting where one branch continues within 30 degrees (a stroke "
        "passes through its meetings), and cut at any other site of the "
        "glyph it reaches.  A line is fitted to each arm from 0.5 to 2 stems "
        "out, then refitted beyond the stretch where the ridge leaves the "
        "centrelines -- from (0.5 / tan(angle / 2) + 0.25) stems for a "
        "stem-and-a-half -- and where an arm curves (a parabola in the "
        "line's frame sags by more than 1 % of the fitted span) its tangent "
        "at the corner replaces the chord.  The SITE is where the two lines "
        "cross: section b's node, the centrelines' meeting.  Arms within 25 "
        "degrees of each other, or of a straight line, make no site."),
    "locating a turn": (
        "The stem's far node is the node (an end, a meeting or a bend) "
        "nearest the site's point of the ink box with a branch leaving it "
        "within 45 degrees of the site's direction (down for the U, J, j, t "
        "and g, up for the f), nodes tried nearest first until one yields a "
        "turn.  A line is fitted to the stem's ridge from 0.25 to 1 stem out "
        "and refitted up to half a stem short of where the ridge first "
        "stands off it by 0.05 stems; the SITE is that departure's foot on "
        "the line, before the branch's next bend.  The g's turn must run on "
        "to a free end with no bend (its tail; a double-storey g's link "
        "does not).  The stem's arm runs back from the site to its far node "
        "and on through straight meetings; the curve's arm from the site to "
        "the next bend or node, cut at the glyph's other sites."),
    "the window": (
        "TEST-PLAN section b's, read on the reference outline: a square 1.5 "
        "of the glyph's own stems on a side, centred on the site, its mean "
        "coverage read on 256 scanlines (the asterisk reader's 64 err by up "
        "to 0.007 where a horizontal edge crosses the window), divided by "
        "the share of the window inside the glyph's vertical ink band "
        "[ink bottom - overshoot, ink top], the overshoot being the depth of "
        "the face's o under the baseline.  No two-stroke junction of our "
        "builds uses section b's half window or overlap band, and this probe "
        "uses neither."),
    "the references": (
        "Each arm's REFERENCE window is the same window centred on the arm's "
        "ridge point farthest from every node of the glyph -- its ends "
        "carried along the ridge to the ink's edge (a stroke ends there, as "
        "a centreline terminal does), its meetings, its bends and its other "
        "sites -- section b's farthest-from-nodes point read on the ridge.  "
        "Each candidate rule is read on the same face: LONGER, the arm with "
        "the greater arc length (to the ink's edge at a free end): section "
        "b's present rule; HEAVIER, the arm whose reference window holds "
        "more ink; STRAIGHT, the arm whose ridge stands off its chord by "
        "less than 4 % of it where exactly one does, else the longer; MEAN, "
        "the mean of the two arms' reference coverages.  Each site's ratio "
        "is the window over the reference, under each rule.  The face's "
        "o_contrast_h_over_v (its own m_contrast, the existing row) rides in "
        "the sidecar with every reading."),
    "the rows": (
        "`<site>_density_ratio_<rule>` for every site in SITES and every "
        "rule in RULES.  A row lands under the population bar every probe "
        "uses (analyze_wide: n of at least half the population, 36 of 72); "
        "a site whose rows fall under it has too few faces yielding it and "
        "sets nothing."),
    "the validation": (
        "Before the population is read, the probe is run on the five shipped "
        "builds' and the slab preview's outlines (renderer grotesque, the "
        "preview its own; each genome's own seed) as if they were reference "
        "faces, against every declared two-stroke junction the site list "
        "names.  The instrument is trusted when, over those junctions: every "
        "corner site is located within 0.1 stem of the declared node and "
        "every turn site within 0.5 stem; the window at the located site "
        "reads within 0.03 of section b's window at the declared node at "
        "every site; and the ratio under the longer rule reproduces section "
        "b's own within 0.03 at no fewer than 80 % of them, every exceedance "
        "traced to a named difference between section b's reference point "
        "and the ridge's.  These tolerances were set while the locator was "
        "developed on those builds; no population face had been read.  "
        "Failing them, the population is not read."),
    "the validation's result": (
        "Recorded before the population run.  All 220 declared two-stroke "
        "junctions the site list names on the six builds were located and "
        "nothing else was: corner sites within 4.3 font units (0.048 stem; "
        "median 0.6 at joints, 0.4 at vertices and apexes), turn sites within "
        "38 (0.42 stem; median 14); the window within 0.029 of section b's "
        "everywhere (0.009 at turns, 0.006 at vertices); the longer-rule "
        "ratio within 0.03 at 199 of 220 (90.5 %), the heavier-rule at 204.  "
        "Of the 21 exceedances, 17 are reference-point differences: the U's "
        "springs (14), where section b's point on the bowl stands on the "
        "centreline 9 units above the middle of the bowl's ink at its "
        "bottom; the g's turn (4, with the slab's), where section b's point "
        "on the stem has the bowl's foot in its window (0.786 against the "
        "ridge's 0.680 between the bowl's meetings); and demo-contrast's J, "
        "whose arms are within 30 units of one length, so the two read "
        "different arms as the longer.  The other 4 are the 7's corner (all "
        "builds but the humanist and the slab): its leg curves, its ridge "
        "stands off the centreline at the corner, the site lands 4 units "
        "from the node and the ratio 0.034-0.042 over section b's.  That "
        "is not a reference-point difference, so the 7's corner is taken "
        "out of the bands and the rule (EXCLUDED); its rows still land."),
    "amendment 2026-12-02 (WITHDRAWN, see the second): the site must stand on the ink": (
        "Added AFTER the first population run.  A located site point that "
        "does not stand on the face's ink (the nonzero-winding point-in-ink "
        "test on the reference outline) is a locator failure: the site is "
        "recorded as not located on that face (`<site>_off_ink` in the "
        "sidecar), exactly like a face that lacks the site, and is no node "
        "of the glyph's other sites.  Why: in the first run 19 readings at "
        "12 sites (one to three each at the 1's top, the Z's heel, the N's "
        "top and foot, the w's and W's lower points, the angle brackets, "
        "the A's and the W's apex) had the window centred off the ink, "
        "with coverage under 0.2 and several at 0 -- no junction reading "
        "under any rule.  The test has no threshold.  It catches all 19.  "
        "Re-reading the nine faces those 19 come from, it also takes out "
        "other sites on eight of them, mostly vertices and apexes, where "
        "the arms' fitted centrelines cross beyond a cut or flat tip; on "
        "our own builds it takes out none of the 220 declared junctions "
        "(every declared node stands on the ink).  What the first run read "
        "without it, kept on record: pooled CV joint/tangent/vertex/apex "
        "longer 0.103/0.112/0.257/0.193 (sum 0.664), heavier "
        "0.102/0.058/0.201/0.177 (0.537), straight 0.114/0.053/0.256/0.204 "
        "(0.627), mean 0.118/0.078/0.172/0.146 (0.512): mean led heavier "
        "by 4.6 %, under the 5 % threshold, and nothing was applied.  The "
        "criterion, the 5 % threshold, the band method and the n >= 36 bar "
        "are unchanged."),
    "second amendment 2026-12-02: the point-in-ink guard withdrawn": (
        "The first amendment's guard (a site counts only where its point "
        "stands on the ink) was meant to remove the first run's 19 off-ink "
        "readings.  In its run it removed 425: the 19, and 406 real "
        "junctions at cut or flat tips, mostly in sans faces, where the "
        "arms' centrelines cross beyond the ink (A apex 37, the w's lower "
        "points 39 and 43, the W's 32 and 35, v 34, V 32, N top 29, ...).  "
        "That run read pooled CV joint/tangent/vertex/apex longer "
        "0.073/0.112/0.192/0.192 (sum 0.568), heavier 0.079/0.058/0.141/"
        "0.155 (0.434), straight 0.086/0.053/0.209/0.209 (0.557), mean "
        "0.093/0.078/0.098/0.132 (0.401): mean led by 7.5 %.  Its result is "
        "SET ASIDE: the guard reshaped the vertex and apex samples (four "
        "rows fell under the bar; grotesque vertex readings 34, apex 16).  "
        "Both earlier runs stay on record here.  The criterion, the 5 % "
        "threshold, the band method and the n >= 36 bar are unchanged."),
    "second amendment 2026-12-02: a pointed meeting cut short": (
        "Pre-registered before the third run.  What section b reads on our "
        "builds: at every declared vertex and apex node of the six builds "
        "the ink runs on past the node, outward along the bisector, by "
        "0.12-0.18 stem (joints: about half a stem, their outer corner), "
        "because our renderer cuts a pointed tip by its cut face beyond the "
        "centrelines' crossing; so section b's node, the crossing, always "
        "stands on the ink.  On a face whose tip is cut SHORT of the "
        "crossing, the corresponding site is taken from that construction: "
        "the crossing carried along the corner's bisector into the opening "
        "to the first point on the ink -- the point of the junction's own "
        "ink nearest where its centrelines meet, on the line section b's "
        "node would move along as a cut deepens.  A crossing the bisector "
        "does not bring onto the ink within the inner crotch (half a stem "
        "over sin(angle / 2): past it the two arms' ink no longer meets "
        "near that crossing) is a locator failure and the site is recorded "
        "as not located on that face; a turn site off the ink likewise.  "
        "The limit is the construction's, not a fitted multiple: on our "
        "builds every node stands on the ink (distance 0), so the "
        "validation cannot calibrate it further.  The carried distance "
        "rides in the sidecar (`<site>_projected_stems`).  Effect on the "
        "first run's 19 off-ink readings, read on their nine faces before "
        "the run: 16 are cut tips carried 0.71-1.08 stem onto the ink "
        "(the W's and w's lower points, the W's apex, the N's corners, the "
        "Z's heel, the angle brackets), their windows then 0.44-1.00; 3 "
        "are not located (the 1's top, an N's foot, an A's apex).  "
        "Re-validated on our builds before the run: the same 220 of 220 "
        "located, nothing extra, the same figures as 'the validation's "
        "result' to the digit (no declared node needs carrying)."),
    "second amendment 2026-12-02: class balance and per-class bands": (
        "Pre-registered before the third run.  The class balance of each "
        "kind's readings is reported with the result; in the first run it "
        "was the population's own (geometric 14 %, grotesque 21 %, "
        "humanist 17-18 %, serif 47-48 % at every kind).  A build is held "
        "to its OWN style class's band (every genome declares its class, "
        "and the envelopes already carry per-class ranges): the class's "
        "band for a kind is set by the band method above over the kind's "
        "site rows read on that class alone.  A site row counts for a class "
        "where the class yields at least max(8, half its faces) readings "
        "(the population bar applied within the class: 8 for the "
        "grotesque, humanist and geometric classes, 17 for the serif); a "
        "kind is measurable for a class when at least half of the kind's "
        "landed sites count.  Where a build's class does not clear that for "
        "a kind, the kind's band for that class is reported as not "
        "measurable, nothing is borrowed from the pooled figure, and "
        "nothing is applied: stop and report."),
    "the third run's result (2026-12-02)": (
        "Under the second amendment: 144 rows land (g_turn's four under the "
        "bar, 23 faces); every vertex and apex site is read on 65-72 faces; "
        "the class balance is the population's (geometric 14 %, grotesque "
        "21-22 %, humanist 17-18 %, serif 47-48 % at every kind).  Pooled CV "
        "joint/tangent/vertex/apex: longer 0.087/0.112/0.184/0.178 (sum "
        "0.560), heavier 0.085/0.058/0.167/0.174 (0.484), straight "
        "0.097/0.053/0.199/0.194 (0.543), mean 0.098/0.078/0.112/0.135 "
        "(0.423).  MEAN leads heavier by 12.7 %: the reference rule is the "
        "mean of the two arms' reference coverages.  Its readings still "
        "depend on the face's contrast at joints (r -0.52) and tangents "
        "(r -0.41), not at vertices (+0.10) or apexes (+0.05).  Per-class "
        "bands under it (every class clears the class bar at every kind): "
        "grotesque joint 0.80-1.45, tangent 0.95-1.05, vertex 0.64-1.44, "
        "apex 1.00-1.63; humanist 0.68-1.41, 0.82-1.15, 0.51-1.34, "
        "0.73-1.64; geometric 0.78-1.25, 0.93-1.05, 0.62-1.30, 0.77-1.54; "
        "serif 0.88-1.78, 0.78-1.34, 0.65-1.32, 0.89-1.86.  Pooled: "
        "0.74-1.78, 0.80-1.27, 0.58-1.38, 0.84-1.76.  Not yet applied to "
        "section b: its reference points differ from the ridge's at the "
        "U's springs, the f's, g's and j's turns by 0.03-0.11 under the "
        "mean rule, which decides the grotesque tangent band (TEST-PLAN "
        "section b keeps its rule until the placement is settled)."),
    "third amendment 2026-12-02: the structures section b reads": (
        "Committed before any population read of a new site.  Every "
        "two-stroke junction the six builds' evaluator reads was listed by "
        "structure; 26 were not among the 37 sites.  NEW SITES, read by the "
        "locators above and validated on our builds first (corners within "
        "0.1 stem of the declared node, turns and smooth-run sites within "
        "0.5, the window within 0.03 at every build): as members of the "
        "JOINT kind, the 2's heel (two_heel; 0.5-2.8 u), the 4's bar end "
        "(four_bar_left; 0.1-0.7 u) and stem top (four_stem_top; 0.2-7.4 u, "
        "window to -0.018), the 5's shoulder (five_shoulder; 2.7-5.5 u, "
        "window to -0.030), the G's spur (G_spur; 1.5-9.6 u, window to "
        "+0.029) and the a's stem top (a_stem_top, read as a turn up the "
        "stem from the bowl's meeting, the hook running smoothly into the "
        "stem on the ink; 5.5-14.2 u); as members of the TANGENT kind, the "
        "question mark's tail top (question_tail_top, the ridge point nearest "
        "the box's right at 0.75 of its height; 13-31 u) and the ampersand's "
        "crown (ampersand_crown, the ridge point nearest the box's top at 0.4 "
        "of its width; 0.8-14.5 u).  A face lacking a site is absent from its "
        "rows, as before.  HELD, by structure, decided now and read on no "
        "face: the 3's waist (stub tip 35-38 u off, window +0.18 to +0.20), "
        "the comma's and semicolon's dot foot (up to 0.21 stem off, window "
        "to -0.043), the brace cusps (corner fit unstable, window -0.12 on "
        "one side; at the ink extreme 34-46 u off), the 2's shoulder (55-69 "
        "u, over 0.5 stem), the a's spur at its stem foot (not found), the "
        "M's top corners (arms under 25 degrees), the B's, D's, P's and R's "
        "bowl-to-stem corners (9.6-12.2 u, 0.10-0.14 stem, over the 0.1 "
        "tolerance: the bowl's thin run is placed flush with the metric line, "
        "so its ridge stands off its centreline; the tolerance is not "
        "relaxed for them), the e's bar end (window +0.032 on three builds, "
        "over 0.03), the l's turn (humanist only; window +0.058) and the "
        "G's jaw foot (the slab only; not attempted).  For section b: a "
        "held structure is held to its PREVIOUS band for its corpus kind "
        "(joint and tangent 0.38-1.25, vertex 0.80-1.40, the previous cap "
        "1.40) with its PREVIOUS reference -- the longer stroke, on the "
        "centreline -- because that band was set on that reference and a "
        "new reference against an old band is a mixed instrument; the "
        "reading records band_source 'prior'.  The brace cusps, under the "
        "previous vertex floor, stay held findings.  A member of a measured "
        "kind whose own row falls under the row bar (the single-storey g's "
        "turn, 23 faces) takes its kind's band for its class, and its own "
        "readings are reported as information (n, mean, sd, range, per "
        "class).  The criterion, the 5 % threshold, the band method, the "
        "row bar, the class bar and the cut-tip rule are unchanged; the "
        "criterion is re-evaluated over every site, old and new, and if "
        "the winner changes, nothing is applied and that is reported."),
    "the bands": (
        "A KIND's band is set from the landed rows of its sites (joint, "
        "tangent, vertex and apex separately) under the chosen rule, by the "
        "convention the population tests use for a site (a reading within "
        "the row's own range and within two of its standard deviations of "
        "its mean): the band's floor is the lowest (mean - 2 sd) over the "
        "kind's site rows and its ceiling the highest (mean + 2 sd), each "
        "clipped to the observed range of the kind's pooled readings, so a "
        "band never reaches past what any face reads.  Rounded outward to "
        "two places."),
    "the rule": (
        "Chosen before the run, by one criterion: for each kind, the pooled "
        "coefficient of variation of the readings over faces -- the sd of "
        "each site's row, pooled over the kind's sites weighted by n, over "
        "the kind's pooled mean -- and the rule with the smallest sum of it "
        "over the four kinds is the reference rule (the rule under which a "
        "kind's readings are tightest is the one least moved by things other "
        "than the meeting's ink, the face's contrast first among them).  "
        "Reported beside it, not deciding: the Pearson correlation of each "
        "kind's readings with o_contrast_h_over_v.  If the winner's sum is "
        "not at least 5 % below the runner-up's, the data do not separate "
        "the rules and nothing is applied."),
    "the hard cap": (
        "Section b's degree-2-or-3 cap (1.40) is a rationale number.  For "
        "the two-stroke kinds the cap is set to the highest measured "
        "two-stroke band ceiling, so the cap never cuts a measured band; the "
        "degree-3 kinds' cap is not this probe's to move and is reported "
        "against their own band."),
}

#: one row per site per rule
LANDED: Tuple[str, ...] = tuple(f"{prefix}_density_ratio_{rule}"
                                for prefix, *_ in SITES for rule in RULES)

_RULE_NOTE = {
    "longer": "the longer arm's (section b's present rule)",
    "heavier": "the heavier arm's (the reference window holding more ink)",
    "straight": "the straight arm's where exactly one is straight, else the longer's",
    "mean": "the mean of the two arms'",
}

DOMAINS: Dict[str, Dict[str, object]] = {
    f"{prefix}_density_ratio_{rule}": {
        "axis": "none", "cross_subject": False, "domain": "ratio",
        "note": (f"TEST-PLAN section b's junction density at the {kind} "
                 f"{prefix.split('_', 1)[1].replace('_', ' ')} of {ch}, read on the "
                 "reference face with the evaluator's own 1.5-stem window centred "
                 "where the ridge locates the meeting, over the same window on "
                 f"{_RULE_NOTE[rule]} plain run"),
        "reference": f"the same window on {_RULE_NOTE[rule]} plain run",
        "space": "ink", "subject": ch}
    for prefix, ch, kind, _how, _where in SITES for rule in RULES
}

#: the reproduction guard's table, filled from the first run of this code
#: (the second amendment's sites; the third amendment's from its own first
#: run) over the replication set.  A role's missing cell
#: is a site its face does not yield.
EXPECTED: Dict[str, Dict[str, float]] = {'A_apex_density_ratio_heavier': {'geometric-representative': 1.364731,
                                  'grotesque-representative': 1.411991,
                                  'humanist-representative': 1.356627,
                                  'serif-representative': 1.082239},
 'A_apex_density_ratio_longer': {'geometric-representative': 1.364731,
                                 'grotesque-representative': 1.431002,
                                 'humanist-representative': 1.361244,
                                 'serif-representative': 2.032276},
 'A_apex_density_ratio_mean': {'geometric-representative': 1.364826,
                               'grotesque-representative': 1.421433,
                               'humanist-representative': 1.358932,
                               'serif-representative': 1.41236},
 'A_apex_density_ratio_straight': {'geometric-representative': 1.364731,
                                   'grotesque-representative': 1.431002,
                                   'humanist-representative': 1.356627,
                                   'serif-representative': 1.082239},
 'E_heel_density_ratio_heavier': {'geometric-representative': 1.026097,
                                  'grotesque-representative': 1.065166,
                                  'humanist-representative': 1.104638,
                                  'serif-representative': 1.141971},
 'E_heel_density_ratio_longer': {'geometric-representative': 1.102131,
                                 'grotesque-representative': 1.076267,
                                 'humanist-representative': 1.104638,
                                 'serif-representative': 1.141971},
 'E_heel_density_ratio_mean': {'geometric-representative': 1.062756,
                               'grotesque-representative': 1.070688,
                               'humanist-representative': 1.110143,
                               'serif-representative': 1.321171},
 'E_heel_density_ratio_straight': {'geometric-representative': 1.102131,
                                   'grotesque-representative': 1.076267,
                                   'humanist-representative': 1.104638,
                                   'serif-representative': 1.141971},
 'E_top_density_ratio_heavier': {'geometric-representative': 1.026097,
                                 'grotesque-representative': 1.065166,
                                 'humanist-representative': 1.115703,
                                 'serif-representative': 1.271725},
 'E_top_density_ratio_longer': {'geometric-representative': 1.197933,
                                'grotesque-representative': 1.190785,
                                'humanist-representative': 1.173255,
                                'serif-representative': 1.271725},
 'E_top_density_ratio_mean': {'geometric-representative': 1.105377,
                              'grotesque-representative': 1.124478,
                              'humanist-representative': 1.143755,
                              'serif-representative': 1.403538},
 'E_top_density_ratio_straight': {'geometric-representative': 1.197933,
                                  'grotesque-representative': 1.190785,
                                  'humanist-representative': 1.173255,
                                  'serif-representative': 1.271725},
 'F_top_density_ratio_heavier': {'geometric-representative': 1.026097,
                                 'grotesque-representative': 1.065166,
                                 'humanist-representative': 1.115703,
                                 'serif-representative': 1.271692},
 'F_top_density_ratio_longer': {'geometric-representative': 1.197933,
                                'grotesque-representative': 1.190785,
                                'humanist-representative': 1.173255,
                                'serif-representative': 1.271692},
 'F_top_density_ratio_mean': {'geometric-representative': 1.105377,
                              'grotesque-representative': 1.124478,
                              'humanist-representative': 1.143755,
                              'serif-representative': 1.403517},
 'F_top_density_ratio_straight': {'geometric-representative': 1.197933,
                                  'grotesque-representative': 1.190785,
                                  'humanist-representative': 1.173255,
                                  'serif-representative': 1.271692},
 'G_spur_density_ratio_heavier': {'geometric-representative': 0.91306,
                                  'grotesque-representative': 0.872301,
                                  'humanist-representative': 0.986305},
 'G_spur_density_ratio_longer': {'geometric-representative': 0.91306,
                                 'grotesque-representative': 0.872301,
                                 'humanist-representative': 0.986305},
 'G_spur_density_ratio_mean': {'geometric-representative': 0.976218,
                               'grotesque-representative': 0.978883,
                               'humanist-representative': 1.0344},
 'G_spur_density_ratio_straight': {'geometric-representative': 0.91306,
                                   'grotesque-representative': 1.115137,
                                   'humanist-representative': 1.087427},
 'J_turn_density_ratio_heavier': {'geometric-representative': 0.928943,
                                  'grotesque-representative': 1.000371,
                                  'humanist-representative': 0.99905,
                                  'serif-representative': 0.939574},
 'J_turn_density_ratio_longer': {'geometric-representative': 0.928943,
                                 'grotesque-representative': 1.000371,
                                 'humanist-representative': 1.014305,
                                 'serif-representative': 0.939574},
 'J_turn_density_ratio_mean': {'geometric-representative': 0.969316,
                               'grotesque-representative': 1.013217,
                               'humanist-representative': 1.006619,
                               'serif-representative': 1.040633},
 'J_turn_density_ratio_straight': {'geometric-representative': 1.013358,
                                   'grotesque-representative': 1.026398,
                                   'humanist-representative': 1.014305,
                                   'serif-representative': 0.939574},
 'L_heel_density_ratio_heavier': {'geometric-representative': 1.026097,
                                  'grotesque-representative': 1.065166,
                                  'humanist-representative': 1.097094,
                                  'serif-representative': 1.142721},
 'L_heel_density_ratio_longer': {'geometric-representative': 1.102131,
                                 'grotesque-representative': 1.076267,
                                 'humanist-representative': 1.112016,
                                 'serif-representative': 1.142721},
 'L_heel_density_ratio_mean': {'geometric-representative': 1.062756,
                               'grotesque-representative': 1.070688,
                               'humanist-representative': 1.104505,
                               'serif-representative': 1.321666},
 'L_heel_density_ratio_straight': {'geometric-representative': 1.102131,
                                   'grotesque-representative': 1.076267,
                                   'humanist-representative': 1.112016,
                                   'serif-representative': 1.142721},
 'M_vertex_density_ratio_heavier': {'grotesque-representative': 0.997423,
                                    'humanist-representative': 0.880299,
                                    'serif-representative': 0.883936},
 'M_vertex_density_ratio_longer': {'grotesque-representative': 0.997423,
                                   'humanist-representative': 0.884434,
                                   'serif-representative': 1.550941},
 'M_vertex_density_ratio_mean': {'grotesque-representative': 1.017243,
                                 'humanist-representative': 0.882361,
                                 'serif-representative': 1.126079},
 'M_vertex_density_ratio_straight': {'grotesque-representative': 0.997423,
                                     'humanist-representative': 0.884434,
                                     'serif-representative': 1.550941},
 'N_foot_density_ratio_heavier': {'geometric-representative': 1.072315,
                                  'grotesque-representative': 1.057892,
                                  'humanist-representative': 0.995511,
                                  'serif-representative': 0.753727},
 'N_foot_density_ratio_longer': {'geometric-representative': 1.072315,
                                 'grotesque-representative': 1.057892,
                                 'humanist-representative': 0.995511,
                                 'serif-representative': 0.753727},
 'N_foot_density_ratio_mean': {'geometric-representative': 1.093092,
                               'grotesque-representative': 1.079633,
                               'humanist-representative': 1.061542,
                               'serif-representative': 0.954795},
 'N_foot_density_ratio_straight': {'geometric-representative': 1.11469,
                                   'grotesque-representative': 1.102286,
                                   'humanist-representative': 1.136954,
                                   'serif-representative': 0.753727},
 'N_top_density_ratio_heavier': {'geometric-representative': 1.225791,
                                 'humanist-representative': 1.059966},
 'N_top_density_ratio_longer': {'geometric-representative': 1.225791,
                                'humanist-representative': 1.059966},
 'N_top_density_ratio_mean': {'geometric-representative': 1.249541,
                              'humanist-representative': 1.130272},
 'N_top_density_ratio_straight': {'geometric-representative': 1.27423,
                                  'humanist-representative': 1.210568},
 'U_spring_left_density_ratio_heavier': {'geometric-representative': 0.923981,
                                         'grotesque-representative': 0.98787,
                                         'humanist-representative': 0.961336,
                                         'serif-representative': 1.018815},
 'U_spring_left_density_ratio_longer': {'geometric-representative': 0.923981,
                                        'grotesque-representative': 0.98787,
                                        'humanist-representative': 0.961336,
                                        'serif-representative': 1.179801},
 'U_spring_left_density_ratio_mean': {'geometric-representative': 0.96316,
                                      'grotesque-representative': 1.009044,
                                      'humanist-representative': 0.988834,
                                      'serif-representative': 1.093414},
 'U_spring_left_density_ratio_straight': {'geometric-representative': 1.005809,
                                          'grotesque-representative': 1.031145,
                                          'humanist-representative': 1.017951,
                                          'serif-representative': 1.018815},
 'U_spring_right_density_ratio_heavier': {'geometric-representative': 0.924922,
                                          'grotesque-representative': 0.985872,
                                          'humanist-representative': 0.958941,
                                          'serif-representative': 0.706859},
 'U_spring_right_density_ratio_longer': {'geometric-representative': 0.924922,
                                         'grotesque-representative': 0.985872,
                                         'humanist-representative': 0.958941,
                                         'serif-representative': 0.706859},
 'U_spring_right_density_ratio_mean': {'geometric-representative': 0.964141,
                                       'grotesque-representative': 1.007003,
                                       'humanist-representative': 0.98637,
                                       'serif-representative': 0.843297},
 'U_spring_right_density_ratio_straight': {'geometric-representative': 1.006834,
                                           'grotesque-representative': 1.029059,
                                           'humanist-representative': 1.015415,
                                           'serif-representative': 1.045006},
 'V_vertex_density_ratio_heavier': {'geometric-representative': 1.162953,
                                    'grotesque-representative': 1.178397,
                                    'humanist-representative': 1.133725,
                                    'serif-representative': 0.86639},
 'V_vertex_density_ratio_longer': {'geometric-representative': 1.162953,
                                   'grotesque-representative': 1.18497,
                                   'humanist-representative': 1.136161,
                                   'serif-representative': 1.429973},
 'V_vertex_density_ratio_mean': {'geometric-representative': 1.163353,
                                 'grotesque-representative': 1.181674,
                                 'humanist-representative': 1.134942,
                                 'serif-representative': 1.079023},
 'V_vertex_density_ratio_straight': {'geometric-representative': 1.163753,
                                     'grotesque-representative': 1.18497,
                                     'humanist-representative': 1.133725,
                                     'serif-representative': 0.86639},
 'W_apex_density_ratio_heavier': {'geometric-representative': 1.340184,
                                  'grotesque-representative': 1.429924,
                                  'humanist-representative': 1.159445,
                                  'serif-representative': 1.591745},
 'W_apex_density_ratio_longer': {'geometric-representative': 1.340184,
                                 'grotesque-representative': 1.43092,
                                 'humanist-representative': 1.234299,
                                 'serif-representative': 2.133088},
 'W_apex_density_ratio_mean': {'geometric-representative': 1.340193,
                               'grotesque-representative': 1.430422,
                               'humanist-representative': 1.195702,
                               'serif-representative': 1.823079},
 'W_apex_density_ratio_straight': {'geometric-representative': 1.340184,
                                   'grotesque-representative': 1.43092,
                                   'humanist-representative': 1.234299,
                                   'serif-representative': 1.591745},
 'W_vertex_left_density_ratio_heavier': {'geometric-representative': 1.150514,
                                         'grotesque-representative': 1.205465,
                                         'humanist-representative': 1.027364,
                                         'serif-representative': 0.884145},
 'W_vertex_left_density_ratio_longer': {'geometric-representative': 1.150514,
                                        'grotesque-representative': 1.205465,
                                        'humanist-representative': 1.027364,
                                        'serif-representative': 1.347785},
 'W_vertex_left_density_ratio_mean': {'geometric-representative': 1.156684,
                                      'grotesque-representative': 1.229675,
                                      'humanist-representative': 1.120254,
                                      'serif-representative': 1.067809},
 'W_vertex_left_density_ratio_straight': {'geometric-representative': 1.150514,
                                          'grotesque-representative': 1.254877,
                                          'humanist-representative': 1.027364,
                                          'serif-representative': 0.884145},
 'W_vertex_right_density_ratio_heavier': {'geometric-representative': 1.157192,
                                          'grotesque-representative': 1.197957,
                                          'humanist-representative': 1.074475,
                                          'serif-representative': 0.951099},
 'W_vertex_right_density_ratio_longer': {'geometric-representative': 1.157192,
                                         'grotesque-representative': 1.197957,
                                         'humanist-representative': 1.074475,
                                         'serif-representative': 1.392976},
 'W_vertex_right_density_ratio_mean': {'geometric-representative': 1.163678,
                                       'grotesque-representative': 1.2237,
                                       'humanist-representative': 1.11054,
                                       'serif-representative': 1.130389},
 'W_vertex_right_density_ratio_straight': {'geometric-representative': 1.170237,
                                           'grotesque-representative': 1.197957,
                                           'humanist-representative': 1.074475,
                                           'serif-representative': 0.951099},
 'Z_heel_density_ratio_heavier': {'geometric-representative': 0.817836,
                                  'grotesque-representative': 0.892664,
                                  'humanist-representative': 1.01828,
                                  'serif-representative': 0.953843},
 'Z_heel_density_ratio_longer': {'geometric-representative': 0.827574,
                                 'grotesque-representative': 0.8992,
                                 'humanist-representative': 1.01828,
                                 'serif-representative': 0.953843},
 'Z_heel_density_ratio_mean': {'geometric-representative': 0.822676,
                               'grotesque-representative': 0.89592,
                               'humanist-representative': 1.029738,
                               'serif-representative': 1.108466},
 'Z_heel_density_ratio_straight': {'geometric-representative': 0.827574,
                                   'grotesque-representative': 0.8992,
                                   'humanist-representative': 1.01828,
                                   'serif-representative': 0.953843},
 'Z_top_density_ratio_heavier': {'geometric-representative': 0.817021,
                                 'grotesque-representative': 0.904789,
                                 'humanist-representative': 1.038521,
                                 'serif-representative': 1.068737},
 'Z_top_density_ratio_longer': {'geometric-representative': 0.899498,
                                'grotesque-representative': 1.00839,
                                'humanist-representative': 1.078484,
                                'serif-representative': 1.068737},
 'Z_top_density_ratio_mean': {'geometric-representative': 0.856278,
                              'grotesque-representative': 0.953785,
                              'humanist-representative': 1.058125,
                              'serif-representative': 1.188233},
 'Z_top_density_ratio_straight': {'geometric-representative': 0.899498,
                                  'grotesque-representative': 1.00839,
                                  'humanist-representative': 1.078484,
                                  'serif-representative': 1.068737},
 'a_stem_top_density_ratio_heavier': {'geometric-representative': 0.88355,
                                      'grotesque-representative': 0.92164,
                                      'humanist-representative': 0.950547,
                                      'serif-representative': 0.988751},
 'a_stem_top_density_ratio_longer': {'geometric-representative': 0.88355,
                                     'grotesque-representative': 0.92164,
                                     'humanist-representative': 0.950547,
                                     'serif-representative': 0.988751},
 'a_stem_top_density_ratio_mean': {'geometric-representative': 0.904282,
                                   'grotesque-representative': 0.954216,
                                   'humanist-representative': 0.965554,
                                   'serif-representative': 1.071649},
 'a_stem_top_density_ratio_straight': {'geometric-representative': 0.88355,
                                       'grotesque-representative': 0.989179,
                                       'humanist-representative': 0.981042,
                                       'serif-representative': 0.988751},
 'ampersand_crown_density_ratio_heavier': {'geometric-representative': 1.064673,
                                           'grotesque-representative': 1.118504,
                                           'humanist-representative': 1.080722,
                                           'serif-representative': 1.035829},
 'ampersand_crown_density_ratio_longer': {'geometric-representative': 1.080807,
                                          'grotesque-representative': 1.118504,
                                          'humanist-representative': 1.080722,
                                          'serif-representative': 1.120598},
 'ampersand_crown_density_ratio_mean': {'geometric-representative': 1.072679,
                                        'grotesque-representative': 1.12196,
                                        'humanist-representative': 1.096484,
                                        'serif-representative': 1.076547},
 'ampersand_crown_density_ratio_straight': {'geometric-representative': 1.080807,
                                            'grotesque-representative': 1.118504,
                                            'humanist-representative': 1.080722,
                                            'serif-representative': 1.120598},
 'asciicircum_apex_density_ratio_heavier': {'geometric-representative': 1.287115,
                                            'grotesque-representative': 1.494425,
                                            'humanist-representative': 1.286375,
                                            'serif-representative': 1.550218},
 'asciicircum_apex_density_ratio_longer': {'geometric-representative': 1.287115,
                                           'grotesque-representative': 1.494425,
                                           'humanist-representative': 1.286375,
                                           'serif-representative': 1.550218},
 'asciicircum_apex_density_ratio_mean': {'geometric-representative': 1.291,
                                         'grotesque-representative': 1.499076,
                                         'humanist-representative': 1.312732,
                                         'serif-representative': 1.550736},
 'asciicircum_apex_density_ratio_straight': {'geometric-representative': 1.287115,
                                             'grotesque-representative': 1.494425,
                                             'humanist-representative': 1.286375,
                                             'serif-representative': 1.550218},
 'bracketleft_heel_density_ratio_heavier': {'geometric-representative': 0.991906,
                                            'grotesque-representative': 0.949663,
                                            'humanist-representative': 0.978789,
                                            'serif-representative': 0.994508},
 'bracketleft_heel_density_ratio_longer': {'geometric-representative': 1.144524,
                                           'grotesque-representative': 1.106323,
                                           'humanist-representative': 1.181849,
                                           'serif-representative': 1.133751},
 'bracketleft_heel_density_ratio_mean': {'geometric-representative': 1.062764,
                                         'grotesque-representative': 1.022025,
                                         'humanist-representative': 1.070777,
                                         'serif-representative': 1.059574},
 'bracketleft_heel_density_ratio_straight': {'geometric-representative': 1.144524,
                                             'grotesque-representative': 1.106323,
                                             'humanist-representative': 1.181849,
                                             'serif-representative': 1.133751},
 'bracketleft_top_density_ratio_heavier': {'geometric-representative': 0.996764,
                                           'grotesque-representative': 0.953655,
                                           'humanist-representative': 1.100973,
                                           'serif-representative': 1.00417},
 'bracketleft_top_density_ratio_longer': {'geometric-representative': 1.248812,
                                          'grotesque-representative': 1.228173,
                                          'humanist-representative': 1.412458,
                                          'serif-representative': 1.284451},
 'bracketleft_top_density_ratio_mean': {'geometric-representative': 1.108643,
                                        'grotesque-representative': 1.073644,
                                        'humanist-representative': 1.237414,
                                        'serif-representative': 1.127148},
 'bracketleft_top_density_ratio_straight': {'geometric-representative': 1.248812,
                                            'grotesque-representative': 1.228173,
                                            'humanist-representative': 1.412458,
                                            'serif-representative': 1.284451},
 'bracketright_heel_density_ratio_heavier': {'geometric-representative': 0.997437,
                                             'grotesque-representative': 0.959099,
                                             'humanist-representative': 1.009608,
                                             'serif-representative': 1.003864},
 'bracketright_heel_density_ratio_longer': {'geometric-representative': 1.149027,
                                            'grotesque-representative': 1.114157,
                                            'humanist-representative': 1.227383,
                                            'serif-representative': 1.164942},
 'bracketright_heel_density_ratio_mean': {'geometric-representative': 1.067879,
                                          'grotesque-representative': 1.03083,
                                          'humanist-representative': 1.107895,
                                          'serif-representative': 1.078421},
 'bracketright_heel_density_ratio_straight': {'geometric-representative': 1.149027,
                                              'grotesque-representative': 1.114157,
                                              'humanist-representative': 1.227383,
                                              'serif-representative': 1.164942},
 'bracketright_top_density_ratio_heavier': {'geometric-representative': 0.997437,
                                            'grotesque-representative': 0.963141,
                                            'humanist-representative': 1.017321,
                                            'serif-representative': 0.957957},
 'bracketright_top_density_ratio_longer': {'geometric-representative': 1.253725,
                                           'grotesque-representative': 1.23687,
                                           'humanist-representative': 1.293278,
                                           'serif-representative': 1.247666},
 'bracketright_top_density_ratio_mean': {'geometric-representative': 1.110992,
                                         'grotesque-representative': 1.082977,
                                         'humanist-representative': 1.138821,
                                         'serif-representative': 1.083785},
 'bracketright_top_density_ratio_straight': {'geometric-representative': 1.253725,
                                             'grotesque-representative': 1.23687,
                                             'humanist-representative': 1.293278,
                                             'serif-representative': 1.247666},
 'f_turn_density_ratio_heavier': {'geometric-representative': 0.964668,
                                  'grotesque-representative': 0.890366,
                                  'humanist-representative': 0.930046,
                                  'serif-representative': 0.840525},
 'f_turn_density_ratio_longer': {'geometric-representative': 1.042136,
                                 'grotesque-representative': 1.051261,
                                 'humanist-representative': 0.991819,
                                 'serif-representative': 0.840525},
 'f_turn_density_ratio_mean': {'geometric-representative': 1.001907,
                               'grotesque-representative': 0.964147,
                               'humanist-representative': 0.95994,
                               'serif-representative': 0.873338},
 'f_turn_density_ratio_straight': {'geometric-representative': 1.042136,
                                   'grotesque-representative': 1.051261,
                                   'humanist-representative': 0.991819,
                                   'serif-representative': 0.840525},
 'five_corner_density_ratio_heavier': {'geometric-representative': 1.040789,
                                       'grotesque-representative': 1.04296,
                                       'humanist-representative': 0.96563,
                                       'serif-representative': 0.829612},
 'five_corner_density_ratio_longer': {'geometric-representative': 1.040789,
                                      'grotesque-representative': 1.04296,
                                      'humanist-representative': 0.96563,
                                      'serif-representative': 0.829612},
 'five_corner_density_ratio_mean': {'geometric-representative': 1.104392,
                                    'grotesque-representative': 1.122135,
                                    'humanist-representative': 1.117797,
                                    'serif-representative': 1.095722},
 'five_corner_density_ratio_straight': {'geometric-representative': 1.040789,
                                        'grotesque-representative': 1.04296,
                                        'humanist-representative': 0.96563,
                                        'serif-representative': 0.829612},
 'five_shoulder_density_ratio_heavier': {'geometric-representative': 0.658933,
                                         'grotesque-representative': 0.592012,
                                         'humanist-representative': 0.636896,
                                         'serif-representative': 0.441881},
 'five_shoulder_density_ratio_longer': {'geometric-representative': 0.658933,
                                        'grotesque-representative': 0.592012,
                                        'humanist-representative': 0.636896,
                                        'serif-representative': 0.441881},
 'five_shoulder_density_ratio_mean': {'geometric-representative': 0.662211,
                                      'grotesque-representative': 0.606103,
                                      'humanist-representative': 0.697441,
                                      'serif-representative': 0.560096},
 'five_shoulder_density_ratio_straight': {'geometric-representative': 0.658933,
                                          'grotesque-representative': 0.620883,
                                          'humanist-representative': 0.770705,
                                          'serif-representative': 0.764665},
 'four_bar_left_density_ratio_heavier': {'geometric-representative': 0.739781,
                                         'grotesque-representative': 0.822947,
                                         'humanist-representative': 0.769356,
                                         'serif-representative': 0.717097},
 'four_bar_left_density_ratio_longer': {'geometric-representative': 0.739781,
                                        'grotesque-representative': 0.822947,
                                        'humanist-representative': 0.769356,
                                        'serif-representative': 0.891174},
 'four_bar_left_density_ratio_mean': {'geometric-representative': 0.765011,
                                      'grotesque-representative': 0.850379,
                                      'humanist-representative': 0.835047,
                                      'serif-representative': 0.794715},
 'four_bar_left_density_ratio_straight': {'geometric-representative': 0.792023,
                                          'grotesque-representative': 0.879703,
                                          'humanist-representative': 0.913003,
                                          'serif-representative': 0.717097},
 'four_stem_top_density_ratio_heavier': {'geometric-representative': 1.467417,
                                         'grotesque-representative': 1.390921,
                                         'humanist-representative': 1.259769,
                                         'serif-representative': 1.066766},
 'four_stem_top_density_ratio_longer': {'geometric-representative': 1.528889,
                                        'grotesque-representative': 1.410329,
                                        'humanist-representative': 1.259769,
                                        'serif-representative': 1.75525},
 'four_stem_top_density_ratio_mean': {'geometric-representative': 1.497522,
                                      'grotesque-representative': 1.400558,
                                      'humanist-representative': 1.298596,
                                      'serif-representative': 1.327024},
 'four_stem_top_density_ratio_straight': {'geometric-representative': 1.528889,
                                          'grotesque-representative': 1.390921,
                                          'humanist-representative': 1.339891,
                                          'serif-representative': 1.066766},
 'g_turn_density_ratio_heavier': {'geometric-representative': 0.993108,
                                  'grotesque-representative': 1.022505},
 'g_turn_density_ratio_longer': {'geometric-representative': 0.993108,
                                 'grotesque-representative': 1.022505},
 'g_turn_density_ratio_mean': {'geometric-representative': 1.022911,
                               'grotesque-representative': 1.034035},
 'g_turn_density_ratio_straight': {'geometric-representative': 1.054557,
                                   'grotesque-representative': 1.022505},
 'greater_vertex_density_ratio_heavier': {'geometric-representative': 0.623198,
                                          'grotesque-representative': 0.785974,
                                          'humanist-representative': 0.912209,
                                          'serif-representative': 0.833651},
 'greater_vertex_density_ratio_longer': {'geometric-representative': 0.623198,
                                         'grotesque-representative': 0.790843,
                                         'humanist-representative': 0.912469,
                                         'serif-representative': 0.833732},
 'greater_vertex_density_ratio_mean': {'geometric-representative': 0.626303,
                                       'grotesque-representative': 0.788401,
                                       'humanist-representative': 0.912339,
                                       'serif-representative': 0.833691},
 'greater_vertex_density_ratio_straight': {'geometric-representative': 0.62944,
                                           'grotesque-representative': 0.790843,
                                           'humanist-representative': 0.912469,
                                           'serif-representative': 0.833732},
 'j_turn_density_ratio_heavier': {'grotesque-representative': 0.992568,
                                  'humanist-representative': 0.982463,
                                  'serif-representative': 1.160666},
 'j_turn_density_ratio_longer': {'grotesque-representative': 1.033751,
                                 'humanist-representative': 1.025335,
                                 'serif-representative': 1.160666},
 'j_turn_density_ratio_mean': {'grotesque-representative': 1.012741,
                               'humanist-representative': 1.003441,
                               'serif-representative': 1.299745},
 'j_turn_density_ratio_straight': {'grotesque-representative': 1.033751,
                                   'humanist-representative': 1.025335,
                                   'serif-representative': 1.160666},
 'less_vertex_density_ratio_heavier': {'geometric-representative': 0.626524,
                                       'grotesque-representative': 0.782323,
                                       'humanist-representative': 0.913989,
                                       'serif-representative': 0.833171},
 'less_vertex_density_ratio_longer': {'geometric-representative': 0.628271,
                                      'grotesque-representative': 0.782323,
                                      'humanist-representative': 0.913989,
                                      'serif-representative': 0.833171},
 'less_vertex_density_ratio_mean': {'geometric-representative': 0.627396,
                                    'grotesque-representative': 0.786239,
                                    'humanist-representative': 0.914054,
                                    'serif-representative': 0.833171},
 'less_vertex_density_ratio_straight': {'geometric-representative': 0.626524,
                                        'grotesque-representative': 0.782323,
                                        'humanist-representative': 0.913989,
                                        'serif-representative': 0.833171},
 'one_top_density_ratio_heavier': {'geometric-representative': 1.0072,
                                   'grotesque-representative': 1.269668,
                                   'humanist-representative': 1.214213,
                                   'serif-representative': 1.135178},
 'one_top_density_ratio_longer': {'geometric-representative': 1.189414,
                                  'grotesque-representative': 1.269668,
                                  'humanist-representative': 1.214213,
                                  'serif-representative': 1.135178},
 'one_top_density_ratio_mean': {'geometric-representative': 1.090749,
                                'grotesque-representative': 1.281664,
                                'humanist-representative': 1.214588,
                                'serif-representative': 1.27275},
 'one_top_density_ratio_straight': {'geometric-representative': 1.189414,
                                    'grotesque-representative': 1.269668,
                                    'humanist-representative': 1.214213,
                                    'serif-representative': 1.135178},
 'question_tail_top_density_ratio_heavier': {'geometric-representative': 0.850733,
                                             'grotesque-representative': 0.900797,
                                             'humanist-representative': 0.859394,
                                             'serif-representative': 0.751131},
 'question_tail_top_density_ratio_longer': {'geometric-representative': 0.850733,
                                            'grotesque-representative': 0.900797,
                                            'humanist-representative': 0.859394,
                                            'serif-representative': 0.768778},
 'question_tail_top_density_ratio_mean': {'geometric-representative': 0.917065,
                                          'grotesque-representative': 0.946723,
                                          'humanist-representative': 0.946244,
                                          'serif-representative': 0.759852},
 'question_tail_top_density_ratio_straight': {'geometric-representative': 0.850733,
                                              'grotesque-representative': 0.900797,
                                              'humanist-representative': 0.859394,
                                              'serif-representative': 0.768778},
 'seven_corner_density_ratio_heavier': {'geometric-representative': 0.848807,
                                        'humanist-representative': 0.9263,
                                        'serif-representative': 0.698542},
 'seven_corner_density_ratio_longer': {'geometric-representative': 0.908792,
                                       'humanist-representative': 1.068978,
                                       'serif-representative': 0.978678},
 'seven_corner_density_ratio_mean': {'geometric-representative': 0.877776,
                                     'humanist-representative': 0.992538,
                                     'serif-representative': 0.815215},
 'seven_corner_density_ratio_straight': {'geometric-representative': 0.848807,
                                         'humanist-representative': 0.9263,
                                         'serif-representative': 0.978678},
 't_turn_density_ratio_heavier': {'grotesque-representative': 1.014376,
                                  'humanist-representative': 0.945635,
                                  'serif-representative': 1.036064},
 't_turn_density_ratio_longer': {'grotesque-representative': 1.037597,
                                 'humanist-representative': 1.047199,
                                 'serif-representative': 1.036064},
 't_turn_density_ratio_mean': {'grotesque-representative': 1.025855,
                               'humanist-representative': 0.993829,
                               'serif-representative': 1.050537},
 't_turn_density_ratio_straight': {'grotesque-representative': 1.037597,
                                   'humanist-representative': 1.047199,
                                   'serif-representative': 1.036064},
 'two_heel_density_ratio_heavier': {'geometric-representative': 0.974041,
                                    'grotesque-representative': 0.895322,
                                    'humanist-representative': 0.941294,
                                    'serif-representative': 0.584933},
 'two_heel_density_ratio_longer': {'geometric-representative': 1.021472,
                                   'grotesque-representative': 0.921232,
                                   'humanist-representative': 1.006689,
                                   'serif-representative': 0.584933},
 'two_heel_density_ratio_mean': {'geometric-representative': 0.997193,
                                 'grotesque-representative': 0.908092,
                                 'humanist-representative': 0.972894,
                                 'serif-representative': 0.587589},
 'two_heel_density_ratio_straight': {'geometric-representative': 0.974041,
                                     'grotesque-representative': 0.895322,
                                     'humanist-representative': 0.941294,
                                     'serif-representative': 0.584933},
 'v_vertex_density_ratio_heavier': {'geometric-representative': 1.19238,
                                    'grotesque-representative': 1.093489,
                                    'humanist-representative': 1.12256,
                                    'serif-representative': 0.845019},
 'v_vertex_density_ratio_longer': {'geometric-representative': 1.19238,
                                   'grotesque-representative': 1.093489,
                                   'humanist-representative': 1.158485,
                                   'serif-representative': 1.401785},
 'v_vertex_density_ratio_mean': {'geometric-representative': 1.192834,
                                 'grotesque-representative': 1.094974,
                                 'humanist-representative': 1.14024,
                                 'serif-representative': 1.054418},
 'v_vertex_density_ratio_straight': {'geometric-representative': 1.19238,
                                     'grotesque-representative': 1.093489,
                                     'humanist-representative': 1.158485,
                                     'serif-representative': 0.845019},
 'w_apex_density_ratio_heavier': {'geometric-representative': 1.37289,
                                  'grotesque-representative': 1.445373,
                                  'humanist-representative': 1.284561},
 'w_apex_density_ratio_longer': {'geometric-representative': 1.37289,
                                 'grotesque-representative': 1.4602,
                                 'humanist-representative': 1.341501},
 'w_apex_density_ratio_mean': {'geometric-representative': 1.372905,
                               'grotesque-representative': 1.452749,
                               'humanist-representative': 1.312414},
 'w_apex_density_ratio_straight': {'geometric-representative': 1.37289,
                                   'grotesque-representative': 1.4602,
                                   'humanist-representative': 1.341501},
 'w_vertex_left_density_ratio_heavier': {'geometric-representative': 1.192143,
                                         'grotesque-representative': 1.041161,
                                         'humanist-representative': 1.081596,
                                         'serif-representative': 0.877017},
 'w_vertex_left_density_ratio_longer': {'geometric-representative': 1.192143,
                                        'grotesque-representative': 1.041161,
                                        'humanist-representative': 1.081596,
                                        'serif-representative': 1.350102},
 'w_vertex_left_density_ratio_mean': {'geometric-representative': 1.218632,
                                      'grotesque-representative': 1.109212,
                                      'humanist-representative': 1.175734,
                                      'serif-representative': 1.063313},
 'w_vertex_left_density_ratio_straight': {'geometric-representative': 1.192143,
                                          'grotesque-representative': 1.041161,
                                          'humanist-representative': 1.081596,
                                          'serif-representative': 0.877017},
 'w_vertex_right_density_ratio_heavier': {'geometric-representative': 1.188872,
                                          'grotesque-representative': 1.040278,
                                          'humanist-representative': 1.137029,
                                          'serif-representative': 0.901955},
 'w_vertex_right_density_ratio_longer': {'geometric-representative': 1.188872,
                                         'grotesque-representative': 1.040278,
                                         'humanist-representative': 1.137029,
                                         'serif-representative': 1.307323},
 'w_vertex_right_density_ratio_mean': {'geometric-representative': 1.216423,
                                       'grotesque-representative': 1.104196,
                                       'humanist-representative': 1.190946,
                                       'serif-representative': 1.06745},
 'w_vertex_right_density_ratio_straight': {'geometric-representative': 1.188872,
                                           'grotesque-representative': 1.040278,
                                           'humanist-representative': 1.137029,
                                           'serif-representative': 0.901955},
 'z_heel_density_ratio_heavier': {'geometric-representative': 0.827402,
                                  'grotesque-representative': 0.922891,
                                  'humanist-representative': 0.987006,
                                  'serif-representative': 0.918119},
 'z_heel_density_ratio_longer': {'geometric-representative': 0.827402,
                                 'grotesque-representative': 0.938347,
                                 'humanist-representative': 1.007809,
                                 'serif-representative': 0.918119},
 'z_heel_density_ratio_mean': {'geometric-representative': 0.828592,
                               'grotesque-representative': 0.930555,
                               'humanist-representative': 0.997299,
                               'serif-representative': 1.075118},
 'z_heel_density_ratio_straight': {'geometric-representative': 0.829786,
                                   'grotesque-representative': 0.922891,
                                   'humanist-representative': 1.007809,
                                   'serif-representative': 0.918119},
 'z_top_density_ratio_heavier': {'geometric-representative': 0.85234,
                                 'grotesque-representative': 0.873615,
                                 'humanist-representative': 0.972101,
                                 'serif-representative': 1.036268},
 'z_top_density_ratio_longer': {'geometric-representative': 0.913076,
                                'grotesque-representative': 0.985991,
                                'humanist-representative': 1.068672,
                                'serif-representative': 1.036268},
 'z_top_density_ratio_mean': {'geometric-representative': 0.881663,
                              'grotesque-representative': 0.926407,
                              'humanist-representative': 1.018101,
                              'serif-representative': 1.141368},
 'z_top_density_ratio_straight': {'geometric-representative': 0.85234,
                                  'grotesque-representative': 0.873615,
                                  'humanist-representative': 1.068672,
                                  'serif-representative': 1.036268}}


def measure_face(profile) -> Dict[str, object]:
    """One face's readings: every landed ratio, plus (not landed) the face's
    contrast and each site's raw window, references and arm lengths."""
    out: Dict[str, object] = {}
    readings = read_face(profile)
    for prefix, reading in readings.items():
        if reading.get("off_ink"):
            out[f"{prefix}_off_ink"] = True
            continue
        for rule, value in ratios(reading).items():
            out[f"{prefix}_density_ratio_{rule}"] = round(float(value), 6)
        out[f"{prefix}_window"] = round(float(reading["window"]), 6)
        out[f"{prefix}_projected_stems"] = round(float(reading.get("projected", 0.0)), 4)
        for tag, arm in zip("ab", reading["arms"]):
            out[f"{prefix}_ref_{tag}"] = round(float(arm["coverage"]), 6)
            out[f"{prefix}_len_{tag}"] = round(float(arm["length"]), 2)
            out[f"{prefix}_straight_{tag}"] = bool(arm["straight"])
    try:
        contrast = profile.m_contrast().get("o_contrast_h_over_v")
    except Exception:                                    # pragma: no cover
        contrast = None
    if contrast is not None:
        out["o_contrast_h_over_v"] = round(float(contrast), 6)
    return out


class TwoStrokeJunctions(probe.Probe):
    """Section b's junction density where only two strokes meet."""

    module = "measure_two_stroke_junctions"
    batch = "two-stroke-junctions"
    out = "two_stroke_junctions.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("TEST-PLAN section b's junction density read on the population "
                  "where only two strokes meet -- joints, tangents, vertices, "
                  "apexes -- the sites located on the ridge, the reference read "
                  "under every candidate rule")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        sites = sum(1 for k in row if k.endswith("_density_ratio_longer"))
        print(f"  {klass:15s} {sites} site(s)", flush=True)


PROBE = TwoStrokeJunctions()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
