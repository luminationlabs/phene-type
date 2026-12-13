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
  what forces a's stem reference away from its second branch; where that
  stroke runs straight through the node, the sample is taken on that
  straight run (decision 2026-12-11: the m's second springing stands on the
  first arch's descent, whose farthest point is the arch's crown);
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
probe on the reference faces at the analogous e bar/bowl corner gives
0.773–0.839 — every professional face sits below §b's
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
x-height, the genome's own ``$shoulder.spring``) reads 1.133–1.155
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
    "CURVE_LIMB_BANDS",
    "CURVE_LIMB_POOLED",
    "CURVE_LIMB_SITES",
    "TANGENTIAL_FORK_BANDS",
    "TANGENTIAL_FORK_POOLED",
    "TANGENTIAL_FORK_SITES",
    "HARD_CAP",
    "OBLIQUE_CROSS_BANDS",
    "OBLIQUE_CROSS_POOLED",
    "OBLIQUE_CROSS_SITES",
    "SQUARE_CROSS_BANDS",
    "SQUARE_CROSS_POOLED",
    "SQUARE_TEE_BANDS",
    "SQUARE_TEE_POOLED",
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
    # Measured reference anchors at e's bar/bowl corner: 0.773–0.839 over
    # the three; at the digit 3's waist — where two bowls meet at a
    # corner and the window is empty on BOTH sides of the pinch, not one —
    # 0.388–0.550.  A 0.75 floor would be an L-corner floor and not
    # a corner floor at all, so the band's floor is the measured minimum
    # across both geometries (0.38).  Ours reads 0.432 at that waist, i.e.
    # inside the reference spread.
    "joint": (0.38, 1.25),
    "tangent": (0.38, 1.25),
    # Upper bound 1.385 (bounded correction, TEST-PLAN §0): measured
    # reference crossings are 1.326–1.384 over the three, so a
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
#: An OBLIQUE crossing's band per style class (TEST-PLAN section b, decision
#: 2026-12-06): a ``cross`` whose two straight strokes cross off square, as
#: the grotesque renderer reads it (``render.grotesque.crosses_oblique``), and
#: whose site has its own population row read through section b's window
#: (:data:`OBLIQUE_CROSS_SITES`), is held to the band read on those rows --
#: the x and the X (`x_cross_density_ratio`, `X_cross_density_ratio`,
#: tools/measure_junction_ink.py, third amendment) -- by the method of
#: :data:`SQUARE_CROSS_BANDS`.  Its hard cap is the band's own ceiling.  An
#: oblique crossing with no row of its own (the number sign's) and a crossing
#: with a curved member keep :data:`BANDS`' ``cross`` band and cap.
OBLIQUE_CROSS_BANDS: Mapping[str, tuple[float, float]] = {
    "sans/grotesque": (1.32, 1.54), "sans/humanist": (1.29, 1.46),
    "sans/geometric": (1.35, 1.49), "serif": (1.26, 2.75),
}
#: The same over the whole population, for a build that names no class.
OBLIQUE_CROSS_POOLED: tuple[float, float] = (1.22, 2.46)
#: The oblique crossings that have their own population row, ``(glyph,
#: junction) -> row`` (the probe's DENSITY_SITES): a site is held to a class
#: band only where its own row was read through section b's window
#: (decision 2026-12-06).  The rule reaching every oblique crossing was read
#: first and reached the number sign's four, 1.264-1.272 on the five shipped
#: builds against floors of 1.32 and 1.29, which no row measures.
OBLIQUE_CROSS_SITES: Mapping[tuple[str, str], str] = {
    ("x", "cross"): "x_cross_density_ratio",
    ("X", "cross"): "X_cross_density_ratio",
}
#: A SQUARE tee's band per style class (TEST-PLAN section b, decision
#: 2026-12-05): a ``tee`` or ``branch`` every ending stroke of which is
#: straight and ends square on a straight through stroke, as the grotesque
#: renderer reads it (``render.grotesque.tees_square``), is held to the band
#: read on the population's own such tees -- the T's and the H's two
#: (`T_tee_density_ratio`, `H_tee_left_density_ratio`,
#: `H_tee_right_density_ratio`, tools/measure_junction_ink.py; the E's and
#: F's are not read in a sans face) -- by the method of
#: :data:`SQUARE_CROSS_BANDS`.  Its hard cap is the band's own ceiling.  Any
#: other tee or branch keeps :data:`BANDS`' band and its cap.
SQUARE_TEE_BANDS: Mapping[str, tuple[float, float]] = {
    "sans/grotesque": (1.02, 1.42), "sans/humanist": (0.97, 1.85),
    "sans/geometric": (1.03, 1.40), "serif": (0.74, 2.68),
}
#: The same over the whole population, for a build that names no class.
SQUARE_TEE_POOLED: tuple[float, float] = (0.74, 2.51)
#: A LIMB LEAVING A CURVE's band per style class (TEST-PLAN section b,
#: decision 2026-12-06): a ``branch`` or ``tee`` where a straight stroke ends
#: on a curved stroke that passes through the node (:func:`leaves_a_curve`),
#: and whose site has its own population row read through section b's window
#: (:data:`CURVE_LIMB_SITES`, the R's leg off its bowl), is held to the band
#: read on that row (`R_leg_root_density_ratio`, tools/measure_junction_ink.py,
#: fourth amendment) by the method of :data:`SQUARE_CROSS_BANDS`.  Its hard
#: cap is the band's own ceiling.  Such a site with no row of its own (the
#: Q's tail, the e's bar end, the g's ear) keeps the limits it had.  The
#: window is read where the probe reads the population's (decision
#: 2026-12-13): at the ink's ridge meeting nearest the declared node
#: (:func:`_ridge_meeting_near`), over the same window on the through stroke
#: at its outer extreme (:func:`_limb_reference_point`) -- the declared node
#: is where the two centrelines meet, inboard of where the ink's ridges do.
CURVE_LIMB_BANDS: Mapping[str, tuple[float, float]] = {
    "sans/grotesque": (1.04, 1.22), "sans/humanist": (0.91, 1.26),
    "sans/geometric": (1.12, 1.23), "serif": (0.73, 1.15),
}
#: The same over the whole population, for a build that names no class.
CURVE_LIMB_POOLED: tuple[float, float] = (0.79, 1.26)
#: The limbs leaving a curve that have their own population row, ``(glyph,
#: junction) -> row`` (decision 2026-12-06, as :data:`OBLIQUE_CROSS_SITES`).
#: The rule reaching every such limb was read first and failed
#: demo-contrast's Q.root (1.2357 over 1.22) and the slab draft's Q.root
#: (1.1636) and e.bar.left (1.2169, over 1.15), which no row measures.
CURVE_LIMB_SITES: Mapping[tuple[str, str], str] = {
    ("R", "leg.root"): "R_leg_root_density_ratio",
}
#: A TANGENTIAL FORK's band per style class (TEST-PLAN section b, decision
#: 2026-12-06): a ``branch`` where a curved stroke ends on a curved stroke
#: that passes through the node, leaving it along the through stroke's own
#: direction (:func:`forks_tangentially`), and whose site has its own
#: population row read through section b's window
#: (:data:`TANGENTIAL_FORK_SITES`, the B's waist), is held to the band read
#: on that row (`B_waist_fork_density_ratio`, tools/measure_junction_ink.py,
#: fifth amendment) by the method of :data:`SQUARE_CROSS_BANDS`.  Its hard cap
#: is the band's own ceiling.  The window is read where the probe reads the
#: population's, at the ink's ridge meeting nearest the point one stem
#: inboard of the notch (:func:`_fork_window_centre`): the declared node
#: stands where the shared run ends on the centreline, short of where the
#: ink parts.
TANGENTIAL_FORK_BANDS: Mapping[str, tuple[float, float]] = {
    "sans/grotesque": (0.97, 1.18), "sans/humanist": (0.85, 1.28),
    "sans/geometric": (1.05, 1.32), "serif": (0.53, 1.07),
}
#: The same over the whole population, for a build that names no class.
TANGENTIAL_FORK_POOLED: tuple[float, float] = (0.58, 1.33)
#: The tangential forks that have their own population row, ``(glyph,
#: junction) -> row`` (decision 2026-12-06, as :data:`CURVE_LIMB_SITES`).
TANGENTIAL_FORK_SITES: Mapping[tuple[str, str], str] = {
    ("B", "waist.fork"): "B_waist_fork_density_ratio",
}
#: two members leave a node along one direction when their outgoing
#: directions agree within this many degrees
TANGENTIAL_DEG = 10.0
#: the ridge meeting is sought within this many stems of its anchor (the
#: point one stem inboard of a fork's notch, a limb's declared node), and
#: meetings this close are one (the probe's own ANCHOR_STEMS and
#: CLUSTER_STEMS)
FORK_ANCHOR_STEMS = 2.5
FORK_CLUSTER_STEMS = 0.75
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
#: does not transfer.  Measured with this probe at x's crossing:
#: **1.326–1.384** over the three references — no professional face
#: clears 1.30 there, so applying the signature to a cross could only ever be
#: failed, never passed.
NAIVE_SIGNATURE = 1.30
#: Samples per centerline cubic when hunting for the reference point.
_REFERENCE_SAMPLES = 24
#: A centreline cubic is straight, and two are on one line, within this many
#: font units (half the outline's rounding step).
_STRAIGHT_TOLERANCE = 0.5
#: The sites read on a population row of their own, whose reference is that
#: row's rule and not section b's straight run (decision 2026-12-11).
_OWN_ROW_SITES = frozenset(CURVE_LIMB_SITES) | frozenset(OBLIQUE_CROSS_SITES) \
    | frozenset(TANGENTIAL_FORK_SITES)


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
    #: :data:`SQUARE_CROSS_BANDS`, or a tee or branch whose ending strokes
    #: are straight and end square on a straight stroke, held to
    #: :data:`SQUARE_TEE_BANDS`
    square: bool = False
    #: a crossing of two straight strokes off square, held to
    #: :data:`OBLIQUE_CROSS_BANDS`
    oblique: bool = False
    #: a straight limb ending on a curve that passes through the node, held
    #: to :data:`CURVE_LIMB_BANDS`
    curve_limb: bool = False
    #: a curved stroke ending along a curved stroke that passes through,
    #: held to :data:`TANGENTIAL_FORK_BANDS`; its window stands at
    #: ``window_centre``
    tangential_fork: bool = False
    #: where the window was centred, where that is not ``position``
    window_centre: tuple[float, float] | None = None

    @property
    def ratio(self) -> float:
        return self.coverage / self.reference if self.reference else float("nan")

    @property
    def two_stroke(self) -> bool:
        return self.degree == 2 and self.kind in TWO_STROKE_KINDS

    @property
    def band_source(self) -> str:
        """``"square"`` (a square crossing of straight strokes, or a square
        tee of them),
        ``"class"``, ``"pooled"`` (two-stroke, no class named),
        ``"prior"`` (a two-stroke structure the population does not read:
        :data:`BANDS`, its previous band) or ``"kind"`` (every other
        junction, :data:`BANDS`)."""
        if self.square and not self.window_overlap:
            return "square"
        if self.curve_limb and not self.window_overlap:
            return "curve-limb"
        if self.tangential_fork and not self.window_overlap:
            return "tangential-fork"
        if self.oblique and not self.window_overlap:
            return "oblique"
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
        if source == "square" and self.kind == "cross":
            return SQUARE_CROSS_BANDS.get(self.style_class, SQUARE_CROSS_POOLED)
        if source == "square":
            return SQUARE_TEE_BANDS.get(self.style_class, SQUARE_TEE_POOLED)
        if source == "curve-limb":
            return CURVE_LIMB_BANDS.get(self.style_class, CURVE_LIMB_POOLED)
        if source == "tangential-fork":
            return TANGENTIAL_FORK_BANDS.get(self.style_class, TANGENTIAL_FORK_POOLED)
        if source == "oblique":
            return OBLIQUE_CROSS_BANDS.get(self.style_class, OBLIQUE_CROSS_POOLED)
        if source == "class":
            return CLASS_BANDS[self.style_class][self.kind]
        if source == "pooled":
            return POOLED_BANDS[self.kind]
        return BANDS.get(self.kind, (0.80, 1.40))

    @property
    def cap(self) -> float:
        if self.band_source in ("square", "oblique", "curve-limb", "tangential-fork"):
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


