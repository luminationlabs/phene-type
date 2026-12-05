"""Junction density — TEST-PLAN §b, the naive-vs-professional discriminator.

The measured claim this scores against (the archived v1 fit-set metrics record): a professional
grotesque carries **13–17 % less ink** where an arch springs from a stem than a
naive boolean union of a rectangular stem and a constant-width arch does.  The
probe is a 1.5-stem square window of mean ink coverage at the junction, divided
by the same window on the junction's own through-stroke, far from any node.

Probe geometry (TEST-PLAN §b):

* **window** — a square of ``1.5 × stem`` centred on the junction's
  ``position``, i.e. its **centerline** position;
* **denominator** — the same window centred on the *through-stroke*: the
  parent edge that contributes two members to the junction, which edge
  splitting makes unambiguous.  The point taken is the sample of
  that edge farthest from every junction and terminal of the glyph, which is
  what forces a's stem reference away from its second branch;
* **band normalization** — both windows are divided by the fraction
  of their area lying inside the glyph's vertical ink band
  ``[min ink y − overshoot, max ink y]``, so a window hanging below the
  baseline is *scaled*, not penalized;
* **short strokes** — a junction within half a window of its stroke's end uses
  the half-window on the stroke's side; the denominator window is then halved
  the same way, so the two remain comparable.

Bands are :data:`BANDS`, and any degree-3 junction at or above
:data:`NAIVE_SIGNATURE` (1.30 — the measured naive-union value) is flagged as
the "renderer is not tapering" signature regardless of its band.  Degree 4
(``cross``) is outside that rule, and measurably has to be: see
:data:`NAIVE_SIGNATURE`.

**Two-stroke junctions (2026-12-02).**  A junction of exactly two strokes
is read against the MEAN of its two strokes' plain runs on the outline's
ridge (:mod:`phene_type.evaluate.ridge`) and held to its style class's band,
:data:`CLASS_BANDS` (TEST-PLAN section b, "Two-stroke junctions");
:data:`PRIOR_STRUCTURES` keep the previous reference and :data:`BANDS`.  The
caveat below is the history of the previous band.

Two recorded caveats, both measurements rather than opinions.

**The joint/tangent band is not reachable, by anyone.**  §b gives ``joint``
and ``tangent`` the same 0.95–1.25 band as ``branch``, but that band is
anchored on branch joints only (measured on branch joints n m h u).  Running *this*
probe on the reference faces at the analogous e bar/bowl corner gives 0.773,
0.798 and 0.839 — every professional face sits below §b's
floor, because the window at an L-corner is inherently part empty while the
denominator window is a solid stroke.  :data:`BANDS` therefore carries the
floor the measurements support and the number is always reported.

Measured-anchor caveat, recorded rather than papered over: the reference
implementation in ``tools/measure_refs.py`` centres its window on the *inner
stem edge at the counter's closed end*, not on the centerline node, because a
reference font has no centerline to read.  The two probes therefore sit a
half-stem apart and their absolute values are not interchangeable; this module
implements TEST-PLAN §b's wording (the centerline node).  Cross-check: this
probe on the references at n's spring (v = 0.72 of the
x-height, the genome's own ``$shoulder.spring``) reads 1.144, 1.155 and 1.133
across the three — inside the published 1.11–1.16 band, so for a branch the
two probes agree closely and the measured anchor does carry over.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

from phene_type.evaluate.raster import rasterize_contours
from phene_type.evaluate.ridge import two_stroke_references
from phene_type.model.resolved import Junction, ResolvedGlyph
from phene_type.render.base import Contour

__all__ = [
    "BANDS",
    "HARD_CAP",
    "SQUARE_CROSS_BANDS",
    "SQUARE_CROSS_POOLED",
    "JunctionDensity",
    "NAIVE_SIGNATURE",
    "WINDOW_STEMS",
    "measure_glyph",
    "measure_all",
    "summarize",
]

#: The junction kinds whose two strokes meet at an angle: the ridge splits
#: them at a bend (TEST-PLAN section b); a tangent splits at the ridge point
#: nearest its node.
CORNER_KINDS = frozenset({"joint", "vertex", "apex"})
#: TEST-PLAN §b probe window: a square of this many stem widths.
WINDOW_STEMS = 1.5
#: Pixels across one probe window when it is rasterized.
_WINDOW_PX = 96
#: Pass bands per junction kind (TEST-PLAN §b).
BANDS: Mapping[str, tuple[float, float]] = {
    "branch": (0.95, 1.25),
    "tee": (0.95, 1.25),
    # TEST-PLAN §b v0.3 ruling D: joint/tangent are part-empty by geometry.
    # Measured reference anchors at e's bar/bowl corner: 0.773, 0.798 and
    # 0.839 over the three; at the digit 3's waist — where two bowls meet at a
    # corner and the window is empty on BOTH sides of the pinch, not one —
    # 0.468, 0.388 and 0.550.  A 0.75 floor would be an L-corner floor and not
    # a corner floor at all, so the band's floor is the measured minimum
    # across both geometries (0.38).  Ours reads 0.432 at that waist, i.e.
    # inside the reference spread.
    "joint": (0.38, 1.25),
    "tangent": (0.38, 1.25),
    # Upper bound 1.385 (bounded correction, TEST-PLAN §0): measured
    # reference crossings are 1.350 / 1.326 / 1.384 over the three, so a
    # tighter cap would be stricter than the professionals.
    "cross": (0.95, 1.385),
    "apex": (0.80, 1.40),
    "vertex": (0.80, 1.40),
    # Phase 8 batch 6: measured at the reference asterisks' centres with this
    # window (tools/measure_asterisk.py, `asterisk_<form>_centre_density_
    # ratio`): five-pointed 1.73 mean over 45 faces, six-pointed 1.82 over
    # 27, and the full spread across both forms is the band -- five or six
    # strokes overlap there and no face thins them.
    "star": (0.61, 2.90),
}
#: The two-stroke kinds' bands PER STYLE CLASS (TEST-PLAN section b,
#: 2026-12-02): read on the 72 faces by tools/measure_two_stroke_junctions.py
#: (batch `two-stroke-junctions`, refdata/wide/verdicts.json) with the
#: reference the MEAN of the two strokes' plain runs on the ridge.  A kind's
#: band for a class is the lowest (mean - 2 sd) to the highest (mean + 2 sd)
#: over the kind's site rows read on that class, clipped to the class's
#: pooled observed range, rounded outward to two places (the probe's METHOD,
#: "the bands" and "second amendment ... per-class bands").  A build is held
#: to its own class's band.
CLASS_BANDS: Mapping[str, Mapping[str, tuple[float, float]]] = {
    "sans/grotesque": {"joint": (0.58, 1.55), "tangent": (0.93, 1.21),
                       "vertex": (0.64, 1.44), "apex": (1.00, 1.63)},
    "sans/humanist": {"joint": (0.56, 1.52), "tangent": (0.82, 1.23),
                      "vertex": (0.51, 1.34), "apex": (0.73, 1.64)},
    "sans/geometric": {"joint": (0.54, 1.50), "tangent": (0.89, 1.15),
                       "vertex": (0.62, 1.30), "apex": (0.77, 1.54)},
    "serif": {"joint": (0.50, 1.78), "tangent": (0.45, 1.62),
              "vertex": (0.65, 1.32), "apex": (0.89, 1.86)},
}
#: The same kinds' bands over the whole population, for a build that names
#: no style class (a result assembled by hand); a reading says which it used.
POOLED_BANDS: Mapping[str, tuple[float, float]] = {
    "joint": (0.50, 1.78), "tangent": (0.60, 1.43),
    "vertex": (0.58, 1.38), "apex": (0.84, 1.76),
}
#: A SQUARE crossing's band per style class (TEST-PLAN section b, decision
#: 2026-12-04): a ``cross`` whose two straight strokes cross square, as the
#: grotesque renderer reads it (``render.grotesque.crosses_square``), is held
#: to the band read on the population's own square crossings -- the plus
#: (`plus_cross_density_ratio`, tools/measure_junction_sites.py) and the 4
#: (`four_cross_density_ratio`, tools/measure_junction_ink.py) -- by the
#: two-stroke method: the lowest (mean - 2 sd) to the highest (mean + 2 sd)
#: over the two rows on the class, clipped to the class's observed range,
#: rounded outward to two places.  Its hard cap is the band's own ceiling.
#: The serif band is wide because six serif 4s read 2.19-3.25, their
#: farthest ridge point standing on a hairline.  An oblique crossing, or one
#: with a curved member, keeps :data:`BANDS`' ``cross`` band and its cap.
SQUARE_CROSS_BANDS: Mapping[str, tuple[float, float]] = {
    "sans/grotesque": (0.90, 1.50), "sans/humanist": (0.96, 1.61),
    "sans/geometric": (0.99, 1.50), "serif": (0.93, 2.98),
}
#: The same over the whole population, for a build that names no class.
SQUARE_CROSS_POOLED: tuple[float, float] = (0.90, 2.34)
#: The two-stroke junctions whose STRUCTURE the population probe does not
#: read (its METHOD, third amendment, 2026-12-02): the 3's waist, the dot's
#: foot, the brace cusps, the 2's shoulder, the a's spur, the M's top
#: corners, the bowl-to-stem corners of B, D, P and R, the e's bar end, the
#: l's turn and the G's jaw foot.  Each is held to its PREVIOUS band
#: (:data:`BANDS` by its kind, the cap 1.40) with its PREVIOUS reference, the
#: longer stroke on the centreline, because that band was set on that
#: reference; its reading says ``band_source == "prior"``.  Named by glyph
#: and junction because no feature yet separates these structures from
#: measured ones of the same kind (the 5's shoulder, measured, and the D's
#: corners, held, are both a bowl meeting a stem).
PRIOR_STRUCTURES = frozenset({
    ("three", "waist"), ("comma", "dot.foot"), ("semicolon", "lower.foot"),
    ("braceleft", "cusp"), ("braceright", "cusp"), ("two", "shoulder"),
    ("a", "stem.foot"), ("M", "l.top"), ("M", "r.top"),
    ("B", "top"), ("B", "heel"), ("D", "top"), ("D", "heel"), ("P", "top"),
    ("R", "top"), ("e", "bar.right"), ("l", "turn"), ("G", "jaw.foot"),
})
TWO_STROKE_KINDS = frozenset(POOLED_BANDS)
#: Ruling J: a junction whose probe window contains ANOTHER junction gates on
#: the ``cross`` band — more limbs legitimately carry more ink.
OVERLAP_BAND: tuple[float, float] = (0.95, 1.385)
#: Hard caps regardless of kind: degree <= 3, then cross.
HARD_CAP: Mapping[str, float] = {"low_degree": 1.40, "cross": 1.45, "star": 2.90}
#: The measured naive-boolean-union value; a degree-3 junction reaching it is
#: flagged as un-tapered whatever its band says.  **Degree 3 exactly**, as §b
#: words it: the 1.33-1.34 anchor was measured on a naive *branch*, and a
#: degree-4 cross carries two whole strokes through one window, so the number
#: does not transfer.  Measured with this probe at x's crossing: **1.350**,
#: **1.326** and **1.384** over the three references — no professional face
#: clears 1.30 there, so applying the signature to a cross could only ever be
#: failed, never passed.
NAIVE_SIGNATURE = 1.30
#: Samples per centerline cubic when hunting for the reference point.
_REFERENCE_SAMPLES = 24


@dataclass(frozen=True)
class JunctionDensity:
    """One junction's §b measurement."""

    glyph: str
    junction: str
    kind: str
    degree: int
    position: tuple[float, float]
    coverage: float                 # band-normalized window coverage
    reference: float                # band-normalized through-stroke coverage
    reference_point: tuple[float, float] | None
    reference_clear: bool           # was the reference a full window diagonal clear?
    half_window: bool               # was the window halved for a short stroke?
    window_overlap: bool = False    # ruling J: another junction inside the window
    #: where the reference was read: ``"ridge"`` (a two-stroke junction's
    #: plain run on the outline's ridge) or ``"centreline"`` (the
    #: through-stroke's centreline point, and a two-stroke junction whose
    #: ridge does not split into two arms at its node)
    reference_source: str = "centreline"
    #: the build's style class (the genome's), whose band a two-stroke
    #: junction is held to; ``""`` when the caller named none
    style_class: str = ""
    #: a two-stroke junction held to its previous band (PRIOR_STRUCTURES, or
    #: a ridge that does not split into two arms at its node)
    prior: bool = False
    #: a crossing of two straight strokes at a right angle, held to
    #: :data:`SQUARE_CROSS_BANDS`
    square: bool = False

    @property
    def ratio(self) -> float:
        return self.coverage / self.reference if self.reference else float("nan")

    @property
    def two_stroke(self) -> bool:
        return self.degree == 2 and self.kind in TWO_STROKE_KINDS

    @property
    def band_source(self) -> str:
        """``"square"`` (a square crossing of straight strokes),
        ``"class"``, ``"pooled"`` (two-stroke, no class named),
        ``"prior"`` (a two-stroke structure the population does not read:
        :data:`BANDS`, its previous band) or ``"kind"`` (every other
        junction, :data:`BANDS`)."""
        if self.square and not self.window_overlap:
            return "square"
        if self.window_overlap or not self.two_stroke:
            return "kind"
        if self.prior:
            return "prior"
        return "class" if self.style_class in CLASS_BANDS else "pooled"

    @property
    def band(self) -> tuple[float, float]:
        if self.window_overlap:
            return OVERLAP_BAND
        source = self.band_source
        if source == "square":
            return SQUARE_CROSS_BANDS.get(self.style_class, SQUARE_CROSS_POOLED)
        if source == "class":
            return CLASS_BANDS[self.style_class][self.kind]
        if source == "pooled":
            return POOLED_BANDS[self.kind]
        return BANDS.get(self.kind, (0.80, 1.40))

    @property
    def cap(self) -> float:
        if self.band_source == "square":
            return self.band[1]
        if self.kind in ("cross", "star"):
            return HARD_CAP[self.kind]
        source = self.band_source
        if source == "class":
            # the highest measured two-stroke ceiling of the class, so the
            # cap never cuts a measured band (the probe's METHOD)
            return max(high for _low, high in CLASS_BANDS[self.style_class].values())
        if source == "pooled":
            return max(high for _low, high in POOLED_BANDS.values())
        return HARD_CAP["low_degree"]

    @property
    def naive_signature(self) -> bool:
        """The measured un-tapered signature: degree **3** at or above 1.30."""
        return self.degree == 3 and self.ratio >= NAIVE_SIGNATURE

    @property
    def passed(self) -> bool:
        low, high = self.band
        return (low <= self.ratio <= high and self.ratio <= self.cap
                and not self.naive_signature)

    def why(self) -> str:
        if self.passed:
            return "ok"
        low, high = self.band
        if self.naive_signature:
            return f"naive-union signature ({self.ratio:.3f} >= {NAIVE_SIGNATURE})"
        if self.ratio > self.cap:
            return f"over the hard cap ({self.ratio:.3f} > {self.cap})"
        if self.ratio > high:
            return f"above band ({self.ratio:.3f} > {high})"
        return f"below band ({self.ratio:.3f} < {low})"


