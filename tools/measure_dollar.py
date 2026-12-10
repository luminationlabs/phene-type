#!/usr/bin/env python3
"""Official probe: the dollar sign.

What this probe is for
----------------------
The dollar sign is the S with a bar through it, and the project decided
(2026-09-15) that it ships a common default plus a tagged alternate, under
the rule (``docs/PLAN.md``) that no character ships with an unmeasured
value.  This probe answers the two questions the description
turns on -- which form the population draws, and where the bar and the S
body stand against the cap frame -- over the same 72-face bound population
every other probe reads, before the description is written.

What is measured, and why each row exists
-----------------------------------------
* **the form**: ``dollar_through_share`` is 1 on a face whose bar runs
  through the S in one stroke (ink above the S's top and below its foot,
  one run at each) and 0 otherwise, so its mean is the population's share
  of the through form, which the default follows.  The faces that draw the
  bar broken at the S's edge are too few for any row of their own to land;
  the broken alternate states no magnitude the through form does not.
* **the box**: ``dollar_ink_width_over_cap_height``.
* **the bar**: where it starts and stops (``dollar_bar_top_``/
  ``_foot_over_cap_height``, the ink extremes on the column at the ink
  centre), where it stands across the width (``dollar_bar_h_over_ink_width``,
  the evidence for ``centre``; consumed by nothing) and its thickness over
  the lowercase stem (``dollar_bar_over_lc_stem``, the answer to the role
  that draws it; consumed by nothing).
* **the S body**: its ink top and bottom clear of the bar
  (``dollar_body_top_``/``_foot_over_cap_height``, read on the columns at
  0.25 and 0.75 of the width), and its crown and belly on the CENTRELINE
  (``dollar_body_crown_v_``/``_belly_v_over_cap_height``: the midpoint of
  the run whose top is highest, and of the run whose bottom is lowest, over
  the columns clear of the bar).  The crown is where the description puts
  the body's crown waypoint -- a centreline extreme, stated as a bare
  fraction so the body's point symmetry can reflect it -- and the ink top
  is where the broken form's upper stub stops; the foot and the belly are
  the evidence for the symmetry, consumed by nothing.

Pre-registration
----------------
``METHOD`` is the pre-registration document, written before the official
run; ``DOMAINS`` types every landed row and ``EXPECTED`` is the
reproduction guard's table over the replication set (one medoid per style
class, addressed by ROLE and never by face name).

    python tools/measure_dollar.py --check   # reproduction guard
    python tools/measure_dollar.py           # -> dollar.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.
"""
from __future__ import annotations

from typing import Dict, Tuple

import probe                                          # noqa: E402
import measure_wide as mw                             # noqa: E402

ROOT, WIDE, REFDATA = probe.ROOT, probe.WIDE, probe.REFDATA

#: how far above the S's top and below its foot the bar has to reach to be
#: read as passing through, as a fraction of cap height; and where between
#: the S's edge and the bar's end the bar is read.
CLEARANCE, STUB_STATION = 0.02, 0.5

