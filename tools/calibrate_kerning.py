"""Derive the kerning constants from the reference fonts (ARCHITECTURE §9).

Companion to ``tools/calibrate_sidebearings.py``, and the same method: run the
engine's own geometry on each reference face's *own* outlines, compare against
that face's *own* published numbers, and combine **per spacing design** per
TEST-PLAN §0 — faces that share one set of advances are one design and are
averaged together first, so that a single design cannot vote twice.  The
faces are the fit set the selection rule chooses, addressed by role, and the
grouping is :func:`phene_type.evaluate.spacing_eval.reference_designs`' answer
over the faces actually opened.

Two numbers come out, both documented in :mod:`phene_type.spacing.kerning`:

``RESPONSE``
    the fraction of a pair's in-band residual that the reference actually kerns
    away, ``φ = −kern / residual``, taken over the pairs a font kerns whose
    residual clears the dead zone;
``DEAD_ZONE`` (cross-check only)
    read from ``refdata/metrics/pair-gaps.json``'s kern-on band, not fitted
    here — this script reports the band so the constant can be checked against
    its source without opening the JSON.

The residual is exactly :func:`phene_type.spacing.kerning.pair_residual`'s, taken
on the reference's own profiles and advances, and the kern is read the way
:meth:`phene_type.evaluate.spacing_eval.ShapedFont.kern_of` reads every font —
shape kern-on and kern-off, difference the run's total advance — so no part of
the derivation depends on how a particular vendor stored its kerning.

Usage::

    python -m tools.calibrate_kerning [--refdata refdata] [--json out.json]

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
from phene_type.spacing.kerning import DEAD_ZONE, RESPONSE   # noqa: E402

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


def _profiles(font: se.ShapedFont) -> dict[str, dict]:
    """Per character, its frame and its deficits on **both** frames' row grids.

    The ink extremes every deficit is measured from come from the glyph's
    *own* frame band (ARCHITECTURE §9); the deficits are then
    resampled on the other frame's grid as well, so a mixed pair can be read
    row-for-row at one y (:func:`phene_type.spacing.kerning.pair_grid`).
    """
    spans = {"x": font.x_height, "cap": _cap_height(font)}
    grids = {name: _rows(span) for name, span in spans.items()}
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


def measure(font: se.ShapedFont, dead_zone: float) -> dict:
    """One font's residual/kern table and its median response."""
    profiles = _profiles(font)
    pairs: dict[str, tuple[float, float]] = {}
    for left in sorted(profiles):
        for right in sorted(profiles):
            grid = _pair_grid(profiles[left], profiles[right])
            best: float | None = None
            for deficit_l, deficit_r in zip(profiles[left]["grids"][grid][1],
                                            profiles[right]["grids"][grid][0]):
                if not (math.isfinite(deficit_l) and math.isfinite(deficit_r)):
                    continue
                total = deficit_l + deficit_r
                if best is None or total < best:
                    best = total
            if best is None:
                continue
            kern = font.kern_of(left + right)
            if kern is None:
                continue
            pairs[left + right] = (best / font.x_height, kern / font.x_height)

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
    parser.add_argument("--dead-band", type=float, default=DEAD_ZONE)
    parser.add_argument("--json", type=Path, default=None)
    args = parser.parse_args(argv)

    fonts = se.load_reference_fonts(args.refdata)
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
    grouping = se.reference_designs(fonts)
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
