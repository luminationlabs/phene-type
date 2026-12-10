#!/usr/bin/env python3
"""The ``ledger-offsets`` probe: the SKELETON behind the ink.

A control places a CENTRELINE node while its ``aims_at:`` row reads INK.  The
row that closes such a control is the same feature measured on the
population's skeleton rather than on its ink boundary.  This tool measures
those skeleton rows.

THE ONE RECOVERY RULE
---------------------
A population face states ink.  It does not state a skeleton and nothing can
ask it to.  The recovery used here is the one already in the tree and already
named in the evidence artifact's own vocabulary:

    **the midpoint of an ink run is that stroke's centreline**

which is ``measure_settling.skeleton_defect``'s "approximate medial axis" --
``domains.json``'s own words -- and the rule that artifact already types
``space: centreline`` on its existing rows.  One rule, reused, not
re-invented.

``phene_type.evaluate.skeleton_adapters`` is NOT the adapter here and cannot
be: it reads a ``ResolvedGlyph`` -- *our* skeleton -- and sweeps a nominal pen
back out to ink.  It is the tier-1 gate's instrument, the direction
skeleton -> ink, on our own build.  This probe needs ink -> skeleton on
somebody else's, and a .ttf has no ``ResolvedGlyph``.  Named here so the
choice is a choice and not an omission.

WHAT "ACROSS THE STROKE" MEANS
------------------------------
The midpoint is taken transverse to the stroke that carries the feature, and
the three cases are exhaustive:

* a stroke running LEFT-RIGHT (a bar, a tail's dip, a bowl's floor) -> the
  VERTICAL ink run at that column, ``g.v_runs(x)``;
* a stroke running UP-DOWN (a stem, a bowl's flank, a terminal's shaft) ->
  the HORIZONTAL ink run at that height, ``g.h_runs(y)``;
* a FREE TERMINAL -> the terminal's own cut, the ink run at its extreme
  column, which ``measure_samples._terminal()`` already returns as
  ``cut_lo`` / ``cut_hi``.

FEATURE LOCATION IS NOT RE-INVENTED
-----------------------------------
Every reading reuses its INK TWIN's own locator -- from
``tools/measure_samples.py`` where the ink row came from there, and from
``measure_settling`` / ``measure_probe_batch`` where it did not -- and
substitutes the centreline read for the boundary read AT THE LAST STEP ONLY.
A probe that found its feature by a different route would be measuring a
different thing, and the difference between the two rows would then be the
difference between two recipes rather than between ink and skeleton, which is
the entire quantity this probe exists to state.  For the same reason every
skeleton row stands in EXACTLY the frame its ink twin stands in
(``refdata/wide/domains.json``'s ``reference`` for that row, copied, never
restated): the two rows are subtracted.

    python tools/measure_ledger_offsets.py --verify   # the per-role table
    python tools/measure_ledger_offsets.py --check    # reproduction guard
    python tools/measure_ledger_offsets.py            # -> ledger-offsets.json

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
from measure_probe_batch import ProbeProfile                   # noqa: E402

ROOT, WIDE, REFDATA = probe_base.ROOT, probe_base.WIDE, probe_base.REFDATA
bound_population = probe_base.bound_population

#: The batch stamp every row this tool lands carries.
BATCH = "ledger-offsets"

#: A run wider than this multiple of the tracked run (or of the band's median
#: run width) is not one stroke: a midpoint taken across two merged strokes is
#: not a centreline.  ``measure_samples._terminal()``'s own merge test,
#: generalised and stated once.  PRE-REGISTERED; not tuned.
MERGE_FACTOR = 2.5
#: Samples across a scan band.
SAMPLES = msam.SAMPLES

_W = "own ink width"
_H = "own ink height"
_XH = "x-height"
_CAP = "cap height"
_DESC = "descender depth"


# ==========================================================================
# the one rule, in three directions
# ==========================================================================

def _h_mid(g, y: float, pick: str) -> Optional[float]:
    """The centreline h at height ``y``: the midpoint of one horizontal run."""
    run = msam._run_at(g, y, pick)
    return None if run is None else (run[0] + run[1]) / 2.0


def _v_mid(g, x: float, pick: str) -> Optional[float]:
    """The centreline v at column ``x``: the midpoint of one vertical run."""
    runs = g.v_runs(x)
    if not runs:
        return None
    if pick == "bottom":
        run = runs[0]
    elif pick == "top":
        run = runs[-1]
    else:
        run = max(runs, key=lambda r: r[1] - r[0])
    return (run[0] + run[1]) / 2.0


def _cut_mid(t: Dict[str, float]) -> float:
    """A free terminal's centreline end: the midpoint of its own cut."""
    return (t["cut_lo"] + t["cut_hi"]) / 2.0


def _pick(runs, pick: str):
    if not runs:
        return None
    if pick in ("left", "bottom"):
        return runs[0]
    if pick in ("right", "top"):
        return runs[-1]
    return max(runs, key=lambda r: r[1] - r[0])


def _track(runs_at, lo: float, hi: float, pick: str, n: int = SAMPLES
           ) -> List[Tuple[float, float, float]]:
    """ONE STROKE's centreline, sampled from ``lo`` towards ``hi``.

    ``runs_at(t)`` gives the ink runs on the cut at ``t``; the first cut's
    ``pick``-th run starts the track and every later cut takes the run that
    OVERLAPS the previous one most -- ``measure_samples._terminal`` and
    ``p_G_tangency``'s own discipline, which is what separates a stroke from
    the strokes it passes.  The track STOPS (it does not skip) when

    * no run on the next cut overlaps the tracked one -- the stroke is gone;
    * the overlapping run is wider than :data:`MERGE_FACTOR` times the
      tracked one -- the stroke has merged into another and the midpoint has
      stopped being a centreline.

    Returns ``[(t, midpoint, run extent), ...]`` in scan order.
    """
    out: List[Tuple[float, float, float]] = []
    cur = None
    for t in msam._scan(lo, hi, n):
        runs = runs_at(t)
        if not runs:
            break
        if cur is None:
            run = _pick(runs, pick)
            if run is None:
                break
        else:
            ov = [(min(r[1], cur[1]) - max(r[0], cur[0]), r) for r in runs]
            gain, run = max(ov, key=lambda item: item[0])
            if gain <= 0:
                break
            if (run[1] - run[0]) > MERGE_FACTOR * max(cur[1] - cur[0], 1e-9):
                break
        cur = run
        out.append((t, (run[0] + run[1]) / 2.0, run[1] - run[0]))
    return out


def _mid_track(g, lo: float, hi: float, pick: str, n: int = SAMPLES
               ) -> List[Tuple[float, float, float]]:
    """One stroke's centreline over heights ``lo`` -> ``hi`` (horizontal runs)."""
    return _track(g.h_runs, lo, hi, pick, n)


def _col_track(g, lo: float, hi: float, pick: str, n: int = SAMPLES
               ) -> List[Tuple[float, float, float]]:
    """One stroke's centreline over columns ``lo`` -> ``hi`` (vertical runs)."""
    return _track(g.v_runs, lo, hi, pick, n)


def _flank_track(g, lo: float, hi: float, pick: str, n: int = SAMPLES
                 ) -> List[Tuple[float, float, float]]:
    """A FLANK's centreline over a band: every cut's ``pick``-th run, filtered.

    Where a bowl's side is its own ink run at every height of the band, the
    run wanted is simply the ``pick``-th one and no tracking is needed -- the
    cuts at which the bowl CLOSES (its floor, its crown) show one wide run
    instead, and those are the ones the width filter removes.  The filter is
    the same guard as :func:`_track`'s and the same constant: a run wider than
    :data:`MERGE_FACTOR` times the band's own median run width is not one
    stroke.
    """
    raw: List[Tuple[float, float, float]] = []
    for t in msam._scan(lo, hi, n):
        run = _pick(g.h_runs(t), pick)
        if run is None:
            continue
        raw.append((t, (run[0] + run[1]) / 2.0, run[1] - run[0]))
    if not raw:
        return []
    median = float(np.median([r[2] for r in raw]))
    if median <= 0:
        return raw
    return [r for r in raw if r[2] <= MERGE_FACTOR * median]


