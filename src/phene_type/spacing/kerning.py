"""Class-residual kerning (ARCHITECTURE §9).

ARCHITECTURE §9, verbatim: *"glyph sides classed by profile shape (flat, round,
diagonal-in, diagonal-out, open); per class pair the achieved gap (minimum ink
distance after sidebearings, over every row both glyphs draw on) is compared to
the target gap; residuals beyond a dead zone become class kerns, capped at
``genome.kerning.max × upm``.  Exceptions materialize as single-pair kerns only
beyond the dead zone."*

This module is that sentence, made exact.  It reuses the spacing engine's
machinery rather than re-deriving it: the side classes are
:func:`phene_type.spacing.sidebearings.classify_side`'s (the same four, from the
same geometry), the profiles are
:func:`phene_type.render.profiles.from_contours`'s exact cubic/row intersections
over ``genome.spacing.band``, and the gap is TEST-PLAN §c's — the one
:mod:`phene_type.evaluate.spacing_eval` scores and
``tools/measure_pair_gaps.py`` measured the references with.

The four numbers
----------------
For an ordered pair ``(L, R)`` with L's right side and R's left side:

``achieved(L, R)``
    ``min_y [ (s_L + d_L(y)) + (s_R + d_R(y)) ]`` over **every row both glyphs
    draw on**, where ``s`` is the sidebearing and ``d(y)`` the row's deficit
    from that side's ink extreme (``sidebearings.side_deficits``).  It is read
    twice and the smaller reading kept: over the band rows of the pair's grid
    (:func:`pair_grid`), and over the font's whole ink band
    (:func:`pair_clearance`, where ``d(y)`` turns negative on a row whose ink
    reaches past the extreme the sidebearing was measured from).  This is
    exactly the shaped pair gap: setting R's origin one advance to the right of
    L's puts the two ink extremes ``s_L + s_R`` apart, so the measured minimum
    ink distance is the expression above, to within the one font unit the
    integer ``hmtx`` rounding costs.

    Why the whole extent (2026-11-30): a cap whose widest ink is above the x
    band — ``T``'s bar, ``V W Y F 7`` — beside a glyph with an ascender
    (``h l b k i``) meets it on a row the band does not hold, where both are at
    their extremes.  The band alone saw only the ``h``'s shoulder: ``T|h``,
    ``T|l`` and ``T|i`` read residual 220 units on the neutral grotesque
    (renderer grotesque, seed 7), exactly ``T|o``'s, and were kerned −69,
    leaving the bar about 35 units from the ascender against a designed 104.
    Read over every row they read 0, and every reference design kerns them 0
    or within 0.009 em of it while kerning ``T|o`` −0.055 to −0.122 em
    ("Evidence for the whole extent", below).
``target(L, R) = s_L + s_R``
    What the spacing engine *designed*: each side's sidebearing is the
    distance at which that side, measured against a flat wall, holds
    ``genome.spacing.area`` of white.  Two flat sides meeting therefore sit at
    exactly the sum, and the target needs no table — it is read straight out of
    the spacing engine's own output.  (A per-class-pair *target table* fitted to
    the references was tried and rejected: see "Rejected alternatives".)
``residual(L, R) = achieved − target = min_y [ d_L(y) + d_R(y) ]``
    The excess the two profiles' extremes create by not lining up.  Zero for
    two flat sides by construction, and — measured on the shipped corpus —
    exactly zero for every one of the 560 ``flat|flat`` ordered pairs
    (max 0.0018 x-heights, i.e. one unit of ``hmtx`` rounding).  The
    whole-extent reading can dip below zero where a row outside the band sits
    closer than the target (on the five shipped builds, never by as much as
    the dead zone); a residual at or below the dead zone, negative included,
    earns no kern, so this model only ever tightens, which is the sign every
    kern pair of the v1 fit set's measure-only design carries.
``kern = −round(clamp(RESPONSE × residual))``, for residuals beyond the dead zone
    :data:`RESPONSE` is the fraction of the residual a kern removes,
    :data:`DEAD_ZONE` is the residual below which the pair is already right, and
    the clamp is ``genome.kerning.max × upm``.  Both constants are derived from
    ``refdata/`` below.

Deriving :data:`DEAD_ZONE` (0.0302 × x-height)
---------------------------------------------
The dead zone is the size of correction below which a kern cannot be justified
against the references the gate scores us on.  ``refdata/metrics/pair-gaps.md``
§3 measures, over 68 pairs of TEST-PLAN §c's running corpus and per TEST-PLAN
§0's calibration-pair rule (per-pair min of each clone↔third-face pair —
never the clone↔clone pair), the **kern-on** disagreement band:

====================  ========  ========  ========  ========
comparison            median    mean      p95       max
====================  ========  ========  ========  ========
band (kern on)        0.0302    0.0325    0.0712    0.0753
clone pair (control)  0.0112    0.0128    0.0375    0.0449
====================  ========  ========  ========  ========

The band **median, 0.0302 × x-height**, is the dead zone.  The units match
exactly: the residual *is* a pair-gap difference (achieved gap minus target
gap), and the band is the difference between two designs' pair gaps, so a
residual smaller than the band median is smaller than the amount by which the
two references the gate scores us against routinely disagree about that very
number.  Correcting it is unjustifiable in either direction.  The clone-pair
median (0.0112) was considered and rejected as the anchor: it measures how far
two fonts of *one* design drift on ink alone, which is a floor on measurement
error, not on design disagreement, and using it would roughly double the
emitted rule count.

ARCHITECTURE §9's wording is followed literally — the dead zone gates the
**residual**, not the kern that comes out of it.  At x-height 525 that is
15.9 font units of gap; the smallest kern that can therefore be emitted is
``RESPONSE`` × 15.9 ≈ 5 units (0.005 em), finer than the finest reference kern
on §c's probe list.  That asymmetry is
deliberate: the threshold decides *whether* a pair is mis-set, and the response
decides *how much* of it to take back.

Deriving :data:`RESPONSE` (0.276; first derived as 0.312)
---------------------------------------------------------
A kern does not close the whole residual — a pair whose profiles diverge by
0.3 x-heights is not set 0.3 x-heights tighter by any professional font.  The
fraction is measured, not chosen, and by the same method
``tools/calibrate_sidebearings.py`` uses for the class multipliers: run
*this* code on each reference font's own outlines and compare against that
font's own kern values.  For every ordered pair over ``a–z A–Z 0–9 . ,`` (4096
pairs per font) the in-band residual above is computed from the reference's own
profiles and sidebearings — each glyph's extremes taken over its **own frame's**
band and the pair read on the narrower frame's row grid, exactly as
:func:`side_deficit_table` and :func:`pair_grid` do here — its kern is read from
the font by shaping the pair with HarfBuzz kern-on and kern-off, and
``φ = −kern / residual`` is taken over the pairs that font kerns and whose
residual clears the dead zone.  It was first fitted on the v1 fit set --
the manifest's three drop-in faces, two of them measure-only and one spacing
design between them -- and combined per TEST-PLAN §0 over two designs, not
three: **0.3122**, the constant shipped until 2026-11-30 (0.312).  The
per-face readings are not published (``docs/BOUNDARIES.md`` §3).  Reproduce
with ``tools/calibrate_kerning.py --faces`` and the drop-in group's ids (the
tool groups faces into designs by their advances), with the residual read on
the in-band rows only, as it was then.

Re-run on the whole-extent residual (2026-11-30)
------------------------------------------------
The same derivation with the residual this module now reads (``achieved`` above),
over the same three faces, combines to 0.3203.

The constant today: the current fit set (0.276)
------------------------------------------------
Those three faces are the v1 fit set.  Since 2026-09-07 the selection rule
chooses four roles, one design each, and the constant was not re-derived when
the set changed.  ``tools/calibrate_kerning.py`` with no ``--faces`` reads that
set, on the residual this module reads:

========================== ============ =============== ============ =========
role                       kern pairs   residual > DZ   of those      median φ
                                                        kerned
========================== ============ =============== ============ =========
grotesque representative   609          1281            494           0.3080
humanist representative    1512         1423            703           0.2720
geometric representative   557          1297            520           0.2384
serif representative       1348         2206            1095          0.2854
========================== ============ =============== ============ =========

One design per role, so the combination is their mean: **0.2760** →
:data:`RESPONSE` = 0.276 (0.2684 on the in-band residual the module read
before).  The four designs spread from 0.238 to 0.308, wider than the v1 set's
8%: one constant is the mean of four spacing designs that do not kern alike,
and that is all it claims to be.

What it does to TEST-PLAN §c's kerned scores on the five shipped builds
(renderer grotesque, seed 7; mean / max deviation, 0.312 → 0.276):
demo-contrast 0.01067 / 0.04931 → 0.01041 / 0.03773, humanist 0.01658 /
0.06446 → 0.01595 / 0.05823, neutral-grotesque 0.01118 → 0.01138,
test-double-storey 0.01121 → 0.01146, test-single-storey 0.01065 → 0.01114,
those three's max unchanged at 0.07486; no failure and no collision on any.
The constant is the derived one, not the one that scores best on each build
(0.24 scores the humanist's mean better still, 0.312 the three grotesque
builds').  On the neutral grotesque the kerned ``T|o`` gap reads 0.4556
x-heights against the grotesque representative's 0.4553, and ``T|h``, which
earns no kern, 0.6236 against the three sans roles' 0.609 to 0.647.  The dead
zone does not move with the residual: it is a disagreement between two
designs' shaped pair gaps (below), and no part of it reads this module.

Why the dead zone is *not* re-derived from the same data
--------------------------------------------------------
The obvious alternative derivation — "the residual below which the references
decline to kern" — was measured, in the same run, and does not exist
(x-heights):

In every face of the v1 fit set the kerned and the quiet pairs overlap
completely: each leaves well over a thousand pairs whose residual clears the
dead zone unkerned, some above 0.59 x-heights, while kerning others whose
residual is near zero, and the whole-extent residual only widens the overlap.
No threshold on the residual separates them, so
the references' own kerning behaviour cannot fix a dead zone, and the shipped
one is therefore the kern-on disagreement band's median, 0.0302.  What
the overlap *does* say, recorded rather than tuned away, is that this model
emits far more rules than a professional does (1513 against at most 609 in
the v1 fit set): it
corrects every residual it can justify, where a designer corrects the pairs
that matter to them.

Sanity, on the shipped neutral genome — our applied kern (ems) against the
v1 fit set's open design, the one the manifest licenses for publication:

======  ========  =========
pair    ours      reference
======  ========  =========
A|V     −0.074    −0.068
V|A     −0.074    −0.068
L|V     −0.077    −0.068
P|A     −0.050    −0.074
A|Y     −0.085    −0.074
A|W     −0.060    −0.057
W|A     −0.060    −0.057
r|,     −0.060    −0.063
T|a     −0.073    −0.073
T|r     −0.072    −0.057
======  ========  =========

The engine lands in the references' direction on every probe pair and inside
their own spread on most; ``T|a`` sits exactly on this design's value.
All **25 of 25** measured probe pairs kern in the measured direction (the
floor is 23).  Where it overshoots it does so on cap-diagonal pairs the two
designs themselves disagree about by up to a factor of two.

The class step
--------------
Kerning every pair by its own residual would be *pair* kerning.  ARCHITECTURE
§9 asks for classes, which is also what keeps the GPOS table small: the 16
ordered class pairs each carry one value, and only the pairs that disagree with
their class by more than the dead zone are written out individually.

* ``class_residual(cA, cB)`` = the **median** residual over every ordered pair
  whose left glyph's right side is class ``cA`` and whose right glyph's left
  side is class ``cB``.  Median, not mean: one ``r|.``-shaped outlier must not
  drag a whole class, and the median of a sorted list is order-independent,
  which is half of :func:`plan`'s determinism.
* The class kern is that residual run through response, dead zone and cap.
* A pair is an **exception** when its own kern differs from its class kern by
  more than :meth:`KerningPolicy.exception_threshold` — the dead zone carried
  into kern units by ``RESPONSE``, because both sides of that comparison are
  kerns and the dead zone is a gap.  Exceptions are emitted as single-pair
  rules, including exceptions whose value is ``0``: a pair whose own residual
  is inside the dead zone must not inherit its class's kern, and writing the
  zero is how it opts out.  Everything else rides its class.

The clearance guard
-------------------
TEST-PLAN §c makes "no negative pair gap (collision) anywhere in the corpus" a
hard requirement, and a kern is the one thing in the pipeline that can create
one.  Until 2026-11-30 the residual was read inside the spacing band only, so
it could not see ink above or below it — cap arms, ascenders, descenders — and
a kern justified by a comfortable in-band gap could drive two out-of-band parts
of the outlines straight through each other (18 ordered pairs of the corpus
when the guard came in, ``F|Z P|Z Y|f E|W …``).  The residual now reads the
same whole ink band, so a pair's own kern removes at most ``RESPONSE`` of the
room it has there and cannot reach a collision; with the guard switched off
the five shipped builds (renderer grotesque, seed 7) would collide on no pair
the sidebearings did not already collide.

:func:`pair_clearance` measures the pair over the font's whole ink band —
identical algebra, wider rows, and deficits that go *negative* where a glyph
reaches past the extreme its sidebearing was measured from — and no kern is
allowed to exceed it (less :data:`CLEARANCE_MARGIN`, the three integer
roundings a shaper's value has been through).  The guard shrinks a model kern
rather than ever growing one, it is applied to inherited class kerns as well
as to the pair's own, and :meth:`KerningPlan.clearance_limited` says which
pairs it decided.  It is a safety clamp, not a model, and it stays: a class
kern is a median over other pairs, and a genome far from the shipped five can
still bring one to a pair with less room than the class.

The guard also CLOSES a collision the sidebearings leave (2026-10-22).  A pair
whose two outlines overlap with no kern at all -- an empty bracket pair, whose
open sides are both spaced negative, or a j whose descender hooks back under
the glyph before it -- gets the positive kern that opens it to
:data:`CLEARANCE_MARGIN`, within the genome cap.  Sidebearings belong to one
glyph and a collision to a pair, so the pair's kern is the one place it can be
mended without moving every other neighbour; a pair the cap cannot open is
left at the cap and the kerned §c report still names it.

The guard reads the least distance in two dimensions (2026-12-11).  Rule:
after kerning, every pair the plan reads (every ordered pair of spaced
glyphs sharing a band row) stands at least :data:`CLEARANCE_MARGIN` apart
by the least distance between the two inks, within the genome cap.  The row
reading cannot promise that on its own.  Its rows are 7.7 to 8.1 units apart
on the shipped builds (128 across the whole ink band), and an edge running
between two row centres is read where the nearer centre crosses it: on
``serif-slab`` (renderer ``serif``, seed 7) the bracket's top arm ends in a
horizontal edge at y 725.0, between the centres 723.9 and 732.0, and the
f's hook below it leans 5.4 units further right at the edge than at the
centre above, so the rows read f before bracketright -18.7 units of room
where it had -24.1, the guard opened the pair by +21, and the hook ran 3.1
units under the arm (5.3 units² of shared ink in the built font).  Ink that
meets the other glyph on a slant, nearer than the horizontal gap says, is
the same miss, and so is a thin end that falls between two rows altogether
(a figure one's flag over the v before it).

So, after the row guard, each pair is bounded from below by slabs: the
whole-extent grid's rows as bands, each glyph's furthest ink inside each
band read exactly from its cubics (a corner, a turn of x, or where the edge
crosses a band's boundary, :func:`_slab_reach`), and the pair's least
horizontal gap between bands within the margin of each other in height.
Two points nearer than the margin lie in such bands, so a pair whose bound
clears the margin at its kern clears it in two dimensions and is not read
further; on ``serif-slab`` 75 of its 9563 pairs are not cleared by the
bound at the planned kern.  For those the two outlines are sampled every
:data:`EDGE_STEP` units and the least integer kern, no less than the one the
plan applies, at which no two samples stand nearer than the margin is
written (:func:`_least_kern`), within the cap.  The guard only ever opens,
and a pair whose kern already holds the margin in two dimensions keeps it.
What it moved on the six shipped builds (own renderer, seed 7): ``serif-slab``
13 pairs (f before bracketright +21 → +27, v/w/y before one −48 → −20/−22/−20,
the brackets before a comma, semicolon, grave and j, # and + either way),
``humanist`` 16 (k v w x y before one −47 → −23 to −30, Y and the braceleft
before T, Y and seven by 1 to 5 units), ``demo-contrast`` 6 (the parenleft
before j −17 → +3, K V W X Y before seven by 1 to 6 units), and nothing on
``neutral-grotesque`` or the two test styles.

Determinism (TEST-PLAN §e)
--------------------------
Every iteration is over ``sorted(...)``; the only reduction is a median over a
sorted list; every emitted number is an integer produced by one half-away-from-
zero rounding of a value that is a closed-form rational function of the inputs.
:func:`plan` is a pure function of ``(outlines, frames, spacing, policies)``.

Rejected alternatives (recorded, with the measurement that killed each)
-----------------------------------------------------------------------
1. **Per-class-pair target gaps fitted to the references** (target = the
   reference designs' own kern-on min gap for that class pair).  Rejected: the
   within-class spread swamps the between-class signal.  On the shipped corpus
   ``A|V`` and ``P|A`` are the same class pair (``diagonal|diagonal``) with
   residuals 0.3199 and 0.3029 — indistinguishable — while our kern-off gaps
   miss the references' kerned gaps by 0.0012 and 0.1157 respectively.  No
   function of the class pair can want to kern one and not the other.
2. **Pair white *area* instead of minimum gap** (the natural extension of §9's
   sidebearing integral to a pair).  Rejected: it is degenerate.  Split the
   white at the wall where the two sidebearings meet and the pair's capped area
   is *identically* the sum of the two sides' target areas, for every pair, by
   construction — the residual is exactly zero everywhere and the model kerns
   nothing.  Un-splitting it requires a pair-level cap, which is a new free
   parameter with nothing in ``refdata/`` to pin it.
3. **No response factor** (kern = the whole residual, as a literal reading
   allows).  Rejected: it over-kerns by 2–3×.  ``A|V`` would take −0.168 em,
   clamped by the 0.12 em cap to −0.120 em against a measured reference −0.074
   em, and the cap — sized in §9 for the *strongest* reference class — would
   bind on ordinary pairs.

The band the model reads
------------------------
Both the residual and the gap it corrects are measured inside
``genome.spacing.band``, and ARCHITECTURE §9 scales that band to the glyph's
own frame span (:mod:`phene_type.spacing.sidebearings`, "The band follows the
glyph's frame").  This module follows it: :func:`side_deficit_table` takes each
glyph's ink extremes over its **own** frame's band — that is what its
sidebearing was solved against, so it is the only extreme the algebra
``gap = s_L + s_R + d_L + d_R`` may use — and samples the deficits on **both**
frames' row grids, so a pair can be read row-for-row at one y.
:func:`pair_grid` picks the narrower frame's grid: two cap-frame glyphs meet
over the cap band, anything involving an x-frame glyph meets over the x band,
which is the only band both are drawn across.  A single font-wide x-height band
would instead space and kern a glyph whose widest ink lies above it — ``T V W
Y`` and the digit ``7`` — from an unrepresentative slice of itself: inside such
a band a ``T`` *is* a flat stem, so ``T|a``, ``T|e``, ``T|o``, ``T|r``, ``A|T``
and ``L|T`` have residual ≈ 0 and earn no kern at all, while every reference
kerns ``Ta`` from the arm it can see.

The pair grid decides where the model looks for the *excess*; it does not
decide where the pair may meet.  Read on the x band, ``T|h`` sees the ``h``'s
shoulder, 220 units from the bar's end, and nothing of the row above the
x-height where the bar and the ascender stand at their extremes together.
That is why the achieved gap is the smaller of the band reading and the
whole-extent one: the band says how much the two profiles fail to line up,
and the whole extent caps that at what the pair actually has.

One effect is recorded rather than tuned away: a receding side gets a small
sidebearing *because* its recession counts toward the target area, and the
residual counts that recession a second time, which is why a larger dead zone
(fewer, bigger kerns) scores marginally better on §c — 0.0203 mean / 0.0925 max
at a dead zone of 0.10 against the shipped 0.0221 / 0.1077.  The shipped dead
zone is the derived one, not the one that scores best, and the derivation above
shows why no other one is available.

What binds is neither spacing nor kerning.  The §c kerned max gate stands at
0.1077 on ``a|y``, over the 0.100 gate, and it is a **shape** fact: our
``a``'s right side stays within 0.050 x-heights of its own extreme all the way
to the x-height line, where a reference's recedes 0.128 (that face's ``a``
right side has peak recession 0.467 against ours 0.259).  Every
``a|<diagonal>`` pair inherits it — ``a|v``, ``a|y``, ``a|w``, ``a|f`` and
``a|t`` all have residual exactly 0.050 — and no sidebearing or kern can add
space a tightening-only model is not allowed to add.  It is filed against the
``a`` description, not against §9.

The clearance guard (:func:`pair_clearance`) changes no model kern on the five
shipped builds (renderer grotesque, seed 7).  It decided ``f|T`` and ``f|7``
on the neutral grotesque until 2026-11-30 — the f's hook reaching over a cap
arm — and those now read residual 0 and earn nothing.  What
:meth:`KerningPlan.clearance_limited` still reports there is ``Y|Y``, where the
``diagonal|diagonal`` class kern (−17) would close the arms past the margin
and the pair's own residual, 0, already opts it out at 0; and on the humanist
(11 pairs) and demo-contrast (7) the collisions their sidebearings leave,
which the guard opens.

Evidence for the whole extent (2026-11-30)
------------------------------------------
What the references kern a cap before an ascender, against the same cap
before a round x-height letter, shaped kern-on against kern-off (ems;
``tools/calibrate_kerning.py``'s ``kern_of``).  The four roles are today's fit
set; the last row is the v1 fit set's open face (the measure-only faces'
readings are not published, ``docs/BOUNDARIES.md`` §3):

========================= ======== ======== ======== ======== ======== ========
font                      T|h l b  T|i      V|h      Y|l      W|b F|h  T|o T|a
========================= ======== ======== ======== ======== ======== ========
grotesque representative  0        0        0        0        0  0     −.078 −.073
humanist representative   −.009    −.003    −.003    −.003    −.005 −.009 −.122 −.114
geometric representative  0        0        0        0        0  0     −.098 −.098
serif representative      0        0        0        0        0  0     −.055 −.040
v1 open face              0        0        0        0        0  0     −.078 −.073
========================= ======== ======== ======== ======== ======== ========

(``T|h l b`` is ``T|h``, ``T|l``, ``T|b`` and ``T|k``, identical in every face.)
Ours on the neutral grotesque, in-band residual against this one: ``T|h``,
``T|l``, ``T|b``, ``T|k``, ``T|i`` −0.069 → 0; ``V|h`` −0.019 → 0; ``Y|l``
−0.031 → 0; ``W|b`` −0.016 → 0; ``F|h`` −0.019 → 0; ``T|o`` and ``T|a`` −0.069
both times.  The same pairs on humanist and demo-contrast go to 0 from −0.066
to −0.069 (``T|``) and −0.016 to −0.032 (the rest).
"""

