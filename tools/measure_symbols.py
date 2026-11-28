#!/usr/bin/env python3
"""Official probe: the straight marks and the single-line symbols.

What this probe is for
----------------------
Six characters of the printable-ASCII set are one stroke each, or two: the
straight double quote and the grave (two straight marks built from the
apostrophe's device), the low line, the vertical bar, the solidus and its
mirror.  None of them has a measured row in the bound artifact, and
``docs/PLAN.md``'s standing rule is that no character ships with an
unmeasured value -- so every magnitude those six descriptions need is
measured here, over the same 72-face bound population every other probe
reads, before any of them is written.

What is measured, and why each row exists
-----------------------------------------
Each row below is the quantity ONE placement in ONE description needs, with
the one exception the bar's width entry names.

* the straight double quote's own extent (``quotedbl_top_``/``_foot_over_cap_height``)
  -- the double is the apostrophe's mark twice, and its two marks' heights are
  its own fact rather than the single's.  The double's WIDTH and the white
  between its marks are ``measure_punctuation.py``'s rows, already landed.
* the grave: its box (``grave_top_``/``_foot_over_cap_height``,
  ``grave_width_over_lc_stem``) and its LEAN, as the ink centre near each end
  of the mark across the mark's own ink width
  (``grave_axis_top_h_``/``grave_axis_foot_h_over_ink_width``).  The lean is
  the whole of what makes the grave a different mark from the apostrophe,
  which is drawn upright, so it is the one thing that may not be inherited.
* the low line: how long it is (``underscore_ink_width_over_em``) and how far
  under the baseline its centreline runs
  (``underscore_centre_over_cap_height``).
* the bar and the solidus: how wide each is, and where each starts and stops
  against the cap frame (``*_top_``/``*_foot_over_cap_height``).  The
  solidus's ANGLE is not measured: it is what its width and its reach leave
  it, and measuring it separately would be a second statement of one fact.
  ``bar_ink_width_over_lc_stem`` is the one row here no description reads:
  it lands at 0.824, a bar THINNER than a lowercase stem, and this family
  has no dial that thins one stroke below its role's weight -- so `bar`'s
  body is `like(l)`, the body a single upright stem already has, and the row
  is published as the reason rather than consumed as the number.
* the reverse solidus against the solidus
  (``backslash_over_slash_mirror_defect``) -- the population's own answer to
  the claim a ``construction: mirror-h`` makes, measured exactly as
  ``parenright_over_parenleft_mirror_defect`` is.

Pre-registration
----------------
``METHOD`` is the pre-registration document, written before the official run;
``DOMAINS`` types every landed row and ``EXPECTED`` is the reproduction
guard's table over the replication set (one medoid per style class, addressed
by ROLE and never by face name).

    python tools/measure_symbols.py --check     # reproduction guard
    python tools/measure_symbols.py             # -> symbols.json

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
    "quotedbl": '"', "grave": "`", "underscore": "_",
    "bar": "|", "slash": "/", "backslash": "\\",
}

#: where along a mark's own ink height the lean is read.  Clear of both
#: terminals' own cuts, and symmetric about the middle so that the two
#: readings are one straight line's two ends.
LEAN_LOW, LEAN_HIGH = 0.10, 0.90

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry is measure_wide.WideProfile's: the ink bounding "
        "box comes from the ORIGINAL outline (a BoundsPen on the uncleaned "
        "glyph) and the scanline runs from the same cached geometry every "
        "other probe reads.  Every quantity is a within-font ratio -- a "
        "length over the face's own cap height, x-height, lowercase stem "
        "width or em, or a ratio of two of this module's own lengths.  "
        "Vertical positions are font-unit heights above the BASELINE, not "
        "fractions of the glyph's own ink box: these marks' own ink boxes "
        "carry no baseline, and the baseline is the datum each of them is "
        "placed against.  A face that does not draw a character, or draws it "
        "with an empty outline, is absent from that row's n."),
    "boxes": (
        "`<mark>_top_over_cap_height` and `_foot_over_cap_height` are the ink "
        "box's top and bottom over the face's cap height (the H glyph's ink "
        "top).  Signed: a foot below the baseline is negative.  "
        "`<mark>_width_over_lc_stem` and `<mark>_ink_width_over_cap_height` "
        "are the ink box's width over the lowercase stem width and over cap "
        "height respectively; `underscore_ink_width_over_em` is over the em, "
        "which is what the dashes' own width rows use."),
    "the low line's centreline": (
        "`underscore_centre_over_cap_height` is the MIDPOINT of the ink "
        "box's top and bottom over cap height -- a centreline height, because "
        "that is what the description places, and negative because the low "
        "line runs under the baseline."),
    "the grave's lean": (
        "at 10% and at 90% of the mark's own ink height the glyph is cut by a "
        "horizontal scanline; a cut that reads exactly one ink run gives that "
        "run's midpoint, and `grave_axis_foot_h_over_ink_width` / "
        "`grave_axis_top_h_over_ink_width` are those midpoints measured in "
        "from the ink box's left edge, over the ink box's width.  Both are "
        "in [0, 1] by construction.  TOP MINUS FOOT IS THE LEAN and its SIGN "
        "is the direction: an upright mark reads the same number twice.  A "
        "face whose grave is cut into more than one run at either height "
        "lands neither reading."),
    "the mirror": (
        "`backslash_over_slash_mirror_defect` is 1 - IoU of the two glyphs "
        "rasterised into one frame at 192x192 over the union of their ink "
        "boxes plus a 6% margin, x relative to each mark's own ink-box "
        "centre and y absolute from the baseline, with an x flip applied to "
        "the solidus first -- measure_punctuation.py's own `defect`, at the "
        "same alignment and with the same transform its "
        "`parenright_over_parenleft_mirror_defect` uses, so the two numbers "
        "are the same quantity about two different pairs."),
    "refusal": (
        "PRE-REGISTERED: a row whose reading the population does not settle "
        "-- fewer than the analyser's minimum n, or a verdict the kind its "
        "consumer needs cannot take -- holds its character back.  The "
        "character is not shipped on a value nothing measured."),
    "verdicts": (
        "tools/analyze_wide.py::analyse, run unmodified at the probe base's "
        "defaults: grain 'class', the tolerance ladder by domain."),
}

#: the rows this probe lands, in the order it reports them.
LANDED: Tuple[str, ...] = (
    "quotedbl_top_over_cap_height",
    "quotedbl_foot_over_cap_height",
    "grave_top_over_cap_height",
    "grave_foot_over_cap_height",
    "grave_width_over_lc_stem",
    "grave_axis_top_h_over_ink_width",
    "grave_axis_foot_h_over_ink_width",
    "underscore_ink_width_over_em",
    "underscore_centre_over_cap_height",
    "bar_ink_width_over_lc_stem",
    "bar_top_over_cap_height",
    "bar_foot_over_cap_height",
    "slash_ink_width_over_cap_height",
    "slash_top_over_cap_height",
    "slash_foot_over_cap_height",
    "backslash_over_slash_mirror_defect",
)

#: `(domain, space, axis, reference, note)` per landed row.  Written out
#: rather than inferred: the sidecar must state what the probe actually
#: divided by.
_TYPING: Dict[str, Tuple[str, str, str, str, str]] = {
    "quotedbl_top_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the straight double quote's ink top"),
    "quotedbl_foot_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the straight double quote's ink bottom"),
    "grave_top_over_cap_height": (
        "v-position", "ink", "v", "cap height", "the grave's ink top"),
    "grave_foot_over_cap_height": (
        "v-position", "ink", "v", "cap height", "the grave's ink bottom"),
    "grave_width_over_lc_stem": (
        "ink-width", "ink", "h", "lowercase stem width",
        "the grave's ink width, in lowercase stems"),
    "grave_axis_top_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the ink centre near the TOP of the grave's mark, across the mark's "
        "own ink width: with the foot reading, the lean"),
    "grave_axis_foot_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the ink centre near the FOOT of the grave's mark, across the mark's "
        "own ink width"),
    "underscore_ink_width_over_em": (
        "ink-width", "ink", "h", "em", "the low line's ink length"),
    "underscore_centre_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the low line's centreline height, negative below the baseline"),
    "bar_ink_width_over_lc_stem": (
        "ink-width", "ink", "h", "lowercase stem width",
        "the bar's ink width, in lowercase stems"),
    "bar_top_over_cap_height": (
        "v-position", "ink", "v", "cap height", "the bar's ink top"),
    "bar_foot_over_cap_height": (
        "v-position", "ink", "v", "cap height", "the bar's ink bottom"),
    "slash_ink_width_over_cap_height": (
        "ink-width", "ink", "h", "cap height", "the solidus's ink width"),
    "slash_top_over_cap_height": (
        "v-position", "ink", "v", "cap height", "the solidus's ink top"),
    "slash_foot_over_cap_height": (
        "v-position", "ink", "v", "cap height", "the solidus's ink bottom"),
    "backslash_over_slash_mirror_defect": (
        "area-defect", "ink", "none", "none (a bounded residual)",
        "1 - IoU of the reverse solidus and the solidus flipped in x: the "
        "population's own answer to what a `construction: mirror-h` claims"),
}

DOMAINS: Dict[str, Dict[str, object]] = {
    name: {
        "axis": axis,
        "cross_subject": "_over_slash" in name,
        "domain": domain,
        "note": note,
        "reference": reference,
        "space": space,
        "subject": name.split("_", 1)[0],
    }
    for name, (domain, space, axis, reference, note) in _TYPING.items()
}

#: the reproduction guard's table: this module's own `measure_face` over the
#: replication set, addressed by ROLE.  Filled from the first run of this
#: code over that set; it can only change if this code changes, or if the
#: population's own selection rule answers differently.
EXPECTED: Dict[str, Dict[str, float]] = {
    "quotedbl_top_over_cap_height": {
        "geometric-representative": 1.0,
        "grotesque-representative": 1.0,
        "humanist-representative": 1.0,
        "serif-representative": 1.1045},
    "quotedbl_foot_over_cap_height": {
        "geometric-representative": 0.6692,
        "grotesque-representative": 0.6195,
        "humanist-representative": 0.6427,
        "serif-representative": 0.6418},
    "grave_top_over_cap_height": {
        "geometric-representative": 1.0196,
        "grotesque-representative": 1.0456,
        "humanist-representative": 1.0112,
        "serif-representative": 1.1448},
    "grave_foot_over_cap_height": {
        "geometric-representative": 0.861,
        "grotesque-representative": 0.8483,
        "humanist-representative": 0.8116,
        "serif-representative": 0.8463},
    "grave_width_over_lc_stem": {
        "geometric-representative": 2.24,
        "grotesque-representative": 1.8944,
        "humanist-representative": 2.2241,
        "serif-representative": 2.0444},
    "grave_axis_top_h_over_ink_width": {
        "geometric-representative": 0.3685,
        "grotesque-representative": 0.3435,
        "humanist-representative": 0.3315,
        "serif-representative": 0.2291},
    "grave_axis_foot_h_over_ink_width": {
        "geometric-representative": 0.7685,
        "grotesque-representative": 0.7342,
        "humanist-representative": 0.7718,
        "serif-representative": 0.8367},
    "underscore_ink_width_over_em": {
        "geometric-representative": 0.5,
        "grotesque-representative": 0.4561,
        "humanist-representative": 0.394,
        "serif-representative": 0.434},
    "underscore_centre_over_cap_height": {
        "geometric-representative": -0.1518,
        "grotesque-representative": -0.0557,
        "humanist-representative": -0.157,
        "serif-representative": -0.0381},
    "bar_ink_width_over_lc_stem": {
        "geometric-representative": 0.8133,
        "grotesque-representative": 0.8722,
        "humanist-representative": 0.7787,
        "serif-representative": 0.7333},
    "bar_top_over_cap_height": {
        "geometric-representative": 1.1299,
        "grotesque-representative": 1.3221,
        "humanist-representative": 1.0698,
        "serif-representative": 1.1119},
    "bar_foot_over_cap_height": {
        "geometric-representative": -0.2704,
        "grotesque-representative": -0.3221,
        "humanist-representative": -0.2435,
        "serif-representative": -0.3448},
    "slash_ink_width_over_cap_height": {
        "geometric-representative": 0.4517,
        "grotesque-representative": 0.4336,
        "humanist-representative": 0.5373,
        "serif-representative": 0.494},
    "slash_top_over_cap_height": {
        "geometric-representative": 1.0272,
        "grotesque-representative": 1.047,
        "humanist-representative": 1.0279,
        "serif-representative": 1.0597},
    "slash_foot_over_cap_height": {
        "geometric-representative": -0.0483,
        "grotesque-representative": -0.1503,
        "humanist-representative": -0.0628,
        "serif-representative": -0.2388},
    "backslash_over_slash_mirror_defect": {
        "geometric-representative": 0.0,
        "grotesque-representative": 0.0,
        "humanist-representative": 0.0,
        "serif-representative": 0.0},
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


def _axis_h(gg, box, frac: float) -> Optional[float]:
    """The single ink run's midpoint at *frac* of the ink height, in [0, 1]."""
    x0, y0, x1, y1 = box
    runs = gg.h_runs(y0 + (y1 - y0) * frac)
    if len(runs) != 1:
        return None
    return ((runs[0][0] + runs[0][1]) / 2.0 - x0) / (x1 - x0)


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    cap, lcs, upem = profile.cap, profile.lc_stem, profile.upem
    if not cap or not lcs:
        return out

    for key, over in (("quotedbl", cap), ("grave", cap),
                      ("bar", cap), ("slash", cap)):
        gg, box = _box(profile, CH[key])
        if box is None:
            continue
        out[f"{key}_top_over_cap_height"] = round(box[3] / over, 6)
        out[f"{key}_foot_over_cap_height"] = round(box[1] / over, 6)

    gg, box = _box(profile, CH["grave"])
    if box is not None:
        out["grave_width_over_lc_stem"] = round((box[2] - box[0]) / lcs, 6)
        top = _axis_h(gg, box, LEAN_HIGH)
        foot = _axis_h(gg, box, LEAN_LOW)
        if top is not None and foot is not None:
            out["grave_axis_top_h_over_ink_width"] = round(top, 6)
            out["grave_axis_foot_h_over_ink_width"] = round(foot, 6)

    gg, box = _box(profile, CH["underscore"])
    if box is not None:
        out["underscore_ink_width_over_em"] = round((box[2] - box[0]) / upem, 6)
        out["underscore_centre_over_cap_height"] = round(
            (box[1] + box[3]) / 2.0 / cap, 6)

    gg, box = _box(profile, CH["bar"])
    if box is not None:
        out["bar_ink_width_over_lc_stem"] = round((box[2] - box[0]) / lcs, 6)

    gg, box = _box(profile, CH["slash"])
    if box is not None:
        out["slash_ink_width_over_cap_height"] = round(
            (box[2] - box[0]) / cap, 6)

    gs, bs = _box(profile, CH["slash"])
    gb, bb = _box(profile, CH["backslash"])
    if bs is not None and bb is not None:
        out["backslash_over_slash_mirror_defect"] = defect(
            gb, (bb, centre(bb)), gs, (bs, centre(bs)),
            "position", transform="mirror")

    return {k: v for k, v in out.items() if v == v}


# --------------------------------------------------------------------------
# the probe
# --------------------------------------------------------------------------

class Symbols(probe.Probe):
    """The straight marks and the single-line symbols."""

    module = "measure_symbols"
    batch = "symbols"
    out = "symbols.json"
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
    round_note = ("the six one-stroke characters of the printable-ASCII set: "
                  "where each sits in the frame, how wide it is, and the two "
                  "relations their descriptions claim")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        """The plainer wide profile: this probe reads boxes and scanlines."""
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:10s} {len(row):2d} readings", flush=True)


PROBE = Symbols()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
