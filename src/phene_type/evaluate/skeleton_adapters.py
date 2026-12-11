"""The tier-1 adapter table — EVALUATION-POPULATION §2.2, the instrument half.

Tier 1 asks one question: *does the resolver place structural points where a
large population of real faces places them?*  The answer has to be read off a
:class:`~phene_type.model.resolved.ResolvedGlyph` and off nothing else — no
contour, no raster, no renderer (§0: "renderer-free by construction").  This
module is the vocabulary that reading needs, plus the table that binds each
wide-corpus measure to one reading of it.

**Why a Python table and not a YAML one.**  §2.2 calls the table "data
(measure → how to read it off a ``ResolvedGlyph``), kept beside the code".
The *binding* is data and is written as data — every row is a frozen
:class:`Adapter` carrying the measure name, its subject glyph, the glyphs the
reading needs, and the approximation it makes in words.  But the reading
itself is geometry: "the bowl's inner rail, minus the part buried in the
stem, at its furthest right".  Expressed in YAML that needs an interpreter
with a shape vocabulary of its own — more machinery than fifty-nine readings
justify, and a second place for a reading to be wrong.  So the *how* is a
one-expression callable and everything else about the row is declarative.
The gate §2.2 asks for is :func:`check_table`: an adapter naming a measure
with no verdict row is a load error, not a silent skip.

Coverage is stated honestly and computed, never asserted:
:func:`coverage` counts the table against the corpus it is checked against.
Every INVARIANT and BANDED row is in exactly one of three states —

* **adapted** — a row of :data:`ADAPTERS`;
* **out of scope** — :data:`OUT_OF_SCOPE`, with the reason.  Four families:
  quantities that only ink has (stroke contrast, a bar's weight, a symmetry
  defect between two ink regions, a junction's coverage ratio); the
  *footprint of a terminal* (a serif's head and foot spans, T's arm drop) —
  the skeleton states where a stroke ends and in which direction, and what
  ink stands around that end is the renderer's, i.e. tier 2's; a reading
  that is an **identity**, true of every glyph and of every face, which
  cannot fail and so cannot inform; and a reading whose **approximation is
  wider than the band** it would be judged against.  The last two are
  claims about numbers, so each is stated with the numbers that make it;
* **not yet** — :data:`NOT_YET`, with what it is waiting for.  These have a
  skeleton analogue and no adapter.  It is **empty**.

**The one model, stated once.**  Every ink-defined reading here goes through
the same approximation, and no adapter invents a second one: the skeleton is
swept with a **nominal pen** — an ellipse ``stem_width × contrast`` wide,
scaled by the segment's own resolved ``weight``, carried along the centreline
with no cap beyond the butt.  That is exactly the ink the frame promises,
because ARCHITECTURE §4's inset law places a frame-touching centreline so
that *nominal* ink lands on the limit; sweeping it back reproduces the frame
to the unit (checked: b's ink box is [0, 455] × [0, 718] against a frame of
455 × 718).  Three things the pen does not carry, each of which biases a
reading in a stated direction:

1. **overshoot.**  ARCHITECTURE §7.3 makes overshoot a *renderer* obligation;
   the resolved skeleton stops on the frame.  So a counter ceiling reads
   about ``frame.overshoot`` low and a counter floor about that high — on the
   shipped genomes, 12/1000 em, or 1.7 % of cap height.  Measured against the
   compiled grotesque B: eye ceiling 636 here, 648 in the ink.  This is the
   one bias big enough to matter for the tightest INVARIANT rows and it is
   named on every adapter it touches.
2. **taper and junction relief.**  The pen is uniform along a stroke; the
   renderer thins it at a node.  This moves counter corners, never extremes.
3. **terminal caps.**  A butt cap is the pen's own end, so a cut terminal is
   exact; a stroke ending obliquely (A's feet, y's tail) loses the corner of
   its cap, which is why widths are read from ``frame.body_right`` — the
   frame *defines* the ink body (§4) — and never from the swept box.

The second model, used wherever a rail bounds a counter: **a rail point no
further from another stroke's centreline than the wider of the two half-
widths is inside that stroke's ink, not on the counter's boundary.**  Without
it the inner offset of a bowl curls back past the stem it springs from and
every bowl counter reads half a stem too wide.  With it, b's counter reads
[88, 364] against the compiled font's [88, 364].

The third model, used wherever the population's own probe is a **scan**
rather than an extreme: :meth:`View.runs` gives the glyph's horizontal ink
runs at a height, so a probe written as "walk 300 scanlines and pair the
run midpoints" (``measure_settling.skeleton_defect``) can be reproduced step
for step instead of paraphrased.  A stroke's ink is the closed polygon its
two rails and its two butt caps bound, filled by the **nonzero winding**
rule — a curve tighter than its own half-width folds the inner rail into a
loop, and even-odd would punch a hole through ink that is there.  The
caution this model carries is the pen's third omission above, and it is
large: the run midpoints of a letter with big cut terminals are moved by
those terminals, and on the shipped grotesque's ``s`` the pen and the
compiled ink disagree by 0.078 of the x-height on the mirror residual.  So a
scan-based row is adapted only where that bias is shown to cancel — which
it does exactly for a congruence residual, whose two sides carry the same
terminals — and is refused, with the measurement, where it does not.

The fourth model, for a genome whose renderer draws ink past the body: **a
glyph's ink box is its body widened, on each side, by the ink its renderer
draws past the body there** (:func:`phene_type.build.reach.reach_sides`, the
same reading by which ``tools/generate_genomes.py``'s R7 takes that reach off
an ink-width row to size the body).  A population row measures ink, and a
slab face's ink box holds its slabs, so a skeleton read against the bare body
reads a slab genome's widths short by its slabs and its stem edges from the
wrong origin.  The reach is the caller's to supply (:class:`View`'s
``reach``); none is the body itself, so every genome drawn by the body
renderer reads exactly as it did.  Only the box moves: the ink width is the
body plus both reaches, a position read from the ink's left edge is read
from the body's left edge less the left reach, one read from its right edge
from the body's right edge plus the right reach (on a side with no reach the
box stays the swept one), and nothing read inside the
body, on the vertical axis or against a stem or the reference changes.  What
the slab does *inside* the box — an inner wing narrowing A's foot gap, the
serifs that part n from u — is not reach, and is not adapted here.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Mapping, Sequence

import numpy as np

from phene_type.model.errors import PheneTypeError
from phene_type.model.resolved import Point, ResolvedGlyph, Segment
from phene_type.resolver import geometry as geo

__all__ = [
    "ADAPTERS",
    "Adapter",
    "NOT_YET",
    "OUT_OF_SCOPE",
    "SkeletonAdapterError",
    "View",
    "adapters_by_measure",
    "check_table",
    "coverage",
]

#: Samples per centreline cubic when a stroke is swept.  24 puts a sample
#: every ~2 font units on a bowl of the shipped grotesque, an order below the
#: precision any population row carries (the tightest is 12 units of cap).
SAMPLES_PER_CUBIC = 24
#: Slack on the buried-rail test, as a fraction of the pen's own radius.
#: A rail point sits at distance exactly 1 from its own centreline, so two
#: strokes of equal weight meeting at a node land exactly on the boundary;
#: without the slack half of a junction's rail survives by floating-point luck.
_BURIED_SLACK = 1e-3


class SkeletonAdapterError(PheneTypeError):
    """The adapter table does not bind to the wide corpus it was checked against."""


# ---------------------------------------------------------------------------
# the pen: skeleton -> the ink the frame promises
# ---------------------------------------------------------------------------

def _pen(glyph: ResolvedGlyph, segment: Segment) -> tuple[float, float]:
    """This segment's nominal pen: (horizontal, vertical) full thickness.

    ``contrast`` is the genome's horizontal/vertical weight ratio (§5's
    :class:`~phene_type.model.resolved.StyleSlice`), so a vertical stroke is
    ``stem_width`` across and a horizontal one ``stem_width × contrast``.
    A ``tittle`` is the one role whose size is not the stem: its ``$dot.width``
    is a multiple of the stem capped by the room its own body leaves, and the
    dot is as tall as it is wide because the device is a dot and not a stroke.
    """
    stem = float(glyph.style.stem_width)
    weight = float(segment.style.get("weight", 1.0) or 1.0)
    horizontal = stem * weight
    vertical = horizontal * float(glyph.style.contrast)
    if segment.role == "tittle":
        width = float(segment.style.get("width", 1.0) or 1.0)
        xs = [point[0] for cubic in segment.centerline for point in cubic]
        room = min(min(xs) - float(glyph.frame.body_left),
                   float(glyph.frame.body_right) - max(xs))
        horizontal = min(stem * weight * width, max(2.0 * room, 0.0))
        vertical = horizontal
    return horizontal, vertical


def _samples(cubics: Sequence[tuple[Point, ...]]) -> np.ndarray:
    """``(x, y, tangent x, tangent y)`` along a path, uniformly in parameter."""
    rows: list[tuple[float, float, float, float]] = []
    for cubic in cubics:
        for step in range(SAMPLES_PER_CUBIC + 1):
            t = step / SAMPLES_PER_CUBIC
            x, y = geo.cubic_point(cubic, t)
            tx, ty = geo.normalize(geo.cubic_tangent(cubic, t))
            rows.append((x, y, tx, ty))
    return np.asarray(rows, dtype=float) if rows else np.zeros((0, 4))


def _rail(glyph: ResolvedGlyph, segment: Segment,
          cubics: Sequence[tuple[Point, ...]] | None = None,
          side: str = "both") -> np.ndarray:
    """The pen's boundary along a stroke: ``(x, y, normal x, normal y)``.

    ``side`` is :class:`~phene_type.model.resolved.BoundarySpan`'s: the offset
    side *in the segment's own direction of travel*, left being +90° from the
    tangent.  The half-width along a unit normal is the pen ellipse's radius
    in that direction, which is ``stem/2`` across a stem and
    ``contrast × stem/2`` across a bar, as it should be.
    """
    path = segment.centerline if cubics is None else cubics
    points = _samples(path)
    if not len(points):
        return np.zeros((0, 4))
    horizontal, vertical = _pen(glyph, segment)
    out: list[np.ndarray] = []
    for sign, name in ((1.0, "left"), (-1.0, "right")):
        if side not in ("both", name):
            continue
        nx = -points[:, 3] * sign
        ny = points[:, 2] * sign
        half = 0.5 * np.hypot(horizontal * nx, vertical * ny)
        out.append(np.stack([points[:, 0] + nx * half,
                             points[:, 1] + ny * half, nx, ny], axis=1))
    return np.concatenate(out) if out else np.zeros((0, 4))


def _buried(glyph: ResolvedGlyph, points: np.ndarray, owner: str,
            pen: tuple[float, float]) -> np.ndarray:
    """True where a rail point lies inside some *other* stroke's ink.

    The comparison radius is the wider of the two pens, not the other
    stroke's own: a bowl drawn at ``weight 1.03`` pokes 1.3 units outside the
    stem it springs from, and half a rail would survive on that margin and
    report the far side of the stem as a counter edge.
    """
    if not len(points):
        return np.zeros(0, dtype=bool)
    hit = np.zeros(len(points), dtype=bool)
    for segment in glyph.segments:
        if segment.id == owner:
            continue
        other = _samples(segment.centerline)
        if not len(other):
            continue
        horizontal, vertical = _pen(glyph, segment)
        horizontal = max(horizontal, pen[0])
        vertical = max(vertical, pen[1])
        dx = (points[:, None, 0] - other[None, :, 0]) / (0.5 * horizontal)
        dy = (points[:, None, 1] - other[None, :, 1]) / (0.5 * vertical)
        hit |= np.hypot(dx, dy).min(axis=1) < 1.0 + _BURIED_SLACK
    return hit


Box = tuple[float, float, float, float]
#: An axis-aligned affine map, ``x -> ax*x + bx``, ``y -> ay*y + by`` — the
#: only family the population's congruence probes use
#: (``measure_settling.Xform``), and the only one :meth:`View.runs` takes.
Xform = tuple[float, float, float, float]
Run = tuple[float, float]


def _box(points: np.ndarray) -> Box | None:
    if points is None or not len(points):
        return None
    return (float(points[:, 0].min()), float(points[:, 1].min()),
            float(points[:, 0].max()), float(points[:, 1].max()))


def _outline(glyph: ResolvedGlyph, segment: Segment) -> np.ndarray | None:
    """One stroke's nominal-pen ink, as a closed polygon.

    The left rail forward and the right rail back.  The two straight closures
    that leaves at the ends ARE the butt caps the pen declares — an ellipse
    swept with a round end would reach half a pen past the frame at every
    terminal, and on the shipped s that alone moved the ink box 30 units.
    Sampled at :data:`SAMPLES_PER_CUBIC`, so each edge is a chord lying under
    a font unit inside the true offset curve.
    """
    left = _rail(glyph, segment, side="left")
    right = _rail(glyph, segment, side="right")
    if not len(left) or not len(right):
        return None
    return np.concatenate([left[:, :2], right[::-1, :2]])


def _spans(poly: np.ndarray, y: float, xform: Xform | None = None
           ) -> list[Run]:
    """The x-intervals of one polygon that the scanline ``y`` passes through.

    **Nonzero winding**, never even-odd: a stroke whose curvature is tighter
    than its own half-width folds its inner rail into a loop, and even-odd
    reads that loop as a hole in ink that is solidly there.  Winding also
    makes the answer independent of how many times the boundary doubles back.
    """
    ax, bx, ay, by = xform if xform is not None else (1.0, 0.0, 1.0, 0.0)
    x = ax * poly[:, 0] + bx
    ys = ay * poly[:, 1] + by
    x_next, y_next = np.roll(x, -1), np.roll(ys, -1)
    up = (ys <= y) & (y_next > y)
    down = (y_next <= y) & (ys > y)
    crossed = up | down
    if not crossed.any():
        return []
    t = (y - ys[crossed]) / (y_next[crossed] - ys[crossed])
    at = x[crossed] + t * (x_next[crossed] - x[crossed])
    sign = np.where(up[crossed], 1, -1)
    order = np.argsort(at, kind="stable")
    at, sign = at[order], sign[order]
    out: list[Run] = []
    winding = 0
    start = 0.0
    for edge, step in zip(at, sign):
        if winding == 0:
            start = float(edge)
        winding += int(step)
        if winding == 0 and edge > start:
            out.append((start, float(edge)))
    return out


def _merge(spans: list[Run]) -> tuple[Run, ...]:
    """Overlapping intervals joined, left to right — one letter's ink runs."""
    if not spans:
        return ()
    spans = sorted(spans)
    out = [list(spans[0])]
    for low, high in spans[1:]:
        if low <= out[-1][1]:
            out[-1][1] = max(out[-1][1], high)
        else:
            out.append([low, high])
    return tuple((a, b) for a, b in out)


