#!/usr/bin/env python3
"""The population's own disagreement, per glyph — tier 2's tolerance
(EVALUATION-POPULATION §2.3).

TEST-PLAN's §a band came from two cross-design pairs drawn from three close
cousins, which is the thing BOUNDARIES §2 rule 6 forbids.  §2.3 replaces it
with a quantity the population states about itself: for each glyph, **each
face's soft IoU against the consensus map built without it** (leave-one-out).
A renderer/genome pair that scores inside the central range of that
distribution draws that letter like a member of the population; one below it
draws a letter the population would not recognise as one of its own.  Nothing
here is a threshold anybody chose.

Method
------
Per glyph, over every wide face that has it:

1. rasterise the face at matched x-height and align it the way
   ``evaluate/shape.py`` aligns a §a comparison — the font's own x-height sets
   the scale, baselines share a row, ink-left at column 0 — and stack every
   face on one canvas (``evaluate/envelope.stack_rasters``);
2. sum the stack **once**.  Face *i*'s leave-one-out map is then
   ``(S - r_i) / (n - 1)``, one subtraction — not a rebuild of the map, which
   would be n rasterisations per face and n² per glyph;
3. ``soft_iou(r_i, loo_map_i)`` for every face, and report the distribution's
   aggregates.

What is written
---------------
``refdata/wide/population-band.json``, **aggregates only**: per glyph an n, a
median, p05, p95, and mean/sd/min/max — the same shape ``verdicts.json``
publishes.  There is deliberately **no per-face row**, and no per-face row may
be added: BOUNDARIES §3 keeps per-font-per-feature values in the reference
measurements, unpublished, and a table of "which face agrees least with the others" is
exactly that.  The per-face numbers are regenerable by anyone who fetches the
corpus and runs this tool, which is what preserves falsifiability.

The class reading's band (``--by-class``, §4.5)
----------------------------------------------
The same measurement, run **inside each style class of the population** and
written to a **second file**, ``refdata/wide/population-band-classes.json``.
It exists because tier 2's map folds every quantity a letter states, some of
which are FREE in the population — a genome's to choose — so a genome that
lands on its own class's mean can score as missing the whole population's
centre.  The class band is what says whether it did.  Four disciplines hold:

* ``min_faces = 3``, per class per glyph;
* aggregates only, and **no class smaller than 3 faces** gets a row;
* the whole-population file is not touched by this mode — it is a separate
  ``--out`` — because BOUNDARIES §2 rule 6 makes the population the bar and
  the class reading is reported beside it, never in place of it;
* **``thin``**: a class under :data:`~phene_type.evaluate.envelope.THIN_CLASS_N`
  faces has p05/p95 interpolated past its extreme face rather than witnessed
  by one, so every class block says so and every reader is told.

Usage::

    python tools/measure_population_band.py                  # full population
    python tools/measure_population_band.py --subset span-8  # a §2.1 subset
    python tools/measure_population_band.py --glyphs abco --x-height-px 512
    python tools/measure_population_band.py --by-class       # §4.5's second file
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:            # running the tool from a checkout
    sys.path.insert(0, str(REPO))

from phene_type.evaluate.envelope import (     # noqa: E402
    DEFAULT_CONSENSUS_PX,
    MIN_CLASS_FACES,
    POPULATION_BAND_CLASS_PATH,
    POPULATION_BAND_PATH,
    THIN_CLASS_N,
    WIDE_DIR,
    class_population,
    face_classes,
    load_population,
    stack_rasters,
)
from phene_type.evaluate.raster import (       # noqa: E402
    DEFAULT_SUPERSAMPLE,
    rasterize_shape,
)
from phene_type.evaluate.shape import soft_iou  # noqa: E402

SUBSETS = WIDE_DIR / "subsets.json"


def corpus_characters() -> str:
    """Every character the shipped corpus draws, in codepoint order.

    The band exists to be read against a build, so it covers what a build
    scores: the corpus letters that have a codepoint and ink.  ``space`` is
    advance-only and has no ink to agree about.
    """
    from phene_type import api

    corpus = api.load_corpus()
    codepoints = sorted(
        letter.codepoint for letter in corpus.characters.values()
        if letter.codepoint is not None and not getattr(
            letter, "advance_only", False))
    return "".join(chr(cp) for cp in codepoints)


def glyph_band(character: str, faces, *, x_height_px: float,
               supersample: int) -> dict | None:
    """Leave-one-out soft-IoU aggregates for one glyph, or ``None`` if < 3 faces.

    Two faces cannot state a disagreement distribution — each would be scored
    against the other alone — so a glyph the population barely draws is
    recorded as absent rather than given a band of one number.
    """
    shapes = []
    for _, font in faces:
        try:
            shapes.append(font.shape(character))
        except KeyError:                 # this face has no such glyph
            continue
    if len(shapes) < 3:
        return None
    stack, _ = stack_rasters([
        rasterize_shape(shape, x_height_px=x_height_px,
                        supersample=supersample) for shape in shapes])
    n = stack.shape[0]
    total = stack.sum(axis=0)
    scores = np.empty(n, dtype=np.float64)
    for i in range(n):
        # the map built WITHOUT face i, by subtraction rather than by rebuild
        loo = (total - stack[i]) / (n - 1)
        scores[i] = soft_iou(stack[i], loo)
    return {
        "n": int(n),
        "median": round(float(np.median(scores)), 4),
        "p05": round(float(np.percentile(scores, 5)), 4),
        "p95": round(float(np.percentile(scores, 95)), 4),
        "mean": round(float(scores.mean()), 4),
        "sd": round(float(scores.std(ddof=1)), 4),
        "min": round(float(scores.min()), 4),
        "max": round(float(scores.max()), 4),
    }


METHOD = (
    "Leave-one-out soft IoU against the population's consensus map. Per glyph, "
    "every face is rasterised at matched x-height and aligned as TEST-PLAN §a "
    "aligns (font's own x-height sets the scale, baselines shared, ink-left at "
    "column 0); face i is scored against the mean of the other n-1, computed "
    "as (S - r_i)/(n-1) from the stack's single sum. Aggregates only "
    "(BOUNDARIES §3): no per-face row is written, and the per-face numbers are "
    "regenerable by re-running this tool over the fetched corpus."
)


CLASS_METHOD = (
    "The same leave-one-out soft IoU, computed INSIDE each style class of the "
    "population (the CLASS derived from refdata/wide/faces.json's own two "
    "axes) instead of over "
    "the whole of it -- the class reading of EVALUATION-POPULATION §4.5, "
    "written to its own file and reported beside the whole-population band, "
    "never in place of it: BOUNDARIES §2 rule 6 makes the population the bar. "
    "Aggregates only, per class per glyph, min 3 faces on both. A class under "
    f"{THIN_CLASS_N} faces is marked thin: its p05/p95 are interpolated past "
    "its extreme face rather than witnessed by one."
)


def by_class(characters: str, faces, classes, *, x_height_px: float,
             supersample: int, verbose: bool = True) -> dict:
    """One leave-one-out band per style class — §4.5's second artifact.

    Each class is measured exactly as the whole population is, over that
    class's faces alone.  A class with fewer than :data:`MIN_CLASS_FACES`
    faces gets no block at all rather than a band of one number, which is the
    same rule ``glyph_band`` applies per glyph.
    """
    out: dict[str, dict] = {}
    for style_class in sorted(set(classes.values())):
        kin = class_population(faces, style_class, classes=classes)
        if len(kin) < MIN_CLASS_FACES:
            continue
        glyphs: dict[str, dict] = {}
        absent: list[str] = []
        for character in characters:
            row = glyph_band(character, kin, x_height_px=x_height_px,
                             supersample=supersample)
            if row is None:
                absent.append(character)
                continue
            glyphs[character] = row
        medians = [row["median"] for row in glyphs.values()]
        out[style_class] = {
            "n_faces": len(kin),
            "thin": len(kin) < THIN_CLASS_N,
            "n_glyphs": len(glyphs),
            "median_of_medians": round(float(np.median(medians)), 4)
            if medians else None,
            "glyphs_absent": "".join(absent),
            "glyphs": dict(sorted(glyphs.items())),
        }
        if verbose:
            print(f"  class {style_class}: n={len(kin)} faces, "
                  f"{len(glyphs)} glyphs, median-of-medians "
                  f"{out[style_class]['median_of_medians']}"
                  + ("  [THIN]" if out[style_class]["thin"] else ""))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--wide", type=Path, default=WIDE_DIR)
    ap.add_argument("--out", type=Path, default=None,
                    help="default: refdata/wide/population-band.json, or "
                         "population-band-classes.json with --by-class")
    ap.add_argument("--glyphs", default=None,
                    help="characters to measure (default: the whole corpus)")
    ap.add_argument("--subset", default=None,
                    help="a subsets.json subset name, instead of the whole "
                         "population (EVALUATION-POPULATION §2.1)")
    ap.add_argument("--by-class", action="store_true",
                    help="measure one band per style class into a SECOND file "
                         "(EVALUATION-POPULATION §4.5); the whole-population "
                         "band is not touched")
    ap.add_argument("--x-height-px", type=float, default=DEFAULT_CONSENSUS_PX)
    ap.add_argument("--supersample", type=int, default=DEFAULT_SUPERSAMPLE)
    args = ap.parse_args(argv)
    if args.out is None:
        args.out = (POPULATION_BAND_CLASS_PATH if args.by_class
                    else POPULATION_BAND_PATH)

    only = None
    subset_entry = None
    if args.subset:
        blob = json.loads(SUBSETS.read_text(encoding="utf-8"))
        subset_entry = blob["subsets"][args.subset]
        only = list(subset_entry["faces"])

    faces = load_population(args.wide, only=only)
    if not faces:
        print(f"no wide face present under {args.wide} — regenerate with "
              f"tools/fetch_fonts.py", file=sys.stderr)
        return 2
    characters = args.glyphs if args.glyphs is not None else corpus_characters()

    if args.by_class:
        if args.subset:
            print("--by-class measures the population's own classes; a subset "
                  "is a different selection rule (§2.1) and the two do not "
                  "compose", file=sys.stderr)
            return 2
        started = time.time()
        classes = {label: style for label, style in
                   face_classes(args.wide).items()
                   if label in {key for key, _ in faces}}
        blocks = by_class(characters, faces, classes,
                          x_height_px=args.x_height_px,
                          supersample=args.supersample)
        blob = {
            "generated_by": "tools/measure_population_band.py --by-class",
            "design": "docs/research/EVALUATION-POPULATION.md §4.5",
            "corpus": "wide",
            "method": CLASS_METHOD,
            "reported": ("BESIDE refdata/wide/population-band.json, never in "
                         "place of it; report-only, gates nothing"),
            "population": {
                "n_faces_offered": len(faces),
                "source": "refdata/wide/faces.json",
                "provenance": "refdata/wide/MANIFEST.md",
                "class_column": "derived from faces.json: serif + style",
            },
            "parameters": {
                "x_height_px": args.x_height_px,
                "supersample": args.supersample,
                "flatness_px": "evaluate/raster.DEFAULT_FLATNESS_PX",
                "min_faces": MIN_CLASS_FACES,
                "thin_below_n_faces": THIN_CLASS_N,
            },
            "aggregate": {
                "n_classes": len(blocks),
                "classes": {name: block["n_faces"]
                            for name, block in sorted(blocks.items())},
                "thin_classes": sorted(name for name, block in blocks.items()
                                       if block["thin"]),
            },
            "classes": dict(sorted(blocks.items())),
        }
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(blob, indent=2, sort_keys=False) + "\n",
                            encoding="utf-8")
        print(f"wrote {os.path.relpath(args.out, REPO)} — {len(blocks)} "
              f"class(es) over {len(faces)} faces in "
              f"{time.time() - started:.0f}s")
        return 0

    started = time.time()
    glyphs: dict[str, dict] = {}
    absent: list[str] = []
    for character in characters:
        row = glyph_band(character, faces, x_height_px=args.x_height_px,
                         supersample=args.supersample)
        if row is None:
            absent.append(character)
            continue
        glyphs[character] = row
        print(f"  {character}: n={row['n']} median {row['median']:.4f} "
              f"[{row['p05']:.4f}, {row['p95']:.4f}]")

    medians = [row["median"] for row in glyphs.values()]
    blob = {
        "generated_by": "tools/measure_population_band.py",
        "design": "docs/research/EVALUATION-POPULATION.md §2.3",
        "corpus": "wide",
        "method": METHOD,
        "population": {
            "n_faces_offered": len(faces),
            "source": "refdata/wide/faces.json",
            "provenance": "refdata/wide/MANIFEST.md",
            "subset": args.subset,
            "subset_rule": (subset_entry or {}).get("why_k"),
        },
        "parameters": {
            "x_height_px": args.x_height_px,
            "supersample": args.supersample,
            "flatness_px": "evaluate/raster.DEFAULT_FLATNESS_PX",
            "min_faces": 3,
        },
        "aggregate": {
            "n_glyphs": len(glyphs),
            "median_of_medians": round(float(np.median(medians)), 4) if medians
            else None,
            "min_median": round(float(min(medians)), 4) if medians else None,
            "max_median": round(float(max(medians)), 4) if medians else None,
            "glyphs_absent": "".join(absent),
        },
        "glyphs": dict(sorted(glyphs.items())),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(blob, indent=2, sort_keys=False) + "\n",
                        encoding="utf-8")
    print(f"wrote {os.path.relpath(args.out, REPO)} — {len(glyphs)} glyphs over "
          f"{len(faces)} faces in {time.time() - started:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
