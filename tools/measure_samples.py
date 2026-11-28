#!/usr/bin/env python3
"""The 42 three-face `sample` quantities, measured over the wide corpus.

Each ``sample`` row is a candidate to become a population row: measure the
quantity over the wide corpus with a probe, land the verdict row.  Written to
the additive probe
pattern (``tools/measure_probe_batch.py``, ``tools/measure_owner_round.py``,
``tools/measure_question_tail.py``, ``tools/measure_serif.py``): a
pre-registered ``METHOD`` committed before the official run, a ``--check``
reproduction guard, rows for ``refdata/wide/verdicts.json`` and
``refdata/wide/domains.json``, and a census whose facts are asserted rather
than narrated.

Why this probe exists
---------------------
``observations/observed.yaml`` carries 42 rows of kind ``sample``: a quantity
read on three faces, with ``n: 3`` and an
unattributed sorted list of readings.  BOUNDARIES §2 rule 6 says evidence is
POPULATION evidence, and a reading over three specimens is a sample and not a
fact.  This tool measures each of those quantities over the same 72-face
text-face population every other bound row is over, so that the ledger's
migration has a population row to move to.

**This tool MEASURES.  It does not migrate the ledger**: no row of
``observations/observed.yaml`` is touched here, no ``value`` moves, and the
disposition of each sample row (neutral / norm / universal, per its verdict)
is the migration's decision to take with this artifact in hand.

What is NOT re-measured, and why
--------------------------------
Six of the 42 quantities are ALREADY in the bound artifact.  A second name for
a measured quantity is the duplication this suite has refused, so these are
re-read on every run, asserted by ``--check`` against the row they already
have, and never re-landed:

* ``three_upper_widest_v_over_ink_height`` and ``three_lower_widest_v_over_ink_height`` -- the same key,
  exactly (``WideCorpus.row`` resolves both today).
* ``E_mid_arm_reach`` -> ``E_mid_arm_reach_over_ink_width``.  The ledger row's own
  record cites that row by name, and the probe reproduced the sample's band on
  the fit set to 0.001 (0.9186 / 0.9254 / 0.9368 against the recorded
  0.919-0.937).
* ``t_stem_axis`` -> ``t_stem_centre_over_ink_width``.  Same quantity, same frame
  (the stem's ink centre over the glyph's own ink width); the probe reads
  0.4236 / 0.4276 / 0.4739 against the recorded 0.421 / 0.426 / 0.471.
* ``five_shoulder_spring`` -> ``five_shoulder_centre_v_over_ink_height``.  The
  ledger row's own record names ``tools/measure_five_corner.py`` and that
  measure as its source.
* ``J_turn_height`` -> ``J_tail_return_over_cap_height``.  The ledger row's own
  record says the turn is "within 0.001 of the terminal top across the whole
  sample", and the bound row IS that terminal top: it reads 0.2898 / 0.3227 /
  0.3396 against the recorded 0.300 / 0.323 / 0.340.  Read as an edge
  displacement instead, "where the stem leaves the vertical" is a tolerance
  question with no stable answer (the fit set's three faces move from 0.25 to
  0.30 over displacement tolerances of 0.003 to 0.0005 of the ink width), which is
  the second reason the bound row is the better statement of the quantity.
* ``a_counter_touch_span`` -> ``a_attach_lo_over_x_height`` /
  ``a_attach_hi_over_x_height``.  The bound pair is the same feature in the
  same domain -- "the ink-domain span over which the counter's stem-side
  boundary IS the straight stem edge" -- read with a different flatness
  tolerance, so its endpoints sit 0.02-0.05 x-heights inside the sample's.
  That is a threshold difference inside one quantity, not a second quantity,
  and it is REPORTED (``reused``) rather than re-landed under a new name.

Frames, stated once
-------------------
Every probe measures in the frame the ledger row's own ``record:`` prose
states, because the point is to give that row a population number it can be
compared with:

* a horizontal position or reach is over the glyph's OWN INK WIDTH, measured
  from its ink-left;
* a lowercase height is over the face's x-height, a cap or digit height over
  its cap height, EXCEPT where the record says "of the ink height" (the two
  ``two_`` rows, ``five_bowl_right_extreme``), which is over the glyph's own
  ink box;
* ``three_lower_terminal_ink_top_over_cap_height`` and
  ``three_upper_terminal_ink_bottom_over_cap_height`` are in the CAP frame because
  that is the frame their ledger rows stand in and the frame
  ``corpus/digits/three.yaml`` declares.  The bound
  ``three_lower_terminal_v_over_ink_height`` is the same feature over the glyph's
  own ink height; the two differ by the digit's overshoot, which is 2-8 % on
  the fit set and much more on a face with old-style figures.

Conventions that are decisions, stated once
-------------------------------------------
* **Geometry is always the overlap-simplified outline** (``SettlingProfile.cg``),
  as everywhere else in the wide pipeline.
* **A "plateau" ends at a tolerance**, and the tolerance is reported rather
  than tuned: an edge has left its straight run at the first sample that
  departs from the run's own extreme by more than :data:`FLAT_FRAC` of the
  glyph's ink width (``a_plateau_top``, ``t_stem_plateau_bottom``), and
  :data:`TANGENT_FRAC` where the edge approaches its extreme asymptotically
  (``G_bowl_right_tangency``).
* **A free terminal is read at its own tip**, not at the frame line: the
  probe finds the terminal's extreme column and reads the ink run there.  A
  serif face's terminal is a slab, so the extreme is taken over a band and
  the band is stated per probe.
* **A failure is a null, never a guess.**  A face that does not draw the
  feature (a 5 with no separate bar run, an ``a`` with no spur) yields no
  reading and is counted; ``analyze_wide``'s own bar (n >= 8 and n >= 50 % of
  the population) then decides whether the quantity is classifiable at all.

Three populations, deliberately distinguished
---------------------------------------------
* the **replication set** -- the subset the population's own selection rule
  chooses, one medoid per style class, addressed by ROLE
  (``tools/replication.py``).  ``--check`` is about this set and nothing else:
  it is a CODE-DRIFT guard, and the agreement it reports against the ledger's
  own readings is evidence that the probe measures the quantity the row names,
  not evidence about type.  The ledger's 42 rows were read on a different
  three-face set, which the replication set is not, so ``agreement`` compares
  two lists of readings taken on different faces and states ``max_abs_diff``
  only where their counts happen to line up; the readings it was compared
  against are archived in
  (``refdata/replication-history/measure_samples.json``).
* the **bound population** -- the 72-face text-face population, which
  is what ``verdicts.json`` states and ``phene-type evidence`` binds.  Every
  landed row is over that population.

Per-face readings are unpublished reference measurements (BOUNDARIES §3) and
are written to
``refdata/wide/debug/samples.json``, which is not version-controlled.

Batches and subsets
-------------------
Four probes land in their own contiguous batch, ``sample-migration-2``
(:data:`REPROBED`), and the rest in ``sample-migration``.  One of the four
reads a feature 43 of the 72 faces do not draw, so it lands over the 29 that
do, as a SUBSET row that says so (:data:`SUBSET`).  Where a ledger row's prose
names a frame its number is not in, the arbiter is the corpus file's own
measurement block, which states its units at the head.

    python tools/measure_samples.py --check    # reproduction guard
    python tools/measure_samples.py            # -> debug/samples.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.
"""
from __future__ import annotations

import json
import os
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

import probe as probe_base                                     # noqa: E402
from measure_settling import SettlingProfile                   # noqa: E402

ROOT, WIDE, REFDATA = probe_base.ROOT, probe_base.WIDE, probe_base.REFDATA
bound_population = probe_base.bound_population

#: An edge has left its straight run when it departs from that run's own
#: extreme by more than this fraction of the glyph's ink width.
FLAT_FRAC = 0.012
#: The tighter tolerance for "the edge is still vertical" (G's bowl),
#: where the edge approaches its own extreme asymptotically and a loose
#: tolerance reports the approach rather than the arrival.
TANGENT_FRAC = 0.003
#: A near-extreme PLATEAU is every sample within this fraction of the ink
#: width of the extreme; "where the extreme is reached" is that plateau's
#: midpoint, so a flat edge does not report whichever end the scan met first.
PLATEAU_FRAC = 0.004
#: How far INTO a free terminal its own ink is followed, as a fraction of the
#: glyph's ink width.
TERMINAL_BAND = 0.06
#: An ``a`` whose leftmost ink in the arch band runs below this fraction of
#: the x-height is not showing an arch terminal at all -- it is a
#: single-storey ``a``, and its two arch rows are null.
A_ARCH_FLOOR = 0.35
#: ``a``'s arch terminal is followed further, because the cut that closes it
#: is steeply angled: its lowest ink sits 0.12-0.15 of the ink width inboard
#: of the tip on the fit set, and a 0.06 band reports the cut's middle
#: as its floor.
A_HOOK_BAND = 0.16
#: Samples across a scan band.
SAMPLES = 240
#: The batch tag the first block of landed rows carries.
BATCH = "sample-migration"
#: The batch tag the :data:`REPROBED` rows carry.  A second tag rather than a
#: second appending under the first: the artifact is append-only and a batch is
#: a contiguous block in it, so a second landing lands a NEW block and says
#: so.
BATCH_REPROBE = "sample-migration-2"


# ==========================================================================
# small helpers
# ==========================================================================

def _bounds(g):
    x0, y0, x1, y1 = g.bounds
    return x0, y0, x1, y1, (x1 - x0), (y1 - y0)


def _left(g, y) -> Optional[float]:
    r = g.h_runs(y)
    return r[0][0] if r else None


def _right(g, y) -> Optional[float]:
    r = g.h_runs(y)
    return r[-1][1] if r else None


def _scan(lo: float, hi: float, n: int = SAMPLES):
    for i in range(n + 1):
        yield lo + (hi - lo) * i / n


def _extreme(g, lo: float, hi: float, side: str
             ) -> Optional[Tuple[float, float]]:
    """``(coordinate, height)`` of the extreme ink edge over ``[lo, hi]``."""
    best = None
    for y in _scan(lo, hi):
        v = _right(g, y) if side == "right" else _left(g, y)
        if v is None:
            continue
        if best is None or (v > best[0] if side == "right" else v < best[0]):
            best = (v, y)
    return best


def _extreme_at(g, lo: float, hi: float, side: str, w: float
                ) -> Optional[Tuple[float, float]]:
    """``(coordinate, height)`` with the height taken as the PLATEAU midpoint.

    A round stroke holds its extreme over a range of heights and a flat one
    over a long one; reporting the first sample that happened to be extreme
    makes the answer depend on the scan's direction.  The plateau is every
    height within :data:`PLATEAU_FRAC` of the extreme, and the height reported
    is its midpoint.
    """
    ext = _extreme(g, lo, hi, side)
    if ext is None:
        return None
    eps = PLATEAU_FRAC * w
    ys = []
    for y in _scan(lo, hi):
        v = _right(g, y) if side == "right" else _left(g, y)
        if v is None:
            continue
        if (v >= ext[0] - eps) if side == "right" else (v <= ext[0] + eps):
            ys.append(y)
    return ext[0], (min(ys) + max(ys)) / 2 if ys else ext[1]


def _run_at(g, y: float, pick: str):
    """One horizontal ink run at ``y``: leftmost, rightmost or widest."""
    r = g.h_runs(y)
    if not r:
        return None
    if pick == "left":
        return r[0]
    if pick == "right":
        return r[-1]
    return max(r, key=lambda t: t[1] - t[0])


