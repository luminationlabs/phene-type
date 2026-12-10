"""Profile-area sidebearings (ARCHITECTURE §9).

For a glyph's right side with edge profile ``r(y)`` over the spacing band
``Z`` (``genome.spacing.band`` × the glyph's **own frame span** — x-height for
an x-frame glyph, cap height for a cap-frame one), with ``R = max_{y∈Z} r(y)``
and
``cap = depth × x_height``, the right sidebearing ``s`` solves the normative
integral of ARCHITECTURE §9::

    ∫_{Z ∩ ink}  min( (R + s) − r(y),  cap )  dy
        =   area × multiplier × frame_multiplier × x_height × span × ρ

where ``span`` is the glyph's frame span and ``ρ`` is its **ink-row fraction**
— the share of ``Z``'s rows on which the glyph draws anything.  Rows with no
ink are integrated over on neither side of the equation.  The left side is the
mirror image (``L = min_{y∈Z} l(y)``, deficit ``l(y) − L``).  ``multiplier`` is
the side's **class multiplier** and ``frame_multiplier`` its frame's, both
derived below; ARCHITECTURE §9's bare formula is the x-frame ``flat`` case,
whose two multipliers are 1.

Two consequences worth stating outright:

* ``target / |Z|`` — the *average* white the side has to hold — is
  ``area × multiplier × frame_multiplier × x_height / |band|``, the same number
  whatever the frame and whatever fraction of the band the glyph occupies.  A
  flat-sided glyph therefore gets the same sidebearing whether it is ``H``,
  ``n`` or ``period``, which is what the references do.
* both sides of the equation are linear in ``span`` and in ``ρ``, so
  solvability is independent of both (see below), and a glyph with ink on
  every row solves exactly the uncorrected equation.

Why the solve is exact rather than iterative
--------------------------------------------
Discretised over the profile's 64 rows the left-hand side is a continuous,
non-decreasing, piecewise-linear function of ``s`` whose breakpoints are
``cap − dᵢ``.  :func:`solve_sidebearing` walks those breakpoints and
interpolates inside the bracketing piece, so the answer is a closed-form
rational expression of the inputs — no convergence loop, no tolerance, and
therefore bit-identical across runs and machines (TEST-PLAN §e).

Solvability
-----------
The left-hand side is bounded above by ``cap × |Z| × ρ``, and the right-hand
side carries the same ``span × ρ``, so both cancel and the equation has a
solution **iff** ``area × multiplier × frame_multiplier < depth × |band|`` —
one condition for every glyph, every frame and every ink coverage.  The
shipped neutral genome has ``area = 0.14``, ``depth = 0.15``,
``|band| = 1.04``, so the budget is ``0.156``; the largest product of
:data:`CLASS_MULTIPLIERS` and :data:`FRAME_MULTIPLIERS` is
``1.0 × 1.067 = 1.067`` (a flat cap-frame side), giving
``0.14 × 1.067 = 0.1494 < 0.156`` — 4.3% of the budget in hand.
``phene_type.schema.validate`` checks the genome-level form of this before a
build; :func:`check_solvable` checks the multiplied form over every
class/frame combination and the spanning multiplier, which is the one the
engine actually needs.  Note the
direction: ``s`` may come out **negative** (a reference face gives ``r`` an
rsb of −0.025 x-heights), which is not an unsolvability — the integral
is satisfied by an advance that sits inside the ink extreme.

The band follows the glyph's frame
----------------------------------
The band is ``genome.spacing.band × the glyph's own frame span``: one relative
band, scaled to cap height for a cap-frame glyph (caps *and* digits —
``frame.vertical: cap``, DESCRIPTION-SPEC §2) and to x-height otherwise.  This
is how HT LetterSpacer treats caps (its per-category "reference glyph" fixes
the band: ``x`` for lowercase, ``H`` for uppercase) and it is the typographically
honest reading — a glyph is spaced over the band it was drawn in.  The frame
kind reaches the engine from :mod:`phene_type.build.driver`, which is the one
stage that can see ``corpus.characters[name].vertical``; the resolver stays
frame-blind and :class:`~phene_type.model.resolved.ResolvedGlyph` gains nothing.

One physical band font-wide cannot do this: a glyph whose widest ink lies
*above* ``genome.spacing.band × x_height`` would be spaced from an
unrepresentative slice of itself.  ``T V W Y`` and the digit ``7`` carry their
extremes at cap height, so the integral would see only their stems and the
solve would return advances **narrower than the glyphs' own ink** (``T``:
advance 235 against 560 units of ink, sidebearings −162/−163), which collides
in real text.

Measured on the shipped genome, sidebearings per side in x-heights (references
are the v1 fit set's two designs' own band sidebearings: the range over both
sides of both faces of its measure-only design, and the open face):

========  ================  ==========  ==========
glyph     ours              pair range  open face
========  ================  ==========  ==========
T         0.063 / 0.063     0.024–0.045 0.088
V         0.056 / 0.056     0.011–0.051 0.049
W         0.069 / 0.069     0.023–0.036 0.048
Y         0.023 / 0.023     0.010–0.043 0.050
7         0.063 / 0.043     0.064–0.091 0.088
========  ================  ==========  ==========

Every one of the five has ink inside its own advance, the full-extent collision
count on the shipped corpus is **0**, and the §c sidebearing check's mean
absolute deviation is 0.0207 x-heights (gate 0.06).

Side classification is geometric, never per-letter
--------------------------------------------------
Four descriptors are computed from the side's deficit sequence ``d(y)``
(distance from the row's ink to the side's extreme, ``+∞`` on a row with no
ink), normalised by that side's own peak finite deficit so the shape — not the
size — is what is measured.  With ``u ∈ [−1, 1]`` the row's position in the
band and ``w = d / max d``:

``flat_run``
    longest contiguous fraction of the band with ``d ≤ 0.04 × x_height``.  A
    stem side scores ≈ 0.98, a bowl side ≈ 0.47 (a circle stays within 4% of
    its extreme over 41% of its height), a diagonal ≈ 0.11.
``asymmetry``
    ``Σ w·u / Σ w`` — where the recession sits.  A perfect linear ramp (the
    ideal diagonal) scores exactly ±1/3; a bowl or a mouth scores ≈ 0.
``interior``
    mean ``w`` over the middle half of the band (``|u| ≤ 0.5``).  A bowl
    recedes only at the ends and scores ≈ 0.04; an aperture or a mouth
    excavates the middle and scores ≥ 0.26 in every reference.
``recession``
    mean ``w`` over the whole band; reported, not used as a threshold.

The classifier tests them in order — ``flat`` (``flat_run ≥ 0.60``), then
``diagonal`` (``|asymmetry| ≥ 0.28``), then ``open`` (``interior ≥ 0.20``),
else ``round``.  ``diagonal`` precedes ``open`` because a ``v`` side is both a
ramp *and* hollow in the middle, and the ramp is the stronger fact about it.
Every threshold sits in an empty gap of the measured distribution over all 156
lowercase sides of the three references: ``flat_run`` 0.484 | 0.812 (threshold
0.60), ``|asymmetry|`` 0.251 | 0.308 (threshold 0.28), ``interior`` 0.110 |
0.261 (threshold 0.20).  The resulting split is 64 flat / 28 round / 18
diagonal / 46 open, and it is the split a typographer would draw: every stem
side flat, every bowl side round, ``v w y`` diagonal, the apertures and mouths
of ``a c e f k r s t x z`` open.

Class-multiplier derivation (reproduce with ``tools/calibrate_sidebearings.py``)
--------------------------------------------------------------------------------
The multipliers are **not** fitted to our own outlines.  The engine is run on
each reference font's *own* lowercase outlines, in that font's own units, and
for every side the multiplier that would reproduce that font's *actual*
sidebearing is solved for.  Per class the median of those required multipliers
is taken; the classes are then expressed relative to ``flat`` and the two
spacing designs are averaged (TEST-PLAN §0: two metric clones are one design,
so the average is ``mean(mean(clone, clone), third)``, never a flat mean of
three).

Measured under the blank-row rule over all 156 **x-frame** (lowercase) sides
of the v1 fit set (the manifest's three drop-in faces: two measure-only faces
that are one spacing design, and one open face) — median required multiplier
per class, side count in brackets, for the open face; the measure-only
design's own column is not published (``docs/BOUNDARIES.md`` §3):

==========  ============  ========
class       open face     relative
==========  ============  ========
flat        1.0508 (22)   1.000
round       0.9624 (9)    0.916
diagonal    1.0131 (6)    0.964
open        1.0038 (15)   0.955
==========  ============  ========

Combined (mean over the two designs): flat 1.000, round 0.890,
diagonal 0.980, open 0.976 — the shipped :data:`CLASS_MULTIPLIERS`
(1.000 / 0.889 / 0.981 / 0.976) **to 0.1%**.  The agreement is what the
blank-row rule has to preserve: dropping blank rows and scaling the target with
the ink-row fraction leaves a glyph that inks every row exactly where it was,
and every lowercase letter inks 63 or 64 of the 64 rows.

The absolute ``flat`` level averages over the two designs to 0.99985 — i.e. **ARCHITECTURE §9's ``area = 0.14`` reproduces the reference
class's flat sidebearings to within 0.02% with no correction at all**, which is
the strongest available confirmation that the derived area is right.  The flat
multiplier is therefore pinned at exactly 1.0 and the other three carry their
relative values.

Frame-multiplier derivation (same tool, same references)
--------------------------------------------------------
:data:`FRAME_MULTIPLIERS` answers a second question with the same method: once
a cap-frame glyph is sampled over its own band, does the shipped class table
still fit?  A frame's *level* is the median, over the classes measurable in
every design **and** every frame, of the required multiplier divided by that
class's shipped class multiplier; the frame multiplier is the cap level over
the x level, combined across the two designs (cap-frame sides = ``A–Z 0–9``):
``x`` 1.000 and ``cap`` **1.067** (shipped).

The two designs land 2.4% apart — the tightest agreement of any constant in
this engine — so the number is real: professionals do give a cap-frame glyph
about 7% more white per unit of band than an x-frame one, on top of the taller
band.  ``x`` is pinned at 1.0 for the reason ``flat`` is: it *defines* ``area``.

**Why the cap-frame ``flat`` sides are excluded from that median.** Every
reference's cap-frame flat sides *saturate* the depth cap — the references'
``H`` lsb reaches 0.154 x-heights against ``cap = depth × x_height = 0.15`` —
so the inversion returns the saturation ceiling ``depth × |band| / area =
1.1143`` whatever the reference actually drew, and carries no information.
Most cap-frame flat sides in every reference, and **all** of them in the
open face, are in that state,
so no cap-frame flat level is derivable at all; the survivors are the
tightest-set ones and would bias the level low.
``tools/calibrate_sidebearings.py`` marks such sides ``SAT`` and drops them.
The consequence is recorded rather than corrected: our cap-frame flat sides
(``H I E L`` left) come out around 0.144 x-heights against a reference
0.142–0.161, which is inside the §c sidebearing gate but is the one part of
cap spacing this method cannot pin.

Sanity, on the shipped genome (x_height 525, stem 88):

* ``n`` sidebearing / stem 0.78–0.80 (measured reference band 0.73–0.88);
* ``o`` sidebearing / ``n`` sidebearing ≈ 0.6 (measured band 0.45–0.66).

Why the ``round`` correction is the large one: a bowl's deficit passes the
``depth`` cap quickly, so a large slice of the integral saturates and the
solve has to push ``s`` outward to make up the target area.  The references
do not — they set round sides from the visual gap, which is what a 10%
smaller target area emulates.  ``open`` and ``diagonal`` sides saturate
almost everywhere and the raw formula is already within 2% of the references
there.

The blank-row rule and low-ink glyphs
-------------------------------------
ARCHITECTURE §9's literal reading, in which a row with no ink contributes the
full ``cap``, starves every glyph that touches only a slice of the band:
``period`` inks 12 of the 64 rows, so 52 blank rows would spend 34,942 of the
37,661 sq units the target asks for and the solve would return a sidebearing of
26.6 units where the references draw 75–92.  The rule therefore drops blank
rows from the integral **and** scales the target area by the ink-row fraction
``ρ`` — the two halves of one change, because dropping the rows without
rescaling makes the target unreachable (12 rows cannot hold 64 rows' worth of
white) and rescaling without dropping them changes nothing.

This is HT LetterSpacer's arrangement: it builds its margin polygons over the
glyph's own bounds and normalises the target by the height it actually
measured, so a full-height glyph and a dot are asked for the same *average*
margin rather than the same *total* area.  It is also the least disruptive of
the options ARCHITECTURE §9 left open, because ``ρ`` cancels for any glyph that
inks the whole band: every lowercase letter (63–64 rows of 64) solves exactly
the uncorrected equation.

Measured on the shipped genome (x-height 525, sidebearings per side, in
x-heights; reference range spans the two designs' own band sidebearings):

==========  ========  ==============  ===============
glyph       ink rows  ours            references
==========  ========  ==============  ===============
period      12/64     0.1314          0.1433 – 0.1751
comma       17/64     0.0971/0.1257   0.1511 – 0.1727
==========  ========  ==============  ===============

``period`` lands inside one design's own value and 0.023 x-heights below the
other's; the §c sidebearing check's ``lsb + rsb`` deviation is 0.023 x-heights
for it and 0.042 for ``comma``.  The difference is real and recorded:
professionals give punctuation a little more air than a flat side of the same
average margin would get (HT LetterSpacer carries a per-category factor for
exactly this), and nothing in :mod:`phene_type` has a place to put such a
factor that is not a per-letter table, which ARCHITECTURE §9 forbids.
:mod:`phene_type.evaluate.spacing_eval` reports every glyph below 50% band ink
coverage as a note — not because the answer is wrong, but because it rests on a
dozen rows.

Ill-conditioning, recorded (a property of ARCHITECTURE §9's formula, not of
this implementation): on a side whose rows nearly all saturate, ``dG/ds`` is
small and ``s`` is very sensitive to the target area.  A reference ``r``'s
right side moves 0.066 x-heights for a 10% change in the multiplier, against
0.023 for ``o`` — and the cap-frame recessed sides are worse still: on that
face's own outlines a 2.6% multiplier change moves ``T``'s left sidebearing 0.031
x-heights and a 4.6% change moves ``L``'s right one 0.055.  Sidebearings on
wide-open sides are therefore the least stable output of the engine, are the
first place to look if a future genome's spacing goes strange, and are the
reason the 7% frame multiplier above is worth as much as it is: on ``T`` it is
the difference between an lsb of −0.015 x-heights and one of +0.063.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping, Sequence

from phene_type.model.description import Genome
from phene_type.model.frames import Frame, VERTICAL_FRAMES
from phene_type.render.base import Contour, EdgeProfile
from phene_type.render.profiles import (DEFAULT_BAND, from_contours,
                                      band_bounds)
from phene_type.resolver.geometry import cubic_point

__all__ = [
    "BODY_ZONE",
    "CLASS_MULTIPLIERS",
    "FRAME_MULTIPLIERS",
    "DIAGONAL_ASYMMETRY_MIN",
    "FLAT_BAND",
    "FLAT_RUN_MIN",
    "GlyphSpacing",
    "OPEN_INTERIOR_MIN",
    "SIDE_CLASSES",
    "SideProfileFeatures",
    "SpacingPolicy",
    "TABLE_KEYS",
    "spans_frame",
    "spanning_profile",
    "check_solvable",
    "classify_side",
    "frame_span",
    "glyph_spacing",
    "profile_of",
    "profile_of_side",
    "spacing_band",
    "side_body",
    "side_deficits",
    "side_features",
    "solve_sidebearing",
]

#: The closed set of side classes (ARCHITECTURE §9).
SIDE_CLASSES: tuple[str, ...] = ("flat", "round", "diagonal", "open")

#: Deficit, in x-heights, within which a row counts as sitting *at* the side's
#: ink extreme.  0.04 × x-height ≈ a quarter of a stem in the neutral genome.
FLAT_BAND = 0.04
#: The BODY zone, in frame spans: the rows whose ink sets a side's body line
#: (:func:`side_body`).  A side is spaced from the extreme of its ink inside
#: this zone, not from its extreme tip, because a serif is a spike a few rows
#: tall at the frame's edges and spacing from its tip parks the stem at the
#: depth cap and makes the solve knife-edged (2026-10-06: our serif n read
#: -0.13 stems at its tip where the serif class reads +0.26).  Calibrated on
#: the 72-face population with tools/calibrate_sidebearings.py: with the body
#: line every serif face's stem side classifies `flat` (11 of 34 did from the
#: tip) and the serif class's flat multiplier reads 1.047 +/- 0.018 across 34
#: faces where it read 1.099 +/- 0.043 across 11; the three sans classes'
#: multipliers move by at most 0.05 and their within-face spread not at all;
#: 0.2-0.8 and 0.3-0.7 give the same readings to 0.02, so the zone is not a
#: tuned number.
BODY_ZONE: tuple[float, float] = (0.2, 0.8)
#: The genome's spacing-table keys, ``<frame>_<side class>``.
TABLE_KEYS: tuple[str, ...] = tuple(f"{frame}_{name}" for frame in ("x", "cap")
                                    for name in ("flat", "round", "diagonal", "open"))
#: Font units within which two x readings count as the same extreme.
_EXTREME_SLACK = 0.5

#: Longest contiguous at-the-extreme run, as a fraction of the band, at or
#: above which a side is ``flat``.  Reference separation: 0.48 (the highest
#: bowl side) vs 0.81 (the lowest stem side).
FLAT_RUN_MIN = 0.60
#: ``|asymmetry|`` at or above which a non-flat side is ``diagonal``.  A
#: perfect linear ramp scores 1/3; reference separation 0.251 vs 0.308.
DIAGONAL_ASYMMETRY_MIN = 0.28
#: Middle-half mean recession at or above which a side is ``open``.  Reference
#: separation 0.11 (the highest stem side with a spur) vs 0.26 (the lowest
#: mouth).
OPEN_INTERIOR_MIN = 0.20

#: Per-class target-area multipliers, derived in the module docstring from the
#: reference fonts' own outlines.  ``flat`` is pinned at 1.0 — ARCHITECTURE
#: §9's ``area`` is *defined* by a flat side — and the rest are relative.
CLASS_MULTIPLIERS: Mapping[str, float] = {
    "flat": 1.000,
    "round": 0.889,
    "diagonal": 0.981,
    "open": 0.976,
}

#: Per-**frame** target-area multipliers, derived in the
#: module docstring by the same method as :data:`CLASS_MULTIPLIERS`: run the
#: engine on the references' own cap-frame outlines and take the median
#: multiplier that reproduces their own sidebearings, relative to the x-frame
#: flat level.  ``x`` is pinned at 1.0 for the same reason ``flat`` is.
FRAME_MULTIPLIERS: Mapping[str, float] = {
    "x": 1.000,
    "cap": 1.067,
}


def frame_span(frame: Frame, vertical: str = "x") -> float:
    """Font units spanned by the glyph's own frame (``v`` ∈ [0, 1]).

    The same rule :class:`phene_type.model.frames.FrameMap` uses — cap height
    for a cap-frame glyph (caps *and* digits), x-height otherwise — so the
    spacing engine samples a glyph over the band it was drawn in.
    """
    if vertical not in VERTICAL_FRAMES:
        raise ValueError(
            f"frame.vertical must be one of {VERTICAL_FRAMES}, got {vertical!r}")
    return frame.cap_height if vertical == "cap" else frame.x_height


# ---------------------------------------------------------------------------
# policy
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SpacingPolicy:
    """``genome.spacing`` as the engine reads it, plus the two multiplier sets.

    Both multiplier sets are engine constants rather than genome fields:
    DESCRIPTION-SPEC §6's ``spacing`` block admits exactly ``method``,
    ``area``, ``depth``, ``band`` and ``word_space``, and ARCHITECTURE §9
    describes the multipliers as a property of the *method* ("come from
    profile shape classification"), not of the style.  A genome that wants
    looser round sides moves ``area``; a genome that wants a different
    round/flat *relationship* is asking for a different spacing method.  The
    same argument carries to :data:`FRAME_MULTIPLIERS`: how
    much more white a cap-frame glyph holds than an x-frame one is measured
    from the references, not chosen by a style.

    ``band`` is in **frame spans**, not x-heights: :meth:`band_for` turns it
    into the x-heights :func:`phene_type.render.profiles.from_contours` takes.
    """

    area: float
    depth: float
    band: tuple[float, float]
    word_space: float | None = None
    multipliers: Mapping[str, float] = None  # type: ignore[assignment]
    frame_multipliers: Mapping[str, float] = None  # type: ignore[assignment]
    #: ``{"x_flat": m, ..., "cap_open": m}``: the genome's own ABSOLUTE
    #: multiplier per frame and side class (class x frame in one number), read
    #: off its style class's population by tools/measure_spacing_multipliers.py
    #: (2026-10-06).  When present it replaces ``multipliers`` x
    #: ``frame_multipliers``, which stay the engine's fallback for a genome
    #: that states none (an outside corpus).
    table: Mapping[str, float] | None = None
    #: the multiplier for a SPANNING side (:func:`spans_frame`): the open side
    #: of a bracket, parenthesis or brace, whose widest ink lies past both
    #: ends of its frame band.  Read off the population by
    #: tools/measure_spacing_multipliers.py (2026-11); ``None`` spaces such a
    #: side by its class like any other.
    spanning: float | None = None

    def __post_init__(self) -> None:
        if self.multipliers is None:
            object.__setattr__(self, "multipliers", dict(CLASS_MULTIPLIERS))
        if self.frame_multipliers is None:
            object.__setattr__(self, "frame_multipliers",
                               dict(FRAME_MULTIPLIERS))
        missing = [name for name in SIDE_CLASSES if name not in self.multipliers]
        if missing:
            raise ValueError(f"spacing policy has no multiplier for {missing}")
        missing = [name for name in VERTICAL_FRAMES
                   if name not in self.frame_multipliers]
        if missing:
            raise ValueError(
                f"spacing policy has no frame multiplier for {missing}")
        if self.band[1] <= self.band[0]:
            raise ValueError(f"spacing band must be increasing, got {self.band!r}")
        if self.depth <= 0.0 or self.area <= 0.0:
            raise ValueError("spacing area and depth must both be positive")

    @classmethod
    def from_genome(cls, genome: Genome,
                    multipliers: Mapping[str, float] | None = None,
                    frame_multipliers: Mapping[str, float] | None = None,
                    ) -> "SpacingPolicy":
        """Read the policy out of ``genome.spacing``, with §9's defaults."""
        spacing = genome.spacing or {}
        band = spacing.get("band", DEFAULT_BAND)
        word_space = spacing.get("word_space")
        spanning = spacing.get("spanning")
        table = {key: float(spacing[key]) for key in TABLE_KEYS  # type: ignore[arg-type]
                 if key in spacing}
        if table and set(table) != set(TABLE_KEYS):
            raise ValueError(
                f"genome {genome.name!r} states {sorted(table)} of the spacing "
                f"table and not {sorted(set(TABLE_KEYS) - set(table))}: the "
                f"table is all eight multipliers or none")
        return cls(
            area=float(spacing.get("area", 0.14)),          # type: ignore[arg-type]
            depth=float(spacing.get("depth", 0.15)),        # type: ignore[arg-type]
            band=(float(band[0]), float(band[1])),          # type: ignore[index]
            word_space=None if word_space is None else float(word_space),  # type: ignore[arg-type]
            multipliers=dict(CLASS_MULTIPLIERS if multipliers is None
                             else multipliers),
            frame_multipliers=dict(FRAME_MULTIPLIERS if frame_multipliers is None
                                   else frame_multipliers),
            table=table or None,
            spanning=None if spanning is None else float(spanning),  # type: ignore[arg-type]
        )

    @property
    def band_height(self) -> float:
        """Height of the spacing band, in **frame spans** (``|band|``)."""
        return self.band[1] - self.band[0]

    def multiplier(self, side_class: str) -> float:
        return float(self.multipliers[side_class])

    def factor(self, side_class: str, vertical: str = "x") -> float:
        """The whole multiplier on ``area`` for one side: the genome's table
        entry where it states one, else class x frame."""
        if self.table is not None:
            return float(self.table[f"{vertical}_{side_class}"])
        return self.multiplier(side_class) * self.frame_multiplier(vertical)

    def frame_multiplier(self, vertical: str) -> float:
        return float(self.frame_multipliers[vertical])

    def band_for(self, frame: Frame, vertical: str = "x") -> tuple[float, float]:
        """The glyph's own band, expressed in **x-heights**.

        The band is ``band`` × the glyph's own frame span (x-height for an
        x-frame glyph, cap height for a cap-frame one).  It is returned in
        x-heights because that is the unit
        :func:`phene_type.render.profiles.from_contours` takes; multiplying by
        ``span / x_height`` here keeps that shared helper untouched.
        """
        ratio = frame_span(frame, vertical) / frame.x_height
        return (self.band[0] * ratio, self.band[1] * ratio)

    def cap(self, x_height: float) -> float:
        """Per-row depth cap in font units.

        Deliberately x-height-based for every frame: the cap is a *horizontal*
        depth (how far into a counter the white is counted), and stems — the
        thing it is scaled against — do not grow with the frame.
        """
        return self.depth * x_height

    def target(self, x_height: float, side_class: str, span: float | None = None,
               vertical: str = "x", spanning: bool = False) -> float:
        """Target area in square font units for one side of one glyph.

        ``span`` is the glyph's own frame span (defaults to ``x_height``).  The
        target is linear in the span, so ``target / band_height`` — the average
        white margin the side must hold — is the same number for every frame.
        A ``spanning`` side takes the policy's spanning multiplier where it
        states one.
        """
        if span is None:
            span = x_height
        factor = (self.spanning if spanning and self.spanning is not None
                  else self.factor(side_class, vertical))
        return self.area * factor * x_height * span

    def solvable(self, side_class: str, vertical: str = "x") -> bool:
        """Whether the integral has a solution for this class.

        Span-free: both the target and the capped integral's ceiling are linear
        in the frame span, so the condition is the same for every frame.
        """
        return self.area * self.factor(side_class, vertical) < self.depth * self.band_height


def check_solvable(policy: SpacingPolicy) -> tuple[str, ...]:
    """Class/frame combinations whose target area is unreachable, and the
    spanning side where its multiplier is.

    Empty when every one of them solves.  A combination is reported as
    ``"class"`` for the x-frame and ``"class (cap frame)"`` for the cap frame,
    and the spanning multiplier as ``"spanning (a bracket's open side)"``, so
    the build error names what is wrong.  A spanning side's target takes
    ``spacing.spanning`` in place of the class and frame multipliers
    (:meth:`SpacingPolicy.target`), so it solves under the same condition,
    ``area x spanning < depth x |band|``, which
    :func:`solve_sidebearing` would otherwise refuse glyph by glyph.
    """
    bad: list[str] = []
    for vertical in VERTICAL_FRAMES:
        for name in SIDE_CLASSES:
            if not policy.solvable(name, vertical):
                bad.append(name if vertical == "x" else f"{name} ({vertical} frame)")
    if policy.spanning is not None and not (
            policy.area * policy.spanning < policy.depth * policy.band_height):
        bad.append("spanning (a bracket's open side)")
    return tuple(bad)


# ---------------------------------------------------------------------------
# profile features and classification
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SideProfileFeatures:
    """Shape descriptors of one side's deficit sequence (see module docstring)."""

    side: str
    extreme: float
    peak: float
    recession: float
    asymmetry: float
    interior: float
    flat_run: float
    ink_rows: int
    rows: int

    def as_dict(self) -> dict:
        return {
            "side": self.side,
            "extreme": round(self.extreme, 4),
            "peak": round(self.peak, 5),
            "recession": round(self.recession, 5),
            "asymmetry": round(self.asymmetry, 5),
            "interior": round(self.interior, 5),
            "flat_run": round(self.flat_run, 5),
            "ink_rows": self.ink_rows,
            "rows": self.rows,
        }


def _side_extreme_rows(contours: Sequence[Contour]
                       ) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """``(left_ys, right_ys)`` — every y at which each side's ink reaches its
    own horizontal extreme.

    Exact rather than sampled: a cubic's x-extrema are its endpoints plus the
    roots of its derivative, and the y at those parameters is where the glyph
    is at its widest on that side.  A profile row cannot report an extreme it
    never samples, so this is what the band has to contain.
    """
    left, right = math.inf, -math.inf
    left_ys: list[float] = []
    right_ys: list[float] = []
    for contour in contours:
        for cubic in contour:
            for t in (0.0, 1.0, *_x_extrema(cubic)):
                point = cubic_point(cubic, t)
                if point[0] < left - _EXTREME_SLACK:
                    left, left_ys = point[0], [point[1]]
                elif point[0] <= left + _EXTREME_SLACK:
                    left = min(left, point[0])
                    left_ys.append(point[1])
                if point[0] > right + _EXTREME_SLACK:
                    right, right_ys = point[0], [point[1]]
                elif point[0] >= right - _EXTREME_SLACK:
                    right = max(right, point[0])
                    right_ys.append(point[1])
    return (tuple(left_ys), tuple(right_ys))


def _x_extrema(cubic) -> tuple[float, ...]:
    """Interior parameters at which one cubic's x is stationary."""
    p0, p1, p2, p3 = (point[0] for point in cubic)
    a = 3.0 * (-p0 + 3.0 * p1 - 3.0 * p2 + p3)
    b = 6.0 * (p0 - 2.0 * p1 + p2)
    c = 3.0 * (p1 - p0)
    if abs(a) < 1e-12:
        if abs(b) < 1e-12:
            return ()
        roots = (-c / b,)
    else:
        discriminant = b * b - 4.0 * a * c
        if discriminant < 0.0:
            return ()
        root = math.sqrt(discriminant)
        roots = ((-b + root) / (2.0 * a), (-b - root) / (2.0 * a))
    return tuple(t for t in roots if 0.0 < t < 1.0)


def spacing_band(contours: Sequence[Contour], frame: Frame,
                 policy: SpacingPolicy, vertical: str = "x",
                 side: str | None = None) -> tuple[float, float]:
    """The font-unit band this glyph is sampled over, in x-heights.

    The band starts as the glyph's own frame band — ``policy.band`` × x-height
    for an x-frame glyph, × cap height for a cap-frame one — and is then
    **extended until it holds the glyph's own horizontal extremes**.

    The extension carries the frame band's own argument to its end.  A frame
    band keeps a glyph from being spaced from an unrepresentative slice of
    itself only while the glyph is drawn inside its frame: a parenthesis
    reaches its widest at its two tips, 181 units below the baseline and 47
    above the cap, and neither tip is in any frame band the corpus has — so the
    sidebearing would be solved against an extreme the glyph does not have and
    the closing side would come out **negative**.

    The rule is geometric and reads no letter: where a side's extreme is not
    attained anywhere inside the band, the band grows to that side's own ink in
    that direction, and no further.  A glyph that reaches its widest inside its
    frame — every letter but ``f`` and ``j``, whose hook and tail are their own
    widest points — is untouched, ascenders and descenders included: ``b``'s
    widest ink is its stem and its bowl, both inside the x-band, and the band
    does not grow to swallow its ascender.

    **The band is per SIDE**, because the criterion is: ``side`` selects one,
    and ``None`` asks for the union (which is what a two-sided profile needs).
    ``f`` is the case that makes it matter — its right extreme is the hook,
    above the x-band, and its left extreme is the crossbar, inside it.  Growing
    the left band too would hand the left side the hook's own deep recession as
    free white and pull ``f``'s left sidebearing negative, which is the defect
    this rule exists to remove, not one to import.

    The target area scales with the band (see :func:`glyph_spacing`), so the
    *average* white a side must hold per row is exactly what it was.
    """
    low, high = band_bounds(frame, policy.band_for(frame, vertical))
    if not contours:
        return (low, high)
    ys = [point[1] for contour in contours for cubic in contour
          for point in cubic]
    if not ys:
        return (low, high)
    ink_low, ink_high = min(ys), max(ys)
    wanted = _side_extreme_rows(contours)
    if side == "left":
        wanted = wanted[:1]
    elif side == "right":
        wanted = wanted[1:]
    elif side is not None:
        raise ValueError(f"side must be 'left', 'right' or None, got {side!r}")
    for rows in wanted:
        if not rows or any(low <= y <= high for y in rows):
            continue                     # this side's extreme is in the band
        if any(y < low for y in rows):
            low = min(low, ink_low)
        if any(y > high for y in rows):
            high = max(high, ink_high)
    return (low, high)


def spans_frame(contours: Sequence[Contour], frame: Frame,
                policy: SpacingPolicy, vertical: str, side: str,
                body: float, extreme: float) -> bool:
    """Whether this side OPENS between two tips past both ends of its frame.

    The open side of a bracket, a parenthesis or a brace: the side reaches its
    widest both below its frame band and above it, and its body line --
    :func:`side_body`'s, the ink over the frame's middle -- stands inside that
    widest ink, so between the two tips lies an opening as deep as the glyph is
    tall, which no letter has.  Designers give that side much more room than
    the area model gives a counter of the same depth, so it takes its own
    multiplier, and is read over its WHOLE height (:func:`spanning_profile`):
    the frame band, grown only toward the side's single widest row, sees one
    of its two arms and not the other.  A stem's outer side reaches its widest past both ends too but
    its body IS its widest ink; j's hook and f's reach past one end only; a
    C's terminals stay inside its frame.
    """
    low, high = band_bounds(frame, policy.band_for(frame, vertical))
    left_ys, right_ys = _side_extreme_rows(contours)
    rows = left_ys if side == "left" else right_ys
    if not (any(y < low for y in rows) and any(y > high for y in rows)):
        return False
    return abs(body - extreme) > 1e-6


def spanning_profile(contours: Sequence[Contour], frame: Frame) -> EdgeProfile:
    """A spanning side's profile: over the glyph's whole ink height.

    Read so, the area model at the class multipliers lands within about 0.02
    x-heights of what the population's designers draw on a bracket's,
    parenthesis's and brace's open side (2026-11, a scratch reading over the
    bound population, not a probe); over the grown frame band it lands
    0.1 short on a bracket, whose lower arm that band never reaches.
    """
    ys = [point[1] for contour in contours for cubic in contour
          for point in cubic]
    return from_contours(contours, frame, band=(min(ys) / frame.x_height,
                                                max(ys) / frame.x_height))


def profile_of(contours: Sequence[Contour], frame: Frame,
               policy: SpacingPolicy, vertical: str = "x") -> EdgeProfile:
    """The glyph's :class:`EdgeProfile` over its **own frame's** band.

    ``vertical`` is the glyph's ``frame.vertical`` (DESCRIPTION-SPEC §2): an
    x-frame glyph is sampled over ``policy.band × x_height``, a cap-frame one
    over the same relative band scaled to cap height.

    This is the frame band and nothing else — the pair-gap probe reads two
    glyphs against each other over one shared band and must not have one of
    them silently resampled.  The sidebearing solve, which reads a glyph
    against *itself*, takes :func:`profile_of_side` instead.
    """
    return from_contours(contours, frame,
                         band=policy.band_for(frame, vertical))


def profile_of_side(contours: Sequence[Contour], frame: Frame,
                    policy: SpacingPolicy, vertical: str, side: str
                    ) -> EdgeProfile:
    """The glyph's profile over the band THIS side is solved on."""
    low, high = spacing_band(contours, frame, policy, vertical, side)
    return from_contours(contours, frame,
                         band=(low / frame.x_height, high / frame.x_height))


def side_deficits(profile: EdgeProfile, side: str) -> tuple[float, list[float]]:
    """``(extreme, deficits)`` for one side; ``+inf`` on a row with no ink.

    ``extreme`` is ``L = min l(y)`` on the left and ``R = max r(y)`` on the
    right — the ink limit the sidebearing is measured from.
    """
    if side not in ("left", "right"):
        raise ValueError(f"side must be 'left' or 'right', got {side!r}")
    values = profile.left if side == "left" else profile.right
    finite = [v for v in values if math.isfinite(v)]
    if not finite:
        raise ValueError("edge profile carries no ink inside the spacing band")
    extreme = min(finite) if side == "left" else max(finite)
    deficits: list[float] = []
    for value in values:
        if not math.isfinite(value):
            deficits.append(math.inf)
        elif side == "left":
            deficits.append(value - extreme)
        else:
            deficits.append(extreme - value)
    return extreme, deficits


def side_body(profile: EdgeProfile, side: str, zone: tuple[float, float]
              ) -> tuple[float, float, list[float], EdgeProfile]:
    """``(extreme, body, deficits, body_profile)`` for one side.

    ``zone`` is a font-unit y range (:data:`BODY_ZONE` of the glyph's frame).
    ``body`` is the side's ink limit over the rows inside it -- the stem, where
    a serif's tip is the extreme -- and falls back to ``extreme`` where the
    zone holds no ink (a quote, a period).  ``deficits`` are measured from the
    body line and are NEGATIVE on a row whose ink reaches past it: a serif's
    ink there is white the side does not have, and the spacing integral
    counts it so.  ``body_profile`` is the profile with those rows pulled in
    to the body line, which is what the side is CLASSIFIED on -- so a serifed
    stem is a flat side, as the sans stem it is built on.
    """
    extreme, _ = side_deficits(profile, side)
    values = profile.left if side == "left" else profile.right
    inside = [v for i, v in enumerate(values)
              if math.isfinite(v) and zone[0] <= profile.row_y(i) <= zone[1]]
    if inside:
        body = min(inside) if side == "left" else max(inside)
    else:
        body = extreme
    deficits: list[float] = []
    pulled: list[float] = []
    for value in values:
        if not math.isfinite(value):
            deficits.append(math.inf)
            pulled.append(value)
        elif side == "left":
            deficits.append(value - body)
            pulled.append(max(value, body))
        else:
            deficits.append(body - value)
            pulled.append(min(value, body))
    body_profile = EdgeProfile(
        rows=profile.rows, band=profile.band,
        left=tuple(pulled) if side == "left" else profile.left,
        right=tuple(pulled) if side == "right" else profile.right)
    return extreme, body, deficits, body_profile


def side_features(profile: EdgeProfile, side: str, x_height: float
                  ) -> SideProfileFeatures:
    """Geometric descriptors of one side (module docstring, "Side classification")."""
    extreme, deficits = side_deficits(profile, side)
    rows = profile.rows
    finite = [d for d in deficits if math.isfinite(d)]
    peak = max(finite) if finite else 0.0
    if peak <= 1e-9:
        weights = [0.0 if math.isfinite(d) else 1.0 for d in deficits]
    else:
        weights = [1.0 if not math.isfinite(d) else d / peak for d in deficits]

    mid = 0.5 * (profile.band[0] + profile.band[1])
    half = 0.5 * (profile.band[1] - profile.band[0])
    positions = [(profile.row_y(i) - mid) / half for i in range(rows)]

    total = sum(weights)
    asymmetry = (sum(w * u for w, u in zip(weights, positions)) / total
                 if total > 1e-9 else 0.0)
    inner = [w for w, u in zip(weights, positions) if abs(u) <= 0.5]
    interior = sum(inner) / len(inner) if inner else 0.0

    band = FLAT_BAND * x_height
    longest = current = 0
    for value in deficits:
        current = current + 1 if value <= band else 0
        longest = max(longest, current)

    return SideProfileFeatures(
        side=side,
        extreme=extreme,
        peak=peak / x_height,
        recession=total / rows,
        asymmetry=asymmetry,
        interior=interior,
        flat_run=longest / rows,
        ink_rows=len(finite),
        rows=rows,
    )


def classify_side(features: SideProfileFeatures) -> str:
    """One of :data:`SIDE_CLASSES`, from geometry alone."""
    if features.flat_run >= FLAT_RUN_MIN:
        return "flat"
    if abs(features.asymmetry) >= DIAGONAL_ASYMMETRY_MIN:
        return "diagonal"
    if features.interior >= OPEN_INTERIOR_MIN:
        return "open"
    return "round"


# ---------------------------------------------------------------------------
# the solve
# ---------------------------------------------------------------------------

def solve_sidebearing(deficits: Sequence[float], *, row_height: float,
                      cap: float, target: float) -> float:
    """Exact solution of ARCHITECTURE §9's integral for one side.

    ``deficits`` is one value per profile row (``+inf`` where the row has no
    ink, which contributes ``cap``); ``row_height`` is the band height divided
    by the row count.  Raises :class:`ValueError` when the target area exceeds
    what the capped integral can reach (the unsatisfiable case).
    """
    if row_height <= 0.0:
        raise ValueError("row height must be positive")
    rows = len(deficits)
    finite = sorted(d for d in deficits if math.isfinite(d))
    count = len(finite)
    if count == 0:
        raise ValueError("no ink in the spacing band: the side has no profile")
    # Blank rows are dropped from the integral and the target is scaled by the
    # ink-row fraction with them, so the equation solved is
    #   row_height · Σ_ink min(s + dᵢ, cap)  =  target · ink_rows / rows
    # — i.e. the *average* white the side must hold is the same whatever
    # fraction of the band the glyph occupies.  A glyph with ink on every row
    # (every full-height letter) is unaffected: the two forms coincide.
    wanted = target * count / rows / row_height
    if wanted >= count * cap:
        raise ValueError(
            f"spacing target {target:.1f} sq units is unreachable: the capped "
            f"integral tops out at {row_height * rows * cap:.1f}")

    # G(s) = Σ min(s + dᵢ, cap): piecewise linear, breakpoints at cap − dᵢ
    # (ascending as dᵢ descends).  Walk the pieces and interpolate.
    total = sum(finite)
    # leftmost piece: every term unsaturated, G(s) = count·s + total
    first_break = cap - finite[-1]          # largest deficit saturates first
    value = count * first_break + total
    if wanted <= value:
        return (wanted - total) / count

    lower_s = first_break
    lower_value = value
    remaining = total - finite[-1]
    for index in range(1, count):
        saturated = index                    # terms already at the cap
        upper_s = cap - finite[count - 1 - index]
        slope = count - saturated
        upper_value = saturated * cap + slope * upper_s + remaining
        if wanted <= upper_value or slope == 0:
            if slope == 0:                   # pragma: no cover - wanted < count·cap
                break
            return lower_s + (wanted - lower_value) / slope
        lower_s, lower_value = upper_s, upper_value
        remaining -= finite[count - 1 - index]
    # every term saturated: unreachable, guarded above
    raise ValueError("spacing target is unreachable")  # pragma: no cover


# ---------------------------------------------------------------------------
# per-glyph result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GlyphSpacing:
    """One glyph's spacing: both sidebearings, both classes, the advance."""

    name: str
    left: float
    right: float
    left_class: str
    right_class: str
    ink_left: float
    ink_right: float
    left_features: SideProfileFeatures
    right_features: SideProfileFeatures
    #: the glyph's ``frame.vertical`` — which band it was sampled over
    vertical: str = "x"
    #: font-unit y range actually sampled (``policy.band × frame span``)
    band: tuple[float, float] = (0.0, 0.0)

    @property
    def advance(self) -> float:
        """Font-unit advance: ink width inside the band plus both sidebearings."""
        return (self.ink_right - self.ink_left) + self.left + self.right

    @property
    def origin_shift(self) -> float:
        """How far right to move body coordinates so the origin is the pen."""
        return self.left - self.ink_left

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "vertical": self.vertical,
            "band": [round(self.band[0], 3), round(self.band[1], 3)],
            "left": round(self.left, 3),
            "right": round(self.right, 3),
            "left_class": self.left_class,
            "right_class": self.right_class,
            "ink_left": round(self.ink_left, 3),
            "ink_right": round(self.ink_right, 3),
            "advance": round(self.advance, 3),
            "left_features": self.left_features.as_dict(),
            "right_features": self.right_features.as_dict(),
        }