from __future__ import annotations

import bisect
import math
import statistics
from dataclasses import dataclass, field
from typing import Mapping, Sequence

import numpy as np

from phene_type.model.description import Genome
from phene_type.model.frames import Frame, VERTICAL_FRAMES
from phene_type.render.base import PROFILE_ROWS, Contour
from phene_type.render.profiles import (
    _bezier, band_bounds, cubic_roots, row_extremes)
from phene_type.spacing.sidebearings import (
    SIDE_CLASSES,
    GlyphSpacing,
    SpacingPolicy,
    classify_side,
    profile_of,
    profile_of_side,
    side_deficits,
    side_features,
)

__all__ = [
    "CLEARANCE_MARGIN",
    "DEAD_ZONE",
    "FULL_EXTENT_ROWS",
    "KERN_MODEL",
    "RESPONSE",
    "KerningPlan",
    "KerningPolicy",
    "PairResidual",
    "SideDeficits",
    "class_pairs",
    "pair_clearance",
    "pair_residual",
    "plan",
    "side_deficit_table",
]

#: The only kerning model DESCRIPTION-SPEC §6 admits.
KERN_MODEL = "class-residual"

#: Residual, in x-heights, below which a pair is already correctly set and no
#: kern is emitted.  Derived in the module docstring from
#: ``refdata/metrics/pair-gaps.md`` §3 (kern-on band median, TEST-PLAN §0's
#: calibration pairs).
DEAD_ZONE = 0.0302

