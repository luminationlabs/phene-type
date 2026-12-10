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
* the median inside-envelope share may stand no more than ``TIER2_TOLERANCE``
  below the **baseline**: the median recorded at the last release
  (``tier2.baseline``), a fixed figure, not the last commit's.  The median
  each run reaches is still recorded beside it, so the record shows where the
  tree stands; it is the baseline the gate compares with.
* **Above p95 is never a failure** (§2.3 decision 1): the consensus map is
  the population's mean, and a face near the centre of the space agrees with
  a mean better than the members it was averaged from do.

Each genome is drawn by **its own renderer**: the ``renderer:`` its genome
file states (``genome.renderer``), the field every other build of it reads --
``tools/f7_report.py``'s build set, stage (f)'s digests, ``tools/eval_serif.py``
and the api.  So a pair is ``<genome>/<genome.renderer>`` and no table here
says which renderer draws which genome.  The monoline renderer is **exempt**,
exactly as TEST-PLAN §a exempts the monoline proof from IoU and for the same
reason: a centreline proof cannot overlap ink, so an ink envelope has nothing
to say about it, and a genome drawn by it records no tier-2 pair.

Usage::

    python tools/record_population_gates.py            # rewrite the record
    python tools/record_population_gates.py --check    # CI: exit 1 on a drop
    python tools/record_population_gates.py --tier 1   # tier 1 only
    python tools/record_population_gates.py --rebaseline 0.2.0  # at a release
    python tools/record_population_gates.py --rebaseline 0.1.0 --baseline-from 94878f0