def _stem_seed(g, start: float, stop: float, pick: str, n: int = 120
               ) -> Optional[float]:
    """The nearest height to ``start`` at which the stroke is its OWN run.

    A stem is only separable from the letter around it where the counter
    beside it opens, i.e. where the cut shows more than one ink run.  Walking
    from ``start`` towards ``stop``, this is the first such height; tracking
    then runs from there, so the stroke the track follows is the stem and not
    the whole glyph's span.  Where no cut in the search shows two runs the
    stem is never separable on this face and the row has no reading.
    """
    for t in msam._scan(start, stop, n):
        if len(g.h_runs(t)) > 1:
            return t
    return None


def _departure(track, eps: float) -> Optional[float]:
    """Where a tracked centreline leaves its own plumb plateau.

    The plateau's position is the centreline AT THE TRACK'S OWN START, which
    is the ink twin's reference height -- the twin reads its reference edge
    there and this reads the same stroke's midpoint there, so the two
    departures are the same question asked of the two domains.  The answer is
    the first sample that departs from it by more than ``eps``.

    A track that never departs reports NOTHING: the stroke did not turn inside
    the band, which is a reading the row does not have rather than a reading
    at the band's end.  (A ``t`` whose foot is drawn straight is the case that
    makes this matter -- the ink twin has the same property and reports the
    band's end, which is why the two columns are not the same number there.)
    """
    if len(track) < 8:
        return None
    plateau = track[0][1]
    for t, mid, _extent in track:
        if abs(mid - plateau) > eps:
            return t
    return None


# ==========================================================================
# T -- a free terminal's cut-run midpoint
# ==========================================================================

def p_three_lower_terminal(p) -> Optional[float]:
    """3's lower-left free terminal, on the centreline, over cap height.

    Ink twin ``three_lower_terminal_ink_top_over_cap_height``
    (``measure_samples._three_terminal(p, 'lower')``), which reads the
    terminal's ink TOP; this reads its cut's midpoint.
    """
    g = p.cg("3")
    if g is None:
        return None
    _, y0, _, _, w, h = msam._bounds(g)
    t = msam._terminal(g, y0 + 0.05 * h, y0 + 0.38 * h, "left", w)
    return None if t is None else _cut_mid(t) / p.cap


def p_three_upper_terminal(p) -> Optional[float]:
    """3's upper-left free terminal, on the centreline, over cap height."""
    g = p.cg("3")
    if g is None:
        return None
    _, y0, _, _, w, h = msam._bounds(g)
    t = msam._terminal(g, y0 + 0.62 * h, y0 + 0.95 * h, "left", w)
    return None if t is None else _cut_mid(t) / p.cap


def six_upper_terminal_cut(p) -> Optional[Tuple[float, float, float]]:
    """6's upper free terminal: ``(tip column, cut_lo, cut_hi)``.

    **A pre-registered method change.**  The band (``[0.55, 0.98]`` of the
    digit's own ink height), the side, the frame and the final step are the
    ink twin's; what changed is the CANDIDATE SET the extreme column is taken
    over.

    Reading this terminal with ``measure_samples._terminal``, the locator the
    row stating this node's other coordinate uses, returns a row that is
    **bimodal: 16 of 72 readings are not the terminal at all**.  On those
    faces the rightmost ink of the band is the LOOP's right flank, and the
    vertical run there is the loop's LENGTH, not a cut -- 310-675 font units
    against 15-33 on the 56 correct readings.  ``_terminal`` cannot catch it,
    because its merge test runs only from the SECOND tracked column onward and
    the first cut is accepted unconditionally.

    The separating rule, stated before the numbers and never tuned to them:

    1. a column is a candidate only where the run it contributes is a
       terminal's **CUT** and not a stroke's **LENGTH**, and a run is a cut
       when its depth is at most ``MERGE_FACTOR`` times the FACE'S OWN
       lowercase stem -- the merge guard, applied at the first tracked column;
    2. the run at a column is found by the **WHITE GAP** the sampled height
       falls in, exactly as ``measure_seed_queue._ring_run_beside_counter``
       finds a ring's run beside its counter, and never by a bounding-box
       edge: a bbox edge is a global extreme that occurs at ONE column, so at
       every other column it indexes the next stroke instead;
    3. the change is scoped to `six`.  Moving the first-cut guard into
       ``measure_samples._terminal`` would change a locator every landed
       terminal row in the artifact shares, and every one of those rows would
       have to be re-measured with it.

    Returns the tip column too, because ``six_aperture_centre_over_ink_width``
    -- a LANDED row -- reads the same terminal and is re-measured here under
    the same fix.
    """
    g = p.cg("6")
    if g is None or not p.lc_stem:
        return None
    _, y0, _, _, w, h = msam._bounds(g)
    lo, hi = y0 + 0.55 * h, y0 + 0.98 * h
    # one step inside the tip, which is exactly where `_terminal` reads its own
    # first cut (`x_ext - step`, i = 1): at the tip itself every column's run
    # is a sliver of the boundary and no cut at all.
    step = msam.TERMINAL_BAND * w / 12.0
    deepest = MERGE_FACTOR * p.lc_stem
    best = None
    for y in msam._scan(lo, hi):
        x = msam._right(g, y)
        if x is None:
            continue
        run = msam._v_run_containing(g, x - step, y)
        if run is None or (run[1] - run[0]) > deepest:
            continue                  # a stroke's length, not a terminal's cut
        if best is None or x > best[0]:
            best = (x, run[0], run[1])
    return best


def p_six_upper_terminal(p) -> Optional[float]:
    """6's upper free terminal, on the centreline, over cap height.

    The `three` twin above is this row's model: a free terminal's own cut,
    read at its extreme column, midpoint taken.  The frame is CAP HEIGHT,
    because that is the frame the seed's own settling measure
    ``six_aperture_v_over_cap_height`` stands in and the frame the `three`
    twin stands in.  :func:`six_upper_terminal_cut` is the locator and carries
    the rule that separates the terminal from the loop.
    """
    cut = six_upper_terminal_cut(p)
    return None if cut is None else (cut[1] + cut[2]) / 2.0 / p.cap


def p_f_hook_terminal(p) -> Optional[float]:
    """f's hook terminal, on the centreline, over x-height.

    Ink twin ``f_hook_terminal_ink_bottom_over_x_height``
    (``measure_samples.p_f_hook_terminal_bottom``), same band, same locator.
    """
    g = p.cg("f")
    if g is None:
        return None
    _, _, _, y1, w, _ = msam._bounds(g)
    t = msam._terminal(g, 1.05 * p.xh, y1, "right", w)
    return None if t is None else _cut_mid(t) / p.xh


def p_c_lower_terminal(p) -> Optional[float]:
    """c's lower terminal, on the centreline, over x-height.

    The terminal is the RIGHTMOST ink of the bottom third of the letter,
    which on a c is the free end that closes the aperture from below; its own
    cut's midpoint is the height the corpus places the terminal node at.
    """
    g = p.cg("c")
    if g is None:
        return None
    _, y0, _, _, w, h = msam._bounds(g)
    t = msam._terminal(g, y0 + 0.02 * h, y0 + 0.33 * h, "right", w)
    return None if t is None else _cut_mid(t) / p.xh


def p_c_upper_terminal(p) -> Optional[float]:
    """c's upper terminal, on the centreline, over x-height."""
    g = p.cg("c")
    if g is None:
        return None
    _, y0, _, _, w, h = msam._bounds(g)
    t = msam._terminal(g, y0 + 0.67 * h, y0 + 0.98 * h, "right", w)
    return None if t is None else _cut_mid(t) / p.xh


def p_c_aperture_skeleton(p) -> Optional[float]:
    """c's aperture on the CENTRELINE: the gap between the two terminal ends.

    The centreline twin of the bound ``c_aperture_over_x_height``, which is
    the gap between the two terminals' INK faces.  Both stand over x-height.
    """
    lo = p_c_lower_terminal(p)
    hi = p_c_upper_terminal(p)
    return None if lo is None or hi is None else (hi - lo)