#: Fraction of a pair's residual that becomes a kern.  Derived in the module
#: docstring from the reference fonts' own outlines and their own kern values
#: (two-design combination, TEST-PLAN §0).
RESPONSE = 0.276

#: Rows sampled across the font's whole ink band for the clearance guard —
#: twice the band profile's, because the band is roughly twice as tall.
FULL_EXTENT_ROWS = 2 * PROFILE_ROWS

#: Font units the clearance guard keeps in hand.  The engine's clearance is a
#: real number; what a shaper actually applies has been through three
#: independent roundings — the advance, the ``hmtx`` left sidebearing and the
#: kern itself, at most half a unit each — so a guard that aimed at exactly
#: zero could still land one unit inside the ink.  1.5 rounded up.
CLEARANCE_MARGIN = 2.0

#: Font units between the points along an outline at which the guard reads
#: two inks' least distance in two dimensions (:func:`_least_kern`): a point
#: of the edge is never more than half of it from a sample.
EDGE_STEP = 0.25


def _round(value: float) -> int:
    """Half away from zero — :mod:`phene_type.build.otf`'s rounding, exactly."""
    return int(math.floor(value + 0.5) if value >= 0 else math.ceil(value - 0.5))


# ---------------------------------------------------------------------------
# policy
# ---------------------------------------------------------------------------

