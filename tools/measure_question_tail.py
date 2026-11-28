#!/usr/bin/env python3
"""The lower-tail path probe: where the question's tail runs below its waist.

Written to the additive probe pattern (``tools/measure_digit_variants.py``,
``tools/measure_probe_batch.py``, ``tools/measure_owner_round.py``): a
pre-registered ``METHOD``, a ``--check`` reproduction guard over the
replication set, rows for ``refdata/wide/verdicts.json`` /
``domains.json``, a ``MANIFEST.md`` entry and a settling analysis.

Why this probe exists
---------------------
A terminal-tangent construct cannot carry the observation ("the very
bottom of the hook tangent to vertical") into
``question_tail_foot_slope_deg``: that row is a least-squares slope over
**5..20 % of the tail's band**, and one authored terminal governs the last
11.8 units where the window starts 17.8 units up.  What closes it is a SECOND
interior waypoint low in the tail, and no other landed row places a point
there.

This module lands the row that places one.  It is the same quantity the two
WAIST rows already state -- the tail's own centre, over the mark's ink width
and over the cap -- read at a PRE-REGISTERED height instead of at the
data-found steepest lean.

The pre-registered height, and why it is not a fitted one
--------------------------------------------------------
``QUESTION_LOWER = 0.25`` of the tail's own band (0 = the foot, 1 = the arch's
aperture).  Two reasons, neither of them derived from what this probe
measures and neither of them our own target:

1. ``question_tail_foot_slope_deg`` is fitted over 5..20 % of the band.  A
   control point has to sit ABOVE the window it governs and as close to it as
   the description's own spacing allows; 0.25 is the first quarter mark clear
   of the fit window, and the region the row needs plumb is the tail's whole
   LOWER QUARTER.
2. It is the midpoint between the foot (0) and the population's own mean waist
   (``question_tail_steepest_v_over_tail``, 0.5530) to within 0.027.  An
   ``s_curve`` carrying two interior waypoints wants one in each half of its
   band, and the description already places the upper one at the waist.

The QUANTITIES, and the domain they are stated in
-------------------------------------------------
Both rows are **centreline**, exactly as the waist pair is, and for the same
reason: a single ink run's CENTRE is not a position of ink, it is the path's
own place, so the ink-to-skeleton bar does not stand between the row and the
placement that cites it.

* ``question_tail_lower_h_over_ink_width`` -- the tail's run centre at 0.25 of the
  band, over the mark's own ink width.  Pairs with
  ``question_tail_waist_h_over_ink_width`` (over the same width) and with
  ``question_stem_foot_h_over_ink_width`` (the same run-centre reading at the
  foot), so the description's three tail h-placements are one family.
* ``question_tail_lower_v_over_cap_height`` -- that point's height over the CAP,
  which is the frame ``question.yaml`` is written in, so the row and the
  placement live in one domain and no arithmetic stands between them.  Pairs
  with ``question_tail_waist_v_over_cap_height``.

The band construction is ``measure_owner_round.tail_path`` -- the *same* code
the four landed question rows are read from.  Re-reading those four rows on
every run of this one is deliberate: the waist, steepest-lean and foot-slope
rows must still reproduce, and the cheapest honest way to say so is to measure
them again here.

Three populations, deliberately distinguished
---------------------------------------------
* the **replication set** -- the subset the population's own selection rule
  chooses, one medoid per style class, addressed by ROLE
  (``tools/replication.py``).  ``--check`` is about this set and nothing else:
  it is the guard against code drift, and it asserts BOTH this module's own
  readings and the four ``measure_owner_round`` published, which is the
  re-verification.
* the **bound population** -- the 72-face wide2 text-face population, which is
  what ``verdicts.json`` states and ``phene-type evidence`` binds.  Every landed
  row is over that population.
* **ours** -- the shipped corpus built ``--renderer grotesque --seed 7``, read
  through the same code as a reference face.  Reported, never landed.

The tail's own lean direction, and why the row exists
-----------------------------------------------------
Two waypoints alone draw the mark with a cusp: `s_curve-inflections` reports
**2** where identity.yaml declares 1, and the outline cracks (a 0.8-unit sliver
at v 0.387 cap).  The placement is not what is wrong -- four points reproduce
the references' own lean profile almost exactly (0.043 / 0.684 / 0.307 in dh
per unit band against a reference face's 0.01 / 0.74 / 0.19).  What is wrong is
the CONSTRUCTOR: ``build_chain`` gives an interior waypoint the Catmull-Rom
tangent
``p[i+1] - p[i-1]``, and that rule cannot represent a local MAXIMUM of lean --
it returns a direction strictly between the two adjacent chords, where a
maximum's own tangent is steeper than both.  The waist IS a lean maximum by the
definition of the row that places it.  With the waist's tangent forced between
its chords, the waist-to-lower piece gets both end tangents on the same side of
its own chord, which is exactly the configuration in which a cubic must
reverse.

``question_tail_steepest_direction_deg`` is that maximum's own direction, and
the language already has the field to spend it in: a ``through:`` waypoint may
carry ``tangent:`` (s.yaml does).  Swept over the built glyph, any waist
tangent at or steeper than -128 degrees gives a monotone path with exactly ONE
inflection; the Catmull-Rom default is -123.92, just past the cliff.

    python tools/measure_question_tail.py --check    # reproduction guard
    python tools/measure_question_tail.py            # -> question-tail.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.
"""
from __future__ import annotations