def p_l_tail_terminal(p) -> Optional[float]:
    """A tailed l's tail terminal, on the centreline, over x-height.

    Ink twin ``l_tail_terminal_over_x_height``, *how high the tail
    climbs back up*: the terminal's ink top.  This reads the same terminal's
    own cut midpoint.  Subject population: the faces that draw a tailed l,
    which is the ink twin's own population.
    """
    if not _tailed(p):
        return None
    g = p.cg("l")
    if g is None:
        return None
    _, y0, _, _, w, h = msam._bounds(g)
    t = msam._terminal(g, y0, y0 + 0.45 * h, "right", w)
    return None if t is None else _cut_mid(t) / p.xh


# ==========================================================================
# P -- a plateau departure, read on the midpoint track
# ==========================================================================

def p_a_plateau_top(p) -> Optional[float]:
    """Where a's CENTRELINE leaves its plumb plateau, over x-height.

    Ink twin ``a_plateau_top_over_x_height``
    (``measure_samples.p_a_plateau_top``), which walks the RIGHT EDGE up from
    mid x-height and stops when it leaves the stem's own edge by
    ``FLAT_FRAC``.  This walks the stem's own run MIDPOINT by the same rule
    and the same tolerance.
    """
    g = p.cg("a")
    if g is None:
        return None
    _, _, _, _, w, _ = msam._bounds(g)
    # The stem is its own run only where something opens beside it; on a
    # double-storey a the bowl CLOSES around the stem near the bowl's own top,
    # so the seed is searched UPWARD from the twin's reference height to the
    # first cut that shows the stem separately.  On a plumb stem the edge at
    # 0.50 x-height and the edge at the seed are the same edge, which is what
    # makes this the twin's own reference read in the other domain.
    seed = _stem_seed(g, 0.50 * p.xh, 0.95 * p.xh, "right")
    if seed is None:
        return None
    track = _track(g.h_runs, seed, 1.0 * p.xh, "right")
    y = _departure(track, msam.FLAT_FRAC * w)
    return None if y is None else y / p.xh


def p_t_stem_plateau_bottom(p) -> Optional[float]:
    """Where t's stem CENTRELINE leaves its straight run, over x-height.

    Ink twin ``t_stem_plateau_bottom_over_x_height``
    (``measure_samples.p_t_stem_plateau_bottom``), which walks the LEFT EDGE
    down; this walks the stem's run midpoint, same tolerance.
    """
    g = p.cg("t")
    if g is None:
        return None
    _, y0, _, _, w, _ = msam._bounds(g)
    track = _mid_track(g, 0.50 * p.xh, max(y0, 0.0), "left")
    y = _departure(track, msam.FLAT_FRAC * w)
    return None if y is None else y / p.xh


def _tailed(p) -> bool:
    """The tailed-l census, by ``measure_probe_batch``'s own rule."""
    try:
        tail = p._tail("l", 0.50, 0.04)
        g = p.cg("l")
        st = p.stem_edges("l", 0.50)
    except Exception:                                         # noqa: BLE001
        return False
    if not tail or g is None or st is None or not p.lc_stem:
        return False
    base = g.h_runs(p.xh * 0.04)
    if not base:
        return False
    left = (st[0] - base[0][0]) / p.lc_stem
    return (tail["reach_over_lc_stem"] > ms.TAILED_L_REACH
            and tail["reach_over_lc_stem"] - left > ms.TAILED_L_REACH)


def p_l_turn(p) -> Optional[float]:
    """Where a tailed l's stem CENTRELINE turns, over x-height.

    Ink twin ``l_turn_v_over_x_height``
    (``measure_probe_batch.ProbeProfile.p_l``), which walks the LEFT EDGE down
    from 0.60 x-height and reports the first height at which it departs from
    its own plateau median by more than 0.02 x-heights.  This walks the
    stem's run midpoint, same band, same tolerance, same plateau rule.
    """
    if not _tailed(p):
        return None
    g = p.cg("l")
    if g is None:
        return None
    _, y0, _, _, _, _ = msam._bounds(g)
    track = _mid_track(g, 0.60 * p.xh, max(y0, 0.0), "left", n=200)
    y = _departure(track, 0.02 * p.xh)
    return None if y is None else y / p.xh


def p_j_turn(p) -> Optional[float]:
    """Where j's stem CENTRELINE turns, over the face's descender.

    Ink twin ``j_turn_over_descender`` (``tools/measure_j_tail.py``), *where
    the stem's LEFT INK EDGE leaves its plumb plateau*, over the descender and
    positive downward.  This walks the stem's run midpoint by the tailed-l
    rule that ink twin itself cites, and is signed the same way.
    """
    g = p.cg("j")
    if g is None or not p.desc:
        return None
    _, y0, _, _, _, _ = msam._bounds(g)
    # j's turn is BELOW the baseline -- the row is over the DESCENDER -- so
    # the track runs from mid x-height down to the glyph's own ink bottom,
    # which the tailed l's band (which stops at the baseline) does not reach.
    track = _mid_track(g, 0.60 * p.xh, y0, "left", n=240)
    y = _departure(track, 0.02 * p.xh)
    if y is None:
        return None
    return -y / abs(p.desc)


# ==========================================================================
# W -- where the CENTRELINE, not the ink, is furthest out
# ==========================================================================

def _skeleton_widest(g, lo: float, hi: float, pick: str = "right"
                     ) -> Optional[float]:
    """The height at which one stroke's centreline reaches furthest right."""
    track = _flank_track(g, lo, hi, pick)
    if not track:
        return None
    return max(track, key=lambda r: r[1])[0]


def p_R_bowl_widest(p) -> Optional[float]:
    """R's bowl's CENTRELINE widest-at, over R's own ink height.

    Ink twin ``R_bowl_widest_v_over_ink_height``: the furthest
    right INK inside [the bowl counter's floor, the ink top].  An arc peaks
    below its own control and the size of that step is what the control
    ``R_bowl_widest_control`` needs.  The band is the same; the reading is the
    RIGHTMOST run's midpoint, which above the counter's floor is the bowl's
    own stroke and nothing else.
    """
    g = p.cg("R")
    if g is None:
        return None
    _, y0, _, y1, _, h = msam._bounds(g)
    y = _skeleton_widest(g, y0 + 0.52 * h, y1 - 0.02 * h)
    return None if y is None else (y - y0) / h


def p_three_upper_widest(p) -> Optional[float]:
    """3's upper bowl's CENTRELINE widest-at, over the glyph's ink height."""
    g = p.cg("3")
    if g is None:
        return None
    _, y0, _, _, _, h = msam._bounds(g)
    y = _skeleton_widest(g, y0 + 0.55 * h, y0 + 0.98 * h)
    return None if y is None else (y - y0) / h


def p_five_bowl_right(p) -> Optional[float]:
    """5's bowl's CENTRELINE widest-at, over the glyph's ink height."""
    g = p.cg("5")
    if g is None:
        return None
    _, y0, _, _, _, h = msam._bounds(g)
    y = _skeleton_widest(g, y0 + 0.10 * h, y0 + 0.60 * h)
    return None if y is None else (y - y0) / h


def p_two_head_right(p) -> Optional[float]:
    """2's head's CENTRELINE widest-at, over the glyph's ink height."""
    g = p.cg("2")
    if g is None:
        return None
    _, y0, _, _, _, h = msam._bounds(g)
    y = _skeleton_widest(g, y0 + 0.40 * h, y0 + 0.99 * h)
    return None if y is None else (y - y0) / h


# ==========================================================================
# E -- where a stroke's centreline ends or stops
# ==========================================================================

def p_G_bar_inner_end(p) -> Optional[float]:
    """G's bar's CENTRELINE inner end, over G's own ink width.

    Ink twin ``G_bar_inner_end_over_ink_width``
    (``measure_samples.p_G_bar_inner_end``), which reads the LEFT EDGE of the
    bar's own run at the bar's centre height.  The bar runs left-right, so its
    centreline end is that ink end carried inward by half the bar's own
    thickness -- the vertical run at the bar's inner end column, midpoint in
    the direction ACROSS the bar being the bar's centre height, and the end
    itself being where the bar's ink stops less half the bar's own depth.
    """
    bar = msam._G_bar(p)
    g = p.cg("G")
    if bar is None or g is None:
        return None
    x0, _, _, _, w, _ = msam._bounds(g)
    y_centre, top, bottom, inner = bar
    return ((inner + (top - bottom) / 2.0) - x0) / w


