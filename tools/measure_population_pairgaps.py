#!/usr/bin/env python3
"""The population's own pair gaps, per pair — §c's tolerance
(EVALUATION-POPULATION §2.3, BOUNDARIES §2 rule 6).

TEST-PLAN §c's band came from the two cross-design pairs available inside the
population's three drop-in faces (``refdata/metrics/pair-gaps.json``) — three
close cousins of one style class, two of them one spacing design — which is
the thing BOUNDARIES §2 rule 6 forbids as a tolerance source.  This tool is
the spacing counterpart of
``tools/measure_population_band.py``: it replaces "how far apart do two
hand-picked designs set this pair" with a quantity the population states
about itself — **how widely do 75 real faces set it**.  A build whose pair
gap falls inside the population's p05–p95 spaces that pair the way real
faces do; one outside is tighter or looser than the whole range, and which
side it is on is the finding.  Nothing here is a threshold anybody chose.

Method
------
Nothing is re-derived.  Every number comes from
:class:`phene_type.evaluate.spacing_eval.ShapedFont` — §c's own shaping, §c's
own edge profiles, §c's own band and §c's own normalisation — so the
population band and the build it is read against are one measurement applied
to different fonts.  Per face:

1. shape §c's pair list (:data:`~phene_type.evaluate.spacing_eval.KERNED_CORPUS`
   — the running corpus plus the probe list) with HarfBuzz at upm scale,
   exactly as :func:`spacing_eval.evaluate` shapes ours;
2. take every adjacent pair's gap (``ShapedFont.corpus_gaps``), in x-heights;
3. collect each pair's value across faces and report the distribution.

Both kern modes are measured.  A face joins the **kerned** population only
when the ``kern`` feature actually moves one of these pairs in *that* face
(:func:`face_kerns`): a face whose kerning never fires on §c's list would
otherwise contribute its kern-off numbers to the kerned band and quietly make
the kerned band a copy of the unkerned one.  The kern-off band is measured
over the whole pair list, probe pairs included, so both of §c's tiers find a
row for every pair they measure.

Why the *unfiltered* corpus.  ``spacing_eval`` filters §c's strings to the
glyphs our font has, which creates adjacencies (``s|n`` out of ``sphinx``)
that no reference was ever measured on — which is why the three narrow
references are re-measured live there rather than looked up.  A 75-face
population cannot be re-measured live at every evaluation, so this tool
measures the corpus as written; a pair that exists only because our font is
partial simply has no population row, and the report says so rather than
inventing one.  A pair a face does not shape as two single-character
clusters (a ligature, a missing glyph) drops out of that face's contribution
and out of that pair's ``n``.

What is written
---------------
``refdata/wide/population-pairgaps.json``, **aggregates only**: per kern mode,
per pair, an ``n``, a median, p05, p95 and mean/sd/min/max — the shape
``population-band.json`` and ``verdicts.json`` publish.  There is deliberately
**no per-face row and no face is named**: BOUNDARIES §3 keeps
per-font-per-feature values among the unpublished reference measurements,
and "which face sets ``To`` tightest" is exactly that.
``tests/test_spacing_population.py`` asserts it.  The per-face numbers stay regenerable by anyone who fetches the
corpus and runs this tool, which is what preserves falsifiability.

Usage::

    python tools/measure_population_pairgaps.py
    python tools/measure_population_pairgaps.py --wide refdata/wide --out /tmp/p.json
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:            # running the tool from a checkout
    sys.path.insert(0, str(REPO))

from phene_type.evaluate.envelope import WIDE_DIR              # noqa: E402
from phene_type.evaluate.spacing_eval import (                 # noqa: E402
    KERNED_CORPUS,
    POPULATION_MIN_FACES,
    POPULATION_PAIRGAPS_PATH,
    ShapedFont,
)

#: The two modes, named exactly as ``SpacingReport.tier`` names them, so
#: :func:`spacing_eval.evaluate` indexes this artifact by its own tier string
#: with no translation table in between.
MODES: tuple[tuple[str, bool], ...] = (("kern-off", False), ("kerned", True))


def load_faces(directory: Path) -> list[tuple[str, ShapedFont]]:
    """Every wide face present, as §c shapes a font, keyed by ``faces.json``.

    Mirrors :func:`phene_type.evaluate.envelope.load_population` — same index,
    same key, same "an entry with no file of its own is not part of this
    population" rule (the three narrow references carry ``"file": null``) —
    but wraps each face in a :class:`ShapedFont` rather than a
    :class:`~phene_type.evaluate.raster.ReferenceFont`, because §c measures
    shaped edge profiles, not rasters.
    """
    index_path = directory / "faces.json"
    if not index_path.is_file():
        return []
    index = json.loads(index_path.read_text(encoding="utf-8"))
    out: list[tuple[str, ShapedFont]] = []
    for key in sorted(index):
        filename = index[key].get("file")
        if not filename:
            continue
        path = directory / str(filename)
        if not path.exists():
            continue
        try:
            out.append((key, ShapedFont.from_path(path, label=key)))
        except Exception:            # pragma: no cover - a damaged local file
            continue
    return out


def face_kerns(font: ShapedFont, corpus=KERNED_CORPUS) -> bool:
    """Does the ``kern`` feature actually move one of §c's pairs in this face?

    Measured by shaping, never by reading a table: a face may carry GPOS
    kerning that no pair in §c's list triggers, and such a face belongs in the
    kern-off population only.  This is the same reading
    :meth:`ShapedFont.kern_of` uses — shape on, shape off, difference — applied
    to the pair gaps themselves.
    """
    off = font.corpus_gaps(corpus, kern=False)
    on = font.corpus_gaps(corpus, kern=True)
    return any(key in off and abs(on[key].gap - off[key].gap) > 1e-9
               for key in on)


def pair_rows(faces, *, kern: bool, corpus=KERNED_CORPUS
              ) -> tuple[dict[str, list[float]], int]:
    """Per pair key (``"a|b"``), every face's gap in x-heights; and the face count."""
    values: dict[str, list[float]] = {}
    n_faces = 0
    for _, font in faces:
        if kern and not face_kerns(font, corpus):
            continue                 # see face_kerns: not a kerned design here
        n_faces += 1
        for (left, right), gap in font.corpus_gaps(corpus, kern=kern).items():
            values.setdefault(f"{left}|{right}", []).append(gap.gap)
    return values, n_faces


