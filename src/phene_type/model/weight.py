"""The normative nominal-weight law and the role->parameter bindings.

ARCHITECTURE §7.1 fixes one weight function shared by the resolver (which uses
it for the ink-referenced frame insets) and by renderers (which use it as the
default stroke weight)::

    w(theta, role) = W_role * (contrast + (1 - contrast) * |sin theta| ** DIAGONAL_EXPONENT)

``theta`` is the centerline tangent angle from horizontal, in degrees, so a
vertical stroke (90°) gets the role's full reference weight and a horizontal
one gets ``contrast`` times it.  ``W_role`` comes from the role table of
ARCHITECTURE §7.2, reproduced here as :class:`WeightLaw` — the *only* copy in
the code, so the table cannot drift.

The exponent is an amendment: ARCHITECTURE §7.1 as written is the special
case ``DIAGONAL_EXPONENT = 1``.  See :data:`DIAGONAL_EXPONENT` for the
measurement that fixes it and for what that measurement does *not* show.

The shoulder is the documented exception (ARCHITECTURE decision 20): on
shoulder edges ``$shoulder.taper`` **replaces** ``contrast`` rather than
multiplying it, because the measured arch apex (0.87–0.91 × stem) is heavier
than ``contrast × stem`` predicts.  The exception was extended on 2026-09-27:
the population's arch is a weight RAMP along its length -- about half a stem
where it leaves the stem, the crown between, a full stem down the far side
(``n_arch_weight_at_fifth/crown/descent_over_lc_stem``, on every class) --
and the tangent's angle alone cannot say so, the springing and the descent
being equally steep.  So a shoulder's weight reads the direction of TRAVEL
as well: ``$shoulder.rise_weight`` where it travels straight up,
``$shoulder.fall_weight`` straight down, the crown's ``$shoulder.taper``
between.  The renderer reads the ramp by POSITION along the arch
(:meth:`WeightLaw.shoulder_along`: one quadratic through the two ends and
the crown, in the fraction of the arch's horizontal extent in writing
order, which is how the population's ramp runs); :meth:`WeightLaw.weight`
stays the resolver's angle law, which agrees with the ramp at the crown.

A spine's WAIST is read here at the angle of the steepest point the spine
reaches beside it rather than at its own (ARCHITECTURE §7.2's spine row): the
renderer passes that angle in, so this function is unchanged and the resolver
reads it as before.

A TAIL keeps the stem as its vertical reference and thins toward the
round's horizontal, ``bowl_weight * contrast`` (2026-12-03,
``tools/measure_tail_weight.py``): the population's tails leave their stems
at the stem's weight and run as heavy as the o's bottom where they run
horizontal.

A ROUND's axis is tilted by the genome's stress angle (``weights.stress``,
degrees, 2026-12-11)::

    w(theta) = W_role * f(theta - stress) / f(90 - stress),
    f(a) = contrast + (1 - contrast) * |sin a| ** DIAGONAL_EXPONENT

on the ``bowl`` and ``loop`` roles (:data:`STRESSED_ROLES`) alone.  This is
the form ``tools/measure_bowl_modulation.py`` fits to the population's o
and bowls (``o_stress_deg``: positive where the thick strokes lean back,
thick at the lower left and upper right), so the genome value is that fit's
parameter and the instrument reads it back.  Dividing by ``f(90 - stress)``
keeps the round's VERTICAL at ``W_role`` -- the fit's free scale, set where
the ledger states the bowl's weight -- so a tilt redistributes the weight
around the turn and moves no vertical tangent.  Every other role reads the
untilted law: a stem stays the stem, a level arm and a bar stay what they
measure, a diagonal stays on the calibration below (measured with no tilt),
and the shoulder's ramp and the tail's turn are their own rows.  At a stress
of 0 the tilt is not evaluated at all, so the law is exactly the untilted
one.

Units: weights are font units, angles degrees CCW from +x.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping

__all__ = [
    "DIAGONAL_EXPONENT",
    "ROLES",
    "STRESSED_ROLES",
    "WeightLaw",
    "role_squareness",
    "squareness_exponent",
]

#: Exponent on the ``|sin theta|`` term of the §7.1 weight law.
#:
#: **Calibration data** — perpendicular stroke thickness of every pure diagonal
#: in the three references, over stem, measured by ``tools/measure_diagonals.py``
#: (least-squares edge slopes across a clean band, thickness = horizontal run x
#: |sin theta|).  The per-face table is not published: two of the three
#: references are measure-only (``docs/BOUNDARIES.md`` §3), and the reasoning
#: below needs only the readings taken together.
#:
#: **Why 1.5.**  Across 41 measured diagonal strokes spanning 44-76 degrees the
#: references sit at 0.88-1.06 x stem, mean 0.96.  Fitting
#: ``contrast + (1 - contrast) * |sin|**p`` (contrast pinned at 0.84 by the
#: measured horizontals) over those points plus the stems gives a shallow
#: least-squares minimum at **p ~ 1.5** (rms 0.0521, against 0.0531 at p = 1
#: and 0.0528 at p = 2); a ``cos``-blend ``1 - (1-c)|cos|**q`` bottoms out at
#: the same rms with q ~ 2.5, and the elliptical-pen law
#: ``sqrt(sin^2 + c^2 cos^2)`` at 0.0525 — the three families are
#: indistinguishable on this data, so the cheapest form of the stated law is
#: the one taken.  End-to-end the effect is small and uniformly non-negative:
#: median per-glyph IoU 0.8609 -> 0.8618, v +0.003, o +0.004, no glyph worse
#: than -0.002, and (unlike p = 2 or 2.5) max HD95 stays at 0.0795, inside the
#: 0.080 gate.
#:
#: **Why it is not refitted on the caps and digits.**  Over 98 accepted
#: diagonal strokes across 18 glyphs and 3 references (44.5-76.2 degrees),
#: each normalized by its own **zone** stem -- every reference's cap stem is
#: heavier than its lowercase stem, so a caps ratio divided by the lowercase
#: stem reads 5-12 % too high -- the thickness is
#: **not a function of angle**.  In the 55-58 degree band, same fonts, the
#: data spans 0.788 to 1.049; over all 98 diagonals
#: r-squared(theta) = 0.074 and the sign is *negative*, and a single constant
#: 0.926 with no angle term fits the diagonals better (rms 0.0562) than the
#: best two-parameter angle law (0.0710).  Refitting would put p ~ 3.5 for a
#: 5 % rms gain, at a cost of >= 0.03 on 18 already well-fitted strokes
#: (k/K legs, x/X, Y, Z, z).
#:
#: The real effect is per-limb, not per-angle: a diagonal subordinate to a
#: full stem or a dominant limb runs ~0.85 x its primary (4's limb, M's second
#: diagonal, w/W's inner limbs).  That is a role/weight statement this law does
#: not express and no exponent can.
DIAGONAL_EXPONENT = 1.5

#: The 13 anatomy roles (DESCRIPTION-SPEC §3.2).
ROLES = (
    "arm", "bowl", "crossbar", "ear", "leg", "link", "loop", "shoulder",
    "spine", "spur", "stem", "tail", "tittle",
)

#: The roles whose axis ``weights.stress`` tilts: the rounds the stress is
#: measured on (``tools/measure_bowl_modulation.py``'s o, a, b, c, d, e, p
#: and q sites are all ``bowl`` edges) and the g's loop, which the role
#: table draws at the bowl's weight.
STRESSED_ROLES = frozenset({"bowl", "loop"})

#: Roles whose curvature is governed by ``$bowl.squareness`` — the documented
#: aliases of ARCHITECTURE §7.2 (loop and tail co-vary with the bowl).
_SQUARENESS_ROLES = frozenset({"bowl", "loop", "tail", "shoulder"})


@dataclass(frozen=True)
class WeightLaw:
    """Resolved weight parameters and the ARCHITECTURE §7.2 role table.

    All four fields are font units / ratios taken from the genome-resolved
    environment: ``stem`` from ``weights.stem``, ``contrast`` from
    ``weights.contrast``, ``bowl_weight`` from ``$bowl.weight``,
    ``crossbar_weight`` from ``$crossbar.weight`` and ``shoulder_taper`` from
    ``$shoulder.taper``.
    """

    stem: float
    contrast: float
    bowl_weight: float
    crossbar_weight: float
    shoulder_taper: float
    #: ``$shoulder.rise_weight`` and ``$shoulder.fall_weight``: the arch's
    #: weight over the stem where it travels straight up and straight down.
    #: The population's arch is a ramp along its length -- about half a stem
    #: leaving the stem, the crown between, a full stem down the far side
    #: (`n_arch_weight_at_fifth/crown/descent_over_lc_stem`, 2026-09-27) --
    #: which the tangent's angle alone cannot say: the springing and the
    #: descent are equally steep.  The direction of TRAVEL tells them apart.
    shoulder_rise: float = 1.0
    shoulder_fall: float = 1.0
    #: ``$dot.width`` -- the dot device's ink width in stems.  A
    #: ``tittle`` edge is the one member whose width is a fact about the MARK
    #: rather than about the stroke that draws it: the population reads
    #: ``period_dot_width_over_lc_stem`` 1.3846 (1.1753 among the square-form
    #: faces) where every other role reads its own law.  Defaulted to 1.0, so
    #: a caller that states none draws the stroke's own width.
    dot_width: float = 1.0
    #: ``weights.stem`` -- the LOWERCASE stem ``dot_width`` is measured in, and
    #: the one width in this table that does **not** follow the frame's own
    #: stem.  A cap-framed glyph resolves with
    #: ``stem`` replaced by ``weights.cap_stem`` so its strokes are drawn at
    #: the genome's cap weight; the dot device is not a stroke of the host, it
    #: is one mark instantiated in several, and the population measures it in
    #: lowercase stems on both counts: the row ``$dot.width`` cites is
    #: ``period_dot_width_over_lc_stem``, and
    #: ``exclam_over_period_dot_width_ratio`` reads 0.9894 over 72 faces (median
    #: exactly 1.0000) -- the cap-framed exclamation mark's dot IS the
    #: baseline-framed period's.  ``None`` means "no separate stem", which is
    #: what every lowercase-framed glyph wants.
    dot_stem: float | None = None
    #: ``weights.stress`` -- the angle, in degrees, the round's axis of
    #: thickness is tilted by, positive where the thick strokes lean back
    #: (the module docstring).  0, the vertical axis, is the identity.
    stress: float = 0.0

    def reference_weight(self, role: str) -> float:
        """``W_role``: the role's vertical-reference stroke width, font units."""
        if role in ("bowl", "loop"):
            return self.bowl_weight * self.stem
        if role in ("crossbar", "ear"):
            return self.crossbar_weight * self.stem
        if role == "tittle":
            stem = self.stem if self.dot_stem is None else self.dot_stem
            return self.dot_width * stem
        return self.stem

    def weight(self, role: str, tangent_deg: float) -> float:
        """Nominal stroke weight of ``role`` where its tangent is ``tangent_deg``.

        ``tangent_deg`` is the centerline direction in font units, degrees CCW
        from +x; only its angle to the horizontal matters, so the direction of
        travel along the stroke is irrelevant.  This is the RESOLVER's reading
        -- the weight it insets a frame-touching centreline by, the apex weight
        an arch is built to -- and for the shoulder it is the crown's
        ``shoulder_taper`` at the horizontal and the stem at the vertical.  The
        arch's weight RAMP (``shoulder_rise`` / ``shoulder_fall``, decision 20
        extended 2026-09-27) is the renderer's, read by position in
        :meth:`shoulder_along`; the two agree at the crown, and where the ramp
        ends heavier than the stem (the descent, 1.04 on the grotesque) the
        body clamp keeps the ink at the body's edge, which is where the
        references put the face.  Travel direction stays out of this reading
        because the resolver's callers pass tangents in several conventions
        (outward, unit, cardinal) and a vertical tangent cannot say which way
        the writing goes; the ramp reads the edge's whole extent instead.
        """
        vertical_fraction = abs(math.sin(math.radians(tangent_deg)))
        if role == "shoulder":
            taper = self.shoulder_taper
            return self.stem * (taper + (1.0 - taper) * vertical_fraction)
        if role == "crossbar":
            # ``$crossbar.weight`` is DERIVED from measured horizontal bars
            # (e bar 72.3 pm / stem 87.9 = 0.82), so it already carries the
            # horizontality; applying the contrast law on top double-thinned
            # every bar by ~17% (T's bar would render 65 units where the
            # reference draws 84.5; e's 60.6 where it draws 72.3 — the
            # ratio-without-contrast reproduces the measurement exactly).
            # A crossbar is horizontal by anatomy; its ratio is absolute.
            return self.crossbar_weight * self.stem
        contrast = self.contrast
        if role == "tail":
            # A tail is drawn as heavy as the round where it runs
            # horizontal -- its bottom reads 0.99-1.01 of the o's bottom in
            # every sans class (`g_`/`J_tail_weight_bottom_over_o_bottom`,
            # 2026-12-03) -- and leaves its stem at the stem's own weight,
            # which it continues through a tangent join.  So its vertical
            # reference stays the stem and its horizontal is the round's,
            # ``bowl_weight * contrast``: no step where it leaves the stem,
            # and an ink-placed node the two share (the J's and the g's
            # `turn`) is inset by the same half-weight as the stem's top.
            contrast = self.bowl_weight * self.contrast
        if self.stress and role in STRESSED_ROLES:
            # the round's axis tilted by the stress, its vertical kept at the
            # role's reference weight (the module docstring)
            tilted = abs(math.sin(math.radians(tangent_deg - self.stress)))
            upright = abs(math.cos(math.radians(self.stress)))
            return self.reference_weight(role) * (
                (contrast + (1.0 - contrast) * tilted ** DIAGONAL_EXPONENT)
                / (contrast + (1.0 - contrast) * upright ** DIAGONAL_EXPONENT))
        return self.reference_weight(role) * (
            contrast + (1.0 - contrast) * vertical_fraction ** DIAGONAL_EXPONENT)


    def shoulder_along(self, across: float, left_rises: bool, right_rises: bool, *,
                       left_free: bool = False, right_free: bool = False,
                       left_weight: float | None = None,
                       right_weight: float | None = None) -> float:
        """A shoulder's weight by POSITION along its arch (the renderer's reading).

        ``across`` is how far along the arch's horizontal extent the point
        lies, 0 at the LEFT end and 1 at the right -- writing order, not the
        description's -- and the crown stands at the middle by construction.
        The population's arch is a ramp that is smooth and nearly linear in
        that fraction -- 0.46, 0.56, 0.71, 0.81, 0.87, 0.93, 0.98, 1.04 stems
        from 0.15 to 0.8 of the way across on the grotesque representative --
        and a blend by the tangent's angle, which turns fast near the crown
        and slowly along the runs, pinches the crown instead.  So the ramp is
        the quadratic through the left end's weight (``shoulder_rise`` where
        the stroke travels upward there, ``shoulder_fall`` downward),
        ``shoulder_taper`` at the crown and the right end's: one smooth curve
        with no knot at the crown (two straight halves met there with a
        change of slope the eye read as a corner on the outer edge).  The u,
        whose stroke goes down its left side and up its right, is the n's
        ramp reversed: the population reads 0.96 / 0.77 / 0.54 across the u
        against 0.53 / 0.75 / 0.94 across the n.
        """
        taper = self.shoulder_taper
        # an end that is a hook (the r's arm, the f's and the a's hooks: a
        # free end on the crown's half of the glyph, read by the renderer's
        # `_shoulder_ramps`) has no far stem to ramp to and keeps the crown's
        # weight
        start = taper if left_free else (self.shoulder_rise if left_rises else self.shoulder_fall)
        end = taper if right_free else (self.shoulder_rise if right_rises else self.shoulder_fall)
        # an end that CONTINUES another stroke through a tangent join (the f's
        # hook leaving its stem) takes that stroke's weight there, in stems:
        # the ramp's thin rise is a branch's, and a continuation has none
        if left_weight is not None:
            start = left_weight
        if right_weight is not None:
            end = right_weight
        t = min(max(across, 0.0), 1.0)
        # Lagrange through (0, start), (0.5, taper), (1, end)
        return self.stem * (start * (1.0 - t) * (1.0 - 2.0 * t)
                            + taper * 4.0 * t * (1.0 - t)
                            + end * t * (2.0 * t - 1.0))


def role_squareness(role: str, params: Mapping[str, Mapping[str, object]]) -> float:
    """Squareness governing ``role``'s curvature (ARCHITECTURE §7.2).

    ``bowl``, ``loop`` and ``tail`` share ``$bowl.squareness`` — the deliberate
    aliases — and an ``arc``-form shoulder (a's hook) does too.  Roles with no
    curvature parameter fall back to the same value, which only ever reaches a
    constructor through a curved form, so the fallback is never a silent
    default for a straight role.
    """
    _ = role in _SQUARENESS_ROLES  # documented aliases; all roles share one entry
    return float(params["bowl"]["squareness"])  # type: ignore[arg-type]


def squareness_exponent(squareness: float) -> float:
    """Superellipse exponent for a squareness (ARCHITECTURE decision 24).

    ``exponent = 2 + 4 * squareness``: 0.0 is a true ellipse, the v0 default
    0.10 gives 2.4 (near-elliptical, as the grotesque references draw it), 1.0
    gives 6 (very square).
    """
    return 2.0 + 4.0 * float(squareness)