def _is_straight(cubic) -> bool:
    """A centreline cubic whose control points lie on its chord."""
    (x0, y0), (x3, y3) = cubic[0], cubic[3]
    chord = math.hypot(x3 - x0, y3 - y0)
    if chord < _STRAIGHT_TOLERANCE:
        return False
    return all(abs((x - x0) * (y3 - y0) - (y - y0) * (x3 - x0)) / chord
               <= _STRAIGHT_TOLERANCE for x, y in (cubic[1], cubic[2]))


def _straight_run_through(glyph: ResolvedGlyph, junction: Junction, edge: str
                          ) -> tuple | None:
    """The cubics of ``edge``'s straight run through the node, or ``None``.

    The through stroke runs straight through the node when two of its own
    members meet there along one line: a straight cubic of the stroke ends at
    the node on each side, collinear.  The run is every straight cubic of the
    stroke on that line connected to the node -- the m's middle stem, the
    first arch's descent from its last turn down to its foot.  A stroke that
    is curved at the node, or that only ends there, has no such run.
    """
    by_id = {segment.id: segment for segment in glyph.segments}
    if sum(1 for member in junction.members
           if member.segment in by_id
           and by_id[member.segment].parent_edge == edge) < 2:
        return None
    node = junction.position
    cubics = [cubic for segment in glyph.segments if segment.parent_edge == edge
              for cubic in segment.centerline if _is_straight(cubic)]
    at_node = [cubic for cubic in cubics
               if min(math.dist(cubic[0], node), math.dist(cubic[3], node))
               <= _STRAIGHT_TOLERANCE]
    if len(at_node) < 2:
        return None
    (x0, y0), (x3, y3) = at_node[0][0], at_node[0][3]
    chord = math.hypot(x3 - x0, y3 - y0)
    ux, uy = (x3 - x0) / chord, (y3 - y0) / chord

    def off(point):
        return abs((point[0] - node[0]) * uy - (point[1] - node[1]) * ux)

    def along(point):
        return (point[0] - node[0]) * ux + (point[1] - node[1]) * uy

    line = [cubic for cubic in cubics
            if off(cubic[0]) <= _STRAIGHT_TOLERANCE
            and off(cubic[3]) <= _STRAIGHT_TOLERANCE]
    low = high = 0.0
    run: list = []
    grew = True
    while grew:
        grew = False
        for cubic in line:
            if any(cubic is taken for taken in run):
                continue
            a, b = sorted((along(cubic[0]), along(cubic[3])))
            if a <= high + _STRAIGHT_TOLERANCE and b >= low - _STRAIGHT_TOLERANCE:
                run.append(cubic)
                low, high = min(low, a), max(high, b)
                grew = True
    if low > -_STRAIGHT_TOLERANCE or high < _STRAIGHT_TOLERANCE:
        return None     # the stroke turns at the node on one side
    return tuple(run)