def _extreme_class(contours, frame: Frame, policy: SpacingPolicy,
                   vertical: str, side: str) -> str:
    """A side's class read from its ink extreme over its own spacing band."""
    profile = profile_of_side(contours, frame, policy, vertical, side)
    return classify_side(side_features(profile, side, frame.x_height))


@dataclass(frozen=True)
class KerningPolicy:
    """``genome.kerning`` as the engine reads it, plus the derived constants.

    ``dead_zone`` and ``response`` are engine constants rather than genome
    fields for the same reason the class multipliers are: DESCRIPTION-SPEC
    §6's ``kerning`` block admits exactly ``model`` and ``max``, and
    ARCHITECTURE §9 describes both as properties of the *model*.  They are
    constructor arguments only so the evaluation harness can sweep them and
    report what a different threshold would have scored.
    """

    model: str = KERN_MODEL
    maximum: float = 0.12
    dead_zone: float = DEAD_ZONE
    response: float = RESPONSE

    def __post_init__(self) -> None:
        if self.model != KERN_MODEL:
            raise ValueError(
                f"unknown kerning model {self.model!r}: DESCRIPTION-SPEC §6 "
                f"admits only {KERN_MODEL!r}")
        if self.maximum <= 0.0:
            raise ValueError("genome.kerning.max must be positive")
        if self.dead_zone < 0.0:
            raise ValueError("the kerning dead zone must not be negative")
        if not 0.0 < self.response <= 1.0:
            raise ValueError("the kerning response must lie in (0, 1]")

    @classmethod
    def from_genome(cls, genome: Genome, *, dead_zone: float | None = None,
                    response: float | None = None) -> "KerningPolicy":
        """Read ``genome.kerning``; ``None`` fields take §9's defaults."""
        block = genome.kerning or {}
        return cls(
            model=str(block.get("model", KERN_MODEL)),
            maximum=float(block.get("max", 0.12)),          # type: ignore[arg-type]
            dead_zone=DEAD_ZONE if dead_zone is None else float(dead_zone),
            response=RESPONSE if response is None else float(response),
        )

    def cap(self, upm: float) -> float:
        """``genome.kerning.max × upm``, in font units."""
        return self.maximum * float(upm)

    def dead_zone_units(self, x_height: float) -> float:
        """The dead zone in font units."""
        return self.dead_zone * float(x_height)

    def beyond_dead_zone(self, residual: float, x_height: float) -> bool:
        """Whether a residual (font units) is large enough to be corrected.

        One-sided: the model only tightens, so a residual at or below the dead
        zone -- including a negative one, where some row already sits closer
        than the target -- earns no kern.  Opening a collision is the
        clearance guard's business, not the model's.
        """
        return residual > self.dead_zone_units(x_height)

    def exception_threshold(self, x_height: float) -> float:
        """Dead band expressed in *kern* units rather than gap units.

        A class kern and a pair kern are both ``response`` × a gap, so the
        threshold that decides whether they disagree has to be scaled the same
        way; comparing two kerns against a raw gap threshold would be a unit
        error, and a loud one — it would let a class kern ride on a pair whose
        own residual is zero.
        """
        return self.response * self.dead_zone_units(x_height)

    def correction(self, residual: float, *, x_height: float, upm: float,
                   clearance: float | None = None) -> int:
        """One residual (font units) as an emitted kern (font units).

        Dead band, then response, then the genome cap, then the clearance
        guard, then one rounding.  Returns ``0`` inside the dead zone, and a
        value whose magnitude never exceeds the genome cap or the room the two
        outlines actually have.
        """
        if not self.beyond_dead_zone(residual, x_height):
            return 0
        raw = self.response * residual
        limit = self.cap(upm)
        if clearance is not None:
            limit = min(limit, max(clearance - CLEARANCE_MARGIN, 0.0))
        return -_round(min(raw, limit))


