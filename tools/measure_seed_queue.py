#!/usr/bin/env python3
"""The ``seed-queue`` rows: the honest unmeasured values, measured.

``observations/observed.yaml`` carries **38** rows of kind ``seed`` -- *an
honest unmeasured value, on the 0.05 grid* -- each pre-registering, in its own
``settles:``, the probe that would settle it.  This tool measures the
twenty-four whose quantity a population outline actually states; the other
fourteen are refused or held out.

WHAT IS INHERITED, NOT RE-INVENTED
----------------------------------
* geometry: ``measure_settling.SettlingProfile.cg()`` (overlap-simplified);
* the centreline recovery: ``ledger-offsets``' ONE rule -- *the midpoint of an
  ink run is that stroke's centreline* -- and a free terminal's centreline end
  is the midpoint of its own cut (``measure_samples._terminal``'s
  ``cut_lo``/``cut_hi``).  The helpers are imported from
  ``tools/measure_ledger_offsets.py`` rather than copied;
* every locator reuses the family its ink twin came from
  (``measure_samples``, ``measure_settling``, ``measure_wide``), so a row and
  its twin differ by the reading and not by the recipe;
* the verdict rule is ``analyze_wide.analyse``'s, unchanged.

THE ONE NEW RULE -- THE CREST RULE
----------------------------------
Six rows are an ``h`` read at a ``v``-EXTREMUM of a stroke (a crest or a
floor).  At an extremum the stroke's tangent is horizontal, so the offset
between its ink boundary and its centreline is PURELY VERTICAL: the ink
extreme and the centreline extreme stand at the same ``h``.  An ink reading
therefore settles an ``axis()`` ``h`` there with no recovery at all.  The same
identity read sideways is why ``s_side_v_over_x_height`` is domain-free: at a
LEFTMOST the tangent is vertical, the offset is horizontal, and the ``v`` is
the same in both domains.

No face is named in this file, in ``METHOD``, or in any aggregate it
publishes.  Per-face readings are reference measurements and go to the
gitignored ``refdata/wide/seed-queue.json``.

    python tools/measure_seed_queue.py --verify   # the per-role table
    python tools/measure_seed_queue.py --check    # reproduction guard
    python tools/measure_seed_queue.py            # -> seed-queue.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import numpy as np

import probe as probe_base                                     # noqa: E402
import measure_settling as ms                                  # noqa: E402
import measure_samples as msam                                 # noqa: E402
import measure_ledger_offsets as mlo                           # noqa: E402
from measure_probe_batch import ProbeProfile                   # noqa: E402
from measure_settling import inner_boxes                       # noqa: E402

ROOT, WIDE, REFDATA = probe_base.ROOT, probe_base.WIDE, probe_base.REFDATA
bound_population = probe_base.bound_population

#: The batch stamp every row this tool lands carries.
BATCH = "seed-queue"

#: Inherited, pre-registered, not tuned here.
MERGE_FACTOR = mlo.MERGE_FACTOR          # 2.5 -- one stroke, or not
SAMPLES = msam.SAMPLES                   # 240
FLAT_FRAC = msam.FLAT_FRAC               # 0.012 -- a plateau's own tolerance
PLATEAU_FRAC = msam.PLATEAU_FRAC         # 0.004 -- an extreme's own plateau
BINOCULAR_EYE_FLOOR = ms.BINOCULAR_EYE_FLOOR   # 0.25
SINGLE_STOREY_A_TOP = ms.SINGLE_STOREY_A_TOP   # 0.75

_W = "own ink width"
_H = "own ink height"
_XH = "x-height"
_CAP = "cap height"
_DESC = "descender depth"


# ==========================================================================
# helpers -- the crest rule, and reading a ring beside its counter
# ==========================================================================

def _crest_h(g, x_lo: float, x_hi: float, sense: str, eps: float
             ) -> Optional[float]:
    """The COLUMN at which the glyph's own ink stands furthest up / down.

    The reported column is the midpoint of the extreme's own PLATEAU -- every
    column within ``eps`` of the extreme -- which is
    ``measure_samples._extreme_at``'s rule turned through ninety degrees: a
    round crest holds its extreme over a range of columns and a flat one over
    a long one, and reporting the first sample that happened to be extreme
    would make the answer depend on the scan's direction.
    """
    cols: List[float] = []
    vals: List[float] = []
    for x in msam._scan(x_lo, x_hi):
        runs = g.v_runs(x)
        if not runs:
            continue
        cols.append(x)
        vals.append(runs[-1][1] if sense == "top" else runs[0][0])
    if not cols:
        return None
    best = max(vals) if sense == "top" else min(vals)
    sel = [c for c, v in zip(cols, vals)
           if (v >= best - eps if sense == "top" else v <= best + eps)]
    return (min(sel) + max(sel)) / 2.0 if sel else None


def _counter_gap(g, x: float, at: float) -> Optional[Tuple[float, float]]:
    """The white gap at column ``x`` that contains height ``at``."""
    runs = g.v_runs(x)
    for i in range(len(runs) - 1):
        if runs[i][1] <= at <= runs[i + 1][0]:
            return runs[i][1], runs[i + 1][0]
    return None


def _counter_crest_h(g, box, sense: str, eps: float) -> Optional[float]:
    """The COLUMN at which a counter's own ceiling / floor is furthest out.

    Used where the stroke's OUTER ink is masked by another stroke (a's arch
    over its bowl, g's tail under its bowl).  By the crest rule the counter's
    apex and the ring's own apex stand at the same ``h``, so the counter is a
    legitimate reading of the waypoint's column and the outer ink is not
    available to be one.
    """
    cl, cb, cr, ct = box
    ym = (cb + ct) / 2.0
    cols: List[float] = []
    vals: List[float] = []
    for x in msam._scan(cl, cr):
        gap = _counter_gap(g, x, ym)
        if gap is None:
            continue
        cols.append(x)
        vals.append(gap[1] if sense == "top" else gap[0])
    if not cols:
        return None
    best = max(vals) if sense == "top" else min(vals)
    sel = [c for c, v in zip(cols, vals)
           if (v >= best - eps if sense == "top" else v <= best + eps)]
    return (min(sel) + max(sel)) / 2.0 if sel else None


def _largest_counter(g):
    boxes = inner_boxes(g)
    if not boxes:
        return None
    return max(boxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))


def _single_storey_g(p) -> Optional[bool]:
    """``measure_settling.m_binocular_g``'s own test, reused verbatim.

    A counter whose floor is above :data:`BINOCULAR_EYE_FLOOR` of the x-height
    and whose ceiling is near the x-line is an EYE; a single-storey g's bowl
    counter runs from 0.10-0.20 to 0.84-0.98 and never qualifies.  Detection
    is by the eye's floor and not by counting closed counters, because three
    faces of the corpus draw a binocular g whose lower loop is OPEN.
    """
    g = p.cg("g")
    if g is None:
        return None
    for b in inner_boxes(g):
        if b[1] > BINOCULAR_EYE_FLOOR * p.xh and b[3] > 0.70 * p.xh:
            return False
    return True


def _ring_run_beside_counter(g, box, sense: str, stem: Optional[float]):
    """The ink run immediately above / below a counter, at its mid-column.

    Returns ``(run, merged)``.  ``merged`` is the separability guard
    (guard 3) and is True when EITHER

    * the run reaches the glyph's own ink extreme -- the ring has run into the
      stroke beyond it and the run's far side is not the ring's; or
    * the run is not ONE STROKE: its extent is more than
      :data:`MERGE_FACTOR` times the face's own lowercase stem.  This is
      guard 2 applied at this read point, and it is the half that does the
      work: a 6 whose arc joins its loop at the loop counter's mid-column
      shows one long run whose far end is the glyph's top, and a 9 whose tail
      passes below its loop shows one long run whose far end is not.
    """
    cl, cb, cr, ct = box
    xm = (cl + cr) / 2.0
    runs = g.v_runs(xm)
    _, y0, _, y1 = g.bounds
    # The run wanted is the one bounding the counter's OWN white at this
    # column, found by the white gap that contains the counter's mid-height.
    # Indexing off the counter's bounding BOX instead is wrong: the
    # bbox edge is the counter's global extreme, which on a round loop occurs
    # at one column only, so at every other column the bounding run starts a
    # fraction of a unit inside the bbox and an `r[0] >= box_top` test finds
    # the NEXT stroke up instead.  (measure_settling.m_binocular_g's `bracket`
    # records the identical mistake and the identical fix.)
    ym = (cb + ct) / 2.0
    idx = None
    for i in range(len(runs) - 1):
        if runs[i][1] <= ym <= runs[i + 1][0]:
            idx = i
            break
    if idx is None:
        return None, False
    if sense == "top":
        run = runs[idx + 1]
        merged = run[1] >= y1 - 1e-6
    else:
        run = runs[idx]
        merged = run[0] <= y0 + 1e-6
    if stem and (run[1] - run[0]) > MERGE_FACTOR * stem:
        merged = True
    return run, merged


# ==========================================================================
# T -- a free end's own centreline
# ==========================================================================

def _lower_left_terminal_cut(p, ch: str, lo_f: float, hi_f: float
                             ) -> Optional[float]:
    """A digit's free lower-left terminal, on the CENTRELINE, over cap height.

    ``measure_samples._three_terminal``'s own locator and band shape -- the
    terminal is the leftmost ink of the lower band, read at its own column --
    and ``ledger-offsets``' own reading of it: the terminal's cut is the ink
    run at that column and the centreline end is the cut's MIDPOINT.  This is
    exactly the recipe ``three_lower_terminal_skeleton_top_over_cap_height``
    landed on, applied to the two digits whose lower terminal the ledger
    already compares with 3's (``three_vs_five_terminal_height_delta``).
    """
    g = p.cg(ch)
    if g is None:
        return None
    _, y0, _, _, w, h = msam._bounds(g)
    t = msam._terminal(g, y0 + lo_f * h, y0 + hi_f * h, "left", w)
    return None if t is None else mlo._cut_mid(t) / p.cap


def p_five_terminal_v(p) -> Optional[float]:
    """5's free lower-left terminal's centreline end, over cap height."""
    return _lower_left_terminal_cut(p, "5", 0.05, 0.38)


def p_nine_terminal_v(p) -> Optional[float]:
    """9's free lower terminal's centreline end, over cap height."""
    return _lower_left_terminal_cut(p, "9", 0.02, 0.35)


def _terminal_cut_centre_h(p, ch: str, lo_f: float, hi_f: float
                           ) -> Optional[float]:
    """An upper-left free terminal's CUT CENTRE column, over the ink width.

    ``measure_settling._lower_left_terminal``'s own ``shear_h_over_ink_width``
    recipe, which is the published reading of exactly this quantity on the
    digits: the terminal is found at its own column, its ink END is taken, and
    the row is the MIDPOINT of the horizontal ink run 2 % of the ink height
    inside that end -- the terminal's cut centre, which is the ``h`` an
    ``axis()`` start node stands at.  The seed's own provenance compares
    against this reading and names it: *"the measured ink centre is 0.117 /
    0.127 / 0.127"*.
    """
    g = p.cg(ch)
    if g is None:
        return None
    x0, y0, _, _, w, h = msam._bounds(g)
    t = msam._terminal(g, y0 + lo_f * h, y0 + hi_f * h, "left", w)
    if t is None:
        return None
    runs = g.h_runs(t["bottom"] + 0.02 * h)
    if not runs:
        return None
    run = runs[0]
    if (run[1] - run[0]) > 0.40 * w:
        return None                    # not the terminal's own run any more
    return ((run[0] + run[1]) / 2.0 - x0) / w


def p_three_upper_terminal_h(p) -> Optional[float]:
    """3's free upper-left terminal's cut centre, over 3's ink width."""
    return _terminal_cut_centre_h(p, "3", 0.62, 0.95)


