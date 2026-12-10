#!/usr/bin/env python3
"""Official probe: lowercase ink widths over x-height (f, r, a, v, x, m, w, k).

What this probe is for
----------------------
f and r share one width name (``r.yaml``: ``width: like(f)``), and R1 refuses
a name one of whose members has no row.  So every genome held
``widths.f@width`` by hand (``row: none``), and the hold drew the humanist f
narrower than its class by about a quarter of its width.  The rows each
genome's hold named as missing are ``f_ink_width_over_x_height`` and
``r_ink_width_over_x_height`` over the bound population: the lowercase twin
of the capitals' ``<X>_ink_width_over_cap_height``, measured with that
probe's own expression on its own object over a different reference.

The second round (2026-12-05) adds the a, the v and the x by the same
instrument.  a, e, v, x and y share one width name (``width: like(a)``), e
and y already had rows, and R1 refused the name for want of the other three,
so every genome held ``widths.a@width``: on the serif drafts one held body
for five letters the serif class draws from 0.87 to 1.10 x-heights wide,
with the serif renderer's slab reach on the v's, x's and y's open ends drawn
on top of it.  The rows are ``a_ink_width_over_x_height``,
``v_ink_width_over_x_height`` and ``x_ink_width_over_x_height``; the f's and
the r's rows reproduce unchanged.

The third round (2026-12-05) adds the m and the w.  w shares the m's width
name (``width: like(m)``), neither had a row, and every genome held
``widths.m@width``: on the serif drafts the held body drew the w 1.03 of
the slab subclass's median ink width while the v beside it drew 1.02, and
the narrower slab reach on the w's open ends (``tools/measure_diagonal_
reach.py``) narrows it further at the same body.  The rows are
``m_ink_width_over_x_height`` and ``w_ink_width_over_x_height``.

The fourth round (2026-12-05) adds the k.  k shares the n's width name
(``width: like(n)``), which also holds the space and so can never be
derived; with the serif renderer's narrower reach on its limbs' ends the
held body draws the slab k at 0.89 of the slab faces' median ink width.
The row is ``k_ink_width_over_x_height``.

The one already landed
----------------------
``y_width_over_x_height`` (``measure_wide.py``) is the same quantity for the
y under an older spelling.  It is measured here as the reproduction guard --
this probe's reading of the y must reproduce that row's n, mean, sd, min and
max -- and never landed a second time.

Pre-registration
----------------
``METHOD`` is the pre-registration document, fixed before the first official
run.  ``EXPECTED`` is the reproduction guard's table: the population mean and
the four class means per row, to six decimals (aggregates only), filled from
the first run.

    python tools/measure_lc_width.py --check   # reproduction guard
    python tools/measure_lc_width.py           # -> lc_width.json
"""

from __future__ import annotations

import json
import os
import sys
from typing import Dict, List, Sequence, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import probe                                          # noqa: E402
import analyze_wide                                   # noqa: E402
import measure_wide as mw                             # noqa: E402

WIDE = probe.WIDE

#: The letters, by the name the corpus files them under: the two members of
#: the f's width name, the three members of the a's name that had no row,
#: and the guard.
DIGITS: Tuple[Tuple[str, str], ...] = (("f", "f"), ("r", "r"), ("a", "a"),
                                       ("v", "v"), ("x", "x"), ("y", "y"),
                                       ("m", "m"), ("w", "w"), ("k", "k"))

#: The one whose quantity is already a landed row, under the older spelling.
ALREADY_LANDED = {"y": "y_width_over_x_height"}

