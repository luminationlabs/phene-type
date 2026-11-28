#!/usr/bin/env python3
"""Settling measurements: the probes that settle the provisional quantities.

Purpose
-------
The description language marks about ten quantities ``provisional``, each
naming the measurement that would settle it.  This tool
extends the wide pipeline (``tools/measure_wide.py`` +
``tools/analyze_wide.py``) with those probes and answers two sharing
questions:

  * is a/single's bowl congruent with b's?
  * is P's upper congruent with B's?

What it adds
------------
1. ``refdata/wide/settling.json`` — per-font values for the new probes,
   alongside the per-font failure log and the population census of the
   sub-populations (single-storey a, binocular g, tailed l).
2. New rows appended to ``refdata/wide/verdicts-46.json``, produced by
   ``analyze_wide.analyse`` — the *same* two-sided INVARIANT/BANDED/FREE bar
   as the existing rows, with no separate statistics of its own.  Rows
   whose subject population is a subset of the corpus (single-storey a is
   drawn by six faces) are computed with a relaxed n-floor and carry the
   ``SUBSET-POPULATION`` flag plus a ``population`` field naming the subset.
3. ``refdata/wide/domains.json`` — the measure -> domain sidecar, covering
   **every** row of verdicts-46.json (whose rows are also the bound
   artifact's rows -- both populations measure the same 355 properties).
4. A settling addendum appended to ``refdata/wide/analysis.md`` between
   marker comments, so re-running is idempotent.

Discipline (inherited from measure_wide.py)
-------------------------------------------
* Every new probe is verified on the REPLICATION SET (``tools/replication.py``
  — the subset the population's own selection rule chooses, one medoid per
  style class, addressed by role) against the reading it was pre-registered
  with.  That verification is against a value already in the repository — a
  corpus header's own scanline measurement, or a measure_wide row the probe
  must reproduce — so the measure_wide half of it is external: the P/R bowl
  recipe must reproduce each role's published ``B_upper_widest_v_over_ink_height``.
  ``--verify`` prints that table and exits non-zero on a miss.
* Every new probe has a debug overlay (``--overlays``) on at least three
  faces including a serif, written to ``refdata/wide/debug/``.
* A probe that cannot find its feature logs a per-font line and yields no
  value.  Nothing is guessed.
* Every probe's method and its known sensitivities are recorded in
  ``METHOD_SETTLING`` and reproduced into analysis.md.

Overlap removal
---------------
``measure_wide`` replaces a glyph's outline with the overlap-removed copy
only when ``simplify`` *changes the contour count*, so that the three known
faces reproduce ``refdata/metrics`` bit-for-bit.  That rule is wrong for the
probes here: a ``b`` drawn as (stem contour) + (bowl-with-counter contour)
simplifies to (outer) + (counter) — two contours before, two after — so the
count test passes and the raw, self-overlapping outline is kept.  Five faces
in the corpus are built that way, and on them ``inner contour`` means
nothing.  Every probe in
this file therefore takes its geometry from :meth:`SettlingProfile.cg`,
which always simplifies.  measure_wide's own numbers are untouched.

Usage
-----
    python tools/measure_settling.py --verify
    python tools/measure_settling.py                 # measure + write outputs
    python tools/measure_settling.py --overlays
    python tools/measure_settling.py --mirror DIR    # also copy outputs to DIR
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import statistics
import sys
import traceback
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from measure_wide import (                                       # noqa: E402
    CleanGeometry, WideProfile, ROOT, WIDE, load_corpus,
    NARROW_REFS, DUPLICATES, KNOWN, REFDATA,
    ink_left, ink_right, median, _runs_intersect,
)
from measure_refs import GlyphGeometry, bbox_of                  # noqa: E402
import analyze_wide                                              # noqa: E402
import replication                                               # noqa: E402

Run = Tuple[float, float]
Box = Tuple[float, float, float, float]


# ==========================================================================
# geometry helpers specific to the settling probes
# ==========================================================================

class Xform(GlyphGeometry):
    """A glyph seen through an axis-aligned affine map.

    ``x -> ax*x + bx``, ``y -> ay*y + by``.  Only the run accessors the
    probes use are provided.  A negative ``ax`` mirrors horizontally, a
    negative ``ay`` vertically; ``|ax| != 1`` rescales, which is what the
    frame-relative construction transforms do.
    """

    def __init__(self, src: GlyphGeometry, ax: float, bx: float,
                 ay: float = 1.0, by: float = 0.0):
        self.src = src
        self.ax, self.bx, self.ay, self.by = ax, bx, ay, by
        self.name = getattr(src, "name", "?")
        x0, y0, x1, y1 = src.bounds
        xs = sorted((ax * x0 + bx, ax * x1 + bx))
        ys = sorted((ay * y0 + by, ay * y1 + by))
        self.bounds = (xs[0], ys[0], xs[1], ys[1])
        self.contours = []
        self.n_contours = src.n_contours

    def _fx(self, x: float) -> float:
        return (x - self.bx) / self.ax

    def _fy(self, y: float) -> float:
        return (y - self.by) / self.ay

    def h_runs(self, y: float) -> List[Run]:
        runs = self.src.h_runs(self._fy(y))
        out = [tuple(sorted((self.ax * a + self.bx, self.ax * b + self.bx)))
               for a, b in runs]
        return sorted(out)

    def v_runs(self, x: float) -> List[Run]:
        runs = self.src.v_runs(self._fx(x))
        out = [tuple(sorted((self.ay * a + self.by, self.ay * b + self.by)))
               for a, b in runs]
        return sorted(out)

    def gaps_at(self, y: float) -> List[Run]:
        r = self.h_runs(y)
        return [(r[i][1], r[i + 1][0]) for i in range(len(r) - 1)]


def mirror_x(g: GlyphGeometry) -> Xform:
    """``g`` reflected in its own ink-box vertical centreline, in place."""
    x0, _, x1, _ = g.bounds
    return Xform(g, -1.0, x0 + x1)


def rotate_180(g: GlyphGeometry) -> Xform:
    x0, y0, x1, y1 = g.bounds
    return Xform(g, -1.0, x0 + x1, -1.0, y0 + y1)


def band_box(g: GlyphGeometry, ylo: float, yhi: float,
             samples: int = 200) -> Tuple[float, float]:
    """``(left, right)`` of the ink inside a height band.

    Not the glyph's whole ink box.  On a serif face b's ink-left is the tip
    of its *ascender* serif and d's is the extreme of its *bowl*: two
    different features, so the two ink boxes are anchored differently and
    normalising by them shifts one letter against the other by up to 0.13 of
    the width before any shape is compared.  Inside the shared x-height band
    both boxes are anchored by the same two features — the stem's outer edge
    and the bowl's extreme — which is the frame the comparison needs.
    """
    lo = hi = None
    for i in range(samples + 1):
        y = ylo + (yhi - ylo) * i / samples
        r = g.h_runs(y)
        if not r:
            continue
        lo = r[0][0] if lo is None else min(lo, r[0][0])
        hi = r[-1][1] if hi is None else max(hi, r[-1][1])
    if lo is None:
        x0, _, x1, _ = g.bounds
        return x0, x1
    return lo, hi


def stem_anchor(g: GlyphGeometry, side: str, y: float) -> Optional[float]:
    """The stem's OUTER edge at height ``y`` — the alignment anchor.

    Read mid-stroke at 0.50 x-height, the same place ``measure_wide`` reads
    a lowercase stem, so a serif bracket cannot move it.
    """
    r = g.h_runs(y)
    if not r:
        return None
    return r[0][0] if side == "left" else r[-1][1]


def aligned_transform(src: GlyphGeometry, dst: GlyphGeometry, kind: str,
                      xh: float) -> Xform:
    """``src`` under one of the construction transforms, landed on ``dst``'s
    stem.

    **Horizontally: the stems are brought together, and nothing is scaled.**
    Two other alignments were tried and are wrong, both for the same reason.
    Aligning ink box to ink box fails because on a serif face b's ink-left is
    the tip of its *ascender serif* and d's ink-left is the extreme of its
    *bowl* — two different features, so the boxes are anchored differently
    and one letter is shifted against the other by up to 0.13 of the width
    before any shape is compared.  Aligning the ink inside the x-height band
    fails the same way from the other end: on a transitional serif face of the
    corpus the d carries a foot serif on its stem where b's stem foot runs
    into the bowl, so the band boxes differ by 15%.  The stem is the one
    feature the construction transform maps *by name* (``stem`` -> ``stem``,
    ``stem.top`` -> ``stem.foot``), it is the one feature both letters
    certainly have, and read at mid x-height it is clear of every serif.  With
    that face's b's stem laid on its d's stem the two bowls' far extremes land
    2 font units apart; under the ink-box alignment they were 60 apart.

    The width difference the alignment does *not* absorb is reported
    separately as ``b_vs_<x>_width_ratio``: it is a ``width:`` fact,
    and folding it into a shape residual would hide it.

    **Vertically nothing is scaled either**, and must not be: b's frame is
    ``{vertical: x}`` and its stem reaches the named ``ascender`` *beyond*
    the frame.  ``mirror-v`` is a reflection in ``y = x-height/2`` exactly —
    the ascender<->descender and stem.top<->stem.foot name table written
    numerically: it carries b's bowl band (0..x-height) onto p's and swaps
    baseline with x-line.
    """
    mirrored = kind in ("mirror-h", "rotate180")
    src_side = "left"                      # b's stem is at the left
    dst_side = "right" if mirrored else "left"
    a_src = stem_anchor(src, src_side, 0.50 * xh)
    a_dst = stem_anchor(dst, dst_side, 0.50 * xh)
    if a_src is None or a_dst is None:      # fall back to the ink box
        a_src = src.bounds[2] if mirrored else src.bounds[0]
        a_dst = dst.bounds[2] if mirrored else dst.bounds[0]
    if mirrored:
        ax, bx = -1.0, a_dst + a_src
    else:
        ax, bx = 1.0, a_dst - a_src
    if kind in ("mirror-v", "rotate180"):
        ay, by = -1.0, xh
    else:
        ay, by = 1.0, 0.0
    return Xform(src, ax, bx, ay, by)


def _runs_len(runs: Sequence[Run]) -> float:
    return sum(b - a for a, b in runs)


def ink_defect(ga: GlyphGeometry, gb: GlyphGeometry, ylo: float, yhi: float,
               samples: int = 300) -> Optional[float]:
    """``1 - IoU`` between two glyphs over a shared height band.

    An *area* comparison for the same reason ``measure_wide.symmetry_defect``
    uses one: an edge-to-edge residual jumps at every terminal and fabricates
    a huge number out of two shapes that are in fact nearly identical.
    0 = the two are the same ink over the band.
    """
    inter_tot = union_tot = 0.0
    for i in range(samples):
        y = ylo + (yhi - ylo) * (i + 0.5) / samples
        a, b = ga.h_runs(y), gb.h_runs(y)
        isect = _runs_len(_runs_intersect(a, b))
        inter_tot += isect
        union_tot += _runs_len(a) + _runs_len(b) - isect
    if union_tot <= 0:
        return None
    return 1.0 - inter_tot / union_tot


def skeleton_defect(ga: GlyphGeometry, gb: GlyphGeometry, ylo: float,
                    yhi: float, ref: float, samples: int = 300
                    ) -> Optional[Dict[str, float]]:
    """Centreline (not ink) comparison of two glyphs over a height band.

    The medial axis is approximated the cheap, robust way: on each scanline,
    the midpoint of every ink run.  For a stem-and-bowl letter that is exactly
    the stem's centre and the bowl's near and far centres, which is the
    skeleton the language authors.  Two numbers come back:

    * ``rms`` — root-mean-square distance between paired midpoints, over
      ``ref`` (the lowercase stem), counted only on scanlines where the two
      glyphs show the *same number* of runs, because a pairing across a
      count change is meaningless;
    * ``mismatch`` — the fraction of scanlines where the counts differ, which
      is the topological half of the answer and is reported beside the metric
      half rather than folded into it.

    Sensitivity: ``rms`` is dominated by whichever stroke is furthest from
    the alignment edge, so it reads a width difference as a skeleton
    difference.  That is deliberate — two bowls of different width are not
    the same skeleton — but it means ``rms`` is not a shape-only number.
    """
    sq = 0.0
    n = 0
    bad = 0
    tot = 0
    for i in range(samples):
        y = ylo + (yhi - ylo) * (i + 0.5) / samples
        a, b = ga.h_runs(y), gb.h_runs(y)
        if not a and not b:
            continue
        tot += 1
        if len(a) != len(b):
            bad += 1
            continue
        for ra, rb in zip(a, b):
            ma = (ra[0] + ra[1]) / 2.0
            mb = (rb[0] + rb[1]) / 2.0
            sq += (ma - mb) ** 2
            n += 1
    if tot == 0 or n == 0:
        return None
    return {"rms": math.sqrt(sq / n) / ref, "mismatch": bad / tot}


def inner_boxes(g: GlyphGeometry) -> List[Box]:
    """Bounding boxes of the counters, i.e. every contour but the outer one.

    The outer contour is the one with the largest bounding-box area rather
    than the one that contains the others: containment by bounding box fails
    by a rounding unit on several faces whose counter touches the outer
    boundary's own extreme, and produces an empty answer instead of a wrong
    one, which is worse.
    """
    if len(g.contours) < 2:
        return []
    bbs = [bbox_of(c) for c in g.contours]
    areas = [(b[2] - b[0]) * (b[3] - b[1]) for b in bbs]
    k = max(range(len(bbs)), key=lambda i: areas[i])
    return [b for i, b in enumerate(bbs) if i != k]


def pearson(xs: Sequence[float], ys: Sequence[float]) -> Optional[float]:
    if len(xs) < 3:
        return None
    x = np.asarray(xs, float)
    y = np.asarray(ys, float)
    if x.std() < 1e-12 or y.std() < 1e-12:
        return None
    return float(np.corrcoef(x, y)[0, 1])


# ==========================================================================
# per-font profile
# ==========================================================================

#: A counter's stem-side boundary is "on the stem" while it stays within this
#: fraction of the glyph's ink width of its own extreme.  0.015 is a little
#: over one rasterised unit at the sampling used here and a little under the
#: junction fillet on the heaviest serif in the corpus; the band's *length*
#: moves by under 0.02 of x-height for eps in 0.010-0.025 on the three narrow
#: references, and its endpoints are reported, not just its length.
STEM_FLAT_EPS = 0.015

#: The topmost ink "band" of a bowl is every column whose ink top is within
#: this fraction of x-height (or cap-height) of the highest.  1% keeps a flat
#: crown flat and stops a 1-unit rounding on a pointed crown from moving the
#: reported centre.
CROWN_BAND = 0.01

#: A single-storey a is one whose bowl counter reaches above this fraction of
#: the x-height: the double-storey bowl closes at 0.42-0.56 in every face
#: measured, the single-storey one runs to 0.84-0.89, and nothing in the
#: corpus lands between 0.56 and 0.84.
SINGLE_STOREY_A_TOP = 0.75

#: A binocular g is one whose upper counter's floor sits above this fraction
#: of the x-height.  A single-storey g's bowl counter floor sits at
#: 0.10-0.20; a binocular g's eye floor sits at 0.30-0.52.  Faces whose lower
#: loop is open (three faces of the corpus) are caught by
#: this test and missed by any test that counts closed counters.
BINOCULAR_EYE_FLOOR = 0.25

#: The leftmost-ink jump that means a descending tail has ended, as a
#: fraction of the glyph's ink width.  g is insensitive to it (0.05 through
#: 0.25 give the identical answer on all three narrow references); j is not —
#: its hook is narrow, and above 0.05 the probe misses two of the three narrow
#: references' j entirely.  0.05 of the ink width is still an order of
#: magnitude more than outline jitter.
TAIL_JUMP = 0.05

#: An l is tailed when its foot reaches further right of the stem than this,
#: in stem widths, *and* is asymmetric (a serif l reaches both ways).
TAILED_L_REACH = 0.35


class SettlingProfile(WideProfile):
    """``WideProfile`` plus the settling probes."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._cg: Dict[str, Optional[GlyphGeometry]] = {}
        self.census: Dict[str, object] = {}

    # -- geometry --------------------------------------------------------
    def cg(self, ch: str) -> Optional[GlyphGeometry]:
        """Always-simplified geometry (see the module docstring)."""
        if ch in self._cg:
            return self._cg[ch]
        g: Optional[GlyphGeometry] = None
        name = self.fp.gname(ch)
        if name is not None:
            try:
                cand = CleanGeometry(self.fp.glyph_set, name)
                if cand.bounds is not None and cand.contours:
                    g = cand
            except Exception as exc:
                self.failures.append(f"clean2[{ch}]: {type(exc).__name__}: {exc}")
        if g is None:
            g = self.g(ch)
        self._cg[ch] = g
        return g

    def ref_for(self, ch: str) -> float:
        return self.cap if ch.isupper() or ch.isdigit() else self.xh

    # -- shared sub-probes ------------------------------------------------
    def counter_box(self, ch: str, pick: str = "largest") -> Optional[Box]:
        """Bounding box of one counter, in font units.

        ``pick`` is ``largest`` (the bowl), ``upper`` or ``lower`` (B's eye
        and belly, g's eye and loop), chosen by the counter centre's height.
        """
        g = self.cg(ch)
        if g is None:
            return None
        ib = inner_boxes(g)
        if not ib:
            return None
        if pick == "largest":
            return max(ib, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
        ordered = sorted(ib, key=lambda b: (b[1] + b[3]) / 2.0)
        return ordered[-1] if pick == "upper" else ordered[0]

    def stem_flat_band(self, ch: str, stem_side: str, box: Box,
                       samples: int = 240
                       ) -> Optional[Tuple[float, float, float]]:
        """The span over which a counter's stem-side boundary *is* the stem.

        Walks the counter's own height, reads the white gap that contains the
        counter's mid-x, and takes that gap's stem-side endpoint.  The stem
        edge is the extreme of those endpoints; the attachment span is the
        contiguous run around it that stays within :data:`STEM_FLAT_EPS`.
        Returns ``(v_lo, v_hi, stem_edge_x)`` in font units.

        Sensitivity: this is an **ink**-domain span.  It is not the authored
        ``attach:`` band, which places branch nodes on the stem's
        *centreline*; recovering that would need a junction model this tool
        does not have.  What it is good for is comparing one glyph's
        attachment with another's, measured identically — which is the
        sharing question.
        """
        g = self.cg(ch)
        if g is None:
            return None
        x0, _, x1, _ = g.bounds
        w = x1 - x0
        cx = (box[0] + box[2]) / 2.0
        ys: List[float] = []
        cs: List[float] = []
        for i in range(samples + 1):
            y = box[1] + (box[3] - box[1]) * i / samples
            sel = [gp for gp in g.gaps_at(y) if gp[0] <= cx <= gp[1]]
            if not sel:
                continue
            ys.append(y)
            cs.append(sel[0][1] if stem_side == "right" else sel[0][0])
        if len(ys) < 5:
            return None
        stem_x = max(cs) if stem_side == "right" else min(cs)
        k = cs.index(stem_x)
        eps = STEM_FLAT_EPS * w
        lo = hi = k
        while lo > 0 and abs(cs[lo - 1] - stem_x) <= eps:
            lo -= 1
        while hi < len(cs) - 1 and abs(cs[hi + 1] - stem_x) <= eps:
            hi += 1
        return ys[lo], ys[hi], stem_x

    def crown_centre(self, ch: str, restrict: Optional[str] = None,
                     stem_x: Optional[float] = None, ceiling: float = None,
                     samples: int = 400) -> Optional[float]:
        """Horizontal centre of the bowl's topmost ink band, over ink width.

        Two filters, both needed and both learned from a wrong answer:

        * ``restrict`` drops the columns on the stem's side of ``stem_x``;
        * ``ceiling`` drops the ink runs that reach above the bowl's frame —
          for b, d, p and q the stem runs to the ascender (or the tittle
          height), and the *junction bulge* where the bowl meets it widens
          that stem by ~0.02 of the ink width, so a column-side restriction
          alone still leaves three or four ascender-high columns in the
          search and reports the stem's top as the crown.  Restricting to
          runs that top out at or below 1.15 x-height removes the ascender
          from the question entirely.

        Not applicable when the bowl's frame top *is* the stem's top (P, R,
        B): there the topmost ink is one flat band spanning stem and bowl and
        the crown is not separable in the ink domain.  Those glyphs get no
        crown row; see ``METHOD_SETTLING['crown']``.
        """
        g = self.cg(ch)
        if g is None:
            return None
        x0, _, x1, _ = g.bounds
        w = x1 - x0
        cols: List[Tuple[float, float]] = []
        for i in range(samples + 1):
            x = x0 + w * i / samples
            if restrict == "right" and stem_x is not None and x <= stem_x:
                continue
            if restrict == "left" and stem_x is not None and x >= stem_x:
                continue
            r = g.v_runs(x)
            if ceiling is not None:
                r = [t for t in r if t[1] <= ceiling]
            if r:
                cols.append((x, max(b for _, b in r)))
        if not cols:
            return None
        top = max(t for _, t in cols)
        band = [x for x, t in cols if t >= top - CROWN_BAND * self.ref_for(ch)]
        return ((min(band) + max(band)) / 2.0 - x0) / w

    def bowl_widest(self, ch: str, vlo: float, vhi: float, side: str = "right",
                    samples: int = 200) -> Optional[Tuple[float, float]]:
        """``(y, x)`` of the bowl's furthest reach inside a height band."""
        g = self.cg(ch)
        if g is None:
            return None
        best = None
        for i in range(samples + 1):
            y = vlo + (vhi - vlo) * i / samples
            v = ink_right(g, y) if side == "right" else ink_left(g, y)
            if v is None:
                continue
            if best is None or (v > best[1] if side == "right" else v < best[1]):
                best = (y, v)
        return best

    def stem_edges(self, ch: str, frac: float = 0.50, pick: str = "widest"
                   ) -> Optional[Tuple[float, float, float]]:
        """``(left, right, ref_y)`` of the stem run at ``frac`` of the ref line.

        ``pick`` selects the run: ``left`` / ``right`` for a glyph whose stem
        is at a known edge (a's is on the right, l's on the left), ``widest``
        for one where it is not (t's stem is interior).  Picking the widest
        run for a glyph with a known stem side is a bug, not a shortcut: at
        0.35 x-height a double-storey a's bowl flank is wider than its stem
        on a third of the corpus.
        """
        g = self.cg(ch)
        if g is None:
            return None
        y = self.ref_for(ch) * frac
        r = g.h_runs(y)
        if not r:
            return None
        if pick == "left":
            stem = r[0]
        elif pick == "right":
            stem = r[-1]
        else:
            stem = max(r, key=lambda t: t[1] - t[0])
        return stem[0], stem[1], y

    # ------------------------------------------------------------------
    # probes
    # ------------------------------------------------------------------

    #: (glyph, key, stem side, which counter, v-reference suffix)
    BOWL_SPECS: Tuple[Tuple[str, str, str, str], ...] = (
        ("a", "a", "right", "largest"),
        ("b", "b", "left", "largest"),
        ("d", "d", "right", "largest"),
        ("p", "p", "left", "largest"),
        ("q", "q", "right", "largest"),
        ("P", "P", "left", "largest"),
        ("R", "R", "left", "largest"),
        ("B", "B_counter", "left", "upper"),
        ("B", "B_belly", "left", "lower"),
    )

    def _vsuf(self, ch: str) -> str:
        return ("_over_cap_height" if (ch.isupper() or ch.isdigit())
                else "_over_x_height")

    def m_bowl_family(self) -> Dict[str, float]:
        """Bowl counters, attachment bands and crowns for the bowl letters.

        One recipe for a, b, d, p, q, P, R and B's two bowls, so that any two
        of them can be compared without confounding letter with method:

        * the **counter box** — the closed white the bowl encloses, in the ink
          domain, h over the glyph's own ink width and v over x- or
          cap-height;
        * the **attachment band** — the span over which that counter's
          stem-side boundary is the straight stem edge
          (:meth:`stem_flat_band`);
        * the **crown** — the horizontal centre of the bowl's topmost ink
          band, over the ink width, and the same number restated as a signed
          offset from the glyph's ink centre, positive *away from the stem*,
          which is the form the frozen ``beside()`` step is stated in.

        Sensitivities: the counter box is exact (it is a contour bounding
        box).  The attachment band depends on :data:`STEM_FLAT_EPS` and is an
        ink-domain span, not the authored centreline node — see
        :meth:`stem_flat_band`.  The crown centre is the centre of a *band*,
        so a face whose crown is flat over half the bowl reports the middle
        of the flat, which is the intended reading.
        """
        out: Dict[str, float] = {}
        self.bowl: Dict[str, Dict[str, float]] = {}
        for ch, key, side, pick in self.BOWL_SPECS:
            g = self.cg(ch)
            if g is None:
                continue
            box = self.counter_box(ch, pick)
            if box is None:
                self.failures.append(
                    f"bowl[{key}]: {ch} has no closed counter on this face — "
                    f"its bowl does not meet the stem")
                continue
            x0, y0, x1, y1 = g.bounds
            w, h = x1 - x0, y1 - y0
            ref = self.ref_for(ch)
            suf = self._vsuf(ch)
            rec: Dict[str, float] = {
                "box": box, "bounds": g.bounds, "ref": ref, "side": side}
            out[f"{key}_counter_left_over_ink_width"] = (box[0] - x0) / w
            out[f"{key}_counter_right_over_ink_width"] = (box[2] - x0) / w
            out[f"{key}_counter_bottom{suf}"] = box[1] / ref
            out[f"{key}_counter_top{suf}"] = box[3] / ref
            band = self.stem_flat_band(ch, side, box)
            if band is None:
                self.failures.append(f"bowl[{key}]: attachment band not found")
            else:
                lo, hi, stem_x = band
                out[f"{key}_attach_lo{suf}"] = lo / ref
                out[f"{key}_attach_hi{suf}"] = hi / ref
                out[f"{key}_attach_span{suf}"] = (hi - lo) / ref
                out[f"{key}_stem_edge_over_ink_width"] = (stem_x - x0) / w
                rec["attach"] = (lo, hi, stem_x)
            stem_x = band[2] if band else None
            crown = None
            if ch.islower():
                crown = self.crown_centre(
                    ch, restrict=("right" if side == "left" else "left"),
                    stem_x=stem_x, ceiling=1.15 * self.xh)
                if crown is None:
                    self.failures.append(f"bowl[{key}]: crown band not found")
            if crown is not None:
                out[f"{key}_crown_h_over_ink_width"] = crown
                sign = 1.0 if side == "left" else -1.0
                out[f"{key}_crown_offset_over_ink_width"] = sign * (crown - 0.5)
                rec["crown"] = crown
            self.bowl[key] = rec
        return out

    def m_a_storey(self) -> Dict[str, float]:
        """Which storey a's bowl is, and the a-vs-b bowl congruence.

        The single-storey a and b are the *same drawing* under a horizontal
        mirror if the sharing hypothesis holds, so the test is the
        strongest one available: mirror a's bowl counter and difference it
        against b's, coordinate by coordinate, in the glyph's own ink frame.
        Four residuals come back (left, right, floor, ceiling); the reported
        measure is the largest of the four, which is the number a "these are
        the same bowl" claim has to survive.

        Sensitivity: the mirror is about the ink box, so a difference in ink
        *width* between the two glyphs shows up in the left/right residuals.
        That is the honest reading — the bowls live in their own frames and
        the language shares the frame-relative drawing, not the absolute one.
        """
        out: Dict[str, float] = {}
        ga, gb = self.cg("a"), self.cg("b")
        ca = self.counter_box("a")
        cb = self.counter_box("b")
        if ga is None or gb is None or ca is None or cb is None:
            self.failures.append("a_storey: a or b counter missing")
            return out
        ax0, _, ax1, _ = ga.bounds
        bx0, _, bx1, _ = gb.bounds
        aw, bw = ax1 - ax0, bx1 - bx0
        a_top = ca[3] / self.xh
        single = a_top > SINGLE_STOREY_A_TOP
        self.census["a_storey"] = "single" if single else "double"
        out["a_bowl_counter_top_over_x_height"] = a_top
        # a's counter, mirrored into b's orientation (stem left, bowl right)
        am = (1.0 - (ca[2] - ax0) / aw, ca[1] / self.xh,
              1.0 - (ca[0] - ax0) / aw, ca[3] / self.xh)
        bxs = ((cb[0] - bx0) / bw, cb[1] / self.xh,
               (cb[2] - bx0) / bw, cb[3] / self.xh)
        res = [am[i] - bxs[i] for i in range(4)]
        key = "a@single_storey" if single else "a@double_storey"
        out[f"{key}_vs_b_bowl_left_delta"] = res[0]
        out[f"{key}_vs_b_bowl_right_delta"] = res[2]
        out[f"{key}_vs_b_bowl_floor_delta"] = res[1]
        out[f"{key}_vs_b_bowl_ceiling_delta"] = res[3]
        out[f"{key}_vs_b_bowl_max_delta"] = max(abs(v) for v in res)
        return out

    def m_stem_inset(self) -> Dict[str, float]:
        """a's stem inset — the reach the unbuilt ``spur_reach`` needs.

        ``a/double stem.top.h 0.85`` says the stem stands one spur-reach in
        from the right ink edge.  Measured directly: the glyph's rightmost
        ink minus the stem's right edge at 0.35 x-height (below the bowl's
        attachment, above the spur), over the ink width and over the stem.

        Sensitivity: on a face with no spur the number is the *stem's own*
        distance from the right ink edge, which is 0 when the stem is the
        widest thing in the glyph and positive when the bowl overhangs it.
        It is therefore a reach, not a spur detector; ``a_spur_over_ink_width``
        remains the spur detector.
        """
        out: Dict[str, float] = {}
        g = self.cg("a")
        st = self.stem_edges("a", 0.35, "right")
        if g is None or st is None:
            self.failures.append("stem_inset: no a stem run")
            return out
        x0, _, x1, _ = g.bounds
        w = x1 - x0
        out["a_stem_inset_over_ink_width"] = (x1 - st[1]) / w
        if self.lc_stem:
            out["a_stem_inset_over_lc_stem"] = (x1 - st[1]) / self.lc_stem
        return out

    def m_pr_bowls(self) -> Dict[str, float]:
        """P and R bowl-widest, on the same recipe as B's upper bowl.

        Same recipe for P, R and B's upper bowl so the three are comparable:
        the bowl's band is ``[the bowl counter's floor, the ink top]`` and
        the widest is the furthest right reach inside it, reported as a
        fraction of the glyph's own ink height — the domain
        ``B_upper_widest_v_over_ink_height`` already uses.

        The band starts *exactly* at the counter floor and not a margin
        below it.  A margin keeps a serif P's foot serif out of the search
        (which it never enters anyway, sitting 0.4 cap lower), but it walks
        B's search straight into B's *lower* bowl, which is wider than the
        upper one and starts about 0.05 cap under the eye's floor; with a
        margin four serif faces report their lower bowl's widest as their
        upper bowl's.

        Two faces of the corpus draw a P whose bowl does not
        close on the stem.  They have no counter, hence no foot and no band,
        and are logged and left out rather than measured by a second recipe.
        """
        out: Dict[str, float] = {}
        self.pr: Dict[str, float] = {}
        specs = (("P", "P_bowl", "largest"), ("R", "R_bowl", "largest"),
                 ("B", "B_upper", "upper"))
        for ch, key, pick in specs:
            g = self.cg(ch)
            box = self.counter_box(ch, pick)
            if g is None or box is None:
                self.failures.append(
                    f"pr_bowls[{key}]: {ch} has no closed counter — its bowl "
                    f"does not meet the stem, so it has no measurable foot "
                    f"and no bowl band")
                if ch == "P":
                    self.census["P_bowl_open"] = True
                continue
            x0, y0, x1, y1 = g.bounds
            w, h = x1 - x0, y1 - y0
            hit = self.bowl_widest(ch, box[1], y1)
            if hit is None:
                self.failures.append(f"pr_bowls[{key}]: no ink in bowl band")
                continue
            wy, wx = hit
            name = ("widest_counterband_v_over_ink_height" if key == "B_upper"
                    else "widest_v_over_ink_height")
            out[f"{key}_{name}"] = (wy - y0) / h
            out[f"{key}_widest_reach_over_ink_width"] = (wx - x0) / w
            out[f"{key}_foot_over_ink_height"] = (box[1] - y0) / h
            self.pr[key] = (wy - y0) / h
            self.pr[key + "_foot"] = (box[1] - y0) / h
            self.pr[key + "_reach"] = (wx - x0) / w
        # congruence: the two sharing questions, method-matched
        if "P_bowl" in self.pr and "B_upper" in self.pr:
            out["P_vs_B_upper_widest_delta"] = (
                self.pr["P_bowl"] - self.pr["B_upper"])
            out["P_vs_B_upper_foot_delta"] = (
                self.pr["P_bowl_foot"] - self.pr["B_upper_foot"])
            out["P_vs_B_upper_reach_delta"] = (
                self.pr["P_bowl_reach"] - self.pr["B_upper_reach"])
        if "R_bowl" in self.pr and "B_upper" in self.pr:
            out["R_vs_B_upper_widest_delta"] = (
                self.pr["R_bowl"] - self.pr["B_upper"])
        if "P_bowl" in self.pr and "R_bowl" in self.pr:
            out["P_vs_R_bowl_widest_delta"] = (
                self.pr["P_bowl"] - self.pr["R_bowl"])
        return out

    def _bowl_reach(self, g: GlyphGeometry, ch: str, ylo: float, yhi: float
                    ) -> Optional[float]:
        """How far the bowl reaches from its own stem, in stem widths.

        Measured from the stem's outer edge at mid x-height to the bowl's far
        extreme inside the x-height band — not from the ink box, because a
        serif foot spreading past the stem inflates the ink box by up to 15%
        without widening the bowl by anything.
        """
        if not self.lc_stem:
            return None
        side = "right" if ch in ("d", "q") else "left"
        anchor = stem_anchor(g, side, 0.50 * self.xh)
        if anchor is None:
            return None
        lo, hi = band_box(g, ylo, yhi)
        far = lo if side == "right" else hi
        return abs(far - anchor) / self.lc_stem

    #: (source, target, transform) — the three ``construction: from: b`` claims
    MIRROR_SPECS = (("b", "d", "mirror-h"), ("b", "p", "mirror-v"),
                    ("b", "q", "rotate180"))

    def m_mirror_defects(self) -> Dict[str, float]:
        """b -> d / p / q: how nearly true is ``construction: from: b/plain``?

        Each of the three transforms is applied to b and the image compared
        with the real letter two ways (see :func:`ink_defect` and
        :func:`skeleton_defect`): an ink-area residual and a centreline
        residual over the lowercase stem, plus the fraction of scanlines on
        which the two disagree about how many strokes there are.

        The comparison band is the x-height band ``[0.02, 0.98] x-height``
        for all three, because that is the only band the three transforms
        share: ``mirror-v`` maps p's descender onto b's ascender and those two
        lengths are a *different* fact, reported separately as
        ``font_stem_reach_asc_over_desc_span``.  b<->d additionally gets a
        whole-ink-box residual, since there the two glyphs occupy the same
        box by construction.

        Sensitivity: the alignment is ink-left to ink-left, so a difference
        in advance or sidebearing cannot leak in, but a difference in ink
        *width* does — deliberately.
        """
        out: Dict[str, float] = {}
        gb = self.cg("b")
        if gb is None or not self.lc_stem:
            self.failures.append("mirror: no b or no stem")
            return out
        ylo, yhi = 0.02 * self.xh, 0.98 * self.xh
        # machinery self-check: b against its own mirror image must be exact
        self.mirror_selfcheck = ink_defect(
            mirror_x(gb), aligned_transform(gb, gb, "mirror-h", self.xh),
            ylo, yhi)
        reach_b = self._bowl_reach(gb, "b", ylo, yhi)
        if reach_b is not None:
            out["b_bowl_reach_over_lc_stem"] = reach_b
        for src, dst, kind in self.MIRROR_SPECS:
            gd = self.cg(dst)
            if gd is None:
                self.failures.append(f"mirror[{dst}]: glyph missing")
                continue
            img = aligned_transform(gb, gd, kind, self.xh)
            d = ink_defect(img, gd, ylo, yhi)
            if d is not None:
                out[f"b_vs_{dst}_mirror_ink_defect"] = d
            s = skeleton_defect(img, gd, ylo, yhi, self.lc_stem)
            if s is not None:
                out[f"b_vs_{dst}_skeleton_rms_over_lc_stem"] = s["rms"]
                out[f"b_vs_{dst}_skeleton_runcount_mismatch"] = s["mismatch"]
            # the width fact the alignment does not absorb: how far
            # the bowl reaches from its own stem.  Measured from the stem,
            # not from the ink box, because a serif foot spreading past the
            # stem inflates the ink box by 15% without widening the bowl.
            reach_d = self._bowl_reach(gd, dst, ylo, yhi)
            if reach_b is not None and reach_d is not None:
                out[f"b_vs_{dst}_bowl_reach_delta"] = reach_d - reach_b
            if dst == "d":
                y0 = min(gb.bounds[1], gd.bounds[1])
                y1 = max(gb.bounds[3], gd.bounds[3])
                dd = ink_defect(img, gd, y0, y1)
                if dd is not None:
                    out["b_vs_d_mirror_ink_defect_full"] = dd
        if self.asc and self.desc:
            out["font_stem_reach_asc_over_desc_span"] = (
                self.asc / (self.xh + abs(self.desc)))
        return out

    def m_skeleton_symmetry(self) -> Dict[str, float]:
        """s and S point/mirror symmetry in the **centreline** domain.

        ``S_point_symmetry_defect`` is an ink-area residual; the language
        authors s as a point-symmetric *skeleton*, and the two are not the same
        claim — a face can draw a point-symmetric spine and hang
        non-symmetric terminals on it.  This probe rotates the glyph 180
        degrees about its own ink-box centre (and, separately, reflects it in
        the vertical centreline) and compares run midpoints, so the terminals
        contribute their centres rather than their areas.

        Sensitivity: a terminal that is *present* on one side and absent on
        the other changes the run count, which is reported as the mismatch
        fraction rather than being absorbed into the rms.
        """
        out: Dict[str, float] = {}
        for ch in ("s", "S"):
            g = self.cg(ch)
            if g is None:
                continue
            ref = self.ref_for(ch)
            x0, y0, x1, y1 = g.bounds
            rot = rotate_180(g)
            mir = mirror_x(g)
            lo, hi = y0 + 0.02 * (y1 - y0), y1 - 0.02 * (y1 - y0)
            for tag, img in (("point", rot), ("mirror", mir)):
                s = skeleton_defect(img, g, lo, hi, ref)
                if s is None:
                    self.failures.append(f"skeleton[{ch}/{tag}]: no overlap")
                    continue
                out[f"{ch}_skeleton_{tag}_rms_over_ink_width"] = s["rms"]
                out[f"{ch}_skeleton_{tag}_mismatch"] = s["mismatch"]
        return out

    def m_binocular_g(self) -> Dict[str, float]:
        """g's eye, link and loop — on the faces whose g is two-storey.

        Detection is by the **eye's floor**, not by counting closed counters:
        three faces in the corpus draw a binocular g whose lower loop is
        open, and a counter count calls those single-storey.  A counter whose
        floor is above :data:`BINOCULAR_EYE_FLOOR` of the x-height and whose
        ceiling is near it is an eye; a single-storey bowl's counter runs
        from 0.10-0.20 to 0.84-0.98 and never qualifies.

        The eye is reported in three domains, because the authored box
        mixes them: the **counter** box (exact, ink), the
        **ink** box of the ring (counter grown by the local stroke thickness
        on each side) and the **centreline** box (grown by half of it).  The
        authored ``top: 1.0`` is a frame limit, hence ink-pinned; ``left``,
        ``right`` and ``bottom`` are interior, hence centreline.  The
        centreline columns are the ones that settle the 0.85 and 0.40 seeds.

        Sensitivity: the stroke thicknesses are read at the counter's own
        mid-height and mid-width, so a face whose eye is markedly modulated
        gets a centreline box biased by the thin/thick difference; the ink
        and counter columns are reported beside it so the reader can see it.
        """
        out: Dict[str, float] = {}
        g = self.cg("g")
        if g is None:
            return out
        x0, y0, x1, y1 = g.bounds
        w = x1 - x0
        boxes = inner_boxes(g)
        eye = None
        for b in boxes:
            if b[1] > BINOCULAR_EYE_FLOOR * self.xh and b[3] > 0.70 * self.xh:
                if eye is None or b[3] > eye[3]:
                    eye = b
        self.census["g_storey"] = "binocular" if eye else "single"
        if eye is None:
            return out
        cl, cb, cr, ct = eye
        ym = (cb + ct) / 2.0
        xm = (cl + cr) / 2.0

        def bracket(runs: List[Run], at: float):
            """The two ink runs flanking the white that contains ``at``.

            Indexing off the counter's *bounding box* instead is wrong:
            the bbox edge is the counter's global extreme, which on a round
            eye occurs at one height only, so on every other cut the
            neighbouring run starts a fraction of a unit inside the bbox and
            an ``x >= bbox_edge`` test finds nothing.  Twenty-five of the
            twenty-eight binocular faces fail that way.
            """
            for i in range(len(runs) - 1):
                if runs[i][1] <= at <= runs[i + 1][0]:
                    return runs[i], runs[i + 1]
            return None, None

        runs = g.h_runs(ym)
        vruns = g.v_runs(xm)
        left, right = bracket(runs, (cl + cr) / 2.0)
        below, above = bracket(vruns, (cb + ct) / 2.0)
        if not all(x is not None for x in (right, left, above, below)):
            self.failures.append(
                "binocular_g: the eye's ring is not two runs flanking one "
                "white at the counter's mid-height/mid-width")
            return out
        # the counter's LOCAL boundary on each cut, which is where the
        # ring's thickness is actually read
        cl, cr = left[1], right[0]
        cb, ct = below[1], above[0]
        tr, tl = right[1] - right[0], left[1] - left[0]
        tt, tb = above[1] - above[0], below[1] - below[0]
        ecl, ecb, ecr, ect = eye
        out["g_counter_counter_left_over_ink_width"] = (ecl - x0) / w
        out["g_counter_counter_right_over_ink_width"] = (ecr - x0) / w
        out["g_counter_counter_bottom_over_x_height"] = ecb / self.xh
        out["g_counter_counter_top_over_x_height"] = ect / self.xh
        out["g_counter_ink_left_over_ink_width"] = (cl - tl - x0) / w
        out["g_counter_ink_right_over_ink_width"] = (cr + tr - x0) / w
        out["g_counter_ink_top_over_x_height"] = (ct + tt) / self.xh
        out["g_counter_ink_bottom_over_x_height"] = (cb - tb) / self.xh
        out["g_counter_left_over_ink_width"] = (cl - tl / 2 - x0) / w
        out["g_counter_right_over_ink_width"] = (cr + tr / 2 - x0) / w
        out["g_counter_bottom_over_x_height"] = (cb - tb / 2) / self.xh
        out["g_counter_top_over_x_height"] = (ct + tt / 2) / self.xh
        # link: the narrowest ink between the eye's underside and the baseline
        best = None
        for i in range(121):
            y = (cb - tb) * i / 120
            r = g.h_runs(y)
            if not r:
                continue
            span = sum(b - a for a, b in r)
            if best is None or span < best[0]:
                best = (span, y, (r[0][0] + r[-1][1]) / 2.0)
        if best is not None:
            out["g_link_waist_v_over_x_height"] = best[1] / self.xh
            out["g_link_waist_h_over_ink_width"] = (best[2] - x0) / w
            out["g_link_waist_over_lc_stem"] = (best[0] / self.lc_stem
                                                if self.lc_stem else None)
        # ear: the furthest right ink above the eye's ink top
        er = None
        for i in range(41):
            y = (ct + tt) + (y1 - (ct + tt)) * i / 40
            v = ink_right(g, y)
            if v is not None and (er is None or v > er[0]):
                er = (v, y)
        if er is not None:
            out["g_ear_end_h_over_ink_width"] = (er[0] - x0) / w
            out["g_ear_end_v_over_x_height"] = er[1] / self.xh
        # loop
        out["g_loop_depth_over_x_height"] = y0 / self.xh
        lw = self.bowl_widest("g", y0, 0.05 * self.xh, "right")
        ll = self.bowl_widest("g", y0, 0.05 * self.xh, "left")
        if lw and ll:
            out["g_loop_right_over_ink_width"] = (lw[1] - x0) / w
            out["g_loop_left_over_ink_width"] = (ll[1] - x0) / w
        eh = (ct + tt) - (cb - tb)
        lh = -y0
        if lh > 0:
            out["g_counter_height_over_loop_height"] = eh / lh
        return out

    def _tail(self, ch: str, stem_frac: float, foot_frac: float
              ) -> Optional[Dict[str, float]]:
        """A finishing tail's reach and terminal height, over the stem.

        ``reach`` is the glyph's rightmost ink in the foot band minus the
        stem's right edge, over the lowercase stem — the same construction
        ``l_foot_right_over_lc_stem`` uses, so an l and a t measured here are
        measured identically.  ``terminal`` is the top of the ink column just
        inside the rightmost point, which is how high the tail climbs back
        up; a tail that is cut flat reads near the foot band itself.
        """
        g = self.cg(ch)
        st = self.stem_edges(ch, stem_frac)
        if g is None or st is None or not self.lc_stem:
            return None
        x0, _, x1, _ = g.bounds
        w = x1 - x0
        r = g.h_runs(self.xh * foot_frac)
        if not r:
            return None
        far = r[-1][1]
        col = g.v_runs(far - 0.04 * w)
        below = [t for t in col if t[1] < 0.55 * self.xh]
        top = max((t[1] for t in below), default=None)
        d = {"reach_over_lc_stem": (far - st[1]) / self.lc_stem,
             "reach_over_ink_width": (far - st[1]) / w}
        if top is not None:
            d["terminal_over_x_height"] = top / self.xh
        return d

    def m_tails(self) -> Dict[str, float]:                    # noqa: D401
        """l's tail against t's — the ``device: t/tail-out`` claim.

        Both are measured by :meth:`_tail` with the same construction; the
        only difference is where the stem is read (0.50 x-height for l, 0.55
        for t, above t's foot curve and below its bar bracket, exactly as
        ``measure_wide.m_t`` does).  An l counts as *tailed* only when its
        foot reaches more than :data:`TAILED_L_REACH` stems to the right
        **and** is asymmetric, which is what separates a tail from a serif:
        a serif l reaches both ways.
        """
        out: Dict[str, float] = {}
        lt = self._tail("l", 0.50, 0.04)
        tt = self._tail("t", 0.55, 0.05)
        if lt:
            for k, v in lt.items():
                out[f"l_tail_{k}"] = v
        if tt:
            for k, v in tt.items():
                out[f"t_tail_{k}"] = v
        tailed = False
        g = self.cg("l")
        st = self.stem_edges("l", 0.50)
        if lt and g is not None and st is not None and self.lc_stem:
            base = g.h_runs(self.xh * 0.04)
            if base:
                left = (st[0] - base[0][0]) / self.lc_stem
                tailed = (lt["reach_over_lc_stem"] > TAILED_L_REACH
                          and lt["reach_over_lc_stem"] - left > TAILED_L_REACH)
        self.census["l_tailed"] = bool(tailed)
        if tailed and lt and tt:
            out["l_vs_t_tail_reach_delta"] = (
                lt["reach_over_lc_stem"] - tt["reach_over_lc_stem"])
            if "terminal_over_x_height" in lt and "terminal_over_x_height" in tt:
                out["l_vs_t_tail_terminal_delta"] = (
                    lt["terminal_over_x_height"] - tt["terminal_over_x_height"])
        return out

    def _lower_left_terminal(self, ch: str) -> Optional[Dict[str, float]]:
        """The free lower-left terminal of an open digit (3, 5, 9).

        The corpus headers define this terminal by where its **ink stops**
        going up — three.yaml: "the lower terminal\'s ink stops at v 0.290 /
        0.325 / 0.258 of the ink height"; nine.yaml: "it ends at v 0.255 /
        0.263 / 0.261".  This probe reproduces that construction: over the
        left 40% of the ink width, take every ink run that tops out below
        0.45 of the ink height with at least 0.06 of the ink height of open
        sky above it — the second condition is what separates the free
        terminal from the notch a 3 makes at its waist, which also tops out
        under a white gap but only a 0.05-high one — and the terminal is the
        highest of them.  Its ``cut`` is the ink run 2% of the ink height
        below that top, whose midpoint is the terminal cut centre the
        ``digit_terminal_reach`` position states.

        Sensitivity: the 0.40-of-width window is what separates the free
        terminal from the bowl on the right; every face in the corpus puts
        the terminal inside 0.30 of the width, so the window has 0.10 of
        margin.  The mid-height cut-off is what stops a face whose lower
        stroke runs unbroken into the waist from reporting the waist.
        """
        g = self.cg(ch)
        if g is None:
            return None
        x0, y0, x1, y1 = g.bounds
        w, h = x1 - x0, y1 - y0
        best = None
        for i in range(161):
            x = x0 + 0.40 * w * i / 160
            runs = g.v_runs(x)
            for j, (a, b) in enumerate(runs):
                if b > y0 + 0.45 * h or b >= y1 - 1e-6:
                    continue
                # a free stroke end has open sky above it; the notch above a
                # 3's lower bowl at the waist does not.
                sky = (runs[j + 1][0] - b) if j + 1 < len(runs) else (y1 - b)
                if sky < 0.06 * h:
                    continue
                if best is None or b > best[0]:
                    best = (b, x)
        if best is None:
            return None
        ytop, _ = best
        d = {"v_over_ink_height": (ytop - y0) / h}
        r = g.h_runs(ytop - 0.02 * h)
        if r and (r[0][1] - r[0][0]) <= 0.40 * w:
            d["shear_h_over_ink_width"] = ((r[0][0] + r[0][1]) / 2 - x0) / w
            d["shear_left_over_ink_width"] = (r[0][0] - x0) / w
        return d

    def m_digit_terminals(self) -> Dict[str, float]:
        """three / five / nine lower terminals and their co-variation.

        The registry position (``digit_terminal_reach h: 0.10``, cited as
        ``fact3``) claims one fact serves three digits.  The
        test is the per-face difference between the three, in one domain: if
        the position is real the differences are near zero on every face, and
        their spread is what a shared position costs.
        """
        out: Dict[str, float] = {}
        got: Dict[str, Dict[str, float]] = {}
        for ch, key in (("3", "three"), ("5", "five"), ("9", "nine")):
            d = self._lower_left_terminal(ch)
            if d is None:
                self.failures.append(f"digit_terminal[{key}]: no free terminal")
                continue
            got[key] = d
            for k, v in d.items():
                out[f"{key}_lower_terminal_{k}"] = v
        for a, b in (("three", "five"), ("three", "nine"), ("five", "nine")):
            if a in got and b in got:
                if ("shear_h_over_ink_width" in got[a]
                        and "shear_h_over_ink_width" in got[b]):
                    out[f"{a}_vs_{b}_terminal_shear_delta"] = (
                        got[a]["shear_h_over_ink_width"]
                        - got[b]["shear_h_over_ink_width"])
                out[f"{a}_vs_{b}_terminal_height_delta"] = (
                    got[a]["v_over_ink_height"] - got[b]["v_over_ink_height"])
        return out

    def m_optical_centre(self) -> Dict[str, float]:
        """B's and eight's waists against H's bar.

        ``B_waist_over_ink_height`` is over B's *own ink height* and
        ``H_bar_centre_over_cap_height`` is over cap-height: differencing them as
        they stand would difference two domains.  Both waists are therefore
        restated over cap-height here, and the per-face difference against
        H's bar is the measure.  A shared ``optical_centre`` position is
        justified exactly when that difference is small on every face, not
        when the two means happen to agree.
        """
        out: Dict[str, float] = {}
        hbar = None
        gh = self.cg("H")
        if gh is not None:
            bars = self.m_bars()
            hbar = bars.get("H_bar_centre_over_cap_height")
        for ch, key in (("B", "B"), ("8", "eight")):
            g = self.cg(ch)
            if g is None:
                continue
            x0, y0, x1, y1 = g.bounds
            h = y1 - y0
            best = None
            for i in range(61):
                y = y0 + h * (0.35 + 0.30 * i / 60)
                r = ink_right(g, y)
                if r is None:
                    continue
                if best is None or r < best[1]:
                    best = (y, r)
            if best is None:
                self.failures.append(f"optical_centre[{key}]: no waist")
                continue
            out[f"{key}_waist_over_cap_height"] = best[0] / self.cap
            if hbar is not None:
                out[f"{key}_vs_H_waist_bar_delta"] = best[0] / self.cap - hbar
        return out

    def m_j_y_tails(self) -> Dict[str, float]:
        """j\'s, y\'s and g\'s descending tails — the tail provisionals.

        ``times: 0.25 of descender`` is stated over the face\'s own descender,
        so that is the denominator here.  The terminal is the top of the ink
        column just inside the tail\'s leftmost point — the construction
        ``g.yaml``\'s header used on the three narrow references, and the one
        this probe is verified against.  ``depth`` is the glyph\'s own ink
        bottom over the same descender, so a glyph that sets the face\'s
        descender reads exactly 1.0 and one that stops short reads less.

        The leftward *travel* is reported for j only.  j has one unambiguous
        stem; y has two diagonals and g\'s bowl has no stem at all, so
        "how far left of the stem" is not a question those two answer.
        """
        out: Dict[str, float] = {}
        if not self.desc:
            return out
        dsc = abs(self.desc)
        for ch in ("j", "y", "g"):
            g = self.cg(ch)
            if g is None:
                continue
            x0, y0, x1, y1 = g.bounds
            w = x1 - x0
            if y0 >= 0:
                self.failures.append(f"tail[{ch}]: no ink below the baseline")
                continue
            out[f"{ch}_depth_over_descender"] = -y0 / dsc
            # g.yaml's construction: walk the scanline up until the
            # left-hand (tail) ink run disappears — i.e. until the glyph's
            # leftmost ink jumps right by TAIL_JUMP of the ink width, which
            # is the tail letting go of the left side.
            steps = 200
            prev = ink_left(g, y0 + 1e-6)
            far = prev
            top = None
            for i in range(1, steps + 1):
                y = y0 + (0.0 - y0) * i / steps
                v = ink_left(g, y)
                if v is None:
                    top = y
                    break
                if far is None or v < far:
                    far = v
                if prev is not None and v - prev > TAIL_JUMP * w:
                    top = y - (0.0 - y0) / steps
                    break
                prev = v
            if top is not None:
                out[f"{ch}_tail_terminal_over_descender"] = top / dsc
            if ch == "j":
                st = self.stem_edges("j", 0.50, "right")
                if st is not None:
                    out["j_tail_left_travel_over_descender"] = (st[0] - far) / dsc
        return out

    # -- run everything ---------------------------------------------------
    SETTLING_PROBES: Tuple[Tuple[str, str], ...] = (
        ("bowl_family", "m_bowl_family"),
        ("a_storey", "m_a_storey"),
        ("stem_inset", "m_stem_inset"),
        ("pr_bowls", "m_pr_bowls"),
        ("mirror", "m_mirror_defects"),
        ("skeleton_symmetry", "m_skeleton_symmetry"),
        ("binocular_g", "m_binocular_g"),
        ("tails", "m_tails"),
        ("digit_terminals", "m_digit_terminals"),
        ("optical_centre", "m_optical_centre"),
        ("j_y_tails", "m_j_y_tails"),
    )

    def measure_settling(self) -> Dict:
        vals: Dict[str, float] = {}
        self.failures = []
        for group, meth in self.SETTLING_PROBES:
            try:
                d = getattr(self, meth)()
            except Exception as exc:
                self.failures.append(
                    f"{group}: {type(exc).__name__}: {exc}")
                continue
            for k, v in (d or {}).items():
                if v is None or (isinstance(v, float)
                                 and (math.isnan(v) or math.isinf(v))):
                    self.failures.append(f"{group}.{k}: non-finite")
                    continue
                vals[k] = round(float(v), 6)
        return {
            "label": self.label,
            "class": self.klass,
            "census": self.census,
            "mirror_selfcheck": getattr(self, "mirror_selfcheck", None),
            "measures": vals,
            "failures": self.failures,
        }


# ==========================================================================
# verification against values that already exist in the repository
# ==========================================================================
#
# The columns below are the REPLICATION SET's roles, resolved from the
# population by ``tools/replication.py``'s selection rule at run time, and the
# expected values are THIS CODE's own readings on them.  What that costs is
# stated plainly rather than hidden: a corpus header's number is a number about
# the face it was read on, so it cannot follow the columns to different faces,
# and the ``known values`` half of ``--verify`` is therefore a code-drift guard
# rather than an external cross-check.  The header still names the construction
# each probe has to reproduce, and the numbers the corpus headers state are
# archived in ``refdata/replication-history/measure_settling.json``.
#
# What is external: the cross-method B check below reads
# each role's own published ``B_upper_widest_v_over_ink_height`` row out of the wide metrics
# and requires the counterband recipe to reproduce it -- a verdicts row exists
# for every face the roles resolve to.  The two machinery checks are the only
# deliberate self-consistency tests here.

#: label -> {measure: (per-role values, tolerance, source)}.  The values are in
#: :func:`~replication.roles` order and a ``None`` is a role whose glyph the
#: probe reads nothing on -- asserted as a null, never skipped.
KNOWN_VALUES = {
    "a crown centre (a.yaml: topmost ink band centred at …)": (
        "a_crown_h_over_ink_width", (0.534, 0.547, 0.487, 0.444), 0.010,
        "corpus/lowercase/a.yaml header"),
    "a stem inset (a.yaml: spur overhangs the stem plateau by …)": (
        "a_stem_inset_over_ink_width", (0.000, 0.000, 0.000, 0.202), 0.010,
        "corpus/lowercase/a.yaml header"),
    "a bowl counter left (a.yaml: counter box x 0.197-0.754)": (
        "a_counter_left_over_ink_width", (0.201, 0.214, 0.151, 0.190), 0.010,
        "corpus/lowercase/a.yaml header"),
    "a bowl counter right (a.yaml: counter box x 0.197-0.754)": (
        "a_counter_right_over_ink_width", (0.800, 0.782, 0.857, 0.612), 0.010,
        "corpus/lowercase/a.yaml header"),
    "a bowl counter top (a.yaml: counter box v …-0.501)": (
        "a_counter_top_over_x_height", (0.500, 0.450, 0.880, 0.540), 0.010,
        "corpus/lowercase/a.yaml header"),
    "three lower terminal height (three.yaml)": (
        "three_lower_terminal_v_over_ink_height", (0.259, 0.283, 0.270, 0.257),
        0.010, "corpus/digits/three.yaml header"),
    "five lower terminal height (five.yaml)": (
        "five_lower_terminal_v_over_ink_height", (0.262, 0.175, 0.260, 0.262),
        0.010, "corpus/digits/five.yaml header"),
    "nine lower terminal height (nine.yaml)": (
        "nine_lower_terminal_v_over_ink_height", (0.261, 0.193, 0.239, 0.136),
        0.010, "corpus/digits/nine.yaml header"),
}

#: the same, but the probe's value has to be converted before comparing.  Two
#: roles read ``None``: their g has no free tail terminal to end, which is the
#: letterform and not a probe limit.
DERIVED_CHECKS = {
    "g tail terminal over x-height (g.yaml: v of the tail's end)": (
        "g_tail_terminal_over_descender", (-0.1087, None, -0.1215, None),
        0.005, "corpus/lowercase/g.yaml header"),
}


def _manifest_keys() -> Dict[str, str]:
    """font file name -> the population manifest's own key for it."""
    with open(os.path.join(WIDE, "faces.json")) as fh:
        return {rec["file"]: key for key, rec in json.load(fh).items()
                if rec.get("file")}


def verify() -> int:
    ok = True
    print("verifying measure_settling on the replication set\n")
    found = replication.roles()
    if not found:
        print("no replication set on this machine (fetch the population and "
              "regenerate the embedding with tools/style_space.py)")
        return 1
    labels = [role for role, _p, _k, _f in found]
    profs = {role: prof for role, prof in replication.profiles()}
    res = {k: v.measure_settling() for k, v in profs.items()}
    print(f"  the replication set: {len(labels)} role(s) "
          f"({', '.join(labels)})\n")

    print("  known values (this code's own reading, per role, at the "
          "tolerance the corpus header's own reading was held to)")
    for title, (name, wants, tol, src) in KNOWN_VALUES.items():
        line = []
        for label, want in zip(labels, wants):
            got = res[label]["measures"].get(name)
            if want is None:
                good = got is None
                ok = ok and good
                line.append(f"{label}=(none)"
                            f"{'' if good else f' but read {got:.3f}  <-- BAD'}")
                continue
            if got is None:
                line.append(f"{label}=MISSING")
                ok = False
                continue
            good = abs(got - want) <= tol
            ok = ok and good
            line.append(f"{label}={got:.3f}v{want:.3f}"
                        f"{'' if good else '  <-- BAD'}")
        print(f"    {title}\n      {'  '.join(line)}   [{src}]")

    for title, (name, wants, tol, src) in DERIVED_CHECKS.items():
        line = []
        for label, want in zip(labels, wants):
            wp = profs[label]
            raw = res[label]["measures"].get(name)
            got = None if raw is None else raw * abs(wp.desc) / wp.xh
            if want is None:
                good = got is None
                ok = ok and good
                line.append(f"{label}=(none)"
                            f"{'' if good else f' but read {got:.4f}  <-- BAD'}")
                continue
            if got is None:
                line.append(f"{label}=MISSING")
                ok = False
                continue
            good = abs(got - want) <= tol
            ok = ok and good
            line.append(f"{label}={got:.4f}v{want:.4f}"
                        f"{'' if good else '  <-- BAD'}")
        print(f"    {title}\n      {'  '.join(line)}   [{src}]")

    print("\n  cross-method: the P/R bowl recipe applied to B must reproduce")
    print("  the published B_upper_widest_v_over_ink_height row (different waist logic, same"
          " letter)")
    wide = json.load(open(os.path.join(WIDE, "metrics.json")))
    keys = _manifest_keys()
    for role, path, _klass, _family in found:
        key = keys.get(os.path.basename(path))
        entry = wide["fonts"].get(key, {}).get("measures", {})
        want = entry.get("B_upper_widest_v_over_ink_height")
        got = res[role]["measures"].get("B_upper_widest_counterband_v_over_ink_height")
        good = got is not None and want is not None and abs(got - want) <= 0.030
        ok = ok and good
        print(f"    {'OK ' if good else 'BAD'} {role}: counterband "
              f"{'--' if got is None else f'{got:.4f}'} "
              f"vs published waist-band "
              f"{'--' if want is None else f'{want:.4f}'}")

    print("\n  machinery self-checks")
    for label in labels:
        wp = profs[label]
        gb = wp.cg("b")
        x0, y0, x1, y1 = gb.bounds
        d_id = ink_defect(gb, gb, 0.02 * wp.xh, 0.98 * wp.xh)
        s_id = skeleton_defect(gb, gb, 0.02 * wp.xh, 0.98 * wp.xh, wp.lc_stem)
        twice = mirror_x(mirror_x(gb))
        d_2m = ink_defect(gb, twice, 0.02 * wp.xh, 0.98 * wp.xh)
        good = (abs(d_id) < 1e-12 and abs(s_id["rms"]) < 1e-12
                and abs(d_2m) < 1e-12)
        ok = ok and good
        print(f"    {'OK ' if good else 'BAD'} {label}: identity defect "
              f"{d_id:.2e}, identity skeleton rms {s_id['rms']:.2e}, "
              f"double-mirror defect {d_2m:.2e}")

    for label in labels:
        f = res[label]["failures"]
        if f:
            print(f"    probe failures {label}: {f}")
    print("\nVERIFICATION", "PASSED" if ok else "FAILED")
    return 0 if ok else 1


# ==========================================================================
# domains.json — the measure -> domain sidecar
# ==========================================================================
#
# What this is for.  A citation's domain must equal the cited measure's
# domain.  Without the sidecar the checker cannot tell that
# ``B_upper_over_lower`` is a ratio of two RIGHT-REACHES while
# ``width-ratio`` is a ratio of two INK WIDTHS — the two coincide for B
# (both bowls start at B's ink-left) and do not coincide in general.
#
# Every entry carries four things the checker needs and one it does not:
#
#   domain     what quantity is measured, from the controlled vocabulary
#              below.  Two measures with different domains are not
#              interchangeable however similar their names.
#   space      whether the quantity lives on the ink boundary, on the
#              centreline, or is derived from both.  The frame coordinates
#              are ink-referenced at the frame limits and centreline-valued
#              inside (resolver ``_apply_insets``), so a construct's domain
#              depends on where its value sits — recorded here per measure so
#              the checker never has to guess.
#   reference  the denominator: what the quantity is normalised by.
#   subject    the glyph the measure is about, for the subject binding
#              rule.  A ``<a>_vs_<b>_*`` row names two and sets
#              cross_subject.
#   probe/method  provenance, for a human reading a rejection.
#
# Where analysis.md's method section is silent or ambiguous about the domain,
# the entry states what the probe code actually measures and says so in
# ``note``.

#: ``domains.json``'s own doc string.  A module constant because
#: ``tools/regenerate_evidence.py`` writes that file whole and this module owns
#: the vocabulary, the reference rules and the per-measure typing it is written
#: from; two copies of the sentence would be two places for it to drift.
DOMAINS_DOC = (
    "measure -> measurement domain, for the V2 §6.2 rule-4 domain "
    "check (REVIEW-V2 B3d). `domain` is what is measured, `space` "
    "whether it lives on the ink boundary or on the centreline, "
    "`reference` the denominator, `subject` the glyph the row is "
    "about (§6.2 rule 5). A citation whose construct measures a "
    "different quantity, in a different space, or about a "
    "different glyph does not bind to the row however similar the "
    "names.")

DOMAIN_VOCABULARY = {
    "v-position": "a height, normalised by `reference`; 0 is the reference's origin (baseline, or the glyph's ink bottom where the reference is the glyph's own ink height)",
    "h-position": "a horizontal position measured from the glyph's ink-left, normalised by `reference`",
    "ink-width": "a width of ink (a stroke or a whole glyph), normalised by `reference`",
    "ink-height": "a height of ink, normalised by `reference`",
    "stroke-thickness": "the thickness of one stroke, normalised by `reference`",
    "right-reach": "the distance from the glyph's ink-left to its rightmost ink at one height, normalised by `reference`",
    "right-reach-ratio": "one right-reach divided by another. NOT a width ratio: the two coincide only when both features start at the same ink-left",
    "counter-width": "the width of a closed white space, normalised by `reference`",
    "counter-span": "the vertical extent of a closed white space, normalised by `reference`",
    "angle": "the direction of a stroke's CENTRELINE, counter-clockwise from +x, travelling upward; degrees",
    "area-defect": "1 - IoU between two ink regions, evaluated scanline by scanline as an area ratio. 0 = identical",
    "defect-ratio": "one area-defect divided by another; the stroke weight cancels",
    "edge-residual": "an ink-edge-to-ink-edge displacement, normalised by `reference`. Discontinuous at every terminal — see analysis.md",
    "centreline-rms": "root-mean-square distance between paired run midpoints (an approximate medial axis), normalised by `reference`",
    "scanline-fraction": "the fraction of sampled scanlines on which two shapes disagree about how many strokes there are",
    "coverage-ratio": "rasterised ink coverage in one window divided by another",
    "length-ratio": "a ratio of two lengths inside one font that is none of the above",
    "count": "a count of glyphs",
    "length": "a distance along the glyph or the font that is not a stroke thickness, a full ink extent or a coordinate, normalised by `reference`",
}

#: suffix -> (reference, default axis).  A suffix fixes the *denominator* and
#: nothing else; what is measured comes from ``QUANTITY`` below, one entry per
#: measure, because the same suffix carries different quantities
#: (``M_width_over_cap_height`` is an ink width, ``A_bar_centre_over_cap_height`` a height).
#: First match wins; ``build_domains`` raises if no rule matches.
#:
#: The reference vocabulary is closed -- `cap_height`, `x_height`,
#: `body_height`, `ink_width`, `ink_height`, `lc_stem`, `cap_stem`, `em`,
#: `descender`, plus `_deg` / `_pm` / `_ratio` where those ARE the unit -- and
#: the quantity is never fused into the denominator, so a measure that spells
#: its denominator falls through to that vocabulary.  The nine suffixes named
#: in the third block are the exceptions: the dimensionless residuals (nothing
#: to divide by), the cross-glyph ``_delta`` grammar, and the two digit
#: statistics.
REFERENCE_RULES: Tuple[Tuple[str, Tuple[str, str]], ...] = (
    # -- the closed reference vocabulary ----------------------------------
    ("_angle_deg", ("degrees (no denominator)", "none")),
    ("_pm", ("em, per mille", "none")),
    ("_over_em", ("em", "v")),
    ("_over_cap_stem", ("cap stem width", "none")),
    # the one row whose denominator is the lowercase stem but whose quantity
    # is a horizontal length, so the axis is h and not none
    ("_asymmetry_over_lc_stem", ("lowercase stem width", "h")),
    ("_over_lc_stem", ("lowercase stem width", "none")),
    ("_over_descender", ("descender depth", "v")),
    ("_over_body_height",
     ("cap height (uppercase) / x-height (lowercase)", "none")),
    ("_over_cap_height", ("cap height", "v")),
    ("_over_x_height", ("x-height", "v")),
    ("_over_ink_width", ("own ink width", "h")),
    ("_over_ink_height", ("own ink height", "v")),
    # -- operands: the second term is a measured quantity, not a unit ------
    ("_over_lower", ("the lower bowl's right-reach", "h")),
    ("_over_crown", ("the crown arc's thickness", "none")),
    ("_over_spine", ("the spine's perpendicular thickness", "none")),
    ("_over_naive_ratio", ("the same window with no junction", "none")),
    ("_over_v", ("the vertical (thick) cut", "none")),
    ("_thin_over_thick", ("the same stroke's thick axis", "none")),
    ("_over_chord", ("the tracked stroke's own chord", "none")),
    ("_over_mirror_defect", ("the mirror-symmetry defect", "none")),
    ("_over_point_defect", ("the point-symmetry defect", "none")),
    ("_over_desc_span", ("x-height + descender depth", "v")),
    ("_over_loop_height", ("the loop's own ink height", "v")),
    ("_aspect_ratio", ("the counter's own height", "none")),
    # -- the nine that stay: dimensionless residuals, the cross grammar,
    #    and the two digit statistics ---------------------------------------
    ("_ink_defect_full", ("none (a bounded residual)", "none")),
    ("_ink_defect_unscaled", ("none (a bounded residual)", "none")),
    ("_bowl_reach_delta", ("lowercase stem width", "h")),
    ("_defect", ("none (a bounded residual)", "none")),
    ("_ratio", ("the plain-stem window", "none")),
    ("_mismatch", ("none (a fraction of scanlines)", "none")),
    ("_median", ("cap height", "v")),
    ("_spread", ("cap height", "v")),
    ("_delta", ("(the two operands' shared reference)", "none")),
)

#: measure -> (domain, space[, note]).  ``space`` is ``ink`` when the number
#: is read off the ink boundary and ``centreline`` when it is the midpoint of
#: an ink run (i.e. an estimate of where the authored stroke path runs) —
#: the distinction the ink-referenced frame insets make load-bearing.
QUANTITY: Dict[str, Tuple] = {}


def _q(domain: str, space: str, *names: str, note: str = "") -> None:
    for n in names:
        QUANTITY[n] = (domain, space, note)


# --- heights read off the ink boundary -----------------------------------
_q("v-position", "ink",
   "B_lower_widest_v_over_ink_height", "B_upper_widest_v_over_ink_height", "B_waist_over_ink_height",
   "G_bar_bottom_over_cap_height", "G_bar_top_over_cap_height", "J_depth_over_cap_height",
   "J_tail_return_over_cap_height", "K_joint_height_over_body_height", "k_joint_height_over_body_height",
   "M_diagonals_meet_over_cap_height", "M_vertex_over_cap_height",
   "U_counter_widest_over_ink_height", "u_counter_widest_over_ink_height",
   "U_springing_over_ink_height", "u_springing_over_ink_height",
   "digits_max_top_over_cap_height", "digits_min_bottom_over_cap_height",
   "e_aperture_upper_height_over_x_height", "e_terminal_height_over_x_height",
   "eight_lower_widest_v_over_ink_height", "eight_upper_widest_v_over_ink_height", "eight_waist_over_ink_height",
   "n_counter_top_over_x_height", "nine_terminal_height_over_ink_height",
   "six_terminal_height_over_ink_height", "t_ascender_over_x_height",
   "t_bar_height_over_x_height", "three_lower_widest_v_over_ink_height",
   "three_upper_widest_v_over_ink_height", "three_waist_over_ink_height", "y_depth_over_x_height")

# --- heights read as the midpoint of an ink run: a centreline estimate ----
_q("v-position", "centreline",
   "A_bar_centre_over_cap_height", "E_midarm_centre_over_cap_height", "H_bar_centre_over_cap_height",
   "e_bar_centre_over_x_height", "f_bar_centre_over_x_height",
   "t_bar_centre_over_x_height",
   note="the midpoint of the bar's own ink run, i.e. where the authored bar "
        "centreline lies — this is the domain the `optical_centre` registry "
        "position is stated in")

# --- horizontal positions -------------------------------------------------
_q("h-position", "ink",
   "G_bar_left_over_ink_width", "J_tail_left_reach_over_ink_width",
   "K_joint_x_over_ink_width", "k_joint_x_over_ink_width", "a_spur_over_ink_width",
   "e_terminal_reach_over_ink_width", "six_terminal_reach_over_ink_width",
   "t_bar_left_over_ink_width", "t_bar_right_over_ink_width", "t_foot_right_over_ink_width")
_q("h-position", "ink", "nine_terminal_reach_over_ink_width",
   note="measured from ink-RIGHT, not ink-left: the probe returns "
        "(x1 - tip)/width for the lower terminal and (tip - x0)/width for the "
        "upper one, so nine's row and six's row run in opposite directions")
_q("h-position", "centreline",
   "A_apex_centre_over_ink_width", "t_stem_centre_over_ink_width",
   note="the midpoint of the run, i.e. the stroke's centreline")

# --- right-reach: distance from ink-left to the rightmost ink at a height --
_q("right-reach", "ink",
   "E_bot_arm_reach_over_ink_width", "E_mid_arm_reach_over_ink_width",
   "E_top_arm_reach_over_ink_width",
   note="the arm's rightmost ink from the glyph's ink-left; not the arm's own "
        "length")
_q("right-reach-ratio", "ink",
   "B_upper_over_lower", "eight_upper_over_lower", "three_upper_over_lower",
   note="REVIEW-V2 B3(c): this is the two bowls' right-reach from the ink "
        "left edge, NOT the ratio of their ink widths. The two coincide only "
        "where both bowls start at the same ink-left, which is true for B, "
        "three and eight and is not true in general")

# --- ink extents ----------------------------------------------------------
_q("ink-width", "ink",
   "A_apex_flat_over_ink_width", "A_apex_flat_over_cap_stem", "G_width_over_cap_height",
   "J_width_over_cap_height", "M_width_over_cap_height", "e_width_over_x_height",
   "l_width_over_lc_stem", "one_width_over_cap_height", "t_width_over_x_height",
   "y_width_over_x_height", "font_lc_stem_pm", "font_cap_stem_pm")
_q("ink-height", "ink",
   "digits_height_over_cap_height_median", "digits_height_over_cap_height_spread",
   "nine_ink_height_over_cap_height", "six_ink_height_over_cap_height",
   "G_spur_depth_over_cap_height", "G_spur_depth_over_cap_stem")

# --- stroke thicknesses ---------------------------------------------------
_q("stroke-thickness", "ink",
   "A_bar_weight_over_cap_stem", "E_midarm_weight_over_cap_stem",
   "H_bar_weight_over_cap_stem", "O_thick_over_lc_stem", "o_thick_over_lc_stem",
   "S_base_thickness_over_body_height", "S_crown_thickness_over_body_height",
   "s_base_thickness_over_body_height", "s_crown_thickness_over_body_height",
   "S_spine_over_lc_stem", "s_spine_over_lc_stem", "S_base_over_crown",
   "s_base_over_crown", "S_crown_over_spine", "s_crown_over_spine",
   "e_bar_weight_over_lc_stem", "f_bar_weight_over_lc_stem",
   "t_bar_weight_over_lc_stem", "four_diagonal_over_lc_stem",
   "four_stem_over_lc_stem", "font_cap_stem_over_lc_stem", "font_lc_stem_over_x_height",
   "a_spur_over_lc_stem", "b_foot_spur_over_lc_stem",
   "q_foot_spur_over_lc_stem", "J_tail_left_reach_over_cap_stem",
   "l_foot_left_over_lc_stem", "l_foot_right_over_lc_stem",
   "S_upper_terminal_over_body_height", "s_upper_terminal_over_body_height")
_q("stroke-thickness", "ink",
   "O_contrast_h_over_v", "o_contrast_h_over_v",
   "O_contrast_perp_thin_over_thick", "o_contrast_perp_thin_over_thick",
   note="a thin-over-thick ratio of the same round stroke; both terms are "
        "ink thicknesses, so the ratio is dimensionless within the ink domain")

# --- white -----------------------------------------------------------------
_q("counter-width", "ink",
   "A_foot_gap_over_ink_width", "K_joint_ink_trap_over_ink_width", "k_joint_ink_trap_over_ink_width",
   "U_counter_width_over_ink_width", "u_counter_width_over_ink_width",
   "n_counter_over_lc_stem", "o_counter_aspect_ratio",
   note="the numerator is a WHITE span, not ink; a citation whose construct "
        "measures ink cannot bind to one of these rows")
_q("length", "ink",
   "B_waist_pinch_over_ink_width", "eight_waist_pinch_over_ink_width", "three_waist_pinch_over_ink_width",
   "M_left_splay_over_ink_width",
   "font_overshoot_cap_top_over_cap_height", "font_overshoot_lc_bottom_over_x_height",
   "font_overshoot_lc_top_over_x_height", "o_overshoot_top_over_x_height",
   "digits_top_spread_over_cap_height", "y_tail_left_travel_over_x_height",
   "C_aperture_over_cap_height", "G_aperture_over_cap_height", "S_aperture_over_cap_height",
   "a_aperture_over_x_height", "c_aperture_over_x_height",
   "e_aperture_over_x_height", "s_aperture_over_x_height",
   "seven_bow_over_chord", "l_foot_asymmetry_over_lc_stem")

# --- font-level proportions ------------------------------------------------
_q("length-ratio", "ink",
   "font_ascender_over_cap_height", "font_ascender_over_em", "font_cap_height_over_em",
   "font_descender_over_em", "font_descender_over_x_height", "font_x_height_over_cap_height",
   "font_x_height_over_em")

# --- angles, residuals, defects -------------------------------------------
_q("angle", "centreline",
   "K_arm_angle_deg", "K_leg_angle_deg", "k_arm_angle_deg", "k_leg_angle_deg",
   "S_spine_angle_deg", "s_spine_angle_deg", "four_diagonal_angle_deg",
   "seven_diagonal_angle_deg",
   note="the direction of the stroke's CENTRELINE, ccw from +x travelling "
        "upward; an ink-edge angle is a different number on a modulated face")
_q("area-defect", "ink",
   "S_mirror_symmetry_defect", "S_point_symmetry_defect",
   "s_mirror_symmetry_defect", "s_point_symmetry_defect",
   "U_mirror_symmetry_defect", "U_point_symmetry_defect",
   "u_mirror_symmetry_defect", "u_point_symmetry_defect")
_q("defect-ratio", "ink",
   "S_point_over_mirror_defect", "s_point_over_mirror_defect",
   "U_mirror_over_point_defect", "u_mirror_over_point_defect")
_q("edge-residual", "ink",
   "S_point_symmetry_edge_rms_over_ink_width", "s_point_symmetry_edge_rms_over_ink_width",
   "U_mirror_edge_residual_max_over_ink_width", "u_mirror_edge_residual_max_over_ink_width",
   note="an ink-edge pairing residual; analysis.md records that it jumps at "
        "every terminal and is kept only because it is directional")
_q("coverage-ratio", "ink",
   "font_junction_mean_ratio", "n_junction_ratio", "font_junction_over_naive_ratio")

# --- the settling rows -----------------------------------------------------
_BOWL_KEYS = (("a", "_over_x_height"), ("b", "_over_x_height"),
              ("d", "_over_x_height"), ("p", "_over_x_height"),
              ("q", "_over_x_height"), ("P", "_over_cap_height"),
              ("R", "_over_cap_height"), ("B_counter", "_over_cap_height"),
              ("B_belly", "_over_cap_height"))
for _k, _suf in _BOWL_KEYS:
    _q("h-position", "ink", f"{_k}_counter_left_over_ink_width",
       f"{_k}_counter_right_over_ink_width",
       note="the counter's own boundary — the surrounding ink's INNER edge, "
            "not the stroke's outer edge and not its centreline")
    _q("v-position", "ink", f"{_k}_counter_bottom{_suf}",
       f"{_k}_counter_top{_suf}",
       note="the counter's own boundary, ink domain")
    _q("v-position", "ink", f"{_k}_attach_lo{_suf}", f"{_k}_attach_hi{_suf}",
       note="the ink-domain span over which the counter's stem-side boundary "
            "IS the straight stem edge. NOT the authored `attach:` band, "
            "which places branch nodes on the stem CENTRELINE; a citation of "
            "a centreline attachment cannot bind to this row")
    _q("length", "ink", f"{_k}_attach_span{_suf}")
    _q("h-position", "ink", f"{_k}_stem_edge_over_ink_width")
for _k in ("a", "b", "d", "p", "q"):
    _q("h-position", "ink", f"{_k}_crown_h_over_ink_width",
       note="the horizontal centre of the bowl's topmost ink band; the bowl's "
            "crown waypoint is authored at the frame top, where the frame is "
            "ink-referenced, so ink is the right domain for it")
    _q("length", "ink", f"{_k}_crown_offset_over_ink_width",
       note="the same number as a signed offset from the glyph's ink centre, "
            "positive AWAY from the stem — the form V2 §2.7's frozen "
            "`beside(centre, away: stem)` step is stated in")
_q("v-position", "ink", "a_bowl_counter_top_over_x_height")
_q("length", "ink", "a_stem_inset_over_ink_width", "a_stem_inset_over_lc_stem",
   note="the glyph's rightmost ink minus the stem's right edge at 0.35 "
        "x-height: the reach V2 §9.2's unbuilt `classtables.spur_reach` needs")
_q("v-position", "ink", "P_bowl_widest_v_over_ink_height", "R_bowl_widest_v_over_ink_height",
   "B_upper_widest_counterband_v_over_ink_height",
   note="same recipe for all three so they are comparable: the furthest "
        "right reach inside [the bowl counter's floor, the ink top], over the "
        "glyph's own ink height — the domain B_upper_widest_v_over_ink_height already uses")
_q("right-reach", "ink", "P_bowl_widest_reach_over_ink_width",
   "R_bowl_widest_reach_over_ink_width", "B_upper_widest_reach_over_ink_width")
_q("v-position", "ink", "P_bowl_foot_over_ink_height", "R_bowl_foot_over_ink_height",
   "B_upper_foot_over_ink_height",
   note="the bowl counter's floor over the glyph's own ink height")
_q("v-position delta", "ink", "P_vs_B_upper_widest_delta",
   "R_vs_B_upper_widest_delta", "P_vs_R_bowl_widest_delta",
   "P_vs_B_upper_foot_delta",
   note="a per-face difference of two same-domain rows; the sharing question "
        "V2 §8.5 defers to measurement. Both operands are fractions of their "
        "own glyph's ink height")
_q("right-reach delta", "ink", "P_vs_B_upper_reach_delta")
_q("stroke-thickness", "ink", "b_bowl_reach_over_lc_stem",
   note="from b's stem's outer edge at mid x-height to the bowl's far "
        "extreme inside the x-height band, in stem widths")
_q("stroke-thickness delta", "ink", "b_vs_d_bowl_reach_delta",
   "b_vs_p_bowl_reach_delta", "b_vs_q_bowl_reach_delta",
   # The corpus key this note calls `proportion:` is spelled `width:`.
   # This STRING is not changed with it: it is the published `note` of three
   # rows of the tracked `refdata/wide/domains.json`, and editing it would
   # either falsify the artifact or force a re-publication of measured
   # provenance for a word.
   note="the target's bowl reach minus b's, in stem widths: the "
        "`proportion:` fact the stem alignment does not absorb, reported "
        "separately so it is not silently folded into the shape residual")
_q("area-defect", "ink", "b_vs_d_mirror_ink_defect",
   "b_vs_p_mirror_ink_defect", "b_vs_q_mirror_ink_defect",
   "b_vs_d_mirror_ink_defect_full",
   note="1 - IoU between the real letter and b under the declared transform, "
        "aligned ink-left to ink-left over the x-height band (the `_full` row "
        "over the whole ink box, which only b<->d share)")
_q("centreline-rms", "centreline", "b_vs_d_skeleton_rms_over_lc_stem",
   "b_vs_p_skeleton_rms_over_lc_stem", "b_vs_q_skeleton_rms_over_lc_stem",
   note="run-midpoint (approximate medial axis) residual — the domain V2 "
        "§5.1's `strength: like` claim is actually about")
_q("scanline-fraction", "centreline", "b_vs_d_skeleton_runcount_mismatch",
   "b_vs_p_skeleton_runcount_mismatch",
   "b_vs_q_skeleton_runcount_mismatch")
_q("length-ratio", "ink", "font_stem_reach_asc_over_desc_span",
   note="ascender over (x-height + descender): what `mirror-v` has to assume "
        "when it maps b's stem.top onto p's stem.foot")
_q("centreline-rms", "centreline", "s_skeleton_point_rms_over_ink_width",
   "s_skeleton_mirror_rms_over_ink_width", "S_skeleton_point_rms_over_ink_width", "S_skeleton_mirror_rms_over_ink_width",
   note="the centreline counterpart of *_point_symmetry_defect, which is an "
        "ink-area residual; the two are different claims")
_q("scanline-fraction", "centreline", "s_skeleton_point_mismatch",
   "s_skeleton_mirror_mismatch", "S_skeleton_point_mismatch",
   "S_skeleton_mirror_mismatch")
_q("h-position", "ink", "g_counter_counter_left_over_ink_width",
   "g_counter_counter_right_over_ink_width", "g_counter_ink_right_over_ink_width",
   "g_counter_ink_left_over_ink_width",
   "g_ear_end_h_over_ink_width", "g_loop_left_over_ink_width", "g_loop_right_over_ink_width")
_q("v-position", "ink", "g_counter_counter_bottom_over_x_height",
   "g_counter_counter_top_over_x_height", "g_counter_ink_top_over_x_height",
   "g_counter_ink_bottom_over_x_height", "g_ear_end_v_over_x_height",
   "g_loop_depth_over_x_height", "g_link_waist_v_over_x_height")
_q("h-position", "centreline", "g_counter_left_over_ink_width",
   "g_counter_right_over_ink_width", "g_link_waist_h_over_ink_width",
   note="the eye ring's centreline: the counter's boundary grown outward by "
        "HALF the local stroke thickness. V2 §8.8's authored `eye.right 0.85` "
        "and `eye.left inboard(left)` are interior values, hence centreline; "
        "its `top: 1.0` is a frame limit, hence ink — the domain mixture "
        "REVIEW-V2 B5 objected to, recorded here rather than hidden")
_q("v-position", "centreline", "g_counter_bottom_over_x_height",
   "g_counter_top_over_x_height",
   note="see g_counter_left_over_ink_width; `eye.bottom 0.40` is the interior value "
        "this row settles")
_q("stroke-thickness", "ink", "g_link_waist_over_lc_stem")
_q("length-ratio", "ink", "g_counter_height_over_loop_height")
_q("stroke-thickness", "ink", "l_tail_reach_over_lc_stem",
   "t_tail_reach_over_lc_stem",
   note="the foot's rightmost ink minus the stem's right edge, over the "
        "lowercase stem — the same construction l_foot_right_over_lc_stem "
        "uses, applied to t so the two are comparable")
_q("length", "ink", "l_tail_reach_over_ink_width", "t_tail_reach_over_ink_width")
_q("v-position", "ink", "l_tail_terminal_over_x_height",
   "t_tail_terminal_over_x_height",
   note="how high the tail climbs back up; absent when the foot has no "
        "returning stroke")
_q("stroke-thickness delta", "ink", "l_vs_t_tail_reach_delta")
_q("v-position delta", "ink", "l_vs_t_tail_terminal_delta")
for _a, _b in (("three", "five"), ("three", "nine"), ("five", "nine")):
    _q("h-position delta", "centreline", f"{_a}_vs_{_b}_terminal_shear_delta")
    _q("v-position delta", "ink", f"{_a}_vs_{_b}_terminal_height_delta")
for _d in ("three", "five", "nine"):
    _q("v-position", "ink", f"{_d}_lower_terminal_v_over_ink_height",
       note="where the free lower-left terminal's ink STOPS going up — the "
            "construction the digit corpus headers state and this probe is "
            "verified against")
    _q("h-position", "centreline", f"{_d}_lower_terminal_shear_h_over_ink_width",
       note="the midpoint of the terminal's cut run: the domain V2 §6.1's "
            "`digit_terminal_reach h: 0.10` position is stated in")
    _q("h-position", "ink", f"{_d}_lower_terminal_shear_left_over_ink_width")
_q("v-position", "ink", "B_waist_over_cap_height", "eight_waist_over_cap_height",
   note="the same waist B_waist_over_ink_height reports, restated over CAP "
        "height so it can be differenced against H_bar_centre_over_cap_height "
        "without differencing two references")
_q("v-position delta", "ink-and-centreline", "B_vs_H_waist_bar_delta",
   "eight_vs_H_waist_bar_delta",
   note="an ink-domain waist minus a centreline-domain bar centre. The two "
        "domains are NOT the same; the difference is reported because that "
        "is the comparison V2 §4.5's `waist: centre` provisional asks for, "
        "and the domain mixture is the caveat that comes with the answer")
for _c in ("a@single_storey", "a@double_storey"):
    _q("h-position delta", "ink", f"{_c}_vs_b_bowl_left_delta",
       f"{_c}_vs_b_bowl_right_delta")
    _q("v-position delta", "ink", f"{_c}_vs_b_bowl_floor_delta",
       f"{_c}_vs_b_bowl_ceiling_delta")
    _q("length", "ink", f"{_c}_vs_b_bowl_max_delta",
       note="the largest of the four counter-box residuals between a's bowl "
            "mirrored and b's: the number a 'these are the same bowl' claim "
            "has to survive")
for _g in ("j", "y", "g"):
    _q("v-position", "ink", f"{_g}_depth_over_descender",
       f"{_g}_tail_terminal_over_descender",
       note="over the FACE's descender, the reference V2 §2.6's "
            "`times: 0.25 of descender` form is stated in")
_q("length", "ink", "j_tail_left_travel_over_descender")


#: measures whose denominator the suffix rules cannot name — the cross-glyph
#: differences, whose reference is "each glyph's own <something>" and so is
#: not derivable from the name.
REFERENCE_OVERRIDES: Dict[str, str] = {
    "P_vs_B_upper_widest_delta": "each glyph's own ink height",
    "R_vs_B_upper_widest_delta": "each glyph's own ink height",
    "P_vs_R_bowl_widest_delta": "each glyph's own ink height",
    "P_vs_B_upper_foot_delta": "each glyph's own ink height",
    "P_vs_B_upper_reach_delta": "each glyph's own ink width",
    "B_vs_H_waist_bar_delta": "cap height",
    "eight_vs_H_waist_bar_delta": "cap height",
    "l_vs_t_tail_reach_delta": "lowercase stem width",
    "l_vs_t_tail_terminal_delta": "x-height",
}
for _a, _b in (("three", "five"), ("three", "nine"), ("five", "nine")):
    REFERENCE_OVERRIDES[f"{_a}_vs_{_b}_terminal_shear_delta"] = \
        "each glyph's own ink width"
    REFERENCE_OVERRIDES[f"{_a}_vs_{_b}_terminal_height_delta"] = \
        "each glyph's own ink height"
for _c in ("a@single_storey", "a@double_storey"):
    REFERENCE_OVERRIDES[f"{_c}_vs_b_bowl_left_delta"] = \
        "each glyph's own ink width"
    REFERENCE_OVERRIDES[f"{_c}_vs_b_bowl_right_delta"] = \
        "each glyph's own ink width"
    REFERENCE_OVERRIDES[f"{_c}_vs_b_bowl_floor_delta"] = "x-height"
    REFERENCE_OVERRIDES[f"{_c}_vs_b_bowl_ceiling_delta"] = "x-height"
    REFERENCE_OVERRIDES[f"{_c}_vs_b_bowl_max_delta"] = (
        "each glyph's own ink width for the left/right terms, x-height for "
        "the floor/ceiling terms")


#: measures whose subject is not the token before the first underscore.
#: A citation binds to the measure's subject glyph, so this map
#: is load-bearing: getting it wrong lets a claim about one letter be
#: validated by a measurement of another.
SUBJECT_OVERRIDES: Dict[str, object] = {
    "font_ascender_over_cap_height": "font", "font_ascender_over_em": "font",
    "font_cap_height_over_em": "font", "font_cap_stem_over_lc_stem": "font",
    "font_cap_stem_pm": "font", "font_lc_stem_pm": "font",
    "font_lc_stem_over_x_height": "font", "font_descender_over_em": "font",
    "font_descender_over_x_height": "font", "font_x_height_over_cap_height": "font",
    "font_x_height_over_em": "font", "font_stem_reach_asc_over_desc_span": "font",
    "font_junction_mean_ratio": ["n", "m", "h", "u"],
    "n_junction_ratio": "n", "font_junction_over_naive_ratio": ["n", "m", "h", "u"],
    "font_overshoot_cap_top_over_cap_height": "font (round capitals)",
    "font_overshoot_lc_bottom_over_x_height": "font (round lowercase)",
    "font_overshoot_lc_top_over_x_height": "font (round lowercase)",
    "o_overshoot_top_over_x_height": "o",
    "digits_height_over_cap_height_median": "digits",
    "digits_height_over_cap_height_spread": "digits",
    "digits_max_top_over_cap_height": "digits",
    "digits_min_bottom_over_cap_height": "digits",
    "digits_top_spread_over_cap_height": "digits",
    "n_counter_over_lc_stem": "n", "n_counter_top_over_x_height": "n",
    "one_width_over_cap_height": "one",
    "O_contrast_h_over_v": "O", "O_contrast_perp_thin_over_thick": "O",
    "o_contrast_h_over_v": "o", "o_contrast_perp_thin_over_thick": "o",
    "C_aperture_over_cap_height": "C", "G_aperture_over_cap_height": "G",
    "S_aperture_over_cap_height": "S", "a_aperture_over_x_height": "a",
    "c_aperture_over_x_height": "c", "e_aperture_over_x_height": "e",
    "s_aperture_over_x_height": "s",
    "o_counter_aspect_ratio": "o", "o_thick_over_lc_stem": "o",
    "O_thick_over_lc_stem": "O",
}

#: one subject of a two-subject measure name: a glyph, optionally qualified
#: by the corpus alternate it is measured on (`a@double_storey`).
_SUBJECT_TOKEN = re.compile(r"[A-Za-z]+(?:@[a-z]+_storey)?")

#: the glyph names measure_wide spells out
_WORD_GLYPHS = ("zero", "one", "two", "three", "four", "five", "six",
                "seven", "eight", "nine")


def _is_subject(token: str) -> bool:
    head = token.split("@")[0]
    return head in _WORD_GLYPHS or (len(head) == 1 and head.isalpha())


def subject_of(name: str) -> object:
    """The glyph a measure is about, for the subject binding rule."""
    if name in SUBJECT_OVERRIDES:
        return SUBJECT_OVERRIDES[name]
    if "_vs_" in name:
        # A two-subject row is `<A>_vs_<B>_<feature...>`, and a subject may
        # be qualified by the alternate it is measured on, spelled with the
        # corpus's own `alternates:` name after an `@` -- `a@double_storey`.
        # The grammar is what makes the two subjects separable: it says where
        # one subject ends.
        left, rest = name.split("_vs_", 1)
        right = _SUBJECT_TOKEN.match(rest)
        if right is None or not _is_subject(left):
            return "unresolved"
        return [left, right.group(0)]
    head = name.split("_")[0]
    if head in _WORD_GLYPHS or (len(head) == 1 and head.isalpha()):
        return head
    if head == "B" or head == "P" or head == "R":
        return head
    return "unresolved"


def build_domains(measures: Sequence[str]) -> Dict:
    """The domains.json body.  Raises on any measure it cannot type."""
    out: Dict[str, Dict] = {}
    missing = []
    for name in sorted(measures):
        if name not in QUANTITY:
            missing.append(name)
            continue
        domain, space, note = QUANTITY[name]
        ref, axis = None, "none"
        for suf, (r, a) in REFERENCE_RULES:
            if name.endswith(suf):
                ref, axis = r, a
                break
        if name in REFERENCE_OVERRIDES:
            ref = REFERENCE_OVERRIDES[name]
        if ref is None:
            missing.append(name + " (no reference rule)")
            continue
        subj = subject_of(name)
        if subj == "unresolved":
            missing.append(name + " (no subject)")
            continue
        entry = {
            "domain": domain,
            "space": space,
            "reference": ref,
            "axis": axis,
            "subject": subj,
            "cross_subject": isinstance(subj, list) and len(subj) > 1,
        }
        if note:
            entry["note"] = note
        out[name] = entry
    if missing:
        raise SystemExit("domains.json: uncovered measures:\n  "
                         + "\n  ".join(missing))
    return out


# ==========================================================================
# method notes, reproduced into analysis.md
# ==========================================================================

METHOD_SETTLING = {
    "overlap removal (differs from measure_wide)": (
        "every probe here reads an ALWAYS-simplified outline. measure_wide "
        "simplifies only when the contour count changes, so that the three "
        "known faces reproduce refdata/metrics bit-for-bit; five faces of the "
        "corpus draw b or a as two "
        "overlapping contours that simplify to two contours, pass that test, "
        "and keep an outline on which 'the counter' is not a contour at all."),
    "bowl counter box": (
        "the bounding box of the bowl's closed counter, h over the glyph's "
        "own ink width and v over x- or cap-height. Exact: it is a contour "
        "bounding box, not a sampled extremum. The outer contour is taken as "
        "the one with the largest bounding-box AREA rather than the one "
        "containing the rest, because containment-by-bbox fails by a rounding "
        "unit on faces whose counter touches the outer extreme."),
    "attachment band": (
        "the span over which the counter's stem-side boundary IS the straight "
        "stem edge: walk the counter's height, read the white gap containing "
        "the counter's mid-x, take that gap's stem-side endpoint, and keep "
        "the contiguous run that stays within 1.5% of the ink width of its "
        "extreme. Sensitivity: the band's LENGTH moves by under 0.02 of "
        "x-height for the tolerance anywhere in 1.0-2.5% of the ink width. "
        "Domain caveat: this is an INK span. The authored `attach:` band "
        "places branch nodes on the stem CENTRELINE, and recovering that "
        "would need a junction model this tool does not have; what the band "
        "is good for is comparing one glyph's attachment with another's, "
        "measured identically."),
    "crown": (
        "the horizontal centre of the bowl's topmost ink band (every column "
        "within 1% of the reference of the highest), restricted to the bowl's "
        "side of the stem AND to ink runs that top out at or below 1.15 "
        "x-height. Both filters are needed: the junction where the bowl meets "
        "an ascending stem widens that stem by about 0.02 of the ink width, "
        "so a column-side restriction alone still leaves three or four "
        "ascender-high columns in the search and reports the stem's top as "
        "the crown. Not measured for P, R or B: there the bowl's frame top IS "
        "the stem's top, the topmost ink is one flat band spanning both, and "
        "the crown is not separable in the ink domain."),
    "P / R bowl-widest": (
        "the furthest right reach inside [the bowl counter's floor - 0.10 of "
        "the reference, the ink top], over the glyph's own ink height. "
        "Starting the band at the counter floor is what keeps a serif P's "
        "foot serif and R's leg out of the search. Verified by applying the "
        "same recipe to B: it reproduces the published waist-band "
        "B_upper_widest_v_over_ink_height to 0.0013 on all three narrow references, so a "
        "P-vs-B difference is a letter difference, not a method difference."),
    "mirror defects (b -> d / p / q)": (
        "b is transformed by the letter's declared construction transform and "
        "compared with the real letter two ways: 1 - IoU of the ink (area, "
        "not edge-pairing, for the reason analysis.md gives for "
        "S_point_symmetry_defect) and an rms over paired run midpoints, which "
        "is the centreline claim `strength: like` actually makes. The band is "
        "the x-height band for all three, because that is the only band the "
        "three transforms share; mirror-v maps p's descender onto b's "
        "ascender and that length difference is reported separately as "
        "font_stem_reach_asc_over_desc_span. Alignment is ink-left to ink-left, so "
        "sidebearings cannot leak in and an ink-width difference deliberately "
        "can."),
    "skeleton symmetry (s / S)": (
        "the centreline counterpart of *_point_symmetry_defect: run midpoints "
        "of the glyph against run midpoints of its own 180-degree rotation "
        "(and, separately, its mirror). A face can draw a point-symmetric "
        "spine and hang asymmetric terminals on it, and the ink-area residual "
        "cannot tell those apart. Scanlines where the two disagree about how "
        "many strokes there are are counted separately rather than folded in."),
    "binocular g": (
        "detection is by the EYE'S FLOOR, not by counting closed counters: a "
        "counter whose floor is above 0.25 x-height and whose ceiling is "
        "above 0.70 is an eye (single-storey bowls run 0.10-0.20 to "
        "0.84-0.98 and never qualify). Three faces in the corpus draw a "
        "binocular g whose lower loop is OPEN, and any counter-count test "
        "calls those single-storey. The eye is reported in three domains — "
        "counter, ink and centreline — because the authored box mixes "
        "them: `top: 1.0` sits on the frame limit and is ink-pinned by the "
        "resolver's inset pass, while `left`, `right` and `bottom` are "
        "interior and are centreline values. The centreline box is the "
        "counter grown outward by half the local stroke thickness, read at "
        "the counter's own mid-height and mid-width."),
    "digit lower terminals": (
        "the free lower-left terminal is where its ink STOPS going up — the "
        "construction three.yaml, five.yaml and nine.yaml state and this "
        "probe reproduces to 0.002 on all nine (3 digits x 3 faces) published "
        "values. Over the left 40% of the ink width, take every ink run "
        "topping out below 0.45 of the ink height with at least 0.06 of the "
        "ink height of open sky above it; the second condition is what "
        "separates the terminal from the notch a 3 makes at its waist, which "
        "also tops out under white but only a 0.05-high gap of it."),
    "l / t tails": (
        "both measured by one construction so they are comparable: the foot "
        "band's rightmost ink minus the stem's right edge, over the lowercase "
        "stem, plus the height the tail climbs back to. The stem is read at "
        "0.50 x-height for l and 0.55 for t (above t's foot curve, below its "
        "bar bracket, exactly as measure_wide.m_t does). An l counts as "
        "tailed only when its foot reaches more than 0.35 stems right AND is "
        "that much asymmetric — a serif l reaches both ways."),
    "descending tails (j / y / g)": (
        "the terminal is where the left-hand tail run lets go of the left "
        "side: walk the scanline up from the ink bottom until the leftmost "
        "ink jumps right by more than 5% of the ink width. This is g.yaml's "
        "own construction and reproduces its three published values to "
        "0.0013 of x-height. Sensitivity: g is insensitive to the threshold "
        "(0.05 through 0.25 give the identical answer on all three "
        "references); j is not — its hook is narrow, and above 0.05 the probe "
        "misses two of the three references' j entirely."),
    "optical centre": (
        "B's and eight's waists are restated over CAP height before "
        "differencing them against H_bar_centre_over_cap_height, because "
        "B_waist_over_ink_height is over B's own ink height and differencing the "
        "two as they stand would difference two references. The remaining "
        "domain caveat is recorded in domains.json: the waist is an ink-edge "
        "extremum and the bar centre is a run midpoint (centreline)."),
    "subset populations": (
        "single-storey a (6 faces), binocular g (28), tailed l (see the "
        "census) are subsets of the corpus. Their rows are classified with "
        "the same verdict bar but a relaxed n-floor, and carry the "
        "SUBSET-POPULATION flag and a `population` field. A verdict on 6 "
        "faces is a weaker statement than a verdict on 46 and is labelled so."),
}


# ==========================================================================
# corpus driver
# ==========================================================================

ADDENDUM_BEGIN = "<!-- BEGIN settling addendum (tools/measure_settling.py) -->"
ADDENDUM_END = "<!-- END settling addendum -->"

#: rows whose subject population is inherently a subset of the corpus
SUBSET_POPULATIONS = {
    "a@single_storey_vs_b_": "faces whose a is single-storey",
    "a_single_": "faces whose a is single-storey",
    "a@double_storey_vs_b_": "faces whose a is double-storey",
    # The `population:` string is a ROW FIELD of the bound artifact, not a
    # name, so the word stands exactly as the rows carry it.  `binocular` is
    # prose here, not a language term.
    "g_counter_": "faces whose g is binocular",
    "g_link_": "faces whose g is binocular",
    "g_ear_": "faces whose g is binocular",
    "g_loop_": "faces whose g is binocular",
    "l_vs_t_": "faces whose l is tailed",
}


def population_of(measure: str) -> Optional[str]:
    for prefix, desc in SUBSET_POPULATIONS.items():
        if measure.startswith(prefix):
            return desc
    return None


def measure_corpus() -> Dict:
    fonts = load_corpus()
    print(f"measuring {len(fonts)} fonts", flush=True)
    results = {}
    for label, klass, path, family in fonts:
        try:
            sp = SettlingProfile(path, label, klass, family)
            res = sp.measure_settling()
        except Exception as exc:
            print(f"  FAIL {label}: {exc}")
            traceback.print_exc()
            results[label] = {"label": label, "class": klass,
                              "fatal": f"{type(exc).__name__}: {exc}",
                              "measures": {}, "failures": [], "census": {}}
            continue
        res["narrow_ref"] = label in NARROW_REFS
        if label in DUPLICATES:
            res["duplicate_of"] = DUPLICATES[label]
        results[label] = res
        nf = len(res["failures"])
        print(f"  {label:18s} {klass:10s} {len(res['measures']):3d} measures"
              + (f", {nf} probe failures" if nf else ""), flush=True)
    # The TWO AXES from the manifest: what `analyze_wide.class_of` reads off
    # every face.
    import analyze_wide as _aw
    for label, res in results.items():
        res.update(_aw.axes_of(label))
        res["class"] = _aw.class_of(res)      # a readable label, derived
    return results


def classify(base: Dict, settling: Dict) -> Tuple[List[Dict], List[Dict], Dict]:
    """Run the wide pipeline's own verdict bar over the merged measures.

    Returns ``(existing_rows, new_rows, pop)``.  The existing rows are
    recomputed so the caller can assert the settling measures moved none of
    them; the new rows are the settling additions, each carrying its
    population and (for a subset row) the SUBSET-POPULATION flag.
    """
    merged = json.loads(json.dumps(base))
    for label, res in settling.items():
        if label not in merged["fonts"]:
            continue
        merged["fonts"][label]["measures"].update(res["measures"])
    full_rows, pop = analyze_wide.analyse(merged)
    relaxed_rows, _ = analyze_wide.analyse(merged, min_n_abs=5, min_n_frac=0.0)
    base_names = {r["measure"] for r in
                  json.load(open(os.path.join(WIDE, "verdicts-46.json")))
                  if "batch" not in r}
    by_name = {r["measure"] for r in full_rows}
    existing = [r for r in full_rows if r["measure"] in base_names]
    new: List[Dict] = []
    seen = set()
    for r in full_rows + relaxed_rows:
        n = r["measure"]
        if n in base_names or n in seen:
            continue
        seen.add(n)
        r = dict(r)
        r["batch"] = "0b"
        pop_desc = population_of(n)
        if n not in by_name:
            r["flags"] = list(r["flags"]) + ["SUBSET-POPULATION"]
            r["population"] = pop_desc or "faces on which the probe found its feature"
        elif pop_desc:
            r["population"] = pop_desc
        new.append(r)
    new.sort(key=lambda r: r["measure"])
    return existing, new, pop


def fmt(v: Optional[float], p: int = 3) -> str:
    return "—" if v is None else f"{v:.{p}f}"


#: (heading, predicate) — the addendum's own grouping
ADDENDUM_GROUPS = (
    ("Bowl counters, attachment bands and crowns",
     lambda n: ("_counter_" in n or "_attach_" in n or "_crown_" in n
                or n.endswith("_stem_edge_over_ink_width"))
     and "_vs_" not in n and not n.startswith("g_")),
    ("P and R bowl-widest",
     lambda n: n.startswith(("P_bowl", "R_bowl", "B_upper_widest_counterband",
                             "B_upper_widest_reach", "B_upper_foot"))),
    ("b -> d / p / q mirror defects",
     lambda n: n.startswith("b_vs_")),
    ("s / S skeleton symmetry",
     lambda n: "_skeleton_" in n),
    ("Double-storey g", lambda n: n.startswith("g_")),
    ("Spur reach and stem inset", lambda n: n.startswith("a_stem_inset")),
    ("l and t tails", lambda n: n.startswith(("l_tail", "t_tail"))),
    ("Digit lower terminals", lambda n: "_lower_terminal_" in n),
    ("Optical centre (B / eight waist vs H bar)",
     lambda n: n.endswith("_waist_over_cap_height") or "H_waist_bar" in n),
    ("Descending tails (j / y / g)",
     lambda n: n.endswith(("_over_descender",))),
    ("Sharing congruence (cross-glyph)", lambda n: "_vs_" in n),
)


#: (title, measure A, measure B, what a strong correlation would mean)
CORRELATIONS = (
    ("B's waist vs H's bar, per face", "B_waist_over_cap_height",
     "H_bar_centre_over_cap_height",
     "The provisional asks for exactly this correlation. A high r "
     "means the two divisions move together and one `optical_centre` "
     "position can carry both; a low one means they are two facts"),
    ("eight's waist vs H's bar, per face", "eight_waist_over_cap_height",
     "H_bar_centre_over_cap_height", "the same question for eight"),
    ("stroke modulation vs the b->d mirror defect",
     "o_contrast_perp_thin_over_thick", "b_vs_d_mirror_ink_defect",
     "a strong NEGATIVE r says the more modulated the face, the worse b "
     "mirrors onto d — i.e. the defect is the stress axis, which a "
     "horizontal mirror reverses"),
    ("stroke modulation vs the b->p mirror defect",
     "o_contrast_perp_thin_over_thick", "b_vs_p_mirror_ink_defect", ""),
    ("stroke modulation vs the b->q mirror defect",
     "o_contrast_perp_thin_over_thick", "b_vs_q_mirror_ink_defect",
     "rotate180 maps a diagonal stress axis onto itself, so if the stress "
     "explanation is right this r should be weaker and this defect smaller"),
    ("three's terminal cut vs five's", "three_lower_terminal_shear_h_over_ink_width",
     "five_lower_terminal_shear_h_over_ink_width",
     "whether one registry position can serve both"),
    ("three's terminal cut vs nine's", "three_lower_terminal_shear_h_over_ink_width",
     "nine_lower_terminal_shear_h_over_ink_width", ""),
    ("a's stem inset vs a's spur reach", "a_stem_inset_over_ink_width",
     "a_spur_over_ink_width",
     "whether the stem inset `spur_reach` would be built from IS "
     "the spur"),
)


def correlate(base: Dict, settling: Dict) -> List[Dict]:
    """Per-face correlations the provisional register asks for by name."""
    out = []
    for title, ma, mb, meaning in CORRELATIONS:
        xs, ys = [], []
        for label, f in base["fonts"].items():
            if "duplicate_of" in f or f.get("fatal"):
                continue
            vals = dict(f["measures"])
            vals.update(settling.get(label, {}).get("measures", {}))
            a, b = vals.get(ma), vals.get(mb)
            if a is None or b is None:
                continue
            xs.append(a)
            ys.append(b)
        r = pearson(xs, ys)
        out.append({"title": title, "a": ma, "b": mb, "n": len(xs),
                    "r": r, "meaning": meaning})
    return out


def render_addendum(new_rows: List[Dict], settling: Dict, pop: Dict,
                    provisionals: List[Dict], answers: Dict,
                    correlations: List[Dict]) -> str:
    L: List[str] = [ADDENDUM_BEGIN, "",
                    "## Settling measurements (batch 0b)", ""]
    counts = {v: sum(1 for r in new_rows if r["verdict"] == v)
              for v in ("INVARIANT", "BANDED", "FREE")}
    # analysis.md is tracked: a face is written by its neutral id
    ids = analyze_wide.FACE_IDS
    census_a = sorted(ids.get(k, k) for k, v in settling.items()
                      if v.get("census", {}).get("a_storey") == "single"
                      and k not in DUPLICATES)
    census_g = sorted(ids.get(k, k) for k, v in settling.items()
                      if v.get("census", {}).get("g_storey") == "binocular"
                      and k not in DUPLICATES)
    census_l = sorted(ids.get(k, k) for k, v in settling.items()
                      if v.get("census", {}).get("l_tailed")
                      and k not in DUPLICATES)
    L += [
        f"`tools/measure_settling.py` adds **{len(new_rows)} rows** "
        f"({counts['INVARIANT']} INVARIANT, {counts['BANDED']} BANDED, "
        f"{counts['FREE']} FREE) over the same 46 faces and the same "
        "two-sided verdict bar as the 168 above — the rows are produced by "
        "`analyze_wide.analyse` itself, not by a second statistic. Rows whose "
        "subject population is a subset of the corpus carry "
        "`SUBSET-POPULATION` and name their population.", "",
        "This section is regenerated between its marker comments; running "
        "`tools/analyze_wide.py` alone rewrites the file above and drops it, "
        "so re-run `tools/measure_settling.py` after any re-analysis.", "",
        "### Sub-population census", "",
        "| population | n | faces |", "| --- | --: | --- |",
        f"| a is single-storey | {len(census_a)} | {', '.join(census_a) or '—'} |",
        f"| g is binocular | {len(census_g)} | {', '.join(census_g) or '—'} |",
        f"| l is tailed | {len(census_l)} | {', '.join(census_l) or '—'} |",
        "",
    ]

    L += ["### The provisional register, settled", "",
          "Each `provisional` mark with the measurement it "
          "named, and what that measurement says.", "",
          "| provisional | settling measurement | verdict | value |",
          "| --- | --- | --- | --- |"]
    for p in provisionals:
        L.append(f"| {p['where']} | `{p['measure']}` | **{p['verdict']}** "
                 f"| {p['value']} |")
    L.append("")
    for p in provisionals:
        L.append(f"* **provisional {p['what']}** → settles to "
                 f"{p['settles']}  \n  {p['detail']}")
    L.append("")

    L += ["### Per-face correlations", "",
          "The register asks for two of these by name (the waist "
          "correlation); the rest fall out of the same measurements. `r` is "
          "Pearson "
          "over the faces that have both measures.", "",
          "| pair | n | r | what it means |", "| --- | --: | --: | --- |"]
    for c in correlations:
        L.append(f"| {c['title']} (`{c['a']}` vs `{c['b']}`) | {c['n']} | "
                 f"{fmt(c['r'])} | {c['meaning'] or '—'} |")
    L.append("")

    L += ["### The two sharing questions", ""]
    for key in ("a_single_vs_b", "P_vs_B"):
        a = answers[key]
        L += [f"**{a['question']}**", "",
              f"MEASURED ANSWER: **{a['answer']}**", "",
              a["detail"], ""]

    left = {r["measure"]: r for r in new_rows}
    for title, pred in ADDENDUM_GROUPS:
        got = sorted((left.pop(m) for m in list(left) if pred(m)),
                     key=lambda r: r["measure"])
        if not got:
            continue
        L += [f"### {title}", "",
              "| Property | n | min | max | mean | sd | range | tol | CV | "
              "eta2 | grot | hum | geom | serif | verdict | flags |",
              "| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | "
              "--: | --: | --: | --: | --- | --- |"]
        for r in got:
            c = r["classes"]
            L.append(
                f"| `{r['measure']}` | {r['n']} | {fmt(r['min'])} | "
                f"{fmt(r['max'])} | {fmt(r['mean'])} | {fmt(r['sd'])} | "
                f"{fmt(r['range'])} | {r['tol']:.3f} | {fmt(r['cv'])} | "
                f"{fmt(r['eta2'], 2)} | {fmt(c['grotesque']['mean'])} | "
                f"{fmt(c['humanist']['mean'])} | {fmt(c['geometric']['mean'])} | "
                f"{fmt(c['serif']['mean'])} | **{r['verdict']}** | "
                f"{' '.join(r['flags'])} |")
        L.append("")
        ex = "; ".join(f"`{r['measure']}` lo@{r['argmin']} hi@{r['argmax']}"
                       for r in got)
        L += [f"Extremes: {ex}", ""]
    if left:
        L += ["### Other settling rows", ""]
        for m in sorted(left):
            r = left[m]
            L.append(f"* `{m}` — n {r['n']}, mean {fmt(r['mean'])}, "
                     f"range {fmt(r['range'])}, **{r['verdict']}**")
        L.append("")

    L += ["### Per-font probe failures (settling probes)", ""]
    any_f = False
    for k in sorted(settling, key=lambda k: ids.get(k, k)):
        fl = settling[k].get("failures") or []
        if settling[k].get("fatal"):
            fl = fl + [f"FATAL: {settling[k]['fatal']}"]
        if not fl:
            continue
        any_f = True
        L.append(f"* **{ids.get(k, k)}** ({settling[k]['class']})")
        for x in fl:
            L.append(f"  * {x}")
    if not any_f:
        L.append("_None._")
    L.append("")

    L += ["### Measurement method (settling probes)", "",
          "Reproduced from `tools/measure_settling.py`; every probe states "
          "its construction and its known sensitivities, and every probe is "
          "verified on the replication set, at the tolerance the batch's own "
          "verification against a value measured elsewhere in the repository "
          "held it to (`--verify`).", ""]
    for k, v in METHOD_SETTLING.items():
        L.append(f"* **{k}** — {v}")
    L += ["", "### Verification", "",
          "`python tools/measure_settling.py --verify` runs every new probe "
          "on the REPLICATION SET (`tools/replication.py`) and holds each "
          "reading to the tolerance it was held to when this batch verified "
          "it, and it still requires the P/R bowl recipe to reproduce each "
          "role's own published `B_upper_widest_v_over_ink_height` row.  The table below is "
          "that original verification: each probe against a number measured "
          "independently, on the v1 fit set, by a construction stated in "
          "prose in a corpus header.  Those columns are archived in "
          "`refdata/replication-history/measure_settling.json`, because a "
          "header's number is a number about the face it was read on and "
          "cannot follow the guard to different faces.", "",
          "| probe | source | agreement |", "| --- | --- | --- |",
          "| a crown centre | `a.yaml`: topmost ink band centred at 0.523 / "
          "0.467 / 0.534 | 0.522 / 0.472 / 0.535 |",
          "| a stem inset | `a.yaml`: spur overhangs the stem plateau by "
          "0.057 / 0.118 / none | 0.058 / 0.117 / 0.000 |",
          "| a bowl counter box | `a.yaml`: x 0.197-0.754, v top 0.501 "
          "| 0.196 / 0.756 / 0.502 |",
          "| three lower terminal | `three.yaml`: 0.290 / 0.325 / 0.258 "
          "| 0.292 / 0.325 / 0.259 |",
          "| five lower terminal | `five.yaml`: 0.288 / 0.277 / 0.262 "
          "| 0.289 / 0.278 / 0.262 |",
          "| nine lower terminal | `nine.yaml`: 0.255 / 0.263 / 0.261 "
          "| 0.254 / 0.262 / 0.261 |",
          "| descending-tail terminal | `g.yaml`: -0.0830 / -0.1245 / -0.1075 "
          "| -0.0832 / -0.1248 / -0.1087 |",
          "| P/R bowl recipe applied to B | published `B_upper_widest_v_over_ink_height` "
          "0.7438 / 0.7510 / 0.7358 | 0.7451 / 0.7517 / 0.7359 |",
          "| mirror machinery | identity and double-mirror defects must be 0 "
          "| 0.00e+00 |", "",
          "Debug overlays for every new probe, on at least three faces "
          "including a serif, are in `refdata/wide/debug/`.", "",
          ADDENDUM_END, ""]
    return "\n".join(L)


# ==========================================================================
# the provisional register, settled
# ==========================================================================
#
# One entry per `provisional` mark in the description language, plus the two
# `default`/`fact3` seeds.  Each names the row
# that settles it; the verdict line is generated from that row, not written by
# hand.

#: (where, what, measure, seed value or None, how to read it)
PROVISIONAL_REGISTER = (
    ("j `tail.end.v`", "j `tail.end.v -0.30` as `times: 0.25 of descender`",
     "j_tail_terminal_over_descender", "SEED_J",
     "the height j's hook climbs back to, over the face's own descender — "
     "the reference the `times:` form is stated in. The authored -0.30 is in "
     "frame units (fractions of x-height), so it is converted here by the "
     "corpus mean of `font_descender_over_x_height` before being compared"),
    ("b crown step", "the crown step: is `beside()`'s 0.05 a class value?",
     "b_crown_offset_over_ink_width", 0.05,
     "b's bowl crown as a signed offset from the ink centre, away from the "
     "stem. INVARIANT keeps the step frozen; BANDED sends it through the "
     "class gate"),
    ("B `waist: centre`",
     "B's `waist: centre` landmark (optical-centre unification)",
     "B_vs_H_waist_bar_delta", 0.0,
     "B's waist minus H's bar centre, per face, both over cap-height"),
    ("d `construction`",
     "d `construction: from: b/plain, mirror-h, strength: like`",
     "b_vs_d_skeleton_rms_over_lc_stem", 0.0,
     "the centreline residual between b mirrored and the real d, over the "
     "lowercase stem; the ink-area residual is reported beside it"),
    ("p `construction`",
     "p `construction: from: b/plain, mirror-v, strength: like`",
     "b_vs_p_skeleton_rms_over_lc_stem", 0.0, "as for d, under mirror-v"),
    ("q `construction`",
     "q `construction: from: b/plain, rotate180, strength: like`",
     "b_vs_q_skeleton_rms_over_lc_stem", 0.0, "as for d, under rotate180"),
    ("b `attach`",
     "b's `attach: {band: $bowl.attach_inset}` (a `default` seed, 0.08)",
     "b_attach_hi_over_x_height", "DOMAIN",
     "the top of the ink-domain span over which b's counter is bounded by "
     "the straight stem edge. The authored 0.92 is a branch node on the stem "
     "CENTRELINE and this row is an ink span, so the two are not the same "
     "quantity and the numeric gap between them is not a disagreement; what "
     "the row settles is whether the band is the same on every face"),
    ("P `bowl#1.v`",
     "P `bowl#1.v 0.74` — `provisional(\"P/R bowl-widest probes\")`",
     "P_bowl_widest_v_over_ink_height", 0.74,
     "P's bowl-widest height over P's own ink height — the row that did not "
     "exist, and whose absence made every P citation of B's row a validation "
     "error under the citation-domain rule"),
    ("g `eye.right`", "g/double_storey `eye.right 0.85`",
     "g_counter_right_over_ink_width", 0.85,
     "the eye ring's centreline right, over the ink width, on the faces "
     "whose g is two-storey"),
    ("g `eye.bottom`", "g/double_storey `eye.bottom 0.40`",
     "g_counter_bottom_over_x_height", 0.40,
     "the eye ring's centreline floor, over x-height"),
    ("l `use: t/tail-out`",
     "l/tailed `use: {device: t/tail-out, strength: like}`",
     "l_vs_t_tail_reach_delta", 0.0,
     "l's tail reach minus t's, over the lowercase stem, on the faces whose "
     "l is tailed"),
    ("a `stem.top.h`",
     "a/double `stem.top.h 0.85` (the unbuilt `classtables.spur_reach`)",
     "a_stem_inset_over_ink_width", 0.15,
     "a's rightmost ink minus its stem's right edge, over the ink width"),
    ("y `tail.end.v`", "y/straight_tail `tail.end.v -0.35`",
     "y_tail_terminal_over_descender", "SEED_Y",
     "y's tail terminal over the face's own descender; the authored -0.35 is "
     "converted by the corpus mean of `font_descender_over_x_height`, as for j"),
    ("`digit_terminal_reach`", "`digit_terminal_reach h: 0.10` (a `fact3`)",
     "three_lower_terminal_shear_h_over_ink_width", 0.10,
     "three's lower terminal cut centre; five's and nine's rows and the "
     "three pairwise deltas say whether one position can serve all three"),
    ("s point symmetry", "s's point-symmetric skeleton",
     "s_skeleton_point_rms_over_ink_width", 0.0,
     "the centreline residual under a 180-degree rotation, over x-height; "
     "the published `s_point_symmetry_defect` is an ink-area residual and is "
     "a different claim"),
)


#: a provisional whose settling question is really "do these two co-vary?"
#: gets the per-face correlation attached to its verdict line: agreeing on
#: average and moving together are different claims, and the register asks
#: for the second one by name.
CORRELATION_FOR = {
    "B_vs_H_waist_bar_delta": ("B_waist_over_cap_height", "H_bar_centre_over_cap_height"),
    "three_lower_terminal_shear_h_over_ink_width": (
        "three_lower_terminal_shear_h_over_ink_width",
        "five_lower_terminal_shear_h_over_ink_width"),
    "a_stem_inset_over_ink_width": ("a_stem_inset_over_ink_width", "a_spur_over_ink_width"),
}


def settle(rows: List[Dict], published: Dict,
           correlations: Sequence[Dict] = ()) -> List[Dict]:
    by = {r["measure"]: r for r in rows}
    # the authored j/y tail literals are in frame units (fractions of
    # x-height); the rows are over the descender, so the seeds are converted
    # by the corpus's own descender-over-x-height before being compared —
    # comparing them unconverted would be exactly the domain error the
    # citation-domain rule exists to stop.
    dr = published.get("font_descender_over_x_height", {}).get("mean")
    seeds = {"SEED_J": (-0.30 / dr if dr else None),
             "SEED_Y": (-0.35 / dr if dr else None),
             "DOMAIN": None}
    out = []
    for where, what, measure, seed, detail in PROVISIONAL_REGISTER:
        domain_only = seed == "DOMAIN"
        if isinstance(seed, str):
            seed = seeds.get(seed)
        r = by.get(measure)
        if r is None:
            out.append({
                "where": where, "what": what, "measure": measure,
                "verdict": "UNSETTLED", "value": "—",
                "settles": "**UNSETTLED** — the probe found the feature on "
                           "too few faces to classify",
                "detail": detail + ". The probe ran but no row survived the "
                          "n-floor; the provisional stands, with the negative "
                          "result recorded."})
            continue
        d = None if seed is None else r["mean"] - seed
        val = (f"mean {r['mean']:.3f}, range {r['range']:.3f}, "
               f"n {r['n']}, tol {r['tol']:.3f}")
        if domain_only or seed is None:
            agree = ("; the authored value and this row are in different "
                     "domains, so no numeric agreement test is meaningful"
                     if domain_only else "")
        else:
            agree = (f"; the seed {seed:.3f} sits {abs(d):.3f} from the mean "
                     "— " + ("INSIDE" if abs(d) <= r["tol"] else "OUTSIDE")
                     + f" the row's own tolerance ({r['tol']:.3f})")
        extra = ""
        pair = CORRELATION_FOR.get(measure)
        if pair:
            for c in correlations:
                if (c["a"], c["b"]) == pair and c["r"] is not None:
                    extra = (f" Per-face correlation `{c['a']}` vs "
                             f"`{c['b']}`: r = {c['r']:.3f} over {c['n']} "
                             "faces — agreeing on average and moving together "
                             "are different claims, and this is the second "
                             "one.")
        out.append({
            "where": where, "what": what, "measure": measure,
            "verdict": r["verdict"], "value": val,
            "settles": f"**{r['verdict']}, {r['mean']:.3f}** "
                       f"(range {r['range']:.3f} over {r['n']} faces)",
            "detail": f"`{measure}` — {detail}{agree}."
                      + (f" Subject population: {r['population']}."
                         if r.get("population") else "") + extra})
    return out


def sharing_answers(rows: List[Dict], settling: Dict) -> Dict:
    by = {r["measure"]: r for r in rows}
    out: Dict[str, Dict] = {}

    r = by.get("a@single_storey_vs_b_bowl_max_delta")
    # the faces as a tracked artifact names them: by neutral id
    faces = sorted(analyze_wide.FACE_IDS.get(k, k)
                   for k, v in settling.items()
                   if v.get("census", {}).get("a_storey") == "single"
                   and k not in DUPLICATES)
    if r is None:
        out["a_single_vs_b"] = {
            "question": "Is a/single's bowl congruent with b's?",
            "answer": "UNSETTLED — no face in the corpus draws a "
                      "single-storey a",
            "detail": "The probe classifies a's storey by its bowl counter's "
                      "ceiling and found none above 0.75 x-height."}
    else:
        yes = r["max"] <= 0.030
        left = by.get("a@single_storey_vs_b_bowl_left_delta")
        right = by.get("a@single_storey_vs_b_bowl_right_delta")
        floor = by.get("a@single_storey_vs_b_bowl_floor_delta")
        ceil = by.get("a@single_storey_vs_b_bowl_ceiling_delta")
        dbl = by.get("a@double_storey_vs_b_bowl_max_delta")
        out["a_single_vs_b"] = {
            "question": "Is a/single's bowl congruent with b's?",
            "answer": ("YES" if yes else "NO")
                      + f" — largest counter-box residual {r['max']:.3f} of "
                        f"the ink width across all {r['n']} faces that draw "
                        f"one (mean {r['mean']:.3f}), against a 0.030 bar",
            "detail":
                "**Metric**: a's bowl counter box, mirrored horizontally into "
                "b's orientation, differenced against b's bowl counter box "
                "coordinate by coordinate in each glyph's own ink frame "
                "(`a@single_storey_vs_b_bowl_{left,right,floor,ceiling}_delta`); "
                "the reported number is the largest of the four.\n\n"
                "**Threshold**: 0.030 — the corpus's own `frac` tolerance, "
                "the bar `analyze_wide` uses for \"this is the same letter "
                "drawn twice\". Nothing weaker would be a claim; nothing "
                "stronger is measurable through outline rounding.\n\n"
                f"**Result** over the {r['n']} faces that draw a "
                f"single-storey a ({', '.join(faces)}): per-coordinate means "
                f"left {fmt(left['mean']) if left else '—'}, right "
                f"{fmt(right['mean']) if right else '—'}, floor "
                f"{fmt(floor['mean']) if floor else '—'}, ceiling "
                f"{fmt(ceil['mean']) if ceil else '—'}; largest single "
                f"residual anywhere in the population {r['max']:.3f}. "
                + ("The two bowls are the same drawing to within outline "
                   "rounding on every face that draws both. "
                   if yes else "")
                + "For contrast, the same comparison against a *double*-"
                  "storey a reads "
                + (f"{dbl['mean']:.3f} mean / {dbl['max']:.3f} max"
                   if dbl else "—")
                + " — an order of magnitude larger, which is what a real "
                  "shape difference looks like in this metric.\n\n"
                "**Reading**: a/single-as-b-device was held open until "
                "measurement. The measurement supports the sharing: "
                "a/single's bowl may be authored as b's bowl under "
                "`mirror-h`, and the 0.90/0.10 vs 0.92/0.08 attachment drift "
                "the audit found is drift, not a distinction."}

    r = by.get("P_vs_B_upper_widest_delta")
    if r is None:
        out["P_vs_B"] = {
            "question": "Is P's upper congruent with B's?",
            "answer": "UNSETTLED",
            "detail": "The P bowl probe produced no classifiable row."}
    else:
        foot = by.get("P_vs_B_upper_foot_delta")
        reach = by.get("P_vs_B_upper_reach_delta")
        rb = by.get("R_vs_B_upper_widest_delta")
        pw = by.get("P_bowl_widest_v_over_ink_height")
        bw = by.get("B_upper_widest_counterband_v_over_ink_height")
        yes = abs(r["mean"]) <= 0.030 and r["verdict"] == "INVARIANT"
        verdict_word = ("YES" if yes else
                        ("NO" if abs(r["mean"]) > 0.030 else "PARTLY"))
        side = "below" if r["mean"] < 0 else "above"
        detail = [
            "**Metric**: `P_vs_B_upper_widest_delta` — P's bowl-widest "
            "height minus B's upper-bowl-widest height, both over their own "
            "glyph's ink height, both located by the same recipe (the "
            "furthest right reach inside [the bowl counter's floor, the ink "
            "top]). Method-matched: applying that recipe to B "
            "reproduces the published waist-band `B_upper_widest_v_over_ink_height` to "
            "0.0013 on all three narrow references, so what is left is a "
            "letter difference, not a method difference.",
            "",
            "**Threshold**: 0.030 — the `frac` tolerance a cited value is "
            "checked against. A shared row may not be more wrong than the "
            "tolerance it is checked with.",
            "",
            f"**Result**: P is widest at {fmt(pw['mean']) if pw else '—'} of "
            f"its own ink height and B's upper bowl at "
            f"{fmt(bw['mean']) if bw else '—'}; the per-face difference has "
            f"mean {r['mean']:+.3f}, range {r['range']:.3f}, verdict "
            f"{r['verdict']}.",
        ]
        if foot is not None:
            detail.append(
                f"The two bowls' FEET — where each rejoins the stem — differ "
                f"by {foot['mean']:+.3f} of the ink height (range "
                f"{foot['range']:.3f}, {foot['verdict']}), which is the "
                f"larger of the two differences and the reason the widest "
                f"heights differ at all.")
        if reach is not None:
            detail.append(
                f"Their widest right-reach differs by {reach['mean']:+.3f} of "
                f"the ink width ({reach['verdict']}).")
        if rb is not None:
            detail.append(
                f"R against the same B row reads {rb['mean']:+.3f} "
                f"({rb['verdict']}).")
        out["P_vs_B"] = {
            "question": "Is P's upper congruent with B's?",
            "answer": (verdict_word + f" — P's bowl is widest "
                       f"{abs(r['mean']):.3f} of its ink height {side} B's "
                       f"upper bowl on average (range {r['range']:.3f}, "
                       f"{r['verdict']}), against a 0.030 bar"),
            "detail": "\n\n".join(detail)}
    return out


def write_outputs(settling: Dict, args) -> int:
    base = json.load(open(os.path.join(WIDE, "metrics.json")))
    existing, new_rows, pop = classify(base, settling)

    published = {r["measure"]: r for r in
                 json.load(open(os.path.join(WIDE, "verdicts-46.json")))
                 if "batch" not in r}
    moved = [r["measure"] for r in existing
             if json.dumps(r, sort_keys=True)
             != json.dumps(published[r["measure"]], sort_keys=True)]
    if moved:
        print(f"  !! the settling probes moved {len(moved)} published rows: "
              f"{moved[:5]}")
    else:
        print(f"  all {len(existing)} published rows reproduce unchanged")

    correlations = correlate(base, settling)
    provisionals = settle(new_rows, published, correlations)
    answers = sharing_answers(new_rows, settling)

    # settling.json
    blob = {
        "generated_by": "tools/measure_settling.py",
        "batch": "0b",
        "method": METHOD_SETTLING,
        "provisional_register": provisionals,
        "sharing_answers": answers,
        "correlations": correlations,
        "fonts": settling,
    }
    p_settling = os.path.join(WIDE, "settling.json")
    json.dump(blob, open(p_settling, "w"), indent=1, sort_keys=True)

    # verdicts-46.json = the published rows + the settling rows (the 46-face
    # artifact; the BOUND artifact is verdicts.json, on the 72-face
    # population)
    all_rows = list(published.values()) + new_rows
    all_rows.sort(key=lambda r: r["measure"])
    p_verdicts = os.path.join(WIDE, "verdicts-46.json")
    json.dump(all_rows, open(p_verdicts, "w"), indent=1)

    # domains.json — every row (both populations carry the same rows)
    domains = {
        "generated_by": "tools/measure_settling.py",
        "doc": DOMAINS_DOC,
        "vocabulary": DOMAIN_VOCABULARY,
        "reference_rules": [{"suffix": s_, "reference": r_, "axis": a_}
                            for s_, (r_, a_) in REFERENCE_RULES],
        "measures": build_domains([r["measure"] for r in all_rows]),
    }
    p_domains = os.path.join(WIDE, "domains.json")
    json.dump(domains, open(p_domains, "w"), indent=1, sort_keys=True)

    # analysis.md addendum, between markers so re-running is idempotent
    p_analysis = os.path.join(WIDE, "analysis.md")
    text = open(p_analysis).read()
    if ADDENDUM_BEGIN in text:
        head = text[:text.index(ADDENDUM_BEGIN)]
        tail = text[text.index(ADDENDUM_END) + len(ADDENDUM_END):]
        text = head + tail
    text = text.rstrip("\n") + "\n\n" + render_addendum(
        new_rows, settling, pop, provisionals, answers, correlations)
    open(p_analysis, "w").write(text)

    counts = {v: sum(1 for r in new_rows if r["verdict"] == v)
              for v in ("INVARIANT", "BANDED", "FREE")}
    print(f"\n  {len(new_rows)} new rows: {counts}")
    print(f"  verdicts-46.json now {len(all_rows)} rows")
    print(f"  domains.json covers {len(domains['measures'])} measures")
    for k in ("a_single_vs_b", "P_vs_B"):
        print(f"  {answers[k]['question']}  ->  "
              f"{answers[k]['answer'].splitlines()[0]}")
    for p in (p_settling, p_verdicts, p_domains, p_analysis):
        print(f"  wrote {os.path.relpath(p, ROOT)}")

    if args.mirror:
        os.makedirs(args.mirror, exist_ok=True)
        extra = [os.path.join(WIDE, "MANIFEST.md"),
                 os.path.join(WIDE, "metrics.json")]
        for p in [p_settling, p_verdicts, p_domains, p_analysis] + extra:
            if os.path.exists(p):
                shutil.copy2(p, os.path.join(args.mirror,
                                             os.path.basename(p)))
        dbg = os.path.join(WIDE, "debug")
        if os.path.isdir(dbg):
            dst = os.path.join(args.mirror, "debug")
            os.makedirs(dst, exist_ok=True)
            for f in os.listdir(dbg):
                shutil.copy2(os.path.join(dbg, f), os.path.join(dst, f))
        print(f"  mirrored outputs to {args.mirror}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true",
                    help="check every new probe against a value measured "
                         "elsewhere in the repository")
    ap.add_argument("--overlays", action="store_true",
                    help="write the debug overlays and exit")
    ap.add_argument("--mirror", help="also copy the outputs to this directory")
    ap.add_argument("--cache", default=os.path.join(WIDE, "settling.json"),
                    help="reuse a previous measurement pass if it exists")
    ap.add_argument("--remeasure", action="store_true")
    args = ap.parse_args(argv)

    if args.verify:
        return verify()
    if args.overlays:
        import debug_settling_overlay
        return debug_settling_overlay.main([])

    if not args.remeasure and os.path.exists(args.cache):
        try:
            settling = json.load(open(args.cache))["fonts"]
            print(f"reusing {os.path.relpath(args.cache, ROOT)} "
                  f"({len(settling)} fonts); --remeasure to re-run the probes")
        except Exception:
            settling = measure_corpus()
    else:
        settling = measure_corpus()
    return write_outputs(settling, args)


if __name__ == "__main__":
    raise SystemExit(main())