def p_seven_bar_reach(p) -> Optional[float]:
    """7's bar's CENTRELINE reach, over 7's own ink width.

    Ink twin ``seven_bar_reach_over_ink_width``
    (``measure_samples.p_seven_bar_reach``), the bar's rightmost ink 2 % of
    the ink height below the top, which the top-right miter carries out to
    1.000 on every face of the population.  The bar's centreline stops at the
    corner node, half the DIAGONAL's own thickness inboard of that miter: the
    reading is the rightmost ink less half the vertical run's depth at the
    column where the bar's ink ends.
    """
    g = p.cg("7")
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


def p_five_bar_reach(p) -> Optional[float]:
    """5's bar's CENTRELINE reach, in units of X-HEIGHT.

    Ink twin ``five_flag_reach_over_x_height``
    (``measure_samples.p_five_bar_reach``) -- same band, same frame (the
    frame ``corpus/digits/five.yaml``'s measurement block declares), the
    rightmost ink less half the bar's own end depth.
    """
    g = p.cg("5")
    if g is None:
        return None
    x0, _, _, y1, w, h = msam._bounds(g)
    ext = msam._extreme(g, y1 - 0.08 * h, y1 - 0.005 * h, "right")
    if ext is None:
        return None
    run = msam._v_run_containing(g, ext[0] - 0.002 * w, ext[1])
    if run is None:
        return None
    return ((ext[0] - (run[1] - run[0]) / 2.0) - x0) / p.xh


def p_three_waist_reach(p) -> Optional[float]:
    """3's waist waypoint on the CENTRELINE, over the glyph's ink width.

    Ink twin ``three_waist_reach_over_ink_width``
    (``measure_samples.p_three_waist_reach``): the waist is the height in the
    middle 30 % of the ink box at which the right edge comes furthest in, and
    the row is the LEFT EDGE's reach there.  The waist's stroke runs
    left-right, so its centreline is the midpoint of the run at that height.
    """
    g = p.cg("3")
    if g is None:
        return None
    x0, y0, _, _, w, h = msam._bounds(g)
    best = None
    for y in msam._scan(y0 + 0.35 * h, y0 + 0.65 * h, 60):
        v = msam._right(g, y)
        if v is None:
            continue
        if best is None or v < best[0]:
            best = (v, y)
    if best is None:
        return None
    mid = _h_mid(g, best[1], "widest")
    return None if mid is None else (mid - x0) / w


def p_s_upper_bowl_inboard(p) -> Optional[float]:
    """s's upper bowl's CENTRELINE stop, over the glyph's ink width.

    Ink twin ``s_upper_bowl_inboard_over_ink_width``
    (``measure_samples._upper_bowl_inboard``): how far inboard of ink-left the
    upper bowl's LEFTMOST INK stops.  The bowl's flank runs up-down there, so
    its centreline is the midpoint of the leftmost run at the same height.
    """
    g = p.cg("s")
    if g is None:
        return None
    x0, _, _, _, w, _ = msam._bounds(g)
    ext = msam._extreme(g, 0.55 * p.xh, 0.95 * p.xh, "left")
    if ext is None:
        return None
    mid = _h_mid(g, ext[1], "left")
    return None if mid is None else (mid - x0) / w


# ==========================================================================
# B -- a centreline's own bottom or centre
# ==========================================================================

def _lowest_centreline(g, span: Tuple[float, float], max_extent: float
                       ) -> Optional[Tuple[float, float]]:
    """``(column, height)`` of the lowest point of ONE stroke's centreline.

    The columns are the INK TWIN'S OWN RUN -- the span of ink the twin reads
    its midpoint across -- walked outward from that run's own middle in both
    directions with :func:`_track`'s overlap discipline, so a serif foot or a
    neighbouring stroke standing at the same depth is never picked up.

    ``max_extent`` is the guard that makes this a CENTRELINE and not a bounding
    box: a vertical run deeper than ``MERGE_FACTOR`` times the face's own
    lowercase stem is a whole STEM seen end-on, not a stroke crossed, and its
    midpoint is half a letter up.  A face whose foot has no such crossing --
    a ``t`` that does not dip below the baseline, so the run at its ink bottom
    IS the stem -- yields nothing, which is the honest reading: it draws no
    waypoint for the row to state.
    """
    if span[1] <= span[0]:
        return None
    mid = (span[0] + span[1]) / 2.0
    seed = _pick(g.v_runs(mid), "bottom")
    if seed is None or (seed[1] - seed[0]) > max_extent:
        # The twin's own run is not a stroke CROSSED at this column -- it is a
        # stem seen end-on.  There is no waypoint here to state.
        return None
    track = [r for r in (_col_track(g, mid, span[0], "bottom", n=80)
                         + _col_track(g, mid, span[1], "bottom", n=80))
             if r[2] <= max_extent]
    if not track:
        return None
    x, v, _extent = min(track, key=lambda r: r[1])
    return x, v


def _lowest_centreline_h(g, span, x0: float, w: float, max_extent: float
                          ) -> Optional[float]:
    got = _lowest_centreline(g, span, max_extent)
    return None if got is None else (got[0] - x0) / w


def p_a_bowl_bottom(p) -> Optional[float]:
    """Where a's bowl CENTRELINE bottoms out, over the ink width.

    Ink twin ``a_bowl_bottom_centre_over_ink_width``
    (``measure_samples.p_a_bowl_bottom_centre``), the midpoint of the run just
    above the glyph's ink bottom.  That is a centreline reading in H at a
    height fixed by the INK; the waypoint the control places is the lowest
    point of the CENTRELINE itself, which stands about half a stroke higher
    and need not share its h.  The reading is the column at which the bowl's
    own vertical-run midpoints are lowest.
    """
    g = p.cg("a")
    if g is None:
        return None
    x0, y0, _, _, w, _ = msam._bounds(g)
    span = msam._run_at(g, y0 + 0.005 * p.xh, "left")
    if span is None:
        return None
    return _lowest_centreline_h(g, span, x0, w,
                                MERGE_FACTOR * p.lc_stem)


def p_a_spur_apex(p) -> Optional[float]:
    """a's spur apex on the CENTRELINE, over the glyph's ink height.

    Ink twin ``a_spur_apex_v_over_ink_height``
    (``measure_samples.p_a_spur_apex``): the LOWEST height at which the foot
    spur reaches its own widest, in the frame ``corpus/lowercase/a.yaml``
    declares (from the glyph's own ink bottom).  Same spur test, same band,
    same frame; the reading is the midpoint of the vertical run at the spur's
    own extreme column, which is where the spur's stroke centre stands.
    """
    g = p.cg("a")
    if g is None or not p.lc_stem:
        return None
    stem = msam._right(g, 0.50 * p.xh)
    if stem is None:
        return None
    _, y0, _, _, w, h = msam._bounds(g)
    ext = msam._extreme(g, y0, y0 + 0.15 * h, "right")
    if ext is None or ext[0] - stem < 0.10 * p.lc_stem:
        return None
    mid = _v_mid(g, ext[0] - 0.002 * w, "bottom")
    return None if mid is None else (mid - y0) / h


def _t_tail_lowest(p) -> Optional[Tuple[float, float]]:
    """``(column, height)`` of the lowest point of t's TAIL centreline.

    The columns are the ink twin's own run: the RIGHTMOST run just above t's
    ink bottom (``measure_samples.p_t_tail_foot_centre``'s own anchor), which
    on a t is the tail's dip below the baseline and neither the stem nor the
    bar.
    """
    g = p.cg("t")
    if g is None:
        return None
    _, y0, _, _, _, _ = msam._bounds(g)
    span = msam._run_at(g, y0 + 0.002 * p.xh, "right")
    return (None if span is None
            else _lowest_centreline(g, span, MERGE_FACTOR * p.lc_stem))


