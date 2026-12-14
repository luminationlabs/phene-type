#!/usr/bin/env python3
"""Official probe: how far the k's and K's arm reaches against the leg.

What this probe is for
----------------------
The k's and the K's arm leave the stem at the knee and end on the x-height
(the cap height); the leg ends on the baseline.  Across the sans population
the arm's reach over the leg's holds within a few per cent at every width
while the arm's angle falls as the letter widens (TEST-PLAN, decision of
2026-11-30), so the reach is the arm's structure and the angle is what the
knee and the width make of it.  No row read where the arm ends.  This probe reads it on the
population's ink and lands it as two rows.

The instrument
--------------
The glyph's overlap-removed outline (``measure_wide.WideProfile``), flattened.
The **arm's reach** is the rightmost x the outline reaches from 0.85 of the
reference line (the x-height for k, the cap height for K, the face's own,
measured on its x and H) up to the glyph's ink top; the **leg's reach** the
rightmost x it reaches from the glyph's ink bottom up to 0.15 of the
reference line.  Both are taken from the glyph's
ink left.  The row is the arm's reach over the leg's.  Above the knee and
right of the stem only the arm stands in the top band (on the k, the
ascender's ink stands left of it), and below the knee only the leg in the
bottom band, so the band's rightmost ink is that stroke's end, its cut face
or its serif included, as the eye reads it.

Pre-registration
----------------
``METHOD`` is fixed before the first official run (2026-12-14), the
control and its tolerance with it; ``EXPECTED`` is the reproduction guard's
table, filled from that run.

    python tools/measure_arm_reach.py --check     # reproduction guard
    python tools/measure_arm_reach.py             # -> arm_reach.json
    python tools/measure_arm_reach.py --table     # by class and serif subclass
    python tools/measure_arm_reach.py --ours      # our builds and the control
"""
from __future__ import annotations

import os
import re
import shutil
import statistics
import sys
import tempfile
from typing import Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import probe                                          # noqa: E402

METHOD: Dict[str, str] = {
    "conventions": (
        "Geometry is measure_wide.WideProfile's overlap-removed, flattened "
        "outline.  The reference line is "
        "the face's own x-height (its x) for k and cap height (its H) for K.  "
        "A face that does not draw the glyph, or whose bands hold no ink, is "
        "absent from that row."),
    "the reaches": (
        "The arm's band runs from 0.85 of the reference line to the glyph's "
        "ink top, the leg's from the glyph's ink bottom to 0.15 of the "
        "reference line.  A stroke's reach is the largest x the outline "
        "reaches inside its band (the flattened outline's segments clipped "
        "to the band, so a corner standing on the band's end is read where "
        "it stands, not at the nearest scanline), from the glyph's ink left: "
        "the stroke's end, its cut face or serif included."),
    "the rows": (
        "`k_arm_reach_over_leg_reach`, `K_arm_reach_over_leg_reach`: the "
        "arm's reach over the leg's.  1 where the arm ends as far right as "
        "the leg, under 1 where it ends inboard of it."),
    "the control": (
        "Fixed before the population was read (2026-12-14).  On our own "
        "builds (each genome under the renderer it names, at its own seed, "
        "compiled and read back through this instrument), the resolver "
        "stands both the arm's and the leg's cut corners on the body's right "
        "limit, so a sans build must read 1 within 0.005.  With the arm's end "
        "moved to a stated ink reach of 0.90 and of 0.94 of the body (a "
        "scratch copy of the corpus whose k and K state the reach as a "
        "numeral, built under structural validation, on neutral-grotesque "
        "and humanist), the row must read the stated reach back within "
        "0.005.  A miss outside 0.005 refuses the instrument."),
    "the decision rule": (
        "Fixed before the first run.  A build honours a row when its own "
        "reading, by this instrument, lies within its class's standard "
        "deviation of the class mean."),
}

ARM_FROM, LEG_TO = 0.85, 0.15

#: (glyph, row)
SITES: Tuple[Tuple[str, str], ...] = (
    ("k", "k_arm_reach_over_leg_reach"),
    ("K", "K_arm_reach_over_leg_reach"),
)
LANDED: Tuple[str, ...] = tuple(row for _ch, row in SITES)


def _domain(ch: str) -> Dict[str, object]:
    line = "x-height" if ch == "k" else "cap height"
    return {
        "axis": "h", "cross_subject": False, "domain": "right-reach-ratio",
        "space": "ink", "reference": f"the {ch}'s leg reach", "subject": ch,
        "note": (f"the {ch}'s arm's rightmost ink from 0.85 of the {line} to "
                 f"the ink top, over its leg's rightmost ink from the ink "
                 f"bottom to 0.15 of the {line}, both from the ink left")}