def p_two_start_h(p) -> Optional[float]:
    """2's free upper-left terminal's cut centre, over 2's ink width.

    ``measure_samples.p_two_upper_terminal_end``'s own band and locator; that
    row reads the terminal's ink BOTTOM and this reads its cut's centre.
    """
    return _terminal_cut_centre_h(p, "2", 0.45, 0.95)


def p_r_arm_v(p) -> Optional[float]:
    """r's arm's free right end, on the centreline, over x-height.

    The arm is the only ink at r's rightmost column above the shoulder's own
    spring, so the terminal is found at that column and the reading is its
    cut's midpoint -- the height the corpus's ``arm.end`` node stands at.
    """
    g = p.cg("r")
    if g is None:
        return None
    _, _, _, _, w, _ = msam._bounds(g)
    t = msam._terminal(g, 0.30 * p.xh, 1.00 * p.xh, "right", w)
    return None if t is None else mlo._cut_mid(t) / p.xh


def _comma_tip(p):
    """``(column, ink bottom)`` of the comma's tail tip, plateau-aware."""
    g = p.cg(",")
    if g is None:
        return None
    x0, y0, x1, y1 = g.bounds
    h = y1 - y0
    col = _crest_h(g, x0, x1, "bottom", PLATEAU_FRAC * h)
    return None if col is None else (g, col)


def p_comma_tip_h(p) -> Optional[float]:
    """The column of the comma's lowest ink, over the mark's ink width.

    The tip is a ``v``-extremum, so by the crest rule its column is the same
    in the ink and centreline domains and this settles the ``axis()`` ``h``
    the corpus's ``tip`` node holds.
    """
    got = _comma_tip(p)
    if got is None:
        return None
    g, col = got
    x0, _, _, _, w, _ = msam._bounds(g)
    return (col - x0) / w


def p_comma_tip_v(p) -> Optional[float]:
    """The comma tip's CENTRELINE depth, over x-height, signed downward.

    The midpoint of the vertical ink run at the tip's own column.
    ``domains.json`` already states that this is the quantity the landed ink
    row cannot: *"the authored tip node sits about half a stroke width inside
    the ink bottom, so ``comma_tip_depth`` is NOT settled by this row"*.
    """
    got = _comma_tip(p)
    if got is None:
        return None
    g, col = got
    mid = mlo._v_mid(g, col, "bottom")
    return None if mid is None else mid / p.xh


def p_t_tail_terminal_skeleton(p) -> Optional[float]:
    """t's returning foot terminal, on the centreline, over x-height.

    ``measure_settling.SettlingProfile._tail``'s own locator, verbatim -- the
    locator its INK twin ``t_tail_terminal_over_x_height`` is produced by:
    the glyph's rightmost ink in the foot band at 0.05 x-height, the ink
    column 0.04 of the ink width inside it, and the run in that column that
    tops out below 0.55 x-height.  The ink twin reports that run's TOP -- *how
    high the tail climbs back up* -- and this reports its MIDPOINT, which is
    the height the corpus's ``tail.end`` node stands at.  Absent where the
    foot has no returning stroke, which is the ink twin's own subject
    population.
    """
    g = p.cg("t")
    st = p.stem_edges("t", 0.55)
    if g is None or st is None or not p.lc_stem:
        return None
    x0, _, x1, _ = g.bounds
    w = x1 - x0
    r = g.h_runs(p.xh * 0.05)
    if not r:
        return None
    far = r[-1][1]
    col = [run for run in g.v_runs(far - 0.04 * w) if run[1] < 0.55 * p.xh]
    if not col:
        return None
    run = max(col, key=lambda t: t[1])
    return ((run[0] + run[1]) / 2.0) / p.xh


