#!/usr/bin/env python3
"""Official probe: the spacing engine's side-class multipliers, per style
class, read off the population with the engine's own reading.

What this probe is for
----------------------
The sidebearing engine (``phene_type.spacing.sidebearings``, ARCHITECTURE
section 9) solves each side for a target white area: ``area x multiplier``,
where the multiplier is the side's class (flat, round, diagonal, open) and
its frame (x or cap).  Those multipliers were calibrated on two sans spacing
designs and applied to every genome, and a serif genome came out with its
serifs touching (2026-10-06: the transitional draft's lowercase median
sidebearing 0.009 x-heights against the serif class's 0.058).  Two things
were wrong and the engine now fixes the first: a side is spaced from its
BODY line, not its extreme tip (``sidebearings.side_body``,
``BODY_ZONE``), so a serifed stem is a flat side.  The second is this
probe's: a serif face gives its flat sides about 5 per cent more white than a
sans face does, and at the depth cap a few per cent decides whether a
serif clears its neighbour.  So the multipliers are read per style class,
off the population, and a genome takes its own class's through the class
rule like every other dial.

What is read
------------
For every face, every letter and figure (``a``-``z``, ``A``-``Z``, ``0``-``9``)
and both sides, ``tools/calibrate_sidebearings.measure_font`` runs the
engine's own reading on the face's own outlines -- the side's body line,
its class on its body profile, its deficits from the body line -- and
inverts the engine's integral at the sidebearing the face's designer drew:
the multiplier that would have reproduced it, at the engine's area 0.14 and
depth 0.15.  A side whose every row is at the depth cap carries no
information and is dropped.  The face's reading for a frame and a class is
the MEDIAN over its sides of that frame and class.

The rows
--------
``spacing_spanning_multiplier`` (2026-11): the same inversion on a SPANNING
side -- the open side of a bracket, parenthesis or brace, which reaches its
widest past both ends of its frame band with its body line inside
(``sidebearings.spans_frame``) -- read over its whole ink height, as the
engine reads it (``sidebearings.spanning_profile``).
The engine spaced such a side from its stem as a letter's counter, and
references give it much more room (``[n`` 0.42 x-heights stem to stem
against our 0.26); one row, because the population's delimiters are few.

``spacing_<frame>_<class>_multiplier`` for frame ``x`` (lowercase) and
``cap`` (capitals and figures) and class flat, round, diagonal, open: eight
rows, each an absolute multiplier at area 0.14 -- the class multiplier and
the frame multiplier in one number, which is what the inversion yields.  The
genome carries them as ``spacing.x_flat`` ... ``spacing.cap_open``.

Pre-registration
----------------
``METHOD`` is the pre-registration document; ``LANDED`` names every row,
``DOMAINS`` types them and ``EXPECTED`` is the reproduction guard's table over
the replication set (one medoid per style class, addressed by ROLE and never
by face name), filled from the first run of this code over that set.

    python tools/measure_spacing_multipliers.py --check   # reproduction guard
    python tools/measure_spacing_multipliers.py           # -> spacing_multipliers.json
"""
from __future__ import annotations

import math
import os
import statistics
import sys
from pathlib import Path
from typing import Dict, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import probe                                          # noqa: E402
import calibrate_sidebearings as calibrate            # noqa: E402

from phene_type.evaluate.raster import _CubicPen, load_font   # noqa: E402
from phene_type.model.frames import Frame                      # noqa: E402
from phene_type.spacing.sidebearings import (                  # noqa: E402
    BODY_ZONE, profile_of_side, side_body, spanning_profile, spans_frame)

FRAMES: Tuple[str, ...] = ("x", "cap")
CLASSES: Tuple[str, ...] = ("flat", "round", "diagonal", "open")
CHARS = calibrate.LOWERCASE + calibrate.UPPERCASE + calibrate.DIGITS
#: the delimiters, read only where a side SPANS (cap frame, as the corpus's)
DELIMITERS = "()[]{}"