def _reference_point(glyph: ResolvedGlyph, junction: Junction, side: float,
                     edge: str | None = None, *, straight_run: bool = False
                     ) -> tuple[tuple[float, float] | None, bool]:
    """The through-stroke's point farthest from every node, and its clearance.

    Returns ``(point, clear)`` where ``clear`` says whether that point stands a
    full window diagonal from every junction and terminal, as §b asks.  When no
    point on the through-stroke does — a's stem is only ~1.5 windows long
    between its two branches — the farthest available point is used and
    ``clear`` is ``False``: measuring the joint against a slightly contaminated
    stem window understates the ratio, which is the lenient direction, and is
    strictly better than leaving that junction unscored.

    With ``straight_run``, a through stroke that runs straight through the
    node is read on that straight run (:func:`_straight_run_through`;
    TEST-PLAN section b, decision 2026-12-11): the branch band was measured
    against a plain straight stem, and a window on the same stroke's curve
    reads the curve, not the stroke the branch stands on.
    """
    edges = (edge,) if edge is not None else _owning_edges(glyph, junction)
    if not edges:
        return (None, False)
    nodes = [j.position for j in glyph.junctions] + [
        t.position for t in glyph.terminals]
    run = _straight_run_through(glyph, junction, edges[0]) if straight_run else None
    if run is not None:
        candidates = list(run)
    else:
        candidates = [cubic for segment in glyph.segments
                      if segment.parent_edge == edges[0]
                      for cubic in segment.centerline]
    best: tuple[float, tuple[float, float]] | None = None
    for cubic in candidates:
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