# ==========================================================================
# C -- the crest rule: an h at a v-extremum
# ==========================================================================

def p_a_bowl_crown_h(p) -> Optional[float]:
    """The column of a's bowl counter's ceiling apex, over a's ink width.

    a's arch masks the bowl's own outer top, so the counter's ceiling is the
    observable boundary; by the crest rule the two apexes stand at the same
    column.  DOUBLE-STOREY a only: a single-storey a's bowl counter runs to
    0.84-0.89 of the x-height (``SINGLE_STOREY_A_TOP``) and is a different
    letterform, which is the alternate the citing waypoint does not belong to.
    """
    g = p.cg("a")
    if g is None:
        return None
    box = _largest_counter(g)
    if box is None:
        return None
    if box[3] > SINGLE_STOREY_A_TOP * p.xh:
        return None
    x0, _, _, _, w, h = msam._bounds(g)
    col = _counter_crest_h(g, box, "top", PLATEAU_FRAC * h)
    return None if col is None else (col - x0) / w


def _g_bowl_counter(p):
    if _single_storey_g(p) is not True:
        return None
    g = p.cg("g")
    box = _largest_counter(g) if g is not None else None
    return None if box is None else (g, box)


def p_g_bowl_crown_h(p) -> Optional[float]:
    """The column of a single-storey g's bowl counter ceiling apex."""
    got = _g_bowl_counter(p)
    if got is None:
        return None
    g, box = got
    x0, _, _, _, w, h = msam._bounds(g)
    col = _counter_crest_h(g, box, "top", PLATEAU_FRAC * h)
    return None if col is None else (col - x0) / w


def p_g_bowl_bottom_h(p) -> Optional[float]:
    """The column of a single-storey g's bowl counter floor nadir.

    g's tail masks the bowl's own outer floor, so the counter is read for the
    same reason a's is.
    """
    got = _g_bowl_counter(p)
    if got is None:
        return None
    g, box = got
    x0, _, _, _, w, h = msam._bounds(g)
    col = _counter_crest_h(g, box, "bottom", PLATEAU_FRAC * h)
    return None if col is None else (col - x0) / w


def _ink_crest(p, ch: str, sense: str = "top") -> Optional[float]:
    g = p.cg(ch)
    if g is None:
        return None
    x0, _, x1, _, w, h = msam._bounds(g)
    col = _crest_h(g, x0, x1, sense, PLATEAU_FRAC * h)
    return None if col is None else (col - x0) / w


def p_six_arc_crown(p) -> Optional[float]:
    """The column of 6's own ink top, over 6's ink width.

    The arc's crest is unmasked on a 6 -- nothing of the letter stands above
    it -- so the glyph's own ink top IS the arc's.
    """
    return _ink_crest(p, "6")


def p_r_shoulder_crown(p) -> Optional[float]:
    """The column of r's own ink top, over r's ink width.

    The arm ends below the shoulder on every r, so the crest is unmasked.
    """
    return _ink_crest(p, "r")


def p_f_hook_crown_h(p) -> Optional[float]:
    """The column of f's own ink top, over f's ink width.

    The ``v`` twin is the landed ``f_hook_ink_top_over_x_height`` -- *"f's own
    ink top, which is the hook's"*; this is WHERE.
    """
    return _ink_crest(p, "f")


# ==========================================================================
# S -- a stroke's own axis
# ==========================================================================

def p_four_stem_centre(p) -> Optional[float]:
    """The midpoint of 4's stem run below the crossbar, over 4's ink width.

    The recipe ``t_stem_centre_over_ink_width`` and
    ``f_stem_centre_over_ink_width`` already stand on.  Below the crossbar a 4
    shows only its stem, which is the guard: more than one run there means the
    read point is not below the bar and the face is skipped.
    """
    g = p.cg("4")
    if g is None:
        return None
    x0, y0, _, _, w, h = msam._bounds(g)
    y = y0 + 0.12 * h
    runs = g.h_runs(y)
    if len(runs) != 1:
        return None
    run = runs[0]
    if p.lc_stem and (run[1] - run[0]) > MERGE_FACTOR * p.lc_stem:
        return None
    return ((run[0] + run[1]) / 2.0 - x0) / w


def p_four_bar_v(p) -> Optional[float]:
    """The midpoint of 4's crossbar's own vertical run, over cap height.

    ``measure_wide._bar_at_centre``'s recipe -- the thinnest run whose centre
    falls inside the accepted band, cut by a vertical line at a fraction of
    the ink box -- which ``A_bar_centre_over_cap_height`` and
    ``H_bar_centre_over_cap_height`` already stand on.  The cut is at 55 % of
    the ink width: right of where the diagonal meets the bar and left of the
    stem, which the population puts near 0.70.
    """
    g = p.cg("4")
    if g is None:
        return None
    x0, _, x1, _ = g.bounds
    x = x0 + (x1 - x0) * 0.55
    cands = [r for r in g.v_runs(x)
             if 0.10 * p.cap <= (r[0] + r[1]) / 2 <= 0.60 * p.cap]
    if not cands:
        return None
    run = min(cands, key=lambda r: r[1] - r[0])
    return ((run[0] + run[1]) / 2.0) / p.cap


# ==========================================================================
# L -- a ring's own boundary, read beside its counter
# ==========================================================================

def p_six_loop_ink_top(p) -> Optional[float]:
    """The INK top of 6's loop, over cap height.

    At the loop counter's own mid-column, the ink run immediately above the
    counter is the ring's top stroke and the reading is that run's TOP.  INK,
    and the corpus agrees: ``six.yaml`` spells this box side
    ``ink(dof(loop_ink_top))`` and its header says *"a box side is an INK
    extreme"*.  SKIPPED where that run reaches the glyph's own ink top: there
    the loop has run into the arc above it and the run's far side is not the
    loop's boundary.
    """
    g = p.cg("6")
    if g is None:
        return None
    box = _largest_counter(g)
    if box is None:
        return None
    run, merged = _ring_run_beside_counter(g, box, "top", p.lc_stem)
    if run is None or merged:
        return None
    return run[1] / p.cap


def p_nine_loop_floor(p) -> Optional[float]:
    """The CENTRELINE floor of 9's loop, over cap height.

    At the loop counter's own mid-column, the ink run immediately below the
    counter is the ring's floor stroke and the reading is that run's MIDPOINT
    -- ``ledger-offsets``' own rule for a stroke running left-right.
    ``axis``, and the corpus agrees: ``nine.yaml`` spells this box side
    ``axis(dof(loop_floor))``.  SKIPPED where that run reaches the glyph's own
    ink bottom: there the loop has run into the tail.
    """
    g = p.cg("9")
    if g is None:
        return None
    box = _largest_counter(g)
    if box is None:
        return None
    run, merged = _ring_run_beside_counter(g, box, "bottom", p.lc_stem)
    if run is None or merged:
        return None
    return ((run[0] + run[1]) / 2.0) / p.cap


# ==========================================================================
# D -- a departure, a miter, a flank
# ==========================================================================

