#!/usr/bin/env python3
"""Official probes for the digit alternates.

Three probes about the digit **4**, one about the digit **7**, run over the
wide reference corpus with the same raster machinery `tools/measure_wide.py`
and `tools/measure_settling.py` use (`phene_type.evaluate.raster`):

``four_closed``
    the §f0 ``enclosed_components`` counter detector on the 4: does the
    triangle counter exist?  This is the **closure classification** — a
    categorical census like the a-storey / g-storey censuses, not a verdict
    row.
``four_stem_free_top_over_ink_height``
    on the faces whose 4 is OPEN: walk the stem's own column band up from the
    crossbar to its free top, over the glyph's own ink height.
``four_apex_h_over_ink_width``
    on the same faces: the apex's column centroid over the top 2 % of rows,
    over the glyph's own ink width.  This is the quantity a description
    *places* (an h in the letter's own frame), so it is the row the open
    four's ``apex_reach`` tunable cites.
``four_apex_offset_over_ink_width``
    the same apex centroid minus the stem axis, over the ink width — the
    signed statement "the diagonal owns the apex and the stem sits to its
    right".  Landed for the record; no description cites it.
``seven_mid_width_over_ref``
    the **crossbar detector** for the 7: the widest ink run in the 0.40–0.55
    height band over the mean of the runs at 0.25 and 0.65.  A continental
    crossed seven would read far above 1; the corpus's maximum is 1.10.  A
    negative result, recorded as a census rather than as a verdict row —
    nothing draws the feature, so there is no population to classify.

``--check`` asserts this code reproduces the published numbers exactly:

    57 closed / 11 open of the 68 ``refdata/wide/*.ttf`` faces
    stem free top 0.573–0.853, apex−stem offset −0.268…+0.064
    0 crossed sevens

No population face name stands in this source -- the eleven open faces are
named only in ``refdata/replication-history/measure_digit_variants.json`` --
so the assertion here is the COUNT, beside the two ranges, which are read over
exactly those eleven faces and move if the set does.

Two populations, deliberately distinguished:

* the **replication set** — the 68 ``.ttf`` files of ``refdata/wide/``.
  ``--check`` is about this set and this set only: it is the reproduction guard, the analogue of
  ``measure_wide2.py --check``.
* the **bound population** — the 72-face text-face population
  (``measure_wide2.py``'s ``population()``: no duplicates, no ``display`` or
  ``condensed`` flags, the three narrow references included).  Every verdict
  row this tool writes is over *that* population, because that is the
  population ``refdata/wide/verdicts.json`` states and the evidence checker
  binds.  The two differ by design and the artifact records both.

    python tools/measure_digit_variants.py --check     # reproduction guard
    python tools/measure_digit_variants.py             # -> digit-variants.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.
"""
from __future__ import annotations

import glob
import os
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

import probe                                                # noqa: E402
from phene_type.evaluate.raster import (                     # noqa: E402
    enclosed_components,
    load_font,
    rasterize_contours,
)

ROOT, WIDE, REFDATA = probe.ROOT, probe.WIDE, probe.REFDATA

#: raster height for the 4 probes.
H_FOUR = 400
#: raster height for the 7 crossbar detector.
H_SEVEN = 240

#: the expected readings over the replication set.  Every entry is a whole-set
#: census: this tool has no per-face reference column, because no population
#: face name may stand in tools/ source.  The eleven open-four faces are named
#: only in ``refdata/replication-history/measure_digit_variants.json``; what
#: asserts the same thing here is ``open`` beside ``stem_free_top`` and
#: ``apex_offset``, both read over exactly those eleven faces.
EXPECTED = {
    "faces": 68,
    "closed": 57,
    "open": 11,
    "stem_free_top": (0.573, 0.853),
    "apex_offset": (-0.268, 0.064),
    "crossed_sevens": 0,
}

#: the subject population every four/open row is measured on.
OPEN_FOUR_POPULATION = "faces whose 4 is drawn open (the stem stops short)"