# ---------------------------------------------------------------------------
# geometry
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SideDeficits:
    """One glyph's per-row deficits on both sides, plus its sidebearings.

    ``left``/``right`` hold ``d(y) ≥ 0`` per band row, ``+inf`` where the row
    carries no ink — the encoding
    :func:`phene_type.spacing.sidebearings.side_deficits` returns.
    """

    name: str
    left: tuple[float, ...]
    right: tuple[float, ...]
    left_sidebearing: float
    right_sidebearing: float
    left_class: str
    right_class: str
    #: the glyph's ``frame.vertical`` — which band its own band spans
    vertical: str = "x"
    #: The same deficits sampled on **each** frame's row grid, keyed by frame
    #: kind, with the extremes still taken from this glyph's *own* band.  A
    #: pair is read on the grid of the narrower of the two frames (see
    #: :func:`pair_grid`), so both sides are always compared at the same y.
    #: ``left``/``right`` above are the glyph's own-frame entries, kept for
    #: the single-glyph reporting the plan does.
    grids: Mapping[str, tuple[tuple[float, ...], tuple[float, ...]]] = field(
        default_factory=dict, repr=False)
    #: The same deficits over the font's **whole** ink band rather than the
    #: spacing band, measured from the same (band) ink extremes — so a row
    #: where the glyph's ink reaches *past* the band extreme carries a negative
    #: deficit.  :func:`pair_clearance` reads them, for the residual's
    #: whole-extent reading and for the clearance guard.
    full_left: tuple[float, ...] = ()
    full_right: tuple[float, ...] = ()
    #: The same deficits per **slab** of the whole-extent grid (the band
    #: between two row boundaries, each row centre inside one) rather than at
    #: the row centre: the ink's furthest reach anywhere inside the slab, read
    #: exactly from the cubics.  A corner or a horizontal edge between two
    #: row centres is in its slab, so these bound the pair from below where
    #: the row readings can miss it; :func:`_clearance_bounds` reads them.
    slab_left: tuple[float, ...] = ()
    slab_right: tuple[float, ...] = ()
    #: the slabs' height, font units (one for the whole font)
    slab_height: float = 0.0


def _full_extent_bounds(outlines: Mapping[str, Sequence[Contour]],
                        names: Sequence[str]) -> tuple[float, ...]:
    """The font-wide grid's row boundaries: ``FULL_EXTENT_ROWS + 1`` values
    from the lowest to the highest control point of every glyph's ink."""
    lows: list[float] = []
    highs: list[float] = []
    for name in names:
        for contour in outlines[name]:
            for cubic in contour:
                for _, y in cubic:
                    lows.append(y)
                    highs.append(y)
    if not lows:
        return ()
    low, high = min(lows), max(highs)
    if high <= low:
        return ()
    step = (high - low) / FULL_EXTENT_ROWS
    return tuple(low + index * step for index in range(FULL_EXTENT_ROWS + 1))


def _full_extent_rows(outlines: Mapping[str, Sequence[Contour]],
                      names: Sequence[str]) -> tuple[float, ...]:
    """A font-wide row grid spanning every glyph's ink, sampled at row centres."""
    bounds = _full_extent_bounds(outlines, names)
    if not bounds:
        return ()
    step = (bounds[-1] - bounds[0]) / FULL_EXTENT_ROWS
    return tuple(bounds[0] + (index + 0.5) * step
                 for index in range(FULL_EXTENT_ROWS))


def _slab_reach(contours: Sequence[Contour], bounds: Sequence[float]
                ) -> tuple[list[float], list[float]]:
    """Per slab between consecutive ``bounds``, the ink's least and greatest x.

    Exact: the furthest point of a filled outline inside a horizontal slab
    lies on its edge, either on one of the slab's two boundary lines (read by
    :func:`row_extremes`) or inside the slab, where it is a segment's end or
    a point at which the segment's x turns (``dx/dt = 0``).  A point on a
    boundary counts for both slabs.  ``(+inf, -inf)`` marks a slab without
    ink.
    """
    count = len(bounds) - 1
    least = [math.inf] * count
    most = [-math.inf] * count

    def put(x: float, y: float) -> None:
        index = bisect.bisect_right(bounds, y) - 1
        for slab in (index - 1, index):
            if 0 <= slab < count and bounds[slab] <= y <= bounds[slab + 1]:
                if x < least[slab]:
                    least[slab] = x
                if x > most[slab]:
                    most[slab] = x

    for contour in contours:
        for (x0, y0), (x1, y1), (x2, y2), (x3, y3) in contour:
            put(x0, y0)
            put(x3, y3)
            # x'(t) / 3 = (A - 2B + C) t² + 2 (B - A) t + A
            a, b, c = x1 - x0, x2 - x1, x3 - x2
            for t in cubic_roots(0.0, a - 2.0 * b + c, 2.0 * (b - a), a):
                put(_bezier(x0, x1, x2, x3, t), _bezier(y0, y1, y2, y3, t))
    for y in bounds:
        row_left, row_right = row_extremes(contours, y)
        if math.isfinite(row_left):
            put(row_left, y)
            put(row_right, y)
    return least, most


def _edge_samples(contours: Sequence[Contour]) -> np.ndarray:
    """Points along every outline, no more than :data:`EDGE_STEP` apart
    (each segment's control polygon, an upper bound on its length, divided
    evenly), every segment's start among them."""
    cubics = np.asarray([segment for contour in contours for segment in contour],
                        dtype=float)
    if not len(cubics):
        return np.zeros((0, 2))
    polygon = np.linalg.norm(np.diff(cubics, axis=1), axis=2).sum(axis=1)
    counts = np.maximum(1, np.ceil(polygon / EDGE_STEP)).astype(int)
    owner = np.repeat(np.arange(len(cubics)), counts)
    first = np.repeat(np.cumsum(counts) - counts, counts)
    t = ((np.arange(counts.sum()) - first) / np.repeat(counts, counts))[:, None]
    u = 1.0 - t
    c = cubics[owner]
    return (u * u * u * c[:, 0] + 3.0 * u * u * t * c[:, 1]
            + 3.0 * u * t * t * c[:, 2] + t * t * t * c[:, 3])