def _departure_through_a_crossing(g, lo: float, hi: float, eps: float,
                                  stem: float) -> Optional[float]:
    """Where a tracked stem's CENTRELINE leaves its plumb plateau, going up.

    ``ledger-offsets``' ``_departure`` rule and the same ``FLAT_FRAC``
    tolerance, with ONE variation:
    :func:`measure_ledger_offsets._track` STOPS when the run widens past
    ``MERGE_FACTOR``, because a stroke that merges into another has ended.
    A CROSSBAR does not end the stem -- it crosses it -- so a cut on which the
    run is wider than ``MERGE_FACTOR`` times the face's own stem is SKIPPED
    and the track continues, with the plateau still measured from below the
    crossing where the stem is long and clean.
    """
    plateau = None
    out: Optional[float] = None
    seen = 0
    for t in msam._scan(lo, hi, SAMPLES):
        runs = g.h_runs(t)
        if not runs:
            break
        run = max(runs, key=lambda r: r[1] - r[0])
        if (run[1] - run[0]) > MERGE_FACTOR * stem:
            continue                       # the bar crosses here; not the stem
        mid = (run[0] + run[1]) / 2.0
        if plateau is None:
            plateau = mid
        seen += 1
        if abs(mid - plateau) > eps:
            out = t
            break
    return out if seen >= 8 else None


def p_f_turn_v(p) -> Optional[float]:
    """Where f's stem CENTRELINE leaves its plumb plateau, going up.

    The plateau is read from 0.60 x-height -- below the bar, where the stem is
    its own long clean run -- and the track walks up THROUGH the bar to the
    ink top.  The reading is the first sample above the crossing that departs
    from the plateau by more than 0.012 of the ink width, which is the
    tangent point ``f.yaml``'s ``turn`` junction stands at.  A track that
    never departs reports NOTHING.
    """
    g = p.cg("f")
    if g is None or not p.lc_stem:
        return None
    _, _, _, y1, w, _ = msam._bounds(g)
    y = _departure_through_a_crossing(g, 0.60 * p.xh, y1,
                                      FLAT_FRAC * w, p.lc_stem)
    return None if y is None else y / p.xh


def p_z_corner_inboard(p) -> Optional[float]:
    """z's top arm's CENTRELINE reach, over z's own ink width.

    ``ledger-offsets``' ``p_seven_bar_reach`` verbatim, on the same object: a
    horizontal arm whose ink is carried out to the glyph's right edge by the
    top-right MITER, and whose centreline stops half the diagonal's own depth
    inboard of it.  z.yaml's own note says so -- *"the diagonal's lateral ink
    reaches h 1.0 here"* -- while the node it annotates is ``axis()``.
    """
    g = p.cg("z")
    if g is None:
        return None
    x0, _, _, y1, w, h = msam._bounds(g)
    ext = msam._extreme(g, y1 - 0.05 * h, y1 - 0.005 * h, "right")
    if ext is None:
        return None
    run = msam._v_run_containing(g, ext[0] - 0.002 * w, ext[1])
    if run is None:
        return None
    return ((ext[0] - (run[1] - run[0]) / 2.0) - x0) / w


def p_s_side_v(p) -> Optional[float]:
    """The HEIGHT at which s's upper bowl stands furthest left, over x-height.

    ``measure_samples._upper_bowl_inboard``'s own band and locator, reporting
    the height instead of the column, plateau-aware
    (``measure_samples._extreme_at``).  Domain-free by the crest rule read
    sideways: at a leftmost the tangent is vertical, the ink-to-centreline
    offset is horizontal, and the ``v`` is the same in both domains.  The
    ``h`` twin of this waypoint closes ``s_side_control``.
    """
    g = p.cg("s")
    if g is None:
        return None
    _, _, _, _, w, _ = msam._bounds(g)
    ext = msam._extreme_at(g, 0.55 * p.xh, 0.95 * p.xh, "left", w)
    return None if ext is None else ext[1] / p.xh


def p_R_bowl_right(p) -> Optional[float]:
    """The ``h`` of R's bowl CENTRELINE at its own widest, over R's ink width.

    ``ledger-offsets``' ``_flank_track`` over the same band its ``v`` twin
    ``R_bowl_skeleton_widest_v_over_ink_height`` uses -- [the bowl counter's
    floor, the ink top] -- and the track's own furthest-right midpoint.  The
    corpus places both coordinates of ONE waypoint, and the ``v`` closes
    ``R_bowl_widest_control``.
    """
    g = p.cg("R")
    if g is None:
        return None
    x0, y0, _, y1, w, h = msam._bounds(g)
    track = mlo._flank_track(g, y0 + 0.52 * h, y1 - 0.02 * h, "right")
    if not track:
        return None
    best = max(track, key=lambda r: r[1])
    return (best[1] - x0) / w


def p_comma_stroke_h(p) -> Optional[float]:
    """The comma's stroke CENTRELINE at the baseline, over its ink width.

    ``comma.yaml``'s ``fullness`` waypoint stands at ``{h: axis(...),
    v: bottom}`` -- the tail's belly, at the frame's own baseline -- so the
    reading is ``ledger-offsets``' rule at that height: the midpoint of the
    mark's horizontal ink run at ``v = 0``.
    """
    g = p.cg(",")
    if g is None:
        return None
    x0, y0, _, y1, w, _ = msam._bounds(g)
    if not (y0 < 0.0 < y1):
        return None
    mid = mlo._h_mid(g, 0.0, "widest")
    return None if mid is None else (mid - x0) / w


# ==========================================================================
# the table: ledger seed -> landed measure -> probe
# ==========================================================================

PROBES: Tuple[Tuple[str, str, object], ...] = (
    # T -- a free end's own centreline
    ("five_terminal_height", "five_terminal_v_over_cap_height",
     p_five_terminal_v),
    ("nine_terminal_height", "nine_terminal_v_over_cap_height",
     p_nine_terminal_v),
    ("three_upper_terminal_reach", "three_upper_terminal_h_over_ink_width",
     p_three_upper_terminal_h),
    ("two_start_reach", "two_start_h_over_ink_width", p_two_start_h),
    ("r_arm_height", "r_arm_v_over_x_height", p_r_arm_v),
    ("comma_tip_depth", "comma_tip_v_over_x_height", p_comma_tip_v),
    ("comma_tip_reach", "comma_tip_h_over_ink_width", p_comma_tip_h),
    ("t_tail_terminal_height", "t_tail_terminal_skeleton_over_x_height",
     p_t_tail_terminal_skeleton),
    # C -- the crest rule
    ("a_bowl_crown_reach", "a_bowl_crown_h_over_ink_width", p_a_bowl_crown_h),
    ("g_bowl_crown_reach", "g_bowl_crown_h_over_ink_width", p_g_bowl_crown_h),
    ("g_bowl_bottom_centre", "g_bowl_bottom_h_over_ink_width",
     p_g_bowl_bottom_h),
    ("six_arc_crown", "six_arc_crown_over_ink_width", p_six_arc_crown),
    ("r_shoulder_crown", "r_shoulder_crown_over_ink_width",
     p_r_shoulder_crown),
    ("f_hook_crown_reach", "f_hook_crown_h_over_ink_width", p_f_hook_crown_h),
    ("comma_fullness", "comma_stroke_h_over_ink_width", p_comma_stroke_h),
    # S -- a stroke's own axis
    ("four_stem_axis", "four_stem_centre_over_ink_width", p_four_stem_centre),
    ("four_bar_height", "four_bar_v_over_cap_height", p_four_bar_v),
    # L -- a ring beside its counter
    ("six_loop_ink_top", "six_loop_ink_top_over_cap_height",
     p_six_loop_ink_top),
    ("nine_loop_floor", "nine_loop_floor_over_cap_height", p_nine_loop_floor),
    # D -- a departure, a miter, a flank
    ("f_turn_height", "f_turn_v_over_x_height", p_f_turn_v),
    ("z_top_corner_inboard", "z_corner_inboard_over_ink_width",
     p_z_corner_inboard),
    ("s_side_height", "s_side_v_over_x_height", p_s_side_v),
    ("R_bowl_right_reach", "R_bowl_right_over_ink_width", p_R_bowl_right),
)


