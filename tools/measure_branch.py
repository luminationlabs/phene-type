#!/usr/bin/env python3
"""Official probe: where a bowl BRANCHES from its stem, on the centreline.

What this probe is for
----------------------
``genomes/base.yaml``'s ``bowl.attach_inset`` is a ``default`` SEED and
``observations/envelopes.yaml`` says why: the reading it wants is
"medial-axis branch-point heights on b's bowl/stem junctions (recovering
the centreline band needs a junction model)".  This probe is that reading.

``corpus/params.yaml`` states the quantity exactly -- "the band a bowl
springs from, inset from each end of its stem, in frame units.  A centreline
quantity: it states where the skeleton branches, not where the ink meets" --
and ``schema/expand.py`` turns it into the two nodes it means, at ``inset``
and ``1 - inset`` of the frame's vertical.  For ``b`` that frame is the
x-height band, so the inset IS the lower branch point over x-height and the
band's symmetry about the frame's half is a claim the population can answer.

Why this is not a ``ledger-offsets`` row
----------------------------------------
``tools/measure_ledger_offsets.py`` already recovers centrelines from ink,
under ONE rule: the midpoint of an ink run across a stroke.  That rule
cannot reach a branch, because a branch is exactly where a transverse run
stops being transverse to one stroke -- which is what the envelope means by
"needs a junction model".  The junction model is ``tools/skeleton.py``:
thin the rendered shape to a one-pixel ridge and read its topology by
crossing number.  A second recovery rule belongs in its own probe, not
folded into a probe whose whole warrant is having exactly one.

What is measured, and why each row exists
-----------------------------------------
* ``b_attach_skeleton_lo_over_x_height`` and
  ``b_attach_skeleton_hi_over_x_height`` -- the two heights at which b's
  skeleton branches, over the face's own x-height above its baseline.  The
  lower one is ``bowl.attach_inset`` in the parameter's own units.
* ``b_attach_skeleton_centre_over_x_height`` -- the midpoint of those two.
  ``band(stem, inset:)`` places its pair symmetrically about the frame's
  half and nothing had ever asked whether the population does; this row is
  that question, and 0.5 is the answer the construct assumes.

The ink twins ``b_attach_lo_``/``_hi_over_x_height`` already stand, and
``domains.json`` types them with the warning this probe answers: "NOT the
authored `attach:` band, which places branch nodes on the stem CENTRELINE;
a citation of a centreline attachment cannot bind to this row".  These three
rows are the centreline ones, in the ink twins' own frame, so the two are
subtractable.

Pre-registration
----------------
``METHOD`` is the pre-registration document, written before the official
run; ``DOMAINS`` types every landed row and ``EXPECTED`` is the
reproduction guard's table over the replication set (one medoid per style
class, addressed by ROLE and never by face name).

    python tools/measure_branch.py --check   # reproduction guard
    python tools/measure_branch.py           # -> branch.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.
"""
from __future__ import annotations

from typing import Dict, List, Tuple

import probe                                          # noqa: E402
import measure_wide as mw                             # noqa: E402
import skeleton                                       # noqa: E402

ROOT, WIDE, REFDATA = probe.ROOT, probe.WIDE, probe.REFDATA

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry is measure_wide.WideProfile's: the ink bounding "
        "box comes from the ORIGINAL outline and the filled shape is the "
        "nonzero-winding one every other instrument reads.  Every quantity "
        "is a within-font ratio -- a height above the face's own BASELINE "
        "over its own x-height.  A face that does not draw a 'b', or draws "
        "it with an empty outline, is absent from every row."),
    "the skeleton": (
        "tools/skeleton.py: the glyph is rastered by the same nonzero "
        "winding rule, thinned to a one-pixel ridge by Zhang-Suen, and its "
        "topology read by CROSSING NUMBER -- the count of empty-to-inked "
        "steps round a pixel's eight neighbours, which is 1 at a free end, "
        "2 along a stroke and 3 or more where strokes meet.  Meetings "
        "within 15 pixels of one another are one reading.  Pixel heights "
        "are returned as fractions of the glyph's own ink box and converted "
        "here to font units against that box, then to x-heights."),
    "which meetings are the bowl's": (
        "a meeting AT OR ABOVE the x-height is the ascender's own terminal, "
        "where a serif branches off the stem, and a meeting AT OR BELOW the "
        "baseline is the foot's; b's bowl can branch at neither.  What "
        "remains between the two lines is the bowl's attachment band.  The "
        "bound is the two metric lines themselves and no tuned margin: the "
        "readings move in the third decimal under every margin tried."),
    "the subset": (
        "a face contributes when exactly TWO meetings remain between the "
        "baseline and the x-height -- the bowl branching from the stem "
        "twice, which is what the description says b is.  A face whose "
        "bowl foot runs into the stem's own foot reads ONE, because there "
        "is no branch there to find, and a face whose foot serif sits "
        "clear of the baseline reads THREE; neither can answer where a "
        "band's two ends are and both are absent from every row.  Each "
        "landed row's own `n` is how many of the 72 answered."),
    "the rows": (
        "the lower and upper remaining meetings are `b_attach_skeleton_lo_` "
        "and `_hi_over_x_height` and their midpoint is `_centre_`.  The "
        "midpoint is landed and not left to arithmetic over the other two "
        "because it is the row that answers a question neither of them "
        "does: whether the population's band is centred on the frame's "
        "half, which is what `band(stem, inset:)` assumes when it places "
        "one inset at both ends."),
}

