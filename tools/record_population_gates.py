#!/usr/bin/env python3
"""The release gates' record, and the only way it moves
(EVALUATION-POPULATION §2.2/§2.3, TEST-PLAN §"The two tier gates").

**The two population tiers are the release gates.**  They are *ratchets*, and
the bar in a ratchet is not a number
somebody chose — it is the last value the tree actually reached.  That value
lives in ``tests/fixtures/population-gates.json``, and this tool is the only
thing that writes it.  ``tests/test_population_gates.py`` reads it and never
writes it, so a gate cannot be relaxed by the same hand that failed it: moving
a bar is a run of this tool and a diff in the record.

What is gated
-------------
**Tier 1** — per shipped genome, renderer-free, needs only the installed
verdict artifacts:

* the headline (the share of adapted population measures the resolved
  skeleton lands inside) must be **at least the recorded value**;
* the set of **named outliers must not grow**.  A new outlier fails.  A
  resolved one passes — it is a win, not a regression — and this tool is how
  it is recorded away, so the bar tightens behind it.

**Tier 2** — per shipped genome x ink renderer, needs the wide faces:

* glyphs scoring **below the population's p05 must be 0**.  That is the one
  absolute in the whole file, and it is not a chosen number either: p05 is
  where the population's own leave-one-out disagreement ends, so a glyph
  under it is one the population would not own.
* the median inside-envelope share must be **at least the recorded value**.
* **Above p95 is never a failure** (§2.3 decision 1): the consensus map is
  the population's mean, and a face near the centre of the space agrees with
  a mean better than the members it was averaged from do.

The monoline renderer is **exempt**, exactly as TEST-PLAN §a exempts the
monoline proof from IoU and for the same reason: a centreline proof cannot
overlap ink, so an ink envelope has nothing to say about it.  ``serif`` ships
as a renderer but no *shipped* genome is a serif genome (the two are under
``genomes/draft/``, STATUS item 5 row 8), so no serif pair is recorded;
``--renderer serif`` records one the day a serif genome ships.

Usage::

    python tools/record_population_gates.py            # rewrite the record
    python tools/record_population_gates.py --check    # CI: exit 1 on a drop
    python tools/record_population_gates.py --tier 1   # tier 1 only

``--check`` writes nothing and exits 1 if the tree would **lower** any
recorded bar.  A value that would *raise* one is reported and exits 0: a
ratchet that failed on an improvement would be a ratchet nobody could turn.
Tier 2 needs ``refdata/wide/``'s font binaries, which BOUNDARIES §3 keeps out
of version control; when they are absent the tool says so, skips tier 2 and
still checks tier 1, which is what lets CI run this without any font at all.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from contextlib import contextmanager
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:            # running the tool from a checkout
    sys.path.insert(0, str(REPO))

from phene_type import api                                    # noqa: E402
from phene_type.evaluate import envelope                      # noqa: E402

#: The record itself.  It sits under `tests/fixtures/` rather than beside the
#: other wide artifacts because it is not a measurement of the population --
#: it is a measurement of *us*, and the thing that reads it is the suite.
FIXTURE = REPO / "tests" / "fixtures" / "population-gates.json"
WIDE = REPO / "refdata" / "wide"

#: The ink renderer the shipped genomes are drawn by; see the module docstring
#: on why `monoline` is exempt and `serif` has no shipped pair.
DEFAULT_RENDERER = "grotesque"

#: Tier 2's summary is written to four decimals, so a "regression" smaller
#: than that is a regression the record has no resolution to see.  One unit in
#: the last recorded place, and no more: this is the record's own precision,
#: not a tolerance anybody negotiated.  Tier 1 needs none -- its headline is a
#: ratio of two integer counts and is compared as one.
TIER2_EPSILON = 1e-4


# ---------------------------------------------------------------------------
# measuring
# ---------------------------------------------------------------------------

def measure_tier1(genome_name: str) -> dict:
    """Tier 1 for one genome: the headline's two counts and the outlier names.

    The headline is stored as ``inside``/``read`` *and* as a rounded float.
    The counts are what the gate compares -- a ratio of integers, so the
    comparison is exact and no epsilon is needed anywhere in tier 1 -- and the
    float is there so a reader of the file does not have to divide.
    """
    corpus = api.load_corpus()
    genome = api.load_genome(genome_name)
    report = api.evaluate_skeleton(api.resolve(corpus, genome), genome=genome)
    return {
        "inside": len(report.inside),
        "read": len(report.read),
        "headline": None if report.headline is None else round(report.headline, 4),
        "outliers": sorted(score.measure for score in report.outliers),
    }


@contextmanager
def _shared_consensus_maps():
    """Memoise the consensus map across genomes, for this process only.

    Every genome is scored against the *same* population, so the map for `a`
    is the same 75-face average each time; recomputing it per genome is five
    rasterisations of the whole population where one will do (65 s a genome
    against 65 s for all five).  The wrapper is installed on the module
    attribute `evaluate` reads and removed again on the way out, so nothing
    outside this call sees a patched module and no cached map outlives the
    run.  Keyed by every argument that changes the map.
    """
    original = envelope.consensus_map
    cache: dict[tuple, object] = {}

    def cached(glyph, faces, **kwargs):
        key = (glyph, tuple(label for label, _ in faces),
               kwargs.get("x_height_px"), kwargs.get("supersample"))
        if key not in cache:
            cache[key] = original(glyph, faces, **kwargs)
        return cache[key]

    envelope.consensus_map = cached                    # type: ignore[assignment]
    try:
        yield
    finally:
        envelope.consensus_map = original              # type: ignore[assignment]
        cache.clear()


def measure_tier2(genome_name: str, renderer: str, faces, band) -> dict:
    """Tier 2 for one genome/renderer pair, against the population's ink.

    Returns the summary rows the gate reads, plus the two counts that say what
    the numbers were computed over, because a median over 78 glyphs and a
    median over 40 are not the same claim.
    """
    corpus = api.load_corpus()
    genome = api.load_genome(genome_name)
    result = api.build(corpus, genome, renderer=renderer)
    report = envelope.evaluate(result, faces, band=band)
    summary = report.summary
    if not summary:
        raise RuntimeError(f"{genome_name}/{renderer}: tier 2 scored no glyph")
    below = sorted(
        name for name, row in report.glyphs.items()
        if "band" in row and float(row["soft_iou"]) < float(row["band"][0]))
    return {
        "n_faces": report.n_faces,
        "n_glyphs": int(summary["n_glyphs"]),
        # named, not just counted: a gate that says "one glyph fell out" and
        # not which one sends its reader back to the measurement.
        "below_band_glyphs": below,
        "median_soft_iou": float(summary["median_soft_iou"]),
        "median_inside_envelope": float(summary["median_inside_envelope"]),
        "glyphs_banded": int(summary.get("glyphs_banded", 0)),
        "glyphs_in_band": int(summary.get("glyphs_in_band", 0)),
        "glyphs_below_band": int(summary.get("glyphs_below_band", 0)),
        "glyphs_above_band": int(summary.get("glyphs_above_band", 0)),
    }


def load_faces(directory: Path = WIDE):
    """The population and its band, or ``(None, None)`` when the fonts are absent.

    BOUNDARIES §3 keeps the wide font binaries out of version control, so a
    clean clone and CI both have none.  That is not a failure of the gate --
    it is the gate having nothing to weigh -- so the caller is told rather
    than raised at.
    """
    faces = envelope.load_population(directory)
    if not faces:
        return None, None
    band_path = directory / envelope.POPULATION_BAND_PATH.name
    return faces, (band_path if band_path.is_file() else None)


# ---------------------------------------------------------------------------
# the record
# ---------------------------------------------------------------------------

def load_record(path: Path = FIXTURE) -> dict:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def head_commit() -> str:
    try:
        out = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except Exception:                     # pragma: no cover - a tarball, no git
        return "unknown"


def build_record(genomes, renderer: str, *, tier1: bool, tier2: bool,
                 previous: dict) -> tuple[dict, list[str]]:
    """Recompute what was asked for; keep what was not.

    A tier the run could not measure (tier 2 with no fonts, or ``--tier 1``)
    keeps its previous rows verbatim rather than being emptied: a record is
    not evidence that a bar was lowered just because this machine could not
    weigh it.
    """
    notes: list[str] = []
    record = {
        "$schema_note": (
            "The release gates' recorded bar (EVALUATION-POPULATION §2.2/§2.3, "
            "TEST-PLAN §'The two tier gates').  Written ONLY by "
            "tools/record_population_gates.py; read by "
            "tests/test_population_gates.py.  Every number here is a value the "
            "tree reached, never a threshold anyone chose."),
        "recorded": {
            "date": date.today().isoformat(),
            "commit": head_commit(),
            "tool": "tools/record_population_gates.py",
        },
        "tier1": previous.get("tier1", {"genomes": {}}),
        "tier2": previous.get("tier2", {"renderer": renderer,
                                        "parameters": {}, "pairs": {}}),
    }
    if tier1:
        record["tier1"] = {
            "what": ("per shipped genome, renderer-free: the headline may not "
                     "fall and the named outliers may not grow"),
            "genomes": {name: measure_tier1(name) for name in genomes},
        }
    if tier2:
        faces, band = load_faces()
        if faces is None:
            notes.append(
                "tier 2 not measured: refdata/wide/ carries no font binary "
                "(BOUNDARIES §3 keeps them out of version control — "
                "fetch it with tools/fetch_fonts.py). "
                "The recorded tier-2 rows are left exactly as they were.")
        else:
            pairs = {}
            with _shared_consensus_maps():
                for name in genomes:
                    pairs[f"{name}/{renderer}"] = measure_tier2(
                        name, renderer, faces, band)
            record["tier2"] = {
                "what": ("per shipped genome x ink renderer: no glyph below "
                         "the population's p05, and the median inside-envelope "
                         "share may not fall.  Above p95 is never a failure."),
                "renderer": renderer,
                "exempt": {"monoline": (
                    "a centreline proof cannot overlap ink — the same "
                    "exemption TEST-PLAN §a gives the monoline proof "
                    "from IoU")},
                "parameters": {
                    "x_height_px": envelope.DEFAULT_CONSENSUS_PX,
                    "envelope_fraction": envelope.DEFAULT_ENVELOPE_FRACTION,
                    "consensus_fraction": envelope.DEFAULT_CONSENSUS_FRACTION,
                    "band": "refdata/wide/population-band.json",
                },
                "epsilon": TIER2_EPSILON,
                "pairs": pairs,
            }
    record["notes"] = notes
    return record, notes


def write_record(record: dict, path: Path = FIXTURE) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# the diff — what moved, and which way
# ---------------------------------------------------------------------------

def _headline(row) -> float | None:
    read = int(row.get("read", 0))
    return None if not read else int(row["inside"]) / read


def diff_tier1(old: dict, new: dict) -> tuple[list[str], list[str]]:
    """``(drops, moves)``: what would lower a bar, and everything that moved."""
    drops: list[str] = []
    moves: list[str] = []
    for name, row in sorted(new.items()):
        was = old.get(name)
        if was is None:
            moves.append(f"tier 1 {name}: NEW — headline {row['headline']}, "
                         f"{len(row['outliers'])} outliers")
            continue
        before, after = _headline(was), _headline(row)
        if before is not None and after is not None:
            if after < before:
                drops.append(
                    f"tier 1 {name}: headline {after:.4f} "
                    f"({row['inside']}/{row['read']}) is BELOW the recorded "
                    f"{before:.4f} ({was['inside']}/{was['read']})")
            elif after > before:
                moves.append(
                    f"tier 1 {name}: headline {before:.4f} → {after:.4f} "
                    f"({was['inside']}/{was['read']} → "
                    f"{row['inside']}/{row['read']})")
        gained = sorted(set(row["outliers"]) - set(was["outliers"]))
        lost = sorted(set(was["outliers"]) - set(row["outliers"]))
        if gained:
            drops.append(f"tier 1 {name}: NEW outlier(s) {', '.join(gained)}")
        if lost:
            moves.append(f"tier 1 {name}: outlier(s) resolved — "
                         f"{', '.join(lost)}")
    for name in sorted(set(old) - set(new)):
        moves.append(f"tier 1 {name}: gone from the record (no longer shipped?)")
    return drops, moves


def diff_tier2(old: dict, new: dict, epsilon: float = TIER2_EPSILON
               ) -> tuple[list[str], list[str]]:
    drops: list[str] = []
    moves: list[str] = []
    for pair, row in sorted(new.items()):
        if row["glyphs_below_band"]:
            named = ", ".join(row.get("below_band_glyphs", ())) or "unnamed"
            drops.append(
                f"tier 2 {pair}: {row['glyphs_below_band']} glyph(s) below the "
                f"population's p05 — {named} (the recorded bar is 0)")
        was = old.get(pair)
        if was is None:
            moves.append(
                f"tier 2 {pair}: NEW — median inside-envelope "
                f"{row['median_inside_envelope']:.4f}, "
                f"{row['glyphs_below_band']} below band")
            continue
        before = float(was["median_inside_envelope"])
        after = float(row["median_inside_envelope"])
        if after < before - epsilon:
            drops.append(
                f"tier 2 {pair}: median inside-envelope {after:.4f} is BELOW "
                f"the recorded {before:.4f}")
        elif after > before + epsilon:
            moves.append(f"tier 2 {pair}: median inside-envelope "
                         f"{before:.4f} → {after:.4f}")
        if int(row["glyphs_below_band"]) > int(was["glyphs_below_band"]):
            drops.append(
                f"tier 2 {pair}: glyphs below band "
                f"{was['glyphs_below_band']} → {row['glyphs_below_band']}")
    for pair in sorted(set(old) - set(new)):
        moves.append(f"tier 2 {pair}: gone from the record")
    return drops, moves


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="write nothing; exit 1 if the tree would lower a "
                         "recorded bar")
    ap.add_argument("--tier", choices=("1", "2", "both"), default="both",
                    help="which tier to measure (default: both)")
    ap.add_argument("--renderer", default=DEFAULT_RENDERER,
                    help=f"the ink renderer tier 2 scores (default: "
                         f"{DEFAULT_RENDERER}; monoline is exempt)")
    ap.add_argument("--genome", action="append", default=None,
                    help="measure only this genome (repeatable); the default "
                         "is every shipped genome")
    ap.add_argument("--out", type=Path, default=FIXTURE)
    args = ap.parse_args(argv)

    genomes = tuple(args.genome) if args.genome else api.shipped_genomes()
    previous = load_record(args.out)
    want1 = args.tier in ("1", "both")
    want2 = args.tier in ("2", "both")

    record, notes = build_record(genomes, args.renderer,
                                 tier1=want1, tier2=want2, previous=previous)
    for note in notes:
        print(f"note: {note}")

    drops1, moves1 = diff_tier1(previous.get("tier1", {}).get("genomes", {}),
                                record["tier1"].get("genomes", {})) if want1 \
        else ([], [])
    measured2 = want2 and not notes
    drops2, moves2 = diff_tier2(previous.get("tier2", {}).get("pairs", {}),
                                record["tier2"].get("pairs", {})) if measured2 \
        else ([], [])
    drops, moves = drops1 + drops2, moves1 + moves2

    for line in moves:
        print(f"  moved: {line}")
    for line in drops:
        print(f"  DROP:  {line}")
    if not moves and not drops:
        print("  no change: every recorded bar is exactly where it was")

    if args.check:
        if drops:
            print(f"\n{len(drops)} recorded bar(s) would be lowered — "
                  f"the record does not move to meet the tree", file=sys.stderr)
            return 1
        if moves:
            print("\nthe tree is ahead of the record; rerun without --check "
                  "to ratchet it forward")
        return 0

    path = write_record(record, args.out)
    print(f"wrote {os.path.relpath(path, REPO)} "
          f"(commit {record['recorded']['commit']}, "
          f"{record['recorded']['date']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