# ---------------------------------------------------------------------------
# View — one resolved glyph set, read through the pen, memoised
# ---------------------------------------------------------------------------

class View:
    """Everything the adapters may ask a resolved glyph set.

    One instance per :func:`~phene_type.evaluate.skeleton_eval.evaluate` call.
    Readings are memoised because the bowl letters share almost all of theirs
    (nine adapters read b's counter box), and every reading returns ``None``
    rather than raising when the glyph, edge or counter is absent — a corpus
    without a ``q`` is a coverage fact, not an error.
    """

    def __init__(self, glyphs: Mapping[str, ResolvedGlyph],
                 reach: Mapping[str, tuple[float, float]] | None = None
                 ) -> None:
        self.glyphs = glyphs
        #: Per glyph, ``(left, right)``: the ink the genome's renderer draws
        #: past the body on each side (the module docstring's fourth model).
        self._reach = dict(reach or {})
        self._cache: dict[tuple, object] = {}

    # -- the raw objects ---------------------------------------------------

    def glyph(self, name: str) -> ResolvedGlyph | None:
        return self.glyphs.get(name)

    def segments(self, name: str, parent: str | None = None
                 ) -> tuple[Segment, ...]:
        glyph = self.glyph(name)
        if glyph is None:
            return ()
        return tuple(s for s in glyph.segments
                     if parent is None or s.parent_edge == parent)

    def node(self, name: str, junction: str) -> Point | None:
        glyph = self.glyph(name)
        if glyph is None:
            return None
        for node in glyph.junctions:
            if node.id == junction:
                return node.position
        for terminal in glyph.terminals:
            if terminal.id == junction:
                return terminal.position
        return None

    # -- the frame ---------------------------------------------------------

    def reach(self, name: str) -> tuple[float, float]:
        """``(left, right)``: the ink drawn past the body on each side; zero
        for a genome whose renderer draws none."""
        return self._reach.get(name, (0.0, 0.0))

    def width(self, name: str) -> float | None:
        """The glyph's ink width.  ARCHITECTURE §4 *defines* the h-frame as the
        ink body, so this is exact and is never taken from the swept box; a
        renderer's reach past the body widens it (the fourth model)."""
        glyph = self.glyph(name)
        if glyph is None:
            return None
        span = float(glyph.frame.body_right) - float(glyph.frame.body_left)
        if name in self._reach:
            left, right = self._reach[name]
            span = span + left + right
        return span if span > 0 else None

    def reference(self, name: str) -> float | None:
        """Cap height for an uppercase or digit subject, x-height otherwise —
        the ``_over_ref`` rule of ``domains.json``'s reference table."""
        glyph = self.glyph(name)
        if glyph is None:
            return None
        upper = name[:1].isupper() or name in _DIGIT_NAMES
        return float(glyph.frame.cap_height if upper else glyph.frame.x_height)

    def stem(self, name: str) -> float | None:
        glyph = self.glyph(name)
        return None if glyph is None else float(glyph.style.stem_width)

    # -- swept readings ----------------------------------------------------

    def ink(self, name: str) -> Box | None:
        """The whole glyph's swept ink box, buried rail dropped."""
        key = ("ink", name)
        if key not in self._cache:
            glyph = self.glyph(name)
            kept: list[np.ndarray] = []
            for segment in (glyph.segments if glyph else ()):
                points = _rail(glyph, segment)
                points = points[~_buried(glyph, points, segment.id,
                                         _pen(glyph, segment))]
                if len(points):
                    kept.append(points)
            box = _box(np.concatenate(kept)) if kept else None
            if box is not None and name in self._reach:
                # Read from the frame, not the swept box: the reach is the
                # ink past the frame's edge, and a stroke ending obliquely
                # (A's feet, x's arms) loses its cap's corner from the sweep.
                left, right = self._reach[name]
                frame = glyph.frame
                box = (float(frame.body_left) - left if left else box[0],
                       box[1],
                       float(frame.body_right) + right if right else box[2],
                       box[3])
            self._cache[key] = box
        return self._cache[key]  # type: ignore[return-value]

    def edge_ink(self, name: str, *parents: str) -> Box | None:
        """The swept ink box of one or more named parent edges, buried rail kept.

        A bowl's outer rail is what "how far right does this bowl reach" means,
        and none of it is buried; dropping the inner rail's buried half would
        cost nothing and cost a pass over every other stroke, so this reading
        stays whole.  Several parents are given where the population's own
        subject is a *band* of the glyph rather than one edge — the
        semicolon's lower mark is its dot and its tail together.
        """
        key = ("edge", name, parents)
        if key not in self._cache:
            glyph = self.glyph(name)
            kept = [_rail(glyph, s) for parent in parents
                    for s in self.segments(name, parent)]
            kept = [k for k in kept if len(k)]
            self._cache[key] = _box(np.concatenate(kept)) if kept else None
        return self._cache[key]  # type: ignore[return-value]

    def counter(self, name: str, *candidates: str) -> Box | None:
        """A counter's box: its boundary walk, swept, buried rail dropped.

        The walk is :class:`~phene_type.model.resolved.Counter`'s own
        (``BoundarySpan`` per member, with the side that faces the white), so
        this is the description's counter and not a guess at one.  An open
        counter is closed by its own rail and NOT by ``opening_chord``: the
        chord runs between two *centreline* points, so on u it would carry
        the box out to the two stems' axes and report a counter half a stem
        too wide on either side.  The rails already reach the mouth -- u's
        stems run to the x-line -- so the open side needs nothing added.
        """
        key = ("counter", name, candidates)
        if key in self._cache:
            return self._cache[key]  # type: ignore[return-value]
        glyph = self.glyph(name)
        # Several candidate ids where one feature has two names across the
        # alternates a genome may pick: g's upper counter is `counter` when the g is double-storey
        # and `bowl` when it is single-storey, and the population's row is
        # about the eye either way.  First match wins, in the order given.
        by_id = {c.id: c for c in (glyph.counters if glyph else ())}
        found = next((by_id[c] for c in candidates if c in by_id), None)
        if found is None:
            self._cache[key] = None
            return None
        segments = {s.id: s for s in glyph.segments}
        kept: list[np.ndarray] = []
        for span in found.boundary:
            segment = segments.get(span.segment)
            if segment is None:
                continue
            # sub_path REVERSES the geometry when t1 < t0, which would flip the
            # meaning of `side`; the span's side is stated in the segment's own
            # direction, so the walk is taken forwards and only the order is
            # lost -- and a box does not care about order.
            piece = geo.sub_path(segment.centerline,
                                 min(span.t0, span.t1), max(span.t0, span.t1))
            points = _rail(glyph, segment, piece, span.side)
            points = points[~_buried(glyph, points, segment.id,
                                     _pen(glyph, segment))]
            if len(points):
                kept.append(points)
        self._cache[key] = _box(np.concatenate(kept)) if kept else None
        return self._cache[key]  # type: ignore[return-value]

    def stem_edge(self, name: str, side: str, parent: str = "stem"
                  ) -> float | None:
        """The stem's counter-facing ink edge, in font units from ink-left.

        ``side`` is which side of the glyph the stem stands on, so a stem-left
        letter (b, p, P, R, B) reports its *right* edge.  Read from the stem
        itself rather than from the counter box because that is what the
        population reads (``stem_flat_band``: the span over which the counter's
        stem-side boundary IS the flat stem edge) and because a straight rail
        cannot curl.
        """
        segments = self.segments(name, parent)
        glyph = self.glyph(name)
        if not segments or glyph is None:
            return None
        xs = [x for s in segments for x in (_rail(glyph, s)[:, 0])]
        if not xs:
            return None
        return max(xs) if side == "left" else min(xs)

    def stem_outer_edge(self, name: str, side: str, parent: str = "stem"
                        ) -> float | None:
        """The stem's *other* ink edge -- the one facing out of the glyph.

        What a reach past the stem (a's spur) and an inset from the ink edge
        (a's stem inset) are both measured from: the population reads the
        rightmost ink at mid-height, which on a stem-right letter is this edge.
        """
        segments = self.segments(name, parent)
        glyph = self.glyph(name)
        if not segments or glyph is None:
            return None
        xs = [x for s in segments for x in (_rail(glyph, s)[:, 0])]
        if not xs:
            return None
        return min(xs) if side == "left" else max(xs)

    def runs(self, name: str, y: float, xform: Xform | None = None
             ) -> tuple[Run, ...]:
        """The glyph's horizontal ink runs at height ``y``, left to right.

        The population's scanning probes are all written on this one accessor
        (``GlyphGeometry.h_runs``): the ink's runs at a height, and their
        midpoints as an approximate medial axis.  This is the same accessor
        over the ink the nominal pen promises, so a probe of that shape can be
        reproduced step for step rather than paraphrased.

        ``xform`` is applied to the glyph before the scan, which is how the
        population lands one letter on another (``measure_settling.Xform``):
        the map is axis-aligned, so a negative ``ax`` mirrors and a negative
        ``ay`` turns the letter over, and ``y`` is always read in the frame
        the map lands in.
        """
        key = ("outlines", name)
        if key not in self._cache:
            glyph = self.glyph(name)
            built = [_outline(glyph, s) for s in (glyph.segments if glyph
                                                  else ())]
            self._cache[key] = tuple(p for p in built if p is not None)
        spans: list[Run] = []
        for poly in self._cache[key]:  # type: ignore[union-attr]
            spans.extend(_spans(poly, y, xform))
        return _merge(spans)

    def opening(self, name: str, counter: str) -> float | None:
        """An aperture's throat: the mouth chord, less the ink on either end.

        The population's probe is the shortest chord across the outer contour
        whose midpoint is white — the ink-to-ink gap.  The skeleton states the
        chord between the two *centreline* points that bound the opening
        (DESCRIPTION-SPEC §5.1), so the ink gap is that chord minus the half-
        pen at each of its ends.  Approximate at the ends: the pen radius is
        taken across the chord, not along whatever the terminal's cut plane is.
        """
        glyph = self.glyph(name)
        found = next((c for c in (glyph.counters if glyph else ())
                      if c.id == counter), None)
        if found is None or found.opening_chord is None:
            return None
        (x0, y0), (x1, y1) = found.opening_chord
        length = math.hypot(x1 - x0, y1 - y0)
        if length <= 0.0:
            return None
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        by_id = {s.id: s for s in glyph.segments}
        eaten = 0.0
        for span in found.boundary:
            segment = by_id.get(span.segment)
            if segment is None:
                continue
            horizontal, vertical = _pen(glyph, segment)
            eaten = max(eaten, 0.5 * math.hypot(horizontal * ux, vertical * uy))
        return max(length - 2.0 * eaten, 0.0)