METHOD = {
    "raster": (
        "Every probe rasterizes the glyph's own contours through "
        "phene_type.evaluate.raster.rasterize_contours, scaled so the glyph's "
        "ink height fills the raster (H-2 rows) and translated so its ink box "
        "starts at (1, 1); row 0 is the visual top.  Coverage is thresholded "
        "at 0.5.  No font metric enters: every quantity is a within-glyph "
        "ratio over the glyph's own ink box, exactly as measure_wide.py's "
        "normalisation rule requires."),
    "four_closed": (
        "the §f0 counter detector: the 4 is CLOSED when "
        "enclosed_components() finds an enclosed region in the raster and "
        "OPEN when it finds none.  H=400."),
    "four_stem_free_top_over_ink_height": (
        "OPEN faces only.  The crossbar row is the raster row of maximum ink "
        "width; the stem's columns are read on a probe row 40% of the way "
        "from the crossbar to the baseline (below any apex ink, above any "
        "foot serif), and the stem band is that column span.  Walk up from "
        "the crossbar row while the band still carries ink; the first row "
        "that does not is the stem's free top.  Reported as 1 - row/H, i.e. "
        "the free top's height over the glyph's own ink height."),
    "four_apex_h_over_ink_width": (
        "OPEN faces only.  The mean column of the ink in the top 2% of rows, "
        "over the raster width, i.e. the apex's centroid as a fraction of the "
        "glyph's own ink width."),
    "four_apex_offset_over_ink_width": (
        "OPEN faces only.  four_apex_h_over_ink_width minus the mean column of "
        "the stem band on the same probe row the free-top walk uses, over the "
        "ink width.  Negative means the apex sits LEFT of the stem axis."),
    "seven_mid_width_over_ref": (
        "The crossbar detector.  Ink width (fraction of the glyph's ink "
        "width) on the rows at heights 0.40/0.45/0.50/0.55, worst case, over "
        "the mean of the rows at 0.25 and 0.65.  A crossed seven's bar makes "
        "the numerator a whole bar wide and the ratio several times 1; a "
        "plain seven's diagonal makes the two comparable.  H=240."),
}


# --------------------------------------------------------------------------
# raster helpers
# --------------------------------------------------------------------------

def _ink_box(contours) -> Optional[Tuple[float, float, float, float]]:
    xs: List[float] = []
    ys: List[float] = []
    for contour in contours:
        for segment in contour:
            for point in segment:
                xs.append(point[0])
                ys.append(point[1])
    if not xs or max(ys) - min(ys) < 1:
        return None
    return min(xs), max(xs), min(ys), max(ys)


def _coverage(rf, char: str, height: int, width_pad: bool):
    """Rasterize one glyph, ink box filling the raster.  Row 0 is the top."""
    contours = rf.contours(char)
    if not contours:
        return None
    box = _ink_box(contours)
    if box is None:
        return None
    x0, x1, y0, y1 = box
    scale = (height - 2) / (y1 - y0)
    if width_pad:                       # the four probes' width rule
        width = max(8, int((x1 - x0) * scale) + 2)
    else:                               # the seven probe's width rule
        width = max(8, int(round(height * (x1 - x0) / (y1 - y0))))
    return rasterize_contours(contours, width=width, height=height,
                              sx=scale, sy=scale,
                              tx=1 - x0 * scale, ty=1 - y0 * scale)


# --------------------------------------------------------------------------
# the probes
# --------------------------------------------------------------------------

def probe_four(rf) -> Optional[Dict[str, object]]:
    """Closure, and — where the 4 is open — the free top and the apex."""
    cov = _coverage(rf, "4", H_FOUR, width_pad=True)
    if cov is None:
        return None
    closed = bool(enclosed_components(cov))
    out: Dict[str, object] = {"four_closed": closed}
    if closed:
        return out
    mask = cov > 0.5
    rows, cols = mask.shape
    bar_row = int(np.argmax(mask.sum(axis=1)))
    probe_row = bar_row + int(0.4 * (rows - bar_row))
    stem_cols = np.where(mask[probe_row])[0]
    if len(stem_cols) == 0:
        return out
    lo, hi = int(stem_cols.min()), int(stem_cols.max())
    band = mask[:, lo:hi + 1].any(axis=1)
    row = bar_row
    while row - 1 >= 0 and band[row - 1]:
        row -= 1
    top_cols = np.where(mask[:max(2, int(rows * 0.02))].any(axis=0))[0]
    if len(top_cols) == 0:
        return out
    apex_h = float(top_cols.mean()) / cols
    stem_h = float(stem_cols.mean()) / cols
    out["four_stem_free_top_over_ink_height"] = round(1.0 - row / rows, 6)
    out["four_apex_h_over_ink_width"] = round(apex_h, 6)
    out["four_apex_offset_over_ink_width"] = round(apex_h - stem_h, 6)
    return out


