#!/usr/bin/env python3
"""Official probe: every capital's ink width over cap height.

Why this probe exists
---------------------
``genome.widths`` carries a capital's width as a **class norm**: no corpus file
may cite a width, and a description's only width statement is the class name.
DESCRIPTION-SPEC decision 12 binds that table to the measurement ("worked-letter
width assignments follow measured ink clusters"), so cutting the table is a
measurement question and every capital needs a landed row.  Three capitals
carry one under an older spelling (``G_width_over_cap_height``,
``J_width_over_cap_height``, ``M_width_over_cap_height``); this probe measures
the other twenty-three over the same bound 72-face text population and
with the same class split, so the class table is cut against the population
rather than against a reading of a render.

What is measured
----------------
``<X>_ink_width_over_cap_height`` = the capital's **ink bounding-box width** over the
face's cap height (the H glyph's ink top, this project's convention), both in
the face's own units.  It is exactly the quantity the three shipped
``*_width_over_cap_height`` rows already carry, computed by the same expression on the
same object -- ``mw.WideProfile.g(ch).bounds`` and ``mw.WideProfile.cap`` --
which is what makes the reproduction guard below possible and total.

The ratio is against the **ink box**, not the advance: sidebearings are a
spacing decision and ``measure_wide.py``'s normalisation note keeps them out of
a width row.

The reproduction guard
----------------------
``EXPECTED`` holds **aggregates only** -- the population mean and the four
class means, to six decimals, per letter (BOUNDARIES §3: published artifacts
carry aggregates, never per-font-per-feature values).  ``--check`` asserts two
things at once:

1. every one of those aggregates reproduces, and
2. this probe's own reading of **G, J and M** reproduces the three
   ``*_width_over_cap_height`` rows *already landed in* ``verdicts.json`` -- mean, sd,
   min and max, exactly -- which proves the twenty-three are the same
   quantity as the three that shipped, and not a new definition wearing the
   same name.

G, J and M are therefore measured here and **deliberately not landed**: their
row exists, under the older ``_width_over_cap_height`` spelling, and landing a second
row for the same quantity would put the same number in the ledger twice.

    python tools/measure_cap_width.py --check   # reproduction guard
    python tools/measure_cap_width.py           # -> cap-width.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.
"""
from __future__ import annotations

from typing import Dict, List, Sequence, Tuple
import json
import os

import probe                                         # noqa: E402
import analyze_wide                                  # noqa: E402
import measure_wide as mw                            # noqa: E402

ROOT, WIDE, REFDATA = probe.ROOT, probe.WIDE, probe.REFDATA

BATCH = "cap-width"

#: Every capital, in alphabetical order.  All 26 are measured; see NEW_ROWS.
CAPITALS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

#: The three whose quantity is already a landed row, under the older spelling.
#: Measured here as the reproduction guard, never landed a second time.
ALREADY_LANDED = {"G": "G_width_over_cap_height",
                  "J": "J_width_over_cap_height",
                  "M": "M_width_over_cap_height"}

#: Measured here and HELD BACK, with the reason.  A landed INVARIANT or BANDED
#: row obliges a skeleton-side classification -- an adapter, an out-of-scope
#: reason, or a "waiting" note -- in
#: ``src/phene_type/evaluate/skeleton_adapters.py``, and
#: ``tests/test_skeleton_eval.py`` makes that a gate: nothing may fall through
#: unclassified.  A capital's ink width is skeleton-readable (it IS the frame's
#: body width), so the right entry for one of these rows is an ADAPTER and not
#: a waiver.  Empty: every capital measured here has one.
NOT_LANDED: Dict[str, str] = {}

#: The rows this probe lands: every capital with no width row of its own and
#: no skeleton-side obligation outstanding.
NEW_ROWS = tuple(f"{ch}_ink_width_over_cap_height"
                 for ch in CAPITALS
                 if ch not in ALREADY_LANDED
                 and f"{ch}_ink_width_over_cap_height" not in NOT_LANDED)

#: The four bound CLASSES, from the analyser, in its own order: a class is
#: derived from a face's two axes and spelled with both slots the bound grain
#: resolves.
CLASSES = analyze_wide.CLASSES

