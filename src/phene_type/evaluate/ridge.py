"""The ridge reader: a glyph thinned to its one-pixel ridge, read as a graph.

One implementation serves two readers.  TEST-PLAN section b reads a
junction of exactly two strokes against each stroke's plain run, and that
run's reference point is taken on the outline's ridge at the point farthest
from the ridge's own nodes (:func:`two_stroke_references`).  The population
probe ``tools/measure_two_stroke_junctions.py`` reads the same ridge on the
reference faces to locate its sites, and ``tools/skeleton.py`` thins with the
same code; so the evaluator, the probe and the stroke instrument agree by
construction rather than by a copy kept in step.

The reading (the probe's METHOD states it with its numbers):

* **raster and thinning** -- the shape filled by the nonzero rule on a grid
  whose long side is :data:`STEPS` pixels, thinned by Zhang-Suen; a pixel's
  CROSSING NUMBER (empty-to-inked steps round its eight neighbours) is 1 at a
  free end, 2 along a stroke, 3 or more where strokes meet;
* **graph** -- meetings and ends are nodes, the rest of the ridge splits into
  branches; a short free-end branch (the thinning's reach into a corner, a
  serif's stub) is a SPUR and is removed;
* **bends** -- where the ridge's direction turns sharply, a corner;
* **arms** -- from a point on the ridge to the next bend or node, carried
  straight through a meeting a stroke passes through;
* **reference** -- an arm's ridge point farthest from every node: its free
  ends carried to the ink's edge, its meetings, its bends, and the glyph's
  two-stroke junctions.

Geometry is any object with ``bounds`` ``(x0, y0, x1, y1)``, ``h_runs(y)``
(the ink's x-intervals on a horizontal line, nonzero winding) and
``contains((x, y))``; :class:`Outline` wraps a build's cubic contours that
way.  Only numpy, which the package already requires.
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

#: the long side of the raster the ridge is read on, in pixels (the
#: probe's METHOD: twice tools/skeleton.py's 300, because a corner's window
#: moves by about 0.005 of coverage per font unit)
STEPS = 600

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


# ---------------------------------------------------------------------------
# raster and thinning (tools/skeleton.py reads these)
# ---------------------------------------------------------------------------

def raster(geom, size: int = 300) -> np.ndarray:
    """The glyph as a boolean array, nonzero winding, row 0 at the top."""
    x0, y0, x1, y1 = geom.bounds
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        raise ValueError("empty glyph box")
    s = (size - 8) / max(w, h)
    W, H = int(w * s) + 8, int(h * s) + 8
    fill = getattr(geom, "fill_rows", None)
    if fill is not None:
        return fill(np.array([y0 + (H - 4 - row) / s for row in range(H)]), x0, s, W)
    img = np.zeros((H, W), bool)
    many = getattr(geom, "h_runs_many", None)
    ys = [y0 + (H - 4 - row) / s for row in range(H)]
    runs_by_row = many(ys) if many is not None else [geom.h_runs(y) for y in ys]
    for row, runs in enumerate(runs_by_row):
        for a, b in runs:
            ia, ib = int((a - x0) * s) + 4, int((b - x0) * s) + 4
            if ib > ia:
                img[row, max(0, ia):min(W, ib)] = True
    return img


def _neighbours(p: np.ndarray) -> List[np.ndarray]:
    """The eight neighbours of every interior pixel, clockwise from north."""
    return [p[0:-2, 1:-1], p[0:-2, 2:], p[1:-1, 2:], p[2:, 2:],
            p[2:, 1:-1], p[2:, 0:-2], p[1:-1, 0:-2], p[0:-2, 0:-2]]


def _crossing(p: np.ndarray) -> np.ndarray:
    """How many times the neighbourhood goes empty -> inked, per pixel."""
    P = _neighbours(p)
    seq = P + [P[0]]
    return sum(((seq[i] == 0) & (seq[i + 1] == 1)).astype(np.uint8)
               for i in range(8))


_OFFSETS = ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1))


def _tables() -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Zhang-Suen's deletion test and the crossing number for every one of
    the 256 neighbourhoods, bit i set where neighbour i (clockwise from
    north, as :func:`_neighbours`) is inked."""
    delete = np.zeros((2, 256), bool)
    cross = np.zeros(256, np.uint8)
    for code in range(256):
        P = [(code >> i) & 1 for i in range(8)]
        c = sum((P[i] == 0) and (P[(i + 1) % 8] == 1) for i in range(8))
        cross[code] = c
        count = sum(P)
        ok = 2 <= count <= 6 and c == 1
        delete[0, code] = ok and P[0] * P[2] * P[4] == 0 and P[2] * P[4] * P[6] == 0
        delete[1, code] = ok and P[0] * P[2] * P[6] == 0 and P[0] * P[4] * P[6] == 0
    return delete[0], delete[1], cross