#: MEASURED BUT NOT LANDED: the probe reads a real quantity, but the quantity
#: is NOT the one the seed places, so no verdict row enters the artifact.
#: Landing it would be a false derivation under a different name; the reading
#: is reported instead.
NOT_LANDED: Dict[str, str] = {
    "a_bowl_crown_h_over_ink_width": (
        "NOT THE SEED'S QUANTITY.  On a double-storey a the bowl's own crest "
        "is NOT SEPARABLE: its outer top is the arch, and the bowl counter's "
        "ceiling -- the only observable boundary -- rises MONOTONICALLY to "
        "the stem, so its apex is the WAIST against the stem and not the "
        "dome.  The dry run reads the apex at the counter's own right edge "
        "on every role that draws a double-storey a, which is the diagnosis "
        "and not a spread.  a.yaml's crest waypoint stands at `v: centre` "
        "and the population's bowl counter tops out within 0.05 of the frame "
        "centre, so the seed's HEIGHT is corroborated while its COLUMN is "
        "not a property any outline states.  a_bowl_crown_reach stays a "
        "seed, and what it waits on is a bowl-vs-arch separation this "
        "probe does not have."),
}

#: every measure this tool LANDS, in the order above
LANDED: Tuple[str, ...] = tuple(m for _s, m, _p in PROBES
                                if m not in NOT_LANDED)

#: every measure this tool READS, landed or not
MEASURED: Tuple[str, ...] = tuple(m for _s, m, _p in PROBES)

#: measure -> the ledger `seed` row it settles
SETTLES: Dict[str, str] = {m: s for s, m, _p in PROBES}

#: rows whose subject population is by construction a SUBSET of the corpus.
#: Each lands through ``analyze_wide``'s relaxed path and says so on the row.
SUBSET: Dict[str, str] = {
    "g_bowl_crown_h_over_ink_width":
        "the faces whose g is SINGLE-STOREY (measure_settling's own eye-floor "
        "test): the complement of the 46 binocular faces the landed "
        "g_link_waist_* rows count",
    "g_bowl_bottom_h_over_ink_width":
        "the same single-storey g population",
    "t_tail_terminal_skeleton_over_x_height":
        "the faces whose t has a returning foot stroke -- the ink twin "
        "t_tail_terminal_over_x_height's own subject population",
    "six_loop_ink_top_over_cap_height":
        "the faces on which 6's loop is SEPARABLE from the arc above it at "
        "the loop counter's own mid-column",
    "nine_loop_floor_over_cap_height":
        "the faces on which 9's loop is SEPARABLE from the tail below it at "
        "the loop counter's own mid-column",
    "a_bowl_crown_h_over_ink_width":
        "the faces whose a is DOUBLE-STOREY (measure_settling's own "
        "SINGLE_STOREY_A_TOP test), which is the alternate the citing "
        "waypoint belongs to",
    "four_stem_centre_over_ink_width":
        "the faces on which 4's stem is its own ink run below the crossbar",
}


# ==========================================================================
# METHOD -- written before the run
# ==========================================================================