METHOD = (
    "For each face of the bound 72-face text population "
    "(measure_wide2.py's population filter: no duplicates, no fatals, no "
    "display/condensed-flagged faces), for each of the 26 capitals: the ink "
    "bounding box of the glyph, from the ORIGINAL outline "
    "(measure_wide.GlyphGeometry takes its bounds with a BoundsPen on the "
    "uncleaned glyph), width = x1 - x0, divided by the face's cap height "
    "(measured_globals()['cap_height_H_glyph'], the H glyph's ink top).  A "
    "capital the face does not draw, or draws with an empty outline, is "
    "absent from that row's n.  Each reading is rounded to six decimals, "
    "which is what mw.WideProfile.measure() does to every value it writes "
    "into metrics-wide2.json and therefore what the three rows this probe "
    "reproduces were computed from.  Verdicts are "
    "tools/analyze_wide.py::analyse run unmodified at grain='class', frac "
    "tolerance 0.030."
)

#: AGGREGATES -- population mean, then the four class means, to six decimals.
#: Aggregates only, by BOUNDARIES §3; no face is named and no per-face reading
#: appears in this file.  Filled by --print-expected: these numbers can only
#: change if this code changes or the population does.
EXPECTED: Dict[str, Dict[str, float]] = {
    "A_ink_width_over_cap_height": {"mean": 0.951212, "sans/grotesque": 0.882787, "sans/humanist": 0.881032, "sans/geometric": 0.926741, "serif": 1.01543},
    "B_ink_width_over_cap_height": {"mean": 0.764389, "sans/grotesque": 0.728158, "sans/humanist": 0.691806, "sans/geometric": 0.728089, "serif": 0.818803},
    "C_ink_width_over_cap_height": {"mean": 0.838961, "sans/grotesque": 0.82711, "sans/humanist": 0.767327, "sans/geometric": 0.878151, "serif": 0.860052},
    "D_ink_width_over_cap_height": {"mean": 0.878314, "sans/grotesque": 0.78717, "sans/humanist": 0.797261, "sans/geometric": 0.850481, "serif": 0.957701},
    "E_ink_width_over_cap_height": {"mean": 0.710946, "sans/grotesque": 0.677462, "sans/humanist": 0.595251, "sans/geometric": 0.637813, "serif": 0.791465},
    "F_ink_width_over_cap_height": {"mean": 0.675624, "sans/grotesque": 0.642409, "sans/humanist": 0.578178, "sans/geometric": 0.624258, "serif": 0.742645},
    "G_ink_width_over_cap_height": {"mean": 0.907346, "sans/grotesque": 0.849908, "sans/humanist": 0.813466, "sans/geometric": 0.939478, "serif": 0.959131},
    "H_ink_width_over_cap_height": {"mean": 0.895244, "sans/grotesque": 0.771409, "sans/humanist": 0.766423, "sans/geometric": 0.790022, "serif": 1.03008},
    "I_ink_width_over_cap_height": {"mean": 0.265711, "sans/grotesque": 0.165768, "sans/humanist": 0.148611, "sans/geometric": 0.151849, "serif": 0.388066},
    "J_ink_width_over_cap_height": {"mean": 0.530656, "sans/grotesque": 0.554405, "sans/humanist": 0.390704, "sans/geometric": 0.543061, "serif": 0.570041},
    "K_ink_width_over_cap_height": {"mean": 0.854443, "sans/grotesque": 0.777894, "sans/humanist": 0.734545, "sans/geometric": 0.765521, "serif": 0.960212},
    "L_ink_width_over_cap_height": {"mean": 0.682654, "sans/grotesque": 0.616764, "sans/humanist": 0.581081, "sans/geometric": 0.601693, "serif": 0.774372},
    "M_ink_width_over_cap_height": {"mean": 1.10295, "sans/grotesque": 0.952986, "sans/humanist": 0.967668, "sans/geometric": 1.002242, "serif": 1.250456},
    "N_ink_width_over_cap_height": {"mean": 0.898093, "sans/grotesque": 0.777829, "sans/humanist": 0.763212, "sans/geometric": 0.814997, "serif": 1.027164},
    "O_ink_width_over_cap_height": {"mean": 0.944547, "sans/grotesque": 0.896098, "sans/humanist": 0.896634, "sans/geometric": 0.98824, "serif": 0.971391},
    "P_ink_width_over_cap_height": {"mean": 0.72818, "sans/grotesque": 0.714687, "sans/humanist": 0.658855, "sans/geometric": 0.696873, "serif": 0.769846},
    "Q_ink_width_over_cap_height": {"mean": 0.985742, "sans/grotesque": 0.904515, "sans/humanist": 0.943862, "sans/geometric": 1.014186, "serif": 1.029224},
    "R_ink_width_over_cap_height": {"mean": 0.826604, "sans/grotesque": 0.765468, "sans/humanist": 0.7234, "sans/geometric": 0.7355, "serif": 0.919831},
    "S_ink_width_over_cap_height": {"mean": 0.69478, "sans/grotesque": 0.753622, "sans/humanist": 0.673141, "sans/geometric": 0.728039, "serif": 0.667311},
    "T_ink_width_over_cap_height": {"mean": 0.820085, "sans/grotesque": 0.77688, "sans/humanist": 0.753505, "sans/geometric": 0.762701, "serif": 0.881481},
    "U_ink_width_over_cap_height": {"mean": 0.881701, "sans/grotesque": 0.764153, "sans/humanist": 0.754834, "sans/geometric": 0.784398, "serif": 1.010688},
    "V_ink_width_over_cap_height": {"mean": 0.940712, "sans/grotesque": 0.861316, "sans/humanist": 0.861618, "sans/geometric": 0.925676, "serif": 1.010404},
    "W_ink_width_over_cap_height": {"mean": 1.370967, "sans/grotesque": 1.271698, "sans/humanist": 1.262086, "sans/geometric": 1.366297, "serif": 1.457766},
    "X_ink_width_over_cap_height": {"mean": 0.909976, "sans/grotesque": 0.852122, "sans/humanist": 0.820937, "sans/geometric": 0.854793, "serif": 0.985775},
    "Y_ink_width_over_cap_height": {"mean": 0.887473, "sans/grotesque": 0.841452, "sans/humanist": 0.811312, "sans/geometric": 0.851449, "serif": 0.947492},
    "Z_ink_width_over_cap_height": {"mean": 0.765707, "sans/grotesque": 0.747329, "sans/humanist": 0.724367, "sans/geometric": 0.746675, "serif": 0.795221},
}


