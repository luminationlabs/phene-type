#!/usr/bin/env python3
"""Score a serif build against SERIF references.

Why this exists, and why it is a separate tool
----------------------------------------------
``phene-type eval``'s §a scores every build against the **fit set** -- the
subset the selection rule chooses over the whole population.  Those are the
right references for the grotesque genomes and they are the **wrong references
for a serif face**: the machinery would faithfully report how far our serif
face is from a sans, which is a number about the reference set and not about
the renderer.  Scoring a serif face against a sans is the kind of measurement
this project refuses elsewhere, so it is refused here.

**The shipped gates are not touched.**  ``phene-type eval``, its thresholds, its
reference set and its five genomes are exactly as they were; this module adds
a second reading beside them and lands nothing.  It goes through the public
API's own seam for exactly this -- ``api.evaluate(result, references=[(label,
font), ...])``, whose docstring says the argument "overrides the face search
with ``(label, font)`` pairs you opened yourself" -- so the soft-IoU, the HD95
and the x-height matching are the shipped §a machinery, unmodified, pointed at
a different set of faces.

The reference sets, and how they are chosen
-------------------------------------------
By **measured class fit**, stated before the scores are read, and by the
population's own selection rule -- never by hand.  The serif census
(``tools/measure_serif.py``) separates the serif axis into STYLES on four
quantities -- contrast, the foot serif's plateau and bracket, and the head
serif's slope -- and each genome's dials are set to its own style's
medians.  A genome is therefore scored against faces of **its own style**,
and *which* faces is the answer to:

    the **k-medoids of that style** in the style-space embedding
    (``phene_type.evaluate.subsets``), with k = the set size below.

That is the same rule, the same implementation and the same embedding the
replication set (``class-1``) and the comparison set (``span-8``) run; only
the scope differs -- one manifest STYLE instead of one bound class or the
whole population.  A genome's name gives the scope: ``serif-<style>`` is
scored against the medoids of the manifest faces whose class is ``serif`` and
whose style is ``<style>``, so the tool spells no face and the set moves
by itself when the population or the embedding does (BOUNDARIES §2 rule 6).

Each chosen face is addressed by the ROLE the rule gives it --
``<style>-representative``, ``-2``, ``-3`` -- which is what the printed
lines and the written record carry.  The faces themselves are resolved through
the manifest at run time and recorded in the artifact's ``resolved`` block,
where a per-face fact belongs (the artifact is gitignored, unpublished
reference-measurement refdata).

Three faces per set, because that is the size of the set §a's best-of-N is
calibrated on for the grotesque genomes, and a larger set would flatter us by
giving every glyph more chances.  Every candidate is a face of the population
with its provenance and digest recorded in ``refdata/wide/MANIFEST.md``.

The control, which is the point
-------------------------------
Every serif build is scored beside **the same corpus and the same genome
rendered by ``grotesque``** -- same frame, same widths, same contrast, same
weight law, everything but the serif device.  The difference between the two is
what the serif renderer is worth, and reporting the serif number alone would
not say that.  A third control runs the shipped ``neutral-grotesque`` genome
against the same serif references, which is the "how far is a sans from a
serif" floor.

    python tools/eval_serif.py                  # -> refdata/wide/serif-eval.json
    python tools/eval_serif.py --genome serif-slab
    python tools/eval_serif.py --bar            # the reading against the bar

The bar
-------
A serif draft is offered as shipped only when its **gated median soft IoU**
-- the median, over the §a gated set (the letters and figures,
``gates.gates_shape_aggregate``), of each glyph's best soft IoU against its
own style's set -- reaches ``BAR``, built with renderer ``serif``, seed 7,
epoch 0 (TEST-PLAN, the decision of 2026-12-05).  ``--bar`` prints exactly
that reading for each draft, and ``tests/test_serif_bar.py`` holds the
slab's as a ratchet.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

ROOT = Path(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, str(ROOT))
# ...and this checkout's own package ahead of any installed copy, the way
# tools/replication.py and tools/select_subset.py do it: the selection rule
# below is read from the tree it is being run against, not from a wheel that
# may predate it.
sys.path.insert(0, str(ROOT / "src"))

from phene_type import api                                       # noqa: E402
from phene_type.evaluate import subsets                           # noqa: E402
from phene_type.evaluate.raster import load_font                 # noqa: E402
from phene_type.model.population import face_files, manifest      # noqa: E402
from phene_type.schema.loader import genome_file              # noqa: E402

REFDATA = ROOT / "refdata"
WIDE = REFDATA / "wide"

#: The draft genomes this tool evaluates.  These are OUR genome names, and each
#: one *is* the scope of its own reference set: ``serif-<style>`` names the
#: manifest STYLE its dials were fitted to, so the name that selects the
#: genome also selects the faces it is answerable to.  Nothing here names a
#: face; the rule below resolves the set at run time.
GENOMES: Tuple[str, ...] = ("serif-slab", "serif-transitional")

#: Faces per set.  Three, because that is the size §a's best-of-N is calibrated
#: on for the grotesque genomes -- a larger set would flatter us by giving every
#: glyph more chances, and a smaller one would let one face's quirk be the
#: verdict.  It is the k of the k-medoids below, which is why it lives here as
#: a number with a reason rather than inside the selection call.
SET_SIZE = 3

#: The serif bar: the gated median soft IoU a serif draft must reach, against
#: its own style's set, renderer ``serif``, seed 7, epoch 0, before it is
#: offered as shipped (TEST-PLAN, the decision of 2026-12-05).  It is the
#: ``median_iou`` the shipped §a machinery reports, so its glyph set and its
#: rounding (four places) are §a's.
BAR = 0.75

#: the glyph classes reported separately, because the serif device
#: reaches them very differently: a cap stem carries two two-sided slabs, a
#: round lowercase carries none at all.
CLASSES: Dict[str, str] = {
    **{ch: "uppercase" for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"},
    **{ch: "lowercase" for ch in "abcdefghijklmnopqrstuvwxyz"},
    **{name: "digit" for name in
       ("zero", "one", "two", "three", "four", "five", "six", "seven",
        "eight", "nine")},
}
#: the lowercase and cap glyphs whose every terminal this renderer leaves as a
#: flat cut -- no serif is drawn on any of them.  Reported apart because they
#: measure the BODY, not the device, and mixing the two hides both.
UNSERIFED = ("C", "O", "Q", "S", "c", "e", "o", "s", "t",
             "zero", "three", "six", "eight", "nine")


def scope_of(genome: str) -> Tuple[str, str]:
    """``serif-slab`` -> ``("serif", "slab")``: the scope to select the set in.

    The genome's own name is the scope, and it is exactly THE TWO AXES a face
    carries: the serif axis's word and the style axis's word, in that order.
    Both halves are checked against the manifest rather than trusted, because
    a typo would otherwise hand the run a smaller or
    an empty candidate list without saying so, and a set that depends on a
    spelling is not a stated rule.
    """
    axis, _, style = genome.partition("-")
    have = {("serif" if e.get("serif") else "sans", str(e.get("style")))
            for e in manifest(REFDATA).values()}
    if (axis, style) not in have:
        raise SystemExit(
            f"{genome!r} does not name a serif-axis/style pair the manifest "
            f"has, and a genome is scored against faces of its own style, so "
            f"its name has to be one of: "
            + ", ".join(f"{c}-{s}" for c, s in sorted(have)))
    return axis, style


def select_roles(genome: str, k: int = SET_SIZE,
                 refdata: Path = REFDATA) -> List[Dict[str, object]]:
    """``[{role, face, path, ...}]`` -- the k medoids of the genome's style.

    The population's own rule, at a third scope.  ``subsets.load_embedding``
    supplies the candidate list (every face the embedding scores that the
    manifest does not mark a duplicate of another) and the style-space rows;
    the serif-axis/style filter narrows it to the faces this genome is
    answerable to; ``subsets.select`` runs the same k-medoids the replication
    set runs.  A second clustering is deliberately NOT written here: one rule,
    implemented once, whose determinism is argued once.
    """
    axis, style = scope_of(genome)
    keys, rows, provenance = subsets.load_embedding(refdata)
    index = manifest(refdata)
    inside = [i for i, key in enumerate(keys)
              if bool(index[key].get("serif")) == (axis == "serif")
              and str(index[key].get("style")) == style]
    if len(inside) < k:
        raise SystemExit(
            f"{genome}: the manifest has {len(inside)} candidate faces of "
            f"style {style!r} on the {axis!r} axis, fewer than the set "
            f"size {k}. A set padded from outside the style would not "
            f"measure style fit at all, so the run stops rather than "
            f"quietly widening its own scope.")
    chosen = subsets.select([keys[i] for i in inside], rows[inside], k, seed=0)
    # roles_for's per-class branch numbers repeats inside a class, which is
    # exactly the labelling wanted here: <style>-representative, -2, -3.  The
    # scope is one STYLE, not a bound class, so the label is the style word
    # itself and `role_stem` is not in the way.
    roles = subsets.roles_for(chosen["faces"], "per-class",
                              {face: style for face in chosen["faces"]},
                              refdata)
    files = face_files(refdata)
    out: List[Dict[str, object]] = []
    for role, face in zip(roles, chosen["faces"]):
        path, family = files[face]
        out.append({
            "role": role, "face": face, "serif": axis == "serif",
            "style": style,
            "family": family, "path": str(Path(path).relative_to(ROOT)),
            "n_candidates": provenance["n_candidates"],
            "n_style": len(inside),
            "total_distance_to_set": chosen["total_cost"],
            "swaps": chosen["swaps"],
            "_path": path,
        })
    return out


def references(chosen: Sequence[Dict[str, object]]
               ) -> List[Tuple[str, object]]:
    """Open each chosen face, labelled by its ROLE and never by its name."""
    out: List[Tuple[str, object]] = []
    for row in chosen:
        path = Path(str(row["_path"]))
        role = str(row["role"])
        if not path.exists():
            print(f"  !! missing reference for {role} ({path})")
            continue
        out.append((role, load_font(path, family=row.get("family") or None,
                                    label=role)))
    return out


def score(genome_path: str, renderer: str,
          refs: List[Tuple[str, object]]) -> Dict[str, object]:
    corpus = api.load_corpus()
    if genome_path.endswith(".yaml"):
        # a genome by path (genome_file finds a serif genome in whichever of
        # genomes/shipped/ and genomes/draft/ holds it)
        from pathlib import Path

        from phene_type.schema.loader import load_genome as _load_genome_path
        genome = _load_genome_path(Path(genome_path))
    else:
        genome = api.load_genome(genome_path)
    result = api.build(corpus, genome, renderer=renderer, seed=7, epoch=0)
    report = api.evaluate(result, references=refs)
    blob = json.loads(report.to_json())
    return {"genome": genome.name, "renderer": renderer,
            "references": [label for label, _ in refs],
            "shape": blob.get("shape", {}),
            "per_glyph": blob.get("glyphs", {}),
            "junctions": blob.get("junctions", {}),
            "failures": blob.get("failures", []),
            "passed": blob.get("passed")}


def bar_reading(genome: str) -> Dict[str, object]:
    """The reading the bar is stated on, for one draft: ``{median, n, ...}``.

    The draft's gated median soft IoU against its own style's set, renderer
    ``serif``, seed 7, epoch 0 -- ``score``'s run, with no control beside it.
    """
    refs = references(select_roles(genome))
    entry = score(str(genome_file(genome)), "serif", refs)
    gated = [name for name, row in (entry.get("per_glyph") or {}).items()
             if isinstance(row, dict) and row.get("gated")]
    shape = entry.get("shape") or {}
    return {"genome": genome, "renderer": "serif", "seed": 7, "epoch": 0,
            "references": entry["references"],
            "median": shape.get("median_iou"), "n": len(gated),
            "bar": BAR}


def _iou_table(entry: Dict[str, object]) -> Dict[str, float]:
    """glyph -> best soft IoU, whatever shape the report happens to carry."""
    out: Dict[str, float] = {}
    per = entry.get("per_glyph") or {}
    if isinstance(per, dict):
        for name, row in per.items():
            if isinstance(row, dict):
                for key in ("iou", "soft_iou", "best_iou"):  # noqa: SIM
                    if isinstance(row.get(key), (int, float)):
                        out[name] = float(row[key])
                        break
            elif isinstance(row, (int, float)):
                out[name] = float(row)
    return out


def summarise(table: Dict[str, float]) -> Dict[str, object]:
    def stats(names: Sequence[str]) -> Optional[Dict[str, float]]:
        values = [table[n] for n in names if n in table]
        if not values:
            return None
        return {"n": len(values),
                "median": round(float(np.median(values)), 4),
                "mean": round(float(np.mean(values)), 4),
                "min": round(float(np.min(values)), 4),
                "max": round(float(np.max(values)), 4)}

    groups: Dict[str, List[str]] = {"all": list(table)}
    for name in table:
        groups.setdefault(CLASSES.get(name, "punctuation"), []).append(name)
    groups["serifed"] = [n for n in table if n not in UNSERIFED]
    groups["unserifed"] = [n for n in table if n in UNSERIFED]
    return {key: stats(names) for key, names in groups.items()}


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--genome", default=None,
                    help=f"one genome name; the scope of its reference set is "
                         f"its own name (default: {', '.join(GENOMES)})")
    ap.add_argument("--out", default=str(WIDE / "serif-eval.json"))
    ap.add_argument("--bar", action="store_true",
                    help=f"print only the gated median soft IoU each draft "
                         f"is held to the bar ({BAR}) on, and write nothing")
    args = ap.parse_args(argv)

    wanted = [args.genome] if args.genome else list(GENOMES)
    if args.bar:
        for name in wanted:
            row = bar_reading(name)
            verdict = ("at or above" if row["median"] >= BAR else "below")
            print(f"{name}: gated median soft IoU {row['median']} over "
                  f"{row['n']} glyphs (renderer serif, seed 7, epoch 0, "
                  f"against {', '.join(row['references'])}) -- {verdict} "
                  f"the bar {BAR}")
        return 0
    # Selected first, and for every genome, so the run cannot start scoring
    # and then discover halfway through that a style has no set.
    picked = {name: select_roles(name) for name in wanted}
    blob: Dict[str, object] = {
        "generated_by": "tools/eval_serif.py",
        "round": "the serif renderer evaluation",
        "note": ("the shipped §a gate, its thresholds and its own reference "
                 "set are untouched; this is a second reading beside them, "
                 "through api.evaluate(references=...). The references here "
                 "are the k-medoids of the genome's own manifest style in "
                 "the style-space embedding (phene_type.evaluate.subsets), "
                 "addressed by role"),
        # By role, because a role is what this tool is allowed to say.
        "sets": {name: [str(row["role"]) for row in rows]
                 for name, rows in picked.items()},
        # And the faces the roles resolved to, because a run has to be
        # auditable: this artifact is gitignored, unpublished
        # reference-measurement refdata, which is exactly where a per-face
        # fact belongs (BOUNDARIES §3).
        "resolved": {name: [{k: v for k, v in row.items()
                             if not k.startswith("_")} for row in rows]
                     for name, rows in picked.items()},
        "runs": {},
    }
    for name in wanted:
        refs = references(picked[name])
        path = str(genome_file(name))
        print(f"=== {name} against {', '.join(l for l, _ in refs)}")
        runs: Dict[str, object] = {}
        for label, genome, renderer in (
                ("serif", path, "serif"),
                ("grotesque-control", path, "grotesque"),
                ("neutral-grotesque-floor", "neutral-grotesque", "grotesque")):
            entry = score(genome, renderer, refs)
            table = _iou_table(entry)
            entry["summary"] = summarise(table)
            entry["iou"] = {k: round(v, 4) for k, v in sorted(table.items())}
            runs[label] = entry
            shape = entry["summary"].get("all") or {}
            report = entry.get("shape") or {}
            print(f"  {label:26s} median {shape.get('median')!s:8s} "
                  f"min {shape.get('min')!s:8s} n {shape.get('n')!s:4s} "
                  f"| gated median {report.get('median_iou')} "
                  f"wnorm {report.get('median_iou_width_normalized')} "
                  f"hd95 {report.get('median_hd95')}")
        blob["runs"][name] = runs

        serif_iou = _iou_table(runs["serif"])
        control_iou = _iou_table(runs["grotesque-control"])
        deltas = {k: round(serif_iou[k] - control_iou[k], 4)
                  for k in serif_iou if k in control_iou}
        blob["runs"][name]["serif_minus_control"] = {
            "per_glyph": dict(sorted(deltas.items())),
            "better": sum(1 for v in deltas.values() if v > 0.0),
            "worse": sum(1 for v in deltas.values() if v < 0.0),
            "median": round(float(np.median(list(deltas.values()))), 4)
            if deltas else None,
        }
        print(f"  serif - control: median {blob['runs'][name]['serif_minus_control']['median']}, "
              f"{blob['runs'][name]['serif_minus_control']['better']} better / "
              f"{blob['runs'][name]['serif_minus_control']['worse']} worse")

    with open(args.out, "w") as fh:
        json.dump(blob, fh, indent=1)
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