from typing import Dict, List, Optional
import math

import numpy as np

import probe as probe_base                                     # noqa: E402
import measure_owner_round as owner                            # noqa: E402
from measure_settling import SettlingProfile                   # noqa: E402

ROOT, WIDE, REFDATA = probe_base.ROOT, probe_base.WIDE, probe_base.REFDATA
bound_population = probe_base.bound_population

GENOMES = owner.GENOMES

#: The pre-registered height in the tail's own band the lower control point is
#: read at: 0 is the foot, 1 the arch's aperture.  See the module docstring for
#: the two reasons, neither of them derived from what this probe measures.
QUESTION_LOWER = 0.25

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry comes from SettlingProfile.cg() (always "
        "overlap-simplified).  The BASELINE is the datum for a height stated "
        "over the cap, because a punctuation mark's ink box carries no "
        "baseline; the mark's own ink width is the reference for an h "
        "position, exactly as the waist pair's is."),
    "tail band": (
        "The SAME CODE as the landed question rows "
        "(`measure_owner_round.tail_path`): the mark's PARTS are its maximal "
        "contiguous vertical ink bands and the upper one is the hook and its "
        "tail; the TAIL BAND runs from that band's own bottom up to the lowest "
        "scanline reading two ink runs, which is the arch's aperture.  The "
        "tail's path is the single run's centre at 161 heights across the "
        "band, and `frac` is each height over the band (0 = the foot, 1 = the "
        "aperture)."),
    "lower control point": (
        "`question_tail_lower_h_over_ink_width` is the tail path's own centre at "
        "frac 0.25 -- the sampled height nearest that fraction -- over the "
        "mark's ink width.  `question_tail_lower_v_over_cap_height` is that same "
        "point's height over the cap.  The pair is the WAIST pair's quantity "
        "read at a PRE-REGISTERED height rather than at the data-found "
        "steepest lean: 0.25 is (a) the first quarter mark clear of the 5..20 "
        "% window `question_tail_foot_slope_deg` is fitted over, which is the "
        "region a control point has to govern, and (b) the midpoint between "
        "the foot and the population's mean waist (0.5530) to within 0.027.  "
        "Neither reason is derived from our own reading or our own target."),
    "steepest direction (second pass)": (
        "`question_tail_steepest_direction_deg` is the DIRECTION of the tail's "
        "centre path where its lean is greatest -- the same sliding 10 % "
        "window fit `question_tail_steepest_v_over_tail` locates, reported as "
        "atan2(1, dx/dy) in degrees counter-clockwise from the horizontal, in "
        "the glyph's own font units, and taken MODULO 180 because a tangent is "
        "a line and not a ray.  A tail still leaning right as it rises reads "
        "under 90; one leaning left reads over.  The domain is the "
        "PLACEMENT's: `tangent:` on a waypoint is degrees CCW from horizontal "
        "in the resolved space, so the row and the declaration are one number "
        "with no arithmetic between them -- the same discipline, applied to "
        "a direction)."),
    "re-verification": (
        "`question_tail_foot_slope_deg`, `question_tail_steepest_v_over_tail` "
        "and the two waist rows are re-read on every run of this module, from "
        "`measure_owner_round.probe_question`, and `--check` asserts that "
        "module's own published primary readings.  A probe that adds a row to "
        "a band must show the band's existing rows still say what they said."),
    "domain": (
        "Both rows are CENTRELINE: a single ink "
        "run's centre is the path's own place and not a position of ink, so "
        "no ink-to-skeleton correction stands between the row and a skeleton "
        "placement citing it.  This is the same disposition the waist pair "
        "carries and the same one `question_stem_foot_h_over_ink_width` carries."),
    "ours": (
        "Our own numbers come from `phene-type build --renderer grotesque "
        "--seed 7` per genome, read through the same SettlingProfile code as a "
        "reference face.  Reported (`ours`, `where_we_sit`) and never landed: "
        "a verdict row is a fact about the population."),
}