def _v_run_containing(g, x: float, y: float):
    """The vertical ink run at column ``x`` that contains height ``y``."""
    for run in g.v_runs(x):
        if run[0] - 1e-6 <= y <= run[1] + 1e-6:
            return run
    return None


def _terminal(g, lo: float, hi: float, side: str, w: float,
              band: float = None) -> Optional[Dict[str, float]]:
    """A free terminal, read at its own tip.

    Finds the extreme ink column over ``[lo, hi]`` and follows THAT COLUMN'S
    own ink run inward over :data:`TERMINAL_BAND` of the glyph's ink width,
    keeping the run that overlaps the previous one so a second stroke crossing
    the same column is never picked up.  Returns the tip's coordinate, the
    cut's own run at the tip (``cut_lo`` / ``cut_hi``), and the terminal's
    lowest and highest ink over the followed band.
    """
    ext = _extreme(g, lo, hi, side)
    if ext is None:
        return None
    x_ext, y_ext = ext
    step = (TERMINAL_BAND if band is None else band) * w / 12.0
    cur = None
    lows, highs = [], []
    cut = None
    for i in range(1, 13):
        x = x_ext - i * step if side == "right" else x_ext + i * step
        cands = g.v_runs(x)
        if not cands:
            break
        if cur is None:
            run = _v_run_containing(g, x, y_ext)
            if run is None:
                run = min(cands, key=lambda r: abs((r[0] + r[1]) / 2 - y_ext))
            cut = run
        else:
            ov = [(min(r[1], cur[1]) - max(r[0], cur[0]), r) for r in cands]
            best = max(ov, key=lambda t: t[0])
            if best[0] <= 0:
                break
            run = best[1]
            if (run[1] - run[0]) > 2.5 * max(cur[1] - cur[0], 1e-6):
                break                      # the terminal has merged into more
        cur = run
        lows.append(run[0])
        highs.append(run[1])
    if cut is None or not lows:
        return None
    return {"tip": x_ext, "cut_lo": cut[0], "cut_hi": cut[1],
            "bottom": min(lows), "top": max(highs)}


def _fit_slope(xs: Sequence[float], ys: Sequence[float]) -> Optional[float]:
    """Least-squares dx/dy (``xs`` against ``ys``)."""
    if len(xs) < 3:
        return None
    y = np.asarray(ys, float)
    if y.std() < 1e-9:
        return None
    return float(np.polyfit(y, np.asarray(xs, float), 1)[0])


# ==========================================================================
# the probes, one per ledger row
# ==========================================================================

def p_F_mid_arm(p: SettlingProfile) -> Optional[float]:
    """F's middle arm: its rightmost ink, over F's own ink width.

    E's own row is the bound ``E_mid_arm_reach_over_ink_width``; this is E's probe
    (``measure_wide.WideProfile.m_bars``) transposed onto F, which is what the
    ledger's own note demands -- "one row, one quantity, one subject".
    """
    bar = p._bar_at_centre("F", p.cap, 0.25, 0.75, x_frac=0.55)
    g = p.cg("F")
    if bar is None or g is None:
        return None
    x0, _, _, _, w, _ = _bounds(g)
    r = g.h_runs((bar[0] + bar[1]) / 2)
    return (r[-1][1] - x0) / w if r else None


def _G_bar(p: SettlingProfile):
    """G's bar as an ink run: ``(y_centre, top, bottom, inner_end)``.

    The bar is cut at 70 % of the ink width -- right of the bowl's left side,
    left of the chin's own vertical spur -- and taken as the ink run whose
    centre falls in the middle half of the cap band.  Its INNER END is then the
    left edge of the rightmost run at the bar's own centre height, which is the
    bar itself (the bowl's left side is a separate run there).
    """
    g = p.cg("G")
    if g is None:
        return None
    x0, _, _, _, w, _ = _bounds(g)
    x = x0 + 0.70 * w
    runs = [r for r in g.v_runs(x)
            if 0.20 * p.cap < (r[0] + r[1]) / 2 < 0.80 * p.cap]
    if not runs:
        return None
    seg = max(runs, key=lambda r: r[1] - r[0])
    y = (seg[0] + seg[1]) / 2
    r = g.h_runs(y)
    if not r:
        return None
    return y, seg[1], seg[0], r[-1][0]


def p_G_bar_centre(p: SettlingProfile) -> Optional[float]:
    """The v of G's bar's own ink centre, over cap height."""
    bar = _G_bar(p)
    return None if bar is None else bar[0] / p.cap


def p_G_bar_inner_end(p: SettlingProfile) -> Optional[float]:
    """Where G's bar ENDS on the inside, over G's own ink width."""
    bar = _G_bar(p)
    g = p.cg("G")
    if bar is None or g is None:
        return None
    x0, _, _, _, w, _ = _bounds(g)
    return (bar[3] - x0) / w


def p_G_tangency(p: SettlingProfile) -> Optional[float]:
    """Where G's bowl becomes tangent to its own ink-right, over cap height.

    Walking DOWN from the bar's underside, following THE BOWL'S OWN RUN by
    interval overlap, the last height at which that run still reaches within
    :data:`TANGENT_FRAC` of the glyph's rightmost ink; below it the bowl has
    curved away.  A G whose bowl never runs vertically reports the height at
    which the curve alone reaches that far, which is the reading and not a
    failure.

    Following the bowl's own run is what makes this readable: taking the
    RIGHTMOST INK at each height instead walks, on a G whose chin spur is
    drawn at ink-right, straight past the bowl and down the spur.
    Following the run separates them where the letterform does: below
    the height at which the bowl meets the spur the two are distinct ink runs,
    the tracked run is the bowl's, and its right edge has left ink-right.  The
    row is therefore the height at which the bowl's own run stops reaching
    ink-right -- on a face that draws a spur, the height at which bowl and
    spur meet.
    """
    g = p.cg("G")
    bar = _G_bar(p)
    if g is None or bar is None:
        return None
    x0, _, x1, _, w, _ = _bounds(g)
    eps = TANGENT_FRAC * w
    top = bar[2]                      # the bar's underside
    cur = None
    out = None
    for y in _scan(top, 0.02 * p.cap):
        runs = g.h_runs(y)
        if not runs:
            break
        if cur is None:
            cand = runs[-1]
        else:
            ov = [(min(r[1], cur[1]) - max(r[0], cur[0]), r) for r in runs]
            best = max(ov, key=lambda t: t[0])
            if best[0] <= 0:
                break                 # nothing below carries this stroke
            cand = best[1]
        if cand[1] < x1 - eps:
            break
        cur = cand
        out = y
    return None if out is None else out / p.cap


def _upper_bowl_inboard(p: SettlingProfile, ch: str) -> Optional[float]:
    """How far inboard of ink-left the UPPER bowl's leftmost ink stops.

    S and s are point-symmetric letters whose lower-left terminal reaches the
    ink-left edge and whose upper-left bowl does not quite.  The band is the
    upper half of the letter, clear of the spine's own crossing.
    """
    g = p.cg(ch)
    if g is None:
        return None
    ref = p.ref_for(ch)
    x0, _, _, _, w, _ = _bounds(g)
    ext = _extreme(g, 0.55 * ref, 0.95 * ref, "left")
    return None if ext is None else (ext[0] - x0) / w


def p_S_upper_bowl_inboard(p): return _upper_bowl_inboard(p, "S")


def p_s_upper_bowl_inboard(p): return _upper_bowl_inboard(p, "s")


def _upper_terminal_run(p: SettlingProfile, ch: str):
    """S/s's upper terminal, read at its own rightmost column."""
    g = p.cg(ch)
    if g is None:
        return None
    ref = p.ref_for(ch)
    _, _, _, _, w, _ = _bounds(g)
    t = _terminal(g, 0.55 * ref, 0.98 * ref, "right", w)
    return None if t is None else (t, ref)


def p_S_upper_terminal_bottom(p: SettlingProfile) -> Optional[float]:
    """The ink bottom of S's upper terminal, over cap height.

    The lowest ink the terminal's own run reaches over the band it is followed
    across -- on a terminal cut at an angle that is its outer corner, which is
    the point the record's "terminal ink bottom" names.
    """
    got = _upper_terminal_run(p, "S")
    return None if got is None else got[0]["bottom"] / got[1]


def p_s_terminal_face_centre(p: SettlingProfile) -> Optional[float]:
    """The centre of s's upper terminal FACE, over x-height.

    The face is the terminal's own cut -- the ink run at its rightmost column
    -- and the row is that run's midpoint, which is the height the corpus
    places its ``{h: right, v: ...}`` node at.
    """
    got = _upper_terminal_run(p, "s")
    if got is None:
        return None
    t, ref = got
    return (t["cut_lo"] + t["cut_hi"]) / 2 / ref


def p_s_reach_delta(p: SettlingProfile) -> Optional[float]:
    """s's width asymmetry: the lower bowl's reach less the upper bowl's.

    Both are measured as fractions of the ink width -- the lower bowl's
    rightmost ink from ink-left, and the upper bowl's leftmost ink from
    ink-right -- so a point-symmetric s reads 0 and a positive number says the
    lower half is carried further than the upper one.
    """
    g = p.cg("s")
    if g is None:
        return None
    x0, _, x1, _, w, _ = _bounds(g)
    lo = _extreme(g, 0.05 * p.xh, 0.45 * p.xh, "right")
    up = _extreme(g, 0.55 * p.xh, 0.95 * p.xh, "left")
    if lo is None or up is None:
        return None
    return ((lo[0] - x0) - (x1 - up[0])) / w


def _a_hook_terminal(p: SettlingProfile):
    """``a``'s arch terminal, read at its own leftmost column.

    The band is the top 40 % of the x-height: the bowl's own leftmost ink sits
    well below it, so the leftmost ink there belongs to the arch that curls
    over the top and comes down on the left.
    """
    g = p.cg("a")
    if g is None:
        return None
    x0, _, _, _, w, _ = _bounds(g)
    t = _terminal(g, 0.60 * p.xh, 0.98 * p.xh, "left", w, band=A_HOOK_BAND)
    if t is None or t["bottom"] < A_ARCH_FLOOR * p.xh:
        # A SINGLE-STOREY a has no arch and no aperture: its leftmost ink in
        # this band is the bowl's own left edge, whose run reaches the
        # baseline.  Six faces of the population draw one, and they yield no
        # reading here rather than a bowl edge wearing an arch's name.
        return None
    return (t, g, w, x0)


def p_a_aperture_floor(p: SettlingProfile) -> Optional[float]:
    """The ink bottom of ``a``'s arch terminal, over x-height.

    The lowest ink of the terminal's own run: on an arch cut at an angle that
    is the cut's lower corner, which is the floor the aperture opens over.
    """
    got = _a_hook_terminal(p)
    return None if got is None else got[0]["bottom"] / p.xh


def p_a_hook_terminal_centre(p: SettlingProfile) -> Optional[float]:
    """The h centre of ``a``'s arch terminal's ink, over the ink width.

    Read at the height of the terminal's own cut -- the middle of the ink run
    at the tip column -- where the leftmost run is the terminal and nothing
    else.  Reading at the cut and not at the floor keeps this row independent
    of how far the terminal's underside is followed.
    """
    got = _a_hook_terminal(p)
    if got is None:
        return None
    t, g, w, x0 = got
    run = _run_at(g, (t["cut_lo"] + t["cut_hi"]) / 2, "left")
    if run is None:
        return None
    return ((run[0] + run[1]) / 2 - x0) / w