#: Digit glyph names, for :meth:`View.reference` — a digit is measured over
#: cap height like an uppercase (``measure_settling._vsuf``).
_DIGIT_NAMES = frozenset({"zero", "one", "two", "three", "four", "five",
                          "six", "seven", "eight", "nine"})


# ---------------------------------------------------------------------------
# the table
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Adapter:
    """One wide measure, and how to read the same ratio off the skeleton.

    ``glyph`` is the subject the report files the row under — the measure's
    own ``subject`` in ``domains.json``, or the first of them for a cross row.
    ``needs`` is every glyph the reading touches, which is what lets the
    report say "not resolved" instead of "no value" when a corpus is partial.
    ``note`` is the approximation, in words, and is empty only when there is
    none to state.

    ``applies`` is the row's **sub-population**, where it has one.  Several
    wide rows are measured over a subset of the corpus — "the faces whose a is
    single-storey" — and a genome outside that subset is not a failure of the
    row, it is outside the question.  The predicate is the population's own
    membership test, applied to the resolved set; ``population`` says in words
    which subset it is, and the report prints that instead of calling the row
    unread for want of a counter.
    """

    measure: str
    glyph: str
    read: Callable[[View], float | None]
    note: str = ""
    needs: tuple[str, ...] = ()
    applies: Callable[[View], bool] | None = None
    population: str = ""

    def glyphs(self) -> tuple[str, ...]:
        return self.needs or (self.glyph,)


# -- readings shared by a family of rows ------------------------------------

def _counter_side(name: str, counter: tuple[str, ...] | str, which: int,
                  over_width: bool = True) -> Callable[[View], float | None]:
    """A counter box edge as a fraction of the glyph's own ink width/reference."""
    ids = (counter,) if isinstance(counter, str) else counter

    def read(view: View) -> float | None:
        box = view.counter(name, *ids)
        span = view.width(name) if over_width else view.reference(name)
        if box is None or not span:
            return None
        if which in (0, 2):     # from the ink's left edge
            return (box[which] + view.reach(name)[0]) / span
        return box[which] / span
    return read


def _stem_edge(name: str, side: str) -> Callable[[View], float | None]:
    def read(view: View) -> float | None:
        edge = view.stem_edge(name, side)
        span = view.width(name)
        if edge is None or not span:
            return None
        return (edge + view.reach(name)[0]) / span
    return read


def _crown(name: str, stem_side: str) -> Callable[[View], float | None]:
    """The horizontal centre of the bowl's topmost ink, over the ink width.

    Approximate: the population takes the centre of the *band* of ink at the
    ink top, so a flat crown reports the middle of the flat.  The pen's rail
    has one topmost sample and its x is taken; on a bowl whose crown is flat
    the two coincide, and on one that is not they differ by less than the
    sampling step.
    """
    def read(view: View) -> float | None:
        glyph = view.glyph(name)
        span = view.width(name)
        if glyph is None or not span:
            return None
        best: tuple[float, float] | None = None
        for segment in view.segments(name, "bowl"):
            rail = _rail(glyph, segment)
            if not len(rail):
                continue
            top = int(np.argmax(rail[:, 1]))
            if best is None or rail[top, 1] > best[0]:
                best = (float(rail[top, 1]), float(rail[top, 0]))
        if best is None:
            return None
        return (best[1] + view.reach(name)[0]) / span
    return read


def _crown_offset(name: str, stem_side: str) -> Callable[[View], float | None]:
    inner = _crown(name, stem_side)

    def read(view: View) -> float | None:
        crown = inner(view)
        if crown is None:
            return None
        sign = 1.0 if stem_side == "left" else -1.0
        return sign * (crown - 0.5)
    return read


def _upper_over_lower(name: str) -> Callable[[View], float | None]:
    """The upper bowl's furthest right reach over the lower's, from ink-left.

    Approximate in *how the two bowls are found*: the population locates the
    waist by probing for the height at which the right edge comes furthest in
    and takes the bands above and below it.  The description already names the
    two bowls (``upper`` / ``lower`` edges), so they are taken by name — the
    same two arcs the probe is hunting for, without the hunt.
    """
    def read(view: View) -> float | None:
        upper = view.edge_ink(name, "upper")
        lower = view.edge_ink(name, "lower")
        ink = view.ink(name)
        if upper is None or lower is None or ink is None:
            return None
        low = lower[2] - ink[0]
        return None if low <= 0 else (upper[2] - ink[0]) / low
    return read


def _bowl_widest(name: str, counter: str, parent: str, want: str
                 ) -> Callable[[View], float | None]:
    """P/R's bowl: its furthest right reach, and the height it happens at.

    The population's band is ``[the bowl counter's floor, the ink top]`` and
    the reading is the furthest right ink inside it; the same band and the
    same reading are taken here over the bowl edge's own outer rail.
    """
    def read(view: View) -> float | None:
        glyph = view.glyph(name)
        box = view.counter(name, counter)
        ink = view.ink(name)  # the band's ceiling, per the population's recipe
        span = view.width(name)
        if glyph is None or box is None or ink is None or not span:
            return None
        best: tuple[float, float] | None = None
        for segment in view.segments(name, parent):
            rail = _rail(glyph, segment)
            inside = rail[(rail[:, 1] >= box[1]) & (rail[:, 1] <= ink[3])]
            if not len(inside):
                continue
            at = int(np.argmax(inside[:, 0]))
            if best is None or inside[at, 0] > best[0]:
                best = (float(inside[at, 0]), float(inside[at, 1]))
        if best is None:
            return None
        if want == "reach":
            return (best[0] - ink[0]) / span
        height = ink[3] - ink[1]
        return None if height <= 0 else (best[1] - ink[1]) / height
    return read


def _bowl_skeleton_widest(name: str, parent: str, want: str
                          ) -> Callable[[View], float | None]:
    """R's bowl CENTRELINE at its furthest right, and the height it happens at.

    The population recovers a centreline from ink by one rule (*the midpoint
    of an ink run is that stroke's centreline*); a
    :class:`ResolvedGlyph` **is** the centreline, so this
    reading has no recovery step and no approximation of any kind — not the
    sweep, not the overshoot, not the taper.  The extreme is taken over the
    named edge's own centreline samples, so the description's bowl is what is
    read and no other stroke can be picked up.

    ``want`` is ``"h"`` for ``R_bowl_right_over_ink_width`` and ``"v"`` for
    ``R_bowl_skeleton_widest_v_over_ink_height``: one waypoint, two
    coordinates, one adapter.  Each stands in its own frame, the glyph's swept
    ink box on that axis, copied from the probe.
    """
    def read(view: View) -> float | None:
        glyph = view.glyph(name)
        ink = view.ink(name)
        if glyph is None or ink is None:
            return None
        best: tuple[float, float] | None = None
        for segment in view.segments(name, parent):
            points = _samples(segment.centerline)
            if not len(points):
                continue
            at = int(np.argmax(points[:, 0]))
            if best is None or points[at, 0] > best[0]:
                best = (float(points[at, 0]), float(points[at, 1]))
        if best is None:
            return None
        if want == "h":
            # The denominator is the FRAME's body span, exactly as
            # `_bowl_widest` takes it: a stroke ending obliquely loses the
            # corner of its cap, so the swept box under-reports R's ink width
            # (510 against a compiled 529) while the frame IS it.
            span = view.width(name)
            return None if not span else (best[0] - ink[0]) / span
        height = ink[3] - ink[1]
        return None if height <= 0 else (best[1] - ink[1]) / height
    return read