METHOD: Dict[str, str] = {
    "conventions": (
        "measure_cap_width.py's instrument over the x-height: for each face "
        "of the bound 72-face text population, measure_wide.WideProfile's "
        "glyph for the letter, its ink bounding box from the ORIGINAL outline "
        "(a BoundsPen on the uncleaned glyph), width = x1 - x0, over the "
        "face's x-height (WideProfile.xh, the x glyph's ink top -- the "
        "reference y_width_over_x_height is stated over).  A letter the face "
        "does not draw, or draws empty, is absent from that row's n.  Each "
        "reading is rounded to six decimals, as measure_cap_width.py "
        "rounds."),
    "the rows": (
        "`f_ink_width_over_x_height` and `r_ink_width_over_x_height`.  The y "
        "is measured as `y_ink_width_over_x_height` and NOT landed: it is the "
        "guard against the landed `y_width_over_x_height`, which it must "
        "reproduce on n, mean, sd, min and max.  Verdicts are "
        "tools/analyze_wide.py::analyse run unmodified at grain='class', "
        "frac tolerance 0.030."),
    "the second round": (
        "Fixed 2026-12-05 before its first run: the same instrument, the same "
        "population and the same verdict call, on the double-storey a's, the "
        "v's and the x's glyphs (the default cmap glyph; a face whose a is "
        "single-storey is read as it draws).  Landed as "
        "`a_ink_width_over_x_height`, `v_ink_width_over_x_height` and "
        "`x_ink_width_over_x_height`; the f's and the r's aggregates must "
        "reproduce unchanged."),
    "the third round": (
        "Fixed 2026-12-05 before its first run: the same instrument, the "
        "same population and the same verdict call, on the m's and the w's "
        "glyphs.  Landed as `m_ink_width_over_x_height` and "
        "`w_ink_width_over_x_height`; every earlier round's aggregates must "
        "reproduce unchanged."),
    "the fourth round": (
        "Fixed 2026-12-05 before its first run: the same instrument, the "
        "same population and the same verdict call, on the k's glyph.  "
        "Landed as `k_ink_width_over_x_height`; every earlier round's "
        "aggregates must reproduce unchanged."),
    "the decision rule": (
        "Fixed before the first run.  A build honours a row when its own "
        "reading, by this instrument, lies within its class's standard "
        "deviation of the class mean."),
}

LANDED: Tuple[str, ...] = tuple(f"{name}_ink_width_over_x_height"
                                for _ch, name in DIGITS
                                if name not in ALREADY_LANDED)

#: every row this probe measures, the guard's included
EVERY_ROW: Tuple[str, ...] = tuple(f"{name}_ink_width_over_x_height"
                                   for _ch, name in DIGITS)


def _domain_entry(name: str) -> Dict[str, object]:
    return {
        "axis": "h", "cross_subject": False, "domain": "ink-width",
        "reference": "x-height", "space": "ink", "subject": name,
        "note": (f"{name}: the ink bounding box's width over the face's "
                 f"x-height (the x glyph's ink top); the lowercase twin of "
                 f"the capitals' *_ink_width_over_cap_height rows.  Against "
                 f"the INK box, not the advance: sidebearings are a spacing "
                 f"decision"),
    }


DOMAINS: Dict[str, Dict[str, object]] = {
    m: _domain_entry(m.split("_")[0]) for m in LANDED}

#: AGGREGATES -- population mean, then the four class means, to six decimals.
#: No face is named and no per-face reading appears in this file.
EXPECTED: Dict[str, Dict[str, float]] = {
    "f_ink_width_over_x_height": {"mean": 0.706592, "sans/grotesque": 0.566789, "sans/humanist": 0.680623, "sans/geometric": 0.637366, "serif": 0.798559},
    "r_ink_width_over_x_height": {"mean": 0.647757, "sans/grotesque": 0.515231, "sans/humanist": 0.562676, "sans/geometric": 0.55964, "serif": 0.764671},
    "a_ink_width_over_x_height": {"mean": 0.9062, "sans/grotesque": 0.881173, "sans/humanist": 0.852343, "sans/geometric": 0.930316, "serif": 0.93074},
    "v_ink_width_over_x_height": {"mean": 1.00952, "sans/grotesque": 0.905806, "sans/humanist": 0.940002, "sans/geometric": 0.978258, "serif": 1.09105},
    "x_ink_width_over_x_height": {"mean": 0.983449, "sans/grotesque": 0.906784, "sans/humanist": 0.923874, "sans/geometric": 0.937679, "serif": 1.053512},
    "y_ink_width_over_x_height": {"mean": 1.017526, "sans/grotesque": 0.903614, "sans/humanist": 0.956674, "sans/geometric": 0.998083, "serif": 1.096766},
    "m_ink_width_over_x_height": {"mean": 1.581106, "sans/grotesque": 1.388755, "sans/humanist": 1.417241, "sans/geometric": 1.51692, "serif": 1.7475},
    "w_ink_width_over_x_height": {"mean": 1.516422, "sans/grotesque": 1.36954, "sans/humanist": 1.424647, "sans/geometric": 1.503479, "serif": 1.62012},
    "k_ink_width_over_x_height": {"mean": 0.965066, "sans/grotesque": 0.834439, "sans/humanist": 0.838659, "sans/geometric": 0.856288, "serif": 1.10302},
}


