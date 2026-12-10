#!/usr/bin/env python3
"""Official probe: the maths operators and the two wave marks.

What this probe is for
----------------------
Six more characters of the printable-ASCII set are one or two strokes each:
the plus sign, the equals sign, the two angle brackets, the circumflex and
the tilde.  Four of them -- ``+ = < >`` -- are drawn about ONE horizontal
axis, one shared freedom, measured once by the decision of
2026-09-15; the tilde's wave crosses that same
axis, and the circumflex is not on it at all: it hangs from the cap line.  ``docs/PLAN.md``'s standing rule is that no
character ships with an unmeasured value, so every magnitude those six
descriptions need is measured here, over the same 72-face bound population
every other probe reads, before any of them is written.

What is measured, and why each row exists
-----------------------------------------
* **the maths axis** (``operator_axis_over_cap_height``) -- ONE number per
  face: the MEAN of the ink-box vertical centres of ``+``, ``=``, ``<`` and
  ``>`` over cap height.  It is the row three of these descriptions cite by
  the same unscoped ``dof(math_axis)``, and the row the fourth's two bars are
  placed symmetrically about.  ``operator_axis_spread_over_cap_height`` is
  those same four centres' full range, and it is the EVIDENCE for the claim
  that one axis exists at all: a population that drew the marks at four
  different heights would read a wide spread here and the shared freedom
  would be the wrong description.  Nothing consumes the spread row; it is
  published as the reason.
* **the plus sign**: how wide it is
  (``plus_ink_width_over_cap_height``), where its upright starts and stops
  (``plus_top_``/``plus_foot_over_cap_height``), and whether its arms and
  its upright are the same length (``plus_arm_over_stem_span``, the ink
  box's width over its height -- 1.0 is a square plus).  The crossbar needs
  no height row of its own: it is on the maths axis, which is what the
  shared freedom says.
* **the equals sign**: how wide it is and how far apart its two bars are,
  centre to centre (``equal_bar_gap_over_cap_height``).  The two bars'
  heights are then the axis and the gap, which is one measured fact each
  and no third.
* **the angle brackets**: how wide the less-than sign is and how far its
  arms reach above and below the axis (``less_arm_reach_over_cap_height``,
  half its ink height).  Its ANGLE is not measured: it is what its width
  and its reach leave it, and measuring it separately would be a second
  statement of one fact.  The greater-than sign is the less-than sign
  mirrored, and ``greater_over_less_mirror_defect`` is the population's own
  answer to the claim that ``construction: mirror-h`` makes, measured
  exactly as ``backslash_over_slash_mirror_defect`` is.
* **the circumflex**: how wide it is, and its apex and foot heights
  (``asciicircum_apex_``/``asciicircum_foot_over_cap_height``).  It is NOT
  on the maths axis and cites none of its rows.
* **the tilde**: how wide it is, and its own centreline sampled at the five
  places the description states -- its two ends
  (``asciitilde_end_v_``, ``asciitilde_tip_v_over_cap_height``), its crest
  and its trough (``asciitilde_crest_h_``/``_v_``,
  ``asciitilde_trough_h_``/``_v_``) and its middle
  (``asciitilde_centre_v_over_cap_height``).  The middle reading is the
  evidence, not a placement: it says where the population's wave crosses
  its middle, which is half-way between its crest and its trough rather than
  on the shared maths axis, and the description draws the run from crest to
  trough as one span whose inflection falls there.

Pre-registration
----------------
``METHOD`` is the pre-registration document, written before the official
run; ``DOMAINS`` types every landed row and ``EXPECTED`` is the
reproduction guard's table over the replication set (one medoid per style
class, addressed by ROLE and never by face name).

    python tools/measure_operators.py --check   # reproduction guard
    python tools/measure_operators.py           # -> operators.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.
"""
from __future__ import annotations

from typing import Dict, Optional, Tuple

import probe                                          # noqa: E402
import measure_wide as mw                             # noqa: E402
from measure_punctuation import defect                 # noqa: E402

ROOT, WIDE, REFDATA = probe.ROOT, probe.WIDE, probe.REFDATA

#: the characters measured here.
CH: Dict[str, str] = {
    "plus": "+", "equal": "=", "less": "<", "greater": ">",
    "asciicircum": "^", "asciitilde": "~",
}