def probe_seven(rf) -> Optional[Dict[str, object]]:
    """The crossbar detector: mid-height ink width over its own reference."""
    cov = _coverage(rf, "7", H_SEVEN, width_pad=False)
    if cov is None:
        return None
    mask = cov > 0.5
    rows, cols = mask.shape
    top = mask[:rows // 10].any(axis=0).sum()
    bottom = mask[-rows // 10:].any(axis=0).sum()
    m = mask[::-1] if top < bottom else mask       # m[0] is the visual top

    def run_width(height_frac: float) -> float:
        return float(m[int((1.0 - height_frac) * (rows - 1))].sum()) / cols

    mid = max(run_width(v) for v in (0.40, 0.45, 0.50, 0.55))
    ref = (run_width(0.65) + run_width(0.25)) / 2.0
    ratio = mid / ref if ref > 1e-9 else None
    return {"seven_mid_width": round(mid, 6), "seven_ref_width": round(ref, 6),
            "seven_mid_width_over_ref": None if ratio is None else round(ratio, 6),
            "seven_crossed": bool(ratio is not None and ratio > 2.0)}


def measure_face(path: str) -> Dict[str, object]:
    rf = load_font(path)
    out: Dict[str, object] = {}
    four = probe_four(rf)
    seven = probe_seven(rf)
    if four:
        out.update(four)
    if seven:
        out.update(seven)
    return out


# --------------------------------------------------------------------------
# populations
# --------------------------------------------------------------------------

def replication_set() -> List[Tuple[str, str]]:
    """The 68 ``refdata/wide/*.ttf`` faces of the replication set."""
    return [(os.path.basename(p)[:-4], p)
            for p in sorted(glob.glob(os.path.join(WIDE, "*.ttf")))]


# --------------------------------------------------------------------------
# the reproduction guard
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
# the official run
# --------------------------------------------------------------------------

#: the rows this probe lands in the bound artifact, in artifact order.
NEW_ROWS = ("four_apex_h_over_ink_width", "four_apex_offset_over_ink_width",
            "four_stem_free_top_over_ink_height")

DOMAINS = {
    "four_stem_free_top_over_ink_height": {
        "axis": "v", "cross_subject": False, "domain": "v-position",
        "reference": "own ink height", "space": "ink", "subject": "four",
        "note": ("the free top of the open four's stem -- where its ink stops "
                 "going up, short of the diagonal -- over the glyph's own ink "
                 "height")},
    "four_apex_h_over_ink_width": {
        "axis": "h", "cross_subject": False, "domain": "h-position",
        "reference": "own ink width", "space": "ink", "subject": "four",
        "note": ("the apex the open four's diagonal owns once the junction "
                 "dissolves: the ink centroid of the top 2% of rows, over the "
                 "glyph's own ink width")},
    "four_apex_offset_over_ink_width": {
        "axis": "h", "cross_subject": False, "domain": "length",
        "reference": "own ink width", "space": "ink", "subject": "four",
        "note": ("the open four's apex centroid minus its stem axis, over the "
                 "ink width; negative means the apex sits LEFT of the stem")},
}


#: the seeded/neutral values the two cited rows carry in the ledger, for the
#: settling report — the settling protocol's "the authored value against
#: the row's own tolerance" line (tools/measure_settling.py's `settle`).
SETTLING_REGISTER = (
    ("corpus/digits/four.yaml", "four/open `stem.free.v` — "
     "`tunable(stem_free_top, evidence: free(four_stem_free_top_over_ink_height))`",
     "four_stem_free_top_over_ink_height", 0.65,
     "the height the open four's stem climbs to before it stops, over the "
     "glyph's own ink height"),
    ("corpus/digits/four.yaml", "four/open `apex.h` — "
     "`tunable(apex_reach, evidence: free(four_apex_h_over_ink_width))`",
     "four_apex_h_over_ink_width", 0.60,
     "the apex the diagonal owns once the junction dissolves, over the "
     "glyph's own ink width"),
)


def settling_report(rows: Sequence[Dict]) -> List[Dict]:
    """The settling line for each row a ledger neutral will cite."""
    by = {r["measure"]: r for r in rows}
    out = []
    for where, what, measure, neutral, detail in SETTLING_REGISTER:
        r = by.get(measure)
        if r is None:
            out.append({"where": where, "what": what, "measure": measure,
                        "verdict": "UNSETTLED",
                        "settles": "**UNSETTLED** — the probe found the "
                                   "feature on too few faces to classify",
                        "detail": detail})
            continue
        delta = abs(r["mean"] - neutral)
        inside = "INSIDE" if delta <= r["tol"] else "OUTSIDE"
        out.append({
            "where": where, "what": what, "measure": measure,
            "verdict": r["verdict"],
            "value": (f"mean {r['mean']:.3f}, range {r['range']:.3f}, "
                      f"n {r['n']}, tol {r['tol']:.3f}"),
            "settles": (f"**{r['verdict']}, {r['mean']:.3f}** "
                        f"(range {r['range']:.3f} over {r['n']} faces)"),
            "detail": (f"`{measure}` — {detail}; the neutral {neutral:.2f} "
                       f"sits {delta:.3f} from the mean — {inside} the row's "
                       f"own tolerance ({r['tol']:.3f}).  Subject population: "
                       f"{r['population']}."),
        })
    return out


class DigitVariants(probe.Probe):
    """The open 4 and the barred 7."""

    module = "measure_digit_variants"
    batch = "18"
    out = "digit-variants.json"
    landed = NEW_ROWS
    keep = "number"
    analyse_kw = {"min_n_abs": 5, "min_n_frac": 0.0}
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = "the digit alternates: the open four and the barred seven"
    population_note = (
        "measures are over the 72-face text-face population "
        "(measure_wide2.py's population filter); the pre-registered "
        "numbers of `pre_registered` are over the 68-face "
        "refdata/wide/*.ttf replication set, which additionally carries "
        "the display/condensed faces and omits the three narrow references")

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        """This probe reads the font file, not a settling profile."""
        return path

    def official_run(self, **kw):
        sweep = self.sweep(guard=False, skip_empty=False)
        measures = sweep.measures
        closed = sorted(k for k, v in measures.items() if v.get("four_closed"))
        opened = sorted(k for k, v in measures.items()
                        if v.get("four_closed") is False)
        crossed = sorted(k for k, v in measures.items()
                         if v.get("seven_crossed"))
        ratios = [float(v["seven_mid_width_over_ref"])
                  for v in measures.values()
                  if v.get("seven_mid_width_over_ref") is not None]
        print(f"  4: {len(closed)} closed, {len(opened)} open")
        print(f"  4 open faces: {' '.join(opened)}")
        widest = max(measures,
                     key=lambda k: measures[k].get("seven_mid_width_over_ref")
                     or 0)
        print(f"  7: {len(crossed)} crossed; max mid/ref ratio "
              f"{max(ratios):.3f} ({widest})")

        rows, _pop = self.analyse(measures)
        landed = self.stamp(rows)
        for r in landed:
            # the rows are over the OPEN fours alone, which is a subset of
            # the population every other row is over: the flag and the
            # `population` string are what say so in the artifact.
            r["flags"] = list(r["flags"]) + ["SUBSET-POPULATION"]
            r["population"] = OPEN_FOUR_POPULATION
        self.report(landed)

        return self.header(
            census={"four_closed": len(closed), "four_open": len(opened),
                    "four_open_faces": opened,
                    "seven_crossed": len(crossed),
                    "seven_max_mid_width_over_ref": round(max(ratios), 6)},
            fonts=measures, rows=landed, domains=self.domains,
            settling=settling_report(landed))

    def check(self) -> int:
        """Assert the official code reproduces the pre-registered numbers."""
        closed = 0
        open_faces: List[str] = []
        tops: List[float] = []
        offsets: List[float] = []
        crossed = 0
        faces = replication_set()
        for label, path in faces:
            rf = load_font(path)
            four = probe_four(rf)
            seven = probe_seven(rf)
            if four is None:
                print(f"  !! {label}: no 4")
                continue
            if four["four_closed"]:
                closed += 1
            else:
                open_faces.append(label)
                tops.append(float(four["four_stem_free_top_over_ink_height"]))
                offsets.append(float(four["four_apex_offset_over_ink_width"]))
            if seven and seven["seven_crossed"]:
                crossed += 1
        bad: List[str] = []

        def want(name: str, got, expect) -> None:
            if got != expect:
                bad.append(f"{name}: {got!r} != {expect!r}")
            print(f"  [{'OK ' if got == expect else 'BAD'}] {name}: {got}")

        print(f"replication set: {len(faces)} .ttf faces of refdata/wide/")
        want("faces", len(faces), EXPECTED["faces"])
        want("closed", closed, EXPECTED["closed"])
        want("open", len(open_faces), EXPECTED["open"])
        want("stem free top range",
             (round(min(tops), 3), round(max(tops), 3)),
             EXPECTED["stem_free_top"])
        want("apex-stem offset range",
             (round(min(offsets), 3), round(max(offsets), 3)),
             EXPECTED["apex_offset"])
        want("crossed sevens", crossed, EXPECTED["crossed_sevens"])
        return self.verdict(bad, len(EXPECTED))


PROBE = DigitVariants()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