# ---------------------------------------------------------------------------
# window arithmetic
# ---------------------------------------------------------------------------

def _ink_band(contours: Sequence[Contour], overshoot: float
              ) -> tuple[float, float]:
    """``[min ink y − overshoot, max ink y]`` — §b's band normalization range."""
    ys = [point[1] for contour in contours for cubic in contour for point in cubic]
    if not ys:
        return (0.0, 1.0)
    return (min(ys) - overshoot, max(ys))


def _window_box(centre: tuple[float, float], side: float,
                keep: tuple[float, float] | None
                ) -> tuple[float, float, float, float]:
    """``(x0, y0, x1, y1)`` of the probe window, optionally halved.

    ``keep`` is a unit direction: when a junction sits within half a window of
    its stroke's end, only the half of the window on that side is measured.
    """
    half = 0.5 * side
    x0, y0 = centre[0] - half, centre[1] - half
    x1, y1 = centre[0] + half, centre[1] + half
    if keep is None:
        return (x0, y0, x1, y1)
    if abs(keep[0]) >= abs(keep[1]):
        if keep[0] > 0.0:
            x0 = centre[0]
        else:
            x1 = centre[0]
    else:
        if keep[1] > 0.0:
            y0 = centre[1]
        else:
            y1 = centre[1]
    return (x0, y0, x1, y1)