#: The replication set's readings, pre-registered.  The four
#: ``measure_owner_round`` rows are reproduced from that module's own published
#: table, which is what makes this half the re-verification.
#:
#: The columns are the REPLICATION SET's roles, and which face each role
#: resolves to is the selection rule's answer, recomputed from the population
#: at run time (``tools/replication.py``).  The readings published against
#: named faces are archived in
#: ``refdata/replication-history/measure_question_tail.json``.
EXPECTED: Dict[str, Dict[str, float]] = {
    "grotesque-representative": {
        "question_tail_lower_h_over_ink_width": 0.474,
        "question_tail_lower_v_over_cap_height": 0.4135,
        "question_tail_steepest_direction_deg": 38.8345,
    },
    "humanist-representative": {
        "question_tail_lower_h_over_ink_width": 0.4556,
        "question_tail_lower_v_over_cap_height": 0.4725,
        "question_tail_steepest_direction_deg": 38.6934,
    },
    "geometric-representative": {
        "question_tail_lower_h_over_ink_width": 0.5597,
        "question_tail_lower_v_over_cap_height": 0.3838,
        "question_tail_steepest_direction_deg": 44.683,
    },
    "serif-representative": {
        "question_tail_lower_h_over_ink_width": 0.3655,
        "question_tail_lower_v_over_cap_height": 0.4945,
        "question_tail_steepest_direction_deg": 162.4512,
    },
}

#: Population facts the official run asserts.  `lower_left_of_waist` is the
#: substantive one:
#: on 71 of the 72 faces the lower control point sits LEFT of the waist, which
#: is the population saying in one integer that the tail comes back in as it
#: descends -- the half of the observation a single interior waypoint
#: could not draw.
CENSUS: Dict[str, object] = {
    "question_faces": 72,
    "lower_left_of_waist": 71,
    "lower_h_min": 0.2498,
    "lower_h_max": 0.5937,
    "lower_v_min": 0.2856,
    "lower_v_max": 0.5203,
    "waist_faces": 72,
    # every face's lean maximum, and how many of them lean
    # RIGHT as the tail rises (a direction under 90 degrees).
    "steepest_direction_faces": 72,
    "steepest_direction_leaning_right": 68,
    "steepest_direction_median": 41.7618,
}

#: The rows this tool lands.
LANDED = ("question_tail_lower_h_over_ink_width",
          "question_tail_lower_v_over_cap_height",
          "question_tail_steepest_direction_deg")

DOMAINS: Dict[str, Dict[str, object]] = {
    "question_tail_lower_h_over_ink_width": {
        "axis": "h", "cross_subject": False, "domain": "h-position",
        "reference": "own ink width", "space": "centreline",
        "subject": "question",
        "note": ("the tail's own centre a quarter of the way up its band, over "
                 "the mark's ink width -- the LOWER control point an `s_curve` "
                 "needs if its foot is to run plumb through the 5..20 % window "
                 "`question_tail_foot_slope_deg` is fitted over; the waist "
                 "pair's quantity read at a pre-registered height")},
    "question_tail_steepest_direction_deg": {
        "axis": "none", "cross_subject": False, "domain": "turn-angle",
        "reference": "degrees CCW from horizontal, font units, modulo 180",
        "space": "centreline", "subject": "question",
        "note": ("the DIRECTION of the tail's centre path where its lean is "
                 "greatest -- the tangent at the point "
                 "`question_tail_steepest_v_over_tail` locates.  Stated in the "
                 "domain a waypoint's `tangent:` is written in, so the row and "
                 "the declaration are one number; a lean MAXIMUM's tangent is "
                 "steeper than both its adjacent chords, which is precisely "
                 "what the constructor's Catmull-Rom fall-back cannot say")},
    "question_tail_lower_v_over_cap_height": {
        "axis": "v", "cross_subject": False, "domain": "v-position",
        "reference": "cap height", "space": "centreline",
        "subject": "question",
        "note": ("the height of that lower control point over the cap -- the "
                 "frame question.yaml is written in, so the row and the "
                 "placement are in one domain, exactly as "
                 "`question_tail_waist_v_over_cap_height` beside it is")},
}