#: where across the width the S body's own extremes are read: two columns
#: clear of the bar at the centre.
BODY_STATIONS = (0.25, 0.75)

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry is measure_wide.WideProfile's: the ink bounding "
        "box comes from the ORIGINAL outline (a BoundsPen on the uncleaned "
        "glyph) and the scanlines run from the same cached geometry every "
        "other probe reads.  Every quantity is a within-font ratio -- a "
        "length over the face's own cap height or lowercase stem, or a "
        "position over the mark's own ink width.  Vertical positions are "
        "font-unit heights above the BASELINE over cap height, signed.  A "
        "face that does not draw the dollar sign or the S, or draws either "
        "with an empty outline, is absent from every row."),
    "the form": (
        "the S's own ink box gives the body's frame.  The dollar sign reads "
        "THROUGH when its ink reaches at least 0.02 of cap above the S's "
        "top and below the S's foot, and a horizontal scanline halfway "
        "between the S's edge and the dollar sign's own ink extreme reads "
        "exactly one run on each side; `dollar_through_share` is 1 then and "
        "0 otherwise."),
    "the bar": (
        "`dollar_bar_top_` / `dollar_bar_foot_over_cap_height` are the "
        "dollar sign's ink top and bottom over cap.  `dollar_bar_h_over_ink_"
        "width` is the midpoint of the single run on the upper stub's "
        "scanline over the ink width from the left edge, and "
        "`dollar_bar_over_lc_stem` that run's width over the lowercase "
        "stem; both land on through faces only."),
    "the S body": (
        "on the columns at 0.25 and 0.75 of the ink width, the highest top "
        "and the lowest bottom of any vertical ink run, over cap: "
        "`dollar_body_top_` / `dollar_body_foot_over_cap_height`.  On 61 "
        "columns from 0.10 to 0.90 of the ink width, skipping those within "
        "0.10 of the centre (the bar), the vertical run whose top is highest "
        "gives its midpoint as `dollar_body_crown_v_over_cap_height`, and "
        "the run whose bottom is lowest gives `dollar_body_belly_v_over_cap_"
        "height`: the crown's and the belly's centreline.  A run taller than "
        "two lowercase stems is the hook merged with the spine, not the "
        "crown's own stroke, and is passed over."),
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
    "dollar_through_share",
    "dollar_ink_width_over_cap_height",
    "dollar_bar_top_over_cap_height",
    "dollar_bar_foot_over_cap_height",
    "dollar_bar_h_over_ink_width",
    "dollar_bar_over_lc_stem",
    "dollar_body_top_over_cap_height",
    "dollar_body_foot_over_cap_height",
    "dollar_body_crown_v_over_cap_height",
    "dollar_body_belly_v_over_cap_height",
)

_TYPING: Dict[str, Tuple[str, str, str, str, str]] = {
    "dollar_through_share": (
        "ratio", "ink", "none", "none (a share)",
        "1 on a face whose bar runs through the S in one stroke, 0 "
        "otherwise: the population's own share of the through form, which "
        "the default follows"),
    "dollar_ink_width_over_cap_height": (
        "ink-width", "ink", "h", "cap height", "the dollar sign's ink width"),
    "dollar_bar_top_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the dollar sign's ink top: where its bar stops"),
    "dollar_bar_foot_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the dollar sign's ink bottom: where its bar starts"),
    "dollar_bar_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the bar's centre across the width: the evidence for `centre`; "
        "consumed by nothing"),
    "dollar_bar_over_lc_stem": (
        "ratio", "ink", "none", "the lowercase stem",
        "the bar's thickness over the lowercase stem: the answer to the "
        "role that draws it; consumed by nothing"),
    "dollar_body_top_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the S body's ink top, clear of the bar: where the crown is placed"),
    "dollar_body_foot_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the S body's ink bottom, clear of the bar: the evidence for the "
        "body's point symmetry about the centre; consumed by nothing"),
    "dollar_body_crown_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the S body's crown on the centreline: where the crown waypoint sits"),
    "dollar_body_belly_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the S body's belly on the centreline: the evidence for the body's "
        "point symmetry about the centre; consumed by nothing"),
}

DOMAINS: Dict[str, Dict[str, object]] = {
    name: {
        "axis": axis,
        "cross_subject": False,
        "domain": domain,
        "note": note,
        "reference": reference,
        "space": space,
        "subject": "dollar",
    }
    for name, (domain, space, axis, reference, note) in _TYPING.items()
}