#: the four marks the maths axis is the mean of.  The tilde is not one of
#: them -- its own ink box is the wave's envelope and not its axis, and two
#: faces in three draw its ends past its crest -- and the circumflex is not
#: on the axis at all.
ON_THE_AXIS: Tuple[str, ...] = ("plus", "equal", "less", "greater")

#: the stretch of the tilde's own ink width its crest and trough are looked
#: for in.  The terminals are excluded: 44 of the 72 faces draw the wave's
#: ends higher than its crest and lower than its trough, so an unrestricted
#: search reports a TERMINAL as the crest on two faces in three.
WAVE_INTERIOR = (0.12, 0.88)

#: how many places across that stretch are sampled.
WAVE_STEPS = 101

#: how far in from the tilde's own ink edges its two end heights are read, as
#: a fraction of its ink width.  Far enough in to clear each terminal's own
#: cut, near enough to be the end rather than the rise.
END_INSET, TIP_INSET = 0.05, 0.95

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry is measure_wide.WideProfile's: the ink bounding "
        "box comes from the ORIGINAL outline (a BoundsPen on the uncleaned "
        "glyph) and the scanlines run from the same cached geometry every "
        "other probe reads.  Every quantity is a within-font ratio -- a "
        "length over the face's own cap height, or a ratio of two of this "
        "module's own lengths.  Vertical positions are font-unit heights "
        "above the BASELINE, not fractions of the glyph's own ink box: these "
        "marks' own ink boxes carry no baseline, and the baseline is the "
        "datum each of them is placed against.  A face that does not draw a "
        "character, or draws it with an empty outline, is absent from that "
        "row's n."),
    "the maths axis": (
        "`operator_axis_over_cap_height` is the MEAN of the ink-box vertical "
        "centres -- (top + bottom) / 2 -- of `+`, `=`, `<` and `>`, over cap "
        "height (the H glyph's ink top).  PRE-REGISTERED as the mean of the "
        "four and not as the plus sign's own centre: the axis is a property "
        "of the SET, and a face that does not draw all four lands no reading "
        "at all rather than a mean over a subset.  The TILDE is deliberately "
        "not one of the four: its ink box is the envelope of a wave and not "
        "the wave's own axis, so including it would measure the amplitude "
        "into the axis.  Whether the tilde nevertheless sits on the axis is "
        "a question this probe answers separately and does not assume -- "
        "`asciitilde_centre_v_over_cap_height` is that answer.  "
        "`operator_axis_spread_over_cap_height` is max minus min of those "
        "same four centres over cap height -- zero where a face draws the "
        "four on one line."),
    "boxes": (
        "`<mark>_ink_width_over_cap_height` is the ink box's width over cap "
        "height.  `<mark>_top_over_cap_height`, `_foot_`, `_apex_` are the "
        "ink box's top and bottom over cap height; signed, so a foot below "
        "the baseline is negative.  `plus_arm_over_stem_span` is the plus "
        "sign's ink width over its ink height: 1.0 is a plus whose arms and "
        "upright are the same length, above 1.0 a plus that is wider than it "
        "is tall.  `less_arm_reach_over_cap_height` is HALF the less-than "
        "sign's ink height over cap height -- how far one arm reaches from "
        "the axis, which is what the description places."),
    "the equals sign's gap": (
        "a vertical scanline at the h centre of the `=` ink box; a cut that "
        "reads exactly two ink runs gives the two bars, and "
        "`equal_bar_gap_over_cap_height` is the distance between those two "
        "runs' MIDPOINTS -- centre to centre, because a centreline is what "
        "the description places -- over cap height.  A face whose equals "
        "sign is cut into any other number of runs at its own centre lands "
        "no reading."),
    "the tilde's wave": (
        "the tilde is read on its CENTRELINE, not on its ink box: at a "
        "vertical scanline the glyph is cut into runs and a cut that reads "
        "exactly one run gives that run's midpoint, which is the wave's own "
        "height there.  `asciitilde_end_v_` and `asciitilde_tip_v_over_cap_"
        "height` are those midpoints 5% and 95% of the ink width in from the "
        "left ink edge -- the two ends -- and "
        "`asciitilde_centre_v_over_cap_height` is the midpoint at the ink "
        "box's own h centre.  The crest and the trough are the HIGHEST and "
        "LOWEST of 101 such midpoints taken across the INTERIOR of the mark, "
        "0.12 to 0.88 of its ink width, and `asciitilde_crest_h_` / "
        "`asciitilde_trough_h_over_ink_width` are where they fall, over the "
        "ink width.  THE INTERIOR RESTRICTION IS THE METHOD'S ONE JUDGEMENT "
        "and it is pre-registered with the reading that forced it: an "
        "unrestricted search reports a TERMINAL as the crest on 44 of the 72 "
        "faces, because two faces in three flare the wave's ends past its "
        "own turns, and a population mean over the two readings would "
        "describe no face at all (the crest reads 0.24-0.31 on 28 faces and "
        "0.94-1.00 on 44).  Inside 0.12-0.88 every one of the 72 reads a "
        "crest at 0.24-0.30 and a trough at 0.70-0.76: one shape, measured "
        "the same way everywhere.  A cut that reads other than one run at a "
        "station lands that station's reading only."),
    "the mirror": (
        "`greater_over_less_mirror_defect` is 1 - IoU of the two glyphs "
        "rasterised into one frame at 192x192 over the union of their ink "
        "boxes plus a 6% margin, x relative to each mark's own ink-box "
        "centre and y absolute from the baseline, with an x flip applied to "
        "the less-than sign first -- measure_punctuation.py's own `defect`, "
        "at the same alignment and with the same transform its "
        "`parenright_over_parenleft_mirror_defect` and "
        "`backslash_over_slash_mirror_defect` use, so the three numbers are "
        "the same quantity about three different pairs."),
    "refusal": (
        "PRE-REGISTERED: a row whose reading the population does not settle "
        "-- fewer than the analyser's minimum n, or a verdict the kind its "
        "consumer needs cannot take -- holds its character back.  The "
        "character is not shipped on a value nothing measured.  The maths "
        "axis is the one row whose refusal holds back FIVE characters, "
        "which is what sharing a freedom means."),
    "verdicts": (
        "tools/analyze_wide.py::analyse, run unmodified at the probe base's "
        "defaults: grain 'class', the tolerance ladder by domain."),
}