METHOD: Dict[str, str] = {
    "round": (
        "The seed queue proper.  observations/observed.yaml carries "
        "38 rows of kind `seed`, an honest unmeasured value on the 0.05 grid, "
        "each pre-registering the probe that would settle it.  This tool "
        "measures the 24 whose quantity a population outline states; 13 are "
        "refused with their reason (10 projection inputs -- `on(<host>, "
        "near: {...})` selects WHICH crossing of a curve a branch roots at, "
        "which is inside the ink; 3 draw a letterform 0 of 68 faces draw) and "
        "1 is held for the aperture-terminal probe."),
    "conventions": (
        "Geometry is SettlingProfile.cg() (always overlap-simplified).  Every "
        "quantity is a within-glyph ratio over the glyph's own ink box or "
        "over the face's own measured x-height / cap height / descender; no "
        "font metric enters otherwise.  Every locator reuses the family its "
        "ink twin came from (measure_samples, measure_settling, "
        "measure_wide), so a row and its twin differ by the READING and not "
        "by the recipe."),
    "centreline": (
        "The recovery is ledger-offsets' one rule, imported and not copied: "
        "THE MIDPOINT OF AN INK RUN IS THAT STROKE'S CENTRELINE, taken "
        "transverse to the stroke, and a free terminal's centreline end is "
        "the midpoint of its own cut (measure_samples._terminal's cut_lo / "
        "cut_hi).  A population face states ink; it does not state a "
        "skeleton and nothing can ask it to."),
    "crest_rule": (
        "THE ONE NEW RULE, and it is a geometric identity rather than a "
        "recovery.  Six rows are an `h` read at a `v`-EXTREMUM of a stroke "
        "(a crest or a floor).  At an extremum the stroke's tangent is "
        "horizontal, so the offset between its ink boundary and its "
        "centreline is PURELY VERTICAL: the ink extreme and the centreline "
        "extreme stand at the SAME `h`.  An ink reading therefore settles an "
        "`axis()` `h` there with no recovery at all, and the domain guard is "
        "satisfied rather than waived.  The same identity read sideways is "
        "why s_side_v_over_x_height is domain-free: at a LEFTMOST the tangent "
        "is vertical, the offset is horizontal, and the `v` is the same in "
        "both domains.  The rule is not tuned and has no constant."),
    "masked_crests": (
        "Where the stroke's OUTER ink is masked by another stroke -- a's arch "
        "over its bowl, g's tail under its bowl -- the COUNTER's ceiling or "
        "floor is read instead.  By the crest rule the counter's apex and the "
        "ring's own apex stand at the same column, so the counter is a "
        "legitimate reading of the waypoint's column and the outer ink is not "
        "available to be one.  Where the crest IS unmasked (6's arc, r's "
        "shoulder, f's hook) the glyph's own ink extreme is read."),
    "rings": (
        "A ring's own boundary is read at its counter's mid-column, as the "
        "ink run immediately above (6) or below (9) the counter.  The reading "
        "is that run's far side for 6 -- six.yaml spells the box side "
        "`ink(dof(loop_ink_top))` and its header says 'a box side is an INK "
        "extreme' -- and that run's MIDPOINT for 9, whose box side nine.yaml "
        "spells `axis(dof(loop_floor))`.  The domain of each row is the "
        "domain its own corpus placement declares."),
    "guard": (
        "By ROLE and by measurement condition, never by name.  A reading is "
        "SKIPPED, and the face counted, when (1) the face does not draw the "
        "feature -- no single-storey g, no double-storey a, no returning t "
        "foot, no descending y tail, no closed loop counter; (2) the run at "
        "the read point is not one stroke (MERGE_FACTOR 2.5x, inherited and "
        "not re-tuned); (3) the feature is not SEPARABLE at the read point -- "
        "for 6 and 9, a ring run that reaches the glyph's own ink extreme has "
        "run into the arc or the tail beyond it and its far side is not the "
        "ring's; (4) the tracked stroke is lost.  analyze_wide's own "
        "admission bar then decides whether a quantity is classifiable at "
        "all -- n >= 8 and n >= 50% of the subject population -- and a row "
        "that does not clear it does not land, which leaves its seed with "
        "the reason."),
    "replication": (
        "tools/replication.py: one medoid per style class, chosen by the "
        "population's own selection rule and addressed by ROLE -- "
        "grotesque-representative, humanist-representative, "
        "geometric-representative, serif-representative -- resolved at run "
        "time from subsets.reference_roles.  --verify prints the per-role "
        "table; --check is the code-drift guard over the published "
        "aggregates and asserts nothing about any individual face."),
    "verdict": (
        "analyze_wide.analyse's, unchanged, with NO statistics of its own: "
        "the same two-sided INVARIANT / BANDED / FREE bar and the same "
        "tolerance table every existing row is judged by."),
    "population": (
        "The 72-face text-face population -- the population "
        "verdicts.json states and `phene-type evidence` binds.  Per-face "
        "readings are reference measurements (BOUNDARIES section 3) and go "
        "to the gitignored refdata/wide/seed-queue.json."),
    "closure_rule": (
        "A SEED CLOSES WHEN THE POPULATION ISOLATES ITS QUANTITY, and the "
        "SIZE OF THE MOVE IS NOT A TEST.  ledger-offsets closed a CONTROL on "
        "two halves -- the population isolates the quantity AND the move is "
        "inside the row's tolerance -- because a control is the authored "
        "value that RENDERS a measured fact and has a construction of its "
        "own to defend.  A seed has none: it is an honest unmeasured value "
        "on the 0.05 grid whose whole warrant is the author's judgement, and "
        "whose settles: is a standing promise to replace it when the "
        "population states the number.  So the test is the first half alone: "
        "the row lands (n >= 8, n >= 50% of its subject population); FREE "
        "needs its own sd inside its own tolerance, BANDED closes as a class "
        "table, INVARIANT as a universal; and the row must state the seed's "
        "own quantity in the seed's own DOMAIN.  The population gate governs "
        "over all of it."),
    "dry_run": (
        "Recorded BEFORE the official run.  Once the method was written "
        "the probe was run on the FOUR-ROLE REPLICATION SET only (--verify: "
        "no population, no artifact), and five locator defects it showed "
        "were fixed before the population was touched.  No constant moved.  "
        "(1) y_tail_terminal_depth needs NO new "
        "row: measure_settling's own settling register converts that seed "
        "through the published font_descender_over_x_height row before "
        "comparing it with y_tail_terminal_over_descender, a conversion "
        "written for this seed, and converted the two agree to about 0.002 -- "
        "so y runs its ladder on the row that exists and the batch is 23 "
        "measurements, not 24.  (2) a_bowl_crown_h_over_ink_width is measured "
        "and NOT LANDED (see not_landed).  (3) the ring-run locator was "
        "indexing off the counter's BOUNDING BOX, which on a round loop is "
        "the counter's extreme at one column only, so at the mid-column the "
        "bounding run starts a fraction inside the bbox and the test found "
        "the next stroke up; it indexes off the white GAP containing the "
        "counter's mid-height instead, which is measure_settling.m_binocular_"
        "g's own identical fix.  (4) guard 3 gained its second half, which is "
        "guard 2 at that read point: a ring run wider than MERGE_FACTOR times "
        "the face's own stem is not one stroke.  (5) A CROSSBAR DOES NOT END "
        "A STEM -- ledger-offsets' _track stops on a merge because a stroke "
        "that merges into another has ended, and f's bar sits at the x-line, "
        "so that rule stopped the turn track at 0.86 x-height on three of the "
        "four roles; a cut on which the run is wider than one stroke is "
        "SKIPPED and the track carries on, with the plateau read from 0.60 "
        "x-height below the crossing."),
    "not_tuned": (
        "Every constant is pre-registered and inherited: MERGE_FACTOR 2.5, "
        "FLAT_FRAC 0.012, PLATEAU_FRAC 0.004, TERMINAL_BAND 0.06, SAMPLES "
        "240, BINOCULAR_EYE_FLOOR 0.25, SINGLE_STOREY_A_TOP 0.75.  This "
        "probe will not tune a tolerance to a number, will not land a row it "
        "cannot use, and will not name a face."),
    "expected_non_landers": (
        "Pre-registered before the run.  (1) six_loop_ink_top_over_cap_height "
        "may have no population at all: on most 6s the loop's ring and the "
        "arc above it are one continuous stroke and guard 3 skips every such "
        "face.  If the row does not clear the bar the finding is that a 6's "
        "loop has no observable top.  (2) "
        "y_tail_terminal_skeleton_over_descender is expected to LAND and to "
        "REFUSE its seed: its ink twin is FREE at -0.5674 with sd 0.1185, "
        "four times its own tolerance.  (3) the two comma rows are the pair "
        "most at risk of a wide spread -- comma_width_over_lc_stem is FREE at "
        "1.6509 +/- 0.2958.  (4) the two g rows are SUBSET rows over the "
        "single-storey faces, ~26 of 72, which clears MIN_N_ABS and not "
        "MIN_N_FRAC.  (5) R_bowl_right_over_ink_width is expected to move its "
        "seed a long way: the ink row reads 0.8897 and the centreline stands "
        "half a stem inboard of it."),
}


# ==========================================================================
# domains
# ==========================================================================

def _d(axis, domain, reference, subject, space, note):
    return {"axis": axis, "cross_subject": False, "domain": domain,
            "note": note, "reference": reference, "space": space,
            "subject": subject}


_CL = ("the midpoint of the ink run across the stroke, i.e. the stroke's own "
       "centreline (LEDGER-OFFSETS §2.1).  ")
_CR = ("at a v-extremum the stroke's tangent is horizontal, so its ink "
       "extreme and its centreline extreme stand at the same h "
       "(SEED-QUEUE §2.2, the crest rule).  ")