# --------------------------------------------------------------------------
# the probe
# --------------------------------------------------------------------------

def measure_face(profile: "mw.WideProfile") -> Dict[str, float]:
    """``{'<X>_ink_width_over_cap_height': ratio}`` for every capital the face draws."""
    out: Dict[str, float] = {}
    if not profile.cap:
        return out
    for ch in CAPITALS:
        gg = profile.g(ch)
        if gg is None or gg.bounds is None:
            continue
        x0, _y0, x1, _y1 = gg.bounds
        w = x1 - x0
        if w <= 0:
            continue
        # Rounded to six decimals because that is what
        # ``mw.WideProfile.measure`` does to every value it writes into
        # metrics-wide2.json, and the three rows this probe reproduces
        # (G_width_over_cap_height, J_width_over_cap_height, M_width_over_cap_height) were computed
        # from those rounded readings.  Without this the guard below can only
        # be approximate; with it, it is exact.
        out[f"{ch}_ink_width_over_cap_height"] = round(w / profile.cap, 6)
    return out


#: Every capital's row, in alphabetical order -- the landed ones and the
#: three held back alike, because the guard reads both halves.
EVERY_ROW = tuple(f"{ch}_ink_width_over_cap_height" for ch in CAPITALS)


def measure_population() -> Tuple[Dict[str, Dict[str, float]], Dict[str, str]]:
    sweep = PROBE.sweep()
    return sweep.measures, sweep.classes


def analyse(measures: Dict[str, Dict[str, float]],
            classes: Dict[str, str]) -> List[Dict]:
    rows, _pop = PROBE.analyse(measures, keep=EVERY_ROW, mode="landed")
    rank = {m: i for i, m in enumerate(EVERY_ROW)}
    rows = [r for r in rows if r["measure"] in rank]
    rows.sort(key=lambda r: rank[r["measure"]])
    return rows


# --------------------------------------------------------------------------
# clustering -- DESCRIPTION-SPEC decision 12, at the analyser's own tolerance
# --------------------------------------------------------------------------

def cluster(values: Sequence[Tuple[str, float]],
            tol: float = 0.030) -> List[List[Tuple[str, float]]]:
    """Agglomerate a sorted 1-D list into groups no wider than ``tol``.

    The analyser's own same-letter tolerance for a ``frac`` unit is 0.030
    (``analyze_wide.TOL['frac']``), and DESCRIPTION-SPEC decision 12 says
    assignments follow measured ink clusters, so the cut is the analyser's and
    not a chosen one.

    The join rule is the cluster's **diameter**, not the gap to its neighbour:
    a letter joins the open group only while ``max - min`` of the group stays
    within ``tol``.  Single-link (join on the adjacent gap alone) is the wrong
    rule for this question and would give the wrong answer here: the eleven
    letters of ``cap_standard`` have no adjacent gap as large as 0.030 in the
    grotesque class, so single-link chains all eleven into one group and would
    "prove" the class the population contradicts.  Two letters share a
    width only if one number can stand for both, and that is a
    statement about the width of the group.
    """
    items = sorted(values, key=lambda kv: kv[1])
    if not items:
        return []
    groups = [[items[0]]]
    for name, val in items[1:]:
        if val - groups[-1][0][1] <= tol:
            groups[-1].append((name, val))
        else:
            groups.append([(name, val)])
    return groups