def aggregate(samples: list[float]) -> dict | None:
    """One pair's aggregates, or ``None`` below :data:`POPULATION_MIN_FACES`.

    Two faces cannot state a range — p05 and p95 would be the two values
    themselves — so a pair the population barely shapes is recorded as absent
    rather than given a band of two numbers.
    """
    if len(samples) < POPULATION_MIN_FACES:
        return None
    array = np.asarray(samples, dtype=np.float64)
    return {
        "n": int(array.size),
        "median": round(float(np.median(array)), 5),
        "p05": round(float(np.percentile(array, 5)), 5),
        "p95": round(float(np.percentile(array, 95)), 5),
        "mean": round(float(array.mean()), 5),
        "sd": round(float(array.std(ddof=1)), 5),
        "min": round(float(array.min()), 5),
        "max": round(float(array.max()), 5),
    }


def mode_aggregate(pairs: dict[str, dict]) -> dict:
    """The headline for one kern mode: the medians' median and the band widths."""
    if not pairs:
        return {"n_pairs": 0}
    medians = [row["median"] for row in pairs.values()]
    widths = {key: round(row["p95"] - row["p05"], 5)
              for key, row in pairs.items()}
    widest = sorted(widths, key=lambda k: -widths[k])[:5]
    return {
        "n_pairs": len(pairs),
        "median_of_medians": round(float(statistics.median(medians)), 5),
        "min_median": round(min(medians), 5),
        "max_median": round(max(medians), 5),
        "median_band_width": round(float(statistics.median(widths.values())), 5),
        "widest_pairs": {key: widths[key] for key in widest},
    }


METHOD = (
    "TEST-PLAN §c's own pair gap, measured by evaluate/spacing_eval.ShapedFont "
    "on every wide face: §c's corpus (running strings + the M4 probe list) "
    "shaped with HarfBuzz at upm scale, and for each adjacent single-character "
    "pair the minimum horizontal ink distance between the left glyph's right "
    "edge profile and the right glyph's left edge profile over the rows where "
    "both carry ink inside the spacing band, normalised by that face's own "
    "x-height. Measured kern-off over every face and kerned over the faces "
    "whose kern feature actually moves one of these pairs. Aggregates only "
    "(BOUNDARIES §3): no per-face row is written and no face is named; the "
    "per-face numbers are regenerable by re-running this tool over the fetched "
    "corpus."
)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--wide", type=Path, default=WIDE_DIR)
    ap.add_argument("--out", type=Path, default=POPULATION_PAIRGAPS_PATH)
    args = ap.parse_args(argv)

    faces = load_faces(args.wide)
    if not faces:
        print(f"no wide face present under {args.wide} — regenerate with "
              f"tools/fetch_fonts.py", file=sys.stderr)
        return 2

    started = time.time()
    pairs: dict[str, dict] = {}
    counts: dict[str, int] = {}
    thin: dict[str, list[str]] = {}
    for mode, kern in MODES:
        values, n_faces = pair_rows(faces, kern=kern)
        counts[mode] = n_faces
        rows: dict[str, dict] = {}
        absent: list[str] = []
        for key in sorted(values):
            row = aggregate(values[key])
            if row is None:
                absent.append(key)
                continue
            rows[key] = row
        pairs[mode] = rows
        thin[mode] = absent
        print(f"{mode}: {len(rows)} pairs over {n_faces} faces"
              + (f" ({len(absent)} too thin to band)" if absent else ""))

    blob = {
        "generated_by": "tools/measure_population_pairgaps.py",
        "design": "docs/research/EVALUATION-POPULATION.md §2.3",
        "gate": "TEST-PLAN §c",
        "corpus": "wide",
        "method": METHOD,
        "population": {
            "n_faces_offered": len(faces),
            "n_faces_measured": counts,
            "source": "refdata/wide/faces.json",
            "provenance": "refdata/wide/MANIFEST.md",
        },
        "parameters": {
            "corpus": list(KERNED_CORPUS),
            "band": "phene_type.render.profiles.DEFAULT_BAND × x-height",
            "rows": "phene_type.render.base.PROFILE_ROWS",
            "units": "x-heights",
            "min_faces": POPULATION_MIN_FACES,
        },
        "aggregate": {mode: mode_aggregate(pairs[mode]) for mode, _ in MODES},
        "pairs_absent": {mode: thin[mode] for mode, _ in MODES},
        "pairs": pairs,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(blob, indent=2, sort_keys=False) + "\n",
                        encoding="utf-8")
    print(f"wrote {os.path.relpath(args.out, REPO)} over {len(faces)} faces "
          f"in {time.time() - started:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