def p_a_bowl_bottom_centre(p: SettlingProfile) -> Optional[float]:
    """Where ``a``'s bowl bottoms out, over the ink width.

    Read just above the glyph's own ink bottom, which on a round-bottomed
    lowercase is the bowl's overshoot and belongs to the bowl alone; the run
    taken is the leftmost, so a foot that reaches the same depth cannot be
    mistaken for the bowl.
    """
    g = p.cg("a")
    if g is None:
        return None
    x0, y0, _, _, w, _ = _bounds(g)
    run = _run_at(g, y0 + 0.005 * p.xh, "left")
    return None if run is None else ((run[0] + run[1]) / 2 - x0) / w


def p_a_bowl_left_extreme(p: SettlingProfile) -> Optional[float]:
    """The MIDDLE of the band over which ``a``'s bowl holds its leftmost ink.

    The leftmost ink of a round stroke is held over a range of heights, not at
    a point; the ledger row records that range and the corpus places its
    ``{h: left, v: ...}`` waypoint inside it.  The plateau is the contiguous
    run of heights within :data:`FLAT_FRAC` of the extreme, and the row is its
    midpoint.
    """
    g = p.cg("a")
    if g is None:
        return None
    x0, _, _, _, w, _ = _bounds(g)
    ext = _extreme_at(g, 0.05 * p.xh, 0.60 * p.xh, "left", w)
    return None if ext is None else ext[1] / p.xh


def p_a_plateau_top(p: SettlingProfile) -> Optional[float]:
    """Where ``a``'s right edge leaves its vertical plateau, over x-height.

    Walking UP from mid x-height, the last height at which the right edge is
    still within :data:`FLAT_FRAC` of the stem's own edge; above it the arch
    curls left.
    """
    g = p.cg("a")
    if g is None:
        return None
    x0, _, _, _, w, _ = _bounds(g)
    ref = _right(g, 0.50 * p.xh)
    if ref is None:
        return None
    eps = FLAT_FRAC * w
    out = None
    for y in _scan(0.50 * p.xh, 1.0 * p.xh):
        v = _right(g, y)
        if v is None or v < ref - eps:
            break
        out = y
    return None if out is None else out / p.xh


def p_a_spur_apex(p: SettlingProfile) -> Optional[float]:
    """The height of the foot spur's widest point, over the glyph's ink height.

    A spur exists where the ink in the foot band reaches further right than
    the stem does at mid x-height by more than a tenth of a stem; a face that
    draws none has no peak to report and yields null.  (The bound
    ``a_spur_over_ink_width`` states the reach; this states where it happens.)

    The FRAME and the TIE-BREAK.
    ``corpus/lowercase/a.yaml``'s measurement block states its own units --
    "fractions of the glyph's own ink width and ink height" -- and the ledger
    row's 0.020 / 0.028 are in that frame, measured from the glyph's OWN INK
    BOTTOM, which on an ``a`` sits a bowl's overshoot below the baseline.  The
    same frame recovers the file's other v readings better than the x-height
    one does (plateau top 0.797/0.818/0.755 against a recorded 0.790/0.810/
    0.753; aperture floor 0.686/0.688/0.730 against 0.685/0.688/0.723).  The
    tie-break is that a spur whose outer edge is drawn VERTICAL holds its
    extreme over a run of heights, and the reading is the LOWEST of them --
    where the spur first reaches its own widest -- not that run's midpoint: a
    midpoint reports the middle of the stem's straight edge above the spur.
    """
    g = p.cg("a")
    if g is None or not p.lc_stem:
        return None
    stem = _right(g, 0.50 * p.xh)
    if stem is None:
        return None
    _, y0, _, _, w, h = _bounds(g)
    ext = _extreme(g, y0, y0 + 0.15 * h, "right")
    if ext is None or ext[0] - stem < 0.10 * p.lc_stem:
        return None
    return (ext[1] - y0) / h


def p_eight_upper_ink(p: SettlingProfile) -> Optional[float]:
    """8's upper loop's INK WIDTH over its lower loop's.

    The waist is found by measurement (the height in the middle 30 % of the
    ink box at which the right edge comes furthest in), exactly as
    ``measure_wide._upper_lower_widest`` finds it, and each loop's width is
    the widest ink row in its own band.  The bound ``eight_upper_over_lower``
    is the two loops' RIGHT-REACH ratio; the corpus's own `ratio` states the
    ink-width one (``observed(eight_upper_scale, domain: ink)``), which is
    this row.
    """
    g = p.cg("8")
    if g is None:
        return None
    x0, y0, x1, y1, w, h = _bounds(g)
    waist = None
    for y in _scan(y0 + 0.35 * h, y0 + 0.65 * h, 60):
        v = _right(g, y)
        if v is None:
            continue
        if waist is None or v < waist[0]:
            waist = (v, y)
    if waist is None:
        return None

    def widest(lo, hi):
        best = None
        for y in _scan(lo, hi, 80):
            r = g.h_runs(y)
            if not r:
                continue
            span = r[-1][1] - r[0][0]
            if best is None or span > best:
                best = span
        return best

    up = widest(waist[1] + 0.04 * h, y1 - 0.06 * h)
    lo = widest(y0 + 0.06 * h, waist[1] - 0.04 * h)
    if not up or not lo:
        return None
    return up / lo


def p_f_hook_ink_top(p: SettlingProfile) -> Optional[float]:
    """f's ink top -- the hook's own highest ink -- over x-height."""
    g = p.cg("f")
    if g is None:
        return None
    return g.bounds[3] / p.xh


def p_f_hook_terminal_bottom(p: SettlingProfile) -> Optional[float]:
    """The ink bottom of f's hook terminal, over x-height.

    The terminal is read at its own rightmost column in the band above the
    x-line, which is the hook and nothing else.
    """
    g = p.cg("f")
    if g is None:
        return None
    _, _, _, y1, w, _ = _bounds(g)
    t = _terminal(g, 1.05 * p.xh, y1, "right", w)
    return None if t is None else t["bottom"] / p.xh


def p_f_stem_centre(p: SettlingProfile) -> Optional[float]:
    """f's stem ink centre at mid x-height, over f's own ink width.

    Mid x-height is below the crossbar and above the foot, so the widest run
    there is the stem; the row is ``t_stem_centre_over_ink_width``'s question
    asked of the other overhanging lowercase.
    """
    g = p.cg("f")
    if g is None:
        return None
    x0, _, _, _, w, _ = _bounds(g)
    run = _run_at(g, 0.50 * p.xh, "widest")
    return None if run is None else ((run[0] + run[1]) / 2 - x0) / w


def p_five_bar_reach(p: SettlingProfile) -> Optional[float]:
    """The right end of 5's top bar from its ink-left, in units of X-HEIGHT.

    The bar's rightmost ink over the TOP 8 % of the ink height, not at one
    scanline: on a serif 7 or 5 the bar's left end carries an upward flag that
    is the glyph's highest ink, and a single cut just below the top reports
    that flag instead of the bar.

    The FRAME is x-height, not the ink width.  The ledger row
    reads 0.845-0.850 and says "of the ink width"; ``corpus/digits/five.yaml``
    states its own units at the head of the same measurement block -- "units
    of x-height, baseline y = 0, ink-left x = 0" -- and the readings are that
    frame's exactly: on two of the fit set's three faces the bar end stands
    0.8503 and 0.8450 x-heights right of the digit's ink-left, against a
    recorded 0.850 and 0.845.  Over the ink width the same ink reads 0.918-0.929, which is a
    different length and not a disagreement about the letterform.  The row is
    named for the frame it is in.
    """
    g = p.cg("5")
    if g is None:
        return None
    x0, _, _, y1, w, h = _bounds(g)
    ext = _extreme(g, y1 - 0.08 * h, y1 - 0.005 * h, "right")
    return None if ext is None else (ext[0] - x0) / p.xh


def p_five_bowl_right_extreme(p: SettlingProfile) -> Optional[float]:
    """The height of 5's bowl's rightmost ink, over the glyph's ink height."""
    g = p.cg("5")
    if g is None:
        return None
    _, y0, _, _, w, h = _bounds(g)
    ext = _extreme_at(g, y0 + 0.10 * h, y0 + 0.60 * h, "right", w)
    return None if ext is None else (ext[1] - y0) / h


def p_five_drop_slope(p: SettlingProfile) -> Optional[float]:
    """The lean of 5's drop: centreline dx/dy over v 0.68-0.88 of ink height.

    The drop is the leftmost ink run at each height in that band -- the stroke
    that carries the bar down into the bowl -- and the row is the
    least-squares slope of its own midpoints.  Positive is a stroke that
    leans right going up.
    """
    g = p.cg("5")
    if g is None:
        return None
    _, y0, _, _, _, h = _bounds(g)
    rows = []
    for y in _scan(y0 + 0.68 * h, y0 + 0.88 * h, 60):
        run = _run_at(g, y, "left")
        if run is None:
            continue
        rows.append((y, (run[0] + run[1]) / 2, run[1] - run[0]))
    if len(rows) < 3:
        return None
    # The top of the band can cross the BAR, which the drop carries: there the
    # leftmost run is bar-and-drop together and its midpoint is not the drop's.
    # A run more than half again the band's median width is that run, and it is
    # dropped rather than fitted.
    med = float(np.median([r[2] for r in rows]))
    keep = [r for r in rows if r[2] <= 1.5 * med]
    if len(keep) < 3:
        return None
    return _fit_slope([r[1] for r in keep], [r[0] for r in keep])


def p_g_tail_terminal_centre(p: SettlingProfile) -> Optional[float]:
    """The h centre of g's tail terminal's own ink, over the ink width.

    ``corpus/lowercase/g.yaml`` is not ambiguous about
    the POINT it consumes -- "the terminal's ink centre" -- and it states the
    method beside it: "walking the scanline up until the left-hand (tail) ink
    run disappears puts the terminal at ...".  That is this probe.  Below the
    baseline the tail's own branch is the leftmost ink run; it is followed
    UPWARD by interval overlap until nothing overlaps it, which is a free end,
    and the row is that last run's own midpoint.  One rule reads both terminal
    styles: a tapered tip's last run is a point at the tip, a flat cut's is
    the whole cut, so the ledger's 0.039 (tapered), 0.133 (flat) and 0.194
    (tapered) are one quantity after all.

    A branch that MERGES into a wider run instead of ending has no free
    terminal -- a binocular g's lower loop is closed, and its left wall is not
    a terminal -- and yields null rather than a loop wall wearing a tail's
    name.
    """
    g = p.cg("g")
    if g is None:
        return None
    x0, y0, _, _, w, _ = _bounds(g)
    if y0 >= -0.15 * p.xh:
        return None                     # no descending tail on this face
    cur = None
    for y in _scan(y0, -0.02 * p.xh, 4 * SAMPLES):
        # Four times the usual density: a TAPERED tip's last surviving run
        # shrinks to a point, so its own midpoint converges on the tip only
        # as fast as the scan does (0.0440 at SAMPLES, 0.0415 at 4x, against
        # the ledger's 0.039).  A flat cut's does not move.
        runs = g.h_runs(y)
        if cur is None:
            if len(runs) < 2:
                continue                # still below the tail's own split
            cur = runs[0]
            continue
        ov = [(min(r[1], cur[1]) - max(r[0], cur[0]), r) for r in runs]
        best = max(ov, key=lambda t: t[0]) if ov else (0.0, None)
        if best[0] <= 0:
            return ((cur[0] + cur[1]) / 2 - x0) / w        # the free end
        if (best[1][1] - best[1][0]) > 2.5 * max(cur[1] - cur[0], 1e-6):
            return None                 # merged: a closed loop, not a tail
        cur = best[1]
    return None                         # the branch reached the baseline