def leaves_a_curve(glyph: ResolvedGlyph, junction: Junction) -> bool:
    """A straight stroke ends on a curved stroke along that stroke's length:
    a ``branch`` or ``tee`` where exactly one edge ends and is a line, and
    an edge that is not a line passes through (both its pieces meet there).
    Read off the junction's members and the edges' forms, never a name."""
    if junction.kind not in ("branch", "tee"):
        return False
    by_id = {segment.id: segment for segment in glyph.segments}
    ends: dict[str, set[str]] = {}
    forms: dict[str, str] = {}
    for member in junction.members:
        segment = by_id.get(member.segment)
        if segment is None:
            continue
        ends.setdefault(segment.parent_edge, set()).add(member.which_end)
        forms[segment.parent_edge] = segment.form
    ending = [e for e, found in ends.items() if len(found) == 1]
    through = [e for e, found in ends.items() if found == {"start", "end"}]
    return (len(ending) == 1 and forms[ending[0]] == "line" and len(through) == 1
            and forms[through[0]] != "line")


def forks_tangentially(glyph: ResolvedGlyph, junction: Junction
                       ) -> tuple[tuple[float, float], str] | None:
    """A curved stroke ends on a curved stroke that passes through the node,
    leaving it along one of the through stroke's own directions: a ``branch``
    where exactly one edge ends, an edge passes through (both its pieces meet
    there), neither is a line, and the ending member's outgoing direction is
    within :data:`TANGENTIAL_DEG` of a through member's.  Returns that shared
    outgoing direction (the way the two strokes part) and the through
    member's segment id, or ``None``.  Read off the junction's members and
    the edges' forms, never a name."""
    if junction.kind != "branch":
        return None
    by_id = {segment.id: segment for segment in glyph.segments}
    ends: dict[str, list] = {}
    forms: dict[str, str] = {}
    for member in junction.members:
        segment = by_id.get(member.segment)
        if segment is None:
            continue
        ends.setdefault(segment.parent_edge, []).append(member)
        forms[segment.parent_edge] = segment.form
    ending = [e for e, found in ends.items() if len(found) == 1]
    through = [e for e, found in ends.items()
               if {m.which_end for m in found} == {"start", "end"}]
    if not (len(ending) == 1 and len(through) == 1 and forms[ending[0]] != "line"
            and forms[through[0]] != "line"):
        return None
    out = ends[ending[0]][0].tangent_deg
    for member in ends[through[0]]:
        gap = abs((member.tangent_deg - out + 180.0) % 360.0 - 180.0)
        if gap <= TANGENTIAL_DEG:
            rad = math.radians(out)
            return (math.cos(rad), math.sin(rad)), member.segment
    return None