DOMAINS: Dict[str, Dict[str, object]] = {
    "five_terminal_v_over_cap_height": _d(
        "v", "v-position", _CAP, "five", "centreline",
        _CL + "5's free lower-left terminal's own cut, read at its leftmost "
        "column; the recipe three_lower_terminal_skeleton_top_over_cap_height "
        "landed on, applied to the digit whose lower terminal the ledger "
        "already compares with 3's"),
    "nine_terminal_v_over_cap_height": _d(
        "v", "v-position", _CAP, "nine", "centreline",
        _CL + "9's free lower terminal's own cut, same recipe and same frame "
        "as five_terminal_v_over_cap_height"),
    "three_upper_terminal_h_over_ink_width": _d(
        "h", "h-position", _W, "three", "centreline",
        _CR + "the column at which 3's free upper-left terminal stands, from "
        "ink-left; the v twin is the landed "
        "three_upper_terminal_ink_bottom_over_cap_height"),
    "two_start_h_over_ink_width": _d(
        "h", "h-position", _W, "two", "centreline",
        _CR + "the column at which 2's free upper-left terminal stands, from "
        "ink-left; the v twin is the landed "
        "two_upper_terminal_end_over_ink_height"),
    "r_arm_v_over_x_height": _d(
        "v", "v-position", _XH, "r", "centreline",
        _CL + "r's arm's free right end, read at the glyph's rightmost "
        "column above the shoulder's spring.  r had no row of any kind in "
        "either population before this batch"),
    "comma_tip_v_over_x_height": _d(
        "v", "v-position", _XH, "comma", "centreline",
        _CL + "the comma tip's centreline depth, signed downward: the "
        "midpoint of the vertical ink run at the tip's own column.  The "
        "landed comma_ink_depth_over_x_height's own note says this is the "
        "quantity it cannot state -- 'the authored tip node sits about half a "
        "stroke width inside the ink bottom'"),
    "comma_tip_h_over_ink_width": _d(
        "h", "h-position", _W, "comma", "centreline",
        _CR + "the column of the comma's lowest ink, from ink-left"),
    "t_tail_terminal_skeleton_over_x_height": _d(
        "v", "v-position", _XH, "t", "centreline",
        _CL + "t's returning foot terminal's own cut, read at the glyph's "
        "rightmost column in the foot band; ink twin "
        "t_tail_terminal_over_x_height, which is how high the tail's INK "
        "climbs back up"),
    "a_bowl_crown_h_over_ink_width": _d(
        "h", "h-position", _W, "a", "centreline",
        _CR + "the column of a's BOWL COUNTER's ceiling apex, from ink-left.  "
        "The counter and not the outer ink, because a's arch masks the "
        "bowl's own top; by the crest rule the two apexes stand at the same "
        "column.  Double-storey a only"),
    "g_bowl_crown_h_over_ink_width": _d(
        "h", "h-position", _W, "g", "centreline",
        _CR + "the column of a SINGLE-STOREY g's bowl counter ceiling apex, "
        "from ink-left"),
    "g_bowl_bottom_h_over_ink_width": _d(
        "h", "h-position", _W, "g", "centreline",
        _CR + "the column of a SINGLE-STOREY g's bowl counter floor nadir, "
        "from ink-left.  The counter and not the outer ink, because g's tail "
        "masks the bowl's own floor"),
    "six_arc_crown_over_ink_width": _d(
        "h", "h-position", _W, "six", "centreline",
        _CR + "the column of 6's own ink top, from ink-left.  Nothing of the "
        "letter stands above the arc, so the glyph's ink top IS the arc's"),
    "r_shoulder_crown_over_ink_width": _d(
        "h", "h-position", _W, "r", "centreline",
        _CR + "the column of r's own ink top, from ink-left.  The arm ends "
        "below the shoulder on every r, so the crest is unmasked"),
    "f_hook_crown_h_over_ink_width": _d(
        "h", "h-position", _W, "f", "centreline",
        _CR + "the column of f's own ink top, from ink-left.  The v twin is "
        "the landed f_hook_ink_top_over_x_height -- 'f's own ink top, which "
        "is the hook's'; this is WHERE"),
    "comma_stroke_h_over_ink_width": _d(
        "h", "h-position", _W, "comma", "centreline",
        _CL + "the comma's stroke centreline at the BASELINE -- the midpoint "
        "of its horizontal ink run at v = 0, from ink-left -- which is the "
        "height comma.yaml's `fullness` waypoint stands at"),
    "four_stem_centre_over_ink_width": _d(
        "h", "h-position", _W, "four", "centreline",
        _CL + "the midpoint of 4's stem run below the crossbar, from "
        "ink-left; the recipe t_stem_centre_over_ink_width and "
        "f_stem_centre_over_ink_width already stand on"),
    "four_bar_v_over_cap_height": _d(
        "v", "v-position", _CAP, "four", "centreline",
        "the midpoint of the crossbar's own ink run, i.e. where the authored "
        "bar centreline lies -- measure_wide._bar_at_centre's recipe, which "
        "A_bar_centre_over_cap_height and H_bar_centre_over_cap_height "
        "already stand on, cut at 55 % of the ink width"),
    "six_loop_ink_top_over_cap_height": _d(
        "v", "v-position", _CAP, "six", "ink",
        "the INK top of 6's loop: at the loop counter's mid-column, the top "
        "of the ink run immediately above the counter.  INK, and six.yaml "
        "agrees -- it spells this box side `ink(dof(loop_ink_top))` and its "
        "header says 'a box side is an INK extreme'.  Faces on which that run "
        "reaches the glyph's own ink top are skipped: there the loop has run "
        "into the arc and the run's far side is not the loop's"),
    "nine_loop_floor_over_cap_height": _d(
        "v", "v-position", _CAP, "nine", "centreline",
        _CL + "the CENTRELINE floor of 9's loop: at the loop counter's "
        "mid-column, the midpoint of the ink run immediately below the "
        "counter.  nine.yaml spells this box side `axis(dof(loop_floor))`.  "
        "Faces on which that run reaches the glyph's ink bottom are skipped"),
    "f_turn_v_over_x_height": _d(
        "v", "v-position", _XH, "f", "centreline",
        _CL + "where f's stem CENTRELINE leaves its plumb plateau going up, "
        "to within 0.012 of the ink width -- ledger-offsets' own plateau "
        "rule and the same tolerance, tracked from 0.75 x-height (clear of "
        "the bar) to the ink top"),
    "z_corner_inboard_over_ink_width": _d(
        "h", "right-reach", _W, "z", "centreline",
        _CL + "z's top arm's centreline reach: its rightmost ink less half "
        "the depth of the vertical run there, which is the miter the "
        "top-right corner carries the ink out through.  "
        "seven_bar_skeleton_reach_over_ink_width's recipe on the same object. "
        " z had no row of any kind in either population before this batch"),
    "s_side_v_over_x_height": _d(
        "v", "v-position", _XH, "s", "centreline",
        "the height at which s's upper bowl stands furthest left, "
        "plateau-aware; the same band and locator the ink row "
        "s_upper_bowl_inboard_over_ink_width uses, reporting the height "
        "instead of the column.  Domain-free by the crest rule read sideways: "
        "at a leftmost the tangent is vertical and the v is the same in both "
        "domains"),
    "R_bowl_right_over_ink_width": _d(
        "h", "right-reach", _W, "R", "centreline",
        _CL + "the h of R's bowl centreline at its own widest, from "
        "ink-left; the h twin of "
        "R_bowl_skeleton_widest_v_over_ink_height, over the same band.  The "
        "corpus places both coordinates of ONE waypoint"),
}


# ==========================================================================
# the run
# ==========================================================================

#: The published AGGREGATES, for --check: n and the three numbers each row
#: states, recomputed from a fresh official run.  No face is named.
EXPECTED_AGGREGATES: Dict[str, Dict[str, float]] = {
    "five_terminal_v_over_cap_height": {
        "n": 72, "mean": 0.1308, "min": -0.1960, "max": 0.2846},
    "nine_terminal_v_over_cap_height": {
        "n": 72, "mean": 0.0778, "min": -0.2666, "max": 0.4401},
    "three_upper_terminal_h_over_ink_width": {
        "n": 66, "mean": 0.1303, "min": 0.0626, "max": 0.2120},
    "two_start_h_over_ink_width": {
        "n": 72, "mean": 0.1151, "min": 0.0435, "max": 0.2291},
    "r_arm_v_over_x_height": {
        "n": 72, "mean": 0.9278, "min": 0.7285, "max": 1.0024},
    "comma_tip_v_over_x_height": {
        "n": 72, "mean": -0.2118, "min": -0.3934, "max": 0.0355},
    "comma_tip_h_over_ink_width": {
        "n": 72, "mean": 0.2068, "min": 0.0104, "max": 0.4125},
    "t_tail_terminal_skeleton_over_x_height": {
        "n": 67, "mean": 0.0774, "min": 0.0459, "max": 0.1398},
    "g_bowl_crown_h_over_ink_width": {
        "n": 26, "mean": 0.5017, "min": 0.4379, "max": 0.5728},
    "g_bowl_bottom_h_over_ink_width": {
        "n": 26, "mean": 0.4990, "min": 0.4205, "max": 0.5451},
    "six_arc_crown_over_ink_width": {
        "n": 72, "mean": 0.6671, "min": 0.4854, "max": 0.9583},
    "r_shoulder_crown_over_ink_width": {
        "n": 72, "mean": 0.7446, "min": 0.3438, "max": 0.9563},
    "f_hook_crown_h_over_ink_width": {
        "n": 72, "mean": 0.7518, "min": 0.5583, "max": 0.9104},
    "comma_stroke_h_over_ink_width": {
        "n": 72, "mean": 0.5986, "min": 0.3705, "max": 0.8248},
    "four_stem_centre_over_ink_width": {
        "n": 72, "mean": 0.7072, "min": 0.6276, "max": 0.7902},
    "four_bar_v_over_cap_height": {
        "n": 71, "mean": 0.3032, "min": 0.1000, "max": 0.5517},
    "six_loop_ink_top_over_cap_height": {
        "n": 71, "mean": 0.6200, "min": 0.5412, "max": 0.6962},
    "nine_loop_floor_over_cap_height": {
        "n": 71, "mean": 0.3936, "min": 0.0178, "max": 0.4763},
    "f_turn_v_over_x_height": {
        "n": 72, "mean": 1.1635, "min": 0.8545, "max": 1.4520},
    "z_corner_inboard_over_ink_width": {
        "n": 72, "mean": 0.9012, "min": 0.1191, "max": 0.9933},
    "s_side_v_over_x_height": {
        "n": 72, "mean": 0.7344, "min": 0.6925, "max": 0.7700},
    "R_bowl_right_over_ink_width": {
        "n": 72, "mean": 0.8061, "min": 0.6252, "max": 0.9141},
}