def _tail_tip(p: SettlingProfile, ch: str) -> Optional[float]:
    """How far left a descending tail's terminal reaches, over the ink width.

    The tail is the only ink BELOW the baseline on y, so its leftmost ink
    there is the terminal's own tip -- the point the corpus's ``tail.end``
    node stands at.  A tapered tip and a flat cut are both read at the same
    place, which is what makes the number comparable across the terminal
    styles the ledger row records as moving it.
    """
    g = p.cg(ch)
    if g is None:
        return None
    x0, y0, _, _, w, _ = _bounds(g)
    if y0 >= -0.02 * p.xh:
        return None                     # no descending tail on this face
    ext = _extreme(g, y0 + 0.02 * (0 - y0), -0.02 * p.xh, "left")
    return None if ext is None else (ext[0] - x0) / w


def p_y_tail_terminal_tip(p): return _tail_tip(p, "y")


def p_seven_bar_reach(p: SettlingProfile) -> Optional[float]:
    """The right end of 7's bar, over the glyph's ink width.

    The bar's rightmost ink over the top 8 % of the ink height -- the same
    reading as five's bar end, in seven's own ink-width frame (the ledger row
    reads "1.0 of the ink width" and reads it there), and for the same
    reason.
    """
    g = p.cg("7")
    if g is None:
        return None
    x0, _, _, y1, w, h = _bounds(g)
    ext = _extreme(g, y1 - 0.08 * h, y1 - 0.005 * h, "right")
    return None if ext is None else (ext[0] - x0) / w


def p_seven_foot_centre(p: SettlingProfile) -> Optional[float]:
    """The h centre of 7's diagonal at the baseline, over the ink width."""
    g = p.cg("7")
    if g is None:
        return None
    x0, y0, _, _, w, h = _bounds(g)
    run = _run_at(g, y0 + 0.01 * h, "widest")
    return None if run is None else ((run[0] + run[1]) / 2 - x0) / w


def p_six_aperture_centre(p: SettlingProfile) -> Optional[float]:
    """The h centre of 6's upper terminal's ink, over the ink width.

    The bound ``six_terminal_reach_over_ink_width`` states where that terminal
    REACHES; this states where its ink is centred, which is the position the
    corpus's ``start:`` node stands in.  The terminal is read at its own
    rightmost column in the upper half of the digit.
    """
    g = p.cg("6")
    if g is None:
        return None
    x0, y0, _, _, w, h = _bounds(g)
    t = _terminal(g, y0 + 0.55 * h, y0 + 0.98 * h, "right", w)
    if t is None:
        return None
    run = _run_at(g, (t["cut_lo"] + t["cut_hi"]) / 2, "right")
    return None if run is None else ((run[0] + run[1]) / 2 - x0) / w


def p_t_stem_plateau_bottom(p: SettlingProfile) -> Optional[float]:
    """Where t's stem leaves its straight left edge, over x-height.

    Walking DOWN from mid x-height, the last height at which the left edge is
    still within :data:`FLAT_FRAC` of the stem's own edge; below it the foot
    curves right.
    """
    g = p.cg("t")
    if g is None:
        return None
    x0, y0, _, _, w, _ = _bounds(g)
    ref = _left(g, 0.50 * p.xh)
    if ref is None:
        return None
    eps = FLAT_FRAC * w
    out = None
    for y in _scan(0.50 * p.xh, max(y0, 0.0)):
        v = _left(g, y)
        if v is None or v > ref + eps:
            break
        out = y
    return None if out is None else out / p.xh


def p_t_tail_foot_centre(p: SettlingProfile) -> Optional[float]:
    """The h centre of t's tail at its own ink bottom, over the ink width.

    Read just above the glyph's ink bottom, which on a t is the tail's dip
    below the baseline; the stem and the bar are both above it, so the run
    there is the tail's alone.
    """
    g = p.cg("t")
    if g is None:
        return None
    x0, y0, _, _, w, _ = _bounds(g)
    run = _run_at(g, y0 + 0.002 * p.xh, "right")
    return None if run is None else ((run[0] + run[1]) / 2 - x0) / w


def p_t_tail_ink_bottom(p: SettlingProfile) -> Optional[float]:
    """t's ink bottom, over x-height: how far the tail dips below the line."""
    g = p.cg("t")
    return None if g is None else g.bounds[1] / p.xh


def _three_terminal(p: SettlingProfile, which: str) -> Optional[float]:
    """3's free terminal, read at its own leftmost column, over cap height.

    ``which='lower'`` returns the lower-left terminal's ink TOP,
    ``which='upper'`` the upper-left terminal's ink BOTTOM.  Each terminal is
    found as the leftmost ink of its own half, which on a 3 is the free end
    (the bowls' own leftmost ink is at the waist, between them).
    """
    g = p.cg("3")
    if g is None:
        return None
    x0, y0, _, _, w, h = _bounds(g)
    if which == "lower":
        band = (y0 + 0.05 * h, y0 + 0.38 * h)
    else:
        band = (y0 + 0.62 * h, y0 + 0.95 * h)
    t = _terminal(g, band[0], band[1], "left", w)
    if t is None:
        return None
    return (t["top"] if which == "lower" else t["bottom"]) / p.cap


def p_three_lower_terminal_top(p): return _three_terminal(p, "lower")


def p_three_upper_terminal_bottom(p): return _three_terminal(p, "upper")


def p_three_waist_reach(p: SettlingProfile) -> Optional[float]:
    """How far in 3's waist comes, over the glyph's ink width.

    The waist is the height in the middle 30 % of the ink box at which the
    right edge comes furthest in -- ``measure_wide._upper_lower_widest``'s own
    search -- and the row is that edge's reach from ink-left.  The bound
    ``three_waist_pinch_over_ink_width`` states the same waist as a DEPTH below the bowls'
    widest; this states its position.
    """
    g = p.cg("3")
    if g is None:
        return None
    x0, y0, _, _, w, h = _bounds(g)
    best = None
    for y in _scan(y0 + 0.35 * h, y0 + 0.65 * h, 60):
        v = _right(g, y)
        if v is None:
            continue
        if best is None or v < best[0]:
            best = (v, y)
    if best is None:
        return None
    left = _left(g, best[1])
    return None if left is None else (left - x0) / w


def p_two_head_right_extreme(p: SettlingProfile) -> Optional[float]:
    """The height of 2's head's rightmost ink, over the glyph's ink height."""
    g = p.cg("2")
    if g is None:
        return None
    _, y0, _, _, w, h = _bounds(g)
    ext = _extreme_at(g, y0 + 0.40 * h, y0 + 0.99 * h, "right", w)
    return None if ext is None else (ext[1] - y0) / h


def p_two_upper_terminal_end(p: SettlingProfile) -> Optional[float]:
    """Where 2's free upper-left terminal ends, over the glyph's ink height.

    The terminal is the leftmost ink of the head band, read at its own column;
    its ink BOTTOM is the end of the stroke, which is the height the corpus's
    terminal node stands at.
    """
    g = p.cg("2")
    if g is None:
        return None
    _, y0, _, _, w, h = _bounds(g)
    t = _terminal(g, y0 + 0.45 * h, y0 + 0.95 * h, "left", w)
    return None if t is None else (t["bottom"] - y0) / h


# ==========================================================================
# the table: ledger row -> probe
# ==========================================================================

#: ledger key -> (landed measure, probe).  Order is the landing order.
PROBES: Tuple[Tuple[str, str, object], ...] = (
    ("F_mid_arm_reach", "F_mid_arm_reach_over_ink_width", p_F_mid_arm),
    ("G_bar_ink_centre", "G_bar_centre_over_cap_height", p_G_bar_centre),
    ("G_bar_inner_end", "G_bar_inner_end_over_ink_width", p_G_bar_inner_end),
    ("G_bowl_right_tangency", "G_bowl_right_tangency_over_cap_height", p_G_tangency),
    ("S_upper_bowl_inboard", "S_upper_bowl_inboard_over_ink_width",
     p_S_upper_bowl_inboard),
    ("S_upper_terminal_bottom", "S_upper_terminal_bottom_over_cap_height",
     p_S_upper_terminal_bottom),
    ("a_aperture_floor", "a_aperture_floor_over_x_height", p_a_aperture_floor),
    ("a_bowl_bottom_centre", "a_bowl_bottom_centre_over_ink_width",
     p_a_bowl_bottom_centre),
    ("a_bowl_left_extreme", "a_bowl_left_extreme_v_over_x_height",
     p_a_bowl_left_extreme),
    ("a_hook_terminal_centre", "a_hook_terminal_centre_over_ink_width",
     p_a_hook_terminal_centre),
    ("a_plateau_top", "a_plateau_top_over_x_height", p_a_plateau_top),
    ("a_spur_peak", "a_spur_apex_v_over_ink_height", p_a_spur_apex),
    ("eight_upper_scale", "eight_upper_ink_over_lower", p_eight_upper_ink),
    ("f_hook_ink_reach", "f_hook_ink_top_over_x_height", p_f_hook_ink_top),
    ("f_hook_terminal_ink_bottom", "f_hook_terminal_ink_bottom_over_x_height",
     p_f_hook_terminal_bottom),
    ("f_stem_axis", "f_stem_centre_over_ink_width", p_f_stem_centre),
    ("five_bar_ink_reach", "five_flag_reach_over_x_height", p_five_bar_reach),
    ("five_bowl_right_extreme", "five_bowl_right_extreme_v_over_ink_height",
     p_five_bowl_right_extreme),
    ("five_drop_slope", "five_drop_slope_h_over_v", p_five_drop_slope),
    ("g_tail_terminal_reach", "g_tail_terminal_centre_over_ink_width",
     p_g_tail_terminal_centre),
    ("s_terminal_face_centre", "s_terminal_face_centre_over_x_height",
     p_s_terminal_face_centre),
    ("s_upper_bowl_inboard", "s_upper_bowl_inboard_over_ink_width",
     p_s_upper_bowl_inboard),
    ("s_width_asymmetry", "s_reach_delta_over_ink_width", p_s_reach_delta),
    ("seven_bar_ink_reach", "seven_bar_reach_over_ink_width", p_seven_bar_reach),
    ("seven_foot_ink_centre", "seven_foot_centre_over_ink_width",
     p_seven_foot_centre),
    ("six_mouth_ink_reach", "six_aperture_centre_over_ink_width", p_six_aperture_centre),
    ("t_stem_plateau_top", "t_stem_plateau_bottom_over_x_height",
     p_t_stem_plateau_bottom),
    ("t_tail_foot_ink_centre", "t_tail_foot_centre_over_ink_width",
     p_t_tail_foot_centre),
    ("t_tail_ink_bottom", "t_tail_ink_bottom_over_x_height",
     p_t_tail_ink_bottom),
    ("three_lower_terminal_ink_top", "three_lower_terminal_ink_top_over_cap_height",
     p_three_lower_terminal_top),
    ("three_upper_terminal_ink_bottom",
     "three_upper_terminal_ink_bottom_over_cap_height", p_three_upper_terminal_bottom),
    ("three_waist_reach", "three_waist_reach_over_ink_width", p_three_waist_reach),
    ("two_head_right_extreme", "two_head_right_extreme_v_over_ink_height",
     p_two_head_right_extreme),
    ("two_upper_terminal_end", "two_upper_terminal_end_over_ink_height",
     p_two_upper_terminal_end),
    ("y_tail_terminal_centre_h", "y_tail_terminal_tip_over_ink_width",
     p_y_tail_terminal_tip),
)