LANDED: Tuple[str, ...] = (
    "b_attach_skeleton_lo_over_x_height",
    "b_attach_skeleton_hi_over_x_height",
    "b_attach_skeleton_centre_over_x_height",
)

_TYPING: Dict[str, Tuple[str, str, str, str, str]] = {
    "b_attach_skeleton_lo_over_x_height": (
        "v-position", "centreline", "v", "x-height",
        "the lower of the two heights at which b's medial axis branches: "
        "where the bowl springs from the stem near the baseline.  This is "
        "`bowl.attach_inset` in the parameter's own units -- b's frame is "
        "the x-height band and `band(stem, inset:)` places its lower node "
        "at `inset` of it.  The ink twin b_attach_lo_over_x_height is a "
        "boundary reading of the same junction and the two are not equal"),
    "b_attach_skeleton_hi_over_x_height": (
        "v-position", "centreline", "v", "x-height",
        "the upper of those two heights: where the bowl springs from the "
        "stem near the x-height.  `band(stem, inset:)` places it at "
        "`1 - inset`, so this row and the lower one are the same statement "
        "twice if the band is symmetric"),
    "b_attach_skeleton_centre_over_x_height": (
        "v-position", "centreline", "v", "x-height",
        "the midpoint of those two heights: whether the population's "
        "attachment band is centred on the frame's half, which is what a "
        "single `inset` at both ends assumes"),
}

DOMAINS: Dict[str, Dict[str, object]] = {
    name: {"axis": axis, "cross_subject": False, "domain": domain, "note": note,
           "reference": reference, "space": space, "subject": "b"}
    for name, (domain, space, axis, reference, note) in _TYPING.items()
}

#: the reproduction guard's table: this module's own `measure_face` over the
#: replication set, addressed by ROLE.  Filled from the first run of this
#: code over that set; it can only change if this code changes, or if the
#: population's own selection rule answers differently.  The SERIF medoid
#: carries no cell: its own bowl foot runs into the stem's foot, so it is
#: one of the faces METHOD's subset rule excludes.  The class is not
#: unmeasured -- 22 serif faces answer the landed rows -- but the guard can
#: only reproduce what the medoid reads, which here is nothing.
EXPECTED: Dict[str, Dict[str, float]] = {'b_attach_skeleton_centre_over_x_height': {'geometric-representative': 0.5032,
                                            'grotesque-representative': 0.502159,
                                            'humanist-representative': 0.50729},
 'b_attach_skeleton_hi_over_x_height': {'geometric-representative': 0.75336,
                                        'grotesque-representative': 0.750429,
                                        'humanist-representative': 0.793534},
 'b_attach_skeleton_lo_over_x_height': {'geometric-representative': 0.25304,
                                        'grotesque-representative': 0.253888,
                                        'humanist-representative': 0.221046}}


def branch_heights(profile) -> List[float]:
    """The heights b's skeleton branches at, over x-height, sorted.

    Every meeting the thinned ridge carries, converted to the face's own
    x-heights above its baseline and filtered to the band between the
    baseline and the x-height -- see METHOD's "which meetings are the
    bowl's".
    """
    gg = profile.g("b")
    if gg is None or gg.bounds is None or not profile.xh:
        return []
    x0, y0, x1, y1 = gg.bounds
    height = y1 - y0
    if height <= 0 or x1 - x0 <= 0:
        return []
    heights = sorted((y0 + v * height) / profile.xh
                     for _, v in skeleton.read(gg)["meetings"])
    return [v for v in heights if 0.0 < v < 1.0]


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    band = branch_heights(profile)
    if len(band) != 2:
        return {}
    lo, hi = band
    return {"b_attach_skeleton_lo_over_x_height": round(float(lo), 6),
            "b_attach_skeleton_hi_over_x_height": round(float(hi), 6),
            "b_attach_skeleton_centre_over_x_height": round(float(lo + hi) / 2.0, 6)}


class Branch(probe.Probe):
    """Where a bowl branches from its stem."""

    module = "measure_branch"
    batch = "branch"
    out = "branch.json"
    landed = LANDED
    order = "landed"
    #: no landed row may carry a face name (`tests/test_face_names.py`).
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("where b's bowl branches from its stem, read on the medial "
                  "axis: the band `bowl.attach_inset` states, in its own units")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        """The plainer wide profile: this probe reads one glyph's shape."""
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:10s} "
              f"{'two branches' if row else 'no band read'}", flush=True)


PROBE = Branch()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