def class_means(rows: Sequence[Dict], klass: str) -> Dict[str, float]:
    out = {}
    for r in rows:
        entry = r["classes"].get(klass)
        if entry and entry.get("n"):
            out[r["measure"].split("_")[0]] = entry["mean"]
    return out


def print_clusters(rows: Sequence[Dict], klass: str) -> None:
    means = class_means(rows, klass)
    groups = cluster(list(means.items()))
    print(f"\n{klass} class -- ink-width clusters at the analyser's 0.030:")
    for g in groups:
        letters = " ".join(name for name, _ in g)
        lo, hi = g[0][1], g[-1][1]
        mean = sum(v for _, v in g) / len(g)
        span = "-" if len(g) == 1 else f"{lo:.3f}-{hi:.3f}"
        print(f"  {letters:16s} {span:>13s}  mean {mean:.4f}")


# --------------------------------------------------------------------------
# domains
# --------------------------------------------------------------------------

def _domain_entry(ch: str) -> Dict[str, object]:
    return {
        "axis": "v",
        "cross_subject": False,
        "domain": "ink-width",
        "reference": "cap height",
        "space": "ink",
        "subject": ch,
        "note": (f"{ch}: the ink bounding box's width over the face's cap "
                 f"height (the H glyph's ink top).  The same quantity as the "
                 f"shipped G_width_over_cap_height / J_width_over_cap_height / "
                 f"M_width_over_cap_height rows, spelled the way the later "
                 f"*_ink_width_over_cap_height rows are.  Against the INK box, not "
                 f"the advance: sidebearings are a spacing decision.  This is "
                 # The genome block is spelled `widths:`.  This STRING still
                 # says `proportions:` and is not changed with it: it is
                 # the published `domain` note of eleven rows of the tracked
                 # `refdata/wide/domains.json`, and editing it would either
                 # falsify the artifact or force a re-publication of measured
                 # provenance for a word.  Read `proportions:` here as
                 # `widths:`.
                 f"what a `proportions:` class in a genome sets, so a class "
                 f"whose letters do not share a cluster here is a class the "
                 f"population contradicts"),
    }


DOMAINS: Dict[str, Dict[str, object]] = {
    f"{ch}_ink_width_over_cap_height": _domain_entry(ch) for ch in CAPITALS}


# --------------------------------------------------------------------------
# the reproduction guard
# --------------------------------------------------------------------------

def _aggregates(rows: Sequence[Dict]) -> Dict[str, Dict[str, float]]:
    out: Dict[str, Dict[str, float]] = {}
    for r in rows:
        cell = {"mean": round(float(r["mean"]), 6)}
        for klass in CLASSES:
            entry = r["classes"].get(klass)
            if entry and entry.get("n"):
                cell[klass] = round(float(entry["mean"]), 6)
        out[r["measure"]] = cell
    return out


def _landed_rows() -> Dict[str, Dict]:
    rows = json.load(open(os.path.join(WIDE, "verdicts.json")))
    return {r["measure"]: r for r in rows}


def _check() -> int:
    """Assert this code reproduces what this batch published, twice over."""
    measures, classes = measure_population()
    rows = analyse(measures, classes)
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

    # The total guard: our reading of G, J and M against the rows that already
    # shipped.  Same quantity, same population, so every statistic must agree.
    landed = _landed_rows()
    by_measure = {r["measure"]: r for r in rows}
    for ch, shipped_name in sorted(ALREADY_LANDED.items()):
        shipped = landed.get(shipped_name)
        mine = by_measure.get(f"{ch}_ink_width_over_cap_height")
        if shipped is None or mine is None:
            bad.append(f"{shipped_name}: missing from verdicts.json or run")
            continue
        for key in ("n", "mean", "sd", "min", "max"):
            if shipped[key] != mine[key]:
                bad.append(f"{shipped_name}.{key}: {mine[key]!r} "
                           f"!= shipped {shipped[key]!r}")

    if bad:
        print("REPRODUCTION FAILED:")
        for line in bad:
            print("  " + line)
        return 1
    print(f"reproduction: {sum(len(v) for v in EXPECTED.values())} "
          f"pre-registered aggregates reproduced, and G/J/M agree with the "
          f"rows already in verdicts.json on n, mean, sd, min and max")
    return 0