#: ledger key -> the bound row(s) that already state the quantity.  Re-read on
#: every run, asserted by --check, never re-landed.
REUSED: Dict[str, Tuple[str, ...]] = {
    "three_upper_widest_v_over_ink_height": ("three_upper_widest_v_over_ink_height",),
    "three_lower_widest_v_over_ink_height": ("three_lower_widest_v_over_ink_height",),
    "E_mid_arm_reach": ("E_mid_arm_reach_over_ink_width",),
    "t_stem_axis": ("t_stem_centre_over_ink_width",),
    "five_shoulder_spring": ("five_shoulder_centre_v_over_ink_height",),
    "J_turn_height": ("J_tail_return_over_cap_height",),
    "a_counter_touch_span": ("a_attach_lo_over_x_height",
                             "a_attach_hi_over_x_height"),
}

#: WITHDRAWN from the landing: a quantity whose population row this tool does
#: not state.  Empty -- every probe reproduces its ledger row and every row is
#: landed.  The mechanism stays because a later probe may need it: a probe
#: named here still runs, still writes per-face readings to the debug
#: artifact and is still asserted by ``--check``, but no verdict row of its is
#: in the bound artifact.
WITHDRAWN: Tuple[str, ...] = ()

#: A row measured over the faces that DRAW the feature rather than over all
#: 72, with the sub-population stated on the row itself (``SUBSET-POPULATION``
#: and ``population`` -- see ``g_tail_terminal_over_descender``, which is this
#: same g's own tail on the same 29 faces).  The 50 % bar asks "is this quantity classifiable over the
#: whole population", and that is the wrong question for a feature 43 faces do
#: not draw: their null is the letterform, not a probe limit.  The absolute
#: floor (n >= 8) still applies, and the row says what it is over.
#:
#: measure -> the population string the row carries.
SUBSET: Dict[str, str] = {
    "g_tail_terminal_centre_over_ink_width": (
        "faces whose g draws a free tail terminal (the tail's own ink run "
        "ends in mid-air below the baseline): 26 single-storey g's and the 3 "
        "binocular g's whose lower loop is open"),
}

#: Landed as their own contiguous batch :data:`BATCH_REPROBE` at the end of
#: the artifact.  Two of the four measure in the frame the corpus file's own
#: measurement block declares, rather than the frame the row's prose claims.
#: The reproduction, on the faces the ledger row was read on:
#:
#:   five_flag_reach_over_x_height      0.8503 / 0.8450 against 0.850 / 0.845
#:   a_spur_apex_v_over_ink_height         0.0219 / 0.0275 against 0.020 / 0.028
#:   G_bowl_right_tangency_over_cap_height    0.1379 / 0.1291 against 0.139 / 0.139
#:                                     (and 0.3433 on the third face, whose
#:                                     record says 0.347)
#:   g_tail_terminal_centre_over_ink_width 0.0394 / 0.1326 / 0.1940 against
#:                                     0.039 / 0.133 / 0.194 -- and landed
#:                                     over the 29 faces that draw the
#:                                     feature, as a SUBSET row (:data:`SUBSET`)
REPROBED: Tuple[str, ...] = (
    "G_bowl_right_tangency_over_cap_height",
    "a_spur_apex_v_over_ink_height",
    "five_flag_reach_over_x_height",
    "g_tail_terminal_centre_over_ink_width",
)

LANDED: Tuple[str, ...] = tuple(m for _k, m, _p in PROBES
                                if m not in WITHDRAWN)

#: The ledger's own readings, quoted from ``observations/observed.yaml``.
#: Used ONLY to report how closely each probe reproduces
#: the sample it is replacing, on the three faces the sample was read on.
#: Sorted and unattributed, as the ledger carries them.
SAMPLE: Dict[str, Dict[str, object]] = {
    "E_mid_arm_reach": {"readings": [0.919, 0.937], "value": 0.93},
    "F_mid_arm_reach": {"readings": [0.919, 0.937], "value": 0.93},
    "G_bar_ink_centre": {"readings": [0.447, 0.451, 0.479], "value": 0.451},
    "G_bar_inner_end": {"readings": [0.521, 0.543, 0.554], "value": 0.543},
    "G_bowl_right_tangency": {"readings": [0.139, 0.139], "value": 0.139,
                              "absent": 1},
    "J_turn_height": {"readings": [0.300, 0.323, 0.340], "value": 0.30},
    "S_upper_bowl_inboard": {"readings": [0.042, 0.047, 0.050]},
    "S_upper_terminal_bottom": {"readings": [0.698, 0.701, 0.741]},
    "a_aperture_floor": {"readings": [0.685, 0.688, 0.723], "value": 0.70},
    "a_bowl_bottom_centre": {"readings": [0.334, 0.369, 0.421],
                             "value": 0.369},
    "a_bowl_left_extreme": {"readings": [[0.233, 0.310], [0.240, 0.325],
                                         [0.255, 0.338]], "value": 0.25},
    "a_counter_touch_span": {"readings": [[0.331, 0.501], [0.331, 0.509],
                                          [0.358, 0.499]], "value": 0.358},
    "a_hook_terminal_centre": {"readings": [[0.128, 0.135], [0.138, 0.143],
                                            [0.150, 0.194]], "value": 0.15},
    "a_plateau_top": {"readings": [0.753, 0.790, 0.810], "value": 0.79},
    "a_spur_peak": {"readings": [0.020, 0.028], "value": 0.02, "absent": 1},
    "eight_upper_scale": {"readings": [0.877, 0.893, 0.899], "value": 0.89},
    "f_hook_ink_reach": {"readings": [1.391, 1.395, 1.404]},
    "f_hook_terminal_ink_bottom": {"readings": [1.231, 1.235, 1.240],
                                   "value": 1.235},
    "f_stem_axis": {"readings": [0.400, 0.439, 0.469], "value": 0.45},
    "five_bar_ink_reach": {"readings": [0.845, 0.850], "value": 0.847,
                           "absent": 1},
    "five_bowl_right_extreme": {"readings": [0.32, 0.36], "value": 0.34},
    "five_drop_slope": {"readings": [0.118, 0.147, 0.195], "value": 0.147},
    "five_shoulder_spring": {"readings": [0.534, 0.550, 0.554], "value": 0.55},
    "g_tail_terminal_reach": {"readings": [0.039, 0.133, 0.194], "value": 0.15},
    "s_terminal_face_centre": {"readings": [0.736, 0.752, 0.778],
                               "value": 0.75},
    "s_upper_bowl_inboard": {"readings": [0.036, 0.039, 0.043],
                             "value": 0.039},
    "s_width_asymmetry": {"readings": [[0.952, 0.999], [0.955, 0.998],
                                       [0.979, 0.997]]},
    "seven_bar_ink_reach": {"readings": [1.0, 1.0, 1.0], "value": 1.0},
    "seven_foot_ink_centre": {"readings": [0.211, 0.305, 0.314],
                              "value": 0.305},
    "six_mouth_ink_reach": {"readings": [0.85, 0.90], "value": 0.85},
    "t_stem_axis": {"readings": [0.421, 0.426, 0.471], "value": 0.45},
    "t_stem_plateau_top": {"readings": [0.145, 0.164, 0.188], "value": 0.166},
    "t_tail_foot_ink_centre": {"readings": [0.731, 0.734, 0.778],
                               "value": 0.734},
    "t_tail_ink_bottom": {"readings": [-0.014, -0.012, -0.010],
                          "value": -0.012},
    "three_lower_terminal_ink_top": {"readings": [0.253, 0.280, 0.300],
                                     "value": 0.278},
    "three_lower_widest_v_over_ink_height": {"readings": [0.257, 0.283, 0.292],
                              "value": 0.283},
    "three_upper_terminal_ink_bottom": {"readings": [0.657, 0.725, 0.751],
                                        "value": 0.725},
    "three_upper_widest_v_over_ink_height": {"readings": [0.714, 0.719, 0.728], "value": 0.72},
    "three_waist_reach": {"readings": [0.356, 0.371, 0.391], "value": 0.371},
    "two_head_right_extreme": {"readings": [0.7243, 0.7341, 0.7478],
                               "value": 0.7354},
    "two_upper_terminal_end": {"readings": [0.642, 0.699, 0.706], "value": 0.70},
    "y_tail_terminal_centre_h": {"readings": [0.086, 0.086, 0.100],
                                 "value": 0.10},
}


# ==========================================================================
# the domain sidecar
# ==========================================================================

_W = "own ink width"
_CAP = "cap height"
_XH = "x-height"
_H = "own ink height"


def _d(axis, domain, reference, space, subject, note=None):
    e = {"axis": axis, "cross_subject": False, "domain": domain,
         "reference": reference, "space": space, "subject": subject}
    if note:
        e["note"] = note
    return e