def _least_kern(left: np.ndarray, right: np.ndarray, offset: float,
                applied: int) -> int:
    """The least integer kern, no less than ``applied``, at which the two
    inks stand at least :data:`CLEARANCE_MARGIN` apart in two dimensions.

    ``left`` and ``right`` are the two glyphs' :func:`_edge_samples` in their
    own coordinates, and ``offset`` places the right glyph where its kern-off
    origin puts it.  Two edge points ``dy`` apart in height come nearer than
    the margin exactly while the kern lies strictly inside
    ``x_l - x_r - offset ± sqrt(m² - dy²)``; the answer is the least integer
    from ``applied`` up that no such interval holds.  A pair that overlaps
    has edges that cross, so it is caught by the same intervals.  Only the
    points within the margin of each other in height, with the right one no
    more than the margin right of the left one at ``applied``, can hold an
    interval reaching past ``applied``, so only those are compared.
    """
    margin = CLEARANCE_MARGIN
    if not (len(left) and len(right)):
        return applied
    q = right + np.array([offset + applied, 0.0])
    p = left[left[:, 0] >= q[:, 0].min() - margin - EDGE_STEP]
    q = q[q[:, 0] <= left[:, 0].max() + margin + EDGE_STEP]
    if not (len(p) and len(q)):
        return applied
    q = q[np.lexsort((q[:, 0], q[:, 1]))]
    low = np.searchsorted(q[:, 1], p[:, 1] - margin, side="left")
    high = np.searchsorted(q[:, 1], p[:, 1] + margin, side="right")
    counts = high - low
    total = int(counts.sum())
    if not total:
        return applied
    pi = np.repeat(np.arange(len(p)), counts)
    qi = (np.arange(total) - np.repeat(np.cumsum(counts) - counts, counts)
          + np.repeat(low, counts))
    dy = q[qi, 1] - p[pi, 1]
    half = np.sqrt(np.maximum(margin * margin - dy * dy, 0.0))
    centre = p[pi, 0] - q[qi, 0]           # relative to ``applied``
    keep = centre + half > 0.0
    lows = centre[keep] - half[keep]
    highs = centre[keep] + half[keep]
    order = np.lexsort((highs, lows))
    kern = 0
    for start, end in zip(lows[order].tolist(), highs[order].tolist()):
        if start >= kern:
            break
        if end > kern:
            kern = math.ceil(end)
    return applied + kern


def _clearance_bounds(table: Mapping[str, "SideDeficits"],
                      names: Sequence[str]) -> np.ndarray:
    """A lower bound on every ordered pair's kern-off clearance in two
    dimensions, ``[left index, right index]`` over ``names``.

    The least horizontal gap between the left glyph's ink in one slab and
    the right glyph's in any slab no further away than the margin in height:
    two points nearer each other than the margin lie in such slabs, and
    stand at least that gap apart.  ``+inf`` where no such slabs both carry
    ink.
    """
    count = len(names)
    if not count or not table[names[0]].slab_right:
        return np.full((count, count), np.inf)
    height = table[names[0]].slab_height
    near = max(1, math.ceil(CLEARANCE_MARGIN / height)) if height > 0 else 1
    rights = np.array([table[name].slab_right for name in names])
    lefts = np.array([table[name].slab_left for name in names])
    reach = lefts.copy()
    for shift in range(1, near + 1):
        reach[:, shift:] = np.minimum(reach[:, shift:], lefts[:, :-shift])
        reach[:, :-shift] = np.minimum(reach[:, :-shift], lefts[:, shift:])
    least = np.min(rights[:, None, :] + reach[None, :, :], axis=2)
    sides = (np.array([table[name].right_sidebearing for name in names])[:, None]
             + np.array([table[name].left_sidebearing for name in names])[None, :])
    return sides + least


def _grid_rows(frame: Frame, policy: SpacingPolicy, vertical: str
               ) -> tuple[float, ...]:
    """Row-centre y values of one frame's spacing-band grid."""
    low, high = band_bounds(frame, policy.band_for(frame, vertical))
    step = (high - low) / PROFILE_ROWS
    return tuple(low + (index + 0.5) * step for index in range(PROFILE_ROWS))


def pair_grid(left: "SideDeficits", right: "SideDeficits") -> str:
    """Which frame's row grid an ordered pair is read on.

    The **narrower** of the two frames: two cap-frame glyphs meet over the cap
    band, and any pair involving an x-frame glyph meets over the x band, which
    is the only band both of them are drawn across.  A pair of lowercase
    letters therefore reads on the x band.
    """
    return "cap" if left.vertical == "cap" and right.vertical == "cap" else "x"


def side_deficit_table(outlines: Mapping[str, Sequence[Contour]],
                       frames: Mapping[str, Frame],
                       spacing: Mapping[str, GlyphSpacing],
                       policy: SpacingPolicy,
                       verticals: Mapping[str, str] | None = None,
                       ) -> dict[str, SideDeficits]:
    """Per-glyph deficits and sidebearings for every spaced glyph.

    Glyphs the spacing engine could not measure (no ink inside the band — the
    driver's recorded fallback path) are skipped: they have no profile to kern
    from, and a kern computed from a fallback sidebearing would be fiction.

    Three profiles are taken per glyph: its own frame's spacing band, which the
    sidebearings were solved on and which fixes the ink extremes every deficit
    is measured from; the *other* frame's band grid, so a mixed pair can be
    read row-for-row (the band is per frame, the comparison must still be at
    one y); and the font's whole ink band, which the residual's whole-extent
    reading and the clearance guard read.
    """
    usable = [name for name in sorted(spacing)
              if outlines.get(name) and frames.get(name) is not None]
    rows = _full_extent_rows(outlines, usable)
    bounds = _full_extent_bounds(outlines, usable)
    slab_height = (bounds[-1] - bounds[0]) / FULL_EXTENT_ROWS if bounds else 0.0

    table: dict[str, SideDeficits] = {}
    for name in usable:
        contours = tuple(outlines[name])
        measured = spacing[name]
        vertical = (measured.vertical if verticals is None
                    else verticals.get(name, measured.vertical))
        profile = profile_of(contours, frames[name], policy, vertical)
        try:
            extreme_left, left = side_deficits(profile, "left")
            extreme_right, right = side_deficits(profile, "right")
        except ValueError:                      # pragma: no cover - guarded above
            continue

        def _deficits(ys: Sequence[float], from_left: float = extreme_left,
                      from_right: float = extreme_right
                      ) -> tuple[tuple[float, ...], tuple[float, ...]]:
            out_left: list[float] = []
            out_right: list[float] = []
            for y in ys:
                row_left, row_right = row_extremes(contours, y)
                out_left.append(row_left - from_left
                                if math.isfinite(row_left) else math.inf)
                out_right.append(from_right - row_right
                                 if math.isfinite(row_right) else math.inf)
            return tuple(out_left), tuple(out_right)

        grids: dict[str, tuple[tuple[float, ...], tuple[float, ...]]] = {
            vertical: (tuple(left), tuple(right))}
        for other in VERTICAL_FRAMES:
            if other not in grids:
                grids[other] = _deficits(_grid_rows(frames[name], policy, other))
        # the clearance adds these to the SIDEBEARINGS, so they are measured
        # from the extreme each sidebearing was measured from -- the glyph's
        # own widest ink (`GlyphSpacing.ink_left` / `ink_right`), which a j's
        # hook or an f's puts outside the frame band the model reads
        full_left, full_right = _deficits(rows, measured.ink_left,
                                          measured.ink_right)
        least, most = _slab_reach(contours, bounds)
        slab_left = tuple(x - measured.ink_left if math.isfinite(x) else math.inf
                          for x in least)
        slab_right = tuple(measured.ink_right - x if math.isfinite(x) else math.inf
                           for x in most)
        table[name] = SideDeficits(
            name=name,
            left=tuple(left), right=tuple(right),
            left_sidebearing=measured.left, right_sidebearing=measured.right,
            # the side's class AS THIS MODEL READS IT: from its ink extreme,
            # which is what every deficit here is measured from.  The spacing
            # engine classifies a side on its BODY line since 2026-10-06, which
            # makes T's and L's arm sides `flat` (a stem inside the body zone);
            # the kerning model's flat|flat-sits-at-its-gap identity holds
            # only for a side whose extreme IS its flat run
            left_class=_extreme_class(contours, frames[name], policy, vertical, "left"),
            right_class=_extreme_class(contours, frames[name], policy, vertical, "right"),
            vertical=vertical, grids=grids,
            full_left=full_left, full_right=full_right,
            slab_left=slab_left, slab_right=slab_right,
            slab_height=slab_height,
        )
    return table