def _coverage(contours: Sequence[Contour],
              box: tuple[float, float, float, float],
              band: tuple[float, float]) -> float:
    """Band-normalized mean ink coverage of one window."""
    x0, y0, x1, y1 = box
    width_units, height_units = x1 - x0, y1 - y0
    if width_units <= 0.0 or height_units <= 0.0:
        return 0.0
    scale = _WINDOW_PX / max(width_units, height_units)
    width = max(1, int(round(width_units * scale)))
    height = max(1, int(round(height_units * scale)))
    coverage = rasterize_contours(contours, width=width, height=height,
                                  sx=scale, sy=scale,
                                  tx=-x0 * scale, ty=-y0 * scale)
    mean = float(coverage.mean())
    inside = (min(y1, band[1]) - max(y0, band[0])) / height_units
    inside = min(max(inside, 1e-6), 1.0)
    return mean / inside


def _owning_edges(glyph: ResolvedGlyph, junction: Junction) -> tuple[str, ...]:
    """The junction's denominator stroke, best candidate first.

    §b names the *through-stroke* — the parent edge contributing two members,
    which edge splitting makes unambiguous.  A **degree-2** junction
    has none: ``joint`` and ``tangent`` appear in §b's band table but no
    stroke passes through them.  The documented fallback here is the longest
    member edge (arc length, ties broken by edge id), which is the stroke a
    reader would call the one the joint belongs to, and which keeps the
    denominator a plain run of the same stroke family.

    A ``cross`` has **two** through-strokes, and §b's singular "the
    through-stroke" does not say which.  Ordering them by arc length — the same
    rule the degree-2 fallback already uses — is the only reading that does not
    make the answer depend on edge *spelling*: measuring t and f against their
    own crossbar (a 0.82-weight horizontal, coverage 0.58) purely because "bar"
    sorts before "stem" reports 1.36-1.38 where the same probe on the same
    glyph against the stem reports 1.19.
    """
    counts: dict[str, int] = {}
    lengths: dict[str, float] = {}
    by_id = {segment.id: segment for segment in glyph.segments}
    for member in junction.members:
        segment = by_id.get(member.segment)
        if segment is None:
            continue
        counts[segment.parent_edge] = counts.get(segment.parent_edge, 0) + 1
    for segment in glyph.segments:
        if segment.parent_edge not in counts:
            continue
        lengths[segment.parent_edge] = lengths.get(segment.parent_edge, 0.0) \
            + _path_length(segment.centerline)
    ranked = sorted(lengths, key=lambda edge: (-lengths[edge], edge))
    through = [edge for edge in ranked if counts.get(edge, 0) >= 2]
    return tuple(through or ranked)