def _fork_reference_point(glyph: ResolvedGlyph, segment_id: str,
                          direction: tuple[float, float]) -> tuple[float, float] | None:
    """The through stroke's reference at a tangential fork, as the probe
    reads the population's (fifth amendment): the stroke at its outer
    extreme -- the point of the through piece that leaves the node along the
    way the strokes part, on its centreline, farthest along that way."""
    segment = next((s for s in glyph.segments if s.id == segment_id), None)
    if segment is None:
        return None
    best: tuple[float, tuple[float, float]] | None = None
    for cubic in segment.centerline:
        for step in range(_REFERENCE_SAMPLES + 1):
            point = _cubic_point(cubic, step / _REFERENCE_SAMPLES)
            reach = point[0] * direction[0] + point[1] * direction[1]
            if best is None or reach > best[0]:
                best = (reach, point)
    return None if best is None else best[1]


def _fork_window_centre(contours: Sequence[Contour], position: tuple[float, float],
                        direction: tuple[float, float], stem: float
                        ) -> tuple[float, float] | None:
    """Where the window of a tangential fork stands, as the probe locates the
    population's (tools/measure_junction_ink.py, fifth amendment): the ridge
    meeting nearest the point one stem inboard of the NOTCH, within
    :data:`FORK_ANCHOR_STEMS` stems, meetings within
    :data:`FORK_CLUSTER_STEMS` stems taken as one.  The notch is the least
    far end, along the way the strokes part, of the ink run through the
    node, over the lines across that way within half a window of the node.
    Read for a fork that parts along the horizontal; any other keeps its
    declared node (``None``)."""
    from phene_type.evaluate.ridge import Outline
    if abs(direction[0]) < abs(direction[1]):
        return None
    sense = 1.0 if direction[0] > 0 else -1.0
    geometry = Outline(contours)
    if geometry.bounds is None:
        return None
    half = 0.5 * WINDOW_STEMS * stem
    notch: tuple[float, float] | None = None
    for i in range(41):
        y = position[1] - half + 2.0 * half * i / 40
        for a, b in geometry.h_runs(y):
            if a <= position[0] <= b:
                far = b if sense > 0 else a
                if notch is None or sense * far < sense * notch[0]:
                    notch = (far, y)
    if notch is None:
        return None
    return _ridge_meeting_near(geometry, (notch[0] - sense * stem, notch[1]), stem)