@dataclass(frozen=True)
class PairResidual:
    """One ordered pair's achieved gap, target gap and residual, in units.

    ``achieved`` is the pair's gap over every row both glyphs draw on: the
    smaller of the in-band reading and :func:`pair_clearance`, which
    ``clearance`` carries (``None`` when the two never share a whole-extent
    row, and then the in-band reading stands alone).
    """

    left: str
    right: str
    left_class: str
    right_class: str
    achieved: float
    target: float
    clearance: float | None = None

    @property
    def residual(self) -> float:
        return self.achieved - self.target

    def as_dict(self) -> dict:
        return {
            "left": self.left, "right": self.right,
            "class_pair": f"{self.left_class}|{self.right_class}",
            "achieved": round(self.achieved, 3),
            "target": round(self.target, 3),
            "residual": round(self.residual, 3),
        }


def _least(rows_l: Sequence[float], rows_r: Sequence[float]) -> float | None:
    """``min(d_L + d_R)`` over the rows where both sides carry ink."""
    best: float | None = None
    for deficit_l, deficit_r in zip(rows_l, rows_r):
        if not (math.isfinite(deficit_l) and math.isfinite(deficit_r)):
            continue
        total = deficit_l + deficit_r
        if best is None or total < best:
            best = total
    return best


def pair_residual(left: SideDeficits, right: SideDeficits
                  ) -> PairResidual | None:
    """§9's achieved/target/residual for one ordered pair.

    The achieved gap is the smaller of the in-band one and the pair's
    :func:`pair_clearance` over every row both glyphs draw on: a ``T``'s bar
    and an ``h``'s ascender meet above the x band, and a kern justified by the
    ``h``'s shoulder inside it would close that meeting (module docstring,
    "The four numbers").

    ``None`` when the two sides share no band row carrying ink on both — there
    is no overlap band, so there is no gap to correct.
    """
    target = left.right_sidebearing + right.left_sidebearing
    grid = pair_grid(left, right)
    best = _least(left.grids.get(grid, (left.left, left.right))[1],
                  right.grids.get(grid, (right.left, right.right))[0])
    if best is None:
        return None
    clearance = pair_clearance(left, right)
    achieved = target + best
    if clearance is not None:
        achieved = min(achieved, clearance)
    return PairResidual(
        left=left.name, right=right.name,
        left_class=left.right_class, right_class=right.left_class,
        achieved=achieved, target=target, clearance=clearance,
    )


def pair_clearance(left: SideDeficits, right: SideDeficits) -> float | None:
    """The pair's kern-off gap over the **whole** ink band, in font units.

    Identical algebra to :func:`pair_residual` — ``s_L + s_R + min(d_L + d_R)``
    — but over every row either glyph draws on, and with deficits that may be
    *negative* where a glyph's ink reaches past the extreme its sidebearing was
    measured from (a cap arm above the x-height band).  The result is the room
    the two outlines really have; a kern larger than it would overlap them.
    ``None`` when the two never share a row.
    """
    best = _least(left.full_right, right.full_left)
    if best is None:
        return None
    return left.right_sidebearing + right.left_sidebearing + best


def class_pairs() -> tuple[tuple[str, str], ...]:
    """The 16 ordered class pairs, in a fixed order."""
    return tuple((a, b) for a in SIDE_CLASSES for b in SIDE_CLASSES)


# ---------------------------------------------------------------------------
# the plan
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class KerningPlan:
    """Everything the ``.fea`` writer and the evaluation need.

    ``left_classes`` maps a side class to the glyphs that carry it on their
    **left** side (they stand second in a pair); ``right_classes`` likewise for
    right sides.  ``class_kerns`` is keyed ``(right class of the left glyph,
    left class of the right glyph)`` — the order a pair is read in.
    """

    upm: int
    x_height: float
    policy: KerningPolicy
    left_classes: Mapping[str, tuple[str, ...]]
    right_classes: Mapping[str, tuple[str, ...]]
    class_kerns: Mapping[tuple[str, str], int]
    class_residuals: Mapping[tuple[str, str], float]
    class_counts: Mapping[tuple[str, str], int]
    pair_kerns: Mapping[tuple[str, str], int]
    residuals: Mapping[tuple[str, str], PairResidual] = field(repr=False,
                                                              default=None)  # type: ignore[assignment]
    clearances: Mapping[tuple[str, str], float] = field(repr=False,
                                                        default_factory=dict)

    def __post_init__(self) -> None:
        # reverse lookups, so kern() is O(1) over the 4k pairs the evaluation
        # asks about; derived, never an independent source of truth
        object.__setattr__(self, "_left_of", {
            glyph: name for name, members in sorted(self.left_classes.items())
            for glyph in members})
        object.__setattr__(self, "_right_of", {
            glyph: name for name, members in sorted(self.right_classes.items())
            for glyph in members})

    # -- queries ---------------------------------------------------------
    def side_class(self, glyph: str, side: str) -> str | None:
        table = self._left_of if side == "left" else self._right_of  # type: ignore[attr-defined]
        return table.get(glyph)

    def kern(self, left: str, right: str) -> int:
        """The kern a shaper will apply to this ordered pair, in font units."""
        pair = self.pair_kerns.get((left, right))
        if pair is not None:
            return pair
        left_class = self.side_class(left, "right")
        right_class = self.side_class(right, "left")
        if left_class is None or right_class is None:
            return 0
        return self.class_kerns.get((left_class, right_class), 0)

    def clearance_limited(self, left: str, right: str) -> bool:
        """Whether the guard, rather than the model, decided this pair's kern.

        True when either the pair's own uncapped correction *or* the class kern
        it would otherwise inherit is larger than the room the two outlines
        have: in both cases the emitted value is the guard's, not the model's.
        """
        room = self.clearances.get((left, right))
        if room is None:
            return False
        if room < CLEARANCE_MARGIN:
            return True                    # the guard opened a collision
        available = max(room - CLEARANCE_MARGIN, 0.0)
        entry = self.residuals.get((left, right)) if self.residuals else None
        if entry is not None:
            if abs(self.policy.response * entry.residual) > available:
                return True
            left_class = self.side_class(left, "right")
            right_class = self.side_class(right, "left")
            inherited = self.class_kerns.get((left_class, right_class), 0)
            if abs(inherited) > available:
                return True
        return False

    @property
    def cap_units(self) -> int:
        return _round(self.policy.cap(self.upm))

    @property
    def values(self) -> tuple[int, ...]:
        """Every distinct kern value the plan can apply."""
        return tuple(sorted(set(self.class_kerns.values())
                            | set(self.pair_kerns.values())))

    def over_cap(self) -> tuple[str, ...]:
        """Rules whose magnitude exceeds the genome cap — always empty."""
        cap = self.cap_units
        out = [f"@{a}|@{b}={v}" for (a, b), v in sorted(self.class_kerns.items())
               if abs(v) > cap]
        out += [f"{a}|{b}={v}" for (a, b), v in sorted(self.pair_kerns.items())
                if abs(v) > cap]
        return tuple(out)

    def as_dict(self) -> dict:
        return {
            "model": self.policy.model,
            "upm": self.upm,
            "x_height": self.x_height,
            "max_em": self.policy.maximum,
            "cap_units": self.cap_units,
            "dead_zone_xheights": self.policy.dead_zone,
            "dead_zone_units": round(
                self.policy.dead_zone_units(self.x_height), 3),
            "response": self.policy.response,
            "left_classes": {name: list(members)
                             for name, members in sorted(self.left_classes.items())},
            "right_classes": {name: list(members)
                              for name, members in sorted(self.right_classes.items())},
            "class_kerns": {f"{a}|{b}": value for (a, b), value
                            in sorted(self.class_kerns.items())},
            "class_residuals": {f"{a}|{b}": round(value, 3) for (a, b), value
                                in sorted(self.class_residuals.items())},
            "class_counts": {f"{a}|{b}": value for (a, b), value
                             in sorted(self.class_counts.items())},
            "pair_kerns": {f"{a}|{b}": value for (a, b), value
                           in sorted(self.pair_kerns.items())},
            "n_class_rules": sum(1 for v in self.class_kerns.values() if v),
            "n_pair_rules": len(self.pair_kerns),
        }