def _bowl_skeleton_bottom(name: str, parent: str
                          ) -> Callable[[View], float | None]:
    """The column at which a's bowl CENTRELINE is lowest, over the ink width.

    The INK twin of this row is in :data:`OUT_OF_SCOPE` with a measurement: it
    cuts 0.005 x-heights above the glyph's own ink bottom, which on a real `a`
    is inside the bowl's *overshoot*, and a skeleton that stops on the
    baseline has no such slice (0.9267 against a compiled 0.3978).  **The
    centreline row has neither problem**, and that is why it exists: it names
    the bowl segment, so the foot cannot be picked up, and a centreline has no
    overshoot to be inside or outside of.
    """
    def read(view: View) -> float | None:
        glyph = view.glyph(name)
        ink = view.ink(name)
        if glyph is None or ink is None:
            return None
        span = ink[2] - ink[0]
        if span <= 0:
            return None
        best: tuple[float, float] | None = None
        for segment in view.segments(name, parent):
            points = _samples(segment.centerline)
            if not len(points):
                continue
            at = int(np.argmin(points[:, 1]))
            if best is None or points[at, 1] < best[1]:
                best = (float(points[at, 0]), float(points[at, 1]))
        return None if best is None else (best[0] - ink[0]) / span
    return read


def _ink_box_ratio(first: str, second: str, axis: int
                   ) -> Callable[[View], float | None]:
    """One glyph's ink box against another's, on one axis (§ punctuation rows).

    The population divides two ink bounding boxes.  The pen reproduces both,
    and for the dot family it does so exactly: ARCHITECTURE §4 gives a cut
    terminal no inset, so a ``tittle``'s centreline extent *is* its ink height
    and the pen adds nothing at either end.
    """
    def read(view: View) -> float | None:
        a, b = view.ink(first), view.ink(second)
        if a is None or b is None:
            return None
        denominator = b[axis + 2] - b[axis]
        return None if denominator <= 0 else (a[axis + 2] - a[axis]) / denominator
    return read


def _band_ratio(name: str, upper: str, lower: str, axis: int
                ) -> Callable[[View], float | None]:
    """Two edges of one glyph, box against box (colon's two dots)."""
    def read(view: View) -> float | None:
        a, b = view.edge_ink(name, upper), view.edge_ink(name, lower)
        if a is None or b is None:
            return None
        denominator = b[axis + 2] - b[axis]
        return None if denominator <= 0 else (a[axis + 2] - a[axis]) / denominator
    return read


def _edge_over_glyph(name: str, parents: tuple[str, ...], other: str, axis: int
                     ) -> Callable[[View], float | None]:
    """One band of one glyph against another whole glyph's ink box."""
    def read(view: View) -> float | None:
        a, b = view.edge_ink(name, *parents), view.ink(other)
        if a is None or b is None:
            return None
        denominator = b[axis + 2] - b[axis]
        return None if denominator <= 0 else (a[axis + 2] - a[axis]) / denominator
    return read


def _node_over_reference(name: str, node: str) -> Callable[[View], float | None]:
    def read(view: View) -> float | None:
        point = view.node(name, node)
        span = view.reference(name)
        return None if point is None or not span else point[1] / span
    return read


def _bar_centre(name: str, parent: str) -> Callable[[View], float | None]:
    """A bar's centreline height over the reference.  ``space: centreline`` —
    the population measured the *midline* of the bar's ink, which is the
    centreline, so this row has no approximation at all."""
    def read(view: View) -> float | None:
        glyph = view.glyph(name)
        span = view.reference(name)
        if glyph is None or not span:
            return None
        ys = [point[1] for segment in view.segments(name, parent)
              for cubic in segment.centerline for point in cubic]
        return None if not ys else (0.5 * (min(ys) + max(ys))) / span
    return read


def _glyph_width_over(name: str, over: str) -> Callable[[View], float | None]:
    def read(view: View) -> float | None:
        span = view.width(name)
        if span is None:
            return None
        if over == "stem":
            stem = view.stem(name)
            return None if not stem else span / stem
        reference = view.reference(name)
        return None if not reference else span / reference
    return read


def _counter_width(name: str, counter: str) -> Callable[[View], float | None]:
    def read(view: View) -> float | None:
        box = view.counter(name, counter)
        span = view.width(name)
        if box is None or not span:
            return None
        return (box[2] - box[0]) / span
    return read


def _aperture(name: str, counter: str) -> Callable[[View], float | None]:
    def read(view: View) -> float | None:
        throat = view.opening(name, counter)
        span = view.reference(name)
        return None if throat is None or not span else throat / span
    return read


def _edge_left_over_width(name: str, parent: str
                          ) -> Callable[[View], float | None]:
    def read(view: View) -> float | None:
        box, ink, span = (view.edge_ink(name, parent), view.ink(name),
                          view.width(name))
        if box is None or ink is None or not span:
            return None
        return (box[0] - ink[0]) / span
    return read


def _a_spur(over: str) -> Callable[[View], float | None]:
    """a's spur: how far past the stem's own right edge the foot reaches.

    Approximate in the *band*: the population takes the rightmost ink in the
    lowest 8 % of the x-height, which on a serif face reports the serif.  The
    description names the spur, so the spur edge is taken by name.

    One numerator, two rows: ``measure_wide.m_spurs`` divides that same reach
    by the ink width and by the lowercase stem and lands both.  The second is
    filed under a *stroke-thickness* domain because of what it divides by, not
    because of what it measures — it is a reach either way.
    """
    def read(view: View) -> float | None:
        spur = view.edge_ink("a", "spur")
        edge = view.stem_outer_edge("a", "right")
        span = view.width("a") if over == "width" else view.stem("a")
        if spur is None or edge is None or not span:
            return None
        return (spur[2] - edge) / span
    return read


def _a_stem_inset(over: str) -> Callable[[View], float | None]:
    def read(view: View) -> float | None:
        edge = view.stem_outer_edge("a", "right")
        glyph = view.glyph("a")
        span = view.width("a")
        if edge is None or glyph is None or not span:
            return None
        inset = float(glyph.frame.body_right) + view.reach("a")[1] - edge
        if over == "width":
            return inset / span
        stem = view.stem("a")
        return None if not stem else inset / stem
    return read


def _j_tail_reach(view: View) -> float | None:
    """J's tail: how far left of the stem's left edge the ink starts.

    The population reads the stem's left edge from the rightmost run high in
    the glyph and reports it as a fraction of the ink width from ink-left; a J
    with no tail reads near zero.  Here the stem is named, so its left edge is
    taken directly.
    """
    edge = view.stem_edge("J", "right")
    ink = view.ink("J")
    span = view.width("J")
    if edge is None or ink is None or not span:
        return None
    return (edge - ink[0]) / span


def _a_counter_right(view: View) -> float | None:
    box = view.counter("a", "bowl")
    span = view.width("a")
    if box is None or not span:
        return None
    return (box[2] + view.reach("a")[0]) / span


def _foot_gap(view: View) -> float | None:
    """A's feet: the white between them at the baseline.

    Approximate: the population takes the gap between the two ink runs on the
    baseline itself; the open counter's box is at its widest there, so its
    width is that gap, and the two differ only by the counter's box being
    measured over its whole (very short) baseline-adjacent band.
    """
    box = view.counter("A", "lower")
    span = view.width("A")
    return None if box is None or not span else (box[2] - box[0]) / span


#: The population's loop band for g: from the glyph's ink bottom up to this
#: fraction of the x-height (``measure_settling.m_g``'s ``0.05 * xh``).
_LOOP_BAND = 0.05


def _g_loop_left(view: View) -> float | None:
    """How far the loop reaches left, in the loop's own band.

    The population walks the band ``[ink bottom, 0.05 × x-height]`` and takes
    the leftmost ink in it: on the 46 faces that have the row, that is the
    glyph's own ink-left, so the row reads exactly 0 and is INVARIANT.  The
    same band is walked here over every stroke's rail, so it answers for a
    binocular g (whose loop is a closed lower bowl) and a single-storey one
    (whose loop is a tail) without naming either.
    """
    glyph = view.glyph("g")
    ink = view.ink("g")
    span = view.width("g")
    if glyph is None or ink is None or not span:
        return None
    ceiling = _LOOP_BAND * float(glyph.frame.x_height)
    lowest: float | None = None
    for segment in glyph.segments:
        rail = _rail(glyph, segment)
        band = rail[(rail[:, 1] >= ink[1]) & (rail[:, 1] <= ceiling)]
        if len(band):
            here = float(band[:, 0].min())
            lowest = here if lowest is None else min(lowest, here)
    return None if lowest is None else max(lowest - ink[0], 0.0) / span


#: Scanlines a run-midpoint probe walks across its band.  The population's
#: own count (``measure_settling.skeleton_defect``), kept so the two readings
#: sample the same heights and not merely the same band.
_SCANLINES = 300
#: The x-height band the congruence probes compare over
#: (``measure_probe_batch.BAND_LO/BAND_HI``).
_CONGRUENCE_BAND = (0.02, 0.98)


def _n_u_congruence(view: View) -> float | None:
    """n turned a half circle onto u: the run-midpoint residual, in stems.

    The population's probe (``measure_probe_batch.p_congruence``) rotates n
    180°, lands it on u's stem — n's LEFT ink edge at mid x-height onto u's
    RIGHT one, with nothing scaled on either axis — and takes the rms distance
    between paired ink-run midpoints over the x-height band, divided by the
    lowercase stem.  Every step of that is reproduced here on the nominal pen,
    on the same 300 scanlines, with the same rule that a scanline whose two
    run counts differ is dropped rather than paired across the change.

    Approximate in the ink, and the approximation **cancels**: a run midpoint
    is moved by the terminal that ends the run, and here the two sides of the
    subtraction are the same two strokes under a rigid map, so whatever the
    terminals do to one they do to the other.  Checked against the compiled
    grotesque and humanist: the ink reads 0.0000 and the skeleton reads
    0.0000 on both.  The residual's zero is therefore exact — which is the
    whole of what this row asks, n and u being one drawing turned over or
    not being one at all.
    """
    n, u = view.glyph("n"), view.glyph("u")
    stem = view.stem("n")
    if n is None or u is None or not stem:
        return None
    x_height = float(u.frame.x_height)
    source, target = view.runs("n", 0.5 * x_height), view.runs("u", 0.5 * x_height)
    if not source or not target:
        return None
    # rotate180 landed on the stem: x -> (u's right edge + n's left edge) - x,
    # y -> x-height - y.  `measure_settling.aligned_transform`, written out.
    xform = (-1.0, target[-1][1] + source[0][0], -1.0, x_height)
    low, high = (bound * x_height for bound in _CONGRUENCE_BAND)
    total, paired = 0.0, 0
    for step in range(_SCANLINES):
        y = low + (high - low) * (step + 0.5) / _SCANLINES
        ours, theirs = view.runs("n", y, xform), view.runs("u", y)
        if len(ours) != len(theirs):
            continue
        for a, b in zip(ours, theirs):
            total += (0.5 * (a[0] + a[1]) - 0.5 * (b[0] + b[1])) ** 2
            paired += 1
    return None if not paired else math.sqrt(total / paired) / stem