#: Every measure this module reports; the four re-verified rows are read but
#: never re-landed (they are bound rows already, and a second name for a
#: measured quantity is duplication).
REVERIFIED = ("question_tail_foot_slope_deg",
              "question_tail_steepest_v_over_tail",
              "question_tail_waist_h_over_ink_width",
              "question_tail_waist_v_over_cap_height")


# --------------------------------------------------------------------------
# the probe
# --------------------------------------------------------------------------

def probe_steepest_direction(g) -> Dict[str, float]:
    """The direction of the tail's own lean maximum.

    The search is `measure_owner_round.probe_question`'s -- the same
    sliding ``QUESTION_WINDOW`` fit over the same band -- and this reports the
    winning window's SLOPE where that one reports its height.
    """
    path = owner.tail_path(g)
    if path is None:
        return {}
    tv, tc, _frac, _span = path
    window = max(3, int(owner.QUESTION_WINDOW * len(tv)))
    best = None
    for index in range(len(tv) - window):
        slope = np.polyfit(tv[index:index + window],
                           tc[index:index + window], 1)[0]
        if best is None or abs(slope) > abs(best):
            best = float(slope)
    if best is None:
        return {}
    return {"question_tail_steepest_direction_deg":
            float(math.degrees(math.atan2(1.0, best)) % 180.0)}


def probe_lower(g, cap: float = 1.0) -> Dict[str, float]:
    """The tail's own centre at the pre-registered height in its band."""
    path = owner.tail_path(g)
    if path is None:
        return {}
    tv, tc, frac, _span = path
    index = min(range(len(frac)), key=lambda i: abs(frac[i] - QUESTION_LOWER))
    x0, _y0, x1, _y1 = g.bounds
    return {"question_tail_lower_h_over_ink_width": float((tc[index] - x0)
                                                      / (x1 - x0)),
            "question_tail_lower_v_over_cap_height": float(tv[index] / cap)}


def measure_face(profile: SettlingProfile) -> Dict[str, float]:
    """This module's two rows plus the four it re-verifies, for one face."""
    glyph = profile.cg("?")
    if glyph is None:
        return {}
    out: Dict[str, float] = {}
    out.update(owner.probe_question(glyph, profile.cap))
    out.update(probe_lower(glyph, profile.cap))
    out.update(probe_steepest_direction(glyph))
    return out


# --------------------------------------------------------------------------
# the reproduction guard
# --------------------------------------------------------------------------

def check() -> int:
    """Assert this code reproduces every number this module published."""
    bad: List[str] = []
    for label, profile in owner.reference_profiles():
        want = dict(EXPECTED.get(label, {}))
        for measure in REVERIFIED:
            published = owner.EXPECTED.get(label, {}).get(measure)
            if published is not None:
                want[measure] = published
        if not want:
            continue
        got = measure_face(profile)
        print(f"  {label}")
        for measure, expect in sorted(want.items()):
            value = got.get(measure)
            value = round(float(value), 4) if isinstance(value, float) else value
            mark = "OK " if value == expect else "BAD"
            if value != expect:
                bad.append(f"{label}/{measure}: {value!r} != {expect!r}")
            tag = ("" if measure in EXPECTED.get(label, {})
                   else "  (measure_owner_round)")
            print(f"    [{mark}] {measure:42s} {value}{tag}")
    if bad:
        print("\nREPRODUCTION FAILED:")
        for line in bad:
            print("  " + line)
        return 1
    print("  reproduction guard: every pre-registered reference value "
          "matched, this module's and measure_owner_round's")
    return 0


# --------------------------------------------------------------------------
# the official run
# --------------------------------------------------------------------------

def censuses(measures: Dict[str, Dict[str, float]]) -> Dict[str, object]:
    """The population facts this module states, computed."""
    def column(name: str) -> List[float]:
        return [float(row[name]) for row in measures.values()
                if isinstance(row.get(name), float) and np.isfinite(row[name])]

    lower_h = column("question_tail_lower_h_over_ink_width")
    lower_v = column("question_tail_lower_v_over_cap_height")
    waist_h = column("question_tail_waist_h_over_ink_width")
    pairs = [(row["question_tail_lower_h_over_ink_width"],
              row["question_tail_waist_h_over_ink_width"])
             for row in measures.values()
             if isinstance(row.get("question_tail_lower_h_over_ink_width"), float)
             and isinstance(row.get("question_tail_waist_h_over_ink_width"), float)]
    direction = column("question_tail_steepest_direction_deg")
    return {
        "question_faces": len(lower_h),
        "lower_left_of_waist": sum(1 for lo, wa in pairs if lo < wa),
        "lower_h_min": round(min(lower_h), 4) if lower_h else None,
        "lower_h_max": round(max(lower_h), 4) if lower_h else None,
        "lower_v_min": round(min(lower_v), 4) if lower_v else None,
        "lower_v_max": round(max(lower_v), 4) if lower_v else None,
        "waist_faces": len(waist_h),
        "steepest_direction_faces": len(direction),
        "steepest_direction_leaning_right": sum(1 for v in direction if v < 90),
        "steepest_direction_median":
            round(float(np.median(direction)), 4) if direction else None,
    }