def p_t_tail_bottom(p) -> Optional[float]:
    """t's tail waypoint's v on the CENTRELINE, over x-height.

    Ink twin ``t_tail_ink_bottom_over_x_height``
    (``measure_samples.p_t_tail_ink_bottom``): the glyph's ink bottom, signed
    negative below the baseline.  The waypoint sits one stroke half-width
    above it, and the reading is the lowest midpoint of the tail's own
    vertical runs.
    """
    got = _t_tail_lowest(p)
    return None if got is None else got[1] / p.xh


def p_t_tail_foot_centre(p) -> Optional[float]:
    """The h of t's tail's lowest CENTRELINE point, over the ink width.

    Ink twin ``t_tail_foot_centre_over_ink_width``
    (``measure_samples.p_t_tail_foot_centre``), the midpoint of the run just
    above the glyph's ink bottom -- a centreline reading in H at a height
    fixed by the ink.  The arc waypoint the control places is the lowest point
    of the centreline itself; this is its column.
    """
    g = p.cg("t")
    got = _t_tail_lowest(p)
    if g is None or got is None:
        return None
    x0, _, _, _, w, _ = msam._bounds(g)
    return (got[0] - x0) / w


def _l_tail_waypoint(p) -> Optional[Tuple[float, float]]:
    """A tailed l's tail waypoint on the centreline: ``(h, v)``.

    Ink twin ``l_tail_waypoint_v_over_x_height``
    (``measure_probe_batch.ProbeProfile.p_l``): the tail INK's lowest reach
    right of the stem.  Same columns -- right of the stem's own right edge --
    and the reading is the lowest MIDPOINT rather than the lowest ink.
    """
    if not _tailed(p):
        return None
    g = p.cg("l")
    st = p.stem_edges("l", 0.50)
    if g is None or st is None:
        return None
    x0, _, x1, _, w, _ = msam._bounds(g)
    got = _lowest_centreline(g, (st[1], x1), MERGE_FACTOR * p.lc_stem)
    if got is None:
        return None
    return (got[0] - x0) / w, got[1] / p.xh


def p_l_tail_waypoint_h(p) -> Optional[float]:
    got = _l_tail_waypoint(p)
    return None if got is None else got[0]


def p_l_tail_waypoint_v(p) -> Optional[float]:
    got = _l_tail_waypoint(p)
    return None if got is None else got[1]


# ==========================================================================
# O -- the signed bow the quote's `camber:` actually states
# ==========================================================================

def p_quoteright_bow(p) -> Optional[float]:
    """The right single quote's axis bow over ITS OWN CHORD, SIGNED.

    The shipped ``quoteright_axis_bend_over_ink_width`` is an unsigned
    residual over the mark's ink WIDTH, which is neither the denominator
    ``camber:`` uses nor a direction.  This is
    ``measure_probe_batch``'s ``_bow_over_chord`` family exactly: the axis is
    the run-midpoint centreline over the mark's own ink height, the chord runs
    from its first sampled point to its last, and the number is the largest
    SIGNED perpendicular deviation over the chord's length, positive to the
    LEFT of the direction bottom -> top.
    """
    g = p.cg("’")
    if g is None:
        return None
    _, y0, _, y1, _, h = msam._bounds(g)
    track = _mid_track(g, y0 + 0.05 * h, y1 - 0.05 * h, "widest", n=120)
    if len(track) < 5:
        return None
    ax, ay = track[0][1], track[0][0]
    bx, by = track[-1][1], track[-1][0]
    length = float(np.hypot(bx - ax, by - ay))
    if length <= 0:
        return None
    best = 0.0
    for y, x, _wd in track:
        d = ((bx - ax) * (y - ay) - (by - ay) * (x - ax)) / length
        if abs(d) > abs(best):
            best = d
    return best / length


# ==========================================================================
# the table
# ==========================================================================

#: ``(measure, probe)`` -- one entry per row this probe lands.
PROBES: Tuple[Tuple[str, object], ...] = (
    # T -- a free terminal's cut-run midpoint
    ("three_lower_terminal_skeleton_top_over_cap_height", p_three_lower_terminal),
    ("three_upper_terminal_skeleton_bottom_over_cap_height", p_three_upper_terminal),
    ("six_upper_terminal_skeleton_centre_over_cap_height", p_six_upper_terminal),
    ("f_hook_terminal_skeleton_bottom_over_x_height", p_f_hook_terminal),
    ("c_lower_terminal_skeleton_v_over_x_height", p_c_lower_terminal),
    ("aperture_c_skeleton_over_x_height", p_c_aperture_skeleton),
    ("l_tail_terminal_skeleton_over_x_height", p_l_tail_terminal),
    # P -- a plateau departure on the midpoint track
    ("a_plateau_skeleton_top_over_x_height", p_a_plateau_top),
    ("t_stem_plateau_skeleton_bottom_over_x_height", p_t_stem_plateau_bottom),
    ("l_turn_skeleton_v_over_x_height", p_l_turn),
    ("j_turn_skeleton_over_descender", p_j_turn),
    # W -- where the centreline is furthest out
    ("R_bowl_skeleton_widest_v_over_ink_height", p_R_bowl_widest),
    ("three_upper_skeleton_widest_v_over_ink_height", p_three_upper_widest),
    ("five_bowl_right_skeleton_v_over_ink_height", p_five_bowl_right),
    ("two_head_right_skeleton_v_over_ink_height", p_two_head_right),
    # E -- where a stroke's centreline ends
    ("G_bar_inner_end_skeleton_over_ink_width", p_G_bar_inner_end),
    ("seven_bar_skeleton_reach_over_ink_width", p_seven_bar_reach),
    ("five_bar_skeleton_reach_over_x_height", p_five_bar_reach),
    ("three_waist_skeleton_reach_over_ink_width", p_three_waist_reach),
    ("s_upper_bowl_skeleton_inboard_over_ink_width", p_s_upper_bowl_inboard),
    # B -- a centreline's own bottom or centre
    ("a_bowl_bottom_skeleton_centre_over_ink_width", p_a_bowl_bottom),
    ("a_spur_apex_skeleton_v_over_ink_height", p_a_spur_apex),
    ("t_tail_skeleton_bottom_over_x_height", p_t_tail_bottom),
    ("t_tail_foot_skeleton_centre_over_ink_width", p_t_tail_foot_centre),
    ("l_tail_waypoint_skeleton_h_over_ink_width", p_l_tail_waypoint_h),
    ("l_tail_waypoint_skeleton_v_over_x_height", p_l_tail_waypoint_v),
    # O
    ("quoteright_axis_bow_over_chord_signed", p_quoteright_bow),
)

#: Rows whose subject population is a SUBSET of the 72, with the subset named.
#: Analysed at ``analyze_wide``'s absolute floor and flagged, exactly as
#: ``measure_samples``' subset rows are: the 50 % bar asks whether a quantity
#: is classifiable over the whole population, and a face that does not draw
#: the feature cannot answer that question.
SUBSET: Dict[str, str] = {
    "l_tail_terminal_skeleton_over_x_height": "the faces that draw a tailed l",
    "l_turn_skeleton_v_over_x_height": "the faces that draw a tailed l",
    "l_tail_waypoint_skeleton_h_over_ink_width": "the faces that draw a tailed l",
    "l_tail_waypoint_skeleton_v_over_x_height": "the faces that draw a tailed l",
    "a_spur_apex_skeleton_v_over_ink_height": "the faces that draw a spur on a",
}