_DELETE0, _DELETE1, _CROSS = _tables()


def thin(img: np.ndarray) -> np.ndarray:
    """Zhang-Suen thinning to a one-pixel skeleton.

    The classic two-step pass, evaluated only where it can act: a pixel the
    pass deletes always has an empty neighbour, and a pixel only gains one
    when a neighbour is deleted, so each step tests the inked pixels on the
    ink's border -- kept as the border shrinks -- against a table of the 256
    neighbourhoods, instead of every pixel of the box.  Pixel for pixel the
    same skeleton as the whole-array pass; the work follows the outline's
    length, not its area."""
    H, W = img.shape
    if H < 3 or W < 3:
        return img.copy()
    flat = img.astype(np.uint8).ravel()
    steps = np.array([dr * W + dc for dr, dc in _OFFSETS], dtype=np.int64)
    # pixels on the frame are never tested, as in the whole-array pass
    frame = np.ones((H, W), bool)
    frame[1:-1, 1:-1] = False
    frame = frame.ravel()
    inked = np.nonzero(flat)[0]
    inked = inked[~frame[inked]]
    near_empty = np.zeros(len(inked), bool)
    for d in steps:
        near_empty |= flat[inked + d] == 0
    cand = inked[near_empty]
    slot = np.zeros(H * W, np.int64)
    while True:
        changed = False
        for table in (_DELETE0, _DELETE1):
            if not len(cand):
                break
            code = np.zeros(len(cand), np.int32)
            for bit, d in enumerate(steps):
                code |= flat[cand + d].astype(np.int32) << bit
            kill = table[code]
            if not kill.any():
                continue
            changed = True
            dead = cand[kill]
            flat[dead] = 0
            # the border now: the survivors, and the deleted pixels' inked
            # neighbours inside the frame
            around = (dead[:, None] + steps[None, :]).ravel()
            around = around[(flat[around] == 1) & ~frame[around]]
            cand = np.concatenate([cand[~kill], around])
            # each pixel once: the slot written last for it keeps it
            slot[cand] = np.arange(len(cand))
            cand = cand[slot[cand] == np.arange(len(cand))]
        if not changed:
            return flat.reshape(H, W).astype(bool)