#: The population's own storey test (``measure_settling.SINGLE_STOREY_A_TOP``):
#: an a whose bowl counter clears this fraction of the x-height is single-
#: storey.  The corpus's two clusters are 0.42-0.56 and 0.84-0.89, with
#: nothing between, so the threshold is not a close call in either direction.
_SINGLE_STOREY_A_TOP = 0.75


def _a_is_single_storey(view: View) -> bool:
    box, glyph = view.counter("a", "bowl"), view.glyph("a")
    if box is None or glyph is None or not glyph.frame.x_height:
        return False
    return box[3] / float(glyph.frame.x_height) > _SINGLE_STOREY_A_TOP


def _a_b_bowl_delta(which: int) -> Callable[[View], float | None]:
    """a's bowl counter against b's, one coordinate, each over its x-height.

    V2 §8.4's sharing hypothesis says a/single and b are the same drawing
    mirrored, and the population tests it by differencing the two counter
    boxes coordinate by coordinate in each glyph's own frame.  The floor and
    the ceiling need no mirror — only the horizontal pair does — so these two
    rows are a plain subtraction of two readings taken the same way.

    Which is why the pen's biases do not survive: the overshoot the skeleton
    does not carry and the taper it does not carry are the same on both
    counters, and the difference cancels them.  Measured on the shipped
    ``test-single-storey``, whose a IS single-storey: the skeleton reads the
    two counters at [76.1, 448.9] where the compiled font reads [62, 463],
    and both give a floor delta and a ceiling delta of exactly 0.
    """
    def read(view: View) -> float | None:
        first, second = view.glyph("a"), view.glyph("b")
        theirs, ours = view.counter("a", "bowl"), view.counter("b", "bowl")
        if first is None or second is None or theirs is None or ours is None:
            return None
        a_reference = float(first.frame.x_height)
        b_reference = float(second.frame.x_height)
        if not a_reference or not b_reference:
            return None
        return theirs[which] / a_reference - ours[which] / b_reference
    return read


def _f_stem_centre(view: View) -> float | None:
    """f's stem centre at mid x-height, over the glyph's ink width.

    The population's probe (``measure_samples.p_f_stem_centre``) takes the
    WIDEST ink run at 0.50 x-height — below the crossbar and above the foot,
    so that run is the stem — and reports its midpoint from ink-left.  The
    same scan is taken here on the nominal pen.

    Exact where the reading is, approximate only in its frame.  A stem's
    horizontal run is symmetric about its own centreline whatever the pen's
    width, so the midpoint of the pen's run IS the stem's axis: against the
    compiled fonts the run itself agrees to half a unit ([82, 170] on both,
    grotesque).  The width and the left datum are the **frame's** body, not
    the swept box, which is this module's standing rule for a width (§4
    defines the h-frame as the ink body) and matters here: on the humanist f
    the pen's box is [8.2, 272.5] where the compiled ink's is [0, 269], and
    normalising by the swept box would move the answer 0.023 — a third of the
    population's sd — for nothing but terminals the pen does not carry.  In
    the frame, the five shipped genomes read 0.4500 against a compiled ink of
    0.4486-0.4517.
    """
    glyph = view.glyph("f")
    span = view.width("f")
    if glyph is None or not span:
        return None
    runs = view.runs("f", 0.5 * float(glyph.frame.x_height))
    if not runs:
        return None
    widest = max(runs, key=lambda run: run[1] - run[0])
    left = float(glyph.frame.body_left) - view.reach("f")[0]
    return (0.5 * (widest[0] + widest[1]) - left) / span


def _paren_span(view: View) -> float | None:
    right, left = view.ink("parenright"), view.ink("parenleft")
    if right is None or left is None:
        return None
    span = left[3] - left[1]
    return None if span <= 0 else (right[3] - right[1]) / span


def _quotedbl_mark(view: View) -> float | None:
    """quotedblright's marks against quoteright's, mark for mark.

    The population averages the two columns' ink widths; the description makes
    the two marks one drawing used twice, so either edge's box answers and the
    left one is taken.
    """
    mark = view.edge_ink("quotedblright", "left")
    single = view.ink("quoteright")
    if mark is None or single is None:
        return None
    span = single[2] - single[0]
    return None if span <= 0 else (mark[2] - mark[0]) / span


def _b_upper_foot(view: View) -> float | None:
    box, ink = view.counter("B", "counter"), view.ink("B")
    if box is None or ink is None:
        return None
    height = ink[3] - ink[1]
    return None if height <= 0 else (box[1] - ink[1]) / height


#: The declared bias every counter ceiling/floor reading carries.
_OVERSHOOT = ("the skeleton stops on the frame; overshoot is the renderer's "
              "(ARCHITECTURE §7.3), so this reads about frame.overshoot "
              "(12/1000 em on the shipped genomes) inside the ink's own edge")
#: Ink edge vs centreline, the sweep's own approximation.
_SWEPT = ("an ink edge, read off the nominal pen swept along the centreline "
          "(module docstring); exact wherever the frame's inset law places it")