DOMAINS: Dict[str, Dict[str, object]] = {row: _domain(ch) for ch, row in SITES}

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).
EXPECTED: Dict[str, Dict[str, float]] = {
    "K_arm_reach_over_leg_reach": {"geometric-representative": 0.971681,
                                   "grotesque-representative": 0.999122,
                                   "humanist-representative": 0.966783,
                                   "serif-representative": 0.974203},
    "k_arm_reach_over_leg_reach": {"geometric-representative": 0.965596,
                                   "grotesque-representative": 0.962687,
                                   "humanist-representative": 0.971065,
                                   "serif-representative": 0.961887},
}


def _rightmost(g, lo: float, hi: float) -> Optional[float]:
    """The largest x the outline reaches between heights ``lo`` and ``hi``:
    each flattened segment clipped to the band, its clipped ends compared."""
    best = None
    for contour in g.contours:
        n = len(contour)
        for i in range(n):
            (ax, ay), (bx, by) = contour[i], contour[(i + 1) % n]
            if max(ay, by) < lo or min(ay, by) > hi:
                continue
            for y, x in ((ay, ax), (by, bx)):
                if lo <= y <= hi:
                    best = x if best is None else max(best, x)
            if ay != by:
                for edge in (lo, hi):
                    t = (edge - ay) / (by - ay)
                    if 0.0 < t < 1.0:
                        x = ax + t * (bx - ax)
                        best = x if best is None else max(best, x)
    return best