def _path_length(cubics, samples: int = 16) -> float:
    total = 0.0
    for cubic in cubics:
        previous = _cubic_point(cubic, 0.0)
        for step in range(1, samples + 1):
            point = _cubic_point(cubic, step / samples)
            total += math.dist(point, previous)
            previous = point
    return total


def _cubic_point(cubic, t: float) -> tuple[float, float]:
    s = 1.0 - t
    return (s ** 3 * cubic[0][0] + 3 * s * s * t * cubic[1][0]
            + 3 * s * t * t * cubic[2][0] + t ** 3 * cubic[3][0],
            s ** 3 * cubic[0][1] + 3 * s * s * t * cubic[1][1]
            + 3 * s * t * t * cubic[2][1] + t ** 3 * cubic[3][1])


def _reference_point(glyph: ResolvedGlyph, junction: Junction, side: float,
                     edge: str | None = None
                     ) -> tuple[tuple[float, float] | None, bool]:
    """The through-stroke's point farthest from every node, and its clearance.

    Returns ``(point, clear)`` where ``clear`` says whether that point stands a
    full window diagonal from every junction and terminal, as §b asks.  When no
    point on the through-stroke does — a's stem is only ~1.5 windows long
    between its two branches — the farthest available point is used and
    ``clear`` is ``False``: measuring the joint against a slightly contaminated
    stem window understates the ratio, which is the lenient direction, and is
    strictly better than leaving that junction unscored.
    """
    edges = (edge,) if edge is not None else _owning_edges(glyph, junction)
    if not edges:
        return (None, False)
    nodes = [j.position for j in glyph.junctions] + [
        t.position for t in glyph.terminals]
    best: tuple[float, tuple[float, float]] | None = None
    for segment in glyph.segments:
        if segment.parent_edge != edges[0]:
            continue
        for cubic in segment.centerline:
            for step in range(_REFERENCE_SAMPLES + 1):
                point = _cubic_point(cubic, step / _REFERENCE_SAMPLES)
                clearance = min(math.dist(point, node) for node in nodes)
                if best is None or clearance > best[0]:
                    best = (clearance, point)
    if best is None:
        return (None, False)
    return (best[1], best[0] >= side * math.sqrt(2.0) / 2.0)


