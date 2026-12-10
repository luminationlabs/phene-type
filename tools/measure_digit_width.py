#!/usr/bin/env python3
"""Official probe: every digit's ink width over cap height.

What this probe is for
----------------------
Nine digits share one width name with E and F (``width: like(E)``), and R1
refuses a name one of whose members has no row: a mean over two of eleven
members is not the name's mean.  So every genome holds ``widths.E@width`` by
hand, and on the serif drafts the hold draws E and F a class sd and more
wide and stretches the 2's head to E's width.  The row each genome's hold
names as missing is ``<digit>_ink_width_over_cap_height`` over the bound
population, the digit twin of the capitals' own row: this probe measures it
with ``measure_cap_width.py``'s own expression on its own object.

The one already landed
----------------------
``one_width_over_cap_height`` (``measure_wide.py``) is the same quantity for
the 1 under an older spelling.  It is measured here as the reproduction
guard -- this probe's reading of the 1 must reproduce that row's n, mean,
sd, min and max -- and never landed a second time.

Pre-registration
----------------
``METHOD`` is the pre-registration document, fixed before the first official
run.  ``EXPECTED`` is the reproduction guard's table: the population mean and
the four class means per row, to six decimals (aggregates only), filled from
the first run.

    python tools/measure_digit_width.py --check   # reproduction guard
    python tools/measure_digit_width.py           # -> digit_width.json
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

#: The ten digits, by the name the corpus files them under.
DIGITS: Tuple[Tuple[str, str], ...] = (
    ("0", "zero"), ("1", "one"), ("2", "two"), ("3", "three"), ("4", "four"),
    ("5", "five"), ("6", "six"), ("7", "seven"), ("8", "eight"), ("9", "nine"))

#: The one whose quantity is already a landed row, under the older spelling.
ALREADY_LANDED = {"one": "one_width_over_cap_height"}

METHOD: Dict[str, str] = {
    "conventions": (
        "measure_cap_width.py's instrument, unchanged: for each face of the "
        "bound 72-face text population, measure_wide.WideProfile's glyph for "
        "the character (the face's DEFAULT figure, the one its cmap maps the "
        "digit's code point to, whatever its figure style), its ink bounding "
        "box from the ORIGINAL outline (a BoundsPen on the uncleaned glyph), "
        "width = x1 - x0, over the face's cap height (the H glyph's ink "
        "top).  A digit the face does not draw, or draws empty, is absent "
        "from that row's n.  Each reading is rounded to six decimals, as "
        "measure_cap_width.py rounds."),
    "the rows": (
        "`<digit>_ink_width_over_cap_height` for zero, two, three, four, "
        "five, six, seven, eight and nine.  The 1 is measured as "
        "`one_ink_width_over_cap_height` and NOT landed: it is the guard "
        "against the landed `one_width_over_cap_height`, which it must "
        "reproduce on n, mean, sd, min and max.  Verdicts are "
        "tools/analyze_wide.py::analyse run unmodified at grain='class', "
        "frac tolerance 0.030."),
    "the decision rule": (
        "Fixed before the first run.  A build honours a row when its own "
        "reading, by this instrument, lies within its class's standard "
        "deviation of the class mean."),
}

LANDED: Tuple[str, ...] = tuple(f"{name}_ink_width_over_cap_height"
                                for _ch, name in DIGITS
                                if name not in ALREADY_LANDED)

#: every row this probe measures, the guard's included
EVERY_ROW: Tuple[str, ...] = tuple(f"{name}_ink_width_over_cap_height"
                                   for _ch, name in DIGITS)


def _domain_entry(name: str) -> Dict[str, object]:
    return {
        "axis": "h", "cross_subject": False, "domain": "ink-width",
        "reference": "cap height", "space": "ink", "subject": name,
        "note": (f"{name}: the ink bounding box's width over the face's cap "
                 f"height (the H glyph's ink top), the face's default figure; "
                 f"the digit twin of the capitals' "
                 f"*_ink_width_over_cap_height rows.  Against the INK box, "
                 f"not the advance: sidebearings are a spacing decision"),
    }


DOMAINS: Dict[str, Dict[str, object]] = {
    m: _domain_entry(m.split("_")[0]) for m in LANDED}

#: AGGREGATES -- population mean, then the four class means, to six decimals.
#: No face is named and no per-face reading appears in this file.
EXPECTED: Dict[str, Dict[str, float]] = {
    "zero_ink_width_over_cap_height": {"mean": 0.701973, "sans/grotesque": 0.693787, "sans/humanist": 0.680954, "sans/geometric": 0.752226, "serif": 0.698841},
    "one_ink_width_over_cap_height": {"mean": 0.456489, "sans/grotesque": 0.442441, "sans/humanist": 0.445268, "sans/geometric": 0.368616, "serif": 0.492821},
    "two_ink_width_over_cap_height": {"mean": 0.650845, "sans/grotesque": 0.667444, "sans/humanist": 0.626111, "sans/geometric": 0.672909, "serif": 0.64649},
    "three_ink_width_over_cap_height": {"mean": 0.646961, "sans/grotesque": 0.67853, "sans/humanist": 0.62949, "sans/geometric": 0.668616, "serif": 0.633345},
    "four_ink_width_over_cap_height": {"mean": 0.725156, "sans/grotesque": 0.731632, "sans/humanist": 0.721774, "sans/geometric": 0.753363, "serif": 0.715296},
    "five_ink_width_over_cap_height": {"mean": 0.640406, "sans/grotesque": 0.670851, "sans/humanist": 0.622066, "sans/geometric": 0.687441, "serif": 0.620152},
    "six_ink_width_over_cap_height": {"mean": 0.66839, "sans/grotesque": 0.677202, "sans/humanist": 0.652095, "sans/geometric": 0.707204, "serif": 0.659318},
    "seven_ink_width_over_cap_height": {"mean": 0.652238, "sans/grotesque": 0.668943, "sans/humanist": 0.627476, "sans/geometric": 0.684237, "serif": 0.644925},
    "eight_ink_width_over_cap_height": {"mean": 0.662324, "sans/grotesque": 0.689609, "sans/humanist": 0.653627, "sans/geometric": 0.692347, "serif": 0.644782},
    "nine_ink_width_over_cap_height": {"mean": 0.66734, "sans/grotesque": 0.675881, "sans/humanist": 0.648269, "sans/geometric": 0.703912, "serif": 0.660108},
}


def measure_face(profile: "mw.WideProfile") -> Dict[str, float]:
    """``{'<digit>_ink_width_over_cap_height': ratio}`` for every digit drawn."""
    out: Dict[str, float] = {}
    if not profile.cap:
        return out
    for ch, name in DIGITS:
        gg = profile.g(ch)
        if gg is None or gg.bounds is None:
            continue
        x0, _y0, x1, _y1 = gg.bounds
        if x1 - x0 <= 0:
            continue
        out[f"{name}_ink_width_over_cap_height"] = round((x1 - x0) / profile.cap, 6)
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
    """The aggregates reproduce, and our 1 reproduces the landed 1."""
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
        ours = mine.get(f"{name}_ink_width_over_cap_height")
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
          f"pre-registered aggregates reproduced, and the 1 agrees with "
          f"one_width_over_cap_height on n, mean, sd, min and max")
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


class DigitWidth(probe.Probe):
    """Every digit's ink width over cap height."""

    module = "measure_digit_width"
    batch = "digit-width"
    out = "digit_width.json"
    landed = LANDED
    keep = "landed"
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("every digit's ink width over cap height: the rows the "
                  "width name the digits share with E and F has waited on")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        """The plainer wide profile: this probe reads ink boxes only."""
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {klass:15s} {len(row):2d} digits", flush=True)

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


PROBE = DigitWidth()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