#: the reproduction guard's table: this module's own `measure_face` over the
#: replication set, addressed by ROLE.  Filled from the first run of this
#: code over that set; it can only change if this code changes, or if the
#: population's own selection rule answers differently.
EXPECTED: Dict[str, Dict[str, float]] = {'dollar_bar_foot_over_cap_height': {'geometric-representative': -0.13142,
                                     'grotesque-representative': -0.146309,
                                     'humanist-representative': -0.166085,
                                     'serif-representative': -0.168657},
 'dollar_bar_h_over_ink_width': {'geometric-representative': 0.510949,
                                 'grotesque-representative': 0.5,
                                 'humanist-representative': 0.582042,
                                 'serif-representative': 0.50939},
 'dollar_bar_over_lc_stem': {'geometric-representative': 0.88,
                             'grotesque-representative': 0.666667,
                             'humanist-representative': 0.632635,
                             'serif-representative': 0.511111},
 'dollar_bar_top_over_cap_height': {'geometric-representative': 1.126888,
                                    'grotesque-representative': 1.146309,
                                    'humanist-representative': 1.143754,
                                    'serif-representative': 1.126866},
 'dollar_body_belly_v_over_cap_height': {'geometric-representative': 0.044978,
                                         'grotesque-representative': 0.046104,
                                         'humanist-representative': 0.045668,
                                         'serif-representative': 0.021349},
 'dollar_body_crown_v_over_cap_height': {'geometric-representative': 0.954694,
                                         'grotesque-representative': 0.950911,
                                         'humanist-representative': 1.021712,
                                         'serif-representative': 0.943629},
 'dollar_body_foot_over_cap_height': {'geometric-representative': 0.013537,
                                      'grotesque-representative': 0.014146,
                                      'humanist-representative': 0.013826,
                                      'serif-representative': 0.005983},
 'dollar_body_top_over_cap_height': {'geometric-representative': 0.981872,
                                     'grotesque-representative': 0.979288,
                                     'humanist-representative': 0.989388,
                                     'serif-representative': 0.951157},
 'dollar_ink_width_over_cap_height': {'geometric-representative': 0.827795,
                                      'grotesque-representative': 0.726174,
                                      'humanist-representative': 0.665736,
                                      'serif-representative': 0.635821},
 'dollar_through_share': {'geometric-representative': 1.0,
                          'grotesque-representative': 1.0,
                          'humanist-representative': 1.0,
                          'serif-representative': 1.0}}


def _box(profile, ch: str):
    gg = profile.g(ch)
    if gg is None or gg.bounds is None:
        return None, None
    x0, y0, x1, y1 = gg.bounds
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return None, None
    return gg, (x0, y0, x1, y1)


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    cap, lcs = profile.cap, profile.lc_stem
    if not cap:
        return out
    gg, box = _box(profile, "$")
    gs, body = _box(profile, "S")
    if box is None or body is None:
        return out
    x0, y0, x1, y1 = box
    width = x1 - x0
    s_foot, s_top = body[1], body[3]
    above = gg.h_runs(s_top + (y1 - s_top) * STUB_STATION) if y1 > s_top + CLEARANCE * cap else []
    below = gg.h_runs(s_foot - (s_foot - y0) * STUB_STATION) if y0 < s_foot - CLEARANCE * cap else []
    through = len(above) == 1 and len(below) == 1
    out["dollar_through_share"] = 1.0 if through else 0.0
    out["dollar_ink_width_over_cap_height"] = round(width / cap, 6)
    out["dollar_bar_top_over_cap_height"] = round(y1 / cap, 6)
    out["dollar_bar_foot_over_cap_height"] = round(y0 / cap, 6)
    if through:
        lo, hi = above[0]
        out["dollar_bar_h_over_ink_width"] = round(((lo + hi) / 2.0 - x0) / width, 6)
        if lcs:
            out["dollar_bar_over_lc_stem"] = round((hi - lo) / lcs, 6)
    tops, feet = [], []
    for station in BODY_STATIONS:
        runs = gg.v_runs(x0 + width * station)
        if runs:
            tops.append(max(b for _a, b in runs))
            feet.append(min(a for a, _b in runs))
    if tops:
        out["dollar_body_top_over_cap_height"] = round(max(tops) / cap, 6)
        out["dollar_body_foot_over_cap_height"] = round(min(feet) / cap, 6)
    crown = belly = None
    limit = 2.0 * lcs if lcs else float("inf")
    for i in range(61):
        station = 0.10 + 0.80 * i / 60.0
        if abs(station - 0.5) < 0.10:
            continue
        for a, b in gg.v_runs(x0 + width * station):
            if b - a > limit:
                continue
            if crown is None or b > crown[0]:
                crown = (b, (a + b) / 2.0)
            if belly is None or a < belly[0]:
                belly = (a, (a + b) / 2.0)
    if crown is not None:
        out["dollar_body_crown_v_over_cap_height"] = round(crown[1] / cap, 6)
        out["dollar_body_belly_v_over_cap_height"] = round(belly[1] / cap, 6)
    return {k: v for k, v in out.items() if v == v}


class Dollar(probe.Probe):
    """The dollar sign."""

    module = "measure_dollar"
    batch = "dollar"
    out = "dollar.json"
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
    round_note = ("the dollar sign: which form the population draws, where "
                  "its bar and its S body stand against the cap frame")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        """The plainer wide profile: this probe reads boxes and scanlines."""
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:10s} {len(row):2d} readings", flush=True)


PROBE = Dollar()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
