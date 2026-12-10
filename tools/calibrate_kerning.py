"""Derive the kerning constants from the reference fonts (ARCHITECTURE §9).

Companion to ``tools/calibrate_sidebearings.py``, and the same method: run the
engine's own geometry on each reference face's *own* outlines, compare against
that face's *own* published numbers, and combine **per spacing design** per
TEST-PLAN §0 — faces that share one set of advances are one design and are
averaged together first, so that a single design cannot vote twice.  By
default the faces are the fit set the selection rule chooses, addressed by
role; ``--faces`` names others by their neutral ``face-NN`` id instead, which is
how the shipped constant's own fit set (the v1 set, refs A–C in
:mod:`phene_type.spacing.kerning`) is re-read.  Either way the grouping into
designs is measured — faces whose advances agree to the unit are one design —
never recognised by name.

Two numbers come out, both documented in :mod:`phene_type.spacing.kerning`:

``RESPONSE``
    the fraction of a pair's residual that the reference actually kerns
    away, ``φ = −kern / residual``, taken over the pairs a font kerns whose
    residual clears the dead zone;
``DEAD_ZONE`` (cross-check only)
    read from ``refdata/metrics/pair-gaps.json``'s kern-on band, not fitted
    here — this script reports the band so the constant can be checked against
    its source without opening the JSON.

The residual is exactly :func:`phene_type.spacing.kerning.pair_residual`'s, taken
on the reference's own profiles and advances: the smaller of the in-band
residual and the same reading over every row both glyphs draw on, the deficits
there measured from the same band extremes (a ``T``'s bar over an ``h``'s
ascender is what the second one sees).  The kern is read the way
:meth:`phene_type.evaluate.spacing_eval.ShapedFont.kern_of` reads every font —
shape kern-on and kern-off, difference the run's total advance — so no part of
the derivation depends on how a particular vendor stored its kerning.

Usage::

    python -m tools.calibrate_kerning [--refdata refdata] [--json out.json]
    python -m tools.calibrate_kerning --faces <ids>   # e.g. the drop-in group's

No font binary is tracked and some of the population is dropped in by the
cloner (``refdata/LICENSE-NOTES.md``); the script reports whatever is present
and says so.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
# This checkout's own package first, ahead of any installed copy: the fit-set
# seam this tool reads is only as current as the tree it is being run against.
for _candidate in (_REPO, _REPO / "src"):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

from phene_type.evaluate import spacing_eval as se           # noqa: E402
from phene_type.spacing.kerning import (                     # noqa: E402
    DEAD_ZONE, FULL_EXTENT_ROWS, RESPONSE)

#: The glyph repertoire the response is measured over — the corpus's own.
CHARS = ("abcdefghijklmnopqrstuvwxyz"
         "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
         "0123456789.,")

#: ``frame.vertical`` of each of them, by the corpus's own rule
#: (DESCRIPTION-SPEC §2): caps and digits are cap-frame, the rest x-frame.
FRAME_OF: dict[str, str] = {char: ("cap" if char.isupper() or char.isdigit()
                                   else "x") for char in CHARS}

#: ``genome.spacing.band`` — the band, in frame spans.  Identical to the
#: shipped genome's and to ``tools/calibrate_sidebearings.POLICY``'s.
BAND = (-0.02, 1.02)


def _cap_height(font: se.ShapedFont) -> float:
    """The reference's own cap height: ``OS/2.sCapHeight``, else ``H``'s ink top."""
    os2 = font.ttfont.get("OS_2")
    value = getattr(os2, "sCapHeight", 0) if os2 is not None else 0
    if value and value > 0:
        return float(value)
    name = font.cmap.get(ord("H"))              # pragma: no cover - odd face
    bounds = font.ink_bounds(name) if name else None
    return float(bounds[1]) if bounds else font.x_height


def _rows(span: float) -> list[float]:
    """Row-centre y values of one frame's spacing-band grid."""
    low, high = BAND[0] * span, BAND[1] * span
    step = (high - low) / se.PROFILE_ROWS
    return [low + (index + 0.5) * step for index in range(se.PROFILE_ROWS)]


def _whole_rows(font: se.ShapedFont) -> list[float]:
    """A font-wide row grid spanning every character's ink — the kerning
    module's ``_full_extent_rows``, at its row count."""
    ys = [y for char in CHARS if font.cmap.get(ord(char)) is not None
          for contour in font.contours(font.cmap[ord(char)])
          for cubic in contour for _, y in cubic]
    if not ys or max(ys) <= min(ys):
        return []
    low, high = min(ys), max(ys)
    step = (high - low) / FULL_EXTENT_ROWS
    return [low + (index + 0.5) * step for index in range(FULL_EXTENT_ROWS)]


