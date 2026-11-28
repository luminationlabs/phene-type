"""Derive the spacing engine's side-class multipliers from the references.

``phene_type.spacing.sidebearings.CLASS_MULTIPLIERS`` must not be guessed, and it
must not be fitted to our own outlines (that would only prove the engine agrees
with itself).  This tool runs the shipped engine — the same
:func:`~phene_type.spacing.sidebearings.solve_sidebearing`, the same
:func:`~phene_type.spacing.sidebearings.classify_side` — on each **reference
font's own lowercase outlines**, in that font's own units, and asks: what
target-area multiplier would have reproduced the sidebearing the professionals
actually drew?

Per class the median of those required multipliers is the class's calibration.
The classes are then expressed relative to ``flat`` and averaged **per spacing
design, then across designs** — never as a flat mean over faces, because two
faces that share one set of advances to the unit would otherwise vote twice
(TEST-PLAN §0).  Which faces are one design is *measured*, not asserted:
``tools/measure_pair_gaps.advance_designs`` groups faces whose advances agree
for every character both of them have, and this tool uses that one answer so
the two calibrations cannot partition the same population differently.  The
absolute ``flat`` level is reported as the check on ARCHITECTURE §9's derived
``area``: if the derivation is right it lands on 1.

The reference sidebearing compared against is the **band sidebearing** —
``min l(y)`` and ``advance − max r(y)`` over the spacing band — not ``hmtx``'s
whole-outline lsb/rsb, because the engine's ``s`` is defined against the band
too.  They coincide for every glyph whose horizontal extremes lie inside the
band, which is all of them but ``f`` and ``j``.

Usage::

    python tools/calibrate_sidebearings.py [--refs-dir refdata] [--json out.json]

The faces are the population's drop-in group, read from the manifest; their
files are supplied by the cloner and no font binary is tracked
(ARCHITECTURE §11), so a missing face is skipped and reported and the tool
still runs on whatever is present.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import statistics
import sys
from typing import Sequence

REPO = Path(__file__).resolve().parents[1]
for _candidate in (REPO, REPO / "src", REPO / "tools"):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

import measure_pair_gaps as mpg                                       # noqa: E402

from phene_type.evaluate.raster import _CubicPen, load_font           # noqa: E402
from phene_type.render.base import EdgeProfile, PROFILE_ROWS          # noqa: E402
from phene_type.render.profiles import row_extremes                   # noqa: E402
from phene_type.spacing.sidebearings import (                         # noqa: E402
    BODY_ZONE,
    CLASS_MULTIPLIERS,
    FRAME_MULTIPLIERS,
    SIDE_CLASSES,
    SpacingPolicy,
    classify_side,
    side_body,
    side_deficits,
    side_features,
    solve_sidebearing,
)

__all__ = ["calibrate", "designs_of", "main", "measure_font"]

LOWERCASE = "abcdefghijklmnopqrstuvwxyz"
UPPERCASE = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
DIGITS = "0123456789"
#: Reported, never part of a median: low-ink glyphs are the *check* on the
#: blank-row rule, not evidence about a side class.
PUNCTUATION = ".,"

#: ``frame.vertical`` of every character the tool measures — the corpus's own
#: rule (DESCRIPTION-SPEC §2): caps and digits are cap-frame, the rest x-frame.
FRAME_OF: dict[str, str] = (
    {char: "x" for char in LOWERCASE + PUNCTUATION}
    | {char: "cap" for char in UPPERCASE + DIGITS}
)

#: The faces to measure: the population's drop-in group, exactly as
#: ``tools/measure_pair_gaps.py`` resolves it, so the two calibrations are
#: taken over the same faces by construction and nothing here spells one.
REFERENCES: tuple[tuple[str, str, dict], ...] = tuple(
    (str(ref["slug"]), str(ref["file"]),
     {"family": ref["family"]} if ref["family"] else {})
    for ref in mpg.REFERENCES)

#: The genome-independent part of the method under test.
POLICY = SpacingPolicy(area=0.14, depth=0.15, band=(-0.02, 1.02))

#: Frames, in report order.
FRAMES: tuple[str, ...] = ("x", "cap")


def _profile(contours, x_height: float, span: float | None = None,
             rows: int = PROFILE_ROWS) -> EdgeProfile:
    """The reference glyph's profile over **its own frame's** band."""
    if span is None:
        span = x_height
    low, high = POLICY.band[0] * span, POLICY.band[1] * span
    step = (high - low) / rows
    left: list[float] = []
    right: list[float] = []
    for index in range(rows):
        a, b = row_extremes(contours, low + (index + 0.5) * step)
        left.append(a)
        right.append(b)
    return EdgeProfile(rows=rows, band=(low, high),
                       left=tuple(left), right=tuple(right))


def _required_multiplier(deficits: Sequence[float], *, row_height: float,
                         cap: float, x_height: float, span: float,
                         actual: float) -> tuple[float, bool]:
    """The multiplier whose target area yields ``actual``, solved in closed form.

    ``solve_sidebearing`` is piecewise-linear and strictly increasing in the
    target, so inverting it is one evaluation of the integral at ``actual``.
    Blank rows are dropped and the target carries the ink-row fraction, exactly
    as the engine does (ARCHITECTURE §9); the target is
    ``area × multiplier × x_height × span``, so the multiplier that comes out is
    the *total* one — class × frame.
    """
    finite = [d for d in deficits if math.isfinite(d)]
    rows = len(deficits)
    count = len(finite)
    if count == 0:
        return math.nan, True
    integral = row_height * sum(min(actual + d, cap) for d in finite)
    # When every ink row is already at the depth cap the integral no longer
    # depends on ``actual``: the inversion returns the saturation ceiling
    # ``depth × |band| / area`` whatever the reference actually drew, so the
    # value carries no information and must not enter a median.
    saturated = all(actual + d >= cap for d in finite)
    return (integral * rows / (count * POLICY.area * x_height * span),
            saturated)


def _cap_height(font, glyph_set) -> float:
    """The reference's own cap height: ``OS/2.sCapHeight``, else ``H``'s ink top."""
    os2 = font.ttfont.get("OS_2")
    value = getattr(os2, "sCapHeight", 0) if os2 is not None else 0
    if value and value > 0:
        return float(value)
    pen = _CubicPen(glyph_set)                 # pragma: no cover - modern faces
    glyph_set[font.glyph_name("H")].draw(pen)
    return max(y for contour in pen.contours for cubic in contour
               for _, y in cubic)


def measure_font(path: Path, slug: str, chars: str = LOWERCASE,
                 **options) -> dict:
    """Every side of one reference over ``chars``: class, prediction, requirement."""
    font = load_font(path, label=slug, **options)
    x_height = font.x_height
    glyph_set = font.ttfont.getGlyphSet()
    hmtx = font.ttfont["hmtx"]
    cap_height = _cap_height(font, glyph_set)
    cap = POLICY.cap(x_height)
    rows: list[dict] = []
    advances: dict[str, float] = {}
    for char in chars:
        try:
            name = font.glyph_name(char)
        except KeyError:                       # pragma: no cover - odd face
            continue
        vertical = FRAME_OF.get(char, "x")
        span = cap_height if vertical == "cap" else x_height
        pen = _CubicPen(glyph_set)
        glyph_set[name].draw(pen)
        profile = _profile(tuple(pen.contours), x_height, span)
        row_height = profile.row_height
        advance = float(hmtx[name][0])
        advances[char] = advance / float(font.upem)
        zone = (BODY_ZONE[0] * span, BODY_ZONE[1] * span)
        for side in ("left", "right"):
            # the engine's own reading: the side's BODY line, classified on its
            # body profile, with deficits from the body line (side_body)
            _extreme, body, deficits, body_profile = side_body(profile, side, zone)
            features = side_features(body_profile, side, x_height)
            side_class = classify_side(features)
            try:
                predicted = solve_sidebearing(
                    deficits, row_height=row_height, cap=cap,
                    target=POLICY.target(x_height, "flat", span, vertical))
            except ValueError:               # an unreachable flat target
                predicted = math.nan
            actual = body if side == "left" else advance - body
            required, saturated = _required_multiplier(
                deficits, row_height=row_height, cap=cap,
                x_height=x_height, span=span, actual=actual)
            rows.append({
                "glyph": char,
                "side": side,
                "frame": vertical,
                "class": side_class,
                "predicted_xh": round(predicted / x_height, 5),
                "actual_xh": round(actual / x_height, 5),
                "required_multiplier": round(required, 5),
                "saturated": saturated,
                "features": features.as_dict(),
            })
    return {"slug": slug, "file": path.name, "x_height": x_height,
            "cap_height": cap_height, "upem": font.upem, "sides": rows,
            # upm-normalized advances, which is what decides whether two faces
            # are ONE spacing design (see :func:`designs_of`).  Recorded here
            # because the loop above already read every one of them.
            "advances": advances}


def designs_of(per_font: dict[str, dict]
               ) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """``((design name, member faces), ...)`` — the grouping, measured.

    TEST-PLAN §0 averages within a spacing design before averaging across
    designs, so that one set of advances cannot vote twice.  Which faces share
    one set is a fact about the files, and it is read here through
    ``measure_pair_gaps.advance_designs`` — the same function that partitions
    the pair-gap band — so the two calibrations can never disagree about it.
    A design is named by its members, because a design with no name of its own
    is exactly what this is: a group the measurement found.
    """
    advances = {slug: data.get("advances") or {}
                for slug, data in per_font.items()}
    found = mpg.advance_designs(advances)
    return tuple(("+".join(group), tuple(group))
                 for group in found["designs"])    # type: ignore[union-attr]


def calibrate(per_font: dict[str, dict]) -> dict:
    """Class multipliers and frame multipliers, per design and combined.

    Two levels come out of the same measurement.  Within a frame, the classes
    are expressed relative to that frame's ``flat`` sides.  Across frames,
    each frame's ``flat`` level is expressed relative to the x-frame's, which
    is the **frame multiplier**: how much more white per unit of band a
    professional gives a cap-frame glyph than an x-frame one.
    """
    designs = designs_of(per_font)
    per_font_class: dict[str, dict[str, dict[str, float | None]]] = {}
    counts: dict[str, dict[str, dict[str, int]]] = {}
    saturated: dict[str, dict[str, int]] = {}
    for slug, data in per_font.items():
        per_font_class[slug] = {}
        counts[slug] = {}
        saturated[slug] = {}
        for frame in FRAMES:
            by_class: dict[str, list[float]] = {name: [] for name in SIDE_CLASSES}
            for row in data["sides"]:
                if row["frame"] != frame or row["glyph"] in PUNCTUATION:
                    continue
                if row["saturated"] or not math.isfinite(row["required_multiplier"]):
                    continue                    # the inversion carries no signal
                by_class[row["class"]].append(row["required_multiplier"])
            per_font_class[slug][frame] = {
                name: (round(statistics.median(values), 4) if values else None)
                for name, values in by_class.items()
            }
            counts[slug][frame] = {name: len(values)
                                   for name, values in by_class.items()}
            saturated[slug][frame] = sum(
                1 for row in data["sides"]
                if row["frame"] == frame and row["glyph"] not in PUNCTUATION
                and row["saturated"])

    design_flat: dict[str, dict[str, float]] = {}
    design_relative: dict[str, dict[str, dict[str, float]]] = {}
    design_frame: dict[str, dict[str, float]] = {}
    for design, slugs in designs:
        present = [s for s in slugs if s in per_font_class]
        if not present:
            continue
        design_flat[design] = {}
        design_relative[design] = {}
        for frame in FRAMES:
            flats = [per_font_class[s][frame]["flat"] for s in present
                     if per_font_class[s][frame]["flat"] is not None]
            if not flats:
                continue
            design_flat[design][frame] = round(statistics.fmean(flats), 4)
            design_relative[design][frame] = {}
            for name in SIDE_CLASSES:
                values = [per_font_class[s][frame][name]
                          / per_font_class[s][frame]["flat"]
                          for s in present
                          if per_font_class[s][frame][name] is not None
                          and per_font_class[s][frame]["flat"] is not None]
                if values:
                    design_relative[design][frame][name] = round(
                        statistics.fmean(values), 4)
    # --- the frame level ---------------------------------------------------
    # A frame's level is the median, over the classes measurable in **every**
    # design and **every** frame, of the required multiplier divided by that
    # class's shipped multiplier: "how much extra does the shipped class table
    # need on this frame?".  The class set is intersected first so the ratio
    # between two frames is taken over the same classes; ``flat`` drops out on
    # the cap frame because every reference's cap-frame flat sides saturate the
    # depth cap (see ``saturated`` above), and the survivors are the tightest
    # ones — including them would bias the level low.
    usable_classes = [
        name for name in SIDE_CLASSES
        if all(per_font_class[slug][frame][name] is not None
               for slug in per_font_class for frame in FRAMES)
    ]
    per_font_frame_level: dict[str, dict[str, float]] = {}
    for slug in per_font_class:
        per_font_frame_level[slug] = {
            frame: round(statistics.median(
                per_font_class[slug][frame][name] / CLASS_MULTIPLIERS[name]
                for name in usable_classes), 4)
            for frame in FRAMES}
    for design, slugs in designs:
        present = [s for s in slugs if s in per_font_frame_level]
        if not present:
            continue
        base = statistics.fmean(per_font_frame_level[s]["x"] for s in present)
        design_frame[design] = {
            frame: round(statistics.fmean(
                per_font_frame_level[s][frame] for s in present) / base, 4)
            for frame in FRAMES}

    # The shipped class multipliers are derived from the **x-frame** sides
    # alone.  Every reference's cap-frame flat
    # sides saturate the depth cap, so a cap-frame class *relative* has no
    # trustworthy denominator; the cap-frame relatives are reported above for
    # the record and never combined into the shipped numbers.
    combined: dict[str, float] = {}
    for name in SIDE_CLASSES:
        values = [design_relative[d]["x"][name] for d in design_relative
                  if "x" in design_relative[d] and name in design_relative[d]["x"]]
        if values:
            combined[name] = round(statistics.fmean(values), 3)
    combined["flat"] = 1.000

    # TEST-PLAN §0: a constant is only derivable when **every** design supplies
    # it.  A frame whose flat level is missing from any design is reported as
    # ``None`` and the shipped value stays 1.0 (no correction).
    combined_frame: dict[str, float | None] = {}
    for frame in FRAMES:
        values = [design_frame[d][frame] for d in design_frame
                  if frame in design_frame[d]]
        combined_frame[frame] = (round(statistics.fmean(values), 3)
                                 if len(values) == len(designs) else None)
    combined_frame["x"] = 1.000

    punctuation = {
        slug: {f"{row['glyph']}{row['side'][0]}": {
                   "predicted_xh": row["predicted_xh"],
                   "actual_xh": row["actual_xh"],
                   "ink_rows": row["features"]["ink_rows"],
               }
               for row in data["sides"] if row["glyph"] in PUNCTUATION}
        for slug, data in per_font.items()
    }

    return {
        "per_font_median": per_font_class,
        "per_font_side_counts": counts,
        "per_font_saturated_sides": saturated,
        "design_flat_absolute": design_flat,
        "design_relative": design_relative,
        "design_frame_relative": design_frame,
        "frame_level_classes": usable_classes,
        "per_font_frame_level": per_font_frame_level,
        "combined_relative": combined,
        "combined_frame": combined_frame,
        "punctuation_check": punctuation,
        "shipped": dict(CLASS_MULTIPLIERS),
        "shipped_frame": dict(FRAME_MULTIPLIERS),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--refs-dir", type=Path, default=REPO / "refdata")
    parser.add_argument("--chars", default=LOWERCASE + UPPERCASE + DIGITS
                        + PUNCTUATION)
    parser.add_argument("--json", type=Path, default=None)
    parser.add_argument("--quiet", action="store_true",
                        help="skip the per-side dump")
    args = parser.parse_args(argv)

    per_font: dict[str, dict] = {}
    missing: list[str] = []
    for slug, filename, options in REFERENCES:
        path = Path(args.refs_dir) / filename
        if not path.exists():
            missing.append(filename)
            continue
        per_font[slug] = measure_font(path, slug, args.chars, **options)

    if not per_font:
        print("no reference fonts found under", args.refs_dir, file=sys.stderr)
        return 1

    result = calibrate(per_font)
    for slug, data in per_font.items():
        print(f"=== {slug}  x-height {data['x_height']:.0f} / cap "
              f"{data['cap_height']:.0f} / {data['upem']} upem")
        if args.quiet:
            continue
        print(f"{'side':>6} {'frame':>5} {'class':>9} {'pred/xh':>8} "
              f"{'act/xh':>8} {'req.mult':>8}  run  interior   asym  rows")
        for row in data["sides"]:
            feats = row["features"]
            print(f"{row['glyph'] + row['side'][0]:>6} {row['frame']:>5} "
                  f"{row['class']:>9} "
                  f"{row['predicted_xh']:8.4f} {row['actual_xh']:8.4f} "
                  f"{row['required_multiplier']:8.4f}  "
                  f"{feats['flat_run']:.2f}  {feats['interior']:.3f}  "
                  f"{feats['asymmetry']:6.3f}  {feats['ink_rows']:3d}"
                  f"{'  SAT' if row['saturated'] else ''}")
    print("\nmedian required multiplier per frame and class")
    print(f"{'font':>12} {'frame':>5} " + " ".join(f"{n:>10}" for n in SIDE_CLASSES))
    for slug, frames in result["per_font_median"].items():
        for frame, values in frames.items():
            counts = result["per_font_side_counts"][slug][frame]
            print(f"{slug:>12} {frame:>5} " + " ".join(
                "        --" if values[n] is None
                else f"{values[n]:6.4f}({counts[n]:2d})" for n in SIDE_CLASSES))
    print("saturated (excluded) sides:", result["per_font_saturated_sides"])
    print("\nflat absolute per design/frame:", result["design_flat_absolute"])
    print("class relative per design/frame: ", result["design_relative"])
    print("frame relative per design:       ", result["design_frame_relative"])
    print("combined class (shipped):        ", result["combined_relative"])
    print("currently shipped class:         ", result["shipped"])
    print("combined frame (shipped):        ", result["combined_frame"])
    print("currently shipped frame:         ", result["shipped_frame"])
    print("\npunctuation check (predicted vs actual, x-heights):")
    for slug, entries in result["punctuation_check"].items():
        for key, entry in entries.items():
            print(f"  {slug:>10} {key:>4}  pred {entry['predicted_xh']:8.4f}  "
                  f"actual {entry['actual_xh']:8.4f}  "
                  f"ink rows {entry['ink_rows']:2d}/64")
    if missing:
        print("\nmissing (measure-only, ARCHITECTURE §11):", ", ".join(missing))
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(
            {"fonts": per_font, "calibration": result, "missing": missing},
            indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print("wrote", args.json)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