#: the rows this probe lands, in the order it reports them.
LANDED: Tuple[str, ...] = (
    "operator_axis_over_cap_height",
    "operator_axis_spread_over_cap_height",
    "plus_ink_width_over_cap_height",
    "plus_top_over_cap_height",
    "plus_foot_over_cap_height",
    "plus_arm_over_stem_span",
    "equal_ink_width_over_cap_height",
    "equal_bar_gap_over_cap_height",
    "less_ink_width_over_cap_height",
    "less_arm_reach_over_cap_height",
    "greater_over_less_mirror_defect",
    "asciicircum_ink_width_over_cap_height",
    "asciicircum_apex_over_cap_height",
    "asciicircum_foot_over_cap_height",
    "asciitilde_ink_width_over_cap_height",
    "asciitilde_crest_h_over_ink_width",
    "asciitilde_crest_v_over_cap_height",
    "asciitilde_trough_h_over_ink_width",
    "asciitilde_trough_v_over_cap_height",
    "asciitilde_end_v_over_cap_height",
    "asciitilde_tip_v_over_cap_height",
    "asciitilde_centre_v_over_cap_height",
)

#: `(domain, space, axis, reference, note)` per landed row.  Written out
#: rather than inferred: the sidecar must state what the probe actually
#: divided by.
_TYPING: Dict[str, Tuple[str, str, str, str, str]] = {
    "operator_axis_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the maths axis: the mean of the ink-box centres of + = < >"),
    "operator_axis_spread_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the full range of those same four centres -- the evidence that the "
        "four marks are drawn about ONE axis"),
    "plus_ink_width_over_cap_height": (
        "ink-width", "ink", "h", "cap height", "the plus sign's ink width"),
    "plus_top_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the plus sign's ink top: where its upright stops"),
    "plus_foot_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the plus sign's ink bottom: where its upright starts"),
    "plus_arm_over_stem_span": (
        "ratio", "ink", "none", "its own ink height",
        "the plus sign's ink width over its ink height: 1.0 is a plus whose "
        "arms and upright are equal"),
    "equal_ink_width_over_cap_height": (
        "ink-width", "ink", "h", "cap height", "the equals sign's ink width"),
    "equal_bar_gap_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the equals sign's two bars, centre to centre"),
    "less_ink_width_over_cap_height": (
        "ink-width", "ink", "h", "cap height",
        "the less-than sign's ink width"),
    "less_arm_reach_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "how far one of the less-than sign's arms reaches from the axis: "
        "half its ink height"),
    "greater_over_less_mirror_defect": (
        "area-defect", "ink", "none", "none (a bounded residual)",
        "1 - IoU of the greater-than sign and the less-than sign flipped in "
        "x: the population's own answer to what a `construction: mirror-h` "
        "claims"),
    "asciicircum_ink_width_over_cap_height": (
        "ink-width", "ink", "h", "cap height", "the circumflex's ink width"),
    "asciicircum_apex_over_cap_height": (
        "v-position", "ink", "v", "cap height", "the circumflex's apex"),
    "asciicircum_foot_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the circumflex's two feet"),
    "asciitilde_ink_width_over_cap_height": (
        "ink-width", "ink", "h", "cap height", "the tilde's ink width"),
    "asciitilde_crest_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "where along its own width the tilde's crest sits"),
    "asciitilde_crest_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the tilde's crest, on the centreline"),
    "asciitilde_trough_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "where along its own width the tilde's trough sits"),
    "asciitilde_trough_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the tilde's trough, on the centreline"),
    "asciitilde_end_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the height the tilde's left end starts at, on the centreline"),
    "asciitilde_tip_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the height the tilde's right end stops at, on the centreline"),
    "asciitilde_centre_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the tilde's own centreline where it crosses the middle of its "
        "width: the reading that says whether the wave crosses the maths "
        "axis, which nothing consumes and everything rests on"),
}