def _ridge_meeting_near(geometry, anchor: tuple[float, float], stem: float
                        ) -> tuple[float, float] | None:
    """The ink's ridge meeting nearest ``anchor``, within
    :data:`FORK_ANCHOR_STEMS` stems of it, meetings within
    :data:`FORK_CLUSTER_STEMS` stems taken as one -- as the probe locates a
    site's node on the population (tools/measure_junction_ink.py,
    ``_clusters``).  ``geometry`` is a :class:`~phene_type.evaluate.ridge.Outline`."""
    import numpy as np
    from phene_type.evaluate.ridge import Glyph
    reader = Glyph(geometry, stem)
    groups: list[list] = []
    for p in reader.meet_pts:
        joined = [grp for grp in groups if any(
            math.dist(p, q) < FORK_CLUSTER_STEMS * stem for q in grp)]
        groups = [grp for grp in groups if not any(grp is j for j in joined)] + [
            [p] + [q for grp in joined for q in grp]]
    if not groups:
        return None
    centres = [tuple(float(v) for v in np.mean(grp, axis=0)) for grp in groups]
    best = min(centres, key=lambda c: math.dist(c, anchor))
    if math.dist(best, anchor) > FORK_ANCHOR_STEMS * stem:
        return None
    return best


def _limb_window_centre(contours: Sequence[Contour], position: tuple[float, float],
                        stem: float) -> tuple[float, float] | None:
    """Where the window of a limb leaving a curve stands, as the probe locates
    the population's (tools/measure_junction_ink.py, fourth amendment): the
    ink's ridge meeting nearest the declared node.  The declared node is
    where the limb's centreline meets the curve's, inboard of where the two
    strokes' ridges meet in the ink."""
    from phene_type.evaluate.ridge import Outline
    geometry = Outline(contours)
    if geometry.bounds is None:
        return None
    return _ridge_meeting_near(geometry, position, stem)