def _short_stroke_direction(glyph: ResolvedGlyph, junction: Junction,
                            side: float) -> tuple[float, float] | None:
    """Which half of the window to keep when a stroke ends near the junction.

    §b: "a junction within half a window of its stroke's end uses the
    half-window on the stroke side".  The kept side points away from the
    nearby end.
    """
    nearest: tuple[float, tuple[float, float]] | None = None
    for terminal in glyph.terminals:
        distance = math.dist(terminal.position, junction.position)
        if nearest is None or distance < nearest[0]:
            nearest = (distance, terminal.position)
    if nearest is None or nearest[0] >= 0.5 * side:
        return None
    dx = junction.position[0] - nearest[1][0]
    dy = junction.position[1] - nearest[1][1]
    length = math.hypot(dx, dy)
    if length < 1e-9:
        return None
    return (dx / length, dy / length)


# ---------------------------------------------------------------------------
# measurement
# ---------------------------------------------------------------------------

def measure_glyph(glyph: ResolvedGlyph, contours: Sequence[Contour],
                  stem: float, *, style_class: str = "") -> tuple[JunctionDensity, ...]:
    """Every junction of one rendered glyph, measured per TEST-PLAN §b."""
    if not contours or not glyph.junctions:
        return ()
    side = WINDOW_STEMS * stem
    band = _ink_band(contours, glyph.frame.overshoot)
    ridge = two_stroke_references(
        contours, stem,
        [(j.id, tuple(j.position), j.kind in CORNER_KINDS)
         for j in glyph.junctions if len(j.members) == 2])
    from phene_type.render.grotesque import crosses_square

    out: list[JunctionDensity] = []
    for junction in glyph.junctions:
        keep = _short_stroke_direction(glyph, junction, side)
        window = _window_box(junction.position, side, keep)
        coverage = _coverage(contours, window, band)
        two_stroke = len(junction.members) == 2 and junction.kind in TWO_STROKE_KINDS
        arms = ridge.get(junction.id) if two_stroke else None
        prior = two_stroke and ((glyph.name, junction.id) in PRIOR_STRUCTURES or not arms)
        source = "centreline"
        if two_stroke and not prior:
            # a junction of exactly two strokes: each stroke's plain run is
            # read on the outline's ridge, and the reference is the MEAN of
            # the two (TEST-PLAN section b); the point reported is the longer
            # stroke's, for the record
            source = "ridge"
            readings = [(_coverage(contours, _window_box(p, side, keep), band), length, p)
                        for p, length in arms]
            reference = 0.5 * (readings[0][0] + readings[1][0])
            point = max(readings, key=lambda r: r[1])[2]
            clear = min(math.dist(point, j.position) for j in glyph.junctions) \
                >= side * math.sqrt(2.0) / 2.0
        else:
            point, clear = _reference_point(glyph, junction, side)
            if point is None:
                reference = 0.0
            else:
                reference = _coverage(contours, _window_box(point, side, keep), band)
        half = 0.5 * side
        overlap = any(
            other.id != junction.id
            and abs(other.position[0] - junction.position[0]) <= half
            and abs(other.position[1] - junction.position[1]) <= half
            for other in glyph.junctions)
        out.append(JunctionDensity(
            glyph=glyph.name, junction=junction.id, kind=junction.kind,
            degree=len(junction.members), position=junction.position,
            coverage=coverage, reference=reference, reference_point=point,
            reference_clear=clear, half_window=keep is not None,
            window_overlap=overlap, reference_source=source,
            style_class=style_class, prior=prior,
            square=junction.kind == "cross" and crosses_square(glyph, junction)))
    return tuple(out)