def measure_face(p) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for _seed, measure, probe in PROBES:
        try:
            v = probe(p)
        except Exception as exc:                              # noqa: BLE001
            p.failures.append(f"{measure}: {type(exc).__name__}: {exc}")
            continue
        if v is not None and np.isfinite(v):
            out[measure] = float(v)
    return out


def replication_profiles():
    return PROBE.replication_profiles()


def _verify() -> int:
    roles = replication_profiles()
    if not roles:
        print("!! the replication set did not load")
        return 1
    reading: Dict[str, Dict[str, float]] = {}
    for role, profile in roles:
        for k, v in measure_face(profile).items():
            reading.setdefault(k, {})[role] = v
    print(f"replication set: {len(roles)} role(s) "
          f"({', '.join(role for role, _ in roles)})")
    for measure in MEASURED:
        got = reading.get(measure, {})
        cells = "  ".join(f"{role.split('-')[0][:4]} "
                          f"{got[role]:+.4f}" if role in got
                          else f"{role.split('-')[0][:4]}   --   "
                          for role, _ in roles)
        print(f"  {measure:48s} {cells}")
    return 0


def check() -> int:
    """Reproduction guard: the published AGGREGATES, recomputed."""
    if not EXPECTED_AGGREGATES:
        print("no pre-registered aggregates recorded yet; run without "
              "--check to produce them")
        return 1
    blob = official_run()
    rows = {r["measure"]: r for r in blob["rows"]}
    bad: List[str] = []
    for measure, want in sorted(EXPECTED_AGGREGATES.items()):
        row = rows.get(measure)
        if row is None:
            bad.append(f"{measure}: did not land this run")
            continue
        for field, expect in sorted(want.items()):
            got = row.get(field)
            if got is None:
                bad.append(f"{measure}/{field}: absent")
            elif field == "n":
                if int(got) != int(expect):
                    bad.append(f"{measure}/n: {got} != {expect}")
            elif abs(float(got) - float(expect)) > 5e-5:
                bad.append(f"{measure}/{field}: {got:.4f} != {expect}")
    print(f"reproduction: {len(EXPECTED_AGGREGATES)} row(s) of aggregates")
    if bad:
        print("\nREPRODUCTION FAILED:")
        for line in bad:
            print("  " + line)
        return 1
    print("reproduction: every aggregate reads what the official run recorded")
    return 0


#: What the census counts, and the measure whose presence counts it.
CENSUS_KEYS = (
    ("single_storey_g", "g_bowl_crown_h_over_ink_width"),
    ("double_storey_a", "a_bowl_crown_h_over_ink_width"),
    ("t_returning_foot", "t_tail_terminal_skeleton_over_x_height"),
    ("six_loop_separable", "six_loop_ink_top_over_cap_height"),
    ("nine_loop_separable", "nine_loop_floor_over_cap_height"),
    ("four_stem_alone", "four_stem_centre_over_ink_width"),
)


class SeedQueue(probe_base.Probe):
    """The seed queue: the rows the ledger's honest unmeasured values name."""

    module = "measure_seed_queue"
    batch = BATCH
    out = "seed-queue.json"
    landed = LANDED
    keep = "finite"
    order = "landed"
    subset = dict(SUBSET)
    no_face_names = True
    sort_keys = False
    method = METHOD
    domains = DOMAINS
    round_note = "the seed queue: the honest unmeasured values, measured"
    population_note = probe_base.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return ProbeProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        for key, measure in CENSUS_KEYS:
            if measure in row:
                self._census[key] += 1

    def official_run(self, **kw):
        self._census = {key: 0 for key, _ in CENSUS_KEYS}
        sweep = self.sweep(banner="measuring the bound population ...")
        census = self._census
        print(f"  {len(sweep)} face(s); "
              + ", ".join(f"{k} {v}" for k, v in census.items()))

        rows = self.stamp(self.analyse_landed(sweep.measures))
        for row in rows:
            row["settles"] = SETTLES[row["measure"]]
        self.report_missing(rows)
        for row in rows:
            print(f"  {row['measure']:48s} {row['verdict']:10s} "
                  f"n={row['n']:2d} mean={row['mean']:+8.4f} "
                  f"sd={row['sd']:7.4f} range={row['range']:7.4f} "
                  f"tol={row['tol']}")

        # the measured-but-not-landed readings, as AGGREGATES, for the record
        not_landed: Dict[str, Dict[str, object]] = {}
        for measure, why in sorted(NOT_LANDED.items()):
            vals = [row[measure] for row in sweep.measures.values()
                    if measure in row]
            entry: Dict[str, object] = {"reason": why, "n": len(vals)}
            if vals:
                entry.update({"mean": float(np.mean(vals)),
                              "sd": (float(np.std(vals, ddof=1))
                                     if len(vals) > 1 else 0.0),
                              "min": float(min(vals)), "max": float(max(vals))})
            not_landed[measure] = entry
            print(f"  {measure:48s} NOT LANDED n={entry['n']} "
                  + (f"mean={entry['mean']:+.4f} sd={entry['sd']:.4f}"
                     if vals else ""))

        return self.header(
            pre_registered={"merge_factor": MERGE_FACTOR,
                            "samples": SAMPLES,
                            "flat_frac": FLAT_FRAC,
                            "plateau_frac": PLATEAU_FRAC,
                            "terminal_band": msam.TERMINAL_BAND,
                            "binocular_eye_floor": BINOCULAR_EYE_FLOOR,
                            "single_storey_a_top": SINGLE_STOREY_A_TOP},
            settles=dict(SETTLES), subset=dict(SUBSET),
            not_landed=not_landed, census=census, failures=sweep.failures,
            fonts=sweep.measures, rows=rows,
            domains={m: DOMAINS[m] for m in LANDED})

    check = staticmethod(check)

    def arguments(self, ap):
        ap.add_argument("--verify", action="store_true",
                        help="the per-role replication table")

    def dispatch(self, args):
        return _verify() if args.verify else None


PROBE = SeedQueue()
probe_base.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