ADAPTERS: tuple[Adapter, ...] = (
    # -- INVARIANT: bowl geometry ------------------------------------------
    Adapter("B_counter_attach_lo_over_cap_height", "B",
            _counter_side("B", "counter", 1, over_width=False),
            "the population's attach band is the span over which the eye's "
            "stem-side boundary IS the flat stem edge; its floor is where "
            "the waist both bowls share meets the stem, the eye's floor -- "
            "an ink edge, half the waist above its centreline node"),
    Adapter("B_counter_counter_bottom_over_cap_height", "B",
            _counter_side("B", "counter", 1, over_width=False), _OVERSHOOT),
    Adapter("B_upper_foot_over_ink_height", "B", _b_upper_foot, _OVERSHOOT),
    Adapter("B_upper_over_lower", "B", _upper_over_lower("B")),
    Adapter("eight_upper_over_lower", "eight", _upper_over_lower("eight")),
    Adapter("three_upper_over_lower", "three", _upper_over_lower("three")),
    Adapter("P_bowl_widest_reach_over_ink_width", "P",
            _bowl_widest("P", "counter", "bowl", "reach"), _SWEPT),
    Adapter("g_loop_left_over_ink_width", "g", _g_loop_left, _SWEPT),
    # -- INVARIANT: the two centreline rows, exact -------------------------
    Adapter("E_midarm_centre_over_cap_height", "E", _bar_centre("E", "arm2")),
    Adapter("H_bar_centre_over_cap_height", "H", _bar_centre("H", "bar")),
    # -- INVARIANT: punctuation congruences --------------------------------
    Adapter("colon_lower_over_period_height_ratio", "colon",
            _edge_over_glyph("colon", ("lower",), "period", 1),
            needs=("colon", "period")),
    Adapter("colon_lower_over_period_width_ratio", "colon",
            _edge_over_glyph("colon", ("lower",), "period", 0),
            needs=("colon", "period")),
    Adapter("colon_upper_over_lower_dot_height_ratio", "colon",
            _band_ratio("colon", "upper", "lower", 1)),
    Adapter("colon_upper_over_lower_dot_width_ratio", "colon",
            _band_ratio("colon", "upper", "lower", 0)),
    Adapter("semicolon_lower_over_comma_height_ratio", "semicolon",
            _edge_over_glyph("semicolon", ("lower.dot", "lower.tail"),
                             "comma", 1),
            "the population bands the semicolon's ink and takes the lower "
            "band; the description already names that band -- the lower dot "
            "and its tail -- so the two edges are taken by name",
            needs=("semicolon", "comma")),
    Adapter("question_over_period_dot_height_ratio", "question",
            _edge_over_glyph("question", ("dot",), "period", 1),
            needs=("question", "period")),
    Adapter("quoteleft_over_quoteright_height_ratio", "quoteleft",
            _ink_box_ratio("quoteleft", "quoteright", 1),
            needs=("quoteleft", "quoteright")),
    Adapter("quotedblright_mark_width_over_single_ratio", "quotedblright",
            _quotedbl_mark, needs=("quotedblright", "quoteright")),
    Adapter("parenright_over_parenleft_span_ratio", "parenright", _paren_span,
            needs=("parenright", "parenleft")),
    # -- INVARIANT: a sub-population row, the a/single sharing claim ---------
    Adapter("a@single_storey_vs_b_bowl_floor_delta", "a", _a_b_bowl_delta(1),
            "a difference of two counter readings taken the same way, so the "
            "pen's overshoot and taper biases cancel; validated against the "
            "compiled test-single-storey, where ink and skeleton both read 0",
            needs=("a", "b"), applies=_a_is_single_storey,
            population="faces whose a is single-storey — the row's own "
                       "subject population, and the genome's a is not one"),
    Adapter("a@single_storey_vs_b_bowl_ceiling_delta", "a", _a_b_bowl_delta(3),
            "as the floor row: a difference of two same-recipe counter "
            "readings, so the pen's biases cancel",
            needs=("a", "b"), applies=_a_is_single_storey,
            population="faces whose a is single-storey — the row's own "
                       "subject population, and the genome's a is not one"),

    # -- BANDED: the bowl family, one recipe -------------------------------
    Adapter("a_counter_right_over_ink_width", "a", _a_counter_right, _SWEPT),
    Adapter("a_stem_edge_over_ink_width", "a", _stem_edge("a", "right")),
    Adapter("b_counter_left_over_ink_width", "b",
            _counter_side("b", "bowl", 0), _SWEPT),
    Adapter("b_stem_edge_over_ink_width", "b", _stem_edge("b", "left")),
    Adapter("d_counter_right_over_ink_width", "d",
            _counter_side("d", "bowl", 2), _SWEPT),
    Adapter("d_stem_edge_over_ink_width", "d", _stem_edge("d", "right")),
    Adapter("p_counter_left_over_ink_width", "p",
            _counter_side("p", "bowl", 0), _SWEPT),
    Adapter("p_stem_edge_over_ink_width", "p", _stem_edge("p", "left")),
    Adapter("q_counter_right_over_ink_width", "q",
            _counter_side("q", "bowl", 2), _SWEPT),
    Adapter("q_stem_edge_over_ink_width", "q", _stem_edge("q", "right")),
    Adapter("P_counter_left_over_ink_width", "P",
            _counter_side("P", "counter", 0), _SWEPT),
    Adapter("P_stem_edge_over_ink_width", "P", _stem_edge("P", "left")),
    Adapter("R_counter_left_over_ink_width", "R",
            _counter_side("R", "counter", 0), _SWEPT),
    Adapter("R_counter_right_over_ink_width", "R",
            _counter_side("R", "counter", 2), _SWEPT),
    Adapter("R_counter_top_over_cap_height", "R",
            _counter_side("R", "counter", 3, over_width=False), _OVERSHOOT),
    Adapter("R_stem_edge_over_ink_width", "R", _stem_edge("R", "left")),
    Adapter("B_belly_counter_bottom_over_cap_height", "B",
            _counter_side("B", "belly", 1, over_width=False), _OVERSHOOT),
    Adapter("B_belly_counter_left_over_ink_width", "B",
            _counter_side("B", "belly", 0), _SWEPT),
    Adapter("B_belly_stem_edge_over_ink_width", "B", _stem_edge("B", "left")),
    Adapter("B_counter_counter_left_over_ink_width", "B",
            _counter_side("B", "counter", 0), _SWEPT),
    Adapter("B_counter_counter_top_over_cap_height", "B",
            _counter_side("B", "counter", 3, over_width=False), _OVERSHOOT),
    Adapter("B_counter_stem_edge_over_ink_width", "B", _stem_edge("B", "left")),
    Adapter("g_counter_counter_top_over_x_height", "g",
            _counter_side("g", ("counter", "bowl"), 3, over_width=False),
            _OVERSHOOT + "; the upper counter is the counter named `counter` on a double-storey "
            "g and `bowl` on a single-storey one -- the same feature, and the "
            "population's row is about it either way"),
    Adapter("R_bowl_widest_v_over_ink_height", "R",
            _bowl_widest("R", "counter", "bowl", "at"), _SWEPT),
    Adapter("R_bowl_widest_reach_over_ink_width", "R",
            _bowl_widest("R", "counter", "bowl", "reach"), _SWEPT),
    Adapter("b_crown_h_over_ink_width", "b", _crown("b", "left")),
    Adapter("b_crown_offset_over_ink_width", "b", _crown_offset("b", "left")),
    # -- BANDED: counters that are not bowls -------------------------------
    Adapter("o_counter_aspect_ratio", "o", lambda view: (
        None if (box := view.counter("o", "inner")) is None
        or (box[3] - box[1]) <= 0 else (box[2] - box[0]) / (box[3] - box[1])),
        "width over height of the same swept counter, so the pen's bias "
        "cancels on both axes except for contrast"),
    Adapter("u_counter_width_over_ink_width", "u", _counter_width("u", "inner"),
            _SWEPT),
    Adapter("U_counter_width_over_ink_width", "U", _counter_width("U", "inner"),
            _SWEPT),
    Adapter("A_foot_gap_over_ink_width", "A", _foot_gap, _SWEPT),
    Adapter("f_stem_centre_over_ink_width", "f", _f_stem_centre,
            "the population's own scan — the widest ink run at mid x-height "
            "— on the nominal pen, whose run is symmetric about the stem's "
            "axis; the width is the frame's body and not the swept box, and "
            "the reading agrees with the compiled font to 0.0017"),
    # -- BANDED: whole-glyph widths, exact from the frame ------------------
    Adapter("l_width_over_lc_stem", "l", _glyph_width_over("l", "stem")),
    Adapter("M_width_over_cap_height", "M", _glyph_width_over("M", "reference")),
    Adapter("y_width_over_x_height", "y", _glyph_width_over("y", "reference")),
    # The v's and the x's are the y's reading on their own glyphs: both stand
    # on the body's two limits, and the frame span reads the compiled ink to
    # within 0.4 units on the shipped grotesque, the humanist and
    # demo-contrast (473.6 / 474.0, 497.1 / 497.0; renderer grotesque, seed
    # 7).  The a's row is FREE and needs no classification.
    Adapter("v_ink_width_over_x_height", "v",
            _glyph_width_over("v", "reference")),
    Adapter("x_ink_width_over_x_height", "x",
            _glyph_width_over("x", "reference")),
    # ... and the m's and the w's, which stand on the same two limits: the
    # frame span reads the compiled ink to within 1.0 unit on the shipped
    # grotesque (700.5 / 701.0 both), the humanist (735.7 / 736.0 both) and
    # demo-contrast (700.5 / 701.0, 700.0); renderer grotesque, seed 7.
    Adapter("m_ink_width_over_x_height", "m",
            _glyph_width_over("m", "reference")),
    Adapter("w_ink_width_over_x_height", "w",
            _glyph_width_over("w", "reference")),
    # ... and the k's: its stem on the left limit, its arm's and leg's ends
    # on the right; the frame span reads the compiled ink exactly on the
    # shipped grotesque (425.0 / 425.0), demo-contrast (425.0 / 425.0) and
    # the humanist (440.0 / 440.0); renderer grotesque, seed 7.
    Adapter("k_ink_width_over_x_height", "k",
            _glyph_width_over("k", "reference")),
    # ... and the capital widths.  Every one is the same reading as M's above
    # and carries the same absence of approximation: `View.width` takes the
    # span from the FRAME, and ARCHITECTURE §4 defines the h-frame as the ink
    # body, so the frame span IS the capital's ink width.
    #
    # ELEVEN, not twelve: `I` is OUT OF SCOPE and the measurement that put it
    # there is in that table.  The other eleven reproduce the ink probe's own
    # reading on our own compiled build to within HALF A FONT UNIT
    # (tests/test_skeleton_eval.py, §5).
    *(Adapter(f"{ch}_ink_width_over_cap_height", ch,
              _glyph_width_over(ch, "reference"))
      for ch in "ADEFHKLNRUV"),
    # -- BANDED: a congruence residual, read by scanning -------------------
    Adapter("n_vs_u_skeleton_rms_over_lc_stem", "n", _n_u_congruence,
            "the population's own probe, step for step, on the nominal pen's "
            "ink (View.runs); the terminals that move a run midpoint move "
            "both sides of this subtraction, so the bias cancels and the "
            "compiled font reads the same 0.0000 the skeleton does",
            needs=("n", "u")),
    # -- BANDED: reaches, insets and throats -------------------------------
    Adapter("a_spur_over_ink_width", "a", _a_spur("width")),
    Adapter("a_spur_over_lc_stem", "a", _a_spur("stem")),
    Adapter("a_stem_inset_over_ink_width", "a", _a_stem_inset("width")),
    Adapter("a_stem_inset_over_lc_stem", "a", _a_stem_inset("stem")),
    Adapter("J_tail_left_reach_over_ink_width", "J", _j_tail_reach),
    # -- BANDED: the three CENTRELINE rows, exact, no sweep ----------------
    # One waypoint of R's bowl, both coordinates, one adapter; and a's bowl
    # floor.  WIDTH-ADAPTERS §2.2.
    Adapter("R_bowl_right_over_ink_width", "R",
            _bowl_skeleton_widest("R", "bowl", "h"),
            "a CENTRELINE row: the population recovers a centreline as an ink "
            "run's midpoint and a ResolvedGlyph is one, so this reads the "
            "resolved bowl segment directly and makes no approximation"),
    Adapter("R_bowl_skeleton_widest_v_over_ink_height", "R",
            _bowl_skeleton_widest("R", "bowl", "v"),
            "the `v` of the waypoint the row above states the `h` of, off the "
            "same resolved bowl segment.  The POINT is exact -- a centreline "
            "reading with no sweep -- but this row's denominator is the "
            "glyph's own INK HEIGHT, and there is no frame quantity for that "
            "as there is for the width, so the swept box supplies it and " +
            _OVERSHOOT.split(";")[0] + ".  Measured on the shipped grotesque: "
            "683.8 units against a compiled 704.0, so the reading runs about "
            "0.021 of the frame high"),
    Adapter("a_bowl_bottom_skeleton_centre_over_ink_width", "a",
            _bowl_skeleton_bottom("a", "bowl"),
            "a CENTRELINE row, exact; its INK twin is out of scope because "
            "the probe cuts inside the bowl's overshoot, which a centreline "
            "neither has nor needs"),
    Adapter("c_aperture_over_x_height", "c", _aperture("c", "inner")),
    Adapter("C_aperture_over_cap_height", "C", _aperture("C", "inner")),
)