def glyph_spacing(name: str, contours: Sequence[Contour], frame: Frame,
                  policy: SpacingPolicy, vertical: str = "x") -> GlyphSpacing:
    """Space one glyph from its rendered outline (ARCHITECTURE §9).

    ``vertical`` is the glyph's ``frame.vertical``; it selects the band the
    glyph is sampled over and the span the target area scales with.
    """
    x_height = frame.x_height
    cap = policy.cap(x_height)
    sides: dict[str, tuple[float, str, float, SideProfileFeatures]] = {}
    bands: list[tuple[float, float]] = []
    for side in ("left", "right"):
        profile = profile_of_side(contours, frame, policy, vertical, side)
        bands.append(profile.band)
        # the span the target scales with is this side's own band, so that the
        # average white per row — ``target / |Z|`` — is the same number
        # whatever band the side was sampled over (:func:`spacing_band`).
        span = (profile.band[1] - profile.band[0]) / policy.band_height
        frame_units = frame_span(frame, vertical)
        zone = (frame.baseline + BODY_ZONE[0] * frame_units,
                frame.baseline + BODY_ZONE[1] * frame_units)
        extreme, body, deficits, body_profile = side_body(profile, side, zone)
        features = side_features(body_profile, side, x_height)
        side_class = classify_side(features)
        spanning = spans_frame(contours, frame, policy, vertical, side, body,
                               extreme)
        if spanning:
            # the class stays the band reading's (kerning reads it); the
            # solve sees the whole side, both arms
            profile = spanning_profile(contours, frame)
            span = (profile.band[1] - profile.band[0]) / policy.band_height
            extreme, body, deficits, _ = side_body(profile, side, zone)
        # the solve is from the BODY line; the sidebearing the font carries
        # is from the ink extreme, which a serif puts outside it
        from_body = solve_sidebearing(
            deficits, row_height=profile.row_height, cap=cap,
            target=policy.target(x_height, side_class, span, vertical,
                                 spanning=spanning))
        value = from_body - abs(body - extreme)
        sides[side] = (value, side_class, extreme, features)
    left, left_class, ink_left, left_features = sides["left"]
    right, right_class, ink_right, right_features = sides["right"]
    return GlyphSpacing(
        name=name, left=left, right=right,
        left_class=left_class, right_class=right_class,
        ink_left=ink_left, ink_right=ink_right,
        left_features=left_features, right_features=right_features,
        vertical=vertical,
        band=(min(b[0] for b in bands), max(b[1] for b in bands)),
    )