#: The two axis rows are about the SET, so they name every glyph they
#: measure or serve: the four marks the axis is the mean of, and the tilde,
#: whose wave crosses it and whose description cites the same freedom.  A
#: single-glyph row's subject is its own prefix, as everywhere else.
_SUBJECTS: Dict[str, Tuple[str, ...]] = {
    "operator_axis_over_cap_height": ("plus", "equal", "less", "greater",
                                      "asciitilde"),
    "operator_axis_spread_over_cap_height": ("plus", "equal", "less",
                                             "greater", "asciitilde"),
}

DOMAINS: Dict[str, Dict[str, object]] = {
    name: {
        "axis": axis,
        "cross_subject": "_over_less" in name or name in _SUBJECTS,
        "domain": domain,
        "note": note,
        "reference": reference,
        "space": space,
        "subject": list(_SUBJECTS[name]) if name in _SUBJECTS
        else name.split("_", 1)[0],
    }
    for name, (domain, space, axis, reference, note) in _TYPING.items()
}

#: the reproduction guard's table: this module's own `measure_face` over the
#: replication set, addressed by ROLE.  Filled from the first run of this
#: code over that set; it can only change if this code changes, or if the
#: population's own selection rule answers differently.
EXPECTED: Dict[str, Dict[str, float]] = {
    'operator_axis_over_cap_height': {
        'geometric-representative': 0.368202,
        'grotesque-representative': 0.391275,
        'humanist-representative': 0.469121,
        'serif-representative': 0.491045},
    'operator_axis_spread_over_cap_height': {
        'geometric-representative': 0.024924,
        'grotesque-representative': 0.0,
        'humanist-representative': 0.002791,
        'serif-representative': 0.00597},
    'plus_ink_width_over_cap_height': {
        'geometric-representative': 0.679758,
        'grotesque-representative': 0.647651,
        'humanist-representative': 0.669225,
        'serif-representative': 0.70597},
    'plus_top_over_cap_height': {
        'geometric-representative': 0.71148,
        'grotesque-representative': 0.715436,
        'humanist-representative': 0.813678,
        'serif-representative': 0.862687},
    'plus_foot_over_cap_height': {
        'geometric-representative': 0.0,
        'grotesque-representative': 0.067114,
        'humanist-representative': 0.121424,
        'serif-representative': 0.114925},
    'plus_arm_over_stem_span': {
        'geometric-representative': 0.955414,
        'grotesque-representative': 0.998965,
        'humanist-representative': 0.966734,
        'serif-representative': 0.944112},
    'equal_ink_width_over_cap_height': {
        'geometric-representative': 0.65861,
        'grotesque-representative': 0.606711,
        'humanist-representative': 0.60014,
        'serif-representative': 0.70597},
    'equal_bar_gap_over_cap_height': {
        'geometric-representative': 0.299094,
        'grotesque-representative': 0.291275,
        'humanist-representative': 0.233775,
        'serif-representative': 0.298507},
    'less_ink_width_over_cap_height': {
        'geometric-representative': 0.726586,
        'grotesque-representative': 0.633557,
        'humanist-representative': 0.539428,
        'serif-representative': 0.619403},
    'less_arm_reach_over_cap_height': {
        'geometric-representative': 0.36858,
        'grotesque-representative': 0.361745,
        'humanist-representative': 0.306001,
        'serif-representative': 0.36791},
    'greater_over_less_mirror_defect': {
        'geometric-representative': 0.0,
        'grotesque-representative': 0.001082,
        'humanist-representative': 0.0,
        'serif-representative': 0.083632},
    'asciicircum_ink_width_over_cap_height': {
        'geometric-representative': 0.542296,
        'grotesque-representative': 0.537584,
        'humanist-representative': 0.625262,
        'serif-representative': 0.567164},
    'asciicircum_apex_over_cap_height': {
        'geometric-representative': 1.009063,
        'grotesque-representative': 0.968456,
        'humanist-representative': 1.0,
        'serif-representative': 0.732836},
    'asciicircum_foot_over_cap_height': {
        'geometric-representative': 0.536254,
        'grotesque-representative': 0.546309,
        'humanist-representative': 0.485694,
        'serif-representative': 0.292537},
    'asciitilde_ink_width_over_cap_height': {
        'geometric-representative': 0.649547,
        'grotesque-representative': 0.684015,
        'humanist-representative': 0.646197,
        'serif-representative': 0.652239},
    'asciitilde_crest_h_over_ink_width': {
        'geometric-representative': 0.2492,
        'grotesque-representative': 0.2872,
        'humanist-representative': 0.3024,
        'serif-representative': 0.2796},
    'asciitilde_crest_v_over_cap_height': {
        'geometric-representative': 0.47955,
        'grotesque-representative': 0.468432,
        'humanist-representative': 0.449015,
        'serif-representative': 0.590182},
    'asciitilde_trough_h_over_ink_width': {
        'geometric-representative': 0.7508,
        'grotesque-representative': 0.7128,
        'humanist-representative': 0.6976,
        'serif-representative': 0.728},
    'asciitilde_trough_v_over_cap_height': {
        'geometric-representative': 0.388254,
        'grotesque-representative': 0.323178,
        'humanist-representative': 0.376176,
        'serif-representative': 0.439675},
    'asciitilde_end_v_over_cap_height': {
        'geometric-representative': 0.384384,
        'grotesque-representative': 0.367788,
        'humanist-representative': 0.353166,
        'serif-representative': 0.476237},
    'asciitilde_tip_v_over_cap_height': {
        'geometric-representative': 0.485199,
        'grotesque-representative': 0.424139,
        'humanist-representative': 0.471677,
        'serif-representative': 0.552254},
    'asciitilde_centre_v_over_cap_height': {
        'geometric-representative': 0.434047,
        'grotesque-representative': 0.395802,
        'humanist-representative': 0.412424,
        'serif-representative': 0.51529},
}