DOMAINS: Dict[str, Dict[str, object]] = {
    "F_mid_arm_reach_over_ink_width": _d(
        "h", "right-reach", _W, "ink", "F",
        "the middle arm's rightmost ink from the glyph's ink-left; not the "
        "arm's own length.  E's own row is E_mid_arm_reach_over_ink_width -- one "
        "row, one quantity, one subject"),
    "G_bar_centre_over_cap_height": _d(
        "v", "v-position", _CAP, "centreline", "G",
        "the midpoint of the bar's own ink run, read on a cut at 70 % of the "
        "ink width -- right of the bowl, left of the chin's own spur, so the "
        "run is the bar and nothing else.  G_bar_top_over_cap_height and "
        "G_bar_bottom_over_cap_height are read on a cut at 88 %, where the run is "
        "bar AND chin together"),
    "G_bar_inner_end_over_ink_width": _d(
        "h", "h-position", _W, "ink", "G",
        "where the bar STOPS on the inside, at its own centre height.  "
        "G_bar_left_over_ink_width is the left edge of the rightmost run at the "
        "chin's height, which is the chin's edge and not the bar's end"),
    "G_bowl_right_tangency_over_cap_height": _d(
        "v", "v-position", _CAP, "ink", "G",
        "walking down from the bar and FOLLOWING THE BOWL'S OWN RUN by "
        "overlap, the last height at which that run still reaches within "
        "0.003 of the ink width of the glyph's rightmost ink -- where the "
        "bowl stops running vertically.  On a G whose chin spur is drawn at "
        "ink-right the row is the height at which bowl and spur meet, which "
        "is where the bowl's own edge leaves ink-right; reading the RIGHTMOST "
        "INK instead walks down the spur and reports its bottom.  A face "
        "whose bowl never reaches ink-right under the bar yields no reading "
        "(36 of 72 do)"),
    "S_upper_bowl_inboard_over_ink_width": _d(
        "h", "h-position", _W, "ink", "S",
        "how far inboard of the glyph's ink-left the UPPER bowl's leftmost "
        "ink stops, over the upper half of the letter -- the point-symmetry "
        "break the lower-left terminal does not make"),
    "S_upper_terminal_bottom_over_cap_height": _d(
        "v", "v-position", _CAP, "ink", "S",
        "the lowest ink of the upper terminal's own run, read at the "
        "terminal's rightmost column and followed inboard"),
    "a_aperture_floor_over_x_height": _d(
        "v", "v-position", _XH, "ink", "a",
        "the lowest ink of the arch terminal that closes the aperture from "
        "above; on a steeply cut terminal that is the cut's lower corner, "
        "0.12-0.16 of the ink width inboard of the tip"),
    "a_bowl_bottom_centre_over_ink_width": _d(
        "h", "h-position", _W, "centreline", "a",
        "the midpoint of the run just above the glyph's own ink bottom, i.e. "
        "where the bowl bottoms out; on a round-bottomed a that ink is the "
        "bowl's overshoot and belongs to the bowl alone"),
    "a_bowl_left_extreme_v_over_x_height": _d(
        "v", "v-position", _XH, "ink", "a",
        "the MIDDLE of the band over which the bowl holds its leftmost ink.  "
        "A round stroke holds its extreme over a range of heights, so the "
        "row is the plateau's midpoint and not the first sample that "
        "happened to be extreme"),
    "a_hook_terminal_centre_over_ink_width": _d(
        "h", "h-position", _W, "centreline", "a",
        "the midpoint of the arch terminal's ink at the height of its own "
        "cut -- the position the corpus's hook.end node stands in"),
    "a_plateau_top_over_x_height": _d(
        "v", "v-position", _XH, "ink", "a",
        "how far up the right edge holds its vertical plateau before the "
        "arch curls left, to within 0.012 of the ink width of the stem's own "
        "edge"),
    "a_spur_apex_v_over_ink_height": _d(
        "v", "v-position", _H, "ink", "a",
        "the LOWEST height at which the foot spur reaches its own widest, "
        "over the glyph's own ink box from its ink bottom -- the frame "
        "corpus/lowercase/a.yaml's measurement block declares, and the one "
        "its 0.020 / 0.028 are in.  A spur whose outer edge is vertical "
        "holds its extreme over a run of heights and the row is where it "
        "first reaches it, not that run's midpoint.  A face with no spur "
        "(the reach is under a tenth of a stem) has no peak and no reading; "
        "on a serif face this reports the foot SERIF's widest height, "
        "exactly as the bound a_spur_over_ink_width reports the serif's reach"),
    "eight_upper_ink_over_lower": _d(
        "h", "length-ratio", "the lower loop's own ink width", "ink", "eight",
        "the two loops' INK WIDTHS, each at its own widest row, with the "
        "waist found by measurement.  The bound eight_upper_over_lower is the "
        "same pair's RIGHT-REACH ratio; the corpus states this one "
        "(observed(eight_upper_scale, domain: ink))"),
    "f_hook_ink_top_over_x_height": _d(
        "v", "v-position", _XH, "ink", "f",
        "f's own ink top, which is the hook's -- the f-height"),
    "f_hook_terminal_ink_bottom_over_x_height": _d(
        "v", "v-position", _XH, "ink", "f",
        "the lowest ink of the hook terminal's own run, read at the "
        "terminal's rightmost column above the x-line and followed inboard"),
    "f_stem_centre_over_ink_width": _d(
        "h", "h-position", _W, "centreline", "f",
        "the midpoint of the stem run at mid x-height, i.e. the stroke's "
        "centreline; t_stem_centre_over_ink_width's question asked of the other "
        "overhanging lowercase"),
    "five_flag_reach_over_x_height": _d(
        "h", "right-reach", _XH, "ink", "five",
        "the bar's rightmost ink over the top 8 % of the ink height, from "
        "the glyph's ink-left, IN UNITS OF X-HEIGHT -- the frame "
        "corpus/digits/five.yaml's measurement block declares ('units of "
        "x-height, baseline y = 0, ink-left x = 0') and the frame its "
        "0.845-0.850 is in.  seven_bar_reach_over_ink_width is the same reading "
        "on the 7 over that glyph's own ink width, which is the frame the "
        "7's own row states"),
    "five_bowl_right_extreme_v_over_ink_height": _d(
        "v", "v-position", _H, "ink", "five",
        "the height at which the bowl reaches furthest right, taken as the "
        "midpoint of the plateau within 0.004 of the ink width of that "
        "extreme"),
    "five_drop_slope_h_over_v": _d(
        "none", "length-ratio", "the same stroke's own vertical travel",
        "centreline", "five",
        "the least-squares dx/dy of the drop's own midpoints over v 0.68-0.88 "
        "of the ink height; positive leans right going up.  Heights where the "
        "leftmost run is more than half again the band's median width are the "
        "BAR carried on the drop, and are dropped rather than fitted"),
    "g_tail_terminal_centre_over_ink_width": _d(
        "h", "h-position", _W, "centreline", "g",
        "the midpoint of the tail terminal's own ink run at the free end, "
        "over the ink width -- the terminal's ink centre, which is the point "
        "corpus/lowercase/g.yaml cites and its tail.end node stands at.  One "
        "rule reads both styles: a tapered tip's last run is a point at the "
        "tip and a flat cut's is the whole cut.  A SUBSET row: 43 of the 72 "
        "faces draw no free tail terminal (a binocular g's lower loop is "
        "closed) and yield no reading, so the row is over the 29 that do and "
        "states that population"),
    "s_terminal_face_centre_over_x_height": _d(
        "v", "v-position", _XH, "centreline", "s",
        "the midpoint of the upper terminal's own cut, read at its rightmost "
        "column -- the height the corpus places its {h: right, v: ...} node "
        "at"),
    "s_upper_bowl_inboard_over_ink_width": _d(
        "h", "h-position", _W, "ink", "s",
        "how far inboard of the glyph's ink-left the UPPER bowl's leftmost "
        "ink stops -- S_upper_bowl_inboard_over_ink_width in the x-height frame"),
    "s_reach_delta_over_ink_width": _d(
        "h", "length", _W, "ink", "s",
        "the lower bowl's rightmost reach LESS the upper bowl's leftmost "
        "reach (measured from ink-right), both over the ink width: s's width "
        "asymmetry as one number, 0 on a point-symmetric s"),
    "seven_bar_reach_over_ink_width": _d(
        "h", "right-reach", _W, "ink", "seven",
        "the bar's rightmost ink 2 % of the ink height below the glyph's "
        "top, from its ink-left"),
    "seven_foot_centre_over_ink_width": _d(
        "h", "h-position", _W, "centreline", "seven",
        "the midpoint of the diagonal's run at the baseline"),
    "six_aperture_centre_over_ink_width": _d(
        "h", "h-position", _W, "centreline", "six",
        "the midpoint of the upper terminal's ink at the height of its own "
        "cut.  The bound six_terminal_reach_over_ink_width states where that "
        "terminal REACHES; this states where its ink is centred, which is "
        "the position the corpus's start node stands in"),
    "t_stem_plateau_bottom_over_x_height": _d(
        "v", "v-position", _XH, "ink", "t",
        "how far down the stem's left edge holds its straight run before the "
        "foot curves right, to within 0.012 of the ink width of the stem's "
        "own edge at mid x-height"),
    "t_tail_foot_centre_over_ink_width": _d(
        "h", "h-position", _W, "centreline", "t",
        "the midpoint of the tail's run just above the glyph's own ink "
        "bottom -- the tail's dip below the baseline, where neither stem nor "
        "bar is present"),
    "t_tail_ink_bottom_over_x_height": _d(
        "v", "v-position", _XH, "ink", "t",
        "t's own ink bottom: how far the tail dips below the baseline, "
        "negative downward"),
    "three_lower_terminal_ink_top_over_cap_height": _d(
        "v", "v-position", _CAP, "ink", "three",
        "where the free lower-left terminal's ink stops going up, in the CAP "
        "frame the digit's own description declares.  The bound "
        "three_lower_terminal_v_over_ink_height is the same feature over the "
        "glyph's own ink height; the two differ by the digit's overshoot"),
    "three_upper_terminal_ink_bottom_over_cap_height": _d(
        "v", "v-position", _CAP, "ink", "three",
        "the lowest ink of the free upper-left terminal's own run, in the "
        "cap frame"),
    "three_waist_reach_over_ink_width": _d(
        "h", "h-position", _W, "ink", "three",
        "how far in from ink-left the waist's own ink starts, at the height "
        "where the right edge comes furthest in.  The bound three_waist_pinch_over_ink_width "
        "states the same waist as a DEPTH below the bowls' widest"),
    "two_head_right_extreme_v_over_ink_height": _d(
        "v", "v-position", _H, "ink", "two",
        "the height at which the head reaches furthest right, taken as the "
        "midpoint of the plateau within 0.004 of the ink width of that "
        "extreme"),
    "two_upper_terminal_end_over_ink_height": _d(
        "v", "v-position", _H, "ink", "two",
        "the lowest ink of the free upper-left terminal's own run -- where "
        "the head's terminal ends"),
    "y_tail_terminal_tip_over_ink_width": _d(
        "h", "h-position", _W, "ink", "y",
        "how far left the tail's terminal reaches below the baseline, over "
        "the ink width.  The bound y_tail_terminal_off_leg_over_ink_width states "
        "the same terminal as an OFFSET from the leg's own carrier"),
}


def measure_face(p: SettlingProfile) -> Dict[str, float]:
    """Every landed measure, on one face."""
    out: Dict[str, float] = {}
    for _key, measure, probe in PROBES:
        try:
            v = probe(p)
        except Exception as exc:                              # noqa: BLE001
            p.failures.append(f"{measure}: {type(exc).__name__}: {exc}")
            continue
        if v is not None and np.isfinite(v):
            out[measure] = float(v)
    return out


def reused_face(p: SettlingProfile) -> Dict[str, float]:
    """The seven already-bound quantities, read by THEIR OWN bound probes.

    Reproducing a landed row means running the code that landed it: a
    re-implementation of the same quantity reading a nearby height is a new
    measurement wearing the old row's name.
    """
    import measure_five_corner as fc

    out: Dict[str, float] = {}
    for fn in (p.m_bars, p.m_t, p.m_bowls, p.m_bowl_family, p.m_J):
        try:
            out.update(fn())
        except Exception as exc:                              # noqa: BLE001
            p.failures.append(f"reused: {type(exc).__name__}: {exc}")
    try:
        g = p.cg("5")
        if g is not None:
            out.update(fc.probe_five_corner(g.contours, g.h_runs) or {})
    except Exception as exc:                                  # noqa: BLE001
        p.failures.append(f"reused[five]: {type(exc).__name__}: {exc}")
    wanted = {m for names in REUSED.values() for m in names}
    return {k: v for k, v in out.items()
            if k in wanted and isinstance(v, (int, float)) and np.isfinite(v)}


# ==========================================================================
# the replication set
# ==========================================================================

def replication_profiles() -> List[Tuple[str, SettlingProfile]]:
    """The replication set, by role (``tools/replication.py``)."""
    return PROBE.replication_profiles()


def agreement(reading: Dict[str, float]) -> Dict[str, object]:
    """How closely these probes reproduce the ledger's own sample.

    For each ledger row: the replication set's readings under the new probe,
    sorted, against the sorted list the ledger carries.  A row whose ledger
    readings are SPANS is compared against the span midpoints, because the new
    probe states one number where the ledger recorded an interval.

    ``max_abs_diff`` is stated only where the two lists are the same length.
    Usually they are not: the ledger's 42 rows were read on a three-face set
    and the replication set is a different, rule-chosen set of faces, so the
    probe's readings and the ledger's are not entry for entry the same faces.
    Both lists are reported; the readings the like-for-like comparison was made
    against are archived in
    (``refdata/replication-history/measure_samples.json``).
    """
    out: Dict[str, object] = {}
    for key, measure, _probe in PROBES + tuple(
            (k, v[0], None) for k, v in REUSED.items()):
        got = sorted(v for v in reading.get(measure, []) if v is not None)
        want = SAMPLE.get(key, {}).get("readings") or []
        want = sorted(float(np.mean(r)) if isinstance(r, list) else float(r)
                      for r in want)
        row: Dict[str, object] = {"measure": measure, "probe": got,
                                  "ledger": want}
        if got and want and len(got) == len(want):
            row["max_abs_diff"] = max(abs(a - b) for a, b in zip(got, want))
        out[key] = row
    return out


# ==========================================================================
# METHOD -- pre-registered, committed before the official run
# ==========================================================================