def _limb_reference_point(glyph: ResolvedGlyph, junction: Junction,
                          centre: tuple[float, float], stem: float,
                          band: tuple[float, float]) -> tuple[float, float] | None:
    """The through stroke's reference at a limb leaving a curve, as the probe
    reads the population's (fourth amendment): the curve at its outer
    extreme -- the point of the through stroke's centreline farthest across,
    on the side the limb's far end lies, among those at least a stem above or
    below the window's centre and a stem inside the ink's height -- with the
    window inside the ink's height.  ``None`` where no such point stands."""
    by_id = {segment.id: segment for segment in glyph.segments}
    ends: dict[str, set[str]] = {}
    for member in junction.members:
        segment = by_id.get(member.segment)
        if segment is not None:
            ends.setdefault(segment.parent_edge, set()).add(member.which_end)
    ending = [e for e, found in ends.items() if len(found) == 1]
    through = [e for e, found in ends.items() if found == {"start", "end"}]
    if len(ending) != 1 or len(through) != 1:
        return None
    node = junction.position
    limb = [_cubic_point(cubic, step / _REFERENCE_SAMPLES)
            for segment in glyph.segments if segment.parent_edge == ending[0]
            for cubic in segment.centerline
            for step in range(_REFERENCE_SAMPLES + 1)]
    if not limb:
        return None
    far = max(limb, key=lambda p: math.dist(p, node))
    if abs(far[0] - node[0]) < 1e-6:
        return None
    sense = 1.0 if far[0] > node[0] else -1.0
    low, high = band[0] + stem, band[1] - stem
    best: tuple[float, tuple[float, float]] | None = None
    for segment in glyph.segments:
        if segment.parent_edge != through[0]:
            continue
        for cubic in segment.centerline:
            for step in range(_REFERENCE_SAMPLES + 1):
                point = _cubic_point(cubic, step / _REFERENCE_SAMPLES)
                if abs(point[1] - centre[1]) < stem or not low <= point[1] <= high:
                    continue
                if best is None or sense * point[0] > best[0]:
                    best = (sense * point[0], point)
    if best is None:
        return None
    half = 0.5 * WINDOW_STEMS * stem
    if best[1][1] - half < band[0] or best[1][1] + half > band[1]:
        return None
    return best[1]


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
    from phene_type.render.grotesque import crosses_oblique, crosses_square, tees_square

    out: list[JunctionDensity] = []
    seated = {segment.id for segment in glyph.segments if segment.seat is not None}
    measured: set[tuple[str, tuple[float, ...]]] = set()
    for junction in glyph.junctions:
        # a junction the skeleton lists twice (the same id at the same
        # place: the ampersand's join, 2026-12-09) is one site, read once
        site = (junction.id, tuple(junction.position))
        if site in measured:
            continue
        measured.add(site)
        if any(member.segment in seated for member in junction.members):
            # a member seated inside a dot does not stand at the node -- it
            # leaves from the dot's middle, within the dot's ink
            # (DESCRIPTION-SPEC §3.3) -- so no strokes meet there to read
            continue
        keep = _short_stroke_direction(glyph, junction, side)
        centre = fork_reference = None
        fork = ((glyph.name, junction.id) in TANGENTIAL_FORK_SITES
                and forks_tangentially(glyph, junction))
        if fork:
            centre = _fork_window_centre(contours, junction.position, fork[0], stem)
            fork_reference = _fork_reference_point(glyph, fork[1], fork[0])
            fork = centre is not None and fork_reference is not None
            if not fork:
                centre = fork_reference = None
        limb = ((glyph.name, junction.id) in CURVE_LIMB_SITES
                and leaves_a_curve(glyph, junction))
        if limb:
            # a limb leaving a curve with its own row: read where the probe
            # reads the population's (decision 2026-12-13)
            centre = _limb_window_centre(contours, junction.position, stem)
            if centre is not None:
                fork_reference = _limb_reference_point(glyph, junction, centre, stem, band)
            if centre is None or fork_reference is None:
                centre = fork_reference = None
        window = _window_box(centre or junction.position, side, keep)
        coverage = _coverage(contours, window, band)
        two_stroke = len(junction.members) == 2 and junction.kind in TWO_STROKE_KINDS
        arms = ridge.get(junction.id) if two_stroke else None
        prior = two_stroke and ((glyph.name, junction.id) in PRIOR_STRUCTURES or not arms)
        source = "centreline"
        if fork_reference is not None:
            # a tangential fork or a limb leaving a curve with its own row:
            # the window at the ink's ridge meeting, the reference at the
            # through stroke's outer extreme, as the probe reads the
            # population's
            point, clear = fork_reference, True
            reference = _coverage(contours, _window_box(point, side, keep), band)
        elif two_stroke and not prior:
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
            # a through stroke that runs straight through the node is read
            # on that straight run, as the branch band's plain stem was;
            # a site with its own row keeps its row's reference
            point, clear = _reference_point(
                glyph, junction, side,
                straight_run=(glyph.name, junction.id) not in _OWN_ROW_SITES)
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
            square=(crosses_square(glyph, junction) if junction.kind == "cross"
                    else tees_square(glyph, junction)),
            oblique=((glyph.name, junction.id) in OBLIQUE_CROSS_SITES
                     and crosses_oblique(glyph, junction)),
            curve_limb=limb,
            tangential_fork=bool(fork), window_centre=centre))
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