# --------------------------------------------------------------------------
# geometry
# --------------------------------------------------------------------------

def centre(box) -> float:
    """The ink box's own h centre -- `defect`'s position alignment."""
    return (box[0] + box[2]) / 2.0


def _box(profile, ch: str):
    gg = profile.g(ch)
    if gg is None or gg.bounds is None:
        return None, None
    x0, y0, x1, y1 = gg.bounds
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return None, None
    return gg, (x0, y0, x1, y1)


def _centreline(gg, box, frac: float) -> Optional[float]:
    """The single ink run's midpoint on a vertical cut at *frac* of the width."""
    x0, _y0, x1, _y1 = box
    runs = gg.v_runs(x0 + (x1 - x0) * frac)
    if len(runs) != 1:
        return None
    return (runs[0][0] + runs[0][1]) / 2.0


def _turn(gg, box, *, high: bool):
    """The wave's crest (``high``) or trough over the mark's interior.

    ``(h over the ink width, the centreline height)``, or ``(None, None)``.
    """
    low, top = WAVE_INTERIOR
    best: Optional[float] = None
    at: list = []
    for step in range(WAVE_STEPS):
        frac = low + (top - low) * step / (WAVE_STEPS - 1)
        value = _centreline(gg, box, frac)
        if value is None:
            continue
        if best is None or (value > best if high else value < best):
            best, at = value, [frac]
        elif value == best:
            at.append(frac)
    if best is None:
        return None, None
    return sum(at) / len(at), best


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    cap = profile.cap
    if not cap:
        return out

    boxes = {}
    for key, ch in CH.items():
        gg, box = _box(profile, ch)
        if box is not None:
            boxes[key] = (gg, box)

    # -- the shared axis: the mean of four ink-box centres ------------------
    if all(key in boxes for key in ON_THE_AXIS):
        centres = [(boxes[key][1][1] + boxes[key][1][3]) / 2.0
                   for key in ON_THE_AXIS]
        out["operator_axis_over_cap_height"] = round(
            sum(centres) / len(centres) / cap, 6)
        out["operator_axis_spread_over_cap_height"] = round(
            (max(centres) - min(centres)) / cap, 6)

    # -- the ink widths ----------------------------------------------------
    for key in ("plus", "equal", "less", "asciicircum", "asciitilde"):
        if key in boxes:
            _gg, box = boxes[key]
            out[f"{key}_ink_width_over_cap_height"] = round(
                (box[2] - box[0]) / cap, 6)

    # -- the plus sign -----------------------------------------------------
    if "plus" in boxes:
        _gg, box = boxes["plus"]
        out["plus_top_over_cap_height"] = round(box[3] / cap, 6)
        out["plus_foot_over_cap_height"] = round(box[1] / cap, 6)
        out["plus_arm_over_stem_span"] = round(
            (box[2] - box[0]) / (box[3] - box[1]), 6)

    # -- the equals sign's two bars ----------------------------------------
    if "equal" in boxes:
        gg, box = boxes["equal"]
        runs = gg.v_runs((box[0] + box[2]) / 2.0)
        if len(runs) == 2:
            lower = (runs[0][0] + runs[0][1]) / 2.0
            upper = (runs[1][0] + runs[1][1]) / 2.0
            out["equal_bar_gap_over_cap_height"] = round(
                (upper - lower) / cap, 6)

    # -- the angle brackets ------------------------------------------------
    if "less" in boxes:
        _gg, box = boxes["less"]
        out["less_arm_reach_over_cap_height"] = round(
            (box[3] - box[1]) / 2.0 / cap, 6)
    if "less" in boxes and "greater" in boxes:
        gl, bl = boxes["less"]
        gr, br = boxes["greater"]
        out["greater_over_less_mirror_defect"] = defect(
            gr, (br, centre(br)), gl, (bl, centre(bl)),
            "position", transform="mirror")

    # -- the circumflex ----------------------------------------------------
    if "asciicircum" in boxes:
        _gg, box = boxes["asciicircum"]
        out["asciicircum_apex_over_cap_height"] = round(box[3] / cap, 6)
        out["asciicircum_foot_over_cap_height"] = round(box[1] / cap, 6)

    # -- the tilde, on its own centreline ----------------------------------
    if "asciitilde" in boxes:
        gg, box = boxes["asciitilde"]
        for name, frac in (("end", END_INSET), ("tip", TIP_INSET),
                           ("centre", 0.5)):
            value = _centreline(gg, box, frac)
            if value is not None:
                out[f"asciitilde_{name}_v_over_cap_height"] = round(
                    value / cap, 6)
        for name, high in (("crest", True), ("trough", False)):
            where, value = _turn(gg, box, high=high)
            if where is not None:
                out[f"asciitilde_{name}_h_over_ink_width"] = round(where, 6)
                out[f"asciitilde_{name}_v_over_cap_height"] = round(
                    value / cap, 6)

    return {k: v for k, v in out.items() if v == v}


# --------------------------------------------------------------------------
# the probe
# --------------------------------------------------------------------------

class Operators(probe.Probe):
    """The maths operators and the two wave marks."""

    module = "measure_operators"
    batch = "operators"
    out = "operators.json"
    landed = LANDED
    order = "landed"
    #: `argmin` / `argmax` are the LABELS of the faces at a row's extremes,
    #: and no landed row may carry a face name (`tests/test_face_names.py`;
    #: a kept pair writes neutral ids).  Nothing reads them: a row's own
    #: `min` and `max` are the numbers.
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the six operator and wave characters of the printable-"
                  "ASCII set: the one axis five of them are drawn about, "
                  "where each sits in the frame, and how wide each is")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        """The plainer wide profile: this probe reads boxes and scanlines."""
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:10s} {len(row):2d} readings", flush=True)


PROBE = Operators()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