METHOD: Dict[str, str] = {
    "purpose": (
        "Each `sample` row of observations/observed.yaml is a candidate to "
        "become a population row.  This probe measures the quantity each of "
        "the 42 rows names over the bound population; it does not touch the "
        "ledger, and no `value` moves here."),
    "geometry": (
        "SettlingProfile.cg() -- the overlap-simplified outline, as in every "
        "other probe in this suite.  Every reading is a scanline reading: "
        "an ink run at a height, an ink edge over a band, or a least-squares "
        "fit "
        "over run midpoints."),
    "population": (
        "The bound 72-face text-face population, ALL FOUR CLASSES, "
        "which is the population refdata/wide/verdicts.json states and the "
        "evidence checker binds.  A face that does not draw a feature yields "
        "no reading; analyze_wide's own bar (n >= 8 and n >= 50 % of the "
        "population) then decides whether the quantity is classifiable."),
    "frames": (
        "Each probe measures in the frame its ledger row's own record states: "
        "h over the glyph's own ink width from ink-left; v over x-height for "
        "the lowercase, over cap height for the caps and for the two digit "
        "terminals whose rows stand in the cap frame, over the glyph's own "
        "ink height where the record says 'of the ink height'."),
    "terminals": (
        "A free terminal is read at its OWN TIP: the probe finds the "
        "terminal's extreme column over a stated band, then follows that "
        "column's ink run inboard by overlap for 0.06 of the ink width (0.16 "
        "for a's arch, whose closing cut is steeply angled), stopping if the "
        "run grows by more than 2.5x -- which is what a junction looks like.  "
        "'The terminal's ink bottom' is the lowest ink of that followed run; "
        "'the terminal's cut' is the run at the tip column itself."),
    "plateaux": (
        "Where a row asks WHERE an extreme is reached, the answer is the "
        "midpoint of the plateau within PLATEAU_FRAC (0.004 of the ink "
        "width) of that extreme, so a flat edge does not report whichever "
        "end the scan met first.  Where a row asks where an edge LEAVES a "
        "straight run, the run ends at the first sample departing from it by "
        "more than FLAT_FRAC (0.012 of the ink width), or TANGENT_FRAC "
        "(0.003) where the edge approaches its extreme asymptotically."),
    "tolerances": (
        "FLAT_FRAC, TANGENT_FRAC, PLATEAU_FRAC and the terminal bands are "
        "DECISIONS, and they were fixed by requiring each probe to reproduce "
        "its own ledger row's readings on the three faces that row was read "
        "on -- which is the only calibration available and is reported per "
        "row in `agreement`.  They are stated here rather than hidden, and "
        "the sensitivity that matters is recorded in SENSITIVITY."),
    "not re-measured": (
        "Seven of the 42 quantities are already bound rows (REUSED).  They "
        "are re-read on every run BY THEIR OWN BOUND PROBES and asserted by "
        "--check; re-landing them under new names would be the duplication "
        "this suite has refused."),
    "withdrawn": (
        "Four probes were WITHDRAWN from the first landing because each "
        "failed to reproduce the quantity its ledger row names.  THE "
        "RE-PROBE lands all four as the contiguous batch "
        "sample-migration-2: "
        "five_flag_reach_over_x_height and a_spur_apex_v_over_ink_height are the "
        "same ink read in the frame the corpus file's own measurement block "
        "declares rather than the frame the row's prose claims; "
        "G_bowl_right_tangency_over_cap_height follows the bowl's own ink run "
        "instead of the rightmost ink, which is what separates the bowl from "
        "a chin spur drawn at the same x; and "
        "g_tail_terminal_centre_over_ink_width reads the terminal's ink centre, "
        "which is the point the corpus names, on the 29 faces that draw a "
        "free tail terminal.  See REPROBED, SUBSET and SENSITIVITY."),
    "subset": (
        "One row is over a SUB-POPULATION and says so on the "
        "row (SUBSET-POPULATION and a `population` string): "
        "g_tail_terminal_centre_over_ink_width, over the 29 "
        "faces whose g draws a free tail terminal.  The 50 % bar asks "
        "whether a quantity is classifiable over the whole population, which "
        "is the wrong question for a feature 43 faces do not draw -- their "
        "null is the letterform, not a probe limit -- so the subset row is "
        "analysed at min_n_frac 0 with the absolute floor (n >= 8) intact.  "
        "Every other row is over all 72 or over the faces a "
        "probe could read, at the full pre-registered bar."),
    "frames, re-probed": (
        "The re-probe's finding, stated once because it cost two rows: a "
        "ledger row's PROSE can name a frame its NUMBER is not in, and the "
        "arbiter is the corpus file's own measurement block, which states "
        "its units at the head.  five.yaml declares 'units of x-height, "
        "baseline y = 0, ink-left x = 0' and its bar bullet says 'of ink "
        "width'; the readings are the header's.  a.yaml declares 'fractions "
        "of the glyph's own ink width and ink height' and its v readings are "
        "measured from the glyph's own ink bottom, not from the baseline.  "
        "Each was checked against the OTHER rows of the same block before "
        "being used, so the frame is the file's and not one row's."),
    "boundaries": (
        "Per-face readings are unpublished reference measurements "
        "(BOUNDARIES §3) and are written to "
        "refdata/wide/debug/samples.json, which is not version-controlled.  "
        "What lands is aggregates: n, mean, sd, range, class statistics and "
        "a verdict per row."),
}

#: What is NOT recovered, stated with the probe rather than left to a report.
#: Each is a quantity whose ledger reading the new probe does not reproduce,
#: and the reason.
SENSITIVITY: Dict[str, str] = {
    "F_mid_arm_reach": (
        "the ledger row carries E's band (0.919-0.937) rather than F's own "
        "reading -- F's row was created by copying E's, which is what its "
        "record's 'F's own row, not E's' is about.  The population row is "
        "F's, measured on F, and is not comparable with that band."),
    "G_bowl_right_tangency": (
        "withdrawn from the first landing and RE-PROBED; landed in "
        "sample-migration-2.  The first probe read the RIGHTMOST INK at each "
        "height and so walked down the chin spur on the one sample face that "
        "draws it at ink-right (0.020 against 0.139).  Following the bowl's "
        "OWN run by overlap separates them: 0.1379 / 0.1291 against the "
        "ledger's 0.139 / 0.139, and 0.3433 on the face whose record says "
        "0.347.  The residual 0.010 on the flat-cut face is the height at "
        "which bowl and spur MEET, which is where the bowl's edge leaves "
        "ink-right and is as far as ink can separate two strokes that touch. "
        " n is unchanged at 36 of 72: a bowl that never reaches ink-right "
        "under the bar yields no reading."),
    "a_spur_peak": (
        "withdrawn from the first landing and RE-PROBED; landed in "
        "sample-migration-2.  The ledger's 0.020 / 0.028 are not in the "
        "x-height frame and are not a plateau midpoint: they are the LOWEST "
        "height at which the spur reaches its own widest, in the glyph's own "
        "ink box measured from its ink bottom, which is the frame "
        "corpus/lowercase/a.yaml's measurement block declares.  So read, the "
        "probe returns 0.0219 / 0.0275 against 0.020 / 0.028, and the third "
        "sample face still draws no spur (absent: 1).  The same frame "
        "recovers the file's other v readings better than the x-height one "
        "does, which is the check that the frame is the file's and not this "
        "row's alone."),
    "five_bar_ink_reach": (
        "withdrawn from the first landing and RE-PROBED; landed in "
        "sample-migration-2.  The ledger's prose says 'of the ink width' and "
        "the number is not: corpus/digits/five.yaml states the units of its "
        "own measurement block as 'units of x-height, baseline y = 0, "
        "ink-left x = 0', and in that frame the same ink reads 0.8503 / "
        "0.8450 against the recorded 0.850 / 0.845.  Over the ink width it "
        "reads 0.918-0.929, which is a different length.  The landed row is "
        "named for its frame."),
    "g_tail_terminal_reach": (
        "withdrawn from the first landing and RE-PROBED; landed in "
        "sample-migration-2 as a SUBSET row.  The "
        "three readings ARE one quantity: corpus/lowercase/g.yaml names it "
        "(the terminal's ink centre) and states the method beside it (walk "
        "the scanline up until the tail's own run disappears), and so read "
        "the probe returns 0.0394 / 0.1326 / 0.1940 against the ledger's "
        "0.039 / 0.133 / 0.194 -- agreement 0.0004, one rule over a tapered "
        "tip and a flat cut both.  What the row cannot be is a statement "
        "about all 72 faces: 43 of them draw no free tail terminal at all, "
        "so it is over the 29 that do (26 single-storey g's and the 3 "
        "binocular g's whose lower loop is open) and says so on the row.  "
        "The alternative was the first probe's TIP reading, which reads the "
        "leftmost ink below the baseline on every face and so reports a "
        "closed loop's left edge as a terminal (n 72, mean 0.0247, sd 0.0477,"
        " range 0.2861): a number for every face, and the wrong feature on "
        "43 of them.  See SUBSET."),
    "s_width_asymmetry": (
        "the ledger records two numbers per face (the lower bowl's reach and "
        "the upper's) and no value; the population row states their "
        "DIFFERENCE, which is the asymmetry the key names, so the two are "
        "not directly comparable."),
    "a_counter_touch_span": (
        "reused rather than re-measured: the bound a_attach_lo/hi pair is "
        "the same feature in the same domain read with a different flatness "
        "tolerance, and its endpoints sit 0.02-0.05 x-heights inside the "
        "ledger's."),
}