#: Measures tier 1 does not read, and why.  Four families: what only ink has,
#: the footprint of a terminal, a reading that is an identity, and a reading
#: whose approximation is wider than the band it would be judged against.
OUT_OF_SCOPE: Mapping[str, str] = {
    # stroke weight and contrast: the skeleton carries a nominal pen, so a
    # measured thickness would only ever report the genome back to itself.
    "A_bar_weight_over_cap_stem": "stroke weight — ink only, tier 2's",
    "H_bar_weight_over_cap_stem": "stroke weight — ink only, tier 2's",
    "e_bar_weight_over_lc_stem": "stroke weight — ink only, tier 2's",
    "f_bar_weight_over_lc_stem": "stroke weight — ink only, tier 2's",
    "t_bar_weight_over_lc_stem": "stroke weight — ink only, tier 2's",
    "g_link_waist_over_lc_stem": "stroke weight — ink only, tier 2's",
    "o_thick_over_lc_stem": "stroke weight — ink only, tier 2's",
    "a_bowl_entry_weight_over_lc_stem": "stroke weight — ink only, tier 2's",
    "d_bowl_entry_weight_over_lc_stem": "stroke weight — ink only, tier 2's",
    "S_base_thickness_over_body_height": "stroke weight — ink only, tier 2's",
    "s_base_thickness_over_body_height": "stroke weight — ink only, tier 2's",
    "S_crown_thickness_over_body_height": "stroke weight — ink only, tier 2's",
    "s_crown_thickness_over_body_height": "stroke weight — ink only, tier 2's",
    "S_crown_over_spine": "stroke contrast — ink only, tier 2's",
    "s_crown_over_spine": "stroke contrast — ink only, tier 2's",
    "S_base_over_crown": "stroke contrast — ink only, tier 2's",
    # a nick is a step in the union's outline where two strokes' edges nearly
    # meet: the skeleton has no outline, so there is nothing to read
    "a_outline_nick_over_lc_stem": "outline nick — ink only, tier 2's",
    "b_outline_nick_over_lc_stem": "outline nick — ink only, tier 2's",
    "d_outline_nick_over_lc_stem": "outline nick — ink only, tier 2's",
    "g_outline_nick_over_lc_stem": "outline nick — ink only, tier 2's",
    "p_outline_nick_over_lc_stem": "outline nick — ink only, tier 2's",
    "q_outline_nick_over_lc_stem": "outline nick — ink only, tier 2's",
    "y_outline_nick_over_lc_stem": "outline nick — ink only, tier 2's",
    "G_outline_nick_over_lc_stem": "outline nick — ink only, tier 2's",
    "K_outline_nick_over_lc_stem": "outline nick — ink only, tier 2's",
    "Q_outline_nick_over_lc_stem": "outline nick — ink only, tier 2's",
    "R_outline_nick_over_lc_stem": "outline nick — ink only, tier 2's",
    "at_outline_nick_over_lc_stem": "outline nick — ink only, tier 2's",
    "O_contrast_h_over_v": "stroke contrast — ink only, tier 2's",
    "o_contrast_h_over_v": "stroke contrast — ink only, tier 2's",
    "O_contrast_perp_thin_over_thick": "stroke contrast — ink only, tier 2's",
    "o_contrast_perp_thin_over_thick": "stroke contrast — ink only, tier 2's",
    # ink-region residuals and coverage: defined on two ink regions.
    "U_mirror_symmetry_defect": "an ink-area defect — tier 2's",
    # Phase 8 batch 6: the asterisk's ink centroid across its width, the
    # evidence its mirror symmetry is claimed on (0.5 on every face); a
    # symmetry's evidence, not a skeleton position.
    "asterisk_five_centre_h_over_ink_width": "a symmetry's evidence — ink only, tier 2's",
    "asterisk_six_centre_h_over_ink_width": "a symmetry's evidence — ink only, tier 2's",
    "b_vs_d_mirror_ink_defect_full": "an ink-area defect — tier 2's",
    "U_mirror_over_point_defect": "a ratio of ink-area defects — tier 2's",
    "u_mirror_over_point_defect": "a ratio of ink-area defects — tier 2's",
    "u_mirror_edge_residual_max_over_ink_width": "an ink-edge residual — tier 2's",
    "font_junction_mean_ratio": "ink coverage in a window — TEST-PLAN §b's, on ink",
    "n_junction_ratio": "ink coverage in a window — TEST-PLAN §b's, on ink",
    "b_bowl_top_density_ratio": "ink coverage in a window — TEST-PLAN §b's, on ink, at the skeleton-located bowl branch",
    "q_bowl_foot_density_ratio": "ink coverage in a window — TEST-PLAN §b's, on ink, at the skeleton-located bowl branch",
    "E_heel_density_ratio_mean": "ink coverage in a window — TEST-PLAN §b's, on ink, at a two-stroke meeting the ridge locates (tools/measure_two_stroke_junctions.py)",
    "E_top_density_ratio_heavier": "ink coverage in a window — TEST-PLAN §b's, on ink, at a two-stroke meeting the ridge locates (tools/measure_two_stroke_junctions.py)",
    "E_top_density_ratio_mean": "ink coverage in a window — TEST-PLAN §b's, on ink, at a two-stroke meeting the ridge locates (tools/measure_two_stroke_junctions.py)",
    "F_top_density_ratio_heavier": "ink coverage in a window — TEST-PLAN §b's, on ink, at a two-stroke meeting the ridge locates (tools/measure_two_stroke_junctions.py)",
    "F_top_density_ratio_mean": "ink coverage in a window — TEST-PLAN §b's, on ink, at a two-stroke meeting the ridge locates (tools/measure_two_stroke_junctions.py)",
    "J_turn_density_ratio_heavier": "ink coverage in a window — TEST-PLAN §b's, on ink, at a two-stroke meeting the ridge locates (tools/measure_two_stroke_junctions.py)",
    "J_turn_density_ratio_straight": "ink coverage in a window — TEST-PLAN §b's, on ink, at a two-stroke meeting the ridge locates (tools/measure_two_stroke_junctions.py)",
    "L_heel_density_ratio_mean": "ink coverage in a window — TEST-PLAN §b's, on ink, at a two-stroke meeting the ridge locates (tools/measure_two_stroke_junctions.py)",
    "N_foot_density_ratio_heavier": "ink coverage in a window — TEST-PLAN §b's, on ink, at a two-stroke meeting the ridge locates (tools/measure_two_stroke_junctions.py)",
    "N_foot_density_ratio_longer": "ink coverage in a window — TEST-PLAN §b's, on ink, at a two-stroke meeting the ridge locates (tools/measure_two_stroke_junctions.py)",
    "N_top_density_ratio_mean": "ink coverage in a window — TEST-PLAN §b's, on ink, at a two-stroke meeting the ridge locates (tools/measure_two_stroke_junctions.py)",
    "U_spring_left_density_ratio_heavier": "ink coverage in a window — TEST-PLAN §b's, on ink, at a two-stroke meeting the ridge locates (tools/measure_two_stroke_junctions.py)",
    "U_spring_left_density_ratio_mean": "ink coverage in a window — TEST-PLAN §b's, on ink, at a two-stroke meeting the ridge locates (tools/measure_two_stroke_junctions.py)",
    "U_spring_left_density_ratio_straight": "ink coverage in a window — TEST-PLAN §b's, on ink, at a two-stroke meeting the ridge locates (tools/measure_two_stroke_junctions.py)",
    "U_spring_right_density_ratio_straight": "ink coverage in a window — TEST-PLAN §b's, on ink, at a two-stroke meeting the ridge locates (tools/measure_two_stroke_junctions.py)",
    "V_vertex_density_ratio_heavier": "ink coverage in a window — TEST-PLAN §b's, on ink, at a two-stroke meeting the ridge locates (tools/measure_two_stroke_junctions.py)",
    "at_mouth_runs": "the count of white runs across the at sign's mouth chord — an ink reading, tier 2's; evidence of the chord's shape beside the gap it measures",
    # the arch's weight ramp, read perpendicular to the ridge -- thickness, an
    # ink reading, tier 2's (tools/measure_arch_weight.py)
    "n_arch_weight_at_fifth_over_lc_stem": "stroke thickness — ink only, tier 2's",
    # a free end's swell: the widest disc the ink holds at the end (2026-10)
    "c_lower_terminal_swell_over_lc_stem": "stroke thickness — ink only, tier 2's",
    "e_lower_terminal_swell_over_lc_stem": "stroke thickness — ink only, tier 2's",
    "n_arch_weight_at_crown_over_lc_stem": "stroke thickness — ink only, tier 2's",
    "h_arch_weight_at_fifth_over_lc_stem": "stroke thickness — ink only, tier 2's",
    "h_arch_weight_at_crown_over_lc_stem": "stroke thickness — ink only, tier 2's",
    "u_arch_weight_at_descent_over_lc_stem": "stroke thickness — ink only, tier 2's",
    # a tail's weight through its turn and the round's beside it, read along
    # the outer edge's inward normal (tools/measure_tail_weight.py)
    # the a's bowl's thickness through its short lower quadrant over the o's
    # (tools/measure_bowl_modulation.py)
    "a_bowl_weight_22_over_o_22": "stroke thickness — ink only, tier 2's",
    "g_tail_weight_45_over_lc_stem": "stroke thickness — ink only, tier 2's",
    "j_tail_weight_45_over_lc_stem": "stroke thickness — ink only, tier 2's",
    "o_round_weight_45_over_lc_stem": "stroke thickness — ink only, tier 2's",
    "o_round_weight_bottom_over_lc_stem": "stroke thickness — ink only, tier 2's",
    "O_round_weight_45_over_cap_stem": "stroke thickness — ink only, tier 2's",
    "O_round_weight_bottom_over_cap_stem": "stroke thickness — ink only, tier 2's",
    # a stroke's width square to its course as it approaches a junction,
    # over its own plain run (tools/measure_junction_ink.py)
    "E_tee_through_least_width_ratio": "stroke thickness — ink only, tier 2's",
    "F_tee_through_least_width_ratio": "stroke thickness — ink only, tier 2's",
    "H_tee_left_attaching_least_width_ratio": "stroke thickness — ink only, tier 2's",
    "H_tee_left_through_least_width_ratio": "stroke thickness — ink only, tier 2's",
    "H_tee_right_attaching_least_width_ratio": "stroke thickness — ink only, tier 2's",
    "H_tee_right_through_least_width_ratio": "stroke thickness — ink only, tier 2's",
    "I_stem_least_width_ratio": "stroke thickness — ink only, tier 2's",
    "K_branch_through_least_width_ratio": "stroke thickness — ink only, tier 2's",
    "T_tee_attaching_least_width_ratio": "stroke thickness — ink only, tier 2's",
    "X_cross_down_edge_width_ratio": "stroke thickness — ink only, tier 2's",
    "X_cross_down_least_width_ratio": "stroke thickness — ink only, tier 2's",
    "four_cross_bar_edge_width_ratio": "stroke thickness — ink only, tier 2's",
    "four_cross_stem_edge_width_ratio": "stroke thickness — ink only, tier 2's",
    "four_cross_stem_least_width_ratio": "stroke thickness — ink only, tier 2's",
    "h_branch_through_least_width_ratio": "stroke thickness — ink only, tier 2's",
    "k_branch_through_least_width_ratio": "stroke thickness — ink only, tier 2's",
    "l_stem_least_width_ratio": "stroke thickness — ink only, tier 2's",
    "plus_cross_bar_edge_width_ratio": "stroke thickness — ink only, tier 2's",
    "plus_cross_bar_least_width_ratio": "stroke thickness — ink only, tier 2's",
    "plus_cross_stem_edge_width_ratio": "stroke thickness — ink only, tier 2's",
    "plus_cross_stem_least_width_ratio": "stroke thickness — ink only, tier 2's",
    # the angle two strokes cross at, read on the outline's ridge
    # (tools/measure_junction_ink.py): an ink reading of the crossing, which
    # the renderer reads as square or oblique
    "four_cross_angle_deg": "crossing angle — ink only, tier 2's",
    "plus_cross_angle_deg": "crossing angle — ink only, tier 2's",
    # the angle a stroke ends on another at a tee, and section b's density
    # there, read on the outline's ridge (tools/measure_junction_ink.py,
    # second amendment 2026-12-05): ink readings of the tee, which the
    # renderer reads as square or oblique
    "E_tee_angle_deg": "tee angle — ink only, tier 2's",
    "F_tee_angle_deg": "tee angle — ink only, tier 2's",
    "H_tee_left_angle_deg": "tee angle — ink only, tier 2's",
    "H_tee_right_angle_deg": "tee angle — ink only, tier 2's",
    "T_tee_angle_deg": "tee angle — ink only, tier 2's",
    "H_tee_left_density_ratio": "ink coverage in a window — TEST-PLAN §b's, on ink, at a tee the ridge locates (tools/measure_junction_ink.py)",
    "H_tee_right_density_ratio": "ink coverage in a window — TEST-PLAN §b's, on ink, at a tee the ridge locates (tools/measure_junction_ink.py)",
    "T_tee_density_ratio": "ink coverage in a window — TEST-PLAN §b's, on ink, at a tee the ridge locates (tools/measure_junction_ink.py)",
    # section b's density at the x's and X's crossings, read on the
    # outline's ridge (tools/measure_junction_ink.py, third amendment
    # 2026-12-06)
    "x_cross_density_ratio": "ink coverage in a window — TEST-PLAN §b's, on ink, at a crossing the ridge locates (tools/measure_junction_ink.py)",
    "X_cross_density_ratio": "ink coverage in a window — TEST-PLAN §b's, on ink, at a crossing the ridge locates (tools/measure_junction_ink.py)",
    # ... and where the R's leg leaves its bowl (fourth amendment, 2026-12-06)
    "R_leg_root_density_ratio": "ink coverage in a window — TEST-PLAN §b's, on ink, at the meeting the ridge locates where the R's leg leaves its bowl (tools/measure_junction_ink.py)",
    # ... and where the B's bowls part at the waist (fifth amendment, 2026-12-06)
    "B_waist_fork_density_ratio": "ink coverage in a window — TEST-PLAN §b's, on ink, at the meeting the ridge locates where the B's bowls part at the waist (tools/measure_junction_ink.py)",
    # a whole-glyph width whose glyph is ONE STROKE.  `View.width` takes the
    # span from the frame, and ARCHITECTURE §4's inset law makes that the ink
    # body wherever a stroke's centreline is placed ON a frame limit -- which
    # is true of every other capital and is why the eleven adapted above
    # reproduce the compiled ink to half a unit.  A lone stem is not placed on
    # either limit; it is placed at the body's CENTRE, so the frame span
    # over-reports I's ink by the two sidebearings the body carries.  Measured
    # on the shipped grotesque: the frame reads 0.1658 of cap (114.9 units)
    # where the compiled outline reads 0.1299 (90.0) -- a miss of 24.9 units,
    # fifty times the largest miss at any other capital (0.5 at E and F).  The
    # reading is also circular in a way the others are not: `widths.I@width`
    # has ONE member, so the frame span IS that dial and the row would only
    # report the genome back to itself, which is the reason this table refuses
    # every stroke-weight row.
    "I_ink_width_over_cap_height": "the frame's body is not I's ink — a lone "
                                   "stem sits at the body's centre, not on "
                                   "its limits (frame 0.1658 of cap against a "
                                   "compiled 0.1299, 24.9 units), and the "
                                   "width name has one member so the reading "
                                   "is the genome's own dial — tier 2's",
    # The r's width is not the frame's either, for the reason the I's is not:
    # its arm's cut end stops short of the body's right limit.  Measured on
    # the shipped grotesque (seed 7): the frame reads 280.2 units where the
    # compiled outline reads 273.0, and the humanist 285.3 against 277.0 --
    # seven units and more, against the two the adapted capitals hold.
    "r_ink_width_over_x_height": "the frame's body is not r's ink — the "
                                 "arm's cut end stops short of the right "
                                 "limit (frame 280.2 units against a "
                                 "compiled 273.0 on the shipped grotesque), "
                                 "and the frame span is the width name's own "
                                 "dial — tier 2's",
    # the footprint of a terminal: the skeleton states where a stroke ends and
    # in which direction, never what ink stands around that end.
    "A_foot_span_over_cap_stem": "a terminal's ink footprint (serif) — tier 2's",
    "I_foot_span_over_cap_stem": "a terminal's ink footprint (serif) — tier 2's",
    "I_head_span_over_cap_stem": "a terminal's ink footprint (serif) — tier 2's",
    "i_head_left_over_lc_stem": "a terminal's ink footprint (serif) — tier 2's",
    "l_head_left_over_lc_stem": "a terminal's ink footprint (serif) — tier 2's",
    # ... and the foot's, which is the same family under a stem-normalised
    # name: the reach of l's ink left of its stem at 0.03 x-height IS the foot
    # serif's, and a skeleton with a cut terminal reads 0 for every genome.
    "l_foot_left_over_lc_stem": "a terminal's ink footprint (serif) — tier 2's",
    "l_head_span_over_lc_stem": "a terminal's ink footprint (serif) — tier 2's",
    "T_arm_drop_over_cap_stem": "a terminal's ink footprint — tier 2's",
    "r_arm_drop_over_x_height": "a terminal's ink footprint — tier 2's",
    "T_arm_end_over_cap_stem": "a terminal's ink footprint — tier 2's",
    # ... and the slab-site census's (tools/measure_slab_sites.py): the ink an
    # end grows over its stroke is the serif device's, which a skeleton with
    # cut terminals reads as 0 for every genome.
    "n_left_foot_flare_over_lc_stem": "a terminal's ink footprint (serif) — tier 2's",
    "H_left_foot_flare_over_cap_stem": "a terminal's ink footprint (serif) — tier 2's",
    "A_left_foot_flare_over_cap_stem": "a terminal's ink footprint (serif) — tier 2's",
    "E_top_arm_end_flare_over_cap_stem": "a terminal's ink footprint (serif) — tier 2's",
    "G_jaw_outward_reach_over_cap_stem": "a terminal's ink footprint (serif) — tier 2's",
    "N_left_head_far_wing_over_cap_stem": "a terminal's ink footprint (serif) — tier 2's",
    # ... and the diagonal-end census's (tools/measure_diagonal_reach.py):
    # each wing a diagonal's end grows past its flank is the serif device's.
    "lc_diagonal_end_inner_reach_over_lc_stem": "a terminal's ink footprint (serif) — tier 2's",
    "lc_diagonal_end_outer_reach_over_lc_stem": "a terminal's ink footprint (serif) — tier 2's",
    "cap_diagonal_end_inner_reach_over_cap_stem": "a terminal's ink footprint (serif) — tier 2's",
    "cap_diagonal_end_outer_reach_over_cap_stem": "a terminal's ink footprint (serif) — tier 2's",
    "R_leg_foot_outer_reach_over_cap_stem": "a terminal's ink footprint (serif) — tier 2's",
    # ... and 7's, where the ink footprint IS the whole row: the population
    # reads the rightmost ink in the top 8 % of the digit's height over its
    # own ink width, and every face puts that corner on its own ink-right
    # (mean 0.9997, the entire 72-face range 0.006 wide).  The pen's corner
    # does not: measured on the shipped grotesque, the skeleton reads 0.9759
    # where the compiled font reads 1.0000, because the bar's butt cap and
    # the diagonal's meet in a corner the renderer fills and the pen leaves
    # ragged -- a miss four times the population's whole range, and the
    # renderer's, not the resolver's.
    "seven_bar_reach_over_ink_width": "a terminal's ink footprint — tier 2's "
                                  "(skeleton 0.9759 against a compiled "
                                  "1.0000, on an INVARIANT range 0.006 wide)",
    # overshoot: a renderer obligation (ARCHITECTURE §7.3) that the resolved
    # skeleton does not carry.  The row's own mean, 1.0205 of the x-height,
    # IS the population's overshoot; tier 1 would report 1.0 for every genome.
    "g_counter_ink_top_over_x_height": "measures overshoot, a renderer obligation "
                                   "(ARCHITECTURE §7.3) — tier 2's",
    # the same family read from below: the probe cuts 0.005 x-heights above
    # the glyph's OWN ink bottom, which on a real a is inside the bowl's
    # overshoot and so belongs to the bowl alone.  A skeleton that stops on
    # the baseline has no such slice: at that height the shipped grotesque's
    # lowest pen ink is the foot's rail corner at [409.6, 480.0], not the
    # bowl at [142.1, 239.8], and the row comes back 0.9267 where the
    # compiled font reads 0.3978.  Not a bias to state — a different feature.
    "a_bowl_bottom_centre_over_ink_width": "read inside the bowl's overshoot, "
                                       "which the skeleton does not carry "
                                       "(ARCHITECTURE §7.3); at that height "
                                       "the pen's lowest ink is the foot, not "
                                       "the bowl (0.9267 against a compiled "
                                       "0.3978) — tier 2's",
    # an identity: the probe reflects the letter in its own vertical centre
    # and counts the ink runs on each scanline.  A reflection in x maps every
    # scanline's runs one-to-one onto the same scanline's runs, so the counts
    # can never differ and the fraction that differ is 0 — for this skeleton,
    # for the compiled font (checked: 0.0000 on s and S) and for all 72 faces,
    # whose own 0.0000 at sd 0 IS this identity and not a fact about s.  A row
    # nothing can fail cannot inform, and would only pad the headline.
    "s_skeleton_mirror_mismatch": "an identity — a reflection in x preserves "
                                  "every scanline's run count, so this is 0 "
                                  "for any glyph; the population's 0.0000 "
                                  "over 72 faces is that identity",
    "S_skeleton_mirror_mismatch": "an identity — a reflection in x preserves "
                                  "every scanline's run count, so this is 0 "
                                  "for any glyph; the population's 0.0000 "
                                  "over 72 faces is that identity",
    # approximation wider than the band.  Both readings were built and run
    # before this line was written, which is what makes it a measurement:
    "s_skeleton_mirror_rms_over_ink_width": "readable (View.runs gives 0.2407 on the shipped "
                             "grotesque) but not to band precision: the same "
                             "recipe on that genome's own compiled ink reads "
                             "0.1628, a gap of 0.078 against a grotesque "
                             "class band 0.075 wide, because an s's run "
                             "midpoints are set by the cut terminals the "
                             "nominal pen does not carry — tier 2's",
    "comma_left_edge_second_riser_over_ink_width": "readable, and wrong: the row "
                                               "is a step in the INK's left "
                                               "edge, and the nominal pen "
                                               "butts the comma's dot against "
                                               "its tail where the renderer "
                                               "welds them, so the skeleton "
                                               "reports a 0.069-of-width seam "
                                               "the compiled font does not "
                                               "have (measured: built comma "
                                               "0.0000) — tier 2's",
}