METHOD: Dict[str, str] = {
    "conventions": (
        "Every reading is the spacing engine's own, at its shipped area 0.14 "
        "and depth 0.15 over the band -0.02 to 1.02 of the glyph's frame: "
        "tools/calibrate_sidebearings.measure_font on the face's own "
        "outlines, in its own units, read through its cmap.  A face that "
        "lacks a character is absent from that character's sides."),
    "the side": (
        "the engine's body-line reading (phene_type.spacing.sidebearings."
        "side_body): the side's body line is its ink limit over the rows "
        "between 0.2 and 0.8 of the frame, its class is read on the profile "
        "pulled in to that line, and its deficits are measured from it, "
        "negative where a serif reaches past it."),
    "the multiplier": (
        "the engine's integral inverted at the sidebearing the face's "
        "designer drew, measured from the body line: the multiplier on area "
        "0.14 that would have reproduced it.  A side whose every ink row is "
        "at the depth cap is dropped (its inversion is the saturation "
        "ceiling, not a reading)."),
    "the rows": (
        "`spacing_<frame>_<class>_multiplier`, frame x (a-z) or cap (A-Z, "
        "0-9), class flat, round, diagonal or open: the face's MEDIAN over its "
        "sides of that frame and class; a face with no such side is absent "
        "from the row.  `spacing_spanning_multiplier`: the face's MEDIAN over "
        "the sides of ( ) [ ] { } that span (sidebearings.spans_frame, read "
        "on the face's own outlines in its cap frame, over the glyph's whole "
        "ink height as the engine reads such a side: "
        "sidebearings.spanning_profile), each the multiplier that reproduces the "
        "designer's sidebearing from the side's body line; a saturated side "
        "is dropped and a face with no spanning side is absent."),
}

LANDED: Tuple[str, ...] = tuple(f"spacing_{frame}_{klass}_multiplier"
                                for frame in FRAMES for klass in CLASSES) + (
    "spacing_spanning_multiplier",)

DOMAINS: Dict[str, Dict[str, object]] = {
    f"spacing_{frame}_{klass}_multiplier": {
        "axis": "none", "cross_subject": True, "domain": "ratio", "space": "ink",
        "reference": "none (a spacing-area multiplier at area 0.14)",
        "subject": "lowercase" if frame == "x" else "capitals and figures",
        "note": (f"the multiplier on the spacing engine's area that reproduces "
                 f"the designer's sidebearings on the face's {klass} "
                 f"{'lowercase' if frame == 'x' else 'capital and figure'} sides, "
                 f"read from the body line: the genome's spacing.{frame}_{klass}")}
    for frame in FRAMES for klass in CLASSES
}
DOMAINS["spacing_spanning_multiplier"] = {
    "axis": "none", "cross_subject": True, "domain": "ratio", "space": "ink",
    "reference": "none (a spacing-area multiplier at area 0.14)",
    "subject": "the delimiters' open sides",
    "note": ("the multiplier on the spacing engine's area that reproduces the "
             "designer's sidebearings on the open side of a bracket, "
             "parenthesis or brace, read from the body line over the band the "
             "engine grows for it: the genome's spacing.spanning")}

#: the reproduction guard's table, filled from the first run over the
#: replication set (see the module docstring).
EXPECTED: Dict[str, Dict[str, float]] = {'spacing_cap_diagonal_multiplier': {'geometric-representative': 0.971,
                                     'grotesque-representative': 1.0337,
                                     'humanist-representative': 0.9919,
                                     'serif-representative': 1.0378},
 'spacing_cap_flat_multiplier': {'geometric-representative': 1.0559,
                                 'grotesque-representative': 1.062,
                                 'humanist-representative': 1.0142,
                                 'serif-representative': 1.0284},
 'spacing_cap_open_multiplier': {'geometric-representative': 0.9999,
                                 'grotesque-representative': 1.0515,
                                 'humanist-representative': 1.033,
                                 'serif-representative': 0.9925},
 'spacing_cap_round_multiplier': {'geometric-representative': 0.9431,
                                  'grotesque-representative': 1.0307,
                                  'humanist-representative': 0.9887,
                                  'serif-representative': 0.9994},
 'spacing_spanning_multiplier': {'geometric-representative': 1.0029,
                                 'grotesque-representative': 1.0679,
                                 'humanist-representative': 1.0341,
                                 'serif-representative': 1.0466},
 'spacing_x_diagonal_multiplier': {'geometric-representative': 0.9261,
                                   'grotesque-representative': 1.0131,
                                   'humanist-representative': 0.9589,
                                   'serif-representative': 1.0173},
 'spacing_x_flat_multiplier': {'geometric-representative': 0.968,
                               'grotesque-representative': 1.0508,
                               'humanist-representative': 1.0352,
                               'serif-representative': 1.0446},
 'spacing_x_open_multiplier': {'geometric-representative': 0.9119,
                               'grotesque-representative': 1.0335,
                               'humanist-representative': 0.9516,
                               'serif-representative': 0.9541},
 'spacing_x_round_multiplier': {'geometric-representative': 0.8737,
                                'grotesque-representative': 0.9609,
                                'humanist-representative': 0.9203,
                                'serif-representative': 0.972}}