def _print_expected() -> int:
    """Print the EXPECTED table this code currently measures (development)."""
    measures, classes = measure_population()
    rows = analyse(measures, classes)
    print("EXPECTED = {")
    for measure, cell in _aggregates(rows).items():
        body = ", ".join(f'"{k}": {v!r}' for k, v in cell.items())
        print(f'    "{measure}": {{{body}}},')
    print("}")
    return 0


# --------------------------------------------------------------------------
# the official run
# --------------------------------------------------------------------------

class CapWidth(probe.Probe):
    """Every capital's ink width over cap height."""

    module = "measure_cap_width"
    batch = BATCH
    out = "cap-width.json"
    landed = NEW_ROWS
    keep = "landed"
    order = "landed"
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the cap-width re-clustering (what the population reads "
                  "as one width class, against the nine the genome table "
                  "ships)")
    population_note = (
        "every row is over the 72-face bound text-face population "
        "(measure_wide2.py's population filter), minus any face that does "
        "not draw that capital")

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        """The plainer wide profile: this probe reads ink boxes only."""
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:10s} {len(row):2d} capitals", flush=True)

    def official_run(self, **kw):
        measures, classes = measure_population()
        rows = analyse(measures, classes)
        new = self.stamp(rows)
        held = [r for r in rows if r["measure"] not in NEW_ROWS]

        # THE ROWS IN `_LANDED_2026_09_12` NAME NO FACE.  `analyze_wide`
        # stamps every row with `argmin` / `argmax`, the labels of the two
        # faces at its extremes (as their neutral manifest ids since the
        # face-name sweep; they were the faces' names when these twelve
        # landed, which is why they were stripped then, as
        # `measure_ledger_offsets` strips its own).
        #
        # The other eleven rows keep theirs: stripping them is a migration of
        # its own and not this probe's to take.  Nothing reads either field; a
        # row's own `min` and `max` are the numbers.
        _LANDED_2026_09_12 = frozenset(
            f"{ch}_ink_width_over_cap_height" for ch in "ADEFHIKLNRUV")
        for r in new:
            if r["measure"] in _LANDED_2026_09_12:
                r.pop("argmin", None)
                r.pop("argmax", None)

        print("\nlanded rows:")
        for r in new:
            cells = "  ".join(
                f"{k[:4]} "
                f"{r['classes'].get(k, {}).get('mean', float('nan')):.3f}"
                for k in CLASSES)
            print(f"  {r['verdict']:9s} {r['measure']:26s} n {r['n']:2d}  "
                  f"mean {r['mean']:.4f}  sd {r['sd']:.4f}  "
                  f"[{r['min']:.3f}, {r['max']:.3f}]  {cells}")
        print("held back -- the same quantity already ships under its own "
              "name:")
        for r in held:
            if r["measure"] in NOT_LANDED:
                continue
            print(f"  {r['verdict']:9s} {r['measure']:26s} "
                  f"= {ALREADY_LANDED[r['measure'][0]]}  mean {r['mean']:.4f}")
        print("held back -- measured, published, and owed a skeleton entry "
              "evaluate/ has to write:")
        for r in held:
            if r["measure"] not in NOT_LANDED:
                continue
            cells = "  ".join(
                f"{k[:4]} "
                f"{r['classes'].get(k, {}).get('mean', float('nan')):.3f}"
                for k in CLASSES)
            print(f"  {r['verdict']:9s} {r['measure']:26s} n {r['n']:2d}  "
                  f"mean {r['mean']:.4f}  sd {r['sd']:.4f}  "
                  f"[{r['min']:.3f}, {r['max']:.3f}]  {cells}")

        for klass in CLASSES:
            print_clusters(rows, klass)

        return self.header(
            fonts=measures, classes=classes, rows=new, held_rows=held,
            not_landed=NOT_LANDED,
            clusters={klass: [[name for name, _ in g] for g in
                              cluster(list(class_means(rows, klass).items()))]
                      for klass in CLASSES},
            domains={m: DOMAINS[m] for m in NEW_ROWS})

    check = staticmethod(_check)

    def arguments(self, ap):
        ap.add_argument("--print-expected", action="store_true",
                        help="print the aggregate table this code measures")

    def dispatch(self, args):
        return _print_expected() if args.print_expected else None


PROBE = CapWidth()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