def _profiles(font: se.ShapedFont) -> dict[str, dict]:
    """Per character, its frame and its deficits on **both** frames' row grids
    and over the font's whole ink band.

    The ink extremes every deficit is measured from come from the glyph's
    *own* frame band (ARCHITECTURE §9); the deficits are then
    resampled on the other frame's grid as well, so a mixed pair can be read
    row-for-row at one y (:func:`phene_type.spacing.kerning.pair_grid`), and on
    the whole-extent grid, where a deficit is negative wherever the ink
    reaches past that extreme.
    """
    spans = {"x": font.x_height, "cap": _cap_height(font)}
    grids = {name: _rows(span) for name, span in spans.items()}
    grids["whole"] = _whole_rows(font)
    out: dict[str, dict] = {}
    for char in CHARS:
        name = font.cmap.get(ord(char))
        if name is None:
            continue
        contours = font.contours(name)
        vertical = FRAME_OF[char]
        own = [se.row_extremes(contours, y) for y in grids[vertical]]
        finite_left = [a for a, _ in own if math.isfinite(a)]
        finite_right = [b for _, b in own if math.isfinite(b)]
        if not finite_left or not finite_right:
            continue
        low, high = min(finite_left), max(finite_right)
        entry: dict = {"vertical": vertical, "grids": {}}
        for grid, ys in grids.items():
            extremes = (own if grid == vertical
                        else [se.row_extremes(contours, y) for y in ys])
            entry["grids"][grid] = (
                [a - low if math.isfinite(a) else math.inf for a, _ in extremes],
                [high - b if math.isfinite(b) else math.inf for _, b in extremes],
            )
        out[char] = entry
    return out


def _pair_grid(left: dict, right: dict) -> str:
    """The narrower of the two frames — see ``kerning.pair_grid``."""
    return ("cap" if left["vertical"] == "cap" and right["vertical"] == "cap"
            else "x")


def _least(rows_l, rows_r) -> float | None:
    """``min(d_L + d_R)`` over the rows where both sides carry ink."""
    best: float | None = None
    for deficit_l, deficit_r in zip(rows_l, rows_r):
        if not (math.isfinite(deficit_l) and math.isfinite(deficit_r)):
            continue
        total = deficit_l + deficit_r
        if best is None or total < best:
            best = total
    return best


def residuals(profiles: dict[str, dict]) -> dict[str, float]:
    """Every ordered pair's residual in font units, as ``pair_residual``
    reads it: the in-band one, capped by the whole-extent one."""
    out: dict[str, float] = {}
    for left in sorted(profiles):
        for right in sorted(profiles):
            grid = _pair_grid(profiles[left], profiles[right])
            best = _least(profiles[left]["grids"][grid][1],
                          profiles[right]["grids"][grid][0])
            if best is None:
                continue
            whole = _least(profiles[left]["grids"]["whole"][1],
                           profiles[right]["grids"]["whole"][0])
            out[left + right] = best if whole is None else min(best, whole)
    return out


def measure(font: se.ShapedFont, dead_zone: float) -> dict:
    """One font's residual/kern table and its median response."""
    pairs: dict[str, tuple[float, float]] = {}
    for key, best in residuals(_profiles(font)).items():
        kern = font.kern_of(key)
        if kern is None:
            continue
        pairs[key] = (best / font.x_height, kern / font.x_height)

    kerned = {key: value for key, value in pairs.items()
              if abs(value[1]) > 1e-9}
    responsive = {key: value for key, value in kerned.items()
                  if value[0] > dead_zone and value[1] < 0.0}
    ratios = sorted(-value[1] / value[0] for value in responsive.values())

    # Where does this font *start* kerning?  The dead zone is shipped from the
    # kern-on disagreement band (``refdata/metrics/pair-gaps.json``); this is
    # the independent cross-check on it — the residual distribution of the
    # pairs the font kerns against the pairs it leaves alone.
    kerned_residuals = sorted(value[0] for value in kerned.values())
    quiet_residuals = sorted(value[0] for key, value in pairs.items()
                             if key not in kerned)

    def _q(values, fraction):
        if not values:
            return None
        index = min(len(values) - 1, max(0, int(round(fraction * (len(values) - 1)))))
        return round(values[index], 4)

    return {
        "label": font.label,
        "pairs": len(pairs),
        "kerned": len(kerned),
        "residual_over_dead_zone": sum(1 for v in pairs.values()
                                       if v[0] > dead_zone),
        "quiet_over_dead_zone": sum(1 for value in quiet_residuals
                                    if value > dead_zone),
        "responsive": len(responsive),
        "response_median": round(statistics.median(ratios), 4) if ratios else None,
        "response_mean": round(statistics.fmean(ratios), 4) if ratios else None,
        "kerned_residual_min": _q(kerned_residuals, 0.0),
        "kerned_residual_p05": _q(kerned_residuals, 0.05),
        "kerned_residual_median": _q(kerned_residuals, 0.5),
        "quiet_residual_median": _q(quiet_residuals, 0.5),
        "quiet_residual_p95": _q(quiet_residuals, 0.95),
        "quiet_residual_max": _q(quiet_residuals, 1.0),
    }