def measure_all(resolved: Mapping[str, ResolvedGlyph],
                outlines: Mapping[str, tuple[Contour, ...]],
                stem: float | None = None, *,
                style_class: str = "") -> tuple[JunctionDensity, ...]:
    """Every junction of every glyph, in glyph then junction id order.

    The probe window is ``1.5 x stem`` (TEST-PLAN §b) and **stem is a property
    of the glyph**, not of the run: the genome carries a separate ``cap_stem``
    (measured 94.7 pm against the lowercase 87.9), and the resolver puts each
    glyph's own value in its :class:`StyleSlice`.  Passing one number for the
    whole set would measure every lowercase junction through a cap-sized
    window — 8 % too wide in both linear directions — which moves x's crossing
    from 1.355 to 1.404, outside the band, with no change to the outline.
    ``stem`` therefore only supplies a fallback for a glyph carrying no style
    slice.
    """
    out: list[JunctionDensity] = []
    for name in sorted(resolved):
        glyph = resolved[name]
        own = float(getattr(glyph.style, "stem_width", 0.0) or 0.0) \
            or float(stem or 0.0)
        out.extend(measure_glyph(glyph, outlines.get(name, ()), own,
                                 style_class=style_class))
    return tuple(out)


def summarize(measurements: Iterable[JunctionDensity]) -> dict:
    """A JSON-ready summary: per junction, plus the §b pass/fail verdict."""
    rows = []
    ratios: list[float] = []
    failures: list[str] = []
    naive: list[str] = []
    for entry in measurements:
        rows.append({
            "glyph": entry.glyph,
            "junction": entry.junction,
            "kind": entry.kind,
            "degree": entry.degree,
            "position": [round(value, 2) for value in entry.position],
            "window_coverage": round(entry.coverage, 4),
            "reference_coverage": round(entry.reference, 4),
            "reference_point": (None if entry.reference_point is None else
                                [round(v, 2) for v in entry.reference_point]),
            "reference_full_clearance": entry.reference_clear,
            "reference_source": entry.reference_source,
            "band_source": entry.band_source,
            "window_overlap": entry.window_overlap,
            "half_window": entry.half_window,
            "ratio": round(entry.ratio, 4),
            "band": list(entry.band),
            "passed": entry.passed,
            "note": entry.why(),
        })
        if not math.isnan(entry.ratio):
            ratios.append(entry.ratio)
        if not entry.passed:
            failures.append(f"{entry.glyph}.{entry.junction}: {entry.why()}")
        if entry.naive_signature:
            naive.append(f"{entry.glyph}.{entry.junction}")
    return {
        "window_stems": WINDOW_STEMS,
        "junctions": rows,
        "count": len(rows),
        "mean_ratio": round(sum(ratios) / len(ratios), 4) if ratios else None,
        "max_ratio": round(max(ratios), 4) if ratios else None,
        "min_ratio": round(min(ratios), 4) if ratios else None,
        "naive_signature": naive,
        "failures": failures,
        "passed": not failures,
    }