#: Rows this probe measures and does not land, each with the reason.
NOT_LANDED: Dict[str, str] = {
    "five_drop_skeleton_slope_h_over_v": (
        "DUPLICATE.  The bound five_drop_slope_h_over_v is already the "
        "least-squares dx/dy of the drop's own run MIDPOINTS and domains.json "
        "already types it space: centreline.  A second name for a measured "
        "quantity is the duplication this suite has refused; the two controls "
        "read the row that exists."),
    "s_terminal_face_skeleton_centre_over_x_height": (
        "DUPLICATE.  The bound s_terminal_face_centre_over_x_height is "
        "already the midpoint of the upper terminal's own cut, typed "
        "space: centreline.  s_terminal_face_control's blocker is not a "
        "missing row: authored at the row's own value the spine's ink leaves "
        "the body box under the humanist genome, which is "
        "terminal-construction work."),
    "four_apex_h_over_frame": (
        "NOT A POPULATION PROPERTY.  A BODY FRAME is the genome's box; no "
        ".ttf states one, and the offset four_apex_h_over_ink_width's neutral "
        "wants is four.yaml's own body map -- corpus and genome, not "
        "population.  Forcing it onto the population would be measuring a "
        "quantity the population does not have."),
    "six_upper_terminal_skeleton_centre_over_cap_height": (
        "REFUSED ON ITS OWN NUMBERS.  The row was pre-registered and run; "
        "it is BIMODAL and 16 of the 72 readings are NOT the terminal.  A "
        "skeleton row must reuse its ink twin's own locator, and the "
        "only locator this node has is the one that states its OTHER "
        "coordinate (measure_samples.p_six_aperture_centre: the rightmost ink "
        "of the band [0.55, 0.98] of the digit's own ink height).  That band "
        "contains the LOOP's top on many faces -- the bound "
        "six_loop_ink_top_over_cap_height reads 0.6200 of cap -- so on those "
        "faces the band's rightmost ink is the loop's right flank and the "
        "vertical run there is the loop's LENGTH, not a terminal's cut.  The "
        "cut depths say so without ambiguity: 15-33 font units on the 56 "
        "correct readings against 310-675 on the 16 wrong ones, and the two "
        "groups sit at 0.73-0.99 and 0.30-0.36 of cap with nothing between "
        "them.  The pre-registered merge guard is exactly this condition, "
        "but measure_samples._terminal applies its "
        "merge test only from the SECOND tracked column onward -- the first "
        "cut is accepted unconditionally.  Implementing the guard on the "
        "first cut is a change to a locator EVERY landed terminal row in the "
        "artifact shares, so every one of those rows would have to be "
        "re-measured with it; raising the band instead would be tuning a "
        "method to a number after seeing it, which pre-registration forbids.  "
        "six_aperture_height therefore stays a seed.  "
        "RE-RUN AND REFUSED AGAIN on a METHOD CHANGE PRE-REGISTERED BEFORE "
        "THE RUN: the extreme "
        "is now taken only over columns whose own run is a terminal's CUT and "
        "not a stroke's LENGTH -- the merge guard's test (depth <= "
        "MERGE_FACTOR x the face's own lowercase stem) applied at the FIRST "
        "tracked column, with "
        "the run found by the white gap the sampled height falls in.  It "
        "WORKS AND IT IS NOT ENOUGH: the wrong readings fall 16 -> 9 and the "
        "largest gap between consecutive sorted readings falls 0.3711 -> "
        "0.2154 of cap, but the row is STILL BIMODAL -- nine faces read "
        "0.4466-0.5132 against the other 63 at 0.7286-1.0445, "
        "and their runs are 1.7-2.2 x their own stem, inside a guard "
        "pre-registered at 2.5.  The pre-registered closure rule asked for "
        "unimodality at the row's own tolerance (0.03) and the answer is "
        "0.2154, seven tolerances, so the row does not land and the seed "
        "stands.  Lowering the factor to the 1.5 that WOULD separate these "
        "two groups is tuning a constant to a number after seeing it, which "
        "is the same refusal as raising the band.  The locator is kept "
        "because the refusal is now reproducible at these numbers."),
}


#: The rows this probe lands.  A measure may be probed and NOT landed -- its
#: per-face readings are still taken, so the refusal is reproducible and its
#: distribution is in the (gitignored) sidecar -- and ``NOT_LANDED`` carries
#: the reason.
LANDED: Tuple[str, ...] = tuple(m for m, _ in PROBES if m not in NOT_LANDED)


# ==========================================================================
# domains
# ==========================================================================

def _d(axis, domain, reference, subject, note):
    return {"axis": axis, "cross_subject": False, "domain": domain,
            "note": note, "reference": reference, "space": "centreline",
            "subject": subject}


_SKEL = ("the midpoint of the ink run across the stroke, i.e. the stroke's "
         "own centreline (LEDGER-OFFSETS §2.1).  ")