def plan(outlines: Mapping[str, Sequence[Contour]],
         frames: Mapping[str, Frame],
         spacing: Mapping[str, GlyphSpacing], *,
         upm: int, x_height: float,
         policy: KerningPolicy,
         spacing_policy: SpacingPolicy,
         verticals: Mapping[str, str] | None = None) -> KerningPlan:
    """Build the class-residual kerning plan (ARCHITECTURE §9).

    Pure and deterministic: the result depends only on the arguments, and every
    traversal is over sorted names.
    """
    table = side_deficit_table(outlines, frames, spacing, spacing_policy,
                               verticals)
    names = sorted(table)

    left_classes: dict[str, list[str]] = {name: [] for name in SIDE_CLASSES}
    right_classes: dict[str, list[str]] = {name: [] for name in SIDE_CLASSES}
    for name in names:
        left_classes[table[name].left_class].append(name)
        right_classes[table[name].right_class].append(name)

    residuals: dict[tuple[str, str], PairResidual] = {}
    clearances: dict[tuple[str, str], float] = {}
    grouped: dict[tuple[str, str], list[float]] = {
        key: [] for key in class_pairs()}
    for left in names:
        for right in names:
            entry = pair_residual(table[left], table[right])
            if entry is None:
                continue
            residuals[(left, right)] = entry
            grouped[(entry.left_class, entry.right_class)].append(entry.residual)
            if entry.clearance is not None:
                clearances[(left, right)] = entry.clearance

    class_residuals: dict[tuple[str, str], float] = {}
    class_kerns: dict[tuple[str, str], int] = {}
    class_counts: dict[tuple[str, str], int] = {}
    for key in class_pairs():
        values = sorted(grouped[key])
        class_counts[key] = len(values)
        if not values:
            continue
        median = statistics.median(values)
        class_residuals[key] = median
        value = policy.correction(median, x_height=x_height, upm=upm)
        if value:
            class_kerns[key] = value

    threshold = policy.exception_threshold(x_height)
    pair_kerns: dict[tuple[str, str], int] = {}
    for key in sorted(residuals):
        entry = residuals[key]
        own = policy.correction(entry.residual, x_height=x_height, upm=upm,
                                clearance=clearances.get(key))
        inherited = class_kerns.get((entry.left_class, entry.right_class), 0)
        if inherited and clearances.get(key) is not None:
            # the class value must not be allowed to overlap this pair either
            room = max(clearances[key] - CLEARANCE_MARGIN, 0.0)
            if abs(inherited) > room:
                inherited_safe = -_round(math.copysign(
                    min(abs(inherited), room), inherited))
                if inherited_safe != inherited:
                    pair_kerns[key] = min(own, inherited_safe, key=abs)
                    continue
        if abs(own - inherited) > threshold:
            pair_kerns[key] = own

    # the guard closes what the sidebearings collide, as well as preventing
    # what a kern would (module docstring, "The clearance guard")
    #
    # The room is read in two dimensions wherever the slab bound cannot show
    # the kerned pair clear (module docstring, "The clearance guard"): a
    # corner or an edge between two of the row centres is read where it is.
    cap = _round(policy.cap(upm))
    bounds = _clearance_bounds(table, names)
    index = {name: number for number, name in enumerate(names)}
    samples: dict[str, np.ndarray] = {}
    for key in sorted(clearances):
        entry = residuals[key]
        applied = pair_kerns.get(key, class_kerns.get(
            (entry.left_class, entry.right_class), 0))
        if clearances[key] + applied < CLEARANCE_MARGIN:
            pair_kerns[key] = min(cap, math.ceil(CLEARANCE_MARGIN - clearances[key]))
            applied = pair_kerns[key]
        if bounds[index[key[0]], index[key[1]]] + applied >= CLEARANCE_MARGIN:
            continue
        for name in key:
            if name not in samples:
                samples[name] = _edge_samples(tuple(outlines[name]))
        left, right = table[key[0]], table[key[1]]
        offset = (spacing[key[0]].ink_right + left.right_sidebearing
                  + right.left_sidebearing - spacing[key[1]].ink_left)
        needed = _least_kern(samples[key[0]], samples[key[1]], offset, applied)
        if needed > applied:
            # recorded as the room that kern leaves exactly the margin of
            clearances[key] = min(clearances[key], CLEARANCE_MARGIN - needed)
            pair_kerns[key] = min(cap, needed)

    return KerningPlan(
        upm=int(upm), x_height=float(x_height), policy=policy,
        left_classes={name: tuple(members)
                      for name, members in sorted(left_classes.items())
                      if members},
        right_classes={name: tuple(members)
                       for name, members in sorted(right_classes.items())
                       if members},
        class_kerns=dict(sorted(class_kerns.items())),
        class_residuals=dict(sorted(class_residuals.items())),
        class_counts=dict(sorted(class_counts.items())),
        pair_kerns=dict(sorted(pair_kerns.items())),
        residuals=residuals,
        clearances=clearances,
    )