def topology(skel: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """``(ends, meetings)`` as pixel coordinates, by crossing number."""
    p = skel.astype(np.uint8)
    cross = _crossing(p)
    core = p[1:-1, 1:-1] == 1
    return (np.argwhere(core & (cross == 1)) + 1,
            np.argwhere(core & (cross >= 3)) + 1)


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
        self.img = raster(gg, size)
        self.skel = thin(self.img)
        self.H, self.W = self.skel.shape
        self._on = {(int(r), int(c)) for r, c in np.argwhere(self.skel)}
        self._near: Dict[Tuple[int, int], List[Tuple[int, int]]] = {}
        self.stem_px = stem * self.s
        self._build()

    # -- coordinates ------------------------------------------------------
    def font(self, rc) -> Tuple[float, float]:
        x0, y0, _x1, _y1 = self.gg.bounds
        r, c = rc
        # raster inks column c for x in [x0 + (c - 4) / s, ...) by
        # truncation, so a run's middle column stands half a pixel left of
        # the run's middle: c - 3 undoes it; row r is the scanline itself
        return (x0 + (c - 3.0) / self.s, y0 + (self.H - 4 - r) / self.s)

    def font_path(self, path) -> np.ndarray:
        return np.array([self.font(p) for p in path], dtype=float)

    # -- graph ------------------------------------------------------------
    def _around(self, p):
        cached = self._near.get(p)
        if cached is None:
            r, c = p
            on = self._on
            cached = [q for q in ((r + dr, c + dc) for dr, dc in _NEIGHBOURS) if q in on]
            self._near[p] = cached
        return cached

    def _build(self) -> None:
        """Nodes and branches.  A meeting is its crossing-3 pixels and every
        ridge pixel touching them (so a staircase beside a meeting is not read
        as a second branch); an end is its crossing-1 pixel.  With the nodes
        taken out, every remaining eight-connected piece of ridge is one
        branch, ordered from the node it touches first by its distance along
        the ridge."""
        p = self.skel.astype(np.uint8)
        cross = np.zeros_like(p)
        cross[1:-1, 1:-1] = _crossing(p)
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
        live = (arc >= span * 0.67) & (arc[-1] - arc >= span * 0.67)
        j = np.searchsorted(arc, arc - span)
        k = np.minimum(np.searchsorted(arc, arc + span), len(pts) - 1)
        a = pts - pts[j]
        b = pts[k] - pts
        na, nb = np.hypot(a[:, 0], a[:, 1]), np.hypot(b[:, 0], b[:, 1])
        live &= (na != 0) & (nb != 0)
        for i in np.nonzero(live)[0]:
            cos = float(a[i] @ b[i]) / (na[i] * nb[i])
            turn[i] = math.degrees(math.acos(max(-1.0, min(1.0, cos))))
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
        if not len(pts):
            return None
        nodes = np.array(self.nodes() + [np.asarray(site)], dtype=float)
        clear = np.hypot(pts[:, None, 0] - nodes[None, :, 0],
                         pts[:, None, 1] - nodes[None, :, 1]).min(axis=1)
        return pts[int(np.argmax(clear))]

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


def two_stroke_arms(reader: "Glyph", point, corner: bool):
    """The two arms of the ridge at a junction of exactly two strokes whose
    node stands at ``point``, or ``None`` where the ridge does not split there
    into two (the node sits on a meeting of three or more branches).

    A corner kind (joint, vertex, apex) splits at the bend nearest the node
    -- or at a meeting carrying a spur, the thinning's reach into a cut
    corner -- found within 1.5 stems, as the probe locates a corner; a
    tangent, or a corner the ridge rounds with no bend, splits at the ridge
    point nearest the node."""
    hit = reader.nearest(point)
    if hit is None:
        return None
    bi, k = hit
    path = reader.r.branches[bi]["path"]
    if corner:
        here = np.array(reader.r.font(path[k]))
        best = None
        for c in reader.corner_at[bi]:
            dist = float(np.hypot(*(np.array(reader.r.font(path[c])) - here)))
            if best is None or dist < best[0]:
                best = (dist, "bend", c)
        for pos, _spur, arm1, arm2 in reader._spur_corners():
            dist = float(np.hypot(*(pos - here)))
            if best is None or dist < best[0]:
                best = (dist, "spur", (arm1, arm2))
        if best is not None and best[0] <= 1.5 * reader.stem:
            if best[1] == "bend":
                return (reader.arm(bi, best[2], forward=False),
                        reader.arm(bi, best[2], forward=True))
            (b1, f1), (b2, f2) = best[2]
            return reader._arm_from_node(b1, f1), reader._arm_from_node(b2, f2)
    if k < 2 or k > len(path) - 3:
        return None
    return reader.arm(bi, k, forward=False), reader.arm(bi, k, forward=True)


def two_stroke_references(contours, stem: float, junctions: Sequence[Tuple[str, Tuple[float, float], bool]]
                          ) -> Dict[str, Optional[List[Tuple[Tuple[float, float], float]]]]:
    """Section b's references at a glyph's two-stroke junctions, on its ridge.

    ``junctions`` is ``[(id, node position, corner kind?)]`` for every
    junction of exactly two strokes.  Each gets, per arm, ``(reference point,
    arm length)``: the arm's ridge point farthest from every node of the
    ridge -- its free ends carried to the ink's edge, its meetings, its bends
    and the glyph's two-stroke junctions -- and the arm's arc length to its
    far node (to the ink's edge at a free end), as the probe reads the
    population (``tools/measure_two_stroke_junctions.py``, METHOD).  ``None``
    where the ridge does not split into two arms at that node."""
    out: Dict[str, Optional[List[Tuple[Tuple[float, float], float]]]] = {}
    if not junctions:
        return out
    geometry = Outline(contours)
    if geometry.bounds is None:
        return {jid: None for jid, _p, _c in junctions}
    reader = Glyph(geometry, stem)
    reader.sites = [np.asarray(p, dtype=float) for _j, p, _c in junctions]
    for jid, point, corner in junctions:
        arms = two_stroke_arms(reader, point, corner)
        if arms is None:
            out[jid] = None
            continue
        others = [np.asarray(p, dtype=float) for j2, p, _c in junctions if j2 != jid]
        found = []
        for arm in arms:
            arm = reader.cut(arm, others)
            if len(arm) < 2:
                break
            ref = reader.reference(arm, point)
            if ref is None:
                break
            found.append(((float(ref[0]), float(ref[1])), reader.arm_length(arm)))
        out[jid] = found if len(found) == 2 else None
    return out


# ---------------------------------------------------------------------------
# a build's contours as geometry
# ---------------------------------------------------------------------------

class Outline:
    """Cubic contours, flattened, answering ``bounds``, ``h_runs`` and
    ``contains`` by the nonzero winding rule (the shape a rasteriser fills)."""

    def __init__(self, contours, steps: int = 16):
        polys = []
        for contour in contours:
            pts = []
            for cubic in contour:
                for k in range(steps):
                    t = k / steps
                    s = 1.0 - t
                    pts.append((
                        s ** 3 * cubic[0][0] + 3 * s * s * t * cubic[1][0]
                        + 3 * s * t * t * cubic[2][0] + t ** 3 * cubic[3][0],
                        s ** 3 * cubic[0][1] + 3 * s * s * t * cubic[1][1]
                        + 3 * s * t * t * cubic[2][1] + t ** 3 * cubic[3][1]))
            if len(pts) >= 3:
                polys.append(pts)
        self.contours = polys
        xs = [p[0] for c in polys for p in c]
        ys = [p[1] for c in polys for p in c]
        self.bounds = (min(xs), min(ys), max(xs), max(ys)) if xs else None
        edges = [(c[i][0], c[i][1], c[(i + 1) % len(c)][0], c[(i + 1) % len(c)][1])
                 for c in polys for i in range(len(c))]
        e = np.array(edges, dtype=float).reshape(-1, 4)
        e = e[e[:, 1] != e[:, 3]]
        self._ex0, self._ey0, self._ex1, self._ey1 = e.T
        self._ewind = np.where(self._ey1 > self._ey0, 1, -1)

    def h_runs_many(self, ys) -> List[List[Tuple[float, float]]]:
        """:meth:`h_runs` for many heights at once (the same arithmetic)."""
        out = []
        ex0, ey0, ex1, ey1, ew = self._ex0, self._ey0, self._ex1, self._ey1, self._ewind
        for y in ys:
            hit = ((ey0 <= y) & (y < ey1)) | ((ey1 <= y) & (y < ey0))
            if not hit.any():
                out.append([])
                continue
            a0, b0, a1, b1 = ex0[hit], ey0[hit], ex1[hit], ey1[hit]
            xc = a0 + (y - b0) / (b1 - b0) * (a1 - a0)
            w = ew[hit]
            order = np.lexsort((w, xc))
            xc, w = xc[order], w[order]
            wind = np.cumsum(w)
            before = wind - w
            starts = xc[(before == 0) & (wind != 0)]
            ends = xc[(before != 0) & (wind == 0)]
            out.append(list(zip(starts.tolist(), ends.tolist())))
        return out

    def h_runs(self, y: float) -> List[Tuple[float, float]]:
        return self.h_runs_many([y])[0]

    def fill_rows(self, ys: np.ndarray, x0: float, s: float, W: int) -> np.ndarray:
        """:func:`raster`'s image in one pass: every row's runs, by the same
        arithmetic as :meth:`h_runs`, inked from column int((a - x0) s) + 4 up
        to int((b - x0) s) + 4."""
        H = len(ys)
        img = np.zeros((H, W), bool)
        ey0, ey1 = self._ey0[None, :], self._ey1[None, :]
        Y = ys[:, None]
        hit = ((ey0 <= Y) & (Y < ey1)) | ((ey1 <= Y) & (Y < ey0))
        rows, cols = np.nonzero(hit)
        if not len(rows):
            return img
        a0, b0, a1, b1 = self._ex0[cols], self._ey0[cols], self._ex1[cols], self._ey1[cols]
        xc = a0 + (ys[rows] - b0) / (b1 - b0) * (a1 - a0)
        w = self._ewind[cols]
        order = np.lexsort((w, xc, rows))
        rows, xc, w = rows[order], xc[order], w[order]
        # the winding, summed along each row
        total = np.cumsum(w)
        first = np.r_[True, rows[1:] != rows[:-1]]
        base = np.maximum.accumulate(np.where(first, np.arange(len(rows)), 0))
        offset = np.r_[0, total][base]
        wind = total - offset
        before = wind - w
        start = (before == 0) & (wind != 0)
        end = (before != 0) & (wind == 0)
        sr, sx = rows[start], xc[start]
        er, ex = rows[end], xc[end]
        n = min(len(sx), len(ex))
        sr, sx, er, ex = sr[:n], sx[:n], er[:n], ex[:n]
        ia = ((sx - x0) * s).astype(np.int64) + 4
        ib = ((ex - x0) * s).astype(np.int64) + 4
        ok = ib > ia
        sr, ia, ib = sr[ok], np.maximum(0, ia[ok]), np.minimum(W, ib[ok])
        diff = np.zeros((H, W + 1), np.int32)
        np.add.at(diff, (sr, ia), 1)
        np.add.at(diff, (sr, ib), -1)
        return np.cumsum(diff, axis=1)[:, :W] > 0

    def contains(self, pt) -> bool:
        x, y = pt
        return any(a <= x <= b for a, b in self.h_runs(y))