def open_faces(ids: list[str], refdata: Path) -> list[se.ShapedFont]:
    """The named faces, by neutral id, labelled by that id."""
    from phene_type.evaluate.raster import load_font
    from phene_type.fonts import load_manifest

    manifest = load_manifest(refdata / "fonts.yaml")
    by_id = {entry.id: entry for entry in manifest}
    out: list[se.ShapedFont] = []
    for face in ids:
        entry = by_id.get(face)
        if entry is None:
            raise SystemExit(f"no face {face!r} in {refdata / 'fonts.yaml'}")
        path = manifest.resolve(entry)
        if not path.is_file():
            raise SystemExit(f"{face} is not in this tree: run "
                             f"`phene-type fonts check`")
        options = ({"family": entry.family}
                   if path.suffix.lower() == ".ttc" else {})
        reference = load_font(path, label=face, **options)
        out.append(se.ShapedFont.from_path(path, label=face,
                                           face_index=reference.face_index,
                                           x_height=reference.x_height))
    return out


def spacing_designs(fonts: list[se.ShapedFont]) -> list[tuple[str, tuple[str, ...]]]:
    """Faces grouped into spacing designs by their advances (TEST-PLAN §0):
    two faces at one units-per-em whose advances over :data:`CHARS` agree to
    the unit are metric clones, one design."""
    def advances(font: se.ShapedFont) -> tuple:
        return tuple(font.hmtx[font.cmap[ord(char)]][0]
                     if ord(char) in font.cmap else None for char in CHARS)

    groups: list[list[se.ShapedFont]] = []
    for font in fonts:
        for group in groups:
            first = group[0]
            if first.upem == font.upem and all(
                    a is not None and b is not None and abs(a - b) <= 1
                    for a, b in zip(advances(first), advances(font))):
                group.append(font)
                break
        else:
            groups.append([font])
    return [("+".join(f.label for f in group),
             tuple(f.label for f in group)) for group in groups]


def band(refdata: Path) -> dict | None:
    """The kern-on disagreement band the dead zone is read from."""
    path = refdata / "metrics" / "pair-gaps.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    try:
        return data["comparison"]["kern_on"]["aggregates"]["band"]
    except (KeyError, TypeError):
        return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refdata", type=Path, default=Path("refdata"))
    parser.add_argument("--dead-zone", type=float, default=DEAD_ZONE)
    parser.add_argument("--json", type=Path, default=None)
    parser.add_argument("--faces", default=None,
                        help="comma-separated face-NN ids instead of the fit set")
    args = parser.parse_args(argv)

    fonts = (open_faces(args.faces.split(","), args.refdata) if args.faces
             else se.load_reference_fonts(args.refdata))
    if not fonts:
        print(f"no reference font under {args.refdata}", file=sys.stderr)
        return 1

    rows = [measure(font, args.dead_zone) for font in fonts]
    by_label = {row["label"]: row for row in rows}

    print(f"dead zone {args.dead_zone} x-height "
          f"(shipped {DEAD_ZONE}); response shipped {RESPONSE}")
    print(f"{'font':<12}{'pairs':>8}{'kerned':>8}{'resid>DZ':>10}"
          f"{'both':>7}{'median phi':>12}{'mean phi':>10}")
    for row in rows:
        print(f"{row['label']:<12}{row['pairs']:>8}{row['kerned']:>8}"
              f"{row['residual_over_dead_zone']:>10}{row['responsive']:>7}"
              f"{str(row['response_median']):>12}{str(row['response_mean']):>10}")
    print(f"\nresidual distribution, kerned pairs vs the rest (x-heights)")
    print(f"{'font':<12}{'kern min':>10}{'kern p05':>10}{'kern med':>10}"
          f"{'quiet med':>11}{'quiet p95':>11}{'quiet max':>11}{'quiet>DZ':>10}")
    for row in rows:
        print(f"{row['label']:<12}{str(row['kerned_residual_min']):>10}"
              f"{str(row['kerned_residual_p05']):>10}"
              f"{str(row['kerned_residual_median']):>10}"
              f"{str(row['quiet_residual_median']):>11}"
              f"{str(row['quiet_residual_p95']):>11}"
              f"{str(row['quiet_residual_max']):>11}"
              f"{row['quiet_over_dead_zone']:>10}")

    # The designs come from the faces that were actually opened, so a partial
    # population yields fewer of them and says so, rather than silently
    # averaging a design that is not here.
    grouping = spacing_designs(fonts)
    designs: list[float] = []
    for design, labels in grouping:
        values = [by_label[label]["response_median"] for label in labels
                  if label in by_label
                  and by_label[label]["response_median"] is not None]
        if values:
            combined = statistics.fmean(values)
            designs.append(combined)
            print(f"design {design}: median phi {combined:.4f}")
    if grouping and len(designs) == len(grouping):
        print(f"{len(designs)}-design combined RESPONSE = "
              f"{statistics.fmean(designs):.4f} (shipped {RESPONSE})")
    else:
        print("not every design is present: the combined response is not "
              "derivable from this refdata (TEST-PLAN §0)")

    measured_band = band(args.refdata)
    if measured_band:
        print(f"pair-gaps.json kern-on band: {measured_band}")

    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(
            {"dead_zone": args.dead_zone, "shipped_response": RESPONSE,
             "fonts": rows, "band": measured_band},
            indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"wrote {args.json}")
    return 0


if __name__ == "__main__":       # pragma: no cover - a tool
    raise SystemExit(main())