def where_we_sit(ours: Dict[str, Dict[str, float]],
                 measures: Dict[str, Dict[str, float]]) -> Dict[str, object]:
    """Our own reading against the population's, per measure."""
    out: Dict[str, object] = {}
    for measure in LANDED + REVERIFIED:
        values = np.array([float(row[measure]) for row in measures.values()
                           if isinstance(row.get(measure), float)
                           and np.isfinite(row[measure])])
        if not len(values):
            continue
        entry: Dict[str, object] = {
            "population": {"n": int(len(values)),
                           "mean": round(float(values.mean()), 4),
                           "min": round(float(values.min()), 4),
                           "median": round(float(np.median(values)), 4),
                           "max": round(float(values.max()), 4)}}
        for genome, row in ours.items():
            value = row.get(measure)
            if not isinstance(value, float) or not np.isfinite(value):
                continue
            entry[genome] = {
                "value": round(float(value), 4),
                "percentile": round(float((values < value).mean() * 100), 1),
                "outside_population": bool(value < values.min()
                                           or value > values.max())}
        out[measure] = entry
    return out


class QuestionTail(probe_base.Probe):
    """The question mark's tail."""

    module = "measure_question_tail"
    batch = "question-tail"
    out = "question-tail.json"
    landed = LANDED
    keep = "finite"
    sort_keys = False
    method = METHOD
    domains = DOMAINS
    round_note = ("the question mark's tail: its lower control point and "
                  "the direction of its lean maximum")
    population_note = probe_base.LEDGER_NOTE

    measure_face = staticmethod(measure_face)
    check = staticmethod(check)

    def replication_profiles(self):
        return owner.reference_profiles()

    def official_run(self, our_dir: Optional[str] = None, **kw):
        sweep = self.sweep(banner="measuring the bound population ...",
                           note="  {n} face(s)")

        print("measuring the replication set ...")
        primaries = {label: measure_face(p)
                     for label, p in self.replication_profiles()}

        print("measuring our own builds ...")
        ours = {genome: measure_face(p)
                for genome, p in owner.our_profiles(our_dir)}

        census = censuses(sweep.measures)
        bad = [f"{key}: {census.get(key)!r} != {expect!r}"
               for key, expect in CENSUS.items() if census.get(key) != expect]
        if bad:
            print("\nPRE-REGISTERED CENSUS FAILED:")
            for line in bad:
                print("  " + line)
            raise SystemExit(1)
        print(f"  censuses: {len(CENSUS)} pre-registered facts, all "
              f"reproduced")

        rows = self.stamp(self.analyse(sweep.measures)[0])
        self.report_missing(rows)
        for row in rows:
            print(f"  {row['measure']:40s} {row['verdict']:10s} "
                  f"n={row['n']} mean={row['mean']:.5f} "
                  f"min={row['min']:.5f} max={row['max']:.5f} "
                  f"sd={row['sd']:.5f}")

        return self.header(
            pre_registered={"references": EXPECTED, "census": CENSUS,
                            "lower_frac": QUESTION_LOWER},
            census=census, primaries=primaries, ours=ours,
            where_we_sit=where_we_sit(ours, sweep.measures),
            fonts=sweep.measures, rows=rows,
            domains={m: DOMAINS[m] for m in LANDED},
            not_landed={
                measure: ("re-read on every run of this module and asserted "
                          "by --check; already a bound row of "
                          "`measure_owner_round`, and a second name for a "
                          "measured quantity is duplication")
                for measure in REVERIFIED})

    def arguments(self, ap):
        ap.add_argument("--our-builds", default=None,
                        help="a directory of pre-built <genome>.otf files")

    def run_kwargs(self, args):
        return {"our_dir": args.our_builds}


PROBE = QuestionTail()
probe_base.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