def reaches(g, ref: float) -> Optional[Tuple[float, float, float]]:
    """``(arm reach, leg reach, ink width)`` from the ink left, or None."""
    if g is None or g.bounds is None or not ref:
        return None
    x0, y0, x1, y1 = g.bounds
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return None
    arm = _rightmost(g, ARM_FROM * ref, y1)
    leg = _rightmost(g, y0, LEG_TO * ref)
    if arm is None or leg is None or leg - x0 <= 0:
        return None
    return arm - x0, leg - x0, x1 - x0


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``; the sidecar keeps each
    reach over the ink width beside the row."""
    out: Dict[str, float] = {}
    for ch, row in SITES:
        ref = profile.xh if ch == "k" else profile.cap
        got = reaches(profile.g(ch), ref)
        if got is None:
            continue
        arm, leg, width = got
        out[row] = round(arm / leg, 6)
        out[f"_{ch}_arm_reach_over_ink_width"] = round(arm / width, 6)
        out[f"_{ch}_leg_reach_over_ink_width"] = round(leg / width, 6)
    return out


# ---------------------------------------------------------------------------
# by class, and our own builds
# ---------------------------------------------------------------------------

def _style_of() -> Dict[str, str]:
    import json

    faces = json.loads(open(os.path.join(probe.WIDE, "faces.json")).read())
    return {k: str(v.get("style")) for k, v in faces.items()}


def _groups(sweep) -> Dict[str, List[Dict[str, float]]]:
    style = _style_of()
    groups: Dict[str, List[Dict[str, float]]] = {}
    for label, row in sweep.measures.items():
        klass = sweep.classes[label]
        groups.setdefault(klass, []).append(row)
        groups.setdefault("all", []).append(row)
        if klass == "serif":
            groups.setdefault(f"serif/{style.get(label)}", []).append(row)
    return groups


def _print_table() -> int:
    """Each row by class and serif subclass: mean, sd, n and range."""
    groups = _groups(PROBE.sweep())
    for _ch, row in SITES:
        print(row)
        for name, rows in sorted(groups.items()):
            vals = sorted(float(r[row]) for r in rows if row in r)
            if not vals:
                continue
            sd = statistics.stdev(vals) if len(vals) > 1 else 0.0
            print(f"  {name:22s} mean {statistics.mean(vals):.4f} sd {sd:.4f} "
                  f"n {len(vals):2d}  {vals[0]:.4f} to {vals[-1]:.4f}")
    return 0


#: our own builds: (name, renderer, genome); each at its genome's own seed
OURS: Tuple[Tuple[str, str, str], ...] = (
    ("neutral-grotesque", "grotesque", "neutral-grotesque"),
    ("humanist", "grotesque", "humanist"),
    ("demo-contrast", "grotesque", "demo-contrast"),
    ("test-single-storey", "grotesque", "test-single-storey"),
    ("test-double-storey", "grotesque", "test-double-storey"),
    ("serif-slab", "serif", "serif-slab"),
    ("serif-transitional", "serif",
     os.path.join(probe.ROOT, "genomes", "draft", "serif-transitional.yaml")),
)
#: the control's stated reaches, and the builds it moves them on
CONTROL_REACHES = (0.90, 0.94)
CONTROL_BUILDS = ("neutral-grotesque", "humanist")
CONTROL_TOLERANCE = 0.005

_ARM_END = re.compile(r"(arm\.end:\s*\{at: \{h: )('[^']*'|[^,]+)(, v: top\}\})")


def _corpus_with_reach(reach: float, into: str) -> str:
    """A scratch copy of the shipped corpus whose k and K state the arm's end
    as an ink reach of ``reach`` (a numeral: a control, never a style)."""
    src = os.path.join(probe.ROOT, "corpus")
    dst = os.path.join(into, "corpus")
    shutil.copytree(src, dst)
    for rel in (os.path.join("lowercase", "k.yaml"), os.path.join("uppercase", "K.yaml")):
        path = os.path.join(dst, rel)
        text = open(path).read()
        moved, n = _ARM_END.subn(lambda m: f"{m.group(1)}'ink({reach})'{m.group(3)}", text)
        if n != 1:
            raise RuntimeError(f"{rel}: the arm's end is not where the control looks")
        with open(path, "w") as fh:
            fh.write(moved)
    return dst


def read_build(genome_name: str, renderer: str, *, corpus_root: Optional[str] = None,
               seed: Optional[int] = None, genome=None,
               validate: Optional[str] = None) -> Dict[str, float]:
    """This instrument on one of our builds, compiled and read back.  A
    control that moves a held dial passes ``validate="none"``: the hold's
    beyond-observed marker travels with the genome and refuses a value back
    inside the envelope, and the instrument is what is under test."""
    from measure_wide import WideProfile
    from phene_type import api

    corpus = api.load_corpus(corpus_root)
    g = genome if genome is not None else api.load_genome(genome_name)
    result = api.build(corpus, g, renderer=renderer,
                       seed=g.seed if seed is None else seed, epoch=0,
                       validate=validate or ("structural" if corpus_root else "full"))
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "ours.otf")
        api.save_font(result.font, path)
        return measure_face(WideProfile(path, genome_name, "control"))


def _ours() -> int:
    print("our builds, each under its own renderer at its own seed")
    for name, renderer, genome in OURS:
        got = read_build(genome, renderer)
        print(f"  {name:20s} {renderer:9s} " + "  ".join(
            f"{row} {got.get(row, float('nan')):.4f}" for _ch, row in SITES))
    print(f"control: the arm's end stated as an ink reach "
          f"(tolerance {CONTROL_TOLERANCE})")
    worst = 0.0
    with tempfile.TemporaryDirectory() as tmp:
        for reach in CONTROL_REACHES:
            root = _corpus_with_reach(reach, os.path.join(tmp, f"r{reach}"))
            for name, renderer, genome in OURS:
                if name not in CONTROL_BUILDS:
                    continue
                got = read_build(genome, renderer, corpus_root=root)
                for _ch, row in SITES:
                    miss = got.get(row, float("nan")) - reach
                    worst = max(worst, abs(miss))
                    print(f"  {name:20s} stated {reach:.2f}  {row} "
                          f"{got.get(row, float('nan')):.4f}  miss {miss:+.4f}")
    print(f"control {'PASSES' if worst <= CONTROL_TOLERANCE else 'FAILS'}: "
          f"worst miss {worst:.4f} against {CONTROL_TOLERANCE}")
    return 0


def _print_expected() -> int:
    live = PROBE.readings()
    table: Dict[str, Dict[str, float]] = {}
    for role, row in sorted(live.items()):
        for measure in LANDED:
            if measure in row:
                table.setdefault(measure, {})[role] = round(float(row[measure]), 6)
    print("EXPECTED: Dict[str, Dict[str, float]] = {")
    for measure, cells in sorted(table.items()):
        print(f"    {measure!r}: {cells!r},")
    print("}")
    return 0


class ArmReach(probe.Probe):
    """How far the k's and K's arm reaches against the leg."""

    module = "measure_arm_reach"
    batch = "arm-reach"
    out = "arm_reach.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("how far the k's and K's arm reaches against the leg: the "
                  "arm's rightmost ink near the x-height (cap height) over the "
                  "leg's near the baseline")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        from measure_wide import WideProfile

        return WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {klass:15s} {len(row)} reading(s)", flush=True)

    def arguments(self, ap):
        ap.add_argument("--print-expected", action="store_true",
                        help="print the replication set's readings")
        ap.add_argument("--table", action="store_true",
                        help="print each row by class and serif subclass")
        ap.add_argument("--ours", action="store_true",
                        help="read our own builds and run the control")

    def dispatch(self, args):
        if args.print_expected:
            return _print_expected()
        if args.table:
            return _print_table()
        if args.ours:
            return _ours()
        return None


PROBE = ArmReach()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