DOMAINS: Dict[str, Dict[str, object]] = {
    "three_lower_terminal_skeleton_top_over_cap_height": _d(
        "v", "v-position", _CAP, "three",
        _SKEL + "The free lower-left terminal's own CUT, read at its leftmost "
        "column: the ink twin three_lower_terminal_ink_top_over_cap_height is "
        "the same terminal's ink TOP, and the two differ by half the "
        "terminal's own depth plus whatever the cut's angle adds"),
    "three_upper_terminal_skeleton_bottom_over_cap_height": _d(
        "v", "v-position", _CAP, "three",
        _SKEL + "the free upper-left terminal's own cut; ink twin "
        "three_upper_terminal_ink_bottom_over_cap_height"),
    "six_upper_terminal_skeleton_centre_over_cap_height": _d(
        "v", "v-position", _CAP, "six",
        _SKEL + "the upper free terminal's own CUT, read at its rightmost "
        "column in the upper half of the digit -- the same locator "
        "six_aperture_centre_over_ink_width uses for this node's h, which is "
        "already `space: centreline`.  This row is that node's v, and the two "
        "together place corpus/digits/six.yaml's aperture `start`.  There is "
        "no ink twin to subtract: the landed six_terminal_height_over_ink_"
        "height stands over the digit's own ink height, not over cap"),
    "f_hook_terminal_skeleton_bottom_over_x_height": _d(
        "v", "v-position", _XH, "f",
        _SKEL + "the hook terminal's own cut, read at its rightmost column "
        "above the x-line; ink twin f_hook_terminal_ink_bottom_over_x_height"),
    "c_lower_terminal_skeleton_v_over_x_height": _d(
        "v", "v-position", _XH, "c",
        _SKEL + "c's lower free terminal's own cut, read at the rightmost "
        "column of the bottom third.  This is the node "
        "c_lower_terminal_control places; the bound c_aperture_over_x_height "
        "is a GAP between two terminals and cannot settle one of them"),
    "aperture_c_skeleton_over_x_height": _d(
        "v", "length", _XH, "c",
        _SKEL + "the gap between c's two terminals' CENTRELINE ends -- the "
        "centreline twin of the bound c_aperture_over_x_height, which is the "
        "gap between their ink faces"),
    "l_tail_terminal_skeleton_over_x_height": _d(
        "v", "v-position", _XH, "l",
        _SKEL + "the tail terminal's own cut on a tailed l; ink twin "
        "l_tail_terminal_over_x_height, which is how high the tail's INK "
        "climbs back up"),
    "a_plateau_skeleton_top_over_x_height": _d(
        "v", "v-position", _XH, "a",
        _SKEL + "how far up a's stem CENTRELINE holds its plumb run before "
        "the arch curls left, to within 0.012 of the ink width -- the ink "
        "twin a_plateau_top_over_x_height's own tolerance, applied to the "
        "midpoint track instead of to the right edge"),
    "t_stem_plateau_skeleton_bottom_over_x_height": _d(
        "v", "v-position", _XH, "t",
        _SKEL + "how far down t's stem CENTRELINE holds its straight run; ink "
        "twin t_stem_plateau_bottom_over_x_height, same tolerance"),
    "l_turn_skeleton_v_over_x_height": _d(
        "v", "v-position", _XH, "l",
        _SKEL + "the height at which a tailed l's stem CENTRELINE leaves its "
        "plumb plateau; ink twin l_turn_v_over_x_height reads the left EDGE, "
        "same band and same 0.02 x-height tolerance"),
    "j_turn_skeleton_over_descender": _d(
        "v", "v-position", _DESC, "j",
        _SKEL + "where j's stem CENTRELINE turns, over the face's descender "
        "and positive downward; ink twin j_turn_over_descender reads the left "
        "edge.  An ink tangent point sits below the centreline node that "
        "produces it, and this row is how far"),
    "R_bowl_skeleton_widest_v_over_ink_height": _d(
        "v", "v-position", _H, "R",
        _SKEL + "the height at which the BOWL'S CENTRELINE reaches furthest "
        "right, over the glyph's own ink height; ink twin "
        "R_bowl_widest_v_over_ink_height.  An arc peaks below its own control "
        "and this row is where"),
    "three_upper_skeleton_widest_v_over_ink_height": _d(
        "v", "v-position", _H, "three",
        _SKEL + "3's upper bowl's centreline widest-at; ink twin "
        "three_upper_widest_v_over_ink_height"),
    "five_bowl_right_skeleton_v_over_ink_height": _d(
        "v", "v-position", _H, "five",
        _SKEL + "5's bowl's centreline widest-at; ink twin "
        "five_bowl_right_extreme_v_over_ink_height"),
    "two_head_right_skeleton_v_over_ink_height": _d(
        "v", "v-position", _H, "two",
        _SKEL + "2's head's centreline widest-at; ink twin "
        "two_head_right_extreme_v_over_ink_height"),
    "G_bar_inner_end_skeleton_over_ink_width": _d(
        "h", "h-position", _W, "G",
        _SKEL + "where G's bar's CENTRELINE stops on the inside: the bar's "
        "ink end carried inboard by half the bar's own depth, the bar running "
        "left-right.  Ink twin G_bar_inner_end_over_ink_width"),
    "seven_bar_skeleton_reach_over_ink_width": _d(
        "h", "right-reach", _W, "seven",
        _SKEL + "7's bar's centreline reach: the bar's rightmost ink less "
        "half the depth of the vertical run there, which is the miter the "
        "top-right corner carries the ink out through.  Ink twin "
        "seven_bar_reach_over_ink_width is INVARIANT at 1.000 on every face, "
        "which is exactly why the control needed this row"),
    "five_bar_skeleton_reach_over_x_height": _d(
        "h", "right-reach", _XH, "five",
        _SKEL + "5's bar's centreline reach, in the x-height frame "
        "corpus/digits/five.yaml declares; ink twin five_flag_reach_over_x_height"),
    "three_waist_skeleton_reach_over_ink_width": _d(
        "h", "h-position", _W, "three",
        _SKEL + "the waist waypoint on 3's centreline, at the height the ink "
        "twin three_waist_reach_over_ink_width finds the waist (the right "
        "edge's furthest-in point in the middle 30 %)"),
    "s_upper_bowl_skeleton_inboard_over_ink_width": _d(
        "h", "h-position", _W, "s",
        _SKEL + "where s's upper bowl's CENTRELINE stops, at the height its "
        "ink is furthest left; ink twin s_upper_bowl_inboard_over_ink_width "
        "is an ink INSET, a different quantity, which is why the range rule "
        "failed on it"),
    "a_bowl_bottom_skeleton_centre_over_ink_width": _d(
        "h", "h-position", _W, "a",
        _SKEL + "the column at which a's bowl CENTRELINE is lowest.  The ink "
        "twin a_bowl_bottom_centre_over_ink_width is a run midpoint at a "
        "height the INK fixes; the waypoint the control places is the lowest "
        "point of the centreline itself"),
    "a_spur_apex_skeleton_v_over_ink_height": _d(
        "v", "v-position", _H, "a",
        _SKEL + "the spur's own stroke centre at its widest column, in the "
        "frame corpus/lowercase/a.yaml's measurement block declares (from the "
        "glyph's own ink bottom); ink twin a_spur_apex_v_over_ink_height"),
    "t_tail_skeleton_bottom_over_x_height": _d(
        "v", "v-position", _XH, "t",
        _SKEL + "the lowest point of t's tail CENTRELINE, signed negative "
        "below the baseline; ink twin t_tail_ink_bottom_over_x_height is the "
        "glyph's ink bottom, one stroke half-width below it"),
    "t_tail_foot_skeleton_centre_over_ink_width": _d(
        "h", "h-position", _W, "t",
        _SKEL + "the column of that lowest centreline point; ink twin "
        "t_tail_foot_centre_over_ink_width is a run midpoint at a height the "
        "ink fixes"),
    "l_tail_waypoint_skeleton_h_over_ink_width": _d(
        "h", "h-position", _W, "l",
        _SKEL + "the column at which a tailed l's tail CENTRELINE is lowest, "
        "right of the stem's own right edge; ink twin "
        "l_tail_waypoint_h_over_ink_width is the tail's ink centre at the "
        "baseline, a height the ink fixes"),
    "l_tail_waypoint_skeleton_v_over_x_height": _d(
        "v", "v-position", _XH, "l",
        _SKEL + "that lowest centreline point's height, signed negative below "
        "the baseline; ink twin l_tail_waypoint_v_over_x_height is the tail "
        "INK's lowest reach right of the stem"),
    "quoteright_axis_bow_over_chord_signed": _d(
        "none", "length-ratio", "the axis's own chord", "quoteright",
        _SKEL + "the largest SIGNED perpendicular deviation of the mark's "
        "run-midpoint axis from the chord between its first and last sampled "
        "points, over that chord's length; positive is left of the direction "
        "bottom -> top.  measure_probe_batch's _bow_over_chord family "
        "exactly.  The bound quoteright_axis_bend_over_ink_width is an "
        "UNSIGNED residual over the mark's ink WIDTH, which is neither the "
        "denominator camber: uses nor a direction"),
}


# ==========================================================================
# METHOD -- pre-registered, committed before the official run
# ==========================================================================

METHOD: Dict[str, str] = {
    "purpose": (
        "The `ledger-offsets` queue: 22 pending controls and 6 pending "
        "neutrals whose quantity is a CENTRELINE and whose row reads INK.  "
        "This probe measures the same features on the population's skeleton "
        "so the ledger has a row to read."),
    "recovery": (
        "THE ONE RULE: the midpoint of an ink run is that stroke's "
        "centreline.  That is measure_settling.skeleton_defect's approximate "
        "medial axis -- domains.json's own words -- and the rule that "
        "artifact already types `space: centreline` on its existing rows.  "
        "No second rule and no third adapter.  "
        "phene_type.evaluate.skeleton_adapters is NOT used and cannot be: it "
        "reads a ResolvedGlyph (OUR skeleton) and sweeps a nominal pen back "
        "out to ink -- the tier-1 gate's instrument, the opposite direction, "
        "and a .ttf has no ResolvedGlyph."),
    "transverse": (
        "The midpoint is taken ACROSS the stroke that carries the feature, "
        "and the three cases are exhaustive: a stroke running left-right "
        "(a bar, a tail's dip, a bowl's floor) -> the VERTICAL run at that "
        "column; a stroke running up-down (a stem, a bowl's flank, a "
        "terminal's shaft) -> the HORIZONTAL run at that height; a FREE "
        "TERMINAL -> the terminal's own cut, the ink run at its extreme "
        "column, which measure_samples._terminal() already returns as "
        "cut_lo / cut_hi."),
    "locators": (
        "Feature location is NOT re-invented.  Every reading reuses its INK "
        "TWIN's own locator and substitutes the centreline read for the "
        "boundary read AT THE LAST STEP ONLY, and stands in EXACTLY the frame "
        "its ink twin stands in (domains.json's `reference` for that row, "
        "copied).  The two rows are subtracted, so a different recipe or a "
        "different frame would be an error the size of the answer."),
    "geometry": (
        "SettlingProfile.cg() -- the overlap-simplified outline, as in every "
        "other probe in this suite."),
    "guard": (
        "A reading is skipped, and the face counted, when (1) the face does "
        "not DRAW the feature -- no tailed l, no spur on a -- in which case "
        "the row's subject population is a SUBSET of its ink twin's and says "
        "so; (2) the run at the read point is NOT ONE STROKE: a run wider "
        "than MERGE_FACTOR = 2.5 x the band's median run width is two strokes "
        "merged and its midpoint is not a centreline "
        "(measure_samples._terminal's own merge test, generalised); (3) the "
        "tracked stroke is lost to interval-overlap tracking.  No face is "
        "named anywhere in this tool; the only file that names a face is "
        "refdata/fonts.yaml, reached through "
        "phene_type.fonts.population_faces()."),
    "replication": (
        "tools/replication.py -- one medoid per style class, chosen by the "
        "population's own selection rule and addressed by ROLE "
        "(grotesque-representative, humanist-representative, "
        "geometric-representative, serif-representative), resolved at run "
        "time from subsets.reference_roles.  --verify prints the per-role "
        "table; --check is a code-drift guard over published AGGREGATES and "
        "asserts nothing about any individual face."),
    "verdict": (
        "analyze_wide.analyse's, unchanged and with no statistics of its own: "
        "the same two-sided INVARIANT / BANDED / FREE bar and the same "
        "tolerance table every one of the artifact's existing rows is judged "
        "by.  A row that does not clear the admission bar (n >= 8 and n >= "
        "50 % of its subject population) DOES NOT LAND, which leaves its "
        "control pending with the reason."),
    "population": (
        "The bound 72-face text-face population, which is the "
        "population verdicts.json states and the evidence checker binds.  "
        "Per-face readings are unpublished reference measurements and go to "
        "the gitignored "
        "refdata/wide/ledger-offsets.json."),
    "refusals": (
        "Three measures the queue named are PRE-REGISTERED AS NOT LANDED, "
        "with the reason, before the run: five_drop_skeleton_slope_h_over_v "
        "and s_terminal_face_skeleton_centre_over_x_height are DUPLICATES of "
        "bound rows domains.json already types `space: centreline`, and "
        "four_apex_h_over_frame is not a property any .ttf has (a BODY FRAME "
        "is the genome's box).  See NOT_LANDED."),
}