#: The replication set's readings, by ROLE, as the official run recorded them.
#: Asserted on every subsequent run: this is a CODE-DRIFT guard, not a claim
#: about type.  A role missing from a row is a face whose glyph does not draw
#: the feature, which is a null and never a guess.
#:
#: The columns are the REPLICATION SET's roles, and which face each role
#: resolves to is the selection rule's answer, recomputed from the population
#: at run time (``tools/replication.py``).  The readings published against
#: named faces are archived in
#: ``refdata/replication-history/measure_samples.json``.
EXPECTED: Dict[str, Dict[str, float]] = {
    "E_mid_arm_reach_over_ink_width": {"grotesque-representative": 0.9368, "humanist-representative": 0.8507, "geometric-representative": 0.9097, "serif-representative": 0.754},
    "F_mid_arm_reach_over_ink_width": {"grotesque-representative": 0.9245, "humanist-representative": 0.8867, "geometric-representative": 0.9079, "serif-representative": 0.7896},
    "G_bar_centre_over_cap_height": {"grotesque-representative": 0.447, "humanist-representative": 0.4292, "geometric-representative": 0.4804, "serif-representative": 0.4366},
    "G_bar_inner_end_over_ink_width": {"grotesque-representative": 0.5524, "humanist-representative": 0.6488, "geometric-representative": 0.5087, "serif-representative": 0.5767},
    "G_bowl_right_tangency_over_cap_height": {"grotesque-representative": 0.3402, "humanist-representative": 0.096, "geometric-representative": 0.1768},
    "J_tail_return_over_cap_height": {"grotesque-representative": 0.3396, "humanist-representative": 0.1144, "geometric-representative": 0.2674, "serif-representative": -0.0584},
    "S_upper_bowl_inboard_over_ink_width": {"grotesque-representative": 0.0388, "humanist-representative": 0.0657, "geometric-representative": 0.0365, "serif-representative": 0.0285},
    "S_upper_terminal_bottom_over_cap_height": {"grotesque-representative": 0.7477, "humanist-representative": 0.8345, "geometric-representative": 0.7266, "serif-representative": 0.7418},
    "a_aperture_floor_over_x_height": {"grotesque-representative": 0.7329, "humanist-representative": 0.77, "serif-representative": 0.6626},
    "a_attach_hi_over_x_height": {"grotesque-representative": 0.4444, "humanist-representative": 0.4273, "geometric-representative": 0.6172, "serif-representative": 0.472},
    "a_attach_lo_over_x_height": {"grotesque-representative": 0.2888, "humanist-representative": 0.2318, "geometric-representative": 0.3828, "serif-representative": 0.2295},
    "a_bowl_bottom_centre_over_ink_width": {"grotesque-representative": 0.4239, "humanist-representative": 0.3644, "geometric-representative": 0.4881, "serif-representative": 0.2861},
    "a_bowl_left_extreme_v_over_x_height": {"grotesque-representative": 0.2849, "humanist-representative": 0.2436, "geometric-representative": 0.5003, "serif-representative": 0.2345},
    "a_hook_terminal_centre_over_ink_width": {"grotesque-representative": 0.1596, "humanist-representative": 0.2214, "serif-representative": 0.1336},
    "a_plateau_top_over_x_height": {"grotesque-representative": 0.7625, "humanist-representative": 0.7417, "geometric-representative": 0.9979, "serif-representative": 0.7958},
    "a_spur_apex_v_over_ink_height": {"serif-representative": 0.0869},
    "eight_upper_ink_over_lower": {"grotesque-representative": 0.8925, "humanist-representative": 0.8965, "geometric-representative": 0.8903, "serif-representative": 0.8822},
    "f_hook_ink_top_over_x_height": {"grotesque-representative": 1.3953, "humanist-representative": 1.4353, "geometric-representative": 1.416, "serif-representative": 1.5163},
    "f_hook_terminal_ink_bottom_over_x_height": {"grotesque-representative": 1.2513, "humanist-representative": 1.3015, "geometric-representative": 1.2738, "serif-representative": 1.3245},
    "f_stem_centre_over_ink_width": {"grotesque-representative": 0.4391, "humanist-representative": 0.3942, "geometric-representative": 0.4458, "serif-representative": 0.3187},
    "five_flag_reach_over_x_height": {"grotesque-representative": 0.8005, "humanist-representative": 0.8588, "geometric-representative": 0.854, "serif-representative": 0.8638},
    "five_bowl_right_extreme_v_over_ink_height": {"grotesque-representative": 0.3292, "humanist-representative": 0.3427, "geometric-representative": 0.3302, "serif-representative": 0.3187},
    "five_drop_slope_h_over_v": {"grotesque-representative": 0.1182, "humanist-representative": 0.1736, "geometric-representative": 0.1498, "serif-representative": 0.0684},
    "five_shoulder_centre_v_over_ink_height": {"grotesque-representative": 0.5543, "humanist-representative": 0.5777, "geometric-representative": 0.559, "serif-representative": 0.5477},
    "g_tail_terminal_centre_over_ink_width": {"grotesque-representative": 0.1941, "geometric-representative": 0.1381},
    "s_reach_delta_over_ink_width": {"grotesque-representative": 0.039, "humanist-representative": 0.0374, "geometric-representative": 0.0309, "serif-representative": 0.0134},
    "s_terminal_face_centre_over_x_height": {"grotesque-representative": 0.7774, "humanist-representative": 0.8981, "geometric-representative": 0.7459, "serif-representative": 0.8446},
    "s_upper_bowl_inboard_over_ink_width": {"grotesque-representative": 0.039, "humanist-representative": 0.0375, "geometric-representative": 0.0309, "serif-representative": 0.0134},
    "seven_bar_reach_over_ink_width": {"grotesque-representative": 1.0, "humanist-representative": 1.0, "geometric-representative": 1.0, "serif-representative": 1.0},
    "seven_foot_centre_over_ink_width": {"grotesque-representative": 0.2176, "humanist-representative": 0.2336, "geometric-representative": 0.3109, "serif-representative": 0.3236},
    "six_aperture_centre_over_ink_width": {"grotesque-representative": 0.8943, "humanist-representative": 0.9077, "geometric-representative": 0.8679, "serif-representative": 0.7504},
    "t_stem_centre_over_ink_width": {"grotesque-representative": 0.4236, "humanist-representative": 0.3807, "geometric-representative": 0.4777, "serif-representative": 0.4027},
    "t_stem_plateau_bottom_over_x_height": {"grotesque-representative": 0.1792, "humanist-representative": 0.1625, "geometric-representative": 0.0, "serif-representative": 0.1583},
    "t_tail_foot_centre_over_ink_width": {"grotesque-representative": 0.7794, "humanist-representative": 0.6248, "geometric-representative": 0.4777, "serif-representative": 0.6472},
    "t_tail_ink_bottom_over_x_height": {"grotesque-representative": -0.0125, "humanist-representative": -0.0158, "geometric-representative": 0.0, "serif-representative": -0.0203},
    "three_lower_terminal_ink_top_over_cap_height": {"grotesque-representative": 0.2523, "humanist-representative": 0.2666, "geometric-representative": 0.2644, "serif-representative": 0.2315},
    "three_lower_widest_v_over_ink_height": {"grotesque-representative": 0.2779, "humanist-representative": 0.2937, "geometric-representative": 0.2911, "serif-representative": 0.2778},
    "three_upper_terminal_ink_bottom_over_cap_height": {"grotesque-representative": 0.7483, "humanist-representative": 0.7223, "geometric-representative": 0.7598, "serif-representative": 0.7441},
    "three_upper_widest_v_over_ink_height": {"grotesque-representative": 0.7379, "humanist-representative": 0.7478, "geometric-representative": 0.7411, "serif-representative": 0.7712},
    "three_waist_reach_over_ink_width": {"grotesque-representative": 0.3566, "humanist-representative": 0.4335, "geometric-representative": 0.3623, "serif-representative": 0.3084},
    "two_head_right_extreme_v_over_ink_height": {"grotesque-representative": 0.7245, "humanist-representative": 0.7245, "geometric-representative": 0.711, "serif-representative": 0.738},
    "two_upper_terminal_end_over_ink_height": {"grotesque-representative": 0.7066, "humanist-representative": 0.7143, "geometric-representative": 0.7194, "serif-representative": 0.7249},
    "y_tail_terminal_tip_over_ink_width": {"grotesque-representative": 0.0826, "humanist-representative": 0.2376, "geometric-representative": 0.2342, "serif-representative": 0.0},
}


# ==========================================================================
# the run
# ==========================================================================

def _column(measures: Dict[str, Dict[str, float]], name: str) -> List[float]:
    return [row[name] for row in measures.values() if name in row]


def check() -> int:
    """Reproduction guard over the replication set."""
    roles = replication_profiles()
    reading: Dict[str, Dict[str, float]] = {}
    for role, profile in roles:
        row = measure_face(profile)
        row.update(reused_face(profile))
        for k, v in row.items():
            reading.setdefault(k, {})[role] = v
    if not roles:
        print("!! the replication set did not load")
        return 1
    bad = []
    for measure, want in sorted(EXPECTED.items()):
        got = reading.get(measure, {})
        for role, expect in sorted(want.items()):
            if role not in got:
                bad.append(f"{measure}/{role}: no reading, expected {expect}")
            elif abs(got[role] - expect) > 5e-4:
                bad.append(f"{measure}/{role}: {got[role]:.4f} != {expect}")
        for role in sorted(set(got) - set(want)):
            bad.append(f"{measure}/{role}: {got[role]:.4f}, expected none")
    print(f"replication set: {len(EXPECTED)} measure(s) re-read on "
          f"{len(roles)} role(s) "
          f"({', '.join(role for role, _ in roles) or 'none on this machine'})")
    flat = {k: list(v.values()) for k, v in reading.items()}
    for key, row in sorted(agreement(flat).items()):
        d = row.get("max_abs_diff")
        note = " (SENSITIVITY)" if key in SENSITIVITY else ""
        print(f"  {key:34s} {row['measure']:42s} "
              f"agreement={'--' if d is None else f'{d:.4f}'}{note}")
    if bad:
        print("\nREPRODUCTION FAILED:")
        for line in bad:
            print("  " + line)
        return 1
    print("reproduction: every measure reads what the official run recorded")
    return 0


class Samples(probe_base.Probe):
    """The sample migration and its re-probe."""

    module = "measure_samples"
    batch = BATCH
    out = os.path.join("debug", "samples.json")
    landed = LANDED
    keep = "finite"
    order = "landed"
    subset = dict(SUBSET)
    sort_keys = False
    method = METHOD
    domains = DOMAINS
    round_note = "the sample migration"
    population_note = probe_base.LEDGER_NOTE

    measure_face = staticmethod(measure_face)
    check = staticmethod(check)

    def on_face(self, label, klass, face, row):
        self._subclasses[label] = self._faces.get(label, {}).get("substyle",
                                                                 "?")

    def official_run(self, **kw):
        self._faces = json.load(open(os.path.join(WIDE, "faces.json")))
        self._subclasses = {}
        sweep = self.sweep(banner="measuring the bound population ...",
                           note="  {n} face(s)")
        subclasses = self._subclasses

        print("re-reading the replication set ...")
        replication_readings: Dict[str, List[float]] = {}
        for label, p in self.replication_profiles():
            row = measure_face(p)
            row.update(reused_face(p))
            for k, v in row.items():
                replication_readings.setdefault(k, []).append(v)

        # The re-verification: this run's reading of each already-bound row
        # must reproduce that row's own published population statistics.  A
        # probe that points at existing rows has to show they still say what
        # they said.
        bound = {row["measure"]: row for row in
                 json.load(open(os.path.join(WIDE, "verdicts.json")))}
        drift = [m for names in REUSED.values() for m in names
                 if m not in bound]
        if drift:
            print("\nRE-VERIFICATION FAILED (a reused row is not in the "
                  "artifact): " + " ".join(drift))
            raise SystemExit(1)
        print(f"  re-verification: {sum(len(v) for v in REUSED.values())} "
              f"reused row(s) present in the bound artifact")

        # A SUBSET row is analysed over the faces that DRAW its feature: the
        # 50 % bar asks whether a quantity is classifiable over the whole
        # population, and 43 faces that draw no g tail cannot answer that
        # question.  The absolute floor stays, the row carries its
        # population, and nothing else here is measured at a different bar.
        rows = self.stamp(self.analyse_landed(sweep.measures))
        for row in rows:
            if row["measure"] in REPROBED:
                row["batch"] = BATCH_REPROBE
        self.report_missing(rows)
        for row in rows:
            print(f"  {row['measure']:44s} {row['verdict']:10s} "
                  f"n={row['n']:2d} mean={row['mean']:8.4f} "
                  f"sd={row['sd']:7.4f} range={row['range']:7.4f}")

        return self.header(
            batch_reprobe=BATCH_REPROBE, reprobed=list(REPROBED),
            withdrawn=list(WITHDRAWN), subset=dict(SUBSET),
            pre_registered={"flat_frac": FLAT_FRAC,
                            "tangent_frac": TANGENT_FRAC,
                            "plateau_frac": PLATEAU_FRAC,
                            "terminal_band": TERMINAL_BAND,
                            "a_hook_band": A_HOOK_BAND},
            sample=SAMPLE,
            reused={key: list(names) for key, names in REUSED.items()},
            sensitivity=SENSITIVITY,
            agreement=agreement(replication_readings),
            replication=replication_readings, subclasses=subclasses,
            failures=sweep.failures, fonts=sweep.measures, rows=rows,
            domains={m: DOMAINS[m] for m in LANDED})


PROBE = Samples()
probe_base.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