#: Measures that DO have a skeleton analogue and no adapter yet, with what
#: each is waiting for.  **Empty.**
#:
#: The name stays because the third state has to exist for the next row that
#: reaches it -- :func:`coverage` counts it, and a row falling into no state
#: at all is what the gate is for.
NOT_YET: Mapping[str, str] = {}


def adapters_by_measure() -> Mapping[str, Adapter]:
    """The table, keyed by measure.  Duplicate names are a load error."""
    out: dict[str, Adapter] = {}
    for adapter in ADAPTERS:
        if adapter.measure in out:
            raise SkeletonAdapterError(
                f"the adapter table names {adapter.measure!r} twice")
        out[adapter.measure] = adapter
    return out


def check_table(wide) -> None:
    """§2.2's gate: every name the table uses must be a row of the corpus.

    "An adapter that names a measure with no verdict row is an error" — and so
    is a name in :data:`OUT_OF_SCOPE` or :data:`NOT_YET`, for the same reason:
    the three lists together are this module's claim about what the population
    says, and a claim about a row that does not exist is not a claim.  Raised,
    never warned: a table that has drifted off the corpus scores nothing.
    """
    table = adapters_by_measure()
    unknown: list[str] = []
    for name in (*table, *OUT_OF_SCOPE, *NOT_YET):
        if wide.row(name) is None:
            unknown.append(name)
    if unknown:
        raise SkeletonAdapterError(
            f"the adapter table names {len(unknown)} measure(s) with no row in "
            f"{wide.source or 'the wide corpus'}: {', '.join(sorted(unknown))}")
    overlap = sorted((set(table) & set(OUT_OF_SCOPE))
                     | (set(table) & set(NOT_YET))
                     | (set(OUT_OF_SCOPE) & set(NOT_YET)))
    if overlap:
        raise SkeletonAdapterError(
            f"a measure is in two of adapted/out-of-scope/not-yet: "
            f"{', '.join(overlap)}")


def coverage(wide) -> Mapping[str, Mapping[str, int]]:
    """Counts per verdict of adapted / out of scope / not yet / unclassified.

    Computed against the corpus, never asserted: the honest coverage number
    §2.2 asks for is the one that moves when the population grows.
    """
    table = adapters_by_measure()
    out: dict[str, dict[str, int]] = {}
    for name, row in wide.rows.items():
        verdict = str(row.get("verdict", ""))
        if verdict not in ("INVARIANT", "BANDED"):
            continue
        bucket = out.setdefault(verdict, {"adapted": 0, "out_of_scope": 0,
                                          "not_yet": 0, "unclassified": 0,
                                          "total": 0})
        bucket["total"] += 1
        if name in table:
            bucket["adapted"] += 1
        elif name in OUT_OF_SCOPE:
            bucket["out_of_scope"] += 1
        elif name in NOT_YET:
            bucket["not_yet"] += 1
        else:
            bucket["unclassified"] += 1
    return out