# ==========================================================================
# the run
# ==========================================================================

#: Per-role readings of the official run, for ``--check``.  Filled in by the
#: official run and thereafter the reproduction guard.
EXPECTED: Dict[str, Dict[str, float]] = {}

#: Population AGGREGATES the official run published, asserted by ``--check``.
#: No face is named: every entry is (n, mean, min, max) to 4 dp.
EXPECTED_AGGREGATES: Dict[str, Dict[str, float]] = {
    "G_bar_inner_end_skeleton_over_ink_width": {
        "n": 69, "mean": 0.6285, "min": 0.5116, "max": 0.7216},
    "R_bowl_skeleton_widest_v_over_ink_height": {
        "n": 72, "mean": 0.7223, "min": 0.6580, "max": 0.7692},
    "a_bowl_bottom_skeleton_centre_over_ink_width": {
        "n": 72, "mean": 0.3842, "min": 0.2921, "max": 0.5164},
    "a_plateau_skeleton_top_over_x_height": {
        "n": 51, "mean": 0.7630, "min": 0.5042, "max": 0.8542},
    "a_spur_apex_skeleton_v_over_ink_height": {
        "n": 51, "mean": 0.0883, "min": 0.0145, "max": 0.1585},
    "aperture_c_skeleton_over_x_height": {
        "n": 72, "mean": 0.6131, "min": 0.3441, "max": 0.8921},
    "c_lower_terminal_skeleton_v_over_x_height": {
        "n": 72, "mean": 0.2029, "min": 0.0660, "max": 0.3291},
    "f_hook_terminal_skeleton_bottom_over_x_height": {
        "n": 72, "mean": 1.4107, "min": 1.2767, "max": 1.7533},
    "five_bar_skeleton_reach_over_x_height": {
        "n": 72, "mean": 0.7824, "min": 0.6275, "max": 1.0182},
    "five_bowl_right_skeleton_v_over_ink_height": {
        "n": 72, "mean": 0.3275, "min": 0.2792, "max": 0.4083},
    "j_turn_skeleton_over_descender": {
        "n": 71, "mean": 0.4589, "min": 0.2023, "max": 0.6514},
    "l_tail_terminal_skeleton_over_x_height": {
        "n": 13, "mean": 0.0618, "min": 0.0014, "max": 0.1413},
    "l_tail_waypoint_skeleton_h_over_ink_width": {
        "n": 13, "mean": 0.8747, "min": 0.6380, "max": 0.9976},
    "l_tail_waypoint_skeleton_v_over_x_height": {
        "n": 13, "mean": 0.0412, "min": -0.0004, "max": 0.0746},
    "l_turn_skeleton_v_over_x_height": {
        "n": 13, "mean": 0.1405, "min": 0.0810, "max": 0.2040},
    "quoteright_axis_bow_over_chord_signed": {
        "n": 72, "mean": -0.1505, "min": -0.3153, "max": 0.0639},
    "s_upper_bowl_skeleton_inboard_over_ink_width": {
        "n": 72, "mean": 0.1447, "min": 0.0986, "max": 0.1951},
    "seven_bar_skeleton_reach_over_ink_width": {
        "n": 72, "mean": 0.9386, "min": 0.2195, "max": 0.9970},
    "t_stem_plateau_skeleton_bottom_over_x_height": {
        "n": 66, "mean": 0.1877, "min": 0.1167, "max": 0.2604},
    "t_tail_foot_skeleton_centre_over_ink_width": {
        "n": 65, "mean": 0.7005, "min": 0.5330, "max": 0.9145},
    "t_tail_skeleton_bottom_over_x_height": {
        "n": 65, "mean": 0.0491, "min": 0.0194, "max": 0.0788},
    "three_lower_terminal_skeleton_top_over_cap_height": {
        "n": 72, "mean": 0.1412, "min": -0.2067, "max": 0.2830},
    "three_upper_skeleton_widest_v_over_ink_height": {
        "n": 72, "mean": 0.7727, "min": 0.7238, "max": 0.9101},
    "three_upper_terminal_skeleton_bottom_over_cap_height": {
        "n": 72, "mean": 0.8043, "min": 0.4993, "max": 0.9588},
    "three_waist_skeleton_reach_over_ink_width": {
        "n": 72, "mean": 0.4979, "min": 0.3500, "max": 0.6228},
    "two_head_right_skeleton_v_over_ink_height": {
        "n": 72, "mean": 0.7243, "min": 0.6876, "max": 0.7638},
}


def measure_face(p) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for measure, probe in PROBES:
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
    for measure in LANDED:
        got = reading.get(measure, {})
        cells = "  ".join(f"{role.split('-')[0][:4]} "
                          f"{got[role]:+.4f}" if role in got
                          else f"{role.split('-')[0][:4]}   --   "
                          for role, _ in roles)
        print(f"  {measure:56s} {cells}")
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


class LedgerOffsets(probe_base.Probe):
    """The skeleton behind the ink: the centreline rows the ledger needs."""

    module = "measure_ledger_offsets"
    batch = BATCH
    out = "ledger-offsets.json"
    landed = LANDED
    keep = "finite"
    order = "landed"
    subset = dict(SUBSET)
    no_face_names = True
    sort_keys = False
    method = METHOD
    domains = DOMAINS
    round_note = "the ledger-offsets batch"
    population_note = probe_base.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return ProbeProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        if "l_turn_skeleton_v_over_x_height" in row:
            self._census["tailed_l"] += 1
        if "a_spur_apex_skeleton_v_over_ink_height" in row:
            self._census["a_spur"] += 1

    def official_run(self, **kw):
        self._census = {"tailed_l": 0, "a_spur": 0}
        sweep = self.sweep(banner="measuring the bound population ...")
        census = self._census
        print(f"  {len(sweep)} face(s); tailed l {census['tailed_l']}, "
              f"a spur {census['a_spur']}")
        rows = self.stamp(self.analyse_landed(sweep.measures))
        self.report_missing(rows)
        for row in rows:
            print(f"  {row['measure']:56s} {row['verdict']:10s} "
                  f"n={row['n']:2d} mean={row['mean']:+8.4f} "
                  f"sd={row['sd']:7.4f} range={row['range']:7.4f} "
                  f"tol={row['tol']}")
        return self.header(
            pre_registered={"merge_factor": MERGE_FACTOR,
                            "samples": SAMPLES,
                            "flat_frac": msam.FLAT_FRAC,
                            "plateau_frac": msam.PLATEAU_FRAC,
                            "terminal_band": msam.TERMINAL_BAND,
                            "tailed_l_reach": ms.TAILED_L_REACH},
            not_landed=dict(NOT_LANDED), subset=dict(SUBSET), census=census,
            failures=sweep.failures, fonts=sweep.measures, rows=rows,
            domains={m: DOMAINS[m] for m in LANDED})

    check = staticmethod(check)

    def arguments(self, ap):
        ap.add_argument("--verify", action="store_true",
                        help="the per-role replication table")

    def dispatch(self, args):
        return _verify() if args.verify else None


PROBE = LedgerOffsets()
probe_base.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