``--check`` writes nothing and exits 1 if the tree would **lower** any
recorded bar.  ``--rebaseline LABEL`` also sets tier 2's baseline to the
medians this run measures, labelled (the release it is taken at, or the dated
decision that moves it); with ``--baseline-from REF`` too, it takes the medians
this record held at commit ``REF`` instead (the release's own record).  Without
``--rebaseline`` the baseline is carried over unchanged.  A value that would *raise* one is reported and exits 0: a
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

#: Renderers tier 2 records no pair for; see the module docstring on why.
EXEMPT = frozenset({"monoline"})

#: How far below its release baseline a pair's median inside-envelope share
#: may stand without a dated decision (TEST-PLAN §"The two tier gates",
#: decision of 2026-12-05).  The median of a hundred glyphs moves in steps of
#: the gap between its two middle glyphs' readings, and one glyph crossing the
#: middle moves it by about half the gaps around it: the tolerance is that
#: resolution, measured, not a bar anybody negotiated.  Tier 1 needs none --
#: its headline is a ratio of two integer counts and is compared as one.
TIER2_TOLERANCE = 0.006


# ---------------------------------------------------------------------------
# measuring
# ---------------------------------------------------------------------------

def renderer_of(genome_name: str) -> str:
    """The renderer a genome is drawn by: the one its own file names."""
    return api.load_genome(genome_name).renderer


def tier2_pairs(genomes) -> list[tuple[str, str]]:
    """``[(genome, renderer)]``: each genome under its own renderer, the
    exempt ones left out."""
    pairs = [(name, renderer_of(name)) for name in genomes]
    return [(name, renderer) for name, renderer in pairs
            if renderer not in EXEMPT]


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


def recorded_at(ref: str, path: Path = FIXTURE) -> dict:
    """The record as it stood at commit ``ref`` (``git show``)."""
    rel = path.resolve().relative_to(REPO).as_posix()
    out = subprocess.run(["git", "-C", str(REPO), "show", f"{ref}:{rel}"],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def build_record(genomes, *, tier1: bool, tier2: bool,
                 previous: dict, rebaseline: str | None = None,
                 baseline_from: str | None = None
                 ) -> tuple[dict, list[str]]:
    """Recompute what was asked for; keep what was not.

    A tier the run could not measure (tier 2 with no fonts, or ``--tier 1``)
    keeps its previous rows verbatim rather than being emptied: a record is
    not evidence that a bar was lowered just because this machine could not
    weigh it.  Tier 2's baseline is carried over unless ``rebaseline`` names
    the release (or decision) a new one is taken at; a pair the baseline does
    not yet hold (a genome that has just shipped) enters it at its first
    reading.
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
        "tier2": previous.get("tier2", {"parameters": {}, "pairs": {}}),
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
            drawn = tier2_pairs(genomes)
            with _shared_consensus_maps():
                for name, renderer in drawn:
                    pairs[f"{name}/{renderer}"] = measure_tier2(
                        name, renderer, faces, band)
            baseline = previous.get("tier2", {}).get("baseline") or {
                "label": "first record", "pairs": {}}
            if rebaseline:
                baseline = {"label": rebaseline,
                            "date": date.today().isoformat(),
                            "commit": head_commit(), "pairs": {}}
                if baseline_from:
                    then = recorded_at(baseline_from)
                    baseline["commit"] = baseline_from
                    baseline["date"] = then["recorded"]["date"]
                    baseline["pairs"] = {
                        pair: float(row["median_inside_envelope"])
                        for pair, row in then["tier2"]["pairs"].items()}
            for pair, row in pairs.items():
                baseline["pairs"].setdefault(
                    pair, float(row["median_inside_envelope"]))
            record["tier2"] = {
                "what": ("per shipped genome x ink renderer: no glyph below "
                         "the population's p05, and the median inside-envelope "
                         "share no more than the tolerance below its release "
                         "baseline.  Above p95 is never a failure."),
                # The renderers the pairs are drawn by, each genome by its
                # own; the pair keys say which genome took which.
                "renderer": ", ".join(sorted({r for _, r in drawn})),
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
                "tolerance": TIER2_TOLERANCE,
                "baseline": baseline,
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


def diff_tier2(old: dict, new: dict, baseline: dict | None = None,
               tolerance: float = TIER2_TOLERANCE
               ) -> tuple[list[str], list[str]]:
    """``(drops, moves)`` for tier 2.

    ``baseline`` is ``{pair: median}`` at the last release; a pair it does not
    hold is compared with its previous recorded median instead.  A median
    more than ``tolerance`` below that figure is a drop; any other move is
    reported, with the floor it is held to.
    """
    baseline = baseline or {}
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
        base = float(baseline.get(pair, before))
        floor = base - tolerance
        if after < floor - 1e-9:
            drops.append(
                f"tier 2 {pair}: median inside-envelope {after:.4f} is BELOW "
                f"{floor:.4f}, the release baseline {base:.4f} less the "
                f"tolerance {tolerance}")
        elif round(after, 4) != round(before, 4):
            moves.append(f"tier 2 {pair}: median inside-envelope "
                         f"{before:.4f} → {after:.4f} (baseline {base:.4f}, "
                         f"floor {floor:.4f})")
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
    ap.add_argument("--genome", action="append", default=None,
                    help="measure only this genome (repeatable); the default "
                         "is every shipped genome")
    ap.add_argument("--out", type=Path, default=FIXTURE)
    ap.add_argument("--baseline-from", metavar="REF",
                    help="with --rebaseline: take the baseline from the "
                         "medians this record held at commit REF")
    ap.add_argument("--rebaseline", metavar="LABEL",
                    help="set tier 2's baseline to this run's medians, "
                         "labelled with the release (or dated decision) it is "
                         "taken at; needs tier 2 measured")
    args = ap.parse_args(argv)

    genomes = tuple(args.genome) if args.genome else api.shipped_genomes()
    previous = load_record(args.out)
    want1 = args.tier in ("1", "both")
    want2 = args.tier in ("2", "both")

    record, notes = build_record(genomes, tier1=want1, tier2=want2, previous=previous,
                                 rebaseline=args.rebaseline,
                                 baseline_from=args.baseline_from)
    for note in notes:
        print(f"note: {note}")

    drops1, moves1 = diff_tier1(previous.get("tier1", {}).get("genomes", {}),
                                record["tier1"].get("genomes", {})) if want1 \
        else ([], [])
    measured2 = want2 and not notes
    held = previous.get("tier2", {}).get("baseline", {}).get("pairs", {})
    drops2, moves2 = diff_tier2(previous.get("tier2", {}).get("pairs", {}),
                                record["tier2"].get("pairs", {}),
                                baseline=held) if measured2 \
        else ([], [])
    if args.rebaseline and measured2:
        moves2.append(f"tier 2 baseline re-taken: {args.rebaseline}")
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