class _Face:
    """What :func:`measure_face` reads: the file, and the collection member."""

    def __init__(self, path: str, label: str, family):
        self.path, self.label, self.family = path, label, family


def measure_face(face) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    options = {"family": face.family} if face.family else {}
    data = calibrate.measure_font(Path(face.path), face.label, chars=CHARS,
                                  **options)
    groups: Dict[Tuple[str, str], list] = {}
    for side in data["sides"]:
        value = side["required_multiplier"]
        if side["saturated"] or not math.isfinite(value):
            continue
        groups.setdefault((side["frame"], side["class"]), []).append(value)
    out = {f"spacing_{frame}_{klass}_multiplier":
           round(float(statistics.median(values)), 6)
           for (frame, klass), values in sorted(groups.items())}
    spanning = _spanning(face)
    if spanning:
        out["spacing_spanning_multiplier"] = round(
            float(statistics.median(spanning)), 6)
    return out


def _spanning(face) -> list:
    """Every spanning delimiter side's required multiplier (METHOD)."""
    options = {"family": face.family} if face.family else {}
    font = load_font(Path(face.path), label=face.label, **options)
    x_height = float(font.x_height)
    glyph_set = font.ttfont.getGlyphSet()
    hmtx = font.ttfont["hmtx"]
    cap_height = calibrate._cap_height(font, glyph_set)
    frame = Frame(upm=int(font.upem), baseline=0.0, x_height=x_height,
                  cap_height=cap_height, ascender=cap_height, descender=0.0,
                  overshoot=0.0, body_left=0.0, body_right=0.0)
    policy = calibrate.POLICY
    zone = (BODY_ZONE[0] * cap_height, BODY_ZONE[1] * cap_height)
    values = []
    for char in DELIMITERS:
        try:
            name = font.glyph_name(char)
        except KeyError:
            continue
        pen = _CubicPen(glyph_set)
        glyph_set[name].draw(pen)
        contours = tuple(pen.contours)
        if not contours:
            continue
        advance = float(hmtx[name][0])
        for side in ("left", "right"):
            profile = profile_of_side(contours, frame, policy, "cap", side)
            extreme, body, deficits, _ = side_body(profile, side, zone)
            if not spans_frame(contours, frame, policy, "cap", side, body,
                               extreme):
                continue
            # the engine's reading of a spanning side: its whole height
            profile = spanning_profile(contours, frame)
            extreme, body, deficits, _ = side_body(profile, side, zone)
            span = (profile.band[1] - profile.band[0]) / policy.band_height
            actual = body if side == "left" else advance - body
            required, saturated = calibrate._required_multiplier(
                deficits, row_height=profile.row_height,
                cap=policy.cap(x_height), x_height=x_height, span=span,
                actual=actual)
            if not saturated and math.isfinite(required):
                values.append(required)
    return values


class SpacingMultipliers(probe.Probe):
    """The spacing engine's side-class multipliers, per face."""

    module = "measure_spacing_multipliers"
    batch = "spacing-multipliers"
    out = "spacing_multipliers.json"
    landed = LANDED
    order = "landed"
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the spacing engine's side-class multipliers -- flat, round, "
                  "diagonal, open, on the lowercase and on the capitals and "
                  "figures -- read off each face with the engine's own body-line "
                  "reading, so a genome spaces as its class's designers do")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        return _Face(path, label, family)

    def replication_profiles(self):
        """The replication set's faces, addressed by role, as this probe reads
        them: the file and its collection member, nothing heavier."""
        import replication                            # noqa: PLC0415
        return [(role, _Face(path, role, family))
                for role, path, _klass, family in replication.roles()]

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:15s} {len(row)} reading(s)", flush=True)


PROBE = SpacingMultipliers()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