def measure_face(profile: "mw.WideProfile") -> Dict[str, float]:
    """``{'<letter>_ink_width_over_x_height': ratio}`` for every letter drawn."""
    out: Dict[str, float] = {}
    if not profile.xh:
        return out
    for ch, name in DIGITS:
        gg = profile.g(ch)
        if gg is None or gg.bounds is None:
            continue
        x0, _y0, x1, _y1 = gg.bounds
        if x1 - x0 <= 0:
            continue
        out[f"{name}_ink_width_over_x_height"] = round((x1 - x0) / profile.xh, 6)
    return out


def analyse(measures: Dict[str, Dict[str, float]]) -> List[Dict]:
    rows, _pop = PROBE.analyse(measures, keep=EVERY_ROW, mode="landed")
    rank = {m: i for i, m in enumerate(EVERY_ROW)}
    rows = [r for r in rows if r["measure"] in rank]
    rows.sort(key=lambda r: rank[r["measure"]])
    return rows


def _aggregates(rows: Sequence[Dict]) -> Dict[str, Dict[str, float]]:
    out: Dict[str, Dict[str, float]] = {}
    for r in rows:
        cell = {"mean": round(float(r["mean"]), 6)}
        for klass in analyze_wide.CLASSES:
            entry = r["classes"].get(klass)
            if entry and entry.get("n"):
                cell[klass] = round(float(entry["mean"]), 6)
        out[r["measure"]] = cell
    return out


def _check() -> int:
    """The aggregates reproduce, and our y reproduces the landed y."""
    sweep = PROBE.sweep()
    rows = analyse(sweep.measures)
    got = _aggregates(rows)
    bad: List[str] = []
    for measure, want in EXPECTED.items():
        have = got.get(measure)
        if have is None:
            bad.append(f"{measure}: not measured")
            continue
        for key, value in want.items():
            if have.get(key) != value:
                bad.append(f"{measure}.{key}: {have.get(key)!r} != {value!r}")
    landed = {r["measure"]: r
              for r in json.load(open(os.path.join(WIDE, "verdicts.json")))}
    mine = {r["measure"]: r for r in rows}
    for name, shipped_name in sorted(ALREADY_LANDED.items()):
        shipped = landed.get(shipped_name)
        ours = mine.get(f"{name}_ink_width_over_x_height")
        if shipped is None or ours is None:
            bad.append(f"{shipped_name}: missing from verdicts.json or run")
            continue
        for key in ("n", "mean", "sd", "min", "max"):
            if round(float(shipped[key]), 6) != round(float(ours[key]), 6):
                bad.append(f"{shipped_name}.{key}: {ours[key]!r} "
                           f"!= shipped {shipped[key]!r}")
    if bad:
        print("REPRODUCTION FAILED:")
        for line in bad:
            print("  " + line)
        return 1
    print(f"reproduction: {sum(len(v) for v in EXPECTED.values())} "
          f"pre-registered aggregates reproduced, and the y agrees with "
          f"y_width_over_x_height on n, mean, sd, min and max")
    return 0


def _print_expected() -> int:
    sweep = PROBE.sweep()
    rows = analyse(sweep.measures)
    print("EXPECTED = {")
    for measure, cell in _aggregates(rows).items():
        body = ", ".join(f'"{k}": {v!r}' for k, v in cell.items())
        print(f'    "{measure}": {{{body}}},')
    print("}")
    return 0


class LcWidth(probe.Probe):
    """Lowercase ink widths over x-height: f, r, a, v and x."""

    module = "measure_lc_width"
    batch = "lc-width"
    out = "lc_width.json"
    landed = LANDED
    keep = "landed"
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("lowercase ink widths over x-height: the rows the f's, "
                  "the a's and the m's width names have waited on, and the "
                  "k's own")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        """The plainer wide profile: this probe reads ink boxes only."""
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {klass:15s} {len(row):2d} letters", flush=True)

    def official_run(self, **kw):
        sweep = self.sweep()
        rows = analyse(sweep.measures)
        landed = self.stamp([dict(r) for r in rows])
        held = [r for r in rows if r["measure"] not in LANDED]
        dropped = self.dropped(landed)
        self.report(landed, dropped)
        for r in held:
            print(f"  held back: {r['measure']} = "
                  f"{ALREADY_LANDED[r['measure'].split('_')[0]]}  "
                  f"mean {r['mean']:.4f}")
        return self.header(fonts=sweep.measures, classes=sweep.classes,
                           rows=landed, dropped_rows=dropped,
                           domains=self.domains_for(landed))

    check = staticmethod(_check)

    def arguments(self, ap):
        ap.add_argument("--print-expected", action="store_true",
                        help="print the aggregate table this code measures")

    def dispatch(self, args):
        return _print_expected() if args.print_expected else None


PROBE = LcWidth()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
