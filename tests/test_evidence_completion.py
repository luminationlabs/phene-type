"""The shape-quality measurements as rows, and BOUNDARIES §3's comment sweep.

Two halves, each pinned by the claim that would have to stop being true for it
to fail:

* **PART 1** -- the shape-quality readings are `verdicts.json` rows, so
  `phene-type evidence` can re-check them.  The tests assert that the rows
  carrying the `wave5` tag are these fourteen, that the rows say what the
  corpus and the ledger say they say, and that the probe module still
  reproduces its published numbers on the replication set.
* **PART 2** -- no comment in `corpus/` names a reference face
  (BOUNDARIES §3).  One body-string exception is enumerated
  rather than waved through: a `doc:` value is not a comment, and editing it
  would move a parsed body, which the sweep's own parse-identity rule forbids.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest

from phene_type.schema.evidence_check import default_verdicts_path, load_wide
from phene_type.schema.loader import corpus_root, load_corpus
from conftest import requires_replication_set
from snapshot import snapshot

TOOLS = Path(__file__).resolve().parents[1] / "tools"

#: the rows tagged `wave5`, and nothing else carries the tag.
WAVE5_ROWS = {
    "R_bowl_foot_centre_over_ink_height",
    "S_outline_curvature_step_ratio",
    "U_springing_delta_over_ink_height",
    "f_outline_curvature_step_ratio",
    "five_bowl_crown_h_over_ink_width",
    "five_bowl_rise_over_ink_height",
    "nine_outer_extreme_v_over_ink_height",
    "nine_outer_turn_max_deg",
    "nine_outer_turn_rms_deg",
    "o_outline_curvature_step_ratio",
    "s_outline_curvature_step_ratio",
    "six_outer_extreme_v_over_ink_height",
    "six_outer_turn_max_deg",
    "six_outer_turn_rms_deg",
}


@pytest.fixture(scope="module")
def wide():
    return load_wide()


@pytest.fixture(scope="module")
def corpus():
    return load_corpus()


@pytest.fixture(scope="module")
def probe():
    """The probe module itself, imported the way the tools import each other."""
    sys.path.insert(0, str(TOOLS))
    import measure_shape_quality  # noqa: E402

    return measure_shape_quality


# ---------------------------------------------------------------------------
# part 1 -- the landing
# ---------------------------------------------------------------------------

def test_ec_the_batch_owns_fourteen_rows_of_the_artifact():
    """The rows tagged `wave5` are these fourteen, and nothing else.

    There is no landing order to assert: under BOUNDARIES §2 rule 7's
    amendment `verdicts.json` is regenerated whole by
    `tools/regenerate_evidence.py`, sorted by measure name.  What is
    load-bearing is that these fourteen measures carry the tag, that they are
    over the bound population, and that each is typed in the sidecar; the
    runner's own `--check` is what says the rows are the probes'.
    """
    rows = json.loads(default_verdicts_path().read_text(encoding="utf-8"))
    landed = [r for r in rows if r.get("batch") == "wave5"]
    assert {r["measure"] for r in landed} == WAVE5_ROWS
    assert {r["corpus"] for r in landed} == {"wide2"}
    domains = json.loads(
        default_verdicts_path().with_name("domains.json").read_text())["measures"]
    for row in landed:
        assert row["measure"] in domains, row["measure"]


def test_ec_every_landed_row_is_over_the_whole_bound_population(wide):
    """No row here is a subset row, and each states its own subject.

    The two sparsest are the faces the probe cannot read at all -- two 5s with
    no separable bowl band, one R whose eye counter the contour rule misses --
    which is a probe limit, not a subject population, so none of these rows
    carries SUBSET-POPULATION or a `population` string.
    """
    rows = json.loads(default_verdicts_path().read_text(encoding="utf-8"))
    landed = {r["measure"]: r for r in rows if r.get("batch") == "wave5"}
    domains = json.loads(
        default_verdicts_path().with_name("domains.json").read_text())["measures"]
    for measure, row in landed.items():
        assert "SUBSET-POPULATION" not in row.get("flags", ()), measure
        assert "population" not in row, measure
        assert row["n"] >= 70, (measure, row["n"])
        subject = domains[measure]["subject"]
        assert measure.startswith(f"{subject}_"), measure


def test_ec_the_join_seeds_quote_the_row_that_refused_them(corpus, wide):
    """The ledger's prose quotes live numbers, so the prose can go stale.

    The two rows were seeds argued from ``*_outer_turn_max_deg`` because no
    probe could read the branch point itself.  A probe was built for it and
    its own control refused it: the row it lands measures where the ink
    MERGES, not where the centrelines cross.  The seeds stand, and each
    quotes the mean of the row that refused it -- so if a re-run moves that
    mean, this test fails and the refusal is re-read rather than drifting.

    That quotation is structured rather than prose: each seed carries
    ``refused: {row:, read:, gate:}``, so the pin is on the two fields
    themselves rather than on a substring of a paragraph, and it cannot pass
    by accident.
    """
    for key, measure in (
            ("nine_joint_angle", "nine_joint_ink_merge_ring_angle_deg"),
            ("six_joint_angle", "six_joint_ink_merge_ring_angle_deg")):
        row = corpus.observations.rows[key]
        assert row.kind == "seed"
        landed = wide.rows[measure]
        assert landed["verdict"] == "FREE"
        snapshot(f"{measure} mean", round(landed["mean"], 4), tol=5e-4)
        assert row.refused is not None, key
        assert row.refused.row == measure, key
        # the seed quotes the row that refused it: same number, still
        assert row.refused.read == pytest.approx(landed["mean"], abs=0.0005), key
        # a GATE and not a reason: the probe's own control is a bar the tree
        # re-runs, and the refusal names its tolerance.
        assert row.refused.gate and "control" in row.refused.gate, key


def test_ec_the_curvature_control_is_a_row_because_it_is_the_bar(wide):
    """o is the control, and the acceptance test for fairing.

    s and S may only be called fixed when they read like o, so o needs a row
    of its own; a control nobody can re-check holds no bar.
    """
    for measure in ("s_outline_curvature_step_ratio",
                    "S_outline_curvature_step_ratio",
                    "f_outline_curvature_step_ratio",
                    "o_outline_curvature_step_ratio"):
        row = wide.rows[measure]
        assert row["verdict"] == "FREE"
        assert row["unit"] == "ratio"
    # the control's population mean is an order of magnitude below the two
    # spine letters', which is the finding that localised the defect
    assert wide.rows["o_outline_curvature_step_ratio"]["mean"] < 1.0
    assert wide.rows["s_outline_curvature_step_ratio"]["mean"] > 1.0


@requires_replication_set   # the rule resolves the set only where the fonts and the embedding are
def test_ec_the_probes_still_reproduce_the_rounds_published_numbers(probe):
    """The reproduction guard, on the reference half of the replication set.

    `python tools/measure_shape_quality.py --check` runs this and our own
    build besides; the reference half is the part that is cheap enough to
    stand in the suite, and it is the half that pins the METHOD.
    """
    faces = {label: probe.measure_face(profile)
             for label, profile in probe._ref_profiles()}
    # the guard's columns are the selection rule's ROLES, not three names
    from phene_type.evaluate import subsets
    assert set(faces) == {role for role, *_ in subsets.reference_roles(
        refdata=Path(__file__).resolve().parents[1] / "refdata")}
    for published, measure, places in (
            ("R_bowl_foot_centre", "R_bowl_foot_centre_over_ink_height", 4),
            ("nine_turn_max", "nine_outer_turn_max_deg", 2),
            ("six_turn_max", "six_outer_turn_max_deg", 2),
            ("five_rise", "five_bowl_rise_over_ink_height", 4),
            ("U_mirror_max", "U_edge_mirror_defect_max", 4)):
        for face, expected in probe.EXPECTED[published].items():
            if face == "ours":
                continue
            assert round(faces[face][measure], places) == expected, \
                (published, face)
    for subject, table in probe.EXPECTED["curvature"].items():
        for face, expected in table.items():
            if face == "ours":
                continue
            row = faces[face]
            got = (int(row[f"{subject}_outline_curvature_joins"]),
                   int(row[f"{subject}_outline_curvature_corners"]),
                   round(row[f"{subject}_outline_curvature_step_ratio"], 3))
            assert got == tuple(expected), (subject, face)


# ---------------------------------------------------------------------------
# part 2 -- the comment sweep (BOUNDARIES §3)
# ---------------------------------------------------------------------------

#: every face the project has ever measured, plus the genre exemplars the
#: corpus used to name.  Built from refdata so a widened population extends it.
def _face_names() -> set[str]:
    from phene_type.model.population import face_names

    refdata = Path(__file__).resolve().parents[1] / "refdata"
    names = {p.stem for p in (refdata / "wide").glob("*.ttf")}
    # every name the POPULATION MANIFEST knows -- the one tracked file that
    # names a face, and the alphabet the ledger's own gate uses.  No face is
    # spelled here.
    names |= set(face_names(refdata))
    # genre exemplars the corpus used to name that are NOT in the population:
    # they have no manifest entry, so they have to be listed, and listing them
    # names no reference of this project's.
    # (A name the manifest gives a population face -- its key, family, the
    # name in a family's parentheses, its file -- comes from face_names()
    # above and is not repeated here.)
    names |= {"Futura", "Univers", "Georgia", "Verdana", "Garamond",
              "Frutiger", "Akzidenz", "Optima", "Caslon",
              "Baskerville", "Bodoni", "Didot"}
    return names


#: Where a face name survives inside `corpus/` as a PARSED BODY VALUE rather
#: than a comment — a `doc:` string, say.  The set is EMPTY and the gate below
#: covers body strings too, so a face name has nowhere left to hide in the
#: corpus.  The list stays as a named exception mechanism: a gate that
#: needs an exception states it, never weakens the rule.
BODY_STRING_EXCEPTIONS = set()


def test_ec_no_corpus_comment_names_a_reference_face():
    """BOUNDARIES §3, mechanically: published corpus carries aggregates.

    BOUNDARIES §2 rule 8: no reference font is named anywhere except
    `refdata/fonts.yaml`, and a per-feature attribution to a named face is
    exactly what that rule forbids.  This is that rule as a gate.  The per-face detail is not
    lost: the reference list stays in `refdata/fonts.yaml`, which is the
    provenance that is kept.
    """
    pattern = re.compile(
        r"\b(" + "|".join(sorted(_face_names(), key=len, reverse=True)) + r")\b")
    offenders = []
    for path in sorted(Path(corpus_root()).rglob("*.yaml")):
        for number, line in enumerate(
                path.read_text(encoding="utf-8").splitlines(), 1):
            hit = pattern.search(line)
            if hit is None:
                continue
            relative = os.path.relpath(path, corpus_root())
            if line.lstrip().startswith("#"):
                offenders.append(f"{relative}:{number}: {hit.group(1)}")
                continue
            key = (relative, line.split(":")[0].strip())
            if key not in BODY_STRING_EXCEPTIONS:
                offenders.append(
                    f"{relative}:{number}: {hit.group(1)} (in a body value -- "
                    f"either sweep it in a batch allowed to move the body, or "
                    f"enumerate it here)")
    assert not offenders, "\n".join(offenders)


def test_ec_the_relocated_detail_has_no_dangling_pointer_left():
    """No file in the corpus or the ledger points at the archived record.

    ``docs/research/MEASUREMENT-HISTORY.md`` is the per-face detail the corpus
    comments used to carry, BOUNDARIES §3 reference-measurement material,
    and it is archived to ``history/``, which is not in a clone.  **No file in the
    corpus or the ledger may point at it**, because a pointer to an archived
    document is a dead end for the reader.  (`docs/` and `src/` may still NAME
    it, marked archived; that is `tools/check_doc_links.py`'s job, not this
    one.)
    """
    stratum = [Path(corpus_root()), Path(corpus_root()).parents[0] / "observations"]
    dangling = []
    for base in stratum:
        for path in sorted(base.rglob("*.yaml")):
            if "MEASUREMENT-HISTORY.md" in path.read_text(encoding="utf-8"):
                dangling.append(os.path.relpath(path, Path(corpus_root()).parents[0]))
    assert not dangling, (
        "these files point at docs/research/MEASUREMENT-HISTORY.md, which was "
        "archived to history/ by step H-2 and is not in a clone:\n"
        + "\n".join(dangling))


# ---------------------------------------------------------------------------
# part 3 -- the same sweep over the rest of the shipped package
# ---------------------------------------------------------------------------

#: Where a reference face may still be named inside `src/phene_type/`, and why.
#:
#: **EMPTY.**  BOUNDARIES §3 drew the line between two things that both name
#: a font: a **provenance list**, which is kept, and a **per-feature
#: attribution**, which is not, and this table held the provenance half -- the
#: faces the evaluator loaded, the design group named after two of them, the
#: fitting tool's target.  The provenance half is out of the package rather
#: than allowed in it: the faces are chosen by a selection rule and addressed
#: by ROLE (`phene_type.evaluate.subsets`), and the ONE tracked file that
#: names a face is the population manifest, which names them all alike.  So
#: the allowance is not narrowed, it is unnecessary, and
#: `tests/test_face_names.py` states the stronger rule over the whole tree.
#:
#: Adding an entry here would be a decision, not a formality -- and there is
#: no longer a reason to make one.
FACE_NAME_ALLOWED: Mapping[str, tuple[str, ...]] = {}


def test_ec_no_shipped_module_names_a_reference_face_per_feature():
    """BOUNDARIES §3 over the WHOLE published package, not just the corpus.

    Part 2 above covers `corpus/`.  §3's rule is about *published artifacts*,
    and the engine and the shipped genomes are published artifacts too, so it
    extends here.  :data:`FACE_NAME_ALLOWED` is the provenance §3 keeps.

    Deliberately NOT covered: `observations/observed.yaml`.  Its `record:`
    prose quotes per-face readings as each row's own evidence statement.
    That is scoped out as row semantics (the observations are the swappable
    factual database, not the crown jewel) and left a standing item; changing
    it is a ledger decision, not a comment sweep.
    """
    # The package directory itself.  Derived from the module rather than from
    # `corpus_root().parent`: the corpus is a top-level `corpus/` now, so that
    # expression means the repository root -- which would sweep `.venv/`.
    import phene_type
    from phene_type.schema.loader import genome_root

    package = Path(phene_type.__file__).resolve().parent
    # Everything the wheel SHIPS that could name a face, not merely the
    # package directory.  The shipped genomes left the package for
    # `genomes/shipped/` but are still installed (as `phene_type_genomes`),
    # so scanning only `package` would open a hole in exactly the gate
    # LICENSING.md §Trademarks promises.  They keep the `genomes/` key prefix
    # they carried as package data, so FACE_NAME_ALLOWED still reads true.
    scanned = ((package, ""), (genome_root(), "genomes/"))
    # Case-sensitive, exactly as part 2 is: the face names are proper nouns,
    # and matching loosely turns "inter-reference" -- an ordinary compound
    # this package uses constantly -- into a false offender.
    pattern = re.compile(
        r"\b(" + "|".join(sorted(_face_names(), key=len, reverse=True)) + r")\b")
    compound = re.compile(r"(?i)inter-reference")
    offenders = []
    for root, prefix in scanned:
        for path in sorted(list(root.rglob("*.py")) + list(root.rglob("*.yaml"))):
            relative = prefix + Path(os.path.relpath(path, root)).as_posix()
            allowed = FACE_NAME_ALLOWED.get(relative, ())
            for number, line in enumerate(
                    path.read_text(encoding="utf-8").splitlines(), 1):
                hit = pattern.search(compound.sub("", line))
                if hit is None or "adversarial" in line.lower():
                    continue
                if any(marker in line for marker in allowed):
                    continue
                offenders.append(
                    f"{relative}:{number}: {hit.group(1)}  |  {line.strip()}")
    assert not offenders, (
        "a reference face is named per-feature in the published package; "
        "aggregate it and relocate the detail to "
        "docs/research/MEASUREMENT-HISTORY.md (archived to history/, step H-2), "
        "or -- if it is provenance the "
        "evaluator actually loads -- add it to FACE_NAME_ALLOWED:\n"
        + "\n".join(offenders))
